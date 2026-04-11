from __future__ import annotations

from difflib import SequenceMatcher
from math import isnan

import chromadb

from rag.config import settings
from rag.documents import Chunk, chunk_documents, load_documents
from rag.legal import QueryProfile
from rag.ollama_api import OllamaAPIError, embed_texts


class VectorStoreNotReady(RuntimeError):
    """Raised when the persistent Chroma collection has not been initialized."""


def get_client() -> chromadb.PersistentClient:
    settings.vector_store_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(settings.vector_store_dir))


def get_collection():
    client = get_client()
    try:
        return client.get_collection(settings.collection_name)
    except Exception as exc:
        raise VectorStoreNotReady(
            "The document index does not exist yet. Add files to `docs/` and run `python ingest.py`."
        ) from exc


def reindex_documents() -> int:
    documents = load_documents()
    chunks = chunk_documents(documents)
    if not chunks:
        raise RuntimeError("No supported documents were found in `docs/` to index.")

    client = get_client()
    try:
        client.delete_collection(settings.collection_name)
    except Exception:
        pass

    collection = client.create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    batch_size = 32
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        embeddings = embed_texts([chunk.text for chunk in batch])
        collection.upsert(
            ids=[chunk.chunk_id for chunk in batch],
            documents=[chunk.text for chunk in batch],
            metadatas=[
                build_chunk_metadata(chunk)
                for chunk in batch
            ],
            embeddings=embeddings,
        )

    return len(chunks)


def retrieve_context(
    query: str,
    top_k: int | None = None,
    query_profile: QueryProfile | None = None,
) -> list[dict]:
    collection = get_collection()
    limit = top_k or settings.retrieval_top_k
    candidate_limit = max(limit * 3, limit)

    try:
        query_embedding = embed_texts([query])[0]
    except OllamaAPIError as exc:
        raise VectorStoreNotReady(str(exc)) from exc

    if query_profile is None:
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=candidate_limit,
            include=["documents", "metadatas", "distances"],
        )
    else:
        results = query_with_fallback(collection, query_embedding, candidate_limit, query_profile)

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    records: list[dict] = []
    for document, metadata, distance in zip(documents, metadatas, distances):
        clean_distance = None
        if isinstance(distance, (float, int)) and not isnan(distance):
            clean_distance = float(distance)
        records.append(
            {
                "source": metadata["source"],
                "chunk": metadata["chunk"],
                "page_start": metadata.get("page_start"),
                "page_end": metadata.get("page_end"),
                "section_heading": metadata.get("section_heading"),
                "text": document,
                "distance": clean_distance,
                "source_name": metadata.get("source_name"),
                "source_type": metadata.get("source_type"),
                "authority_level": metadata.get("authority_level"),
                "visa_type": metadata.get("visa_type"),
                "topic": metadata.get("topic"),
                "school_specific": metadata.get("school_specific"),
            }
        )

    return deduplicate_records(records, limit)


def query_with_fallback(collection, query_embedding: list[float], limit: int, profile: QueryProfile):
    filters = build_where_clause(profile.filters)
    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=limit,
        include=["documents", "metadatas", "distances"],
        where=filters,
    )

    if result.get("documents", [[]])[0]:
        return result

    fallback_filters = profile.filters.copy()
    fallback_filters.pop("topic", None)
    fallback_filters.pop("school_specific", None)
    return collection.query(
        query_embeddings=[query_embedding],
        n_results=limit,
        include=["documents", "metadatas", "distances"],
        where=build_where_clause(fallback_filters),
    )


def build_where_clause(filters: dict[str, str | bool]) -> dict:
    clauses: list[dict[str, str | bool]] = []
    for key, value in filters.items():
        if value in {"", None}:
            continue
        clauses.append({key: value})

    if not clauses:
        return {}
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def deduplicate_records(records: list[dict], limit: int) -> list[dict]:
    selected: list[dict] = []

    for record in records:
        if is_duplicate_record(record, selected):
            continue
        selected.append(record)
        if len(selected) >= limit:
            break

    if len(selected) < limit:
        for record in records:
            if record in selected:
                continue
            selected.append(record)
            if len(selected) >= limit:
                break

    return selected


def is_duplicate_record(candidate: dict, selected: list[dict]) -> bool:
    for existing in selected:
        if candidate["source"] != existing["source"]:
            continue
        if are_adjacent_chunks(candidate, existing):
            return True
        if text_similarity(candidate["text"], existing["text"]) >= 0.9:
            return True
    return False


def are_adjacent_chunks(left: dict, right: dict) -> bool:
    left_chunk = left.get("chunk")
    right_chunk = right.get("chunk")
    if not isinstance(left_chunk, int) or not isinstance(right_chunk, int):
        return False
    return abs(left_chunk - right_chunk) <= 1


def text_similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(a=left, b=right).ratio()


def build_chunk_metadata(chunk: Chunk) -> dict[str, str | int]:
    metadata: dict[str, str | int | bool] = {
        "source": chunk.source,
        "chunk": chunk.chunk_index,
    }
    if chunk.page_start is not None:
        metadata["page_start"] = chunk.page_start
    if chunk.page_end is not None:
        metadata["page_end"] = chunk.page_end
    if chunk.section_heading:
        metadata["section_heading"] = chunk.section_heading
    if chunk.metadata:
        metadata.update(chunk.metadata)
    return metadata

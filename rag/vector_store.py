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


# Topic-specific expansion terms appended to the query before embedding.
# Short, generic questions ("How long is the STEM OPT Extension?") embed poorly against
# detailed procedural documents.  Adding a few anchor terms shifts the query embedding
# closer to the relevant chunk space without requiring a full HyDE LLM call.
_TOPIC_EXPANSION: dict[str, str] = {
    "STEM_OPT": "STEM OPT extension 24 months period duration F-1 student training",
    "OPT": "optional practical training EAD employment authorization period",
    "CPT": "curricular practical training authorization work internship",
    "TRAVEL": "travel signature re-entry documents visa I-20 passport",
    "SSN": "social security number application eligibility card",
    "PROGRAM_EXTENSION": "program extension I-20 deadline request end date",
    "ON_CAMPUS_EMPLOYMENT": "on-campus employment hours limit work student",
    "SEVIS": "SEVIS record status F-1 student transfer",
    "I20": "I-20 form student visa document",
    "GRACE_PERIOD": "grace period days completion program F-1",
    "REDUCED_COURSE_LOAD": "reduced course load RCL underload academic",
    "FULL_TIME_ENROLLMENT": "full-time enrollment credits minimum course load F-1",
    "OFF_CAMPUS_EMPLOYMENT": "off-campus employment authorization economic hardship F-1",
    "STATUS_MAINTENANCE": "F-1 status maintain violation enrollment requirement",
    "VISA_RENEWAL": "visa renewal stamp consular interview waiver F-1",
    "SEVIS_TRANSFER": "SEVIS transfer school change I-20",
}


_SHORT_QUERY_THRESHOLD = 10  # word count


def _expand_query(query: str, topic: str | None) -> str:
    """Expand short queries with topic anchor terms for better embedding.

    Long queries (>10 words) are already specific enough — adding expansion
    terms dilutes their focus and can push the embedding away from the
    relevant chunk.  Short queries benefit because they have too little
    signal for the embedding model.
    """
    if len(query.split()) > _SHORT_QUERY_THRESHOLD:
        return query
    expansion = _TOPIC_EXPANSION.get(topic or "", "")
    return f"{query} {expansion}" if expansion else query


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
    candidate_limit = max(limit * 5, 25)

    try:
        expanded = _expand_query(query, query_profile.topic if query_profile else None)
        query_embedding = embed_texts([expanded])[0]
    except OllamaAPIError as exc:
        raise VectorStoreNotReady(str(exc)) from exc

    if query_profile is None:
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=candidate_limit,
            include=["documents", "metadatas", "distances"],
        )
    else:
        results = _two_pool_merge(collection, query_embedding, candidate_limit, query_profile)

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


def _two_pool_merge(
    collection, query_embedding: list[float], limit: int, profile: QueryProfile,
) -> dict:
    """Merge a topic-filtered pool with an unfiltered pool for best of both worlds.

    The filtered pool narrows the search to the detected topic — this gives
    high-precision hits when the metadata is correct.  The unfiltered pool
    provides recall for cross-topic queries (e.g. "CPT start date → SSN doc")
    and cases where topic tagging is still imperfect.

    The filtered pool's results are placed first, followed by any unfiltered
    results not already in the filtered set, preserving each pool's internal
    distance ordering.
    """
    topic = profile.topic
    source_name = profile.filters.get("source_name")

    # ── Pool 1: topic-filtered (high precision) ──────────────────────────
    all_topics = list(profile.all_topics) if profile.all_topics else ([topic] if topic else [])
    filtered_results = None
    if all_topics or source_name:
        where = _build_topic_where(all_topics, source_name)
        if where:
            try:
                filtered_results = collection.query(
                    query_embeddings=[query_embedding],
                    n_results=limit,
                    include=["documents", "metadatas", "distances"],
                    where=where,
                )
            except Exception:
                filtered_results = None

    # ── Pool 2: unfiltered (high recall) ─────────────────────────────────
    unfiltered_results = collection.query(
        query_embeddings=[query_embedding],
        n_results=limit,
        include=["documents", "metadatas", "distances"],
    )

    # ── Merge: filtered first, then unfiltered extras ────────────────────
    if not filtered_results or not filtered_results.get("ids", [[]])[0]:
        return unfiltered_results

    filtered_ids = set(filtered_results["ids"][0])
    merged_ids = list(filtered_results["ids"][0])
    merged_docs = list(filtered_results["documents"][0])
    merged_meta = list(filtered_results["metadatas"][0])
    merged_dist = list(filtered_results["distances"][0])

    for uid, doc, meta, dist in zip(
        unfiltered_results["ids"][0],
        unfiltered_results["documents"][0],
        unfiltered_results["metadatas"][0],
        unfiltered_results["distances"][0],
    ):
        if uid not in filtered_ids:
            merged_ids.append(uid)
            merged_docs.append(doc)
            merged_meta.append(meta)
            merged_dist.append(dist)
            filtered_ids.add(uid)

    return {
        "ids": [merged_ids],
        "documents": [merged_docs],
        "metadatas": [merged_meta],
        "distances": [merged_dist],
    }


def _build_topic_where(
    topics: list[str], source_name: str | None = None,
) -> dict:
    """Build a ChromaDB where clause for multi-topic OR + optional source_name."""
    if not topics and not source_name:
        return {}

    # Topic clause: single $eq or $or for multiple topics
    topic_clause: dict | None = None
    if len(topics) == 1:
        topic_clause = {"topic": {"$eq": topics[0]}}
    elif len(topics) > 1:
        topic_clause = {"$or": [{"topic": {"$eq": t}} for t in topics]}

    # Source name clause
    source_clause: dict | None = None
    if source_name:
        source_clause = {"source_name": {"$eq": source_name}}

    # Combine
    if topic_clause and source_clause:
        return {"$and": [topic_clause, source_clause]}
    return topic_clause or source_clause or {}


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

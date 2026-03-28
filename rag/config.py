from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    ollama_host: str = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    generation_model: str = os.getenv("OLLAMA_GENERATION_MODEL", "llama3")
    embedding_model: str = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text")
    collection_name: str = os.getenv("CHROMA_COLLECTION", "local-rag-docs")
    retrieval_top_k: int = int(os.getenv("RAG_TOP_K", "4"))
    chunk_size: int = int(os.getenv("RAG_CHUNK_SIZE", "900"))
    chunk_overlap: int = int(os.getenv("RAG_CHUNK_OVERLAP", "150"))
    documents_dir: Path = BASE_DIR / "docs"
    vector_store_dir: Path = BASE_DIR / "data" / "chroma"


settings = Settings()

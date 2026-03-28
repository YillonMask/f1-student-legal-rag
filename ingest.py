from __future__ import annotations

from rag.vector_store import reindex_documents


def main() -> None:
    indexed_chunks = reindex_documents()
    print(f"Indexed {indexed_chunks} document chunks into the local Chroma store.")


if __name__ == "__main__":
    main()

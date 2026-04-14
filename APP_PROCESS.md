# App Process Record

## Purpose

This project is a simple local RAG application built around Ollama, Chroma, and Streamlit.
The goal is to ingest local course materials, embed and index them locally, retrieve relevant
context for a question, and answer with source references.

The app is intentionally small:

- local documents only
- local embedding and generation
- straightforward ingestion and retrieval
- lightweight chat UI

## Current Architecture

### Main flow

1. Put source files into `docs/`
2. Run `python ingest.py`
3. Load documents and split them into chunks
4. Embed chunks with the local Ollama embedding model
5. Store vectors and metadata in Chroma
6. Ask questions through `app.py`
7. Retrieve top matching chunks
8. Build a grounded prompt from retrieved context
9. Generate the answer with the local Ollama chat model
10. Show the answer and retrieved source snippets in Streamlit

### Main files

- `app.py`: Streamlit chat app and answer flow
- `ingest.py`: reindex entry point
- `rag/config.py`: environment-driven settings
- `rag/documents.py`: document loading, section parsing, and chunking
- `rag/vector_store.py`: indexing and retrieval against Chroma
- `rag/ollama_api.py`: embedding requests to Ollama

## Development Process So Far

### Initial version

The app started as a minimal local-document chatbot:

- documents were loaded from `docs/`
- text was chunked with fixed-width character windows
- chunks were embedded and stored in Chroma
- retrieval was used to assemble prompt context
- Ollama generated the final answer

This version was enough to prove the basic workflow and confirm that local ingest and retrieval
worked on course slides and assignments.

### Why chunking was the first improvement

The first version worked, but its chunking logic was too naive for course materials.
Fixed-width slicing can break:

- sentence boundaries
- slide bullets
- assignment prompts
- page-local context

That makes retrieval noisier and source references less helpful.

### Chunking and metadata upgrade

The first improvement pass focused on retrieval quality rather than new features.

Changes made:

- PDFs are now read page by page instead of flattening the whole document into one long text blob
- plain-text files are split into section-like blocks
- simple heading detection is used to preserve section labels when possible
- chunks are built from sections with overlap, instead of raw character windows
- oversized sections fall back to word-based splitting
- each chunk now carries richer metadata:
  - `source`
  - `chunk`
  - `page_start`
  - `page_end`
  - `section_heading`

### Effect of the change

This improves the app in two ways:

1. Retrieval chunks are more coherent, which should improve answer quality.
2. Returned references are more readable because the app can now show page ranges and section
   headings when that information exists.

### Scaling the corpus with WikiText-103

After the chunking upgrade, the next practical need was scale. The target was not 10k source
files or 10k PDFs, but roughly 10k indexed chunks in Chroma.

To support that, the project now includes a WikiText-103 import path:

- `import_wikitext.py` downloads a subset of the open WikiText-103 corpus
- it reconstructs article-level text files
- it writes those files into `docs/wikitext-103/`
- it stops when the estimated chunk count reaches the requested target

WikiText-103 was chosen because it is closer to factual document retrieval than review datasets
such as IMDB. That makes it more useful both for scale testing and for retrieval behavior.

### First evaluation workflow

Once the app had a scalable corpus, the next step was to add a repeatable evaluation loop for
retrieval.

The first version of evaluation is intentionally simple:

- `build_wikitext_eval.py` scans imported WikiText files and builds a JSONL evaluation set
- each evaluation case stores:
  - a question derived from the article title
  - the expected source file
  - the expected article title
- `eval_retrieval.py` runs those questions against the local Chroma index
- it reports:
  - `Hit@k`
  - `MRR@k`
  - sample failures

This evaluation is not meant to be a final benchmark. It is a lightweight regression check for
the retrieval layer. Its main value is that it gives the project a measurable baseline before
further changes to chunking, indexing, and prompting.

### Limits of the current eval

The current WikiText eval is a weak-but-useful baseline, not a comprehensive benchmark.

Its limitations are:

- questions are title-based, so lexical overlap can make retrieval easier than real user queries
- it measures source hit rate, not final answer quality
- it does not yet test multi-hop reasoning or difficult paraphrases
- it is stronger as a regression test than as a proof of production-grade relevance

That is acceptable for this stage of the project. The system now has:

1. a scalable open corpus
2. a way to generate repeated retrieval checks
3. a numeric baseline for future retrieval improvements

## Current Limitations

- reindexing is still destructive and recreates the Chroma collection
- there is no automated test suite yet
- heading detection is heuristic and may not always work well on exported slide text
- retrieval evaluation exists, but it is still a lightweight title-based baseline
- Ollama integration is still split across different code paths for embedding and generation

## Recent F-1 RAG Progress

The project has now shifted from general course-material RAG into a narrower F-1 immigration
assistant for Northeastern students, using a mixed corpus of:

- Northeastern OGS guidance
- USCIS pages and policy material
- other official immigration-related sources

### Metadata-aware retrieval for immigration topics

The document tree under `docs/` is now organized by source and topic so ingestion can infer
metadata such as:

- `source_name`
- `source_type`
- `authority_level`
- `visa_type`
- `topic`
- `school_specific`

This metadata is stored with each chunk in Chroma and used to narrow retrieval for questions
such as CPT, OPT, STEM OPT, travel, and status maintenance.

### Retrieval bug discovered and fixed

During testing, retrieval was over-favoring Northeastern OGS and sometimes failed to retrieve
relevant USCIS chunks even when the query closely matched USCIS text.

Root cause:

- query parsing added a default `school_name = Northeastern University` filter
- only Northeastern OGS documents had that metadata value
- official sources such as USCIS were therefore excluded before vector search

Fix applied:

- removed the default `school_name` filter from query parsing
- kept `visa_type` and topic-based filtering
- preserved `school_specific = true` only for explicitly Northeastern/OGS-style queries

This change allows general F-1 questions to retrieve across OGS, USCIS, and other official
sources instead of collapsing into OGS-only retrieval.

### Duplicate retrieval cleanup

Another issue found during testing was that the top retrieved results could contain multiple
near-identical chunks from the same document, especially when the user query exactly matched a
sentence in an overlapping chunk.

To improve this:

- retrieval now overfetches more candidates than the final top-k
- a post-retrieval deduplication pass removes near-duplicate results
- adjacent chunks from the same source are treated as duplicates
- very high text-similarity matches from the same source are also collapsed

This makes the final retrieved context less repetitive and leaves more room for distinct evidence
from other chunks or sources.

## GCP Deployment (April 13, 2026)

### Overview

The app was deployed to Google Cloud Platform for remote access and demo purposes.

### Infrastructure

- **Instance name:** `rag-server-b`
- **Zone:** `us-central1-b`
- **Machine type:** `g2-standard-4`
- **GPU:** NVIDIA L4 (24GB VRAM, 300 GB/s bandwidth)
- **Disk:** 100GB pd-balanced (boot disk, preserves ChromaDB across stop/start)
- **Static IP:** `34.68.12.22` (permanent, won't change on restart)
- **App URL:** http://34.68.12.22/

### Stack on Instance

- Docker 29.4.0 with NVIDIA container toolkit
- Ollama (llama3 + nomic-embed-text models downloaded)
- Streamlit on port 8501
- Nginx reverse proxy on port 80 → 8501
- ChromaDB index: **85,913 chunks** pre-built on disk (no need to re-run `ingest.py`)

### Key Fixes Applied During Deployment

- Deep Learning VM image updated from deprecated `common-cu121-ubuntu-2204` to `common-cu128-ubuntu-2204-nvidia-570`
- Switched GPU from T4 (exhausted across all zones) to L4
- Migrated from `us-central1-a` to `us-central1-b` due to zone resource exhaustion
- Fixed `OLLAMA_HOST` env var: container was passing `0.0.0.0:11434` (no `http://` prefix) causing Python client failures — fixed in `docker-startup` to always pass `-e OLLAMA_HOST=http://127.0.0.1:11434`
- Installed Docker and Nginx manually (not pre-installed on the Deep Learning VM image)
- Fixed Windows CRLF line endings on shell scripts after SCP transfer

### Instance Management

To stop the instance (save credits, disk and ChromaDB preserved):
```
gcloud compute instances stop rag-server-b --zone=us-central1-b --project=nlp-26spring
```

To start for demo:
```
gcloud compute instances start rag-server-b --zone=us-central1-b --project=nlp-26spring
```

### Performance Note

Response time on GCP (~52s) is slower than local (~10s). Both the L4 and local RTX 4070 have similar memory bandwidth specs in theory, but the RTX 4070 (504 GB/s GDDR6X) significantly outperforms the L4 (300 GB/s GDDR6) for single-user LLM inference, which is memory-bandwidth bound.

## Suggested Next Steps

The next improvements should be:

1. make indexing safer or incremental
2. strengthen the evaluation set with harder paraphrased and course-like questions
3. add minimal tests for document loading, chunking, and retrieval smoke checks
4. unify Ollama access behind one interface
5. refine prompt grounding and refusal behavior when evidence is weak

## Notes for Future Work

This repository should stay easy to inspect and debug. The value of the project is not in adding
complex abstractions early; it is in making the retrieval path trustworthy enough that the answers
feel grounded in the local documents.

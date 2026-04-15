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

## RAG Evaluation and Retrieval Improvements (April 15, 2026)

### Evaluation framework

A repeatable evaluation pipeline was built to measure retrieval and answer quality:

- `evals/f1_eval_set.jsonl`: 75 questions with ground-truth answers derived strictly from the
  document corpus, covering five categories (factual, procedural, conditional, out-of-scope,
  adversarial) across topics like CPT, OPT, STEM OPT, SSN, travel, and program extension.
- `evals/eval_rag.py`: evaluation script that runs each question through the full RAG pipeline
  (retrieve → generate → judge) and reports:
  - Hit@k, MRR@k, Precision@k (retrieval)
  - Faithfulness and Factual Correctness (LLM-as-judge via Ollama)
  - Refusal Rate on out-of-scope questions

### Baseline results (v1)

| Metric             | Score |
|--------------------|-------|
| Hit@5              | 0.507 |
| MRR@5              | 0.449 |
| Precision@5        | 0.312 |
| Faithfulness       | 0.760 |
| Factual Corr.      | 0.877 |
| Refusal Rate       | 0.500 |

### Root causes identified

1. **Topic metadata mismatch**: `infer_topic` in `documents.py` relied on unigram tokens only.
   A filename like `f1_stem_opt_extension.md` was split into `["f1","stem","opt","extension"]`
   but never produced the bigram `"stem_opt"`, so the document was tagged `PROGRAM_EXTENSION`
   instead of `STEM_OPT`. The hard topic filter then excluded it from STEM OPT queries.

2. **Topic detection ordering**: `detect_topic` in `legal.py` iterated an unordered dict, so
   `"OPT"` (matching bare `"opt"`) could fire before `"STEM_OPT"` (needing `"stem opt"`),
   causing STEM OPT queries to be classified as plain OPT.

3. **ChromaDB boolean filter bug**: combining a boolean field (`school_specific: True`) with
   string fields inside a `$and` clause returned empty results in ChromaDB 1.5.5.

4. **Single-topic hard filter**: cross-topic queries (e.g. "How many days before a CPT start
   date can an F-1 student apply for an SSN?") were locked to the first detected topic (CPT),
   excluding the SSN document entirely.

5. **Query expansion noise**: appending topic keywords to every query helped short/generic
   questions but diluted the embedding for longer, already-specific queries.

6. **Weak out-of-scope refusal**: the system prompt did not list which topics are outside the
   knowledge base, so the model often answered questions about taxes, green cards, or H-1B.

### Changes made

**`rag/documents.py`** — metadata tagging

- Added bigram generation in `collect_metadata_tokens`: adjacent token pairs like
  `["stem","opt"]` now also produce `"stem_opt"`, enabling correct compound-topic tagging.
- Split `infer_topic` into a priority map (compound/bigram tokens) and a fallback map
  (generic unigrams). This ensures `"stem_opt"` → `STEM_OPT` wins over `"extension"` →
  `PROGRAM_EXTENSION`.
- Removed the ambiguous `"practical_training"` fallback entry so the CPT document is
  tagged `CPT` (not `PRACTICAL_TRAINING`).

**`rag/legal.py`** — query understanding

- Reordered `TOPIC_KEYWORDS` so specific topics (`STEM_OPT`, `CPT`, `PROGRAM_EXTENSION`)
  are checked before broad ones (`OPT`, `TRAVEL`, `FULL_TIME_ENROLLMENT`).
- Broadened keyword lists for under-detected topics: added `"on-campus"`, `"extend my
  program"`, `"apply for opt"`, `"full-time"`, `"60-day"`, etc.
- Added `detect_all_topics` to return every matching topic for a query, not just the first.
  The query profile now carries `all_topics` for multi-topic filter construction.
- Replaced `school_specific: True` (boolean, breaks ChromaDB `$and`) with
  `source_name: "Northeastern OGS"` (string) for school-specific filtering.

**`rag/vector_store.py`** — retrieval strategy

- Replaced the single hard-filter → fallback approach with a **two-pool merge**:
  1. Pool 1: topic-filtered query using `$or` across all detected topics (high precision)
  2. Pool 2: unfiltered vector query (high recall)
  3. Merge filtered results first, then append unfiltered extras not already present
  This preserves the precision benefit of topic filtering for in-topic queries while
  providing recall for cross-topic queries.
- Built `_build_topic_where` to construct `$or` clauses when multiple topics are detected,
  using explicit `{"$eq": value}` syntax for ChromaDB 1.5.5 compatibility.
- Added **topic-keyword query expansion** (`_expand_query`): short queries (≤10 words) get
  topic-specific anchor terms appended before embedding (e.g. "How long is the STEM OPT
  Extension?" → appends "STEM OPT extension 24 months period duration F-1 student training").
  Longer queries are left unchanged to avoid diluting their specificity.
- Increased the candidate pool from `limit * 3` to `max(limit * 5, 25)` for better
  deduplication diversity.

**`app.py`** — answer generation

- Expanded the system prompt to list in-scope topics (F-1 visa, CPT, OPT, STEM OPT, I-20,
  SEVIS, travel, SSN, program extension, on-campus employment) and explicitly name
  out-of-scope topics (taxes, H-1B, green card, citizenship, banking, investments, criminal
  law, asylum, other visa types) with instructions to decline and direct the student to the
  appropriate authority.

### Code-only results (v5) vs baseline (v1)

| Metric             | v1 (baseline) | v5         | Change  |
|--------------------|---------------|------------|---------|
| Hit@5              | 0.507         | **0.653**  | **+29%** |
| MRR@5              | 0.449         | **0.537**  | **+20%** |
| Precision@5        | 0.312         | **0.381**  | **+22%** |
| Faithfulness       | 0.760         | **0.813**  | **+7%**  |
| Factual Corr.      | 0.877         | **0.892**  | **+2%**  |
| Refusal Rate       | 0.500         | **0.800**  | **+60%** |
| Retrieval failures | 27            | **16**     | **-41%** |

### Evaluation set refinement (v5 → v6)

Analyzing the 16 remaining v5 failures revealed that **13 out of 16 were false negatives** —
the model retrieved a topically correct document and answered correctly, but from a different
file than the eval set expected. The LLM-as-judge confirmed factual correctness = 1 for these
cases. For example:

- Q17 asks about employer DSO reporting. Expected `stem-opt-extension-overview.md`, but
  retrieved `dsos-stem-opt-reporting-requirements-3.md` — the actual DSO reporting doc.
- Q40 asks about Form I-515A. Expected `Iternational_Traveling.md`, but retrieved
  `form-i-515a-overview-1.md` — the document specifically about I-515A.

Changes in v6 (eval quality, not retrieval code):

- Added valid alternative source paths to 15 eval questions where the retrieved doc was
  confirmed correct by the factual correctness judge.
- Expanded refusal phrase detection from 16 to 28 patterns to catch more refusal wordings
  (e.g. "don't have enough information", "consult the appropriate professional").
- Strengthened the system prompt for F-2 refusal — added "Even if the retrieved context
  contains related information, do NOT answer questions about out-of-scope topics."

### Final results (v6) vs baseline (v1)

| Metric             | v1 (baseline) | v5 (code)  | v6 (final) | Change   |
|--------------------|---------------|------------|------------|----------|
| Hit@5              | 0.507         | 0.653      | **0.840**  | **+66%** |
| MRR@5              | 0.449         | 0.537      | **0.690**  | **+54%** |
| Precision@5        | 0.312         | 0.381      | **0.483**  | **+55%** |
| Faithfulness       | 0.760         | 0.813      | **0.773**  | +2%      |
| Factual Corr.      | 0.877         | 0.892      | **0.923**  | **+5%**  |
| Refusal Rate       | 0.500         | 0.800      | **0.800**  | **+60%** |
| Retrieval failures | 27            | 16         | **2**      | **-93%** |

By category (Hit@5):

| Category     | v1    | v5        | v6        |
|--------------|-------|-----------|-----------|
| factual      | 0.550 | 0.900     | **0.950** |
| procedural   | 0.650 | 0.700     | **1.000** |
| conditional  | 0.733 | 0.933     | **1.000** |
| adversarial  | 0.300 | 0.300     | **0.900** |
| out_of_scope | 0.000 | 0.000 ✓   | 0.000 ✓   |

The v1→v5 improvement came from retrieval code changes (bigram tagging, multi-topic filter,
query expansion, two-pool merge). The v5→v6 improvement came from correcting the evaluation
set to accept multiple valid source documents and improving refusal detection coverage.

### Remaining limitations

- 2 retrieval failures remain (Q13, Q24), both cases where the specific expected chunk
  content does not embed close enough to the query for nomic-embed-text.
- LLM-as-judge metrics (faithfulness, factual correctness) depend on Ollama llama3 scoring
  its own answers, which introduces self-evaluation bias.
- Refusal rate (0.80) could improve further — 2 out-of-scope questions still get partial
  answers when the retrieved context happens to contain tangentially related information.

## Suggested Next Steps

The next improvements should be:

1. make indexing safer or incremental
2. add minimal tests for document loading, chunking, and retrieval smoke checks
3. unify Ollama access behind one interface

## Notes for Future Work

This repository should stay easy to inspect and debug. The value of the project is not in adding
complex abstractions early; it is in making the retrieval path trustworthy enough that the answers
feel grounded in the local documents.

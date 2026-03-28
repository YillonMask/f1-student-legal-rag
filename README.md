# Streamlit LLM Chatbot with Local RAG

This repository runs a local Streamlit + Ollama chatbot in Docker and adds a first-pass retrieval-augmented generation workflow backed by Chroma.

## How to Run

1. Clone this repository
1. Run `./docker-startup build`
1. Run `./docker-startup deploy`
1. Put `.pdf`, `.md`, or `.txt` files into `docs/`
1. Rebuild the vector index with `python ingest.py`
1. Open the Streamlit app on port `8501`

## Run the RAG App Locally

These commands assume:

- Ollama is installed on your machine
- your virtual environment is outside OneDrive
- you are running from this project directory

### PowerShell setup

```powershell
cd "C:\Users\Legion\OneDrive - Northeastern University\6120NLP\6120_lab7\serving-llama"
D:\venvs\serving-llama-rag\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Start Ollama

If Ollama is already running in the background, you do not need to run `ollama serve`.
You can verify the CLI works with:

```powershell
ollama --version
ollama list
```

If you need the full executable path on Windows:

```powershell
& "C:\Users\Legion\AppData\Local\Programs\Ollama\ollama.exe" list
```

### Pull the required models

```powershell
ollama pull llama3
ollama pull nomic-embed-text
```

### Add documents and build the index

Put your source files into `docs/`, then run:

```powershell
python ingest.py
```

Supported file types:

- `.pdf`
- `.md`
- `.txt`

### Launch the app

```powershell
streamlit run app.py
```

Then open:

- `http://localhost:8501`

### Typical update workflow

After changing documents, you do not need to stop Streamlit. Just rerun:

```powershell
python ingest.py
```

and then ask a new question in the app.

## How to Run with GPUs

1. Procure GPU GCP machine with appropriate boot disk and image
1. Clone this repository
1. Run `./docker-startup build`
1. Follow [instructions](https://hub.docker.com/r/ollama/ollama) to install with apt
1. Run `./docker-startup deploy-gpu`

## RAG Workflow

1. Add documents to `docs/`
1. Run `python ingest.py`
1. Ask questions in the Streamlit chat UI
1. Review the retrieved source snippets shown with each answer

The first pass intentionally uses a fixed local document folder. There is no upload UI yet.

## Northeastern Immigration RAG Scope

This repo can be used as a narrow legal-information assistant for Northeastern University
international students, primarily F-1 topics. A good v1 source mix is:

- Northeastern OGS guidance
- USCIS
- SEVP/ICE
- travel.state.gov

Keep the scope narrow. Avoid indexing general-purpose immigration law materials unless they
directly support student workflows.

### Recommended `docs/` layout

```text
docs/
  northeastern_ogs/
    f1/
      opt/
      stem_opt/
      cpt/
      travel/
      enrollment/
      i20/
      transfer/
      extension/
  uscis/
    f1/
      opt/
      stem_opt/
      employment/
      forms/
  sevp_ice/
    f1/
      travel/
      enrollment/
      sevis/
      employment/
  state_gov/
    f1/
      visa/
      travel/
  regulations/
    f1/
```

Folder names are used as default metadata during ingestion. For example,
`docs/northeastern_ogs/f1/opt/post_completion_opt.md` will be tagged as:

- `source_name=Northeastern OGS`
- `school_specific=true`
- `visa_type=F-1`
- `topic=OPT`

### Optional frontmatter for `.md` and `.txt`

You can override or enrich metadata with a simple frontmatter block:

```md
---
doc_title: OGS Post-Completion OPT
topic: OPT
subtopic: POST_COMPLETION
source_name: Northeastern OGS
school_specific: true
effective_date: 2026-01-15
last_updated: 2026-03-01
url: https://example.edu/ogs/opt
---
```

### Current retrieval behavior

The app now performs metadata-aware retrieval before similarity search. In v1 it:

- assumes `F-1` if the query does not specify a visa type
- hard-filters to Northeastern University content scope
- detects common student topics such as `CPT`, `OPT`, `STEM_OPT`, `TRAVEL`, and `I20`
- prefers school-specific chunks when the query mentions OGS, advisors, or Northeastern

If a strict topic or school filter returns no chunks, retrieval falls back to a broader
Northeastern + visa-type search.

## Import WikiText-103 for Scale Testing

If you want a larger open corpus to quickly reach around 10k chunks, this repo includes a
WikiText-103 importer.

1. Install dependencies with `pip install -r requirements.txt`
1. Run `python import_wikitext.py --target-chunks 10000 --overwrite`
1. Rebuild the vector index with `python ingest.py`

By default the importer writes `.txt` files into `docs/wikitext-103/` and stops once the
estimated chunk count reaches the requested target.

## Retrieval Evaluation

This repo also includes a simple retrieval-only evaluation loop for the imported WikiText corpus.

1. Import WikiText documents with `python import_wikitext.py --target-chunks 10000 --overwrite`
1. Build the eval set with `python build_wikitext_eval.py --limit 200`
1. Rebuild the index with `python ingest.py`
1. Run retrieval evaluation with `python eval_retrieval.py --top-k 4`

The current metric is whether the expected source file is retrieved in the top-k results.
This is a lightweight baseline for comparing chunking and retrieval changes over time.

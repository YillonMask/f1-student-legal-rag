# Retrieval Eval Files

This directory stores retrieval evaluation sets for the local RAG app.

Current workflow:

1. import WikiText documents with `python import_wikitext.py`
2. generate a retrieval eval set with `python build_wikitext_eval.py`
3. rebuild the index with `python ingest.py`
4. run retrieval evaluation with `python eval_retrieval.py`

The generated JSONL file stores one test case per line. Each case currently checks whether
retrieval returns the expected source document in the top-k results.

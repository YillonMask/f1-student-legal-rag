from __future__ import annotations

import json
from urllib import request
from urllib.error import URLError

from rag.config import settings


class OllamaAPIError(RuntimeError):
    """Raised when the local Ollama server cannot fulfill a request."""


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    payload = {"model": settings.embedding_model, "input": texts}
    response = _post_json("/api/embed", payload)
    embeddings = response.get("embeddings")
    if not embeddings:
        raise OllamaAPIError("Ollama did not return embeddings for the requested texts.")
    return embeddings


def _post_json(path: str, payload: dict) -> dict:
    url = f"{settings.ollama_host}{path}"
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=body, headers={"Content-Type": "application/json"})

    try:
        with request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except URLError as exc:
        raise OllamaAPIError(
            f"Could not reach Ollama at {settings.ollama_host}. Is `ollama serve` running?"
        ) from exc

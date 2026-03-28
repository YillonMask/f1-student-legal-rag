from __future__ import annotations

import argparse
import re
from pathlib import Path

from rag.config import settings
from rag.documents import Document, chunk_documents, split_plaintext_sections

try:
    from datasets import load_dataset
except ImportError as exc:  # pragma: no cover - dependency is optional at import time
    load_dataset = None
    DATASETS_IMPORT_ERROR = exc
else:
    DATASETS_IMPORT_ERROR = None


TITLE_PATTERN = re.compile(r"^=\s+(.+?)\s+=$")
NON_FILENAME_CHARS = re.compile(r"[^a-z0-9]+")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import a subset of WikiText-103 into the local docs/ folder."
    )
    parser.add_argument(
        "--split",
        default="train",
        choices=["train", "validation", "test"],
        help="Dataset split to import from.",
    )
    parser.add_argument(
        "--target-chunks",
        type=int,
        default=10_000,
        help="Stop importing once the estimated chunk count reaches this value.",
    )
    parser.add_argument(
        "--max-articles",
        type=int,
        default=2_000,
        help="Safety cap on the number of articles written to disk.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=settings.documents_dir / "wikitext-103",
        help="Directory where imported .txt files will be written.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Delete existing imported .txt files in the output directory before writing.",
    )
    return parser.parse_args()


def require_datasets() -> None:
    if load_dataset is None:
        raise RuntimeError(
            "The `datasets` package is required for WikiText import. "
            "Install dependencies with `pip install -r requirements.txt`."
        ) from DATASETS_IMPORT_ERROR


def main() -> None:
    args = parse_args()
    require_datasets()

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    if args.overwrite:
        for path in output_dir.glob("*.txt"):
            path.unlink()

    dataset = load_dataset("Salesforce/wikitext", "wikitext-103-v1", split=args.split)
    articles = iter_articles(dataset["text"])

    imported_articles = 0
    estimated_chunks = 0
    written_files: list[Path] = []

    for article_index, article in enumerate(articles, start=1):
        if imported_articles >= args.max_articles or estimated_chunks >= args.target_chunks:
            break

        title = article["title"]
        body = article["body"]
        if not body.strip():
            continue

        destination = build_output_path(output_dir, article_index, title)
        destination.write_text(f"{title}\n\n{body}\n", encoding="utf-8")
        written_files.append(destination)
        imported_articles += 1
        estimated_chunks += estimate_chunks(destination, title, body)

    print(
        "Imported "
        f"{imported_articles} WikiText articles into {output_dir} "
        f"with an estimated {estimated_chunks} chunks."
    )
    print("Run `python ingest.py` next to rebuild the Chroma index.")


def iter_articles(lines: list[str]):
    title: str | None = None
    body_lines: list[str] = []

    for raw_line in lines:
        line = raw_line.strip()
        title_match = TITLE_PATTERN.match(line)
        if title_match:
            if title and body_lines:
                body = normalize_article_body(body_lines)
                if body:
                    yield {"title": title, "body": body}
            title = title_match.group(1)
            body_lines = []
            continue

        if title is None or not line:
            continue
        body_lines.append(raw_line.rstrip())

    if title and body_lines:
        body = normalize_article_body(body_lines)
        if body:
            yield {"title": title, "body": body}


def normalize_article_body(lines: list[str]) -> str:
    text = "\n".join(line.strip() for line in lines if line.strip())
    text = text.replace(" @-@ ", "-")
    text = text.replace(" @,@ ", ",")
    text = text.replace(" @.@ ", ".")
    return text.strip()


def build_output_path(output_dir: Path, article_index: int, title: str) -> Path:
    slug = NON_FILENAME_CHARS.sub("-", title.lower()).strip("-")
    slug = slug[:80] or f"article-{article_index}"
    return output_dir / f"{article_index:05d}-{slug}.txt"


def estimate_chunks(path: Path, title: str, body: str) -> int:
    document = Document(
        path=path,
        sections=split_plaintext_sections(f"{title}\n\n{body}"),
    )
    return len(chunk_documents([document]))


if __name__ == "__main__":
    main()

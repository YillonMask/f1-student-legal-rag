from __future__ import annotations

import argparse
import json
from pathlib import Path

from rag.config import settings


QUESTION_TEMPLATES = [
    "What is {title}?",
    "Give a short description of {title}.",
    "What topic does the document about {title} cover?",
    "Summarize the article titled {title}.",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a retrieval evaluation set from imported WikiText files."
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=settings.documents_dir / "wikitext-103",
        help="Directory containing imported WikiText .txt files.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evals") / "wikitext_retrieval_eval.jsonl",
        help="Where to write the generated JSONL eval set.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=200,
        help="Maximum number of evaluation examples to generate.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    docs_dir = args.docs_dir
    if not docs_dir.exists():
        raise RuntimeError(
            f"Docs directory `{docs_dir}` does not exist. Run `python import_wikitext.py` first."
        )

    output_path = args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cases: list[dict[str, str]] = []
    root = settings.documents_dir.resolve()

    for index, path in enumerate(sorted(docs_dir.glob("*.txt")), start=1):
        if len(cases) >= args.limit:
            break

        title = extract_title(path)
        if not title:
            continue

        relative_source = path.resolve().relative_to(root).as_posix()
        template = QUESTION_TEMPLATES[(index - 1) % len(QUESTION_TEMPLATES)]
        cases.append(
            {
                "id": f"wikitext-{index:04d}",
                "question": template.format(title=title),
                "expected_source": relative_source,
                "expected_title": title,
            }
        )

    with output_path.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case) + "\n")

    print(f"Wrote {len(cases)} evaluation cases to {output_path}.")


def extract_title(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        title = line.strip()
        if title:
            return title
    return None


if __name__ == "__main__":
    main()

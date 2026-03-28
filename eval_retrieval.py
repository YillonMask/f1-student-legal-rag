from __future__ import annotations

import argparse
import json
from pathlib import Path

from rag.vector_store import VectorStoreNotReady, retrieve_context


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run retrieval-only evaluation against the local Chroma index."
    )
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("evals") / "wikitext_retrieval_eval.jsonl",
        help="Path to the JSONL evaluation set.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=4,
        help="Number of retrieved chunks to inspect for each question.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional limit on the number of eval cases to run.",
    )
    parser.add_argument(
        "--show-failures",
        type=int,
        default=10,
        help="How many failing examples to print.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cases = load_cases(args.eval_file, args.limit)

    if not cases:
        raise RuntimeError(f"No evaluation cases found in `{args.eval_file}`.")

    hits = 0
    reciprocal_rank_total = 0.0
    failures: list[dict[str, object]] = []

    for case in cases:
        try:
            results = retrieve_context(case["question"], top_k=args.top_k)
        except VectorStoreNotReady as exc:
            raise RuntimeError(str(exc)) from exc

        matched_rank = find_expected_rank(results, case["expected_source"])
        if matched_rank is not None:
            hits += 1
            reciprocal_rank_total += 1.0 / matched_rank
        else:
            failures.append(
                {
                    "id": case["id"],
                    "question": case["question"],
                    "expected_source": case["expected_source"],
                    "retrieved_sources": [result["source"] for result in results],
                }
            )

    total = len(cases)
    hit_rate = hits / total
    mrr = reciprocal_rank_total / total

    print(f"Cases: {total}")
    print(f"Hit@{args.top_k}: {hits}/{total} = {hit_rate:.3f}")
    print(f"MRR@{args.top_k}: {mrr:.3f}")

    if failures and args.show_failures > 0:
        print("\nSample failures:")
        for failure in failures[: args.show_failures]:
            print(json.dumps(failure, ensure_ascii=True))


def load_cases(path: Path, limit: int | None) -> list[dict[str, str]]:
    if not path.exists():
        raise RuntimeError(
            f"Eval file `{path}` does not exist. Run `python build_wikitext_eval.py` first."
        )

    cases: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            cases.append(json.loads(line))
            if limit is not None and len(cases) >= limit:
                break
    return cases


def find_expected_rank(results: list[dict], expected_source: str) -> int | None:
    for index, result in enumerate(results, start=1):
        if result.get("source") == expected_source:
            return index
    return None


if __name__ == "__main__":
    main()

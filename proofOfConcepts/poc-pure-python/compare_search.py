"""Compare vector and hybrid SEARCH on questions with expected source URLs. No AI model calls, no cost.

python compare_search.py ../poc-managed/testset_draft.jsonl      (default: the shared test set)
"""
import json
import sys

from config import settings
from retrieve import retrieve

DEPTH = 20  # how deep we look for the right page; the AI model only gets the first top_k chunks


def rank_of_right_page(question: str, expected: set[str], hybrid: bool) -> int | None:
    """Position of the first chunk that comes from an expected page (1 = best), or None if not in DEPTH."""
    hits = retrieve(question, k=DEPTH, hybrid=hybrid)["hits"]
    return next((i for i, h in enumerate(hits, 1) if h["url"] in expected), None)


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else settings.testset_path
    with open(path, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    cases = [c for c in cases if c.get("source_urls") and not c.get("should_refuse")]
    if not cases:
        raise SystemExit(f"No questions with source_urls in {path}")

    ranks: dict[str, list[int | None]] = {"vector": [], "hybrid": []}
    print(f"{'id':6}{'vector':>8}{'hybrid':>8}   rank of the first chunk from a right page ('-' = not in top {DEPTH})")
    for c in cases:
        for mode in ranks:
            ranks[mode].append(rank_of_right_page(c["question"], set(c["source_urls"]), mode == "hybrid"))
        print(f"{c['id']:6}{ranks['vector'][-1] or '-':>8}{ranks['hybrid'][-1] or '-':>8}   {c['question'][:70]}")

    print(f"\n{len(cases)} questions{'vector':>14}{'hybrid':>10}")
    for k in (1, 3, settings.top_k):
        found = {m: sum(r is not None and r <= k for r in rs) for m, rs in ranks.items()}
        print(f"right page in top {k:<6}{found['vector']:>11}{found['hybrid']:>10}")
    # MRR (mean reciprocal rank): average of 1/rank; 1.0 = right page always first
    mrr = {m: sum(1 / r for r in rs if r) / len(rs) for m, rs in ranks.items()}
    print(f"{'MRR':24}{mrr['vector']:>11.2f}{mrr['hybrid']:>10.2f}")


if __name__ == "__main__":
    main()

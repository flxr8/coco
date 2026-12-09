"""Run the shared test set through the managed pipeline. Same CSV columns and summary as the pure-Python PoC.

python evaluate.py
python evaluate.py --testset testset_draft.jsonl
Writes results/results-<time>.csv (empty `correct` column for manual review: yes / partly / no) and a summary.
"""
import argparse
import csv
import json
import statistics
from datetime import datetime
from pathlib import Path

from config import settings
from generate import answer_question

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def evaluate_one(case: dict) -> dict:
    expected = set(case.get("source_urls") or [])
    try:
        result = answer_question(case["question"])
    except Exception as exc:  # e.g. rate limit: record it and continue
        return {"id": case["id"], "mode": "managed", "error": repr(exc)}
    d = result["debug"]
    cited = [s["url"] for s in result["sources"]]
    retrieved = {h["url"] for h in d["hits"]}
    usage = d["usage"] or {}
    should = case.get("should_refuse", False)
    return {
        "id": case["id"], "mode": "managed", "language": case.get("language"),
        "question": case["question"], "answer": result["answer"],
        "cited_urls": " ".join(cited), "expected_urls": " ".join(sorted(expected)),
        "retrieved_expected": bool(expected & retrieved) if expected else "",
        "cited_expected": bool(expected & set(cited)) if expected else "",
        "refused": result["refused"], "should_refuse": should, "refusal_correct": result["refused"] == should,
        "refused_by": d["refused_by"] or "", "best_similarity": d["best_similarity"],
        "latency_s": d["latency_s"], "model_s": "",  # one combined call: retrieval and answer can't be timed apart
        "input_tokens": usage.get("input_tokens", ""), "output_tokens": usage.get("output_tokens", ""),
        "correct": "", "error": "",
    }


def rate(rows: list[dict], key: str) -> str:
    values = [r[key] for r in rows if r.get(key) != ""]
    return f"{sum(values)}/{len(values)}" if values else "n/a (no expected URLs in test set)"


def summarise(rows: list[dict]) -> str:
    ok = [r for r in rows if not r.get("error")]
    answerable = [r for r in ok if not r["should_refuse"]]
    lines = [f"== managed ({len(ok)} questions, {len(rows) - len(ok)} errors)",
             f"   correct refusal:      {rate(ok, 'refusal_correct')}   "
             f"(by threshold {sum(r['refused_by'] == 'threshold' for r in ok)}, by model {sum(r['refused_by'] == 'model' for r in ok)})",
             f"   right chunk retrieved: {rate(answerable, 'retrieved_expected')}",
             f"   right source cited:    {rate(answerable, 'cited_expected')}"]
    if ok:
        lines.append(f"   total time per question: mean {statistics.mean(r['latency_s'] for r in ok):.1f} s")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--testset", default=str(settings.testset_path))
    args = parser.parse_args()
    with open(args.testset, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    print(f"{len(cases)} test questions, model {settings.model}, top_k {settings.top_k}, threshold {settings.min_score}")
    rows = []
    for n, case in enumerate(cases, 1):
        row = evaluate_one(case)
        rows.append(row)
        print(f"[managed {n}/{len(cases)}] {case['id']}: "
              f"{row.get('error') or ('refused by ' + row['refused_by'] if row['refused'] else 'answered')}")
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"results-{datetime.now():%Y%m%d-%H%M}.csv"
    first_ok = next((r for r in rows if not r.get("error")), None)
    columns = list(first_ok.keys()) if first_ok else ["id", "mode", "error"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, restval="")
        writer.writeheader()
        writer.writerows(rows)
    summary = summarise(rows)
    print(f"\n{summary}\n\nResults: {path}")
    path.with_suffix(".summary.txt").write_text(summary + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

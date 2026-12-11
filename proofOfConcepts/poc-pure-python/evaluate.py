"""Run the shared test set through the pipeline, in vector-only and hybrid mode.

python evaluate.py                 both modes
python evaluate.py --mode hybrid   one mode
python evaluate.py --mode hybrid --ids q003 q011   only these questions (e.g. to redo failed ones)

Writes results/results-<time>.csv (one row per question and mode, with an empty `correct` column for
manual review) and prints a summary per mode. Every answer is also logged like an ask.py request.
"""
import argparse
import csv
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from config import settings
from generate import answer_question
from request_log import write_log

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def evaluate_one(case: dict, hybrid: bool) -> dict:
    expected = set(case.get("source_urls") or [])
    try:
        result = answer_question(case["question"], hybrid=hybrid)
    except Exception as exc:  # e.g. rate limit: record it and continue with the next question
        return {"id": case["id"], "mode": "hybrid" if hybrid else "vector", "error": repr(exc)}
    write_log(case["question"], result)
    d = result["debug"]
    cited = [s["url"] for s in result["sources"]]
    retrieved = {h["url"] for h in d["hits"]}
    usage = d["usage"] or {}
    return {
        "id": case["id"], "mode": "hybrid" if hybrid else "vector", "language": case.get("language"),
        "question": case["question"], "answer": result["answer"],
        "cited_urls": " ".join(cited), "expected_urls": " ".join(sorted(expected)),
        # automatic checks; empty when the test case has no expected URLs
        "retrieved_expected": bool(expected & retrieved) if expected else "",  # was a right chunk sent to the model?
        "cited_expected": bool(expected & set(cited)) if expected else "",      # ...and did the answer cite it?
        "refused": result["refused"], "should_refuse": case.get("should_refuse", False),
        "refusal_correct": result["refused"] == case.get("should_refuse", False),
        "refused_by": d["refused_by"] or "", "best_similarity": d["best_similarity"],
        "latency_s": d["latency_s"], "model_s": d.get("model_s") or "",
        "input_tokens": usage.get("input_tokens", ""), "output_tokens": usage.get("output_tokens", ""),
        "correct": "",  # filled in by hand: yes / partly / no
        "error": "",
    }


def rate(rows: list[dict], key: str) -> str:
    values = [r[key] for r in rows if r.get(key) != ""]
    return f"{sum(values)}/{len(values)}" if values else "n/a (no expected URLs in test set)"


def summarise(mode: str, rows: list[dict]) -> str:
    ok = [r for r in rows if not r.get("error")]
    answered = [r for r in ok if not r["should_refuse"]]  # source checks only make sense for answerable questions
    model_times = [r["model_s"] for r in ok if r["model_s"] != ""]
    lines = [
        f"== {mode} ({len(ok)} questions, {len(rows) - len(ok)} errors)",
        f"   correct refusal:      {rate(ok, 'refusal_correct')}   "
        f"(by threshold {sum(r['refused_by'] == 'threshold' for r in ok)}, by model {sum(r['refused_by'] == 'model' for r in ok)}, "
        f"no valid sources {sum(r['refused_by'] == 'no valid sources' for r in ok)})",
        f"   right chunk retrieved: {rate(answered, 'retrieved_expected')}",
        f"   right source cited:    {rate(answered, 'cited_expected')}",
        f"   total time per question: mean {statistics.mean(r['latency_s'] for r in ok):.1f} s"
        if ok else "   no successful questions",
    ]
    if model_times:
        lines.append(f"   AI model time: mean {statistics.mean(model_times):.1f} s, "
                     f"min {min(model_times):.1f} s, max {max(model_times):.1f} s")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["vector", "hybrid", "both"], default="both")
    parser.add_argument("--ids", nargs="+", help="only these question ids")
    parser.add_argument("--max-errors", type=int, default=1,
                        help="stop after this many errors in a row (failed calls can count towards a daily quota)")
    parser.add_argument("--pause", type=float, default=15,
                        help="minimum seconds between AI model calls (free tiers also limit calls per minute)")
    args = parser.parse_args()
    modes = [False, True] if args.mode == "both" else [args.mode == "hybrid"]

    with open(settings.testset_path, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    if args.ids:
        cases = [c for c in cases if c["id"] in args.ids]
    print(f"{len(cases)} test questions, model {settings.llm_model}, top_k {settings.top_k}, "
          f"threshold {settings.min_score}")

    rows = []
    errors_in_a_row = 0
    for hybrid in modes:
        for n, case in enumerate(cases, 1):
            if errors_in_a_row >= args.max_errors:
                break
            start = time.perf_counter()
            row = evaluate_one(case, hybrid)
            rows.append(row)
            errors_in_a_row = errors_in_a_row + 1 if row["error"] else 0
            status = row["error"] or (f"refused by {row['refused_by']}" if row["refused"] else "answered")
            print(f"[{'hybrid' if hybrid else 'vector'} {n}/{len(cases)}] {case['id']}: {status}", flush=True)
            called_model = row["error"] or row["refused_by"] != "threshold"
            if called_model and n < len(cases):
                time.sleep(max(0, args.pause - (time.perf_counter() - start)))
    if errors_in_a_row >= args.max_errors:
        print(f"Stopped after {args.max_errors} error(s) in a row.")
    failed = [r["id"] for r in rows if r["error"]]
    missing = [c["id"] for c in cases if c["id"] not in {r["id"] for r in rows}]
    if failed or missing:
        print("Redo later with: --ids " + " ".join(dict.fromkeys(failed + missing)))

    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"results-{datetime.now():%Y%m%d-%H%M}.csv"
    columns = list(next(r for r in rows if not r.get("error")).keys()) if any(not r.get("error") for r in rows) \
        else ["id", "mode", "error"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel shows ¿, é, € correctly
        writer = csv.DictWriter(f, fieldnames=columns, restval="")
        writer.writeheader()
        writer.writerows(rows)

    summary = "\n".join(summarise(m, [r for r in rows if r["mode"] == m]) for m in ("vector", "hybrid")
                        if any(r["mode"] == m for r in rows))
    print(f"\n{summary}\n\nResults: {path}")
    path.with_suffix(".summary.txt").write_text(summary + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

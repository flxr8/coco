"""Turn an evaluation CSV into a readable Markdown report next to it.

python format_results.py                              newest run
python format_results.py results/results-....csv      a specific run
"""
import csv
import re
import sys
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def outcome(row: dict) -> str:
    if row.get("error"):
        return "error"
    if row["refused"] == "True":
        return f"refused ({row['refused_by']})"
    return "answered"


def tidy(answer: str) -> str:
    """Put list items on their own lines, with an empty line before and after each list."""
    answer = re.sub(r"\s*•\s*", "\n- ", answer)
    answer = re.sub(r"(?<=[.:;\])]) +(?=\d{1,2}\. [A-ZÀ-Ý])", "\n", answer)
    answer = re.sub(r"\s*(\d)\ufe0f?\u20e3\s*", r"\n\1. ", answer)  # keycap emoji 1️⃣ -> 1.
    lines: list[str] = []
    previous_is_item = None
    for line in filter(None, (part.strip() for part in answer.split("\n"))):
        is_item = bool(re.match(r"(- |\d{1,2}\. )", line))
        if previous_is_item is not None and not (is_item and previous_is_item):
            lines.append("")
        lines.append(line)
        previous_is_item = is_item
    return "\n".join(lines)


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(RESULTS_DIR.glob("results-*.csv"))
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    modes = list(dict.fromkeys(r["mode"] for r in rows))
    by_question: dict[str, dict[str, dict]] = {}
    for r in rows:
        by_question.setdefault(r["id"], {})[r["mode"]] = r

    lines = [f"# Evaluation {path.stem.removeprefix('results-')}", ""]
    summary = path.with_suffix(".summary.txt")
    if summary.exists():
        lines += ["```", summary.read_text(encoding="utf-8").strip(), "```", ""]

    lines += ["## Overview", "", "| | Question | " + " | ".join(modes) + " |", "| --- " * (len(modes) + 2) + "|"]
    for qid, found in by_question.items():
        question = next((r["question"] for r in found.values() if r.get("question")), "")
        cells = [outcome(found[m]) if m in found else "-" for m in modes]
        lines.append(f"| [{qid}](#{qid}) | {question} | " + " | ".join(cells) + " |")

    lines += ["", "## Answers"]
    for qid, found in by_question.items():
        question = next((r["question"] for r in found.values() if r.get("question")), "")
        lines += ["", f"### {qid}", "", f"**{question}**"]
        for mode, r in found.items():
            lines += ["", f"#### {mode}: {outcome(r)}", ""]
            if r.get("error"):
                lines.append(r["error"])
                continue
            lines.append(tidy(r["answer"]))
            urls = r["cited_urls"].split()
            if urls:
                lines += ["", "Sources:", ""] + [f"{i}. <{u}>" for i, u in enumerate(urls, 1)]
            details = f"best similarity {r['best_similarity']}"
            if r["model_s"]:
                details += f", model time {r['model_s']} s"
            lines += ["", f"*{details}*"]

    out = path.with_suffix(".md")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {out}")


if __name__ == "__main__":
    main()

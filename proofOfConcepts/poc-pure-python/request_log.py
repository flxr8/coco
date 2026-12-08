"""One JSON line per question in logs/requests-YYYY-MM-DD.jsonl: everything needed to explain an answer.

The log holds the user's question. For the prototype that's fine (logs/ is git-ignored); in the product,
questions can contain personal data, so they'd need a retention limit or scrubbing.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from config import settings


def write_log(question: str, result: dict) -> Path:
    now = datetime.now(timezone.utc)
    debug = result["debug"]
    entry = {
        "time": now.isoformat(timespec="seconds"),
        # the settings that produced this answer, so runs with different settings can be compared
        "settings": {"embedding_model": settings.embedding_model, "llm_model": settings.llm_model,
                     "reasoning_effort": settings.llm_reasoning_effort, "hybrid": debug["hybrid"],
                     "top_k": settings.top_k, "min_score": settings.min_score},
        "question": question,
        # 1. retrieval: which chunks, how similar, found by which search
        "hits": debug["hits"],
        "best_similarity": debug["best_similarity"],
        # 2. generation: exactly what the model saw and said
        "prompt": debug.get("prompt"),
        "raw_reply": debug.get("raw_reply"),
        # 3. what the user got
        "answer": result["answer"],
        "sources": [s["url"] for s in result["sources"]],
        "refused": result["refused"],
        "refused_by": debug["refused_by"],
        # 4. cost and speed
        "usage": debug["usage"],
        "model_s": debug.get("model_s"),
        "latency_s": debug["latency_s"],
    }
    path = settings.log_dir / f"requests-{now:%Y-%m-%d}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return path

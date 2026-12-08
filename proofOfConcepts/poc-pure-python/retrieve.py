"""Answering flow, part 1: find the chunks that best match a question.

Vector search (meaning), keyword search (exact words), merged with Reciprocal Rank Fusion, plus a refusal threshold.
Try:  python retrieve.py "How do I get a BSN?"
"""
import sys

from config import settings
from db import connect
from embed import embed_query

CANDIDATES = 20  # how many results each search contributes before fusion

# Every hit carries its vector similarity (1 - cosine distance), also keyword hits: used for the threshold and logs.
COLUMNS = "id, doc_id, url, title, section, modified, text, 1 - (embedding <=> %(q)s) AS similarity"

VECTOR_SQL = f"SELECT {COLUMNS} FROM chunks ORDER BY embedding <=> %(q)s LIMIT %(n)s"

# plainto_tsquery turns the question into stemmed words joined by AND ('regist' & 'address' & 'hagu').
# We swap AND for OR, so a chunk doesn't need *every* word; ts_rank then favours chunks matching more of them.
# Note: ts_rank ignores how rare a word is ('hagu' is in 467 chunks, 'bsn' in few); BM25 would weigh that.
KEYWORD_SQL = f"""
SELECT {COLUMNS}, ts_rank(tsv, query) AS keyword_score
FROM chunks, to_tsquery('english', replace(plainto_tsquery('english', %(question)s)::text, ' & ', ' | ')) AS query
WHERE tsv @@ query
ORDER BY keyword_score DESC
LIMIT %(n)s
"""


def _fetch(conn, sql: str, params: dict) -> list[dict]:
    cur = conn.execute(sql, params)
    columns = [c.name for c in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def rrf(*ranked_lists: list[dict], k: int = settings.rrf_k) -> list[dict]:
    """Reciprocal Rank Fusion: score = sum of 1 / (k + rank) over the lists a chunk appears in."""
    fused: dict[str, dict] = {}
    for list_no, hits in enumerate(ranked_lists):
        for rank, hit in enumerate(hits, 1):
            entry = fused.setdefault(hit["id"], {**hit, "rrf": 0.0, "ranks": [None] * len(ranked_lists)})
            entry["rrf"] += 1 / (k + rank)
            entry["ranks"][list_no] = rank  # kept for transparency: where did this chunk come from?
    return sorted(fused.values(), key=lambda h: h["rrf"], reverse=True)


def retrieve(question: str, k: int | None = None, hybrid: bool | None = None) -> dict:
    """Returns {"hits": best chunks, "best_similarity": float, "refused": bool}."""
    k = k or settings.top_k
    hybrid = settings.hybrid if hybrid is None else hybrid
    params = {"q": embed_query(question), "question": question, "n": CANDIDATES}
    with connect() as conn:
        vector_hits = _fetch(conn, VECTOR_SQL, params)
        hits = rrf(vector_hits, _fetch(conn, KEYWORD_SQL, params)) if hybrid else vector_hits
    best = vector_hits[0]["similarity"] if vector_hits else 0.0
    # Rough first filter: if nothing is even close in meaning, don't bother the AI model.
    return {"hits": hits[:k], "best_similarity": best, "refused": best < settings.min_score}


def show(question: str, result: dict, label: str) -> None:
    flag = "REFUSE" if result["refused"] else "ok"
    print(f"\n=== [{label}] {question}   (best similarity {result['best_similarity']:.3f} -> {flag})")
    for rank, h in enumerate(result["hits"], 1):
        origin = f"  vec#{h['ranks'][0] or '-'} kw#{h['ranks'][1] or '-'}" if "ranks" in h else ""
        print(f"{rank}. {h['similarity']:.3f}{origin:16} {h['text'].split(chr(10), 1)[0][:80]}")


if __name__ == "__main__":
    questions = sys.argv[1:] or [
        "How do I get a BSN?",
        "Can I log in with DigiD from abroad?",
        "How much does an MVV application cost?",
        "What is the best pizza restaurant in The Hague?",
    ]
    for question in questions:
        show(question, retrieve(question, hybrid=False), "vector")
        show(question, retrieve(question, hybrid=True), "hybrid")

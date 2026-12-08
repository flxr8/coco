"""Indexing flow: chunks.jsonl -> embeddings -> database.  Run:  python ingest.py

Re-runnable: rows are upserted on `id`, so running it again updates instead of duplicating.
"""
import json
import time

from config import settings
from db import connect, create_schema
from embed import embed_documents

UPSERT = """
INSERT INTO chunks (id, doc_id, url, title, section, language, modified, text, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (id) DO UPDATE SET
    doc_id = EXCLUDED.doc_id, url = EXCLUDED.url, title = EXCLUDED.title, section = EXCLUDED.section,
    language = EXCLUDED.language, modified = EXCLUDED.modified, text = EXCLUDED.text,
    embedding = EXCLUDED.embedding
"""

# HNSW: a graph that links every vector to its nearest neighbours, so a search can walk towards the
# closest vectors instead of comparing the question with every row. vector_cosine_ops = index for the <=> operator.
HNSW_INDEX = "CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)"

# Keyword search (Step 6): stemmed words without filler words, using the chunk's own language rules.
FILL_TSV = """
UPDATE chunks SET tsv = to_tsvector(
    CASE language WHEN 'nl' THEN 'dutch' ELSE 'english' END::regconfig, text)
"""
# GIN: an "inverted index", word -> list of chunks containing it (like the index at the back of a book).
GIN_INDEX = "CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv)"


def load_chunks() -> list[dict]:
    with open(settings.chunks_path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main() -> None:
    create_schema()
    chunks = load_chunks()
    print(f"{len(chunks)} chunks from {settings.chunks_path}")

    start = time.perf_counter()
    vectors = embed_documents([c["text"] for c in chunks])  # the text already starts with "title - section"
    print(f"Embedded in {time.perf_counter() - start:.0f} s")

    rows = [
        (c["id"], c["doc_id"], c["url"], c["title"], c.get("section") or None, c["language"],
         c.get("modified") or None, c["text"], vector)
        for c, vector in zip(chunks, vectors)
    ]
    start = time.perf_counter()
    with connect() as conn:
        with conn.transaction():  # all rows or none: no half-filled table if something fails
            conn.cursor().executemany(UPSERT, rows)
            conn.execute(FILL_TSV)
        conn.execute(HNSW_INDEX)
        conn.execute(GIN_INDEX)
        total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    print(f"Stored and indexed in {time.perf_counter() - start:.1f} s; {total} rows in the chunks table")


if __name__ == "__main__":
    main()

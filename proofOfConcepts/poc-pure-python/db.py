"""Database connection and the chunks table.  Run once:  python db.py"""
import psycopg
from pgvector.psycopg import register_vector

from config import settings

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS chunks (
    id        text PRIMARY KEY,          -- e.g. 'govnl-28d0881d63fb#0', the same id as in chunks.jsonl
    doc_id    text NOT NULL,
    url       text NOT NULL,             -- what we cite
    title     text NOT NULL,
    section   text,
    language  text NOT NULL,             -- needed to pick the full-text config (Step 6)
    modified  date,                      -- the date we show next to a citation
    text      text NOT NULL,             -- what the AI model reads
    embedding vector({settings.embedding_dims}),  -- meaning of the text, for semantic search
    tsv       tsvector                   -- normalised words of the text, for keyword search
);
"""


def connect() -> psycopg.Connection:
    conn = psycopg.connect(settings.database_url, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")  # must exist before register_vector
    register_vector(conn)  # lets us pass/receive Python lists/numpy arrays as vector values
    return conn


def create_schema() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)
        version = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[0]
        dims = conn.execute(
            "SELECT atttypmod FROM pg_attribute WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
        ).fetchone()[0]
    print(f"pgvector {version}; chunks.embedding has {dims} dimensions (config: {settings.embedding_dims})")
    if dims != settings.embedding_dims:
        raise SystemExit("Mismatch: the table was made for another embedding model. Drop it and rebuild.")


if __name__ == "__main__":
    create_schema()

"""Step 1: upload the shared dataset to a managed OpenAI vector store (the "just upload your data" part).

python upload.py                    one file per page (documents.jsonl); OpenAI does the chunking  <- how a managed system is meant to be used
python upload.py --source chunks    one file per shared chunk (chunks.jsonl), so chunking matches the other PoCs
python upload.py --limit 20         quick trial with 20 files first (cheap)

Every file carries the page's url / title / source / language / modified as attributes, so answers can cite them.
Writes state.json (vector store id + file name -> page info). Re-running creates a NEW store; delete old ones in the
OpenAI dashboard to avoid storage costs.
"""
import argparse
import io
import json
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

from config import settings


def load_items(source: str) -> list[dict]:
    path = settings.documents_path if source == "documents" else settings.chunks_path
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def to_file(item: dict) -> tuple[str, str]:
    """(file name, text). The name is the page/chunk id, so a citation can be traced back to the dataset."""
    name = item["id"].replace("#", "-") + ".txt"
    header = f"{item['title']}\nSource: {item['url']}\nLast updated: {item.get('modified') or 'unknown'}\n\n"
    text = item["text"] if item["text"].startswith(item["title"]) else header + item["text"]
    return name, text


def attributes(item: dict) -> dict:  # values max 512 chars, max 16 keys
    return {"url": item["url"], "title": item["title"][:300], "source": item["source"],
            "language": item.get("language") or "", "modified": item.get("modified") or ""}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["documents", "chunks"], default="documents")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if not settings.api_key:
        raise SystemExit("Set OPENAI_API_KEY in .env")

    client = OpenAI(api_key=settings.api_key)
    items = load_items(args.source)[: args.limit or None]
    # With chunks we don't want OpenAI to split them again: a big max size keeps each chunk whole.
    max_tokens = 4096 if args.source == "chunks" else settings.chunk_max_tokens
    overlap = 0 if args.source == "chunks" else settings.chunk_overlap_tokens
    chunking = {"type": "static", "static": {"max_chunk_size_tokens": max_tokens, "chunk_overlap_tokens": overlap}}
    store = client.vector_stores.create(name=f"coco-{args.source}")
    print(f"Vector store {store.id}: uploading {len(items)} files ({args.source}) ...")

    files = {}

    def upload(item: dict) -> None:
        name, text = to_file(item)
        f = client.files.create(file=(name, io.BytesIO(text.encode("utf-8"))), purpose="assistants")
        client.vector_stores.files.create(vector_store_id=store.id, file_id=f.id,
                                          attributes=attributes(item), chunking_strategy=chunking)
        files[name] = {**attributes(item), "doc_id": item.get("doc_id", item["id"]), "file_id": f.id}

    with ThreadPoolExecutor(args.workers) as pool:
        for n, _ in enumerate(pool.map(upload, items), 1):
            if n % 50 == 0:
                print(f"  {n}/{len(items)}")

    print("Waiting for OpenAI to process (chunk + embed) the files ...")
    store = poll(client, store.id)
    c = store.file_counts
    print(f"completed {c.completed}, failed {c.failed}, in progress {c.in_progress}")
    settings.state_path.write_text(json.dumps(
        {"vector_store_id": store.id, "source": args.source, "chunking": chunking, "files": files},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Saved {settings.state_path.name}. Next: python ask.py \"How do I get a BSN?\"")


def poll(client: OpenAI, store_id: str):
    import time
    while True:
        store = client.vector_stores.retrieve(store_id)
        if store.file_counts.in_progress == 0:
            return store
        time.sleep(3)


if __name__ == "__main__":
    main()

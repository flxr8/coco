
import json
from pathlib import Path

import chromadb

from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.schema import TextNode
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_PATH = PROJECT_ROOT / "data" / "github_dataset" / "chunks.jsonl"
DB_PATH = PROJECT_ROOT / "data" / "vector_db"


def load_chunks():
    nodes = []

    with DATA_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            chunk = json.loads(line)

            metadata = {
                "chunk_id": chunk["id"],
                "source_doc_id": chunk["doc_id"],
                "source": chunk["source"],
                "url": chunk["url"],
                "title": chunk["title"],
                "section": chunk.get("section") or "",
                "language": chunk.get("language", "en"),
            }

            nodes.append(
                TextNode(
                    id_=chunk["id"],
                    text=chunk["text"],
                    metadata=metadata,
                )
            )

    return nodes


def build_or_load_index():
    print("Loading embedding model...")

    embed_model = HuggingFaceEmbedding(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    client = chromadb.PersistentClient(path=str(DB_PATH))

    collection = client.get_or_create_collection(
        name="coco_documents"
    )

    vector_store = ChromaVectorStore(
        chroma_collection=collection
    )

    if collection.count() == 0:
        print("Building new vector index...")

        nodes = load_chunks()

        print(f"Loaded {len(nodes)} chunks.")

        storage_context = StorageContext.from_defaults(
            vector_store=vector_store
        )

        index = VectorStoreIndex(
            nodes,
            storage_context=storage_context,
            embed_model=embed_model,
            show_progress=True,
        )

        print("Vector index created successfully!")

    else:
        print(
            f"Existing index found: {collection.count()} chunks."
        )

        index = VectorStoreIndex.from_vector_store(
            vector_store,
            embed_model=embed_model,
        )

    return index


def main():
    index = build_or_load_index()

    retriever = index.as_retriever(
        similarity_top_k=3
    )

    print("\nCOCO semantic retriever is ready.")
    print("Type 'exit' to stop.")

    while True:
        question = input("\nEnter your newcomer question: ").strip()

        if question.lower() == "exit":
            print("Retriever stopped.")
            break

        if not question:
            continue

        results = retriever.retrieve(question)

        print("\nTOP 3 RETRIEVED CHUNKS")

        for rank, result in enumerate(results, start=1):
            metadata = result.node.metadata

            print(f"\n--- RESULT {rank} ---")
            print("Title:", metadata.get("title"))
            print("Source:", metadata.get("source"))
            print("URL:", metadata.get("url"))
            print("Score:", result.score)
            print("Text:", result.node.text[:700])


if __name__ == "__main__":
    main()

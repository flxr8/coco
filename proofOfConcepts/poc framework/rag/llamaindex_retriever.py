
import json
from pathlib import Path

from llama_index.core import VectorStoreIndex, Settings
from llama_index.core.schema import TextNode
from llama_index.embeddings.huggingface import HuggingFaceEmbedding


# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "github_dataset" / "chunks.jsonl"


def load_chunks():
    """Load the shared JSONL chunks as LlamaIndex nodes."""
    nodes = []

    with DATA_PATH.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            chunk = json.loads(line)

            metadata = {
                "chunk_id": chunk["id"],
                "doc_id": chunk["doc_id"],
                "source": chunk["source"],
                "url": chunk["url"],
                "title": chunk["title"],
                "section": chunk["section"],
                "language": chunk["language"],
                "position": chunk["position"],
            }

            nodes.append(
                TextNode(
                    text=chunk["text"],
                    metadata=metadata,
                )
            )

    return nodes


def main():
    print("Loading shared dataset...")
    nodes = load_chunks()
    print(f"Loaded {len(nodes)} chunks.")

    print("Loading embedding model...")
    Settings.embed_model = HuggingFaceEmbedding(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    print("Building semantic index...")
    index = VectorStoreIndex(nodes)

    retriever = index.as_retriever(similarity_top_k=3)

    print("\nSemantic retriever is ready.")
    print("Type 'exit' to stop.")

    while True:
        question = input("\nAsk a question: ").strip()

        if question.lower() == "exit":
            break

        if not question:
            continue

        results = retriever.retrieve(question)

        print("\nTop 3 retrieved chunks:")

        for rank, result in enumerate(results, start=1):
            metadata = result.node.metadata

            print(f"\n--- Result {rank} ---")
            print(f"Title: {metadata['title']}")
            print(f"Section: {metadata['section']}")
            print(f"Source: {metadata['source']}")
            print(f"URL: {metadata['url']}")
            print(f"Similarity score: {result.score}")
            print(f"Text: {result.node.text[:700]}")


if __name__ == "__main__":
    main()

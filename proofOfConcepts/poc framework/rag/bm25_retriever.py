
import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi


# ==========================================
# 1. PROJECT PATHS
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CHUNKS_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "document_chunks.json"
)


# ==========================================
# 2. TEXT TOKENIZATION
# ==========================================

def tokenize(text):
    """
    Convert text into lowercase word tokens.
    """

    text = text.lower()

    tokens = re.findall(r"\b[a-z0-9]+\b", text)

    return tokens


# ==========================================
# 3. LOAD DOCUMENT CHUNKS
# ==========================================

def load_chunks():

    with open(
        CHUNKS_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        chunks = json.load(file)

    print(f"Loaded {len(chunks)} document chunks.")

    return chunks


# ==========================================
# 4. BUILD BM25 INDEX
# ==========================================

def build_bm25_index(chunks):

    tokenized_corpus = [
        tokenize(chunk["content"])
        for chunk in chunks
    ]

    bm25 = BM25Okapi(tokenized_corpus)

    print("BM25 index created successfully.")

    return bm25


# ==========================================
# 5. RETRIEVE RELEVANT CHUNKS
# ==========================================

def retrieve_documents(
    question,
    bm25,
    chunks,
    top_k=3
):

    query_tokens = tokenize(question)

    if not query_tokens:
        return []

    scores = bm25.get_scores(query_tokens)

    ranked_indices = sorted(
        range(len(scores)),
        key=lambda index: scores[index],
        reverse=True
    )

    results = []

    for index in ranked_indices[:top_k]:

        chunk = chunks[index]

        result = {
            "chunk_id": chunk["chunk_id"],
            "document_title": chunk["document_title"],
            "category": chunk["category"],
            "source_url": chunk["source_url"],
            "content": chunk["content"],
            "bm25_score": float(scores[index])
        }

        results.append(result)

    return results


# ==========================================
# 6. DISPLAY RESULTS
# ==========================================

def display_results(results):

    print("\n" + "=" * 60)
    print("BM25 RETRIEVAL RESULTS")
    print("=" * 60)

    if not results:
        print("No matching results found.")
        return

    for rank, result in enumerate(results, start=1):

        print(f"\nRANK: {rank}")
        print("-" * 60)

        print("Title:", result["document_title"])
        print("Category:", result["category"])
        print("Chunk ID:", result["chunk_id"])

        print(
            "BM25 Score:",
            round(result["bm25_score"], 4)
        )

        print("\nContent:")
        print(result["content"])

        print("\nSource:")
        print(result["source_url"])


# ==========================================
# 7. MAIN PROGRAM
# ==========================================

def main():

    chunks = load_chunks()

    bm25 = build_bm25_index(chunks)

    print("\nCOCO BM25 RETRIEVER")
    print("Type 'exit' to stop.")

    while True:

        question = input(
            "\nEnter your newcomer question: "
        )

        if question.lower().strip() == "exit":
            print("BM25 retriever stopped.")
            break

        results = retrieve_documents(
            question=question,
            bm25=bm25,
            chunks=chunks,
            top_k=3
        )

        display_results(results)


if __name__ == "__main__":
    main()

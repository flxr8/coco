
import json
import re
from pathlib import Path

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "processed" / "cleaned_documents.json"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_FILE = OUTPUT_DIR / "document_chunks.json"

# Chunking configuration
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def split_long_sentence(sentence, chunk_size):
    """Split an unusually long sentence at word boundaries."""
    words = sentence.split()
    pieces = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()

        if len(candidate) > chunk_size and current:
            pieces.append(current)
            current = word
        else:
            current = candidate

    if current:
        pieces.append(current)

    return pieces


def split_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Create overlapping chunks while preserving sentence boundaries."""

    if overlap >= chunk_size:
        raise ValueError("Overlap must be smaller than chunk size.")

    # Separate text into sentences
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    # Split sentences that exceed the chunk size
    processed_sentences = []

    for sentence in sentences:
        if len(sentence) > chunk_size:
            processed_sentences.extend(
                split_long_sentence(sentence, chunk_size)
            )
        else:
            processed_sentences.append(sentence)

    chunks = []
    current_sentences = []
    current_length = 0

    for sentence in processed_sentences:

        sentence_length = len(sentence)

        if current_sentences and current_length + sentence_length + 1 > chunk_size:

            chunks.append(" ".join(current_sentences))

            # Retain recent sentences for overlap
            overlap_sentences = []
            overlap_length = 0

            for previous_sentence in reversed(current_sentences):
                added_length = len(previous_sentence) + 1

                if overlap_length + added_length > overlap:
                    break

                overlap_sentences.insert(0, previous_sentence)
                overlap_length += added_length

            current_sentences = overlap_sentences
            current_length = overlap_length

        current_sentences.append(sentence)
        current_length += sentence_length + 1

    if current_sentences:
        chunks.append(" ".join(current_sentences))

    return chunks


def chunk_documents():

    with open(INPUT_FILE, "r", encoding="utf-8") as file:
        documents = json.load(file)

    all_chunks = []

    for document_index, document in enumerate(documents):

        text = document["content"]
        chunks = split_text(text)

        for chunk_index, chunk in enumerate(chunks):

            chunk_data = {
                "chunk_id": f"doc_{document_index}_chunk_{chunk_index}",
                "document_title": document["title"],
                "category": document["category"],
                "source_url": document["url"],
                "source_type": document["source_type"],
                "language": document["language"],
                "chunk_index": chunk_index,
                "content": chunk
            }

            all_chunks.append(chunk_data)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(all_chunks, file, ensure_ascii=False, indent=4)

    print("\nCHUNKING SUMMARY")
    print("-------------------------")
    print("Original documents:", len(documents))
    print("Total chunks:", len(all_chunks))
    print("Target chunk size:", CHUNK_SIZE)
    print("Target overlap:", CHUNK_OVERLAP)
    print("Output:", OUTPUT_FILE)


if __name__ == "__main__":
    chunk_documents()

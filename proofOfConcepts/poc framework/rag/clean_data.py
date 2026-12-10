
import json
import re
import hashlib
from pathlib import Path
from urllib.parse import urlparse, urlunparse

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


def normalize_url(url):
    """Normalize URLs to identify duplicate pages."""

    parsed = urlparse(url)

    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/"),
        "",
        "",
        ""
    ))


def clean_text(text):
    """Clean whitespace without removing useful information."""

    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)

    return text.strip()


def content_hash(text):
    """Create a hash to identify identical content."""

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def load_documents():

    documents = []

    for file_path in sorted(RAW_DIR.glob("*.json")):

        with open(file_path, "r", encoding="utf-8") as file:
            document = json.load(file)

        document["content"] = clean_text(
            document.get("content", "")
        )

        document["original_filename"] = file_path.name

        documents.append(document)

    return documents


def remove_duplicates(documents):

    unique_documents = {}
    duplicates = []

    for document in documents:

        url = normalize_url(document["url"])
        text_hash = content_hash(document["content"])

        # Identify duplicate pages using their URL
        if url in unique_documents:

            existing = unique_documents[url]

            # Keep the more informative version
            old_score = (
                len(existing["content"])
                + 100 * len(existing.get("links", []))
            )

            new_score = (
                len(document["content"])
                + 100 * len(document.get("links", []))
            )

            if new_score > old_score:
                duplicates.append(existing["original_filename"])
                unique_documents[url] = document
            else:
                duplicates.append(document["original_filename"])

        else:
            unique_documents[url] = document

    # Also report exact duplicate content across different URLs
    seen_hashes = set()
    final_documents = []

    for document in unique_documents.values():

        text_hash = content_hash(document["content"])

        if text_hash in seen_hashes:
            duplicates.append(document["original_filename"])
            continue

        seen_hashes.add(text_hash)
        final_documents.append(document)

    return final_documents, duplicates


def main():

    documents = load_documents()

    print("RAW DOCUMENTS:", len(documents))

    unique_documents, duplicates = remove_duplicates(
        documents
    )

    output_file = PROCESSED_DIR / "cleaned_documents.json"

    with open(output_file, "w", encoding="utf-8") as file:

        json.dump(
            unique_documents,
            file,
            ensure_ascii=False,
            indent=4
        )

    duplicate_file = PROCESSED_DIR / "duplicate_report.json"

    with open(duplicate_file, "w", encoding="utf-8") as file:

        json.dump(
            duplicates,
            file,
            ensure_ascii=False,
            indent=4
        )

    print("\nCLEANING SUMMARY")
    print("-------------------------")
    print("Original documents:", len(documents))
    print("Unique documents:", len(unique_documents))
    print("Duplicates identified:", len(duplicates))
    print("\nSaved cleaned documents:", output_file)
    print("Saved duplicate report:", duplicate_file)


if __name__ == "__main__":
    main()


import csv
import json
import re
from pathlib import Path
from rank_bm25 import BM25Okapi

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CHUNKS_FILE = PROJECT_ROOT / "data" / "processed" / "document_chunks.json"
QUESTIONS_FILE = PROJECT_ROOT / "data" / "evaluation_questions.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed" / "bm25_evaluation_results.csv"

# Match the expected source labels to the titles collected from websites.
SOURCE_ALIASES = {
    "International Student Registration": [
        "student registration",
        "registration procedures for international students"
    ],
    "Government BSN Guide": [
        "bsn",
        "citizen service number"
    ],
    "Government Moving Guide": [
        "what do i need to arrange",
        "moving to the netherlands"
    ],
    "THIC Renting Guide": [
        "renting a house or apartment",
        "renting"
    ],
    "Fair Rent Team": [
        "fair rent team"
    ],
    "Government Health Insurance": [
        "taking out compulsory health insurance",
        "standard health insurance"
    ],
    "Health Insurance for Newcomers": [
        "when do i need to take out health insurance",
        "health insurance if i come to live"
    ],
    "Work in South Holland": [
        "work and live in south holland",
        "workinsouthholland"
    ]
}


def tokenize(text):
    return re.findall(r"\b[a-z0-9]+\b", text.lower())


def load_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def source_matches(expected_source, document_title):
    expected = expected_source.lower()
    title = document_title.lower()

    aliases = SOURCE_ALIASES.get(expected_source, [expected])

    return any(alias.lower() in title for alias in aliases)


def main():
    chunks = load_json(CHUNKS_FILE)

    with open(QUESTIONS_FILE, "r", encoding="utf-8-sig") as file:
        questions = list(csv.DictReader(file))

    corpus = [tokenize(chunk["content"]) for chunk in chunks]
    bm25 = BM25Okapi(corpus)

    results = []

    print("\nCOCO BM25 EVALUATION")
    print("=" * 60)
    print("Questions:", len(questions))
    print("Chunks:", len(chunks))

    for number, item in enumerate(questions, start=1):
        question = item["question"]
        expected_source = item["expected_source"]

        scores = bm25.get_scores(tokenize(question))
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda index: scores[index],
            reverse=True
        )[:3]

        top_results = [chunks[index] for index in ranked_indices]

        matched_rank = None

        for rank, chunk in enumerate(top_results, start=1):
            if source_matches(expected_source, chunk["document_title"]):
                matched_rank = rank
                break

        top_titles = " | ".join(
            chunk["document_title"] for chunk in top_results
        )

        hit = 1 if matched_rank is not None else 0

        results.append({
            "question_number": number,
            "question": question,
            "expected_source": expected_source,
            "top_1_source": top_results[0]["document_title"] if top_results else "",
            "top_3_sources": top_titles,
            "correct_source_rank": matched_rank or "",
            "top_3_hit": hit
        })

        status = "HIT" if hit else "MISS"

        print(f"\nQ{number}: {question}")
        print("Expected:", expected_source)
        print("Retrieved rank:", matched_rank if matched_rank else "Not found")
        print("Result:", status)

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    total_hits = sum(row["top_3_hit"] for row in results)
    hit_rate = total_hits / len(results) * 100 if results else 0

    print("\n" + "=" * 60)
    print("BM25 EVALUATION SUMMARY")
    print("=" * 60)
    print(f"Questions tested: {len(results)}")
    print(f"Top-3 hits: {total_hits}")
    print(f"Top-3 misses: {len(results) - total_hits}")
    print(f"Top-3 hit rate: {hit_rate:.2f}%")
    print("\nResults saved to:")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()

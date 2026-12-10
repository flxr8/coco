
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

files = list(DATA_DIR.glob("*.json"))

print(f"\nTotal JSON documents: {len(files)}")
print("=" * 65)

for file_path in sorted(files):

    with open(file_path, "r", encoding="utf-8") as file:
        document = json.load(file)

    content = document.get("content", "")
    links = document.get("links", [])

    print(f"\nFile: {file_path.name}")
    print(f"Title: {document.get('title')}")
    print(f"Category: {document.get('category')}")
    print(f"Source: {document.get('url')}")
    print(f"Characters: {len(content)}")
    print(f"Links extracted: {len(links)}")
    print(f"Content preview: {content[:250]}...")
    print("-" * 65)

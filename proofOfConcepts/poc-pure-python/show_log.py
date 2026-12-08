"""Read a request log line as a story: what was found, what the model saw and said, what the user got.

python show_log.py            last request
python show_log.py 3          third-last request
python show_log.py 1 --prompt also print the full prompt
"""
import json
import sys

from config import settings

args = sys.argv[1:]
nth = int(next((a for a in args if a.isdigit()), "1"))
path = max(settings.log_dir.glob("requests-*.jsonl"))  # newest log file
entry = json.loads(path.read_text(encoding="utf-8").splitlines()[-nth])

print(f"QUESTION  {entry['question']}")
print(f"SETTINGS  {entry['settings']}")
print(f"\n1. RETRIEVAL (best similarity {entry['best_similarity']}, threshold {entry['settings']['min_score']})")
for n, h in enumerate(entry["hits"], 1):
    print(f"   [{n}] {h['similarity']:.3f}  vec#{h['vector_rank'] or '-'} kw#{h['keyword_rank'] or '-'}  {h['id']}")

print("\n2. GENERATION")
if entry["prompt"] is None:
    print("   no AI model call (refused by threshold)")
else:
    if "--prompt" in args:
        for m in entry["prompt"]:
            print(f"   --- {m['role']} ---\n{m['content']}\n")
    print(f"   raw reply: {json.dumps(entry['raw_reply'], ensure_ascii=False)}")
    print(f"   tokens: {entry['usage']}")

print(f"\n3. RESULT  refused={entry['refused']} (by {entry['refused_by']})")
print(f"   {entry['answer']}")
for n, url in enumerate(entry["sources"], 1):
    print(f"   [{n}] {url}")
print(f"\n4. TIME  AI model {entry['model_s']} s of {entry['latency_s']} s")

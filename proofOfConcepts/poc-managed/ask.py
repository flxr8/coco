"""Ask one question:  python ask.py "How do I get a BSN in The Hague?"   (add --debug to see retrieved chunks)"""
import json
import sys

from generate import answer_question

args = [a for a in sys.argv[1:] if a != "--debug"]
result = answer_question(" ".join(args) or "How do I get a BSN in The Hague?")
print(result["answer"], "\n")
for n, s in enumerate(result["sources"], 1):
    print(f"[{n}] {s['title']} (last updated {s['modified']})\n    {s['url']}")
print(f"\nrefused: {result['refused']}   time: {result['debug']['latency_s']} s")
if "--debug" in sys.argv:
    print(json.dumps(result["debug"], indent=1, ensure_ascii=False))

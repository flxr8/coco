"""Ask one question from the command line.

python ask.py "How do I get a BSN?"            (uses HYBRID from .env)
python ask.py --hybrid "How do I get a BSN?"   /  --vector
"""
import argparse

from generate import answer_question
from request_log import write_log


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the COCO assistant one question.")
    parser.add_argument("question", nargs="+")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--hybrid", action="store_true", help="vector + keyword search")
    mode.add_argument("--vector", action="store_true", help="vector search only")
    args = parser.parse_args()

    question = " ".join(args.question)
    hybrid = True if args.hybrid else False if args.vector else None  # None = setting from .env
    result = answer_question(question, hybrid=hybrid)
    log_path = write_log(question, result)

    d = result["debug"]
    print(f"\n{result['answer']}\n")
    for i, s in enumerate(result["sources"], 1):
        print(f"[{i}] {s['title']} (updated {s['modified']})\n    {s['url']}")
    status = f"refused by {d['refused_by']}" if result["refused"] else "answered"
    print(f"\n{status} | {'hybrid' if d['hybrid'] else 'vector'} | best similarity {d['best_similarity']}"
          f" | AI model {d.get('model_s')} s of {d['latency_s']} s | logged to {log_path.name}")


if __name__ == "__main__":
    main()

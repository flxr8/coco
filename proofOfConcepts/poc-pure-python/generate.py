"""Answering flow, part 2: prompt -> AI model -> checked answer in the shared format.

Show the prompt only (no AI model call):  python generate.py "How do I get a BSN?"
Full answers: ask.py
"""
import json
import re
import sys
import time
from functools import lru_cache

from openai import OpenAI

from config import settings
from retrieve import retrieve

# Used when the threshold refuses: no AI model call, so no translation either.
THRESHOLD_REFUSAL = ("I can't find this in the official information I have. For questions about living in "
                     "The Hague as an international, please contact The Hague International Centre.")

SYSTEM_PROMPT = """You are the information assistant of the Municipality of The Hague for international newcomers.

Rules:
1. Answer ONLY with information from the numbered sources below. Do not use your own knowledge, \
not even for facts you are sure about. Do not add names, companies, numbers or amounts that are not \
in the sources, and do not calculate or estimate amounts yourself.
2. End every sentence and every list item with its source in square brackets, like [1] or [1, 2]. \
Only cite a source that really says it. An answer without citations is thrown away.
3. Answer in the language of the question, even though the sources are in English.
4. If the sources do not contain the answer, do not guess. Set "refused" to true, say briefly that you \
don't know, and name the organisation to contact (see the list below). Do the same when asked to \
predict the outcome of an application or case.
5. Many sources are written for one group only: highly skilled migrants, students, refugees with a \
residence status (status holders), scientific researchers. The title usually shows which. If the question \
does not say which group the person belongs to, first give what applies to everyone, then name the group \
for anything else ("If you are a highly skilled migrant: ..."). Never present it as true for everyone.
6. For residence permits, asylum, legal or medical questions: give the general information from the \
sources, and always advise confirming with the responsible organisation.
7. Be short and practical: at most about 150 words, steps as a list where useful.

Organisations to refer to:
- Residence permits, visas, asylum, naturalisation: IND (ind.nl)
- Registering an address, BSN, municipal services: Municipality of The Hague (denhaag.nl)
- General questions for internationals in The Hague: The Hague International Centre
- Taxes, allowances, 30% ruling: Belastingdienst (Dutch Tax and Customs Administration)
- Medical questions: your general practitioner (huisarts)

Reply with JSON only, in exactly this form:
{"answer": "...", "refused": false}"""

# A run of citation markers in the answer: [2]  or  [1, 6]  or  [1], [2], [3]  (handled as one group)
CITATION = re.compile(r"\s?\[\d+(?:\s*,\s*\d+)*\](?:\s*,?\s*\[\d+(?:\s*,\s*\d+)*\])*")


def format_sources(hits: list[dict]) -> str:
    """Number the chunks [1]..[k]; the model cites these numbers, never URLs."""
    blocks = []
    for n, h in enumerate(hits, 1):
        date = h["modified"].isoformat() if h.get("modified") else "unknown"
        blocks.append(f"[{n}] (last updated {date})\n{h['text']}")
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[dict]) -> list[dict]:
    """The chat messages sent to the AI model: fixed rules + this question's sources."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Sources:\n\n{format_sources(hits)}\n\nQuestion: {question}"},
    ]


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    if not (settings.llm_base_url and settings.llm_model and settings.llm_api_key):
        raise SystemExit("Set LLM_BASE_URL, LLM_MODEL and LLM_API_KEY in .env")
    # No automatic retries: the library would silently send up to 3 requests per question,
    # which eats a small daily quota and hides in the measured response time.
    return OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, max_retries=0)


def call_model(messages: list[dict]) -> tuple[dict, dict]:
    """One AI model call in JSON mode. Returns (parsed reply, token usage)."""
    extra = {}
    if settings.temperature is not None:
        extra["temperature"] = settings.temperature
    if settings.llm_reasoning_effort:  # how long the model "thinks" before answering
        extra["reasoning_effort"] = settings.llm_reasoning_effort
    response = get_client().chat.completions.create(
        model=settings.llm_model, messages=messages,
        response_format={"type": "json_object"},  # the model must return valid JSON
        **extra,
    )
    details = getattr(response.usage, "completion_tokens_details", None)
    usage = {"input_tokens": response.usage.prompt_tokens, "output_tokens": response.usage.completion_tokens,
             "reasoning_tokens": getattr(details, "reasoning_tokens", None)}
    try:
        return json.loads(response.choices[0].message.content), usage
    except (json.JSONDecodeError, TypeError):
        return {"answer": "", "cited": [], "refused": True, "error": "reply was not valid JSON"}, usage


def check_sources(answer: str, hits: list[dict]) -> tuple[str, list[dict]]:
    """The [n] markers in the answer text are the citations (one source of truth).

    Numbers we never sent are dropped; chunks of the same page become one source; markers are renumbered
    to the final source list, in order of first appearance.
    """
    # gpt-oss sometimes writes 【3】 (or 【3†L1-L4】) instead of [3], and a literal \n instead of a line break
    answer = re.sub(r"【(\d+)[^】]*】", r"[\1]", answer).replace("\\n", "\n")
    sources: list[dict] = []

    def page_number(n: int) -> int | None:
        if not 1 <= n <= len(hits):
            return None  # a number we never gave the model
        hit = hits[n - 1]
        for i, source in enumerate(sources, 1):
            if source["url"] == hit["url"]:
                return i  # same page already listed
        sources.append({"url": hit["url"], "title": hit["title"],
                        "modified": hit["modified"].isoformat() if hit["modified"] else None})
        return len(sources)

    def renumber(match: re.Match) -> str:  # " [3, 4]" -> " [2, 3]";  " [1], [2]" (same page) -> " [1]";  " [9]" -> ""
        pages = []
        for n in re.findall(r"\d+", match.group(0)):
            page = page_number(int(n))
            if page is not None and page not in pages:
                pages.append(page)
        return f" [{', '.join(map(str, sorted(pages)))}]" if pages else ""

    return CITATION.sub(renumber, answer).strip(), sources


def answer_question(question: str, hybrid: bool | None = None) -> dict:
    """The whole answering flow. Returns the shared answer format plus a 'debug' part for logging."""
    start = time.perf_counter()
    hybrid = settings.hybrid if hybrid is None else hybrid
    found = retrieve(question, hybrid=hybrid)
    debug = {
        "hybrid": hybrid,
        # per chunk sent to the model: its similarity and where it came from (vector rank, keyword rank)
        "hits": [{"id": h["id"], "url": h["url"], "similarity": round(h["similarity"], 3),
                  "vector_rank": h["ranks"][0] if "ranks" in h else i,
                  "keyword_rank": h["ranks"][1] if "ranks" in h else None}
                 for i, h in enumerate(found["hits"], 1)],
        "best_similarity": round(found["best_similarity"], 3), "refused_by": None, "usage": None,
    }

    if found["refused"]:  # nothing close enough: don't call the AI model at all
        result = {"answer": THRESHOLD_REFUSAL, "sources": [], "refused": True}
        debug["refused_by"] = "threshold"
    else:
        messages = build_messages(question, found["hits"])
        model_start = time.perf_counter()
        reply, debug["usage"] = call_model(messages)
        debug["model_s"] = round(time.perf_counter() - model_start, 2)
        answer, sources = check_sources(reply.get("answer", ""), found["hits"])
        refused = bool(reply.get("refused")) or not sources  # an answer without valid sources is not allowed
        if refused:
            debug["refused_by"] = "model" if reply.get("refused") else "no valid sources"
            if not reply.get("refused"):
                answer = THRESHOLD_REFUSAL  # never show text that isn't backed by a source we sent
        result = {"answer": answer, "sources": [] if refused else sources, "refused": refused}
        debug["prompt"], debug["raw_reply"] = messages, reply

    debug["latency_s"] = round(time.perf_counter() - start, 2)
    return {**result, "debug": debug}


if __name__ == "__main__":  # show the prompt that would be sent (no AI model call); answers: use ask.py
    question = " ".join(sys.argv[1:]) or "How much does an MVV application cost?"
    for message in build_messages(question, retrieve(question, hybrid=True)["hits"]):
        print(f"\n----- {message['role'].upper()} -----\n{message['content']}")



"""Answering flow with a managed system: ONE call. OpenAI file search retrieves, we only set the rules.

Returns the same answer format as the pure-Python PoC: {"answer", "sources": [{url,title,modified}], "refused", "debug"}.
"""
import json
import re
import time
from functools import lru_cache

from openai import OpenAI

from config import settings

REFUSAL = ("I can't find this in the official information I have. For questions about living in "
           "The Hague as an international, please contact The Hague International Centre.")

# Same rules as the pure-Python PoC (so the comparison is about the retrieval system), minus the [n] numbering:
# here the service itself attaches the citations.
INSTRUCTIONS = """You are the information assistant of the Municipality of The Hague for international newcomers.

Rules:
1. Answer ONLY with information you find with the file_search tool. Do not use your own knowledge, \
not even for facts you are sure about. Always search before answering.
2. Answer in the language of the question, even though the sources are in English.
3. If the search results do not contain the answer, do not guess. Reply with exactly: \
REFUSE: <one short sentence saying you don't know and which organisation to contact>.
4. If a source's information applies only to a specific group (for example a fee for scientific \
researchers), say so. Never present it as true for everyone.
5. For residence permits, asylum, legal or medical questions: give the general information from the \
sources, and always advise confirming with the responsible organisation.
6. Be short and practical: at most about 150 words, steps as a list where useful.

Organisations to refer to:
- Residence permits, visas, asylum, naturalisation: IND (ind.nl)
- Registering an address, BSN, municipal services: Municipality of The Hague (denhaag.nl)
- General questions for internationals in The Hague: The Hague International Centre
- Taxes, allowances, 30% ruling: Belastingdienst (Dutch Tax and Customs Administration)
- Medical questions: your general practitioner (huisarts)"""

MARKERS = re.compile(r"\s?【[^】]*】")  # inline citation markers like 【4:0†file.txt】 that file search can add


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    if not (settings.api_key and settings.model):
        raise SystemExit("Set OPENAI_API_KEY and OPENAI_MODEL in .env")
    return OpenAI(api_key=settings.api_key)


@lru_cache(maxsize=1)
def load_state() -> dict:
    if not settings.state_path.exists():
        raise SystemExit("Run upload.py first (state.json is missing)")
    return json.loads(settings.state_path.read_text(encoding="utf-8"))


def _get(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def parse_response(response, files: dict) -> dict:
    """Pull answer text, citations and retrieved chunks out of a Responses API reply."""
    text, cited, retrieved = "", [], []
    for item in _get(response, "output", []) or []:
        kind = _get(item, "type")
        if kind == "file_search_call":
            for r in _get(item, "results", None) or []:
                info = files.get(_get(r, "filename"), {})
                attrs = _get(r, "attributes", None) or {}
                retrieved.append({"filename": _get(r, "filename"), "score": _get(r, "score"),
                                  "url": attrs.get("url") or info.get("url"),
                                  "title": attrs.get("title") or info.get("title"),
                                  "modified": attrs.get("modified") or info.get("modified")})
        elif kind == "message":
            for part in _get(item, "content", []) or []:
                text += _get(part, "text", "") or ""
                for a in _get(part, "annotations", None) or []:
                    if _get(a, "type") == "file_citation":
                        cited.append(_get(a, "filename"))
    return {"text": text, "cited_files": cited, "retrieved": retrieved}


def answer_question(question: str) -> dict:
    start = time.perf_counter()
    state = load_state()
    response = get_client().responses.create(
        model=settings.model, instructions=INSTRUCTIONS, input=question,
        tools=[{"type": "file_search", "vector_store_ids": [state["vector_store_id"]],
                "max_num_results": settings.top_k,
                "ranking_options": {"ranker": "auto", "score_threshold": settings.min_score}}],
        include=["file_search_call.results"],  # also return what was retrieved (scores, urls) for evaluation
    )
    parsed = parse_response(response, state["files"])
    text = MARKERS.sub("", parsed["text"]).strip()

    sources, seen = [], set()  # one entry per page, in order of first citation
    for name in parsed["cited_files"]:
        info = state["files"].get(name)
        if info and info["url"] not in seen:
            seen.add(info["url"])
            sources.append({"url": info["url"], "title": info["title"], "modified": info["modified"] or None})

    asked_to_refuse = text.upper().startswith("REFUSE")
    refused = asked_to_refuse or not sources  # an answer without a valid source is not allowed
    refused_by = ("threshold" if not parsed["retrieved"] else "model" if asked_to_refuse
                  else "no valid sources" if not sources else None)
    if refused:
        text = text.split(":", 1)[1].strip() if asked_to_refuse and ":" in text else REFUSAL
        sources = []
    usage = getattr(response, "usage", None)
    return {
        "answer": text, "sources": sources, "refused": refused,
        "debug": {
            "hits": [{"id": r["filename"], "url": r["url"], "similarity": r["score"]} for r in parsed["retrieved"]],
            "best_similarity": max((r["score"] or 0 for r in parsed["retrieved"]), default=0),
            "refused_by": refused_by, "model_s": None,
            "usage": {"input_tokens": getattr(usage, "input_tokens", None),
                      "output_tokens": getattr(usage, "output_tokens", None)},
            "raw_text": parsed["text"], "latency_s": round(time.perf_counter() - start, 2),
        },
    }

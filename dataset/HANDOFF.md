# COCO project – data collection handoff

Context for continuing this work. Everything for the dataset lives in `dataset/` in the coco repo;
output goes to `dataset/data/`.

## Project in one paragraph

THUAS AI4G "COCO" group project (Weeks 12–18; mid-term meeting Week 13/14; final demo and product +
documentation on GitHub by Friday 22 January, Week 18).
We build a working product for the Municipality of The Hague: one entry point for every international
newcomer. Users answer a few intake questions and get a personalised to-do list (rule-based, not AI)
plus a RAG chatbot that answers in their own language **only from official sources**, always citing
source + date. A staff portal lets municipality workers add/correct content. A shared test set measures
accuracy against a plain LLM wrapper (the supervisor's main concern: "an API wrapper adds little value
and isn't accurate").

## Current task

Build a **frozen, database-independent provisional dataset** that ~3 proof-of-concept RAG setups
(different databases / embedding models / LLM providers) all load, so they can be compared fairly with
the same test set.

## Files

| File | Purpose |
| --- | --- |
| `collect_dataset.py` | Collector (Python 3.11+, deps in `requirements.txt`: httpx, beautifulsoup4, lxml, trafilatura) |
| `requirements.txt` | Dependencies |
| `README.md` | How to run, flags, troubleshooting |
| `tests/test_collect.py` | Offline end-to-end test with mocked HTTP (run from `dataset/`: `python tests/test_collect.py`) |

Run: `python collect_dataset.py --contact 26097214@student.hhs.nl --skip denhaag`
Flags: `--include-nl`, `--max-gov-pages N` (250), `--max-thic-pages N` (400), `--max-ind-pages N` (400),
`--max-denhaag-pages N` (400), `--delay S` (1.0), `--reuse-raw` (use pages saved in `raw/` instead of re-downloading), `--skip denhaag government thic ind services`,
`--out DIR` (`dataset/data`).

## Output format (in `data/`)

- `documents.jsonl` – one clean document per page:
  `id, source, url, title, language, modified (source date), collected, text`.
  Headings in `text` are kept as `## Heading` lines.
- `chunks.jsonl` – documents split on headings (max ~1500 chars, sections <200 chars merged into the
  previous chunk); each chunk's text starts with `"<page title> - <section>"`.
  Fields: `id (doc_id#n), doc_id, position, source, url, title, section, language, modified, text`.
- `services.jsonl` – Samenwerkende Catalogi records for Den Haag:
  `id (sc-<productID>), url, title, language, modified, authority, audience[], abstract (truncated),
  online_request, upl_name, upl_uri, collected`.
- `testset.jsonl` – template with 5 example questions (incl. one Spanish, one high-stakes "should refuse",
  one out-of-scope). Fields: `id, question, language, expected_answer, source_urls, should_refuse, notes`.
  Filled in by hand; the script never overwrites it.
- `raw/` – unmodified API/HTML/XML responses (re-clean without re-collecting).
- `README.md` – collection date, counts, problems, field definitions.

Freeze after collection: commit `data/` and tag e.g. `dataset-v0.1`. Every PoC should return
`{"answer": str, "sources": [url, ...]}` so one evaluation script can score all setups.

## Sources and status (as of 7 Dec 2026)

| Source | Method | Status |
| --- | --- | --- |
| denhaag.nl | WordPress REST API `/{lang}/wp-json/wp/v2/pages`; fallback: `/{lang}/sitemap_index.xml` → `page-sitemap` → trafilatura | **Blocked (403) for scripts – both API and pages.** Do not work around it. Waiting for permission via datashop@denhaag.nl. |
| government.nl | `sitemap.xml` (index → `/sitemap/1..40.xml`, plus news/videos sitemaps) → filter → trafilatura | **Works.** Filter: `/themes/`, `/documents/question-and-answer/`, `/faq-overviews/` + `GOV_KEYWORDS` as whole words, ignoring the theme name; Q&A pages first. ~220 relevant URLs; 6 FAQ-overview URLs in the sitemap are 404 on the site itself. robots.txt: no restrictions. |
| Samenwerkende Catalogi | SRU API `https://zoekdienst.overheid.nl/sru/Search?version=1.2&operation=searchRetrieve&x-connection=sc&query=keyword="X" and "Den Haag"` | **Works: 34 Den Haag services.** CC-0. Index only: Dutch, abstracts truncated, `productHTML` empty, UPL often "UPL-naam nog niet beschikbaar". `dt.creator` is not a valid search field. |
| rijksoverheid.nl | Sitemap (no robots restrictions); includes its Q&A pages | Not implemented yet. The old FAQ open-data API (`opendata.rijksoverheid.nl/v1/infotypes/faq`) returns **404 – gone**. |
| The Hague International Centre | `/sitemap.xml` (exists, though not listed in robots.txt; ~1600 URLs incl. nl/tr/pl/ro translations) → English pages only, minus news/events/corporate (`THIC_SKIP_*`) → trafilatura | **Works.** ~240 relevant URLs. robots.txt blocks only admin/search/login/user. |
| IND (ind.nl) | `/en/sitemap.xml` → `/en/` pages minus about-us, news, jobs, portals, questionnaires (`IND_SKIP_*`) → trafilatura | **Collector works, not yet in the dataset.** On 7 Dec 2026 ind.nl stopped accepting connections after ~25 requests at 1/s (likely rate limiting); 33 pages are saved in `raw/ind/`. Retry later with `--reuse-raw --delay 3`; if still refused, ask IND – do not work around it. ~190 relevant URLs. Content sits in accordions; `prepare_html()` keeps it (fee tables, procedure steps). Procedure pages list each step twice (with / without MVV) without a label in the text. robots.txt blocks admin/search/user. |
| Study in NL, business.gov.nl | Sitemap; robots.txt allows | Optional. |
| ACCESS (non-profit) | Has an open WordPress REST API | Ask for cooperation before using. |
| IamExpat, Expatica, DutchReview | – | **Do not ingest** (commercial, copyrighted; IamExpat's robots.txt blocks /guide/, /article/, /news/ etc.). Link out only. |

## Rules we agreed on (keep these)

- Respect robots.txt (checked per request in `PoliteClient.allowed`, parsed by `RobotsRules`, which supports
  `*`/`$` wildcards – `urllib.robotparser` does not, and would have let denhaag.nl PDFs through), wait ≥1 s
  between requests.
- Honest user agent: `COCO-NewcomerBot/0.1 (THUAS student project; contact: <email>)`.
  **Never** fake a browser user agent or otherwise bypass a 403/block – ask the owner instead.
- Text only: no images (denhaag.nl terms forbid reusing photos/images), no third-party content.
- denhaag.nl PDFs are disallowed by robots.txt.
- Legal background (not legal advice): Dutch Copyright Act art. 15b / Database Act art. 8(2) allow reuse of
  published government information unless rights are expressly reserved; denhaag.nl's terms have a general
  IP clause, so we ask permission anyway – the municipality is our customer.
- No personal data collected.

## Script structure (`collect_dataset.py`)

- `RobotsRules` – robots.txt parser with wildcard support and longest-match precedence.
- `PoliteClient` – httpx client + robots.txt cache + delay; raises `PermissionError` if robots disallows.
- `html_to_text()` – WordPress HTML → text with `## ` headings, lists as `- `, strips img/script/iframe/etc.
- `prepare_html()` – fixes markup trafilatura loses content on: icons inside links (government.nl link text),
  accordions with headings in buttons / "collapse" containers (government.nl Q&A questions, IND fees and steps),
  tables → one "cell | cell" line per row.
- `extract_page()` – `prepare_html()` + trafilatura (markdown, so headings survive as `## `) → (text, title);
  strips " | Government.nl" etc. from titles.
- `collect_from_sitemap()` – shared sitemap → filter → fetch → raw HTML → document pipeline used by
  `collect_government()`, `collect_thic()` and `collect_ind()`.
- `collect_denhaag()` → `collect_denhaag_api()`, falls back to `collect_denhaag_sitemap()` on 401/403/429;
  raises `AccessRefused` if the sitemap or ≥3 pages are refused.
- `sitemap_urls()` – follows sitemap indexes (`page_sitemaps_only` for WordPress/Yoast).
- `is_relevant_gov_url()` – `GOV_PATH_PREFIXES` + `GOV_KEYWORDS` (tune these after inspecting output).
- `parse_sru()` – namespace-agnostic (local-name XPath) SRU parsing; `collect_services()` loops `SC_KEYWORDS`
  and keeps records whose authority is 's-Gravenhage / Den Haag.
- `chunk_document()` – heading-based chunking.
- `collect_from_sitemap()` stops a source after `MAX_CONSECUTIVE_FAILURES` (5) timeouts/429/503 in a row and
  keeps what it has (`SourceAborted`).
- `main()` – runs each source via `run_source()` (one failure doesn't stop the others; problems go to the
  data README and the exit code is 1), dedupes identical texts, writes all files.

## Next steps

1. ~~Re-run government.nl and spot-check~~ (done). ~~Add The Hague International Centre and IND~~ (done).
2. Optional: rijksoverheid.nl via its sitemap (Dutch; English Q&A content mainly lives on government.nl),
   Study in NL, business.gov.nl.
3. Send the permission/cooperation email to datashop@denhaag.nl and The Hague International Centre
   (internationalcentre@denhaag.nl); add denhaag.nl once allowed.
4. Fill in `testset.jsonl` (target ~50 questions, incl. other languages and "should refuse" cases) with
   expected answers and source URLs taken from `documents.jsonl`.
5. Freeze `dataset-v0.1`, then build the PoCs, e.g.:
   A) PostgreSQL + pgvector, open-source multilingual embeddings (e.g. bge-m3), EU-hosted LLM, plain Python;
   B) dedicated vector DB (Qdrant/Chroma) + framework (LlamaIndex/LangChain) + another provider;
   C) a provider's managed file-search / RAG service.
6. One evaluation script: correctness, correct source cited, correct refusal, latency, cost per question.

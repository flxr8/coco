# COCO provisional dataset

- Collected: 2026-12-07
- Script: collect_dataset.py (denhaag languages: en; max pages: government.nl 250, International Centre 400, IND 400; skipped: denhaag, ind)
- Status: FROZEN for the proof-of-concept comparison. Do not edit; re-collect as a new version.

## Counts

| File | Rows |
| --- | --- |
| documents.jsonl | 393 |
| chunks.jsonl | 1631 |
| services.jsonl | 34 |

Documents per source:

| Source | Documents |
| --- | --- |
| government.nl | 188 |
| thehagueinternationalcentre.nl | 205 |

## Sources

- denhaag.nl - public WordPress REST API, or its sitemap if the API is refused (text only, no images). Permission requested from the municipality.
- government.nl - pages from the sitemap under /themes/, Q&A and FAQ sections, filtered on newcomer keywords (see GOV_PATH_PREFIXES / GOV_KEYWORDS in the script).
- thehagueinternationalcentre.nl - English pages from the sitemap; news, events and business/investor pages skipped (see THIC_SKIP_* in the script).
- ind.nl - English pages from /en/sitemap.xml; organisation, news, jobs, portals and questionnaires skipped (see IND_SKIP_* in the script).
- Samenwerkende Catalogi - open SRU API (CC-0), Den Haag services only. Index, not full text.

## Fields

documents.jsonl: id, source, url, title, language, modified (source date), collected, text

chunks.jsonl: id, doc_id, position, source, url, title, section, language, modified, text (text starts with the page title and section heading)

services.jsonl: id, source, url, title, language, modified, authority, audience, abstract, online_request, upl_name, upl_uri, collected

testset.jsonl: id, question, language, expected_answer, source_urls, should_refuse, notes (fill expected_answer and source_urls by hand from the documents)

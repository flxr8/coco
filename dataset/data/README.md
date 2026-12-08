# COCO provisional dataset

- Collected: 2026-12-07
- Status: FROZEN for the proof-of-concept comparison. Do not edit; re-collect as a new version.
- Settings: max pages government.nl 250, International Centre 400, IND 400; skipped: denhaag, ind

## Sources at a glance

| Website | Information it provides | In this version | Lands in |
| --- | --- | --- | --- |
| Municipality of The Hague (denhaag.nl) | Official municipal information: registering at an address, BSN, appointments, documents to bring, parking, waste, local services and rules in The Hague. | not in this version (skipped) | documents.jsonl, chunks.jsonl |
| Government of the Netherlands (government.nl) | National rules that apply everywhere in the Netherlands: residence and work permits, health insurance, taxes and allowances, education and student finance, housing, driving licences. Includes the government's Q&A pages. | 188 documents | documents.jsonl, chunks.jsonl |
| The Hague International Centre (thehagueinternationalcentre.nl) | Practical local guides for internationals in The Hague region: municipal registration, finding a GP, schools and childcare, housing, banking, the 30% ruling, learning Dutch, checklists per newcomer type (highly skilled migrant, student, family migrant, EU worker, status holder). | 205 documents | documents.jsonl, chunks.jsonl |
| Immigration and Naturalisation Service (IND) (ind.nl) | Detailed immigration rules: every residence permit type with its requirements, application steps, fees, decision periods, extending or changing a permit, permanent residence and Dutch citizenship. | not in this version (skipped) | documents.jsonl, chunks.jsonl |
| Samenwerkende Catalogi (national service catalogue) (zoekdienst.overheid.nl) | Index of the services the municipality of The Hague offers (e.g. first registration from abroad, BSN proof, reporting a birth or marriage, parking permits): title, short summary, link to the service page, whether it can be requested online. Not the full page text. | 34 services | services.jsonl (not in documents/chunks) |

To filter by website, use the `source` field (values listed per source below).

## Files

| File | Rows | What it contains |
| --- | --- | --- |
| documents.jsonl | 393 | One cleaned web page per line (full text, headings as `## `). All websites except Samenwerkende Catalogi. **The main dataset.** |
| chunks.jsonl | 1631 | The same pages split into retrieval-sized pieces (on headings, max ~1500 chars). Each piece starts with page title and section. No extra information. |
| services.jsonl | 34 | Den Haag service catalogue entries from Samenwerkende Catalogi (Dutch, short summaries and links). |
| testset.jsonl | - | Shared test questions, filled in by hand. Never overwritten by the script. |
| raw/ | - | Original downloaded HTML/JSON/XML, one folder per website. Not needed for reading. |

## Sources in detail

### Municipality of The Hague - denhaag.nl

- Status: not in this version (skipped)
- Information: Official municipal information: registering at an address, BSN, appointments, documents to bring, parking, waste, local services and rules in The Hague.
- Language: en (nl with --include-nl)
- How it is collected: WordPress REST API `/{lang}/wp-json/wp/v2/pages`; falls back to the page sitemap. Text only, no images or PDFs.
- Lands in: documents.jsonl, chunks.jsonl; `source` = `denhaag.nl`; ids `denhaag-<lang>-...`; original responses in `raw/denhaag_<lang>/` (API) or `raw/denhaag_<lang>_html/` (pages)
- Note: Blocks automated access (HTTP 403). Waiting for permission from the municipality.

### Government of the Netherlands - government.nl

- Status: 188 documents
- Information: National rules that apply everywhere in the Netherlands: residence and work permits, health insurance, taxes and allowances, education and student finance, housing, driving licences. Includes the government's Q&A pages.
- Language: en
- How it is collected: Sitemap; only /themes/, Q&A and FAQ pages whose URL contains a newcomer keyword (`GOV_PATH_PREFIXES`, `GOV_KEYWORDS`). Q&A pages first.
- Lands in: documents.jsonl, chunks.jsonl; `source` = `government.nl`; ids `govnl-...`; original responses in `raw/govnl/`

### The Hague International Centre - thehagueinternationalcentre.nl

- Status: 205 documents
- Information: Practical local guides for internationals in The Hague region: municipal registration, finding a GP, schools and childcare, housing, banking, the 30% ruling, learning Dutch, checklists per newcomer type (highly skilled migrant, student, family migrant, EU worker, status holder).
- Language: en
- How it is collected: Sitemap; English pages only, without news, events and business/investor pages (`THIC_SKIP_*`).
- Lands in: documents.jsonl, chunks.jsonl; `source` = `thehagueinternationalcentre.nl`; ids `thic-...`; original responses in `raw/thic/`

### Immigration and Naturalisation Service (IND) - ind.nl

- Status: not in this version (skipped)
- Information: Detailed immigration rules: every residence permit type with its requirements, application steps, fees, decision periods, extending or changing a permit, permanent residence and Dutch citizenship.
- Language: en
- How it is collected: Sitemap `/en/sitemap.xml`; without the organisation section, news, jobs, portals and questionnaires (`IND_SKIP_*`).
- Lands in: documents.jsonl, chunks.jsonl; `source` = `ind.nl`; ids `ind-...`; original responses in `raw/ind/`
- Note: Stopped responding during collection (likely rate limiting); retry with `--reuse-raw --delay 3`.

### Samenwerkende Catalogi (national service catalogue) - zoekdienst.overheid.nl

- Status: 34 services
- Information: Index of the services the municipality of The Hague offers (e.g. first registration from abroad, BSN proof, reporting a birth or marriage, parking permits): title, short summary, link to the service page, whether it can be requested online. Not the full page text.
- Language: nl
- How it is collected: Open SRU search API (CC-0), searched per keyword (`SC_KEYWORDS`), Den Haag only.
- Lands in: services.jsonl (not in documents/chunks); `source` = `samenwerkende-catalogi`; ids `sc-<productID>`; original responses in `raw/samenwerkende_catalogi/`

## Fields

documents.jsonl: id, source, url, title, language, modified (date the website gives for the page), collected (date we downloaded it), text

chunks.jsonl: id (`<doc id>#<n>`), doc_id, position, source, url, title, section, language, modified, text (starts with the page title and section heading)

services.jsonl: id, source, url, title, language, modified, authority, audience, abstract, online_request, upl_name, upl_uri, collected

testset.jsonl: id, question, language, expected_answer, source_urls, should_refuse, notes

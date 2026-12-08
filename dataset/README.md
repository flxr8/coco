# COCO provisional dataset

A frozen, database-independent collection of official newcomer information that every RAG
proof-of-concept loads, so the setups can be compared on the same test set.
This folder holds the collector script and its output (`data/`).

## Which websites are collected

| Website | Who publishes it | Information it provides | Language | In the current data | Lands in |
| --- | --- | --- | --- | --- | --- |
| [government.nl](https://www.government.nl) | Government of the Netherlands | **National rules** that apply everywhere: residence and work permits, health insurance, taxes and allowances, education and student finance, housing, driving licences; plus the government's Q&A pages | English | ✅ 188 pages | `documents.jsonl`, `chunks.jsonl` |
| [thehagueinternationalcentre.nl](https://www.thehagueinternationalcentre.nl) | The Hague International Centre (municipality and partners) | **Practical local guides** for internationals in The Hague region: municipal registration, finding a GP, schools and childcare, housing, banking, the 30% ruling, learning Dutch, checklists per newcomer type | English | ✅ 205 pages | `documents.jsonl`, `chunks.jsonl` |
| [Samenwerkende Catalogi](https://zoekdienst.overheid.nl) | National government service catalogue | **Index of Den Haag municipal services** (first registration from abroad, BSN proof, reporting a birth or marriage, parking permits, ...): title, short summary, link, whether it can be requested online. Not the full text | Dutch | ✅ 34 services | `services.jsonl` only |
| [ind.nl](https://ind.nl/en) | Immigration and Naturalisation Service (IND) | **Detailed immigration rules**: each residence permit with requirements, application steps, fees and decision periods; extending or changing a permit; permanent residence; Dutch citizenship | English | ⏳ not yet: the site stopped responding during collection (likely rate limiting). Retry with `--reuse-raw --delay 3` | `documents.jsonl`, `chunks.jsonl` |
| [denhaag.nl](https://www.denhaag.nl/en) | Municipality of The Hague | **Official municipal information**: registering at an address, BSN, appointments, documents to bring, local rules and services | English (Dutch optional) | ⏳ not yet: blocks scripts (HTTP 403); waiting for permission | `documents.jsonl`, `chunks.jsonl` |

**Not collected on purpose:** IamExpat, Expatica, DutchReview and similar commercial sites (copyrighted;
we only link to them), images and PDFs, and anything with personal data.

`data/README.md` is regenerated on every run and shows exactly which sites made it into that version,
with counts and any problems.

## Where the data lands

```
data/
  documents.jsonl   one cleaned web page per line: the main dataset (all websites except Samenwerkende Catalogi)
  chunks.jsonl      the same pages split into retrieval-sized pieces (no extra information)
  services.jsonl    Den Haag service catalogue entries (Samenwerkende Catalogi)
  testset.jsonl     shared test questions, filled in by hand; never overwritten by the script
  README.md         what this version contains: date, sources, counts, problems, field definitions
  raw/              original downloads, one folder per website (not needed for reading)
    govnl/  thic/  ind/  denhaag_en/  samenwerkende_catalogi/
```

To tell websites apart inside `documents.jsonl` and `chunks.jsonl`, use the `source` field:

| `source` value | Website | Document ids |
| --- | --- | --- |
| `government.nl` | government.nl | `govnl-...` |
| `thehagueinternationalcentre.nl` | The Hague International Centre | `thic-...` |
| `ind.nl` | IND | `ind-...` |
| `denhaag.nl` | Municipality of The Hague | `denhaag-<lang>-...` |
| `samenwerkende-catalogi` | Samenwerkende Catalogi (in `services.jsonl`) | `sc-<productID>` |

Every document and chunk also carries `url` (for citing), `title`, `language`, `modified` (the date the website
gives for the page) and `collected` (the date we downloaded it). Full field lists: [data/README.md](data/README.md#fields).

**Which file to use:** `documents.jsonl` if your setup does its own chunking; `chunks.jsonl` to use the
shared chunking, so differences between setups don't come from chunking; `services.jsonl` as an optional
extra (Dutch, summaries only).

## Collection rules

- Respect robots.txt (including `*`/`$` wildcards) and wait at least 1 s between requests.
- Identify honestly: `COCO-NewcomerBot/0.1 (THUAS student project; contact: <email>)`. Never fake a browser
  or otherwise get around a block (403, rate limit); ask the site owner instead.
- Text only: no images, no PDFs, no third-party or commercial content, no personal data.

## Run

```bash
cd dataset
pip install -r requirements.txt
python collect_dataset.py --contact you@student.hhs.nl --skip denhaag
```

Output goes to `dataset/data/` (next to the script, regardless of the current folder).

| Flag | Default | Meaning |
| --- | --- | --- |
| `--contact EMAIL` | required | Shown in the bot's user agent |
| `--out DIR` | `dataset/data` | Output folder |
| `--skip ...` | none | Any of `denhaag government thic ind services` |
| `--include-nl` | off | Also collect Dutch denhaag.nl pages |
| `--max-gov-pages N` | 250 | Max government.nl pages |
| `--max-thic-pages N` | 400 | Max The Hague International Centre pages |
| `--max-ind-pages N` | 400 | Max IND pages |
| `--max-denhaag-pages N` | 400 | Max denhaag.nl pages (sitemap fallback) |
| `--delay S` | 1.0 | Seconds between requests |
| `--reuse-raw` | off | Use pages already saved in `data/raw/` instead of downloading them again |

Exit code 1 means at least one source had problems; they are listed in `data/README.md`
and the other sources are still collected.

How each website is collected (API or sitemap, which pages are kept or skipped) is described per source in
`data/README.md`; the filters themselves are at the top of `collect_dataset.py`.

## Test

Offline, with mocked HTTP (no network needed):

```bash
python tests/test_collect.py
```

## Troubleshooting

- **denhaag.nl returns 403**: expected for now. Do not work around it; we are waiting for
  permission (datashop@denhaag.nl). Use `--skip denhaag`.
- **Too few / too many pages from a source**: tune the filters at the top of `collect_dataset.py`
  (`GOV_PATH_PREFIXES` / `GOV_KEYWORDS`, `THIC_SKIP_*`, `IND_SKIP_*`), or raise the `--max-*-pages` limit.
- **Text missing from a page** (e.g. accordion content, link text): look at the page in `data/raw/` and extend
  `prepare_html()`; re-run `tests/test_collect.py` afterwards.
- **A site stops responding** (timeouts): the script stops that source after 5 failures in a row, keeps what
  it has and reports it. Wait, then re-run with `--reuse-raw --delay 3` so only missing pages are fetched.
  If the site keeps refusing, ask the owner – never work around it.
- **Re-cleaning**: everything fetched is in `data/raw/`, so cleaning changes don't require
  re-collecting (`--reuse-raw`).

## Adding a website

Add a collector (for sitemap sites, a filter function plus a call to `collect_from_sitemap()`), a `--skip`
choice in `main()`, and an entry in `SOURCES` in `collect_dataset.py`. `SOURCES` is what `data/README.md`
is generated from, so the documentation stays in step. Then update the table at the top of this file.

## Freeze

After a good run: commit `data/` and tag it, e.g. `git tag dataset-v0.1`.

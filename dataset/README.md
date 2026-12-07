# COCO provisional dataset

Collector for the frozen, database-independent dataset that all RAG proof-of-concepts load,
so they can be compared on the same test set. Background and decisions: [HANDOFF.md](HANDOFF.md).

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

## Test

Offline, with mocked HTTP (no network needed):

```bash
python tests/test_collect.py
```

## Output files

See [HANDOFF.md](HANDOFF.md#output-format-in-data) for field definitions. In short:
`documents.jsonl` (one clean page each), `chunks.jsonl` (split on headings),
`services.jsonl` (Samenwerkende Catalogi), `testset.jsonl` (hand-filled, never overwritten),
`raw/` (unmodified responses).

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
  re-collecting.

## Freeze

After a good run: commit `data/` and tag it, e.g. `git tag dataset-v0.1`.

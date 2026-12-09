# Managed RAG proof of concept (variant C): OpenAI File Search

Upload the shared dataset to a managed vector store, then ask questions with ONE API call (retrieval, ranking and
citations are done by the service). Same answer format, test set and CSV columns as `poc-pure-python`, so the
three variants can be compared.

## Run
```bash
cd proofOfConcepts/poc-managed
pip install -r requirements.txt
cp .env.example .env            # fill in OPENAI_API_KEY and OPENAI_MODEL
python upload.py --limit 20     # cheap trial first
python upload.py                # all 393 pages (or: --source chunks to use the shared chunks.jsonl)
python ask.py "How do I get a BSN in The Hague?" --debug
python evaluate.py --testset testset_draft.jsonl
```
`testset_draft.jsonl` = the 15 team questions + 4 extras (Spanish, Dutch, 2 refusals) with expected source URLs
found by keyword search. Check the 3 `TODO team` notes (q010, q013, q014), then move it to `dataset/data/testset.jsonl`
so all PoCs use the same file.

## What is managed and what we control
| Part | Who decides |
| --- | --- |
| Chunking | OpenAI (static: max 800 tokens, 400 overlap, configurable) |
| Embeddings + search algorithm | OpenAI (hidden; hybrid/keyword behaviour not configurable by us) |
| top-k, score threshold | us (`TOP_K`, `MIN_SCORE`) |
| Citations | service (file_citation annotations) mapped to url/title/date via file attributes |
| Refusal | prompt rule ("REFUSE: ...") + no citation = refused; threshold if set |

## Fairness caveats for the comparison
- Answer model is OpenAI here; variant A uses Gemini. Different model = a confound. If time allows, run the pure-Python
  PoC with the same OpenAI model, or note it in the report.
- Default upload is whole pages (OpenAI chunks them), not the shared `chunks.jsonl`. Use `--source chunks` for equal chunking.
- Data is stored at OpenAI (US). Pages are public, but mention data location for the municipality.
- Not run against the real API yet (no key in the build environment): only the parsing/refusal logic was tested with
  a fake response. Parameter names follow the Responses API (`file_search` tool, `include=["file_search_call.results"]`,
  `ranking_options.score_threshold`); if something errors, check the OpenAI docs first.

## Things to note in the report
setup time, cost (uploaded storage + per-query), what we could NOT configure, whether it refuses off-topic questions,
whether Dutch terms (BSN/DigiD) and Spanish/Dutch questions retrieve the right page, latency per question.

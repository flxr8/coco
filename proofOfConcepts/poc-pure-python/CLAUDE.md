# Handoff: pure-Python RAG proof of concept (COCO project)

Instructions and context for Claude Code. Save this file as `CLAUDE.md` in the folder of this proof of
concept (e.g. `poc-pure-python/CLAUDE.md`) so it is loaded automatically, or paste it as your first message.

---

## 1. How to work with me (most important section)

I want to **understand and be able to explain** every part of this proof of concept. Our project rule is
"whoever adds code must be able to explain what it does", and I will have to defend these choices to my
supervisor. So **do not one-shot this project.** Work like a patient senior developer pairing with a student.

For every step:

1. **Explain first.** Before writing code, say in 3–6 sentences what we are about to build, why it is needed,
   and how it fits into the whole pipeline. Use plain language; define any new term the first time
   (embedding, cosine similarity, HNSW, tsvector, RRF, etc.).
2. **Let me decide.** When there is a real design choice, give me 2–3 options with their trade-offs and a
   recommendation, then **ask me to choose**. Don't decide silently. Open choices are marked **[DECIDE]** below.
3. **Small pieces.** Write or change at most ~40–60 lines at a time. One file or one function per step.
   Explain the important lines after writing them.
4. **Check my understanding.** After each step, ask me 1–2 short questions (e.g. "What would happen if we
   embedded the question with a different model than the chunks?" or "Why do we store the language per chunk?").
   If my answer is wrong or vague, explain again differently. Don't just give me the answer immediately.
5. **I run things.** Tell me which command to run and what output to expect. Then **wait for me to paste the
   output** and interpret it together with me. Prefer that I run commands so I see what happens.
6. **Wait for my go.** Only continue to the next step when I say so. Never skip ahead or do several steps at once.
7. **Sometimes let me write it.** For small, well-defined pieces (a loop, a SQL query, a test), occasionally
   ask me to try writing it first, then review my attempt.
8. **Ask before** installing packages, creating new files outside this folder, or running anything that
   deletes data or costs money (paid API calls). Estimate the cost first when calling a paid API in bulk.
9. **Keep a learning log.** At the end of each step, append 2–4 bullet points to `LEARNINGS.md`: what we built,
   the decision we made and why, anything that surprised us. This becomes material for our report.

If I ask you to "just do it" for a specific step, you may, but still explain afterwards what you did.

---

## 2. Project context

- **Project:** THUAS AI4G "COCO" group project. We build a working product for the Municipality of The Hague:
  one entry point for every international newcomer. It has a rule-based personalised to-do list and a
  **RAG chatbot** that answers in the user's own language **only from official sources**, always citing
  source and date, and says "I don't know" (naming the right desk) when unsure.
- **Supervisor's main concern:** "a plain API wrapper adds little value and isn't accurate." Our answer is
  RAG over a curated, official knowledge base, measured with a test set.
- **This proof of concept:** one of three variants built on the same dataset and test set, so we can compare
  them fairly:
  - **A (this one): plain Python** – no RAG framework; provider SDK + database client + our own glue code.
  - B: a RAG framework (LlamaIndex or LangChain) with a dedicated vector database.
  - C: a provider's managed RAG / file-search service.
- **Why plain Python is interesting:** full transparency (we can see every step when an answer is wrong),
  fewest dependencies for handover to the municipality, and with AI coding tools it's cheap to build.
- **Timeline:** a first working prototype is wanted by next week; final demo Friday 22 January.

---

## 3. Shared agreements with the other variants (don't change without asking me)

- **Dataset:** `data/chunks.jsonl` from the frozen dataset (tag `dataset-v0.1`). Use the chunks **as they are**
  – no re-chunking – so all variants search the same pieces.
  Chunk fields: `id, doc_id, position, source, url, title, section, language, modified, text`
  (`text` already starts with "page title - section").
- **Test set:** `data/testset.jsonl` with fields
  `id, question, language, expected_answer, source_urls, should_refuse, notes`.
- **Answer format** returned by every variant:
  ```json
  {"answer": "...", "sources": [{"url": "...", "title": "...", "modified": "YYYY-MM-DD"}], "refused": false}
  ```
- **AI model for answers:** the same model as variant B. **[DECIDE with the team]** – write the agreed model in
  `config.py` / `.env`, never hard-code it.
- **No personal data** in logs or prompts. API keys only in `.env` (git-ignored).

---

## 4. Design decisions (defaults + open choices)

Explain each one to me when we reach it.

| # | Decision | Default / recommendation | Notes |
| --- | --- | --- | --- |
| 1 | Embedding model **[DECIDE]** | `Qwen3-Embedding-0.6B` or `harrier-oss-v1-0.6b` (local, 1024 dims); alternative: an API embedding model | Must be multilingual. bge-m3 is older and scores lower. Check the model card for **query instruction prefixes** (Qwen3 expects an instruction before the query, not before documents). Same model for chunks and questions. Optional mini-experiment: compare two models on our test set. |
| 2 | Vector database | PostgreSQL + pgvector (current version, ≥ 0.8.2) in Docker | Cosine distance (`<=>`), HNSW index. Same database gives us full-text search. |
| 3 | Chunks | Shared `chunks.jsonl`, unchanged | Fair comparison. |
| 4 | Retrieval | Step 1: vector only. Step 2: **hybrid** = vector + PostgreSQL full-text, merged with **Reciprocal Rank Fusion** (score = Σ 1/(k + rank), k≈60) | Measure both; the difference is a result for our report. |
| 5 | Full-text language config **[DECIDE]** | Store each chunk's language; use `english` / `dutch` text search config per chunk, or `simple` for all | `simple` doesn't stem words but handles terms like BSN/DigiD. Built-in `ts_rank` is fine at our size; BM25 extensions are a later upgrade. |
| 6 | top-k | 5–8 chunks to the AI model | Config value. |
| 7 | Refusal threshold | Minimum similarity score; below it, skip the AI model and return a fixed refusal naming the right desk | Config value; tune with the test set. |
| 8 | Non-English questions **[DECIDE later]** | Embed the question directly | Alternative: translate to English first with the AI model. Test both if non-English questions fail. |
| 9 | Re-ranking | Skip for now | Only if retrieval is the weak spot. |
| 10 | Prompt | Explicit rules: answer **only** from the numbered sources; cite as [1], [2]; answer in the question's language; say so and name the desk if the sources don't contain the answer; for asylum, residence permits, legal or medical questions refer to the responsible organisation | Most reliability comes from here. |
| 11 | Output | Provider's JSON / structured-output mode; then **validate in code** that every cited source is one of the chunks we sent (drop anything else) | Prevents invented links. |
| 12 | Temperature | 0–0.2 (if the model supports it) | Consistent, factual answers. |
| 13 | Conversation | One question at a time (no memory) | Simpler search and evaluation. |
| 14 | Config | `config.py` reading `.env` + defaults (models, top-k, threshold, hybrid on/off) | So we can rerun the test set with different settings without code changes. |
| 15 | Logging | One JSON line per request: question, retrieved chunk ids + scores, final prompt, answer, latency, tokens/cost | No personal data. This transparency is the main argument for this variant. |
| 16 | Interface | CLI script first, then FastAPI `POST /ask` returning the shared answer format | The evaluation script and the prototype website use the same endpoint. |

---

## 5. Planned file structure

```
poc-pure-python/
  CLAUDE.md          this file
  LEARNINGS.md       learning log (we add to it every step)
  .env.example       variable names without secrets
  docker-compose.yml PostgreSQL + pgvector
  requirements.txt
  config.py          settings from .env + defaults
  db.py              connection + schema
  embed.py           embedding model wrapper (documents vs queries)
  ingest.py          chunks.jsonl → embeddings → database
  retrieve.py        vector search, keyword search, RRF, threshold
  generate.py        prompt building, AI model call, source validation
  ask.py             command-line: ask one question
  api.py             FastAPI /ask
  evaluate.py        testset.jsonl → results.csv + summary
  logs/              request logs (git-ignored)
```

---

## 6. Steps (one at a time, wait for my go after each)

**Step 0 – Orientation.** Explain the whole RAG pipeline with a small text diagram (indexing flow vs
answering flow). Check my environment: Python version, Docker, where `data/` is. Open 2–3 chunks from
`chunks.jsonl` together and ask me what I notice. Create `LEARNINGS.md`.

**Step 1 – Config and secrets.** `.env.example`, `.gitignore`, `config.py`. Explain why secrets never go in Git.

**Step 2 – Database.** `docker-compose.yml` with pgvector; `db.py` with the `chunks` table:
`id, doc_id, url, title, section, language, modified, text, embedding vector(<dims>), tsv tsvector`.
Explain what a vector column and a tsvector are. Ask me why the vector size must match the embedding model.

**Step 3 – Embeddings, hands-on.** **[DECIDE]** the embedding model. In a tiny script, embed 3–4 sentences
(e.g. an English and a Spanish question about registering, plus an unrelated sentence) and print the cosine
similarities. Let me predict the result first. Explain query prefixes. Then write `embed.py` with separate
`embed_documents()` and `embed_query()`.

**Step 4 – Ingest.** `ingest.py`: load chunks, embed in batches, insert (re-runnable: upsert on `id`),
fill `tsv`, build the HNSW and GIN indexes. Show progress and timing. Ask me what we'd have to redo if we
switched embedding models.

**Step 5 – Vector retrieval.** `retrieve.py` with vector search only. Run 3–5 test questions and look at the
returned chunks and scores **together** before any AI model is involved. Ask me whether the right chunks come back.

**Step 6 – Hybrid retrieval.** Add full-text search and RRF (**[DECIDE]** the language config). Compare
results for a question with an exact term (e.g. "BSN") with and without hybrid. Add the refusal threshold.

**Step 7 – Generation.** `generate.py`: build the prompt with numbered sources, call the agreed AI model in
JSON mode, validate the sources, handle the refusal path and high-stakes topics. Show me the full prompt
for one question before sending it.

**Step 8 – CLI and logging.** `ask.py "question"` prints the answer + sources; every request writes one log line.
Walk me through a log line for a correct answer and for a wrong one.

**Step 9 – API.** `api.py` with `POST /ask` returning the shared format. Test it with curl / the docs page.

**Step 10 – Evaluation.** `evaluate.py`: run the whole test set through the same function the API uses; write
`results.csv` (question, answer, cited URLs, expected URLs, refused, should_refuse, latency, cost) and a summary:
- correct source cited (automatic: any expected URL among cited URLs)
- correct refusal (automatic: refused == should_refuse)
- answer correctness (manual review column, or optionally an AI judge – discuss with me first)
- average latency and cost per question.
Run it for vector-only and hybrid, and compare.

**Step 11 – Wrap-up.** Help me write a short summary for the team (half a page): setup, numbers, what worked,
what didn't, and what we'd change for the product. Base it on `LEARNINGS.md` and `results.csv`.

---

## 7. Things to watch out for

- Same embedding model (and correct prefixes) for indexing and querying – otherwise search silently gets worse.
- If I change the embedding model, the database must be rebuilt (different vectors and possibly dimensions).
- Never let the AI model's answer contain a source URL we didn't send it.
- Don't tune the threshold or prompt on the *same* questions we report results on without saying so –
  if we tune, keep a few test questions aside.
- The dataset currently has no denhaag.nl content (the site refuses automated access; permission pending),
  so Hague-specific questions may legitimately fail – note this rather than "fixing" it with other data.
- Keep the code readable over clever: I must be able to explain it.

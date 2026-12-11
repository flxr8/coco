# Learning log – pure-Python RAG proof of concept (variant A)

What we built in each step, the decision we made and why, and anything that surprised us.
Material for the report.

## Step 0 – Orientation
- Two flows: indexing (chunks → embeddings → database, once) and answering (question → same embedding
  model → nearest chunks → prompt with numbered sources → AI model → validated JSON answer).
- We use the shared `dataset/data/chunks.jsonl` unchanged, so the three variants are compared on the same pieces.

## Step 1 – Config and secrets
- `config.py` holds every tunable RAG setting (embedding model + dims, top-k, refusal threshold, hybrid on/off,
  RRF k), so evaluation runs can compare settings without code changes. The answer model has no default: team decision.

## Step 2 – Database
- One `chunks` table holds each chunk twice: as an `embedding` vector (meaning, semantic search) and as a
  `tsv` tsvector (normalised words, keyword search for exact terms like BSN/DigiD). Same database for both.
- The vector size is fixed by the embedding model. Even with equal sizes, vectors from different models live
  in different "spaces" and can't be compared: switching models means re-embedding every chunk.
  The mismatch fails silently (bad results, no error), so `db.py` checks the table size against the config.

## Step 3 – Embeddings
- Chose `microsoft/harrier-oss-v1-0.6b`: local (free, questions stay on our machine), multilingual,
  1024 dims, best MMTEB score of the candidates (69.0, self-reported). Qwen3-Embedding-0.6B fits the same table.
- Toy experiment (2 questions × 3 texts): the ranking was right every time (registration > health insurance >
  recipe), but an unrelated text still scores ~0.25–0.35, not 0. Similarity is relative: the refusal
  threshold must be tuned per model, never assumed.
- The Spanish question found the English registration text first, but all its scores were ~0.1 lower than
  the English question's. A single threshold may refuse non-English questions too often (see decision 8).
- The query instruction lowered all scores but widened the gap between relevant and less relevant texts
  (EN: 0.22 vs 0.16 gap registration–health insurance). Separation matters for ranking, not the raw number.
- `embed.py`: `embed_documents()` (no instruction) and `embed_query()` (with instruction), normalised vectors,
  model loaded once; runs on the RTX 2050 GPU.

## Step 4 – Ingest
- `ingest.py` embeds all 1,631 chunks (text incl. its "title - section" first line, which gives a chunk its
  context) and upserts them on `id` in one transaction: re-runnable, no duplicates, never half-filled.
- Timing on an RTX 2050: 71 s to embed, under 1 s to store and build the HNSW index. Re-indexing after
  changing the embedding model is cheap at this size.
- HNSW = approximate nearest-neighbour graph; not needed for speed at 1,631 rows, but it is the setup
  we'd hand over. Filling `tsv` (keyword search) is postponed to Step 6 because it depends on the language-config
  decision and needs no re-embedding.

## Step 5 – Vector retrieval
- `retrieve.py`: question → `embed_query` → `ORDER BY embedding <=> q LIMIT k` (cosine distance, HNSW).
- 4 of 5 test questions found the right page at rank 1, including Spanish → English (0.664). The generic
  "register my address" question ranked "Moving within the Netherlands" first: the question doesn't say
  "from abroad", and the first-registration pages are split per newcomer type (student, asylum seeker, ...).
- Vector search never returns "nothing": the off-topic pizza question still got 6 hits at 0.55–0.56,
  only 0.07 below the weakest correct top hit (30% ruling, 0.630). Absolute scores differ per question,
  so a score threshold alone can't reliably detect "not in our data"; the prompt must also handle refusal.
- Several top-6 slots often go to chunks of the same page (4× the same government.nl Q&A), which
  leaves less room for other sources. Possible later fix: limit chunks per doc_id.

## Step 6 – Hybrid retrieval
- Decision 5: `english` text-search config (all chunks are English). It stems word forms together
  (registering/registration → `regist`), drops filler words and keeps BSN/DigiD/MVV intact; `simple` would keep
  filler words and miss word forms. `language` is stored per chunk, so Dutch pages can later use `dutch`.
- Keyword query uses OR instead of AND between the question's words; ts_rank rewards matching more words.
- Hybrid = top 20 vector + top 20 keyword, merged with RRF (1/(60+rank)); ranks, not scores, because cosine
  and ts_rank are on different scales. Every hit keeps its vector/keyword rank for transparency.
- Refusal threshold uses the best *vector* similarity (RRF scores mean nothing absolute). Provisional
  MIN_SCORE = 0.6, chosen from the Step 5 questions: tuned on them, so must be re-checked on held-out questions.
- First comparison (4 questions): both modes found the right top hit for BSN and DigiD; those terms are in
  page titles, so the embedding already catches them. Hybrid mainly reshuffled ranks 2–6.
- Where hybrid helped: "How much does an MVV application cost?" — the only chunk stating a fee
  ("This application costs € 321", scientific researchers page) was vector rank 15, keyword rank 1 → hybrid rank 5.
  The fee is permit-specific: the AI model must not present it as *the* MVV fee (IND pages are missing).
- Where hybrid adds noise: ts_rank has no word rarity (IDF). 'hagu' occurs in 467 of 1,631 chunks, so the pizza
  question's keyword hits are random "The Hague" pages. BM25 would fix this; noted as possible upgrade.
- Threshold warning: "How do I get a BSN?" — a core question — scored 0.604, just above MIN_SCORE 0.6, while
  pizza scored 0.564. The threshold must stay a coarse filter; the prompt does the real refusing.

## Step 7 – Generation
- Answer model: Gemini (free tier), pinned to `gemini-3.8-flash` (not the moving `gemini-flash-latest` alias,
  so evaluation runs stay comparable). Called through Gemini's OpenAI-compatible endpoint with the `openai`
  library: switching to Groq/Ollama/another provider = change LLM_BASE_URL + LLM_MODEL in .env. Variant B must use the same model.
- The prompt numbers the chunks [1]..[k] with their date but WITHOUT URLs; the model replies with source
  numbers, and our code maps numbers back to URLs. The model therefore cannot invent a link.
- Prompt rules target what retrieval showed: only-from-sources, refuse + name the desk, and "say which group
  a detail applies to" (the €321 researcher fee must not become "the MVV fee").
- Temperature: not sent by default. Google strongly advises keeping Gemini 3 models at their default 1.0
  (lower can cause looping/worse reasoning), which overrides the generic "0–0.2" advice in our plan.
- Code-side safety net after the model: citations outside 1..k are dropped, chunks of the same page are merged
  into one source and [n] markers renumbered; an answer with no valid source is replaced by a refusal.
  Two refusal paths are logged separately: "threshold" (no model call) and "model" (sources lacked the answer).
- First real answers: MVV answer followed rule 5 well (€321 "for scientific researchers", no general fee in the
  sources, check with IND). Spanish question → correct Spanish answer from English government.nl chunks.
  Pizza → refused by threshold, no model call (7 s, all of it loading the embedding model).
- Bug found: Gemini writes grouped citations like [3, 4]; our regex only handled [3], so those stayed as raw
  chunk numbers that didn't match the source list. Also the separate "cited" field disagreed with the markers
  in the text (Spanish: text used chunk 2, "cited" listed 5 instead). Fix: the markers in the answer text are the
  only source of truth; "cited" removed from the reply format; grouped markers parsed and renumbered.
- Latency ~50–60 s per answer was mostly Gemini "thinking". Added LLM_REASONING_EFFORT (default low) and
  separate timing of the model call.
- Observations for the prompt: the €321 source is from 2023 (fees change yearly) and the model didn't flag it;
  the model attached a source to the "ask your huisarts" advice, which came from our instructions, not a source.
- After the fix: all citation numbers match the source list, also with Gemini's "[1], [2], [3]" style.
- With LLM_REASONING_EFFORT=low the Gemini call took 33 s / 23 s (was ~47–58 s); n=2, so only indicative.
  Gemini's OpenAI-compatible endpoint doesn't report reasoning tokens. ~8–10 s per CLI run is loading the
  embedding model, which a running API server does only once.
- Repeated in a second run: health insurance treated as a "medical" question and the huisarts advice given a
  source citation. A consistent prompt issue (rule 6 + organisation list), not chance → candidate prompt fix.

## Step 8 – CLI and logging
- `ask.py "question"` (with --hybrid / --vector) prints answer + sources and writes one JSON line per question
  to logs/requests-YYYY-MM-DD.jsonl via `request_log.py`; `show_log.py` prints a line as a readable story.
- Each log line holds the settings, every retrieved chunk with similarity and vector/keyword rank, the full
  prompt, the raw model reply, the final answer + sources, the refusal reason, tokens and timings. So any wrong
  answer can be traced to its layer: retrieval (right chunk missing), generation (chunk there but ignored or
  misread), or the checks (refusal/threshold).
- Logs contain user questions → git-ignored; the product would need a retention limit or scrubbing.
- Walkthrough 1 (residence permit, hybrid): good, nuanced answer, but the log shows the best chunks (the
  government.nl Q&A, vector ranks 1–3, 376–528 chars) were NOT sent: they weren't in the keyword top 20, so RRF
  gave them only 1/61 ≈ 0.016, while chunks found by both searches (e.g. vec#10 + kw#2 ≈ 0.030) won.
  RRF heavily rewards "found by both", and our ts_rank (no length normalisation, no word rarity) favours long
  chunks that repeat "permit"/"residence". Hybrid hurt this question. Options to test: larger keyword candidate
  pool, ts_rank length normalisation, weighting vector higher, BM25.
- Walkthrough 2 (register address): a retrieval/data problem, not generation. No general "first registration"
  chunk exists (no denhaag.nl; International Centre pages are split per newcomer type). The model stayed faithful
  to what it got and split the answer per situation, but leads with "moving within the Netherlands".
- Display bug: "[1], [2]" for two chunks of the same page became "[1], [1]". Fixed: a run of markers is renumbered
  as one group.
- Gemini time varies wildly with the same settings: 23–92 s. Speed must be measured, not judged from one run.

## Step 9 – API (skipped)
- Decided not to build a FastAPI backend for the proof of concept: it adds no RAG insight. The CLI and the
  evaluation call the same `answer_question()` function an API would wrap (~20 lines with FastAPI if the
  prototype website ever needs it).

## Step 10 – Evaluation
- `evaluate.py` runs every test question through `answer_question()` in vector and hybrid mode, logs each answer,
  writes results/results-<time>.csv (with an empty `correct` column for manual review) and a summary per mode.
- Two automatic source checks instead of one: `retrieved_expected` (was a right chunk sent to the model?) and
  `cited_expected` (did the answer cite it?). Together they say which layer failed: retrieval or generation.
- The shared test set has only 5 template questions without source_urls/expected answers, so for now only
  refusal correctness and timing are measured; the source checks fill in automatically once the team adds them.
- First run (5 template questions × 2 modes): refusals 5/5 correct in both modes. The two refusal layers
  each did their part: asylum (0.582) refused by the threshold, Scheveningen restaurant (0.606, just above the
  threshold) refused by the model.
- But the asylum refusal counted as "correct" while pointing to the wrong desk: the fixed threshold text sends
  everyone to the International Centre, not the IND. refusal_correct alone doesn't check the referral.
- q001 ("register … from abroad"): wording "from abroad" made retrieval find the registration pages (0.776 vs
  0.724 for the vague version), but the answer is skewed to highly skilled migrants because those pages dominate.
- q002 (student health insurance): hybrid added the "part-time job → Dutch insurance required" chunk that
  vector missed: a small hybrid win.
- Gemini time 31–84 s per call, ~60 s even for a 42-token refusal: output length doesn't matter, so the delay
  is queueing/thinking on the free tier, not writing. Too slow for a live chatbot.
- Run of 9 Dec (20 questions × 2 modes, gemini-3.8-flash) is unusable: 29 of 40 rows are 429/503 errors. The
  `openai` library silently retried each failed call twice (up to 3 requests per question), which wastes a
  20-per-day quota and may explain part of the earlier long/variable response times. Retries are now off;
  `evaluate.py` waits 15 s between model calls, stops after 3 errors in a row and can redo single questions (--ids).
- Threshold 0.6 wrongly refuses two normal questions: housing (0.594) and DigiD vs BSN (0.593).
- 10 Dec: gemini-4-hydrogen and gemma-4-31b-it both returned 503 ("experiencing high demand"), even for a tiny
  request, and failed Hydrogen calls counted towards the 20-per-day limit. The free Gemini tier is too unreliable for evaluation
  runs. `evaluate.py` now stops at the first error by default (--max-errors).
- First complete run (10 Dec, Groq openai/gpt-oss-120b, 20 questions × 2 modes, 0 errors, ~1 s per model call).
  Correct refusals: vector 17/20, hybrid 15/20. The difference is NOT search quality: gpt-oss wrote 【3】
  instead of [3] for q001 and q013 in hybrid, so our check found no citation and refused. Fixed in check_sources.
- Remaining wrong refusals in both modes: q009 and q010 (threshold 0.6, although the right chunks were found) and
  q019 (correct medication answer, but the model gave no citation at all).
- A valid citation does not mean the claim is supported. Unsupported or over-general content: q001 (procedure for highly
  skilled migrants given as valid for everyone), q008 (status-holder checklist given to everyone), q018 (savings
  amount calculated by the model), q020 (KPN/Vodafone/T-Mobile are not in the cited chunk). Not visible in the refusal score.
- Changes after that run: MIN_SCORE 0.6 → 0.55, and stricter prompt rules 1 (no added names/amounts/calculations),
  2 (cite every sentence), 4 (never predict an application outcome) and 5 (name the group a rule applies to).
  Re-run of the 9 affected questions, hybrid: refusals 9/9. NOTE: tuned on these same questions, so not a fair score.
  Fixed: q009, q010, q019, q020 (no more invented providers), q018 (no invented total). Asylum still refused, now by the
  model and with the right desk (IND). Not fixed: q008 still gives the status-holder checklist to everyone,
  q001 only partly separates highly skilled migrants from others. Prompt rules alone don't solve the group problem.
- LLM_REASONING_EFFORT=medium (one run each): q008 fixed (no more status-holder items), q001 worse (highly-skilled-migrant
  procedure for everyone, no group mentioned). Model time still 1.3–2.3 s, total tokens per question ~2,000–2,500.
  q001's useful chunks are all about highly skilled migrants/researchers, so this is a retrieval/data gap + missing
  user profile, not something more reasoning solves.
- Search comparison without AI model (`compare_search.py`, 14 questions with expected URLs from
  poc-managed/testset_draft.jsonl): right page first: vector 12/14, hybrid 10/14; in top 6: 14/14 for both; MRR 0.89 vs 0.79.
  10 questions equal, hybrid worse on 3 (largest: Dutch GP question, rank 1 → 4), better on 1. Small sample, but the expected
  URLs were found by keyword search, which if anything favours hybrid. Conclusion for now: vector is the default (HYBRID=false).
  Likely cause for non-English questions: English keyword rules on English chunks match few useful words, so RRF adds noise.
- Full run 11 Dec 12:43 (gpt-oss-120b, medium, threshold 0.55, both modes): 0 errors, refusals 20/20 in both modes (tuned on these
  questions, so not a fair score). New error: q016 vector answered an English question in Dutch (rule 3 broken).
  Still wrong: q001 vector and q008 hybrid give group-specific steps to everyone; q018 vector gives the student budget as general.
- `format_results.py` turns an evaluation CSV into a readable Markdown report.

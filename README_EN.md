# RAG Chatbot: answers drawn exclusively from a document base

[![CI](https://github.com/OskarOG1/Chatbot-RAG/actions/workflows/ci.yml/badge.svg)](https://github.com/OskarOG1/Chatbot-RAG/actions/workflows/ci.yml)

A chatbot that answers questions about Allegro **only on the basis of the supplied articles**, never from the model's general knowledge. Every such answer links to its sources. When the answer is not in the base, the system refuses instead of making things up. A question outside the Allegro domain may get a short general answer with no sources, fenced in by its own set of gates (the third rung on the diagram below, switched off in the demo configuration through `OGOLNA_ON=false`).

**Demo: [ogflow.pl](https://ogflow.pl)**

Test corpus: 668 Allegro Help articles, two sections (buyer, seller) in two languages. An educational project, not affiliated with Allegro.

The whole chain is written without a RAG framework. The production dependencies are `sentence-transformers`, `faiss-cpu`, `rank-bm25`, `simplemma`, `morfeusz2`, `wordfreq`, `httpx`, `numpy`, `fastapi`, `uvicorn`. Retrieval, rank fusion, refusal gates, orchestration and streaming are all hand written.

> The full record of the work, every decision with its measurement and every hypothesis rejected by numbers, lives in a separate file: **[DECISIONS.md](DECISIONS.md)**. This README describes the system itself and its numbers.

---

## Numbers

| Metric | Result |
|---|---|
| Knowledge base | 668 articles, 3828 chunks: PL 354 art. (2386 chunks: 888 buyer, 1498 seller), EN 314 art. (1442 chunks: 641 buyer, 801 seller) |
| Retrieval accuracy, top 5 (2026-08-26, known-source sets) | buyer PL **0.700** · seller PL **0.950** · buyer EN **0.760** · seller EN **1.000** |
| Retrieval on 172 real questions (baseline `B`, `Auto` mode with label side) | `cytat` **51/172** · `hit@3` **86/172** · `hit@8` **106/172** |
| `Auto` vs explicit `Buying`/`Selling` (`strona_jawna`, 172 real questions) | `Auto`: `cytat` **54/172**, `hit@8` **109/172** · explicit matching tab: `cytat` **69/172**, `hit@8` **127/172** |
| Retrieval after aliases (77 PL questions with a known source) | reaches generation **76/77** · source among the links **62/77** · source ranked first **49/77** · correct section **70/77** |
| Answered without refusing, full pipeline (historical reference: Bielik-11B, GOLDEN, buyer PL, 50 questions) | **49/50** |
| Expected source present in the answer, full pipeline (historical reference: Bielik-11B, GOLDEN, buyer PL, 50 questions) | **40/50** |
| Answered without refusing, full pipeline (historical reference: Bielik-11B, 50 real forum questions) | **40/50** |
| False refusals on the coverage gate | PL 0/29 · EN 1/50 |
| Off-topic questions caught, full chain | PL **25/26** (reranker threshold 17, judge 8) |
| Unit tests | **717** unit tests, CI on every push and PR |
| Answering model | `MODEL` and `MODEL_EN` in `.env`, apertus 8B by default; a provider prefix routes the call through OpenRouter |

**Where these numbers come from.** The "retrieval accuracy" row is a historical 2026-08-26 measurement on the path that serves traffic: typo correction, embedding, BM25 and FAISS fused by RRF across both sections at once, reranker, side resolution through `strony.rozstrzygnij`. Sets: buyer PL and EN 50 questions each, seller PL 20, seller EN 19, all with a known source (`Pomiary/dane_measure.json` and `RAG/golden_*.json`). The earlier values in this row (buyer PL 0.840) came from a different configuration: one section instead of two and `k_surowe` 20 instead of 6, so they are not comparable and do not mean a regression.

**172-question real retrieval benchmark.** On the expanded real set (`Pomiary/zestaw_realny.json` 63 + `Pomiary/zestaw_realny_llm.json` 109, 0 zł, `Pomiary/POMIAR_R2_RETRIEVAL.md`, `Pomiary/POMIAR_R3_MIKS_STRON.md`), production baseline `B` (`K=18`, 128 window, `mmarco`) reaches `cytat 51/172`, `hit@3 86/172` and `hit@8 106/172`. A separate A/B measurement distinguishes default `Auto` mode (which keeps cross-section switching enabled for traffic arriving on the default tab) from an explicit click on `Buying` or `Selling` (`strona_jawna=true`): on the matching tab, locking out switches lifts `cytat` from `54/172` to `69/172` and `hit@8` from `109/172` to `127/172` (`p = 0.0001`), without taking hits away from users staying in `Auto`.

**The alias row is a different set.** 77 PL questions (GOLDEN 50, GOLDEN_SELLER 20, GOLDEN_SECURITY 7), measured after situational vocabulary was appended to the retrieval text. Against the state before aliases: source ranked first 49 against 42, source among the links 62 against 59, correct section 70 against 60. Eleven questions gained the right link, zero lost it.

**Known limitation and 3-way switcher.** Buyer PL and EN accuracy (0.700 and 0.760) stays clearly under the seller figures, because articles on accounts, logging in and GDPR overlap between the buyer and seller sections. On the buyer PL set all six switches to the seller section lost the expected source. Blocking those switches lifts the figure to 0.780, but it takes hits away from a user standing on the other tab, where it then drops to zero (`Pomiary/WYNIK_ZLA_ZAKLADKA.json`). The 3-way `Auto` / `Buying` / `Selling` switcher (`strona_jawna`) in the UI and API closes that gap: `Auto` keeps cross-section switching and Stage 2 active, while an explicit `Buying` or `Selling` selection locks the chosen section.

**About the gates.** The "off-topic questions" row measures the whole chain on 26 questions outside the base (`OOD_SPOZA_TEMATU` 19 plus `OOD_ALLEGRO_POZA_BAZA` 7). The remaining 3 questions from `OOD_DO_AUDYTU` were skipped on purpose, because they are reasonable seller questions the base can answer, so letting them through is not an error. How the work splits: the reranker threshold stops 17, the context judge 8, one leaks. False refusals on golden: 4/50.

**The refusal gate rests on the judge.** The reranker threshold alone stops 17 of the 26 out of base questions, the judge catches the rest, and the judge is a model call. When it is unavailable the request goes through and lands in the log as `bramki_pominiete`, and the leak grows from 1/26 to 9/26. No threshold closes that gap: Allegro questions the base cannot answer get higher reranker medians than golden questions (+2.65 against +2.61), because the reranker measures topical similarity, not the presence of an answer.

**Accuracy measures retrieval alone, not the answer.** Positions 4 and 5 never once held the expected source on any PL set, so top 3 and top 5 give the same figure.

**The three historical full pipeline rows were measured on Bielik-11B.** The 49/50, 40/50 and 40/50 figures predate the switch of the answering model (to `apertus-8b-instruct`) and were not repeated. They describe the same chain with a different generating model, so treat them as a historical reference point, not the current state. GOLDEN has a known source, so both refusal and hit are counted. The 50 real questions are hand sifted Allegro questions from `RAG/pytania_realne.jsonl` (5096 forum entries) with no known source, so only whether the system answered at all is counted: 8 context judge refusals, one each on the reranker gate and on "the model does not know".

---

## How it works

```mermaid
flowchart TD
    Q["User question"] --> F["Input filters:<br/>empty / too short / too long / foreign alphabet / injection / history"]
    F --> K["Typo corrector<br/>Damerau and Levenshtein + word frequency threshold"]
    K --> E["mmlw embedding<br/>prefix 'zapytanie: '"]
    E --> H["A single hybrid search across both sections<br/>(strony.agenci_wszystkich_stron: BM25 + FAISS, RRF → 18 candidates per section)"]
    H --> RR["Reranker: cross-encoder on question/(title + chunk) pairs<br/>128 token window → strony.rozstrzygnij (margin 0.5 in Auto mode, locked when strona_jawna, top 8 + przytnij_kontekst)"]
    RR --> G1{"Gate 1<br/>reranker score below threshold?"}
    G1 -- yes --> D1["Stage 1 refusal (prog_rerank)"]
    G1 -- no --> G2{"Gate 2<br/>LLM judge: are context and question on the same topic?"}
    G2 -- NO --> D2["Stage 1 refusal (sedzia)"]
    G2 -- YES --> GEN["Generation: answering model<br/>system prompt + conversation history + context"]
    GEN --> C["Mapping [n] citations to sources, link cleanup"]
    C --> G3{"Gate 3<br/>coverage below threshold, model says it does not know<br/>or refuses within the first 160 characters?"}
    G3 -- yes --> D3["Stage 1 refusal (coverage / refusal)"]
    G3 -- no --> A1["Answer + Sources"]
    D2 --> S2["Stage 2 (Auto mode only): the same chain on the other section<br/>(from the shared search results)"]
    D3 --> S2
    D1 --> G4{"Gate 4 (when OGOLNA_ON=true)<br/>Allegro question, blocked topic<br/>or refusal that landed close to the base?"}
    S2 -- hit --> A2["Answer + Sources + section swap note"]
    S2 -- "refused again" --> G4
    G4 -- yes --> D4["Refusal, reason from stage 1"]
    G4 -- no --> OG["Stage 3 (optional, off in the demo: OGOLNA_ON=false):<br/>general layer, the model alone, no context from the base"]
    OG --> G5{"Gate 5<br/>answer empty, too long or carrying a specific<br/>(amount, deadline, statute, address, phone, URL)?"}
    G5 -- yes --> D4
    G5 -- no --> A3["Short general answer, no sources"]
```

**Three independent refusal gates on the first rung.** Before retrieval the system drops empty questions, anything shorter than 3 characters or longer than 500, and prompt manipulation attempts: 95 injection patterns and 3 suspicious address patterns in `guards.py` (matched also after Unicode format characters of category `Cf` are stripped, Cyrillic homoglyphs are folded back, leetspeak is undone, spaced out letters are joined and typoglycemia is corrected), backed by a Morfeusz2 analysis of verb forms (`rozkaz_po_znaczniku`) and by a check of both the `user` and the `assistant` turns in the conversation history. Before generation: if no chunk clears the reranker threshold the model is never called at all, and borderline questions are judged by a separate, cheap model call. After generation the system computes coverage: the share of IDF weighted answer words that actually occur in the context.

**The third rung answers without the base, but never about Allegro.** When both sections refuse (or stage 1 stops on the reranker threshold), the question goes to the optional general layer (`src/ogolna.py`, `OGOLNA_ON` kill switch, off in the demo configuration through `OGOLNA_ON=false`). That layer rejects anything that looks like an Allegro question, touches a blocked topic, or was refused close to the base, and it discards the generated answer if it carries any specific: an amount, a deadline, a statute, an address, a phone number or a link.

**The judge runs in parallel with generation.** The first 40 tokens wait in a buffer for its verdict, so the gate costs nothing in time to first token. When a post-generation gate rejects an answer that already reached the browser, the client receives a `reset` event and clears what it has shown.

**A conversation layer sits in front of RAG.** `src/rozmowa.py` classifies greetings, thanks, questions about the bot itself and control turns ("simpler", "expand", confirmations) before anything reaches retrieval, so those turns spend neither a search nor a gate.

**Your data can stay on the server.** Retrieval, embeddings and reranking all run locally. The generating model can be local too.

---

## Retrieval

| Parameter | Value |
|---|---|
| Candidates after RRF | `K_SUROWE_SEKCJI` = 18 per section (one shared query through `strony.agenci_wszystkich_stron()`) |
| Chunks handed to the reranker | `K_SUROWE_SEKCJI` = 18 per section |
| Reranker window | `RERANKER_MAX_LEN` = 128 tokens, the pair holds the article title plus the chunk |
| Context passed to generation | `K_CHUNKOW_SEKCJI` = 8 after `strony.rozstrzygnij`, trimmed by `przytnij_kontekst` (4 point margin, at least 3 chunks) |
| Reranker threshold | PL −4.0 (calibrated at K=18, a 128 window and the clean BM25 tokenization), EN −3.6 |
| Coverage threshold | PL 0.20, EN 0.35 |
| Minimum section margin | `PRZEWAGA_SEKCJI_MIN` = 0.5 |
| Conversation history window | 3 turns (`OKNO_HISTORII` = 6, API limit `MAX_WPISOW_HISTORII` = 6 messages) |

**The threshold depends on `K_SUROWE_SEKCJI` and the reranker window.** In `src/lang_config.py` the Polish threshold is −4.0 (`Pomiary/POMIAR_PROG_GLOBALNY_K18.md`, measured at `K_SUROWE_SEKCJI=18`, `RERANKER_MAX_LEN=128`, `RERANKER_INT8=true` and the normalized BM25 tokenization). At −4.0, 70/70 golden questions pass, 6/7 account takeover questions pass (5/5 of those that found the article), 50/50 typo questions pass after `spell.correct`, and 14/19 off-topic questions are dropped for free (the earlier −2.75 from the K=6 calibration lost 4 good questions: down to 69/70 golden, 5/7 security and 48/50 typos).

**Clean BM25 tokenization.** `tokenizacja()` in `src/rankings.py` had two bugs: punctuation glued to a word broke lemmatization, and trigrams were computed before Polish diacritics were stripped. After the fix the four `.bm25` indexes were rebuilt atomically, locally and on the server (0 bad tokens), with no embedding recomputation. On the hybrid path with the reranker (K=18, 128 window, int8, `Pomiary/measure_bm25_tokenizacja.py`) GOLDEN hit@5 rose from 0.960 to 0.980, GOLDEN_LITEROWKI from 0.920 to 0.960, and the seller golden set stayed at 1.000. On the real question set (63 forum questions, the full production path with side resolution, `Pomiary/measure_realny_pr118.py`) the gain does not carry over: hit@3 42/63 in both variants, hit@5 44 against 45, one question won and one lost in pairs. The fix removes a bug in the code and breaks nothing, but it does not raise accuracy.

**The −4.0 threshold on real questions.** On the same real set, where every question has an answer in the base, −4.0 lets through 57/63 questions against 50/63 at −2.75, and refusals despite the source being in the context drop from 7 to 2. The median top1 of real questions is −1.105 against +1.246 on GOLDEN, so real questions sit much closer to the threshold than the tuned set. Counted together with the gate (the question clears the threshold and the source is in the top k), the state before PR 118 (old tokenization, −2.75) against the current one gives hit@1 21 → 26, hit@3 39 → 42 (0.619 → 0.667) and hit@5 39 → 43 over 63 questions. Almost all of the gain comes from the threshold, and in pairs (hit@3: 4 won, 1 lost, p 0.375) it is not yet statistically significant at this sample size. These figures put the user on the tab from the question's label. In the log 876 of 887 turns sit on the default buyer tab, so seller questions arrive from the wrong side. With everyone on the buyer tab, gated hit@3 goes 36 → 40 (0.571 → 0.635), hit@1 19 → 25 (6 won, 0 lost in pairs, p 0.031), sellers hit 16/28 instead of 18/28, and 23 of 63 questions are moved to the other tab. The off-topic side is measured only on curated sets, because the real set contains no such questions.

**Section resolution.** A single hybrid search (`strony.agenci_wszystkich_stron()`) runs across both sections at once, the reranker scores the candidates in a 128 token window, and `strony.rozstrzygnij` picks a side only after reranking. The UI and API (`ChatRequest.strona`, `strona_jawna`) distinguish the default `Auto` mode (`strona='auto'`, `strona_jawna=false`, normalized internally to `kupujacy`) from an explicit `Buying` or `Selling` tab selection (`strona_jawna=true`). In `Auto` mode, switching to the other section requires a 0.5 point margin, and when stage 1 falls on the judge, coverage or "the model does not know" gate, stage 2 reruns the gates and generation on the other section from the results already fetched. When the user explicitly selects `Buying` or `Selling` (`strona_jawna=true`), `strony.rozstrzygnij(..., zablokowana=true)` locks the chosen section and stage 2 is skipped so the explicit choice is never overridden. The optional stage 3 (`OGOLNA_ON`, off in the demo `.env`) starts only after a RAG refusal.

**Retrieval aliases.** Chunks of selected articles get situational vocabulary appended (`src/aliasy.py`), added only to the text that feeds BM25, the embedding and the reranker pair, never to the prompt or to the displayed content. The article on recovering account access never uses the words "broke in", "took over" or "unauthorized", which kept five of seven victim phrasings out of the candidate six entirely. After the alias the family's median top1 moved from −1.709 to 0.591, and the OOD columns of the threshold calibration did not move at all.

---

## Technology choices

| Component | Choice | Why |
|---|---|---|
| Embeddings | mmlw (PL), multilingual-e5-base (EN) | Trained for Polish, captures meaning better than a multilingual model |
| Vector store | FAISS | Local, fast, plenty at this scale |
| Lexical retrieval | BM25 + lemmatization + trigrams | Embeddings alone missed questions built around specific words |
| Reranker | mmarco-mMiniLMv2 (118M) | 26x faster than bge-v2-m3 at the cost of one hit; after the experiment with the title in the pair and a 192 window (3.81x faster than 512) the production window was set to `RERANKER_MAX_LEN` = 128 |
| Answering model | configurable through `MODEL` | On 11 real PL questions apertus 8B beat Bielik-11B in 11 pairs out of 11, median 3.45 s against 6.54 s, worst case 6.3 s against 22.7 s |
| Context judge | Bielik-11B (PL), Olmo-3-7B (EN) | Decoupled from the answering model, a YES/NO decision is lighter than generation |

**The judge and the mail have their own variables.** `SEDZIA_MODEL` and `EMAIL_MODEL` are independent of `MODEL`. The judge deliberately so, because a YES/NO decision is a different task than generation. The mail draft (`src/agents_mail.py`) reads `EMAIL_MODEL` and passes it explicitly to the client (`nowy_klient(model=EMAIL_MODEL)`), so OpenRouter prefixes work the same way in every call.

**Provider router.** A model prefixed `openai/`, `anthropic/`, `google/`, `x-ai/` or `deepseek/` goes through OpenRouter, everything else through `LLM_BASE_URL`. `src/koszty.py` holds input and output rates per million tokens and sums the cost per turn, including the judge and mail draft calls.

The reasoning with numbers, including the rejected variants, is in [DECISIONS.md](DECISIONS.md).

---

## Performance measurements

| Change | Before | After |
|---|---|---|
| Reranker (historical experiment): title in the pair, 192 window, k=12 | reference point | **3.81x** faster, higher accuracy |
| Reranker: mmarco-mMiniLMv2 instead of bge-v2-m3 | reference point | **26x** faster, one hit fewer |
| Embedding rebuild after pulling one article | 220 minutes over 2121 chunks | **162 seconds** (2095 rows copied, 26 computed, cosine 1.000 against a full rebuild) |
| Trimming the judge's context | 72.7 ms saved | rejected: it breaks the gate at every limit, off by default |

**Assembling the matrix instead of recomputing it.** A chunk whose retrieval text is identical to the old corpus keeps its old row. Only new texts and every aliased chunk are computed, because for the latter there is no way to tell whether the old vector already carried the alias. Safety catch: above 40 new texts the script aborts, because more than a single pulled article has changed by then.

**Three artifacts must be refreshed together.** `chunks_*.json`, `*.bm25` and `*.faiss` each have their own in-process cache, invalidated by their own file timestamp. Both `ranking_faiss` and `ranking_bm25` raise an explicit `ValueError` when the index size does not match the loaded chunks, and a dedicated test (`tests/test_wektory_pozycyjnie.py`) guards the positional match between vectors and chunks.

---

## Security and robustness

**Prompt manipulation.** The input filters in `src/guards.py` combine 95 injection patterns, 3 fake address patterns and a Morfeusz2 analysis of verb forms (`rozkaz_po_znaczniku`), applied to normalized variants of the query (Unicode format characters of category `Cf` stripped, Cyrillic homoglyphs folded back, leetspeak undone, spaced out characters joined, typoglycemia corrected). `sprawdz_historie` checks both the `user` and the `assistant` turns. The real defence remains grounding the answer in the context plus the coverage gate. A pattern filter is one layer, not the whole story.

**Closed parameters of the public `/chat` and a history limit.** The public `ChatRequest` model exposes none of the internal switches (`bielik_model`, `sedzia`, `ogolna`, `przepisz`, `bez_korekty`), so a client cannot switch the judge off, force the general layer or pick a paid model. The request history is capped at `MAX_WPISOW_HISTORII` = 6 messages (3 turns, in line with the trimming on the frontend side). The security test set from the audit: 13/13 passed, 0/70 false blocks on golden questions (`Pomiary/measure_audyt_bezpieczenstwo.py`).

**Logs without personal data.** `trudne.jsonl` receives only unrecognized single words, never a whole question. The analytics log stores the question text only after redaction: emails, phone numbers, order numbers and URLs become `[ukryte]`.

**Rate limits.** The global one (15/min, 200/day by default) protects the API budget, the per IP one (10/min, 40/day) protects against a single abusive client. Ratings and the panel have their own, looser thresholds. Sending mail has the tightest limit of all, because it is the only real external call.

**Failures never block an answer, but they always leave a trace.** When the judge or the IDF data are unavailable, the gate is skipped and the request is logged with `bramki_pominiete`. Results with a non empty `bramki_pominiete` list never enter the answer cache, and `cache_pobierz` returns a copy of the entry. When more than 20 percent of the last 50 requests skipped a gate, the server shouts on stderr. The main model has an automatic fallback to a backup one, and an error in `przepisz_zapytanie` falls back safely to the original question.

**Without a token the panel is closed, but collection keeps running.** Without `ADMIN_TOKEN` the ticket queue and the statistics reset answer with 503, while user tickets keep being written. Without a valid `x-admin-token` header, `/admin/oceny` hides the `pytanie`, `odpowiedz`, `id_zapytania` and `cechy` fields, and `/admin/statystyki` returns an empty `top_pytania` list. The reset is the only irreversible operation, requires an `x-admin-token` header, and archives the log instead of deleting it.

**Server and backups.** On the VPS `PermitRootLogin` and `PasswordAuthentication` are switched off, so the server accepts neither root logins nor passwords. Administration goes through a separate account with `sudo` and the `docker` group. Backups are pulled by a restricted `ragbackup` account that can read only `/opt/backup/rag` (permissions 2750) and has no access to `docker/.env`. The `docker/pobierz-backup.ps1` script has no hardcoded server address, it reads it from the `BACKUP_SERWER` variable.

---

## API and frontend

Backend: **FastAPI**. `POST /chat` returns JSON (answer, sources, citations), `POST /chat/stream` runs the same pipeline over SSE. Beyond that: `POST /send-email`, `POST /ocena`, `POST /zgloszenie` and `GET /health`. Behind the panel: `GET /admin/statystyki`, `/admin/oceny`, `/admin/kolejka`, `/admin/kolejka/eksport`, `/admin/eksport` plus `POST /admin/kolejka/odpowiedz` and `/admin/resetuj-statystyki`.

The SSE stream carries five event types: `krok` (what the system is doing right now), `token` (a fragment of the answer), `reset` (a gate rejected what already reached the browser), `wynik` (end of turn with citations) and `blad`. Handling `reset` is mandatory in any client.

Every turn writes the decision features to the analytics log: `rerank_top1`, the chunk count, `zrodlo_top1`, the judge's verdict, the coverage value, the ladder stage, the chosen side, the refusal reason out of `prog_rerank`, `sedzia`, `pokrycie`, `model_nie_wie`, `jawna_odmowa`, `brak_generacji`, plus latency and token cost. The panel turns that into distributions, latency quantiles and daily series.

Frontend: **Next.js 16 / React 19** (`frontend-next/`, about 8.0k lines of TSX and TS). Chat with live streaming, clickable citations, a mail editing panel with draft discarding, a 15 second undo window and correction after sending, plus the analytics panel under `/admin` with Recharts plots. The browser never talks to FastAPI directly, everything goes through Route Handlers, so one origin and no CORS. The `/api/chat` Route Handler returns a JSON 502 when the backend is unreachable and keeps the real status code and `content-type` on errors, while the chat client checks `res.ok` before reading the SSE stream and trims the history it sends to the last 6 messages. The fonts in `layout.tsx` load the `latin-ext` subset, so Polish characters never fall back to a substitute font.

**Citations.** The prompt requires `[n]` markers and forbids bare URLs. The code strips links from the text and maps `[n]` to a source. Citations exist purely for display, refusal is driven by coverage, not by the presence of `[n]`.

**Contextual suggestions.** After each answer three follow-up questions are offered, built from the subheadings of the top ranked article, with no model call.

**Conversation memory.** A 3 turn window. Follow-ups detected by a cheap detector are rewritten by the model into standalone questions before retrieval, so "what if the seller does not reply?" after a question about complaints lands correctly.

---

## Bilingual path and sending mail

A second, parallel path for English speaking customers: its own embedder (`multilingual-e5-base`), its own index, its own judge and its own refusal thresholds (`prog_rerank` −3.6, `prog_pokrycia` 0.35 against −4.0 and 0.20 for Polish). The language is picked by word frequency detection rather than a switch, so a Polish question always gets a Polish answer.

The mail editing panel has a real send button. The message goes to a fixed demo seller inbox, and the customer address receives only a confirmation with the ticket number, a sanitized category (no control characters) and an information clause, without echoing the raw message body (`tresc`), over the Resend REST API, no SMTP. Without a configured `RESEND_API_KEY` sending returns a clear configuration error, never a false success. The server log stores only the ticket number, the category, the provider's refusal reason and the outcome, never the address or the body.

---

## Learning loop from production

A refusal whose reason is `prog_rerank`, `sedzia`, `pokrycie`, `model_nie_wie`, `jawna_odmowa` or `brak_generacji` can be escalated to the ticket queue (`RAG/kolejka.jsonl`, twelve character hex id, 30 day retention on the address). The panel labels a ticket `luka_w_bazie`, `prog_za_wysoki`, `poza_zakresem` or `spam`. For a knowledge gap, `src/petla.py` assembles the review list with a proposed source and its reranker score, `src/dociagnij.py` pulls the missing article into the corpus, and `src/zastosuj_przeglad.py` applies the human decisions.

The URL gate in `dociagnij.py`: 184 of 184 real buyer help URLs pass, 7 of 7 URLs with the wrong path depth, the wrong host or an `http` scheme are rejected before any fetch.

The first closed loop on a live ticket: pulling the missing article plus an alias lifted the reranker score for that question from −3.568 to +2.548.

---

## Repository layout

```
src/            backend: pipeline, gates, retrieval, agents, API, learning loop
frontend-next/  Next.js frontend, chat and analytics panel
tests/          717 unit tests, no model calls
docker/         compose, API Dockerfile, Caddy, backup scripts
RAG/            corpus in git (chunks*.json, docs*/*.md, zestaw_regresji.json); indexes and logs outside git
Pomiary/        measurement scripts and reports (measure_*.py and outputs/ outside git)
```

Git tracks the corpus files `RAG/chunks*.json`, the source articles `RAG/docs*/*.md` (`docs/`, `docs_sprzedaz/`, `docs_sprzedaz_en/`) and `RAG/zestaw_regresji.json`. The built indexes and working files (`*.bm25`, `*.faiss`, `*.npy`, `*.pkl`, `*.jsonl`, including `log_analytics.jsonl`, `kolejka.jsonl` and `trudne.jsonl`) are ignored by Git. The ETL scripts (scraping, chunking, corpus merge, embedder, index build) are in `src/`.

Details: [DECISIONS.md](DECISIONS.md).

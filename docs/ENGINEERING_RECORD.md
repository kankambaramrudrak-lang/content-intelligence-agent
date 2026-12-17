# Engineering and Project Record (Document A)

Rule: only real outputs go here. Anything not yet run is marked UNVERIFIED.

## 1. Requirements
See the original brief and PLAN.md. Mandatory: Hindsight (Vectorize), Band AI desktop (see section 11), working demo, repo, per-member article/post/video.

## 2. Architecture decisions
See PLAN.md sections 3, 4 and 7. Key choices: one Hindsight bank per brand; only `memory/store.py` talks to Hindsight; fixed pipeline agent (no LLM tool use).

## 3. Technology selection
Python, Streamlit, Hindsight Cloud, Groq, CSV input, Git/GitHub. Tools used to write code: Codex and Antigravity (free tiers), planned by Claude.

## 4. Repository structure
Created so far: `.gitignore`, `.env.example`, `requirements-smoke.txt`, `scripts/smoke_test.py`, `scripts/groq_check.py`, `tests/test_groq_check.py`, `docs/`. Step 2 adds `src/cia/` (see docs/CODEX_HANDOFF_STEP2.md).

## 5. Implementation history
| Block | Date | What happened |
|---|---|---|
| H0-H1 | 2026-12-17 | Skeleton + smoke test script written. |
| H1 (run 1-2) | 2026-12-17 | User ran the smoke test on Windows (section 14). Hindsight passed; Groq reply was empty; aiohttp cleanup warning. |
| H1 (fix) | 2026-12-17 | Strict Groq validation + Hindsight client cleanup added. |
| H1 (re-run) | 2026-12-17 | User re-ran on Windows: all checks passed, Groq reply non-empty, no cleanup warning. **Step 1 complete.** |
| H2 | 2026-12-17 | Step 2 (memory layer + isolation) handed to Codex; see docs/CODEX_HANDOFF_STEP2.md. |

## 6. Commands and configuration
Windows PowerShell setup (run in the project folder):
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-smoke.txt
copy .env.example .env     # then edit .env with real values
python scripts\smoke_test.py
```
If PowerShell blocks activation: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 7. API integrations: verified facts

### VERIFIED by executing code (offline introspection of the installed package)
- Installed in a clean venv on Python 3.13.18: `hindsight-client 1.3.2` (latest on PyPI at that moment), `groq 1.7.0`.
- `Hindsight.__init__(base_url: str, api_key: str|None=None, timeout: float=300.0, user_agent=None, max_attempts: int=3)`. `base_url` is REQUIRED.
- `create_bank(bank_id, name=None, mission=None, ..., retain_mission=None, observations_mission=None, reflect_mission=None, background=None)` exists.
- `retain(bank_id, content, timestamp=None, context=None, document_id=None, metadata=None, entities=None, resolve_entities=None, tags=None, update_mode=None, retain_async=False, ...)`.
- `retain_batch(bank_id, items, document_id=None, document_tags=None, retain_async=False, ...)`.
- `recall(bank_id, query, types=None, max_tokens=4096, budget='mid', ..., tags=None, tags_match='any' | 'all' | 'any_strict' | 'all_strict' | 'exact', ...)`.
- `reflect(bank_id, query, budget='low', context=None, max_tokens=None, response_schema=None, tags=None, tags_match=..., include_facts=False, ...)`.
- `delete_bank` exists.
- Response fields: RetainResponse(success, bank_id, items_count, var_async, operation_id, operation_ids, usage); RecallResponse(results, trace, entities, chunks, ...); each RecallResult has (id, text, type, context, tags, document_id, metadata, scores, ...); ReflectResponse(text, based_on, structured_output, structured_output_error, usage, trace).
- Correction to PLAN.md: plan said tag modes were any/all/_strict; the real signature also has `exact`. Default `tags_match` is `'any'`, which is the weaker mode, so we must pass a strict mode explicitly.

### UNVERIFIED (needs a live run)
- Cloud base URL (two candidates found in third-party docs; the Cloud dashboard is the authority).
- Whether `create_bank` on an existing id errors or upserts.
- Whether retain is synchronous or needs time before recall returns results (script polls up to ~60s).
- Real recall/reflect output content and latency.
- Whether strict tag filtering and separate banks actually prevent leakage (the smoke test checks this).
- Groq: which models your key can use and your free-tier rate limits.

## 8. Errors and fixes
| Date | Error | Cause | Fix |
|---|---|---|---|
| 2026-12-17 | `CONNECT tunnel failed, response 403` to api.hindsight.vectorize.io and api.groq.com | Claude's cloud workspace only allows package registries | Not a project bug. Run the smoke test on your own machine. |

## 9. Testing results
See section 14 for the user-run smoke test. Unit tests: `tests/test_groq_check.py`, 7 passed (run by Claude offline with pytest, 2026-12-17).

## 10. Security controls so far
- `.gitignore` ignores `.env`: `git check-ignore -v .env` printed `.gitignore:2:.env	.env` (observed).
- Smoke test redacts key values from its own output (implemented; not yet exercised with real keys).

## 11. Band AI desktop requirement
STATUS: UNRESOLVED. The brief says it is mandatory, but I could not find the official wording.
- Searches found other HackwithHyderabad repos (3.0 and 4.0) but none quoted a Band rule. One page I read says "See the supplied event documents for authoritative submission requirements." Two fetches of another repo were blocked by a fetch rate limit, so that page is unread.
- Separately, an unrelated "Band of Agents" hackathon exists (Band + Codeband + NativelyAI; agents must coordinate through the Band Agent API). It is not proven to be the same program. Do not treat it as the rule.
- ACTION for you: paste the exact Band AI paragraph from the problem statement or organizer email. Until then we cannot design how to satisfy it.

## 12. Deployment and submission
Not started. Final checks list in PLAN.md section 16.

## 13. Known limitations
Demo-grade authentication only. Not production-secure. No formal audit.

## 14. Smoke test results

### 14a. Run reported by the user (Windows, Python 3.11.9, hindsight-client 1.3.2, groq 1.7.0, endpoint api.hindsight.ai)
Source: results the user typed from their terminal; I did not see the raw log file. Labeled as reported.

| Check | Result |
|---|---|
| Cloud base URL | `api.hindsight.ai` works (resolves the URL question in section 7) |
| create_bank x2 | Passed |
| retain (both banks) | Passed |
| recall from Alpha | Passed; returned expected Alpha content and canary |
| Isolation A -> B and B -> A | Passed both directions (no canary leaked) |
| reflect | Passed; returned `ReflectResponse` |
| delete_bank x2 | Passed |
| Groq: list models | Passed; 11 models visible; `openai/gpt-oss-120b` among them |
| Groq: chat call | **API call returned without exception, but `reply: ''` (empty). NOT a pass.** |
| Process exit | `SMOKE TEST PASSED` was printed, then an aiohttp "Unclosed client session / Unclosed connector" warning |

Note: the first script counted an empty reply as success. That was a bug in our test, not a Groq result.

### 14b. Issue 1: empty Groq reply
- Observed (user-reported): `reply: ''`; model `openai/gpt-oss-120b`.
- Verified offline in the installed `groq 1.7.0`: chat messages have a separate `reasoning` field, and `create()` accepts `max_completion_tokens`, `reasoning_effort` (none/default/low/medium/high) and `reasoning_format`.
- Our original call used `max_tokens=10`.
- **Hypothesis, NOT yet confirmed:** gpt-oss is a reasoning model that "thinks" before answering; with only 10 tokens, the budget was used up before any visible answer, giving empty `content` and `finish_reason="length"`.
- Changes made: `max_completion_tokens=1024`, `reasoning_effort="low"` (only for `openai/gpt-oss*` models), and a strict check in `scripts/groq_check.py` that FAILS on: no choices, empty/None/whitespace content, `finish_reason="length"`, or reply not containing `groq-ok`. The smoke test prints diagnostics (finish_reason, content length, reasoning length, completion tokens).
- Status: **CLOSED** by the re-run in 14e (non-empty `groq-ok`). Caveat: the re-run is consistent with the token-budget hypothesis but the original failure's cause was never directly observed, so keep `max_completion_tokens` generous for gpt-oss models.

### 14c. Issue 2: unclosed aiohttp session
- Cause (verified from the installed package source): `Hindsight` owns an internal `ApiClient` that holds the aiohttp session. It has `close()` (and a context manager that calls it). Our script never called it.
- Reproduced offline by Claude against a local dummy HTTP server: without `close()` the "Unclosed client session" warning appears; with `close()` it does not.
- Fix: the client is registered in a `contextlib.ExitStack`, closed on the failure path (`fail()`), before printing success, and via `atexit` as a backup. Checked offline against the local server on success, failure and crash paths: no warning on any.
- The warning was not suppressed.
- Status: **CLOSED** by the re-run in 14e (no warning appeared).

### 14d. Not touched
Hindsight steps [1]-[5] and [7] are unchanged.

### 14e. Re-run after fixes (Windows, user-reported)
Evidence level: the user typed these results from their terminal. I have not seen the raw log (`docs/evidence/smoke_test_output.txt` has not been shared). Earlier run (14a) had the same evidence level; the difference is that this run includes the exact Groq diagnostics line. If you want stronger evidence for judges, commit `docs/evidence/smoke_test_output.txt` after checking it contains no secrets (the script redacts keys, but read it first).

| Check | Result |
|---|---|
| create_bank, retain, recall, reflect | Passed |
| Isolation A->B and B->A | Passed both directions |
| Groq list models | Passed |
| Groq chat | Passed: reply `groq-ok`; `finish_reason='stop'`, `content_len=7`, `reasoning_len=36`, `completion_tokens=23` |
| Banks deleted | Passed |
| aiohttp "Unclosed client session/connector" warning | Not present |

**Step 1 status: COMPLETE** for its scope (SDK, Cloud URL `api.hindsight.ai`, bank creation, retain/recall/reflect, bank-level isolation, Groq non-empty reply, clean shutdown).

### 14f. What the smoke test did and did NOT prove (carry into Step 2)
Proven (user-reported): separate banks do not leak canaries in either direction.
Still UNVERIFIED, to be tested in Step 2 against live Hindsight:
- `tags_match="all_strict"` behaviour (the smoke recall in step [4] used no tag filter, so tag-based isolation is untested).
- Calling `create_bank` on an id that already exists (error vs upsert).
- Time between `retain` and a successful `recall` (the script polls; the number of polls needed was not reported).
- `document_id` upsert on re-retain; `retain_batch` item format and speed.
- Reflect output quality and latency on realistic data; `response_schema`.
- Groq rate limits under repeated calls.

### 14g. Open blocker carried forward
Band AI desktop requirement text is still not supplied (section 11). It does not block Step 2 (memory layer) but must be resolved before the UI stage, because it may change what we build.

## 15. H3 Data Foundation

### Decisions
- Added `pandas==3.1.2`, verified on the official PyPI project page for Python 3.11 and Windows CPython 3.11; installed in the project environment. The resolver installed `numpy==2.4.6` as its dependency. No other dependency was added.
- CSV input is capped at 5,000,000 bytes, 5,000 nonblank data rows, and 5,000 caption characters. Required columns and allowed platform names follow PLAN.md section 8. A CSV `brand_id` can only be checked against the server-selected `BrandContext`; it never selects a Hindsight bank.
- Numeric blanks remain `None`. A computed engagement rate uses known likes, comments, shares, and saves when saves are present; when saves are unknown, the field stays unknown and is not filled with zero. A supplied rate is used only if the raw values do not permit recomputation and impressions are positive; zero or missing impressions produce no rate. CTR remains separate. Comparisons group by both assigned brand ID and platform and need at least five known rates; rows without a server-assigned brand ID are excluded and marked unavailable, and a zero median produces no normalized result.
- Captions are control-character-cleaned, length-capped, and checked for common instruction-like phrases. Phrase flags are warnings, not proof that a caption is safe. Only validated `PostRecord` objects are accepted by the memory formatter; seed data is the checked-in synthetic CSV set.
- `scripts/seed_demo.py` resolves the three approved GrowthCraft brand contexts and writes through `MemoryStore`. SDK calls remain confined to `src/cia/memory/store.py`.
- Demo rows are deterministic and fictional. Planted formats are SaaS customer-story carousel, Fitness transformation Reel, and Fashion behind-the-scenes Reel, each contrasted with weaker formats and paired with a frequently used topic.

### Verification (Windows, 2026-12-17)
- After the read-only quality-audit fixes, offline command `.venv\Scripts\python.exe -m pytest -q` — **78 passed, 2 skipped** in 6.90 seconds. The skipped tests are the opt-in live checks.
- After the same fixes, live command `RUN_LIVE=1` with `.venv\Scripts\python.exe -m pytest -q -m live -s` — **2 passed, 78 deselected** in 102.67 seconds. The Step 2 live isolation test recalled its three canaries and passed all six ordered pairs. The H3 live test seeded 30 posts and 6 summaries in each of SaaS, Fitness, and Fashion; own-brand recalls returned 8 items per brand; all six ordered cross-brand probe checks passed. Temporary banks were deleted (3/3) and the client was closed.
- Captured live output: `docs/evidence/h3_seed_live.txt`. It records counts and pass/fail observations without API key values, bank IDs, or raw captions.
- Source boundary check: `rg -n "hindsight_client" src` points only to `src/cia/memory/store.py`.

### Audit corrections
- An independent audit found that rows with no `brand_id` were grouped under a shared `None` key. Comparative metrics now skip those rows, expose a `comparison_status`, and return no summaries unless the data has a nonblank server-assigned brand ID. The validator rejects invalid explicit server IDs and continues to ignore CSV IDs for assignment.
- Added regression coverage combining the unscoped SaaS and Fitness CSVs, ensuring missing IDs cannot create a baseline. Added malformed-body CSV parser coverage and explicit positive CTR, zero/missing impressions, computed five-post threshold (including an attempted lower override), and cross-brand/platform baseline tests.

### Limits and open work
- The caption phrase matcher is heuristic and does not make imported text trustworthy. H3 does not send imported uploads to Hindsight; the seed command accepts only the bundled demo files.
- Live checks prove the current test data and Hindsight configuration used on 2026-12-17; they are not a production audit. Demo agency passwords remain demo-grade as documented in Step 2.
- Gitleaks 8.29.1 raw workspace scan (recorded from the H3 security check): 2 `generic-api-key` findings in ignored local `.env`, plus 7 findings in ignored `.venv` dependency test/support files. The two `.env` matches (lines 4 and 6) contain populated, high-entropy values and appear to be actual credentials rather than placeholders; values were inspected only in memory and never printed. They were not sent to a provider to validate them.
- Gitleaks source/history results are separate from the raw workspace scan: a project-source snapshot excluding `.env`, `.venv`, `data/private/`, and `.git` had 0 findings; the all-refs history scan covered 2 reachable commits and had 0 findings. Scan reports were redacted; no values were printed.
- Dependency audit follow-up (2026-12-17): installed the requested `python-dotenv==1.2.2` into the existing Python 3.11.9 venv and updated `requirements.txt`. Official PyPI metadata says Python `>=3.10` and lists Python 3.11. The installed `load_dotenv` signature matches the previous version; existing calls were unchanged. Command `uv tool run --python 3.11 --from pip-audit pip-audit --requirement requirements.txt` → `No known vulnerabilities found` (exit 0).
- Offline regression check after the dependency update: `.venv\Scripts\python.exe -m pytest -q --basetemp data/private/pytest-temp\run` with `TEMP` and `TMP` set to `data/private/pytest-temp` → `78 passed, 2 skipped in 5.85s`. The first default-temp run hit sandbox `PermissionError` failures during Windows atomic file replacement; rerunning with the ignored workspace temp directory passed.
- These scans and tests are point-in-time checks, not a formal audit. Keep `.env` ignored; do not copy or display its local credential values.
- H3 is complete for its scope. Do not begin H4/UI work until separately requested; no files were committed as part of this work.

## 16. H4 Groq Content Strategist

### Decisions
- Added a fixed `src/cia/agent/` pipeline: `Strategist` receives a registry-minted `BrandContext`, H3-validated `PostRecord` rows, and a short request; it recalls through `MemoryStore`, builds a bounded evidence catalog, calls Groq, and validates the returned JSON. Hindsight imports and SDK calls remain only in `src/cia/memory/store.py`.
- Every recall uses the same selected context and the existing strict store filters. Three fixed recall queries cover brand voice, topic/format history, and performance/feedback; up to six unique, active-brand memories are included. The strategist checks the brand tag again and drops mismatched items.
- Historical captions and post IDs are not sent from the supplied rows. Groq receives deterministic topic/format counts and H3-calculated rate summaries only when the five-known-rate threshold and non-zero baseline are met. Unknown rates remain unknown. Retrieved memory excerpts are limited to 400 characters and passed through control cleanup, common credential/contact redaction, and a high-entropy token heuristic.
- Each model recommendation contains a category, suggestion, evidence IDs, and assumptions. Evidence statements come from the local calculation or retrieved memory, not from model-written text; unknown evidence IDs and unsupported numeric performance claims are rejected. The result carries the canonical evidence facts that each ID references.
- `GroqChat` uses the configured `Settings.groq_model` and existing `groq` dependency. It requests JSON Object Mode, caps completion at 1,024 tokens, uses low reasoning effort for configured GPT-OSS models, and uses the SDK's two retries. JSON mode targets valid JSON syntax but does not enforce the application's schema, so the strategist parses and validates response shape and evidence references itself. See [Groq structured outputs](https://console.groq.com/docs/structured-outputs) and [Groq API errors](https://console.groq.com/docs/errors).
- Provider failures and rate limits become short, safe messages. Memory failures are reported in `memory_status` and recommendations continue using only remaining evidence. No UI, new dependency, or configuration variable was added.

### Verification (Windows, 2026-12-17)
- Offline command `.venv\Scripts\python.exe -m pytest -q --basetemp data/private/pytest-temp\h4-offline-acceptance` with `TEMP` and `TMP` set to `data/private/pytest-temp` → **96 passed, 3 skipped in 6.54s**. The skips are opt-in live tests. The additional regression confirms malformed non-string recommendation areas are rejected cleanly.
- Live command `RUN_LIVE=1` with `.venv\Scripts\python.exe -m pytest -q -m live -s --basetemp data/private/pytest-temp\h4-live` → **3 passed, 94 deselected in 116.31s**. This includes H3 three-brand seed/recall and six isolation pairs, Step 2 isolation, and the end-to-end H4 strategist using a temporary SaaS bank. All temporary H3/H4 banks were deleted.
- After requiring the voice recommendation to cite Hindsight when relevant, focused live command `.venv\Scripts\python.exe -m pytest -q -s tests/test_strategist_live.py --basetemp data/private/pytest-temp\h4-live-focused` → **1 passed in 15.16s**; the test confirmed a memory-backed voice citation and deleted its temporary bank.
- A final focused live rerun after the malformed-response validation change used `.venv\Scripts\python.exe -m pytest -vv -s -m live tests/test_strategist_live.py -o faulthandler_timeout=180 -o faulthandler_exit_on_timeout=true --basetemp data/private/pytest-temp\h4-live-review` with `RUN_LIVE=1`. It timed out at 180 seconds while `MemoryStore.ensure_bank()` called Hindsight SDK `create_bank`; the traceback shows the SDK blocked initializing Windows asyncio's `socketpair`, before any Hindsight request or Groq call. The earlier successful live runs above remain valid evidence; the parser change is covered by the offline regression.
- `uv tool run --python 3.11 --from pip-audit pip-audit --requirement requirements.txt` → **No known vulnerabilities found**. `git diff --check` → **passed**.
- Test fakes verify configured model/JSON parameters, safe rate-limit and API-failure handling, evidence/assumption separation, empty and incomplete history, malformed responses, fabricated evidence IDs, unsupported performance metrics, bounded prompts, credential redaction, and cross-brand filtering.

### Limits
- The strategist is a callable backend module; H5 must resolve the selected brand through the registry before calling it. This phase does not add UI or production authentication.
- Credential redaction covers common formats and labeled values, but pattern matching cannot identify every possible secret embedded in arbitrary prose. Only short, relevant brand memories are sent to Groq; do not put credentials in posts or memory.
- Groq JSON Object Mode does not enforce a schema. Local validation rejects malformed fields, missing categories, unknown evidence IDs, and numeric performance claims that the model writes into suggestions or assumptions. This does not prove every qualitative interpretation is correct; assumptions remain visibly separate from evidence.

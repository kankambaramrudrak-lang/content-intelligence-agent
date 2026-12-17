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

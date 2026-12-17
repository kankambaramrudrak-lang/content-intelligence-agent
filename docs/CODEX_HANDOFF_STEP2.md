# Codex handoff: Step 2, memory layer + brand isolation

Paste this whole file into Codex as the task. Read `AGENTS.md` and `PLAN.md` (sections 3, 6, 7 and the "Updates" note at the top) first.
Time box: about 90 minutes. Do not start anything outside this task. The human is a beginner: explain WHY in comments, and end with a plain-language summary.

## Goal
Build the server-side foundation that makes the agent memory-driven AND keeps each client brand's memory separate:
config, a brand registry with demo login, a `BrandContext` that is the only way to reach a brand's memory, one module that talks to Hindsight, an activity log for the UI, and tests (offline unit tests plus live isolation tests).
No Streamlit, no CSV parsing, no Groq calls, no agent logic in this step.

## Verified facts you may rely on (from the real installed SDK, hindsight-client 1.3.2)
```
Hindsight(base_url, api_key=None, timeout=300.0, user_agent=None, max_attempts=3)  # context manager: __exit__ calls close()
create_bank(bank_id, name=None, mission=None, ..., retain_mission=None, observations_mission=None, reflect_mission=None, background=None)
retain(bank_id, content, timestamp=None, context=None, document_id=None, metadata=None, entities=None, resolve_entities=None, tags=None, update_mode=None, retain_async=False, ...)
retain_batch(bank_id, items, document_id=None, document_tags=None, retain_async=False, ...)
recall(bank_id, query, types=None, max_tokens=4096, budget='mid', ..., tags=None, tags_match='any'|'all'|'any_strict'|'all_strict'|'exact', ...)
reflect(bank_id, query, budget='low', context=None, max_tokens=None, response_schema=None, tags=None, tags_match=..., include_facts=False, ...)
delete_bank(bank_id)
RetainResponse(success, bank_id, items_count, var_async, operation_id, operation_ids, usage)
RecallResponse(results, ...); each result has id, text, type, context, tags, document_id, metadata, scores
ReflectResponse(text, based_on, structured_output, structured_output_error, usage, trace)
```
Cloud URL `https://api.hindsight.ai` works. Create ONE client per process and always close it (an unclosed client prints an aiohttp warning; `scripts/smoke_test.py` shows the working pattern with `contextlib.ExitStack` and `atexit`).
**Unverified, you must find out by running live and record exactly what you saw:** `create_bank` on an existing id (error or upsert?), how long after `retain` until `recall` returns it, and whether `tags_match="all_strict"` really filters. Do not assume.

## Repository structure (create exactly this; do not add other folders)
```
src/cia/__init__.py
src/cia/config.py
src/cia/brands.py            # registry + BrandContext + login
src/cia/memory/__init__.py
src/cia/memory/store.py      # the ONLY module that imports hindsight_client
src/cia/memory/activity.py   # event log for the UI memory panel
tests/conftest.py
tests/fakes.py               # FakeHindsight for offline tests
tests/test_config.py
tests/test_brands.py
tests/test_store_unit.py
tests/test_isolation_live.py # marked live
requirements.txt             # see below
docs/evidence/               # live test output saved here
```
Already present and OFF LIMITS: `scripts/smoke_test.py`, `scripts/groq_check.py`, `tests/test_groq_check.py`, `pytest.ini`, `AGENTS.md`, `PLAN.md`, `docs/ENGINEERING_RECORD.md`, `docs/BEGINNER_GUIDE.md`, `docs/CHANGELOG_NOTES.md` (Claude maintains these). Put any doc notes in your final message under "Doc notes", not in those files.
Antigravity will later own `src/cia/data/`, `src/cia/ui/`, `app.py`, `demo_data/`. Do not create them.

## Task A: `src/cia/config.py`
- Load `.env` with python-dotenv. Expose a frozen dataclass `Settings` and `get_settings()`.
- Fields: `hindsight_base_url`, `hindsight_api_key`, `groq_api_key`, `groq_model` (default `openai/gpt-oss-120b`), `registry_path` (default `data/private/registry.json`), `demo_agencies` (see Task B).
- Missing or placeholder (`PUT_...`) required values raise `ConfigError` with a friendly message naming the variable, never its value.
- `Settings.__repr__` and `__str__` must NOT contain any key (override or use `field(repr=False)`). Test it.
- Add to `.env.example` (edit it; it is yours for this step): `DEMO_AGENCY_GROWTHCRAFT_PASSWORD=PUT_DEMO_PASSWORD_HERE` and `DEMO_AGENCY_OTHER_PASSWORD=PUT_DIFFERENT_DEMO_PASSWORD_HERE`.

## Task B: `src/cia/brands.py` (demo-grade auth, say so in the docstring)
- Two demo agencies, ids `growthcraft` ("GrowthCraft Media") and `otheragency` ("Northwind Agency"). Passwords come from the env vars above. Compare with `hmac.compare_digest`. Wrong agency or password -> `AuthError` with a generic message (do not reveal which part was wrong).
- Brands: `growthcraft` owns `saas`, `fitness`, `fashion`. `otheragency` owns `retail` (used only to prove cross-agency isolation).
- `Registry` persists to `registry_path` as JSON: `{agency_id: {brand_slug: {"brand_id": "...", "bank_id": "..."}}}`. `bank_id` format: `cia-{agency}-{slug}-{8 random hex}` (random so it cannot be guessed from names). Created lazily on first use, then stable across restarts. Write atomically (temp file + replace). Registry file lives under git-ignored `data/private/`.
- `@dataclass(frozen=True) BrandContext(agency_id, brand_slug, brand_id, bank_id, _mint)`. Construction requires a module-private sentinel; `Registry.resolve(agency_id, brand_slug)` is the only place that supplies it, and it raises `BrandAccessError` if that agency does not own that slug or the slug is unknown. State clearly in a comment that Python cannot truly prevent forgery; this is a guardrail plus tests, not a security boundary.
- `Registry.list_brands(agency_id) -> list[str]` returns only that agency's slugs.
- The slug a browser sends is NEVER trusted: later UI code must call `resolve` on every request.

## Task C: `src/cia/memory/activity.py`
- `ActivityEvent` (frozen dataclass): `ts` (UTC ISO), `brand_id`, `op` (`retain|recall|reflect|bank|security`), `summary` (short text), `count` (int|None), `ok` (bool), `detail` (dict, JSON-safe, never contains keys).
- `ActivityLog`: thread-safe, in-memory, bounded (last 500). `add(event)`, `for_brand(brand_id, limit=50)` (returns only that brand's events). Also append events as JSON lines to `data/private/activity.jsonl`. Stored text must be truncated (<= 300 chars per summary) and must never include full memory text.

## Task D: `src/cia/memory/store.py`
The ONLY module allowed to `import hindsight_client`. Public API (all take a `BrandContext`, never a string bank id):
```python
class MemoryUnavailable(Exception): ...        # generic message, no secrets, no raw SDK repr
@dataclass(frozen=True) class MemoryItem: id, text, type, tags, document_id, score|None

class MemoryStore:
    def __init__(self, client=None, activity=None, settings=None): ...   # client injectable for tests
    def close(self): ...                                                  # closes the Hindsight client; also usable as a context manager
    def ensure_bank(self, ctx, mission: str|None = None) -> None
    def retain(self, ctx, content: str, *, kind: str, extra_tags: list[str]|None = None,
               document_id: str|None = None, context: str|None = None, timestamp=None) -> None
    def retain_batch(self, ctx, items: list[dict], *, kind: str) -> int
    def recall(self, ctx, query: str, *, max_items: int = 8, budget: str = "mid") -> list[MemoryItem]
    def reflect(self, ctx, query: str, *, budget: str = "low") -> ReflectResult  # text, based_on_count, ok
    def delete_bank(self, ctx) -> None                                    # for tests/cleanup only
```
Rules (each needs a test):
1. Every retain adds tags `brand:{ctx.brand_id}` and `kind:{kind}` plus `extra_tags`. Caller cannot remove the brand tag.
2. Every recall and reflect passes `tags=[f"brand:{ctx.brand_id}"]` and `tags_match="all_strict"` (if live testing shows `all_strict` does not behave as expected, STOP and report what happened; do not silently weaken it).
3. After recall, drop any result whose `tags` lack the active brand tag, record a `security` ActivityEvent for each dropped item, and never return it.
4. Reject a non-`BrandContext` argument with `TypeError`. There is no string-bank-id path.
5. Errors: retry recall and reflect once after a short wait, then raise `MemoryUnavailable("Memory service unavailable")`. Writes are not blindly retried. Never put API keys, URLs with keys, or raw exception reprs into messages or events.
6. Log an `ActivityEvent` for every operation (ok or failed) with counts, not content.
7. `recall` must cap the number and size of returned items (`max_items`, truncate each `text` to 1000 chars in the returned object) because Groq's free tier has token limits.
8. Single client, created lazily from settings, closed in `close()`. Do not create a client per call.
9. Add a small helper `wait_until_recallable(ctx, query, timeout_s=60)` that polls `recall` every 5 s and returns True/False; live tests use it because retain may not be instantly recallable. Record the observed delay.

## Task E: tests
Offline (no network, no keys; must pass on a fresh machine): `test_config.py`, `test_brands.py`, `test_store_unit.py` using `tests/fakes.py::FakeHindsight` (an in-memory fake that records calls and can be told to return items with or without tags, or to raise). Required cases:
- config: missing var -> `ConfigError` naming the var only; `repr(Settings)` contains no key value.
- brands: correct login; wrong password -> `AuthError`; `growthcraft` resolving `retail` -> `BrandAccessError`; `otheragency` resolving `saas` -> `BrandAccessError`; unknown slug -> error; bank ids differ per brand and are stable after reloading the registry file; `list_brands` is per-agency; directly constructing `BrandContext` without the sentinel fails.
- store unit: retain call carries brand and kind tags; recall passes `tags_match="all_strict"` and the brand tag; an item lacking the brand tag is dropped and a `security` event is logged; passing a string instead of a context -> `TypeError`; failure after one retry -> `MemoryUnavailable` whose message contains neither the fake key nor URL; activity events contain no memory text beyond 300 chars; text truncation works.

Live (`tests/test_isolation_live.py`, `@pytest.mark.live`, skipped unless `RUN_LIVE=1`):
- Resolve contexts for `growthcraft/saas`, `growthcraft/fitness`, `otheragency/retail`. `ensure_bank` each. Retain one unique canary per brand (`CANARY-SAAS-<rand>` etc.) with a realistic sentence.
- `wait_until_recallable` for each own canary.
- For each ordered pair of different brands, recall with a query that names the other brand's canary and topic; assert the other canary is absent from every returned item's text. All 6 pairs. Also assert every returned item has the active brand tag.
- Cross-agency: `Registry.resolve("otheragency", "saas")` raises.
- Cleanup: delete all banks created, in a `finally`. Close the store (no aiohttp warning).
- Also record, via `print`/log lines, the live answers to the unverified questions (`create_bank` twice on same id; seconds until recallable; whether an `any_strict`/`all_strict` recall with a wrong tag returns nothing).

## requirements.txt
```
hindsight-client==1.3.2
groq==1.7.0
python-dotenv==<installed version>
pytest==<installed version>
```
Pin python-dotenv and pytest to the versions you actually install (`pip freeze`). Do NOT add streamlit/pandas yet.

## Commands the human will run (Windows PowerShell, Python 3.11)
```
git checkout -b step2-memory-layer
python -m venv .venv ; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest -q                        # offline tests; live ones are skipped
$env:RUN_LIVE="1"; python -m pytest -q -m live -s *> docs\evidence\step2_live_isolation.txt
Remove-Item Env:RUN_LIVE
```
Make sure `-s` output plus the saved file contains no secrets (run `Select-String -Path docs\evidence\*.txt -Pattern "hsk_|gsk_"` and expect no matches; also search for your actual key prefixes).

## Acceptance criteria (all must hold; paste evidence for each)
1. `python -m pytest -q` passes offline; paste the full output and the pass count. Existing 7 Groq-check tests still pass.
2. Live isolation run passes all 6 brand pairs plus the cross-agency check; file `docs/evidence/step2_live_isolation.txt` exists; no aiohttp warning at exit.
3. `grep -rn "hindsight_client" src` shows only `src/cia/memory/store.py` (paste the output).
4. No key, token or bank id secret appears in repr/str of settings, exceptions, activity events or the evidence file (paste the search results).
5. Each of the 9 store rules and each listed test case maps to a real test (list test names against rules).
6. Your final message lists: files created/changed, commands run with real output, the live answers to the three unverified questions, anything UNVERIFIED, deviations from this brief with reasons, and "Requests" for files you do not own.

## Out of scope (do not do)
Streamlit, CSV validation, metrics, demo data, Groq/LLM calls, agent prompts, reflection scheduling, UI styling, extra dependencies, editing off-limits files.

## Review process
Claude reviews your branch before merge: isolation logic, the post-recall tag check, error redaction, and that the live evidence is genuine. Expect change requests; do not merge yourself.

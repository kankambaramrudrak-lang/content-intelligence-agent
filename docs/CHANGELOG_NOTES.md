# Changelog notes (3 lines per work block)

## 2026-12-17 Block H0-H1 (Step 1)
- Did: project skeleton, .gitignore, .env.example, scripts/smoke_test.py; read real SDK signatures offline.
- Blocked: this cloud workspace cannot reach api.hindsight.vectorize.io or api.groq.com (proxy 403), so NO live call has been run yet.
- Next: user runs smoke test locally and pastes docs/evidence/smoke_test_output.txt; Band AI requirement text still needed.

## 2026-12-17 Block H1 re-run fix
- Did: user ran smoke test (Hindsight all passed incl. both-way isolation; Groq reply empty; aiohttp warning). Added strict Groq reply validation (+7 unit tests) and Hindsight client close.
- Learned: empty-but-HTTP-OK is not a pass; reasoning models need a bigger token budget (hypothesis, unconfirmed); SDK clients that own network sessions must be closed.
- Next: user re-runs smoke test; Step 1 is complete only if Groq reply is non-empty AND no cleanup warning.

## 2026-12-17 Step 1 closed
- Did: user re-run passed everything (Groq `groq-ok`, no cleanup warning). Record updated (14e-14g).
- Learned: smoke test proved bank-level isolation only; tag-filter isolation still untested.
- Next: Step 2 by Codex (config, brands/auth, memory store, activity log, isolation tests). Band text still missing.

## 2026-12-17 H3 Data Foundation
- Did: added CSV validation, metrics, caption checks, deterministic SaaS/Fitness/Fashion examples, and MemoryStore-based demo seeding; fixed unscoped metrics so missing brand IDs cannot share a comparison baseline.
- Checked: offline pytest → 78 passed, 2 skipped in 6.90s; live Hindsight pytest → 2 passed, 78 deselected in 102.67s, including three-brand seed/recall and six isolation checks. Output is in `docs/evidence/h3_seed_live.txt`.
- Next: H3 fixes are implemented; no H4/UI work or commit was started. Updated the pin to python-dotenv 1.2.2; pip-audit reported no known vulnerabilities, and offline pytest reported 78 passed, 2 skipped. Gitleaks source/history results remain separate from raw workspace findings; raw .env matches were classified as likely populated credentials without printing values.

## 2026-12-17 H4 Groq Content Strategist
- Did: added a fixed brand-scoped strategist using H3 metrics and validated rows, strict MemoryStore recall, bounded untrusted prompt data, and Groq JSON with checked evidence IDs and labeled assumptions.
- Checked: offline pytest → 96 passed, 3 skipped, including malformed recommendation-area rejection; live Hindsight/Groq pytest → 3 passed, 94 deselected; focused H4 live check → 1 passed before the final parser-validation-only adjustment. The final focused rerun timed out at 180 seconds during local Windows asyncio socket initialization inside Hindsight SDK bank creation, before any provider request. Temporary test banks were deleted in successful runs; `pip-audit` reported no known vulnerabilities and `git diff --check` passed.
- Next: H4 backend is complete. The H5 caller must resolve `BrandContext` through the registry; no UI or H5 functionality was added.

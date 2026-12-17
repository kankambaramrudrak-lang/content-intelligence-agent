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

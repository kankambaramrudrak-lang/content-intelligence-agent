# Rules for coding agents (Codex, Antigravity) working in this repo

Project: Content Intelligence Agent for HackwithHyderabad 4.0. Architecture and reasoning: `PLAN.md`. Current task: the newest `docs/CODEX_HANDOFF_*.md`.

1. Stay inside the files your handoff assigns you. Never edit files owned by the other tool. If you need a change elsewhere, write it under "Requests" in your final message.
2. Never invent SDK methods or arguments. Verified Hindsight signatures are listed in `docs/ENGINEERING_RECORD.md` section 7. For anything else run `python -c "import inspect, hindsight_client; ..."` or `help()` first and paste what you saw.
3. Do not touch `scripts/smoke_test.py`, `scripts/groq_check.py` or `tests/test_groq_check.py`. They are verified.
4. Never print, log, commit or hard-code API keys. Read them from environment variables (python-dotenv loads `.env`). `.env` must stay git-ignored.
5. Run the tests yourself and paste the real output. Do not write "tests pass" without output. If something cannot be run, say so and label it UNVERIFIED.
6. Comments should explain WHY in plain language; the owner is a beginner and will read the code.
7. Small commits on your own branch. No force-push. No new dependencies unless the handoff allows them.
8. Be honest about limits: demo-grade auth is not production auth. Never write "secure" in code comments or docs; write what is tested.

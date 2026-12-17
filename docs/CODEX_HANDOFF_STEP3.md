# Codex handoff: H3 Data Foundation

## Goal and boundary

Implement the H3 work from `PLAN.md` section 12: CSV schema and validation, metrics, synthetic data for SaaS/Fitness/Fashion with planted patterns, and `scripts/seed_demo.py` to retain posts and metric summaries. The H3 exit check is: **three brands seeded; recall returns the selected brand's data**.

This phase does not add a UI, Streamlit, Groq strategist, prompt construction, or the 1/5/20 evaluation. It must reuse the Step 2 registry, `BrandContext`, and `MemoryStore`. Only `src/cia/memory/store.py` may import `hindsight_client`.

## Ownership

Codex is the sole implementation owner for this handoff. Files in the scope below may be created or modified by Codex. Do not change the verified smoke/Groq files (`scripts/smoke_test.py`, `scripts/groq_check.py`, `tests/test_groq_check.py`), `pytest.ini`, `.gitignore`, `AGENTS.md`, `PLAN.md`, or unrelated docs. Do not commit until the user asks.

## Exact H3 files

Create:

```text
src/cia/data/__init__.py
src/cia/data/schema.py
src/cia/data/validate.py
src/cia/data/metrics.py
src/cia/data/sanitize.py
src/cia/memory/formatters.py
demo_data/generate_demo_data.py
demo_data/saas.csv
demo_data/fitness.csv
demo_data/fashion.csv
scripts/seed_demo.py
tests/test_validate.py
tests/test_metrics.py
tests/test_sanitize.py
tests/test_seed_demo.py
tests/test_seed_demo_live.py
docs/evidence/h3_seed_live.txt       # created by the live test command
```

Modify:

```text
requirements.txt                     # add the approved, verified pandas pin
docs/ENGINEERING_RECORD.md            # append H3 decisions and real results
docs/BEGINNER_GUIDE.md                 # explain the H3 concepts after implementation
docs/CHANGELOG_NOTES.md                # one H3 work-block note with real commands/results
```

Keep `tests/test_isolation_live.py` unchanged; run it with the new H3 tests. The H3 live test independently seeds three temporary brand banks, recalls their content, checks cross-brand canaries and deletes only the banks it created.

## Approved implementation decisions

- Python 3.11 is the project runtime. Pin Pandas to a release verified to support this runtime and the Windows environment before installing it.
- CSV upload limits: 5 MB (5,000,000 bytes) maximum, 5,000 data rows maximum, 5,000 characters maximum per caption.
- Use the schema in `PLAN.md` section 8: required columns `post_id`, `platform`, `published_date`, `caption`, `content_format`; optional `topic`, `impressions`, `likes`, `comments`, `shares`, `saves`, `clicks`, `engagement_rate`. Platforms are `linkedin` and `instagram`.
- Reject malformed encodings/CSV rows, duplicate headers or post IDs, unsupported file types, missing required headers, future or invalid ISO dates, and negative/non-numeric metrics. Return row-numbered errors; do not raise a traceback for ordinary bad uploads.
- A CSV `brand_id` never grants access. Validation may compare it to the server-selected context and reject a mismatching row; only the registry-minted `BrandContext` selects the bank.
- Preserve missing metrics as `None`/unknown. Do not fill blanks with zero. Compute a derived engagement rate only when its required known values are available; an optional supplied rate may be retained only when recomputation is impossible and must be marked as supplied. Keep click-through rate separate from engagement.
- Do not produce comparative summaries for fewer than five valid posts. Normalize rates against the median for the same brand and platform; a missing or zero baseline produces an unknown normalized value.
- Captions are untrusted. Remove disallowed control characters, enforce the caption cap, and flag the injection phrases listed in `PLAN.md`; never treat a flag as proof that text is safe. Retain only validated, normalized rows. The H3 seed tool reads only the checked-in synthetic examples.
- Generate repeatable synthetic examples with fixed patterns: SaaS customer-story carousels outperform text posts; Fitness transformation Reels outperform generic tips; Fashion behind-the-scenes outperforms product shots. Include an overused topic per brand. Label all rows synthetic.
- H3-only memory text formatting belongs in `src/cia/memory/formatters.py`; Hindsight calls remain inside the existing `MemoryStore`.
- The seed script resolves `growthcraft/saas`, `growthcraft/fitness`, and `growthcraft/fashion` separately and writes posts/summaries through the existing store. Never pass a bank ID from CSV or caller input.

## Acceptance criteria

1. All three example CSVs are deterministic synthetic data with the planted patterns and valid schema.
2. The validator enforces file type, 5,000,000 bytes, 5,000 rows, required/optional columns, row shape, dates, numeric non-negativity, duplicate IDs, caption size, and brand mismatch behavior, with readable row errors.
3. Missing metrics stay unknown end-to-end. Calculations use hand-checkable values; comparisons require five valid posts and remain platform-specific.
4. Sanitization removes disallowed controls, caps text, and flags configured injection phrases without silently claiming they are harmless.
5. The offline seed test uses fakes and proves three distinct server-resolved contexts are retained with their respective brand tags; no network/key is needed.
6. The live test seeds and recalls each of SaaS, Fitness, and Fashion from temporary banks, verifies all returned items carry that brand's tag, checks all six ordered pairs for foreign canaries, then cleans up and closes the one client.
7. Existing offline tests and `tests/test_isolation_live.py` remain passing. No verified smoke-test files are changed.
8. `rg -n "hindsight_client" src` still points only to `src/cia/memory/store.py`.
9. Live evidence contains no API-key prefixes, configured key values, bank IDs, raw captions, or client shutdown warnings. Record offline and live results separately and label any unavailable check UNVERIFIED.

## Test requirements

- Offline: `python -m pytest -q` (live tests skipped by default), including the existing seven Groq-check tests.
- Targeted validation: bad extension, oversized bytes, too many rows, wrong encoding, malformed row, missing/duplicate/unknown headers, missing required cells, malformed/future date, negative/invalid numeric, duplicate post ID, overlong caption, and mismatching CSV brand ID.
- Metrics: formula hand checks, missing values preserved, optional saves handled without zero fill, supplied-rate fallback flagged, CTR separate, platform-specific median normalization, fewer than five rows yields no comparison, zero/missing median.
- Sanitization: control characters, caption cap, injection flag, safe synthetic content.
- Offline seed: fake store and registry; verify SaaS/Fitness/Fashion contexts and retained tags without Hindsight import outside `store.py`.
- Live H3 seed/recall/isolation: set `RUN_LIVE=1`; use temporary registry IDs, create/retain/recall, check own and foreign canaries, clean up in `finally`, close the store, and save the actual output to `docs/evidence/h3_seed_live.txt`.

## Environment and external service

H3 live work uses `HINDSIGHT_BASE_URL` and `HINDSIGHT_API_KEY` from `.env` through the existing settings/store. `GROQ_API_KEY` and agency demo passwords are not called by the seed logic, though current `get_settings()` requires them; they must be present for that function to succeed. No Groq or Streamlit call is part of H3. Never print values from `.env`.

## Notes for the implementer

The H3 schedule in `PLAN.md` allocates 75 minutes; finish correctness and tests before optional polish. The Band AI desktop rule remains unresolved in the plan but does not change this data foundation. Do not change `PLAN.md` to resolve it. Do not assume the document-ID upsert behavior; the seed data must not rely on that property unless verified. Report file changes, actual commands/results, live status, limitations, and remaining blockers. Do not commit.

"""Step 1 smoke test: proves Hindsight (retain/recall/reflect, bank isolation) and Groq work.

Run from the project root:   python scripts/smoke_test.py
It stops at the first failed step so we fix problems before building anything.
It never prints API keys. Output is also saved to docs/evidence/smoke_test_output.txt.
"""
import atexit
import contextlib
import os
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from groq_check import validate_reply  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
OUT = ROOT / "docs" / "evidence" / "smoke_test_output.txt"
lines: list[str] = []
SECRETS = [os.environ.get(k, "") for k in ("HINDSIGHT_API_KEY", "GROQ_API_KEY")]


def log(msg: str = "") -> None:
    for s in SECRETS:
        if s and len(s) > 6:
            msg = msg.replace(s, "[REDACTED]")
    print(msg)
    lines.append(msg)


_cleanup = contextlib.ExitStack()  # owns resources that must be closed (Hindsight's aiohttp session)
atexit.register(_cleanup.close)  # backup if an unexpected exception escapes


def fail(step: str, err: BaseException) -> None:
    log(f"\nFAIL at {step}: {type(err).__name__}: {err}")
    _cleanup.close()
    OUT.write_text("\n".join(lines), encoding="utf-8")
    sys.exit(1)


def need(name: str) -> str:
    v = os.environ.get(name, "")
    if not v or v.startswith("PUT_"):
        log(f"Missing {name}. Copy .env.example to .env and fill it in.")
        sys.exit(2)
    return v


base_url = need("HINDSIGHT_BASE_URL")
hs_key = need("HINDSIGHT_API_KEY")
groq_key = need("GROQ_API_KEY")
model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

from importlib.metadata import version  # noqa: E402

log(f"python {sys.version.split()[0]}")
log(f"hindsight-client {version('hindsight-client')}, groq {version('groq')}")
log(f"HINDSIGHT_BASE_URL host: {base_url.split('//')[-1].split('/')[0]}")

from hindsight_client import Hindsight  # noqa: E402

client = _cleanup.enter_context(Hindsight(base_url=base_url, api_key=hs_key, timeout=120))  # __exit__ calls close()
suffix = uuid.uuid4().hex[:8]
bank_a, bank_b = f"smoke-a-{suffix}", f"smoke-b-{suffix}"
CANARY_A, CANARY_B = f"CANARY-ALPHA-{suffix}", f"CANARY-BETA-{suffix}"

try:
    log("\n[1] create_bank x2")
    for b in (bank_a, bank_b):
        r = client.create_bank(bank_id=b, name=b, mission="Remember marketing content facts for one brand.")
        log(f"  created {b}: {type(r).__name__}")
except Exception as e:  # noqa: BLE001
    fail("create_bank", e)

try:
    log("\n[2] retain (one fact per bank, tagged)")
    r1 = client.retain(bank_id=bank_a, content=f"Brand Alpha posts customer-story carousels on LinkedIn. Reference code {CANARY_A}.", tags=["brand:alpha", "kind:post"], context="smoke test")
    r2 = client.retain(bank_id=bank_b, content=f"Brand Beta posts behind-the-scenes reels on Instagram. Reference code {CANARY_B}.", tags=["brand:beta", "kind:post"], context="smoke test")
    log(f"  retain A: success={r1.success} items={r1.items_count} async={r1.var_async}")
    log(f"  retain B: success={r2.success} items={r2.items_count} async={r2.var_async}")
except Exception as e:  # noqa: BLE001
    fail("retain", e)

try:
    log("\n[3] recall from bank A (poll up to ~60s: extraction may take time)")
    found = None
    for attempt in range(12):
        rec = client.recall(bank_id=bank_a, query="What does Alpha post on LinkedIn?", tags=["brand:alpha"], tags_match="all_strict")
        if rec.results:
            found = rec
            break
        log(f"  attempt {attempt + 1}: 0 results yet, waiting 5s")
        time.sleep(5)
    if not found:
        raise RuntimeError("recall returned no results after ~60s")
    for item in found.results[:3]:
        log(f"  result id={item.id} type={item.type} tags={item.tags}")
        log(f"    text: {item.text[:160]}")
except Exception as e:  # noqa: BLE001
    fail("recall", e)

try:
    log("\n[4] isolation: bank A recall must NOT contain Beta's canary; bank B must NOT contain Alpha's")
    leak_a = client.recall(bank_id=bank_a, query=f"{CANARY_B} behind-the-scenes reels Instagram")
    leak_b = client.recall(bank_id=bank_b, query=f"{CANARY_A} customer-story carousels LinkedIn")
    blob_a = " ".join(i.text for i in leak_a.results)
    blob_b = " ".join(i.text for i in leak_b.results)
    log(f"  bank A leaked Beta canary: {CANARY_B in blob_a}")
    log(f"  bank B leaked Alpha canary: {CANARY_A in blob_b}")
    if CANARY_B in blob_a or CANARY_A in blob_b:
        raise RuntimeError("CROSS-BANK LEAK DETECTED")
except Exception as e:  # noqa: BLE001
    fail("isolation", e)

try:
    log("\n[5] reflect on bank A")
    ref = client.reflect(bank_id=bank_a, query="What content patterns do we know about this brand?", budget="low")
    log(f"  response type: {type(ref).__name__}; fields: text, based_on, structured_output, usage")
    log(f"  text: {(ref.text or '')[:400]}")
except Exception as e:  # noqa: BLE001
    fail("reflect", e)

try:
    log("\n[6] Groq: list models, then one chat call")
    from groq import Groq

    g = Groq(api_key=groq_key)
    ids = sorted(m.id for m in g.models.list().data)
    log(f"  models visible to this key ({len(ids)}): {ids}")
    if model not in ids:
        raise RuntimeError(f"GROQ_MODEL '{model}' not in the list above; pick one from it")
    kwargs = dict(
        model=model,
        messages=[{"role": "user", "content": "Reply with exactly: groq-ok"}],
        max_completion_tokens=1024,  # reasoning models spend tokens thinking BEFORE answering
    )
    if model.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = "low"  # gpt-oss supports low/medium/high
    resp = g.chat.completions.create(**kwargs)
    ok, diag = validate_reply(resp)
    log(f"  diagnostics: {diag}")
    if not ok:
        raise RuntimeError("Groq call returned HTTP success but an unusable reply (see diagnostics)")
    log(f"  reply: {resp.choices[0].message.content!r}")
except Exception as e:  # noqa: BLE001
    fail("groq", e)

try:
    log("\n[7] cleanup: delete smoke banks")
    for b in (bank_a, bank_b):
        client.delete_bank(bank_id=b)
        log(f"  deleted {b}")
except Exception as e:  # noqa: BLE001
    log(f"  cleanup warning (delete the banks in the Hindsight dashboard): {e}")

_cleanup.close()  # close Hindsight client before declaring success
log("\nSMOKE TEST PASSED")
OUT.write_text("\n".join(lines), encoding="utf-8")

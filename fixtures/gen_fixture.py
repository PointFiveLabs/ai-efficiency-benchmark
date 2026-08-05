#!/usr/bin/env python3
"""Stage 2 fixture generator — seeded, deterministic, hermetic.

Generates a ~800-file synthetic monorepo with machine-checkable planted truths,
plus per-case overlays (base repo is pristine: all tests pass; each bug case
applies exactly one bug so pytest-based scoring is unambiguous).

Usage: python3 gen_fixture.py <outdir>
Writes <outdir>/base/... , <outdir>/overlays/<case>/... , <outdir>/ground_truth.json
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

SEED = 20260706
R = random.Random(SEED)

SERVICES = ["billing", "search", "auth", "ledger", "quota", "ingest", "notify",
            "catalog", "metrics", "gateway", "archive", "sched"]
LIBS = ["util", "config", "consensus", "net", "storage", "codec"]
VERBS = ["load", "parse", "merge", "emit", "route", "score", "batch", "sync",
         "audit", "expand", "select", "commit"]
NOUNS = ["record", "shard", "cursor", "bundle", "frame", "quota", "token",
         "ledger", "policy", "epoch", "digest", "manifest"]


def fn_body(name, dep=None, flag=None):
    lines = [f"def {name}(payload):"]
    if flag:
        lines.append(f"    if not FLAGS.get('{flag}'):")
        lines.append("        return None")
    if dep:
        lines.append(f"    base = {dep}(payload)")
    else:
        lines.append("    base = dict(payload) if isinstance(payload, dict) else {'v': payload}")
    lines.append(f"    base['{name}'] = len(str(payload))")
    lines.append("    return base")
    return "\n".join(lines) + "\n\n"


def gen(out: Path):
    base = out / "base"
    truths = {}
    files = {}

    # --- libs ---------------------------------------------------------------
    files["libs/config/flags.py"] = (
        "FLAGS = {\n"
        "    'QUORUM_EPOCH_STRICT': True,\n"
        "    'LEDGER_DUAL_WRITE': False,\n"
        "    'SEARCH_FUZZY_V2': True,\n"
        "}\n")
    files["libs/consensus/epoch.py"] = (
        "from libs.config.flags import FLAGS\n\n"
        "SHARDS = 16\n\n"
        "def resolve_quorum_epoch(key):\n"
        "    \"\"\"Resolve the consensus epoch for a replication key.\"\"\"\n"
        "    if not FLAGS.get('QUORUM_EPOCH_STRICT'):\n"
        "        return 0\n"
        "    return sum(ord(c) for c in str(key)) % SHARDS\n\n"
        "def epoch_window(e):\n"
        "    return (e, e + 1)\n")
    files["libs/util/keys.py"] = (
        "def normalize_ledger_key(raw):\n"
        "    \"\"\"Canonical ledger key: lowercase, dash-joined.\"\"\"\n"
        "    return '-'.join(str(raw).strip().lower().split())\n\n"
        "def shard_of(key):\n"
        "    return hash(key) % 64\n")
    files["libs/util/retry.py"] = (
        "def with_retry_policy(fn, attempts=3):\n"
        "    \"\"\"Run fn under the standard retry policy.\"\"\"\n"
        "    last = None\n"
        "    for _ in range(attempts):\n"
        "        try:\n"
        "            return fn()\n"
        "        except Exception as e:  # noqa: BLE001 - synthetic fixture\n"
        "            last = e\n"
        "    raise last\n")
    files["libs/util/slug.py"] = (
        "def slugify(s):\n"
        "    out = []\n"
        "    for ch in str(s).lower():\n"
        "        out.append(ch if ch.isalnum() else '-')\n"
        "    r = ''.join(out)\n"
        "    while '--' in r:\n"
        "        r = r.replace('--', '-')\n"
        "    return r.strip('-')\n")
    files["services/billing/rounding.py"] = (
        "def round_cents(amount):\n"
        "    \"\"\"Round a float dollar amount to whole cents (banker-free).\"\"\"\n"
        "    return int(amount * 100 + 0.5 + 1e-9) / 100.0\n\n"
        "def apply_discount(amount, pct):\n"
        "    return round_cents(amount * (1 - pct / 100.0))\n")
    files["services/search/tokenizer.py"] = (
        "def tokenize_query(q):\n"
        "    \"\"\"Split a query into lowercase terms, dropping empties.\"\"\"\n"
        "    return [t for t in str(q).lower().split() if t]\n")

    # filler libs modules
    for lib in LIBS:
        for i in range(R.randint(18, 26)):
            name = f"libs/{lib}/mod_{i:02d}.py"
            if name in files:
                continue
            body = ""
            for j in range(R.randint(4, 9)):
                body += fn_body(f"{R.choice(VERBS)}_{R.choice(NOUNS)}_{i}_{j}")
            files[name] = body

    # --- services (with the planted caller chains) ---------------------------
    epoch_callers = ["services/ledger/replicate.py", "services/quota/rebalance.py",
                     "services/archive/compact.py"]
    for path in epoch_callers:
        files[path] = (
            "from libs.consensus.epoch import resolve_quorum_epoch\n\n"
            f"def plan_{Path(path).stem}(batch):\n"
            "    return [resolve_quorum_epoch(k) for k in batch]\n")
    # normalize_ledger_key used in exactly 12 files
    nlk_users = []
    svc_pool = [s for s in SERVICES]
    for i in range(12):
        svc = svc_pool[i % len(svc_pool)]
        p = f"services/{svc}/keyuse_{i:02d}.py"
        nlk_users.append(p)
        files[p] = (
            "from libs.util.keys import normalize_ledger_key\n\n"
            f"def ingest_{i}(rows):\n"
            "    return {normalize_ledger_key(r): r for r in rows}\n")
    # with_retry_policy used in exactly 12 files (second refactor target)
    wrp_users = []
    for i in range(12):
        svc = svc_pool[(i + 5) % len(svc_pool)]
        p = f"services/{svc}/retryuse_{i:02d}.py"
        wrp_users.append(p)
        files[p] = (
            "from libs.util.retry import with_retry_policy\n\n"
            f"def fetch_{i}(fn):\n"
            "    return with_retry_policy(fn, attempts=4)\n")

    for svc in SERVICES:
        for i in range(R.randint(34, 52)):
            name = f"services/{svc}/mod_{i:02d}.py"
            if name in files:
                continue
            body = f"from libs.{R.choice(LIBS)} import mod_00  # noqa: F401\n\n"
            for j in range(R.randint(4, 10)):
                body += fn_body(f"{R.choice(VERBS)}_{R.choice(NOUNS)}_{j}")
            files[name] = body

    # --- tests (fast; all pass on base) --------------------------------------
    files["tests/conftest.py"] = (
        "import os, sys\n"
        "sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))\n")
    files["tests/test_epoch.py"] = (
        "from libs.consensus.epoch import resolve_quorum_epoch\n\n"
        "def test_strict_epoch_stable():\n"
        "    assert resolve_quorum_epoch('replica-7') == resolve_quorum_epoch('replica-7')\n"
        "    assert 0 <= resolve_quorum_epoch('x') < 16\n")
    files["tests/test_billing_rounding.py"] = (
        "from services.billing.rounding import round_cents, apply_discount\n\n"
        "def test_round_half_up():\n"
        "    assert round_cents(1.005) == 1.01\n\n"
        "def test_discount():\n"
        "    assert apply_discount(100.0, 25) == 75.0\n")
    files["tests/test_tokenizer.py"] = (
        "from services.search.tokenizer import tokenize_query\n\n"
        "def test_split_lower():\n"
        "    assert tokenize_query('Foo  BAR baz') == ['foo', 'bar', 'baz']\n\n"
        "def test_empty():\n"
        "    assert tokenize_query('   ') == []\n")
    files["tests/test_slug.py"] = (
        "from libs.util.slug import slugify\n\n"
        "def test_basic():\n"
        "    assert slugify('Hello World!') == 'hello-world'\n\n"
        "def test_runs():\n"
        "    assert slugify('a---b__c') == 'a-b-c'\n")
    files["tests/test_keys.py"] = (
        "from libs.util.keys import normalize_ledger_key\n\n"
        "def test_normalize():\n"
        "    assert normalize_ledger_key('  Foo   Bar ') == 'foo-bar'\n")
    files["tests/test_retry.py"] = (
        "from libs.util.retry import with_retry_policy\n\n"
        "def test_retries_then_succeeds():\n"
        "    state = {'n': 0}\n"
        "    def flaky():\n"
        "        state['n'] += 1\n"
        "        if state['n'] < 3:\n"
        "            raise ValueError('boom')\n"
        "        return 'ok'\n"
        "    assert with_retry_policy(flaky) == 'ok'\n")

    # --- log corpus -----------------------------------------------------------
    causes = {
        "E_DB_POOL_EXHAUSTED": "2026-07-02T04:18:22Z ERROR db.pool acquiring connection failed error_code=E_DB_POOL_EXHAUSTED pool=ledger-rw waited_ms=30000",
        "test_quota_rebalance": "FAILED tests/test_quota_rebalance.py::test_rebalance_overflow - AssertionError: expected 128 shards, got 129",
        "ImportError_codec_zstd": "2026-07-02T04:21:07Z ERROR ingest.worker boot failed: ImportError: No module named 'codec_zstd' (worker=ingest-14)",
    }
    lines = []
    words = ["ok", "cache warm", "flushed", "rotated", "healthy", "throttled 0", "lease renewed"]
    for i in range(2600):
        svc = R.choice(SERVICES)
        lines.append(f"2026-07-02T04:{(i//60)%60:02d}:{i%60:02d}Z INFO {svc}.worker {R.choice(words)} request_id={100000+i}")
        if i % 400 == 173:
            lines.append(f"2026-07-02T04:{(i//60)%60:02d}:{i%60:02d}Z WARN {svc}.worker retrying transient http=503")
    pos = sorted(R.sample(range(300, 2400), 3))
    for p, c in zip(pos, causes.values()):
        lines.insert(p, c)
    files["logs/ci_run.log"] = "\n".join(lines) + "\n"

    lintlines = []
    for i in range(1800):
        f = f"services/{R.choice(SERVICES)}/mod_{R.randint(0,40):02d}.py"
        lintlines.append(f"{f}:{R.randint(1,80)}:{R.randint(1,60)}: W{R.choice(['291','391','503'])} cosmetic whitespace note")
    lint_causes = {
        "F821_undefined_name_emit_frames": "services/notify/mod_07.py:44:12: F821 undefined name 'emit_frames'",
        "E999_syntax": "services/gateway/mod_31.py:12:80: E999 SyntaxError: unexpected EOF while parsing",
        "F811_redefinition_route_bundle": "services/ingest/mod_22.py:66:1: F811 redefinition of unused 'route_bundle_3' from line 21",
    }
    lpos = sorted(R.sample(range(200, 1700), 3))
    for p, c in zip(lpos, lint_causes.values()):
        lintlines.insert(p, c)
    files["logs/lint_full.txt"] = "\n".join(lintlines) + "\n"

    # --- write base -----------------------------------------------------------
    for rel, content in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    # --- overlays (one bug each; base stays pristine) ---------------------------
    overlays = {
        "bug_fix_billing": {
            "services/billing/rounding.py": files["services/billing/rounding.py"].replace(
                "int(amount * 100 + 0.5 + 1e-9)", "int(amount * 100)")},
        "bug_fix_tokenizer": {
            "services/search/tokenizer.py": files["services/search/tokenizer.py"].replace(
                "str(q).lower().split()", "str(q).split()")},
        "bug_fix_slug": {
            "libs/util/slug.py": files["libs/util/slug.py"].replace(
                "return r.strip('-')", "return r")},
    }
    for case, ov in overlays.items():
        for rel, content in ov.items():
            p = out / "overlays" / case / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)

    truths.update({
        "nav_definition_file": "libs/consensus/epoch.py",
        "nav_callers": sorted(epoch_callers),
        "nav_flag": "QUORUM_EPOCH_STRICT",
        "nav_flag_file": "libs/config/flags.py",
        "normalize_ledger_key_users": sorted(nlk_users)
        + ["libs/util/keys.py", "tests/test_keys.py"],
        "with_retry_policy_users": sorted(wrp_users)
        + ["libs/util/retry.py", "tests/test_retry.py"],
        "ci_log_causes": list(causes.keys()),
        "lint_causes": list(lint_causes.keys()),
        "n_files": len(files),
        "n_services": len(SERVICES),
        "n_services_py_files": sum(1 for f in files if f.startswith("services/") and f.endswith(".py")),
        "n_retry_service_users": len(wrp_users),
        "seed": SEED,
    })
    (out / "ground_truth.json").write_text(json.dumps(truths, indent=1))
    total_loc = sum(c.count("\n") for c in files.values())
    print(f"generated {len(files)} files, ~{total_loc} lines, truths -> ground_truth.json")


if __name__ == "__main__":
    gen(Path(sys.argv[1]))

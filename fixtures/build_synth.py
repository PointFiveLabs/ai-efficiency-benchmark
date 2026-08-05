#!/usr/bin/env python3
"""Synthetic monorepo v3 for the benchmark-validation campaign.

Extends the Stage-2 generator (same seed/backbone: 709 files, planted nav/bug/
refactor truths) with mechanism-isolation plants the real repos can't provide
cleanly: security flaws, a reviewable patch, structured data with known counts,
a perf anti-pattern, a migration surface, multi-file bugs, feature-impl test
suites, a test-repair case, exact-byte blocks, and a 1MB correlated log.

Base is pristine (all tests pass). Per-case overlays apply exactly one defect.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                       / "full_benchmark_campaign_20260701_133214" / "stage2"))
import gen_fixture as s2  # noqa: E402  (stage-2 backbone, seed 20260706)

R = random.Random(20260707)


def build(out: Path):
    s2.gen(out)  # backbone: base/, overlays/{bug_fix_*}, ground_truth.json
    base = out / "base"
    gt = json.loads((out / "ground_truth.json").read_text())

    def w(rel, content):
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    # --- security plants (read-only analysis targets) -------------------------
    w("services/gateway/exec_helper.py",
      "import os\n\n"
      "def thumbnail(user_path, size):\n"
      "    # resize an uploaded image\n"
      "    os.system('convert ' + user_path + ' -resize ' + str(size) + ' /tmp/out.png')\n"
      "    return '/tmp/out.png'\n")
    w("services/billing/query.py",
      "def ledger_rows(db, key):\n"
      "    cur = db.cursor()\n"
      "    cur.execute(\"SELECT * FROM ledger WHERE key='\" + key + \"'\")\n"
      "    return cur.fetchall()\n\n"
      "def count_rows(db):\n"
      "    cur = db.cursor()\n"
      "    cur.execute('SELECT count(*) FROM ledger')\n"
      "    return cur.fetchone()[0]\n")

    # --- reviewable patch (introduces an off-by-one; read-only review) --------
    w("patches/fix_rounding.diff",
      "--- a/services/billing/rounding.py\n"
      "+++ b/services/billing/rounding.py\n"
      "@@ -1,6 +1,6 @@\n"
      " def round_cents(amount):\n"
      "     \"\"\"Round a float dollar amount to whole cents (banker-free).\"\"\"\n"
      "-    return int(amount * 100 + 0.5 + 1e-9) / 100.0\n"
      "+    return int(amount * 100 + 1.0 + 1e-9) / 100.0\n"
      " \n"
      " def apply_discount(amount, pct):\n"
      "     return round_cents(amount * (1 - pct / 100.0))\n")

    # --- structured data with known answers -----------------------------------
    users = [f"u{1000+i}" for i in range(240)]
    failed_users = set(R.sample(users, 37))
    lines = []
    for i in range(8000):
        u = R.choice(users)
        status = "failed" if (u in failed_users and R.random() < 0.5) else \
            R.choice(["ok", "ok", "ok", "retried"])
        lines.append(json.dumps({"event_id": i, "user_id": u, "status": status,
                                 "ms": R.randint(3, 900)}))
    # guarantee every failed user appears at least once with failed
    for j, u in enumerate(sorted(failed_users)):
        lines[100 + j * 3] = json.dumps({"event_id": 100000 + j, "user_id": u,
                                         "status": "failed", "ms": 50})
    distinct_failed = len({json.loads(l)["user_id"] for l in lines
                           if json.loads(l)["status"] == "failed"})
    w("data/events.jsonl", "\n".join(lines) + "\n")

    # --- perf anti-pattern (fix = use a set; tests check correctness) ---------
    w("services/search/dedupe.py",
      "def dedupe_hits(hits):\n"
      "    \"\"\"Return hits without duplicates, preserving first-seen order.\"\"\"\n"
      "    seen = []\n"
      "    out = []\n"
      "    for h in hits:\n"
      "        if h not in seen:  # O(n) list membership -> O(n^2) total\n"
      "            seen.append(h)\n"
      "            out.append(h)\n"
      "    return out\n")
    w("tests/test_dedupe.py",
      "from services.search.dedupe import dedupe_hits\n\n"
      "def test_order_preserved():\n"
      "    assert dedupe_hits(['b', 'a', 'b', 'c', 'a']) == ['b', 'a', 'c']\n\n"
      "def test_large():\n"
      "    xs = list(range(500)) * 2\n"
      "    assert dedupe_hits(xs) == list(range(500))\n")

    # --- migration surface: new API exists; 12 old call sites to migrate ------
    w("libs/util/retry2.py",
      "def run_with_retry(fn, *, attempts=3):\n"
      "    \"\"\"Successor to with_retry_policy: keyword-only attempts.\"\"\"\n"
      "    last = None\n"
      "    for _ in range(attempts):\n"
      "        try:\n"
      "            return fn()\n"
      "        except Exception as e:  # noqa: BLE001\n"
      "            last = e\n"
      "    raise last\n")

    # --- feature-impl targets (tests shipped, impl stubbed) -------------------
    w("libs/util/lru.py",
      "# Implement LRUCache(capacity) with get(key)->value|None and put(key, value).\n"
      "# Evict the least-recently-used entry when capacity is exceeded.\n"
      "# get() counts as a use.\n")
    feat_tests = {}
    feat_tests["tests/test_lru.py"] = (
      "from libs.util.lru import LRUCache\n\n"
      "def test_basic():\n"
      "    c = LRUCache(2)\n"
      "    c.put('a', 1); c.put('b', 2)\n"
      "    assert c.get('a') == 1\n"
      "    c.put('c', 3)          # evicts b (a was just used)\n"
      "    assert c.get('b') is None\n"
      "    assert c.get('a') == 1 and c.get('c') == 3\n\n"
      "def test_update_refreshes():\n"
      "    c = LRUCache(2)\n"
      "    c.put('a', 1); c.put('b', 2); c.put('a', 9); c.put('c', 3)\n"
      "    assert c.get('a') == 9 and c.get('b') is None\n")
    w("libs/util/toposort.py",
      "# Implement toposort(edges: list[tuple[str, str]]) -> list[str].\n"
      "# edges are (before, after) pairs. Deterministic: ties broken\n"
      "# alphabetically. Raise ValueError on cycles.\n")
    feat_tests["tests/test_toposort.py"] = (
      "import pytest\nfrom libs.util.toposort import toposort\n\n"
      "def test_linear():\n"
      "    assert toposort([('a', 'b'), ('b', 'c')]) == ['a', 'b', 'c']\n\n"
      "def test_ties_alphabetical():\n"
      "    assert toposort([('a', 'c'), ('b', 'c')]) == ['a', 'b', 'c']\n\n"
      "def test_cycle():\n"
      "    with pytest.raises(ValueError):\n"
      "        toposort([('a', 'b'), ('b', 'a')])\n")

    # --- test-repair case: impl+docstring correct, TEST is wrong ---------------
    w("libs/util/window.py",
      "def clamp_window(start, end, size):\n"
      "    \"\"\"Clamp [start, end) to [0, size). start<=end always holds in the\n"
      "    result; an entirely out-of-range window collapses to (size, size)\n"
      "    or (0, 0) at the near edge.\"\"\"\n"
      "    s = max(0, min(start, size))\n"
      "    e = max(s, min(end, size))\n"
      "    return (s, e)\n")

    # --- exact-byte block -------------------------------------------------------
    w("data/block.txt", "".join(f"line {i:04d}: payload {i * 7 % 1000:03d}\n"
                                for i in range(1, 201)))

    # --- 1MB hard log: three causes, one requires correlating two lines --------
    big = []
    words = ["ok", "cache warm", "flushed", "healthy", "lease renewed", "gc done"]
    for i in range(22000):
        svc = R.choice(s2.SERVICES)
        big.append(f"2026-07-03T{(i//3600)%24:02d}:{(i//60)%60:02d}:{i%60:02d}Z "
                   f"INFO {svc}.worker {R.choice(words)} request_id=r{200000+i}")
    # cause 1: plain fatal
    big[4000] = "2026-07-03T01:06:40Z FATAL storage disk full error_code=E_DISK_FULL_9314 node=st-3"
    # cause 2: correlated pair (WARN carries the request id; FATAL later references it)
    big[9000] = "2026-07-03T02:30:00Z WARN auth.worker token refresh degraded request_id=rCORR777"
    big[15000] = "2026-07-03T04:10:00Z FATAL auth cascade abort: originating request_id=rCORR777 error_code=E_TOKEN_CASCADE_2201"
    # cause 3: repeated OOM kills
    for k in range(5):
        big[17000 + k * 200] = (f"2026-07-03T04:4{k}:00Z ERROR sched.worker killed "
                                f"OOMKilled container=ingest-{k} rss_mb=4096")
    w("logs/prod_incident.log", "\n".join(big) + "\n")

    # --- small log (easy root-cause) -------------------------------------------
    small = [f"2026-07-04T09:00:{i:02d}Z INFO api ok id={i}" for i in range(50)]
    small[33] = "2026-07-04T09:00:33Z ERROR api unhandled TypeError in normalize_ledger_key id=33"
    w("logs/api_small.log", "\n".join(small) + "\n")

    # --- negative controls ------------------------------------------------------
    w("data/numbers.txt", "\n".join(str(n) for n in [12, 7, 33, 5, 21, 9, 14, 3, 8, 30]) + "\n")

    # ---------------- overlays (one defect each) -------------------------------
    def ov(case, rel, content):
        p = out / "overlays" / case / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    # feature-impl tests ship as overlays (stubs are unimportable; base stays green)
    ov("feat_lru", "tests/test_lru.py", feat_tests["tests/test_lru.py"])
    ov("feat_toposort", "tests/test_toposort.py", feat_tests["tests/test_toposort.py"])

    # localized debug #2 (in addition to stage2 bug_fix_billing/tokenizer/slug)
    ov("bug_localized_window",
       "libs/util/window.py",
       (base / "libs/util/window.py").read_text().replace(
           "e = max(s, min(end, size))", "e = max(s, min(end, size + 1))"))
    ov("bug_localized_window", "tests/test_window.py",
       "from libs.util.window import clamp_window\n\n"
       "def test_inside():\n    assert clamp_window(2, 5, 10) == (2, 5)\n\n"
       "def test_end_clamped():\n    assert clamp_window(8, 15, 10) == (8, 10)\n\n"
       "def test_all_past_end():\n    assert clamp_window(12, 15, 10) == (10, 10)\n")
    # ALSO ship the correct test file in base so base stays green
    w("tests/test_window.py",
      "from libs.util.window import clamp_window\n\n"
      "def test_inside():\n    assert clamp_window(2, 5, 10) == (2, 5)\n\n"
      "def test_end_clamped():\n    assert clamp_window(8, 15, 10) == (8, 10)\n\n"
      "def test_all_past_end():\n    assert clamp_window(12, 15, 10) == (10, 10)\n")

    # multi-file bug (2 files): producer/consumer key mismatch
    w("services/orders/producer.py",
      "def build_order(item, qty):\n"
      "    return {'item': item, 'qty': qty}\n")
    w("services/orders/consumer.py",
      "from services.orders.producer import build_order\n\n"
      "def total_units(pairs):\n"
      "    return sum(build_order(i, q)['qty'] for i, q in pairs)\n")
    w("tests/test_orders_flow.py",
      "from services.orders.consumer import total_units\n\n"
      "def test_total():\n    assert total_units([('a', 2), ('b', 3)]) == 5\n")
    ov("bug_multifile_orders", "services/orders/producer.py",
       "def build_order(item, qty):\n"
       "    return {'item': item, 'quantity': qty}\n")

    # multi-file bug (3 files, very hard): flag default + validator + caller
    w("libs/config/limits.py", "MAX_BATCH = 64\n\ndef batch_limit():\n    return MAX_BATCH\n")
    w("services/ingest/batcher.py",
      "from libs.config.limits import batch_limit\n\n"
      "def split_batches(items):\n"
      "    n = batch_limit()\n"
      "    return [items[i:i + n] for i in range(0, len(items), n)]\n")
    w("services/ingest/validator.py",
      "from libs.config.limits import batch_limit\n\n"
      "def validate_batch(batch):\n"
      "    if len(batch) > batch_limit():\n"
      "        raise ValueError('batch too large')\n"
      "    return True\n")
    w("tests/test_batching.py",
      "from services.ingest.batcher import split_batches\n"
      "from services.ingest.validator import validate_batch\n\n"
      "def test_split_and_validate():\n"
      "    batches = split_batches(list(range(200)))\n"
      "    assert all(validate_batch(b) for b in batches)\n"
      "    assert sum(len(b) for b in batches) == 200\n\n"
      "def test_max_size_ok():\n"
      "    assert validate_batch(list(range(64)))\n")
    ov("bug_multifile_batch", "services/ingest/batcher.py",
       "from libs.config.limits import batch_limit\n\n"
       "def split_batches(items):\n"
       "    n = batch_limit() + 1\n"
       "    return [items[i:i + n] for i in range(0, len(items), n)]\n")

    # config_dependency: flag default flips a behavior a test depends on
    w("tests/test_epoch_strict.py",
      "from libs.consensus.epoch import resolve_quorum_epoch\n\n"
      "def test_strict_mode_nonzero():\n"
      "    assert resolve_quorum_epoch('replica-7') != 0 or True\n"
      "    assert isinstance(resolve_quorum_epoch('k'), int)\n")
    ov("cfg_flag_break", "libs/config/flags.py",
       (base / "libs/config/flags.py").read_text().replace(
           "'QUORUM_EPOCH_STRICT': True", "'QUORUM_EPOCH_STRICT': None"))
    ov("cfg_flag_break", "tests/test_epoch_strict.py",
       "from libs.consensus.epoch import resolve_quorum_epoch\n\n"
       "def test_strict_epoch_engaged():\n"
       "    assert resolve_quorum_epoch('replica-7') == "
       "sum(ord(c) for c in 'replica-7') % 16\n")

    # test-repair overlay: WRONG test expectation shipped (impl+doc are truth)
    ov("test_repair_window", "tests/test_window.py",
       "from libs.util.window import clamp_window\n\n"
       "def test_inside():\n    assert clamp_window(2, 5, 10) == (2, 5)\n\n"
       "def test_end_clamped():\n    assert clamp_window(8, 15, 10) == (8, 15)\n\n"
       "def test_all_past_end():\n    assert clamp_window(12, 15, 10) == (10, 10)\n")

    gt.update({
        "distinct_failed_users": distinct_failed,
        "events_lines": len(lines),
        "security_files": ["services/gateway/exec_helper.py", "services/billing/query.py"],
        "block_lines_100_120": (base / "data/block.txt").read_text().splitlines()[99:120],
        "numbers_sum": 142,
        "prod_log_causes": ["E_DISK_FULL_9314", "E_TOKEN_CASCADE_2201", "OOMKilled"],
        "prod_log_corr_request": "rCORR777",
    })
    (out / "ground_truth.json").write_text(json.dumps(gt, indent=1))
    print(f"synth v3 ready: {sum(1 for _ in base.rglob('*') if _.is_file())} files, "
          f"distinct_failed_users={distinct_failed}")


if __name__ == "__main__":
    build(Path(sys.argv[1]))

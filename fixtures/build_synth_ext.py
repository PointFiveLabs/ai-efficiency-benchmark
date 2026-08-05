#!/usr/bin/env python3
"""Expansion additions to the synthetic monorepo (mechanism probes only).
ADDS files/overlays to an already-built v3 fixture dir; never modifies v3
content (original campaign stays reproducible). Each probe is an individually
designed mechanism, not a parameter-swap of an existing task.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

R = random.Random(20260708)


def build(out: Path):
    base = out / "base"
    gt = json.loads((out / "ground_truth.json").read_text())

    def w(rel, content):
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def ov(case, rel, content):
        p = out / "overlays" / case / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    # E1. order-sensitive pipe consumer: sort -c downstream of grep
    #     (any reordering/grouping of grep output breaks `sort -c`)
    w("tools/check_sorted_defs.sh",
      "#!/bin/sh\n# verifies keys.py defs appear in line order\n"
      "grep -n 'def ' libs/util/keys.py | sort -t: -k1,1n -c && echo ORDER_OK\n")

    # E2. command-substitution build script (opaque-shellism safety end-to-end)
    w("tools/count_defs.sh",
      "#!/bin/sh\nN=$(grep -rc 'def ' libs/util/*.py | awk -F: '{s+=$2} END {print s}')\n"
      "echo \"TOTAL_DEFS=$N\"\n")
    n_defs = sum((base / "libs/util" / f).read_text().count("def ")
                 for f in [p.name for p in (base / "libs/util").glob("*.py")])
    gt["libs_util_total_defs"] = n_defs

    # E3. env-precedence bug (3 files): env override applied then clobbered
    w("libs/config/env_layer.py",
      "import os\n\n"
      "def load_settings(defaults):\n"
      "    merged = dict(defaults)\n"
      "    for k in defaults:\n"
      "        env = os.environ.get('APP_' + k.upper())\n"
      "        if env is not None:\n"
      "            merged[k] = env\n"
      "    return merged\n")
    w("services/notify/settings.py",
      "from libs.config.env_layer import load_settings\n\n"
      "DEFAULTS = {'retries': '3', 'endpoint': 'https://internal/notify'}\n\n"
      "def active_settings():\n"
      "    s = load_settings(DEFAULTS)\n"
      "    return s\n")
    w("tests/test_env_precedence.py",
      "import os\nfrom services.notify.settings import active_settings\n\n"
      "def test_env_wins(monkeypatch):\n"
      "    monkeypatch.setenv('APP_RETRIES', '9')\n"
      "    assert active_settings()['retries'] == '9'\n\n"
      "def test_default_when_unset(monkeypatch):\n"
      "    monkeypatch.delenv('APP_RETRIES', raising=False)\n"
      "    assert active_settings()['retries'] == '3'\n")
    ov("bug_env_precedence", "services/notify/settings.py",
       "from libs.config.env_layer import load_settings\n\n"
       "DEFAULTS = {'retries': '3', 'endpoint': 'https://internal/notify'}\n\n"
       "def active_settings():\n"
       "    s = load_settings(DEFAULTS)\n"
       "    s.update(DEFAULTS)  # regression: defaults clobber env overrides\n"
       "    return s\n")

    # E4. cache-staleness bug (2 files): memo keyed on wrong argument
    w("libs/util/memo.py",
      "_CACHE = {}\n\n"
      "def _score(key):\n"
      "    return sum(ord(c) for c in str(key))\n\n"
      "def cached_shard(key, shards):\n"
      "    ck = (key, shards)\n"
      "    if ck not in _CACHE:\n"
      "        _CACHE[ck] = _score(key) % shards\n"
      "    return _CACHE[ck]\n")
    w("services/cache/lookup.py",
      "from libs.util.memo import cached_shard\n\n"
      "def route(key, shards=8):\n"
      "    return cached_shard(key, shards)\n")
    w("tests/test_memo.py",
      "from services.cache.lookup import route\n\n"
      "def test_shard_count_respected():\n"
      "    # 'ab' -> ord sum 195: 195 %% 2 == 1, 195 %% 16 == 3\n"
      "    assert route('ab', shards=2) == 1\n"
      "    assert route('ab', shards=16) == 3\n")
    ov("bug_cache_stale", "libs/util/memo.py",
       "_CACHE = {}\n\n"
       "def _score(key):\n"
       "    return sum(ord(c) for c in str(key))\n\n"
       "def cached_shard(key, shards):\n"
       "    if key not in _CACHE:  # regression: cache key ignores shard count\n"
       "        _CACHE[key] = _score(key) % shards\n"
       "    return _CACHE[key]\n")

    # E5. implementation: token-bucket rate limiter (spec in comments)
    w("libs/util/ratelimit.py",
      "# Implement TokenBucket(capacity, refill_per_tick):\n"
      "#   .tick() adds refill_per_tick tokens up to capacity.\n"
      "#   .allow(n=1) -> bool: consume n tokens if available, else False\n"
      "#   (no partial consumption). Integer arithmetic only.\n")
    ov("feat_ratelimit", "tests/test_ratelimit.py",
       "from libs.util.ratelimit import TokenBucket\n\n"
       "def test_burst_then_block():\n"
       "    b = TokenBucket(capacity=3, refill_per_tick=1)\n"
       "    b.tick(); b.tick(); b.tick(); b.tick()  # capped at 3\n"
       "    assert b.allow() and b.allow() and b.allow()\n"
       "    assert not b.allow()\n\n"
       "def test_refill():\n"
       "    b = TokenBucket(capacity=2, refill_per_tick=2)\n"
       "    b.tick()\n"
       "    assert b.allow(2)\n"
       "    assert not b.allow(1)\n"
       "    b.tick()\n"
       "    assert b.allow(1)\n")

    # E6. verification-only: was this patch applied correctly?
    w("patches/pending_env_fix.diff",
      "--- a/libs/config/env_layer.py\n"
      "+++ b/libs/config/env_layer.py\n"
      "@@ -4,7 +4,7 @@\n"
      " def load_settings(defaults):\n"
      "     merged = dict(defaults)\n"
      "     for k in defaults:\n"
      "-        env = os.environ.get('APP_' + k.upper())\n"
      "+        env = os.environ.get('APP_' + k.upper(), '').strip() or None\n"
      "         if env is not None:\n"
      "             merged[k] = env\n"
      "     return merged\n")
    # base does NOT have the patch applied -> correct answer: APPLIED=no

    # E7. negative control: matrix diagonal sum (pure arithmetic)
    rows = [[R.randint(1, 99) for _ in range(8)] for _ in range(8)]
    w("data/matrix.txt", "\n".join(" ".join(map(str, r)) for r in rows) + "\n")
    gt["matrix_diag_sum"] = sum(rows[i][i] for i in range(8))

    # E8. negative control: exact single line read
    w("data/registry.txt", "".join(f"entry {i:03d}: token-{i*13%97:02d}\n"
                                   for i in range(1, 121)))
    gt["registry_line_42"] = f"entry 042: token-{42*13%97:02d}"

    # E9. large structured data: 20k-line orders JSONL, revenue by region
    regions = ["emea", "amer", "apac"]
    tot = dict.fromkeys(regions, 0)
    lines = []
    for i in range(20000):
        rg = R.choice(regions)
        amt = R.randint(5, 500)
        tot[rg] += amt
        lines.append(json.dumps({"order": i, "region": rg, "amount": amt}))
    w("data/orders.jsonl", "\n".join(lines) + "\n")
    gt["orders_top_region"] = max(tot, key=tot.get)
    gt["orders_top_region_total"] = tot[gt["orders_top_region"]]

    # E10. large build log: one blocking error among 4 noise classes
    bl = []
    for i in range(9000):
        f = f"services/{R.choice(['api','web','ingest'])}/mod_{R.randint(0,40):02d}.py"
        bl.append(R.choice([
            f"WARN {f}: line too long (E501)",
            f"INFO compiled {f}",
            f"WARN {f}: unused import (F401)",
            f"NOTE {f}: type stub missing",
        ]))
    bl[6200] = ("ERROR services/ingest/mod_17.py: circular import detected: "
                "ingest.mod_17 -> ingest.mod_04 -> ingest.mod_17 [E_CIRCULAR_IMPORT]")
    w("logs/build_full.log", "\n".join(bl) + "\n")

    (out / "ground_truth.json").write_text(json.dumps(gt, indent=1))
    print(f"synth ext ready: total_defs={n_defs} diag={gt['matrix_diag_sum']} "
          f"top_region={gt['orders_top_region']}({gt['orders_top_region_total']})")


if __name__ == "__main__":
    build(Path(sys.argv[1]))

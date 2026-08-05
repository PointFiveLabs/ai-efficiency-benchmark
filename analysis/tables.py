#!/usr/bin/env python3
"""FROZEN table generator: family/difficulty/tool/phase/context/activation
aggregates for report authoring. Read-only over results + ledgers."""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

D = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("deliverables")
SPLIT = sys.argv[2] if len(sys.argv) > 2 else "characterization"
rows = [json.loads(l) for l in (D / "results.jsonl").read_text().splitlines()
        if f'"{SPLIT}"' in l]
rows = [r for r in rows if r.get("split") == SPLIT and r.get("status") == "completed"]
ARMS = ["baseline_claude_code", "rtk_v0.7.6",
        "observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0"]
SHORT = {"baseline_claude_code": "base", "rtk_v0.7.6": "v076",
         "observer_rtk_full_9gate_f1d7d32": "9gate", "headroom_v0.27.0": "headroom"}


def cps(rs):
    ok = [r for r in rs if r.get("success")]
    c = sum(r.get("cost_usd") or 0 for r in rs)
    return (round(c / len(ok), 5) if ok else None,
            round(len(ok) / len(rs), 3) if rs else None, len(rs))


def table(dim_fn, title):
    print(f"\n== {title} (cps / sr / n per arm) ==")
    dims = sorted({dim_fn(r) for r in rows})
    out = {}
    for d in dims:
        line = f"{str(d):28s}"
        out[d] = {}
        for a in ARMS:
            v = cps([r for r in rows if dim_fn(r) == d and r["arm"] == a])
            out[d][SHORT[a]] = v
            line += f" {SHORT[a]}:{v[0]}({v[1]})"
        print(line)
    return out


res = {}
res["family_model"] = {}
for m in sorted({r["model"] for r in rows}):
    sub = [r for r in rows if r["model"] == m]
    print(f"\n#### model {m}")
    rows_save = rows
    rows = sub
    res["family_model"][m] = table(lambda r: r["family"], f"family ({m})")
    rows = rows_save
res["difficulty"] = table(lambda r: r["difficulty"], "difficulty")
res["out_band"] = table(lambda r: json.loads(
    open(D / "FROZEN_TASK_MANIFEST.jsonl").read().splitlines().__class__ and "x") if False
    else r.get("family"), "family(all models)")
# output-size & session bands from manifest
MAN = {json.loads(l)["task_id"]: json.loads(l)
       for l in (D / "FROZEN_TASK_MANIFEST.jsonl").read_text().splitlines()}
res["raw_output_band"] = table(lambda r: MAN[r["task_id"]]["raw_output_band"], "raw_output_band")
res["session_band"] = table(lambda r: MAN[r["task_id"]]["session_band"], "session_band")
res["retrieval_mode"] = table(lambda r: MAN[r["task_id"]]["retrieval_mode"], "retrieval_mode")
res["synthetic"] = table(lambda r: MAN[r["task_id"]]["synthetic"], "synthetic_vs_real")

# activation-conditioned (9gate rows with routes>0 vs ==0), paired vs baseline within block
byblock = defaultdict(dict)
for r in rows:
    byblock[(r["task_id"], r["model"], r["effort"], r["rep"])][r["arm"]] = r
act, noact = [], []
for bk, arms in byblock.items():
    g, b = arms.get(ARMS[2]), arms.get(ARMS[0])
    if g and b and g.get("cost_usd") is not None and b.get("cost_usd") is not None:
        (act if (g.get("gate_routes") or 0) > 0 else noact).append(
            g["cost_usd"] - b["cost_usd"])
print(f"\n== activation-conditioned 9gate-vs-base cost delta ==")
for name, d in (("routes>0", act), ("routes==0", noact)):
    if d:
        print(f"{name}: n={len(d)} mean=${st.mean(d):+.5f} median=${st.median(d):+.5f}")
res["activation"] = {"routes>0": (len(act), st.mean(act) if act else None),
                     "routes==0": (len(noact), st.mean(noact) if noact else None)}

# tool-call ledger aggregates
tc = [json.loads(l) for l in (D / "ledger_tool_calls.jsonl").read_text().splitlines()
      if f'"{SPLIT}"' in l]
print(f"\n== tool calls by arm ({len(tc)} calls) ==")
res["tools"] = {}
for a in ARMS:
    sub = [t for t in tc if t["arm"] == a]
    n_native = sum(1 for t in sub if t["native"])
    searches = [t for t in sub if t["cmd_category"] == "search"]
    rep = sum(1 for t in searches if t.get("repeated_retrieval"))
    outb = sum(t.get("output_bytes") or 0 for t in sub)
    res["tools"][SHORT[a]] = dict(calls=len(sub), native_share=round(n_native / max(1, len(sub)), 3),
                                  search_calls=len(searches), repeated=rep,
                                  out_bytes=outb, piped=sum(1 for t in sub if t.get("pipes")))
    print(f"{SHORT[a]:9s} calls={len(sub)} native={n_native/max(1,len(sub)):.0%} "
          f"searches={len(searches)} repeated={rep} out_bytes={outb} "
          f"piped={sum(1 for t in sub if t.get('pipes'))}")

# phase shares
ph = [json.loads(l) for l in (D / "phase_assignments.jsonl").read_text().splitlines()
      if f'"{SPLIT}"' in l]
print(f"\n== phase output-token share by arm ==")
res["phases"] = {}
for a in ARMS:
    sub = [p for p in ph if p["arm"] == a]
    tot = sum(p.get("output_tokens") or 0 for p in sub) or 1
    shares = defaultdict(int)
    for p in sub:
        shares[p["phase"]] += p.get("output_tokens") or 0
    res["phases"][SHORT[a]] = {k: round(v / tot, 3) for k, v in sorted(shares.items())}
    print(f"{SHORT[a]:9s} " + " ".join(f"{k.split('_')[0]}={v/tot:.0%}"
                                       for k, v in sorted(shares.items())))

# context growth: cache_read at first mutate turn (per arm, code tasks)
tn = defaultdict(list)
for p in ph:
    tn[p["run_id"]].append(p)
firstedit = defaultdict(list)
for rid, ps in tn.items():
    arm = ps[0]["arm"]
    ed = [p["turn"] for p in ps if p["phase"] == "P5_implementation"]
    if ed:
        t = min(ed)
        cr = next((p.get("cache_read_tokens") for p in ps if p["turn"] == t), None)
        if cr:
            firstedit[arm].append(cr)
print("\n== context size (cache_read) at first edit ==")
res["ctx_first_edit"] = {}
for a in ARMS:
    if firstedit[a]:
        res["ctx_first_edit"][SHORT[a]] = round(st.median(firstedit[a]))
        print(f"{SHORT[a]:9s} median={st.median(firstedit[a]):.0f} n={len(firstedit[a])}")

# difficulty calibration check: empirical vs assigned
print("\n== difficulty audit (baseline arm: sr / mean turns / mean cost) ==")
res["difficulty_audit"] = {}
for d in ("easy", "medium", "hard", "very_hard"):
    sub = [r for r in rows if r["difficulty"] == d and r["arm"] == ARMS[0]]
    if sub:
        sr = sum(1 for r in sub if r.get("success")) / len(sub)
        res["difficulty_audit"][d] = dict(
            sr=round(sr, 3),
            turns=round(st.mean(r.get("num_turns") or 0 for r in sub), 1),
            cost=round(st.mean(r.get("cost_usd") or 0 for r in sub), 4), n=len(sub))
        print(f"{d:10s} {res['difficulty_audit'][d]}")

(D / f"tables_{SPLIT}.json").write_text(json.dumps(res, indent=1, default=str))
print(f"\nwritten tables_{SPLIT}.json")

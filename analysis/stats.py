#!/usr/bin/env python3
"""FROZEN statistical analysis — benchmark_validation_campaign_20260707.

Paired, task-clustered analysis per PRE_REGISTRATION.md. Outputs machine-
readable JSON + printed tables. No system may be tuned from these outputs.

Usage: stats.py --results <jsonl> --split characterization [--out out.json]
       (holdout only after CAMPAIGN_STATE gate flips)
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ARMS = ["baseline_claude_code", "rtk_v0.7.6",
        "observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0"]
PAIRS = [("rtk_v0.7.6", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "baseline_claude_code"),
         ("headroom_v0.27.0", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "rtk_v0.7.6"),
         ("rtk_v0.7.6", "headroom_v0.27.0"),
         ("observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0")]


def load(path, split):
    rows = [json.loads(l) for l in Path(path).read_text().splitlines()]
    dedup = {}
    for r in rows:
        if r.get("run_id"):
            dedup[r["run_id"]] = r  # rescored rows appended later win
    rows = list(dedup.values())
    return [r for r in rows if r.get("split") == split
            and r.get("status") == "completed" and not r.get("infra_failure")]


def block_key(r):
    return (r["task_id"], r["model"], r["effort"], r["rep"])


def cluster_boot(deltas_by_task, n=10000, seed=7):
    """Clustered bootstrap: resample TASKS, average within-task deltas."""
    tasks = sorted(deltas_by_task)
    if not tasks:
        return None
    per_task = [st.mean(deltas_by_task[t]) for t in tasks]
    rng = random.Random(seed)
    means = sorted(st.mean(rng.choice(per_task) for _ in per_task)
                   for _ in range(n))
    return {"mean": st.mean(per_task),
            "median": st.median(per_task),
            "lo": means[int(0.025 * n)], "hi": means[int(0.975 * n)],
            "n_tasks": len(tasks),
            "n_pairs": sum(len(v) for v in deltas_by_task.values())}


def paired(rows, a, b, metric, cond=None, both_success=False):
    byblock = defaultdict(dict)
    for r in rows:
        if cond and not cond(r):
            continue
        byblock[block_key(r)][r["arm"]] = r
    d = defaultdict(list)
    for bk, arms in byblock.items():
        if a in arms and b in arms:
            ra, rb = arms[a], arms[b]
            if both_success and not (ra.get("success") and rb.get("success")):
                continue
            va, vb = metric(ra), metric(rb)
            if va is None or vb is None:
                continue
            d[bk[0]].append(va - vb)
    return cluster_boot(d)


def agg(rows):
    if not rows:
        return {}
    ok = [r for r in rows if r.get("success")]
    cost = sum(r.get("cost_usd") or 0 for r in rows)
    return {"n": len(rows), "success_rate": round(len(ok) / len(rows), 3),
            "cost_attempted": round(cost / len(rows), 5),
            "cost_per_success": round(cost / len(ok), 5) if ok else None,
            "mean_turns": round(st.mean(r.get("num_turns") or 0 for r in rows), 2),
            "mean_cache_read": round(st.mean(r.get("cache_read_tokens") or 0 for r in rows)),
            "mean_cache_create": round(st.mean(r.get("cache_creation_tokens") or 0 for r in rows)),
            "mean_out_tok": round(st.mean(r.get("output_tokens") or 0 for r in rows)),
            "tool_orig": sum(r.get("tool_orig_tok") or 0 for r in rows),
            "tool_comp": sum(r.get("tool_comp_tok") or 0 for r in rows),
            "gate_routes": sum(r.get("gate_routes") or 0 for r in rows),
            "gate_skips": sum(r.get("gate_skips") or 0 for r in rows)}


def bh_fdr(pvalue_like, q=0.10):
    """Benjamini-Hochberg over 'CI excludes zero' surrogates: we use bootstrap
    two-sided pseudo-p = fraction of resampled means crossing 0 (approx from
    lo/hi is insufficient; here p_flag = 0.04 if CI excludes 0 else 1.0 as a
    conservative screen, then BH). Labeled as screening, not exact inference."""
    items = sorted(pvalue_like.items(), key=lambda kv: kv[1])
    m = len(items)
    keep = set()
    for i, (k, p) in enumerate(items, 1):
        if p <= q * i / m:
            keep.add(k)
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--split", default="characterization")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    rows = load(args.results, args.split)
    out = {"split": args.split, "n_rows": len(rows)}
    dims = {
        "all": lambda r: True,
        **{f"family:{f}": (lambda f: lambda r: r["family"] == f)(f)
           for f in sorted({r["family"] for r in rows})},
        **{f"difficulty:{d}": (lambda d: lambda r: r["difficulty"] == d)(d)
           for d in ("easy", "medium", "hard", "very_hard")},
        **{f"model:{m}": (lambda m: lambda r: r["model"] == m)(m)
           for m in sorted({r["model"] for r in rows})},
        **{f"effort:{e}": (lambda e: lambda r: r["effort"] == e)(e)
           for e in sorted({r["effort"] for r in rows})},
    }
    # headline per arm x model
    head = {}
    for m in sorted({r["model"] for r in rows}):
        for a in ARMS:
            head[f"{m}|{a}"] = agg([r for r in rows if r["model"] == m and r["arm"] == a])
    out["headline"] = head
    # paired comparisons across dims
    comps, screen = {}, {}
    for dim, cond in dims.items():
        for a, b in PAIRS:
            key = f"{dim}|{a}-vs-{b}"
            res = {}
            res["cost"] = paired(rows, a, b, lambda r: r.get("cost_usd"), cond)
            res["cost_both_succ"] = paired(rows, a, b, lambda r: r.get("cost_usd"),
                                           cond, both_success=True)
            res["success"] = paired(rows, a, b,
                                    lambda r: 1.0 if r.get("success") else 0.0, cond)
            res["turns"] = paired(rows, a, b, lambda r: r.get("num_turns"), cond)
            res["cache_read"] = paired(rows, a, b,
                                       lambda r: r.get("cache_read_tokens"), cond)
            res["out_tokens"] = paired(rows, a, b,
                                       lambda r: r.get("output_tokens"), cond)
            comps[key] = res
            c = res["cost"]
            if c and c["n_tasks"] >= 3:
                screen[key] = 0.04 if (c["lo"] > 0 or c["hi"] < 0) else 1.0
    out["paired"] = comps
    out["fdr_kept_cost_contrasts"] = sorted(bh_fdr(screen))
    # repetition agreement: same task+model+effort, reps agree on success?
    agree = defaultdict(list)
    byrep = defaultdict(dict)
    for r in rows:
        byrep[(r["task_id"], r["model"], r["effort"], r["arm"])][r["rep"]] = r
    for k, reps in byrep.items():
        if len(reps) >= 2:
            succs = [bool(v.get("success")) for v in reps.values()]
            costs = [v.get("cost_usd") or 0 for v in reps.values()]
            agree["success_agree"].append(1.0 if len(set(succs)) == 1 else 0.0)
            if st.mean(costs) > 0:
                agree["cost_cv"].append(st.pstdev(costs) / st.mean(costs))
    out["repetition"] = {"success_agreement": round(st.mean(agree["success_agree"]), 3)
                         if agree["success_agree"] else None,
                         "cost_cv_median": round(st.median(agree["cost_cv"]), 3)
                         if agree["cost_cv"] else None,
                         "n_rep_groups": len(agree["success_agree"])}
    # ordering stability: best arm by cost/success per model & effort
    orders = {}
    for m in sorted({r["model"] for r in rows}):
        for e in sorted({r["effort"] for r in rows if r["model"] == m}):
            sub = [r for r in rows if r["model"] == m and r["effort"] == e]
            rank = sorted(ARMS, key=lambda a: (agg([r for r in sub if r["arm"] == a])
                                               or {}).get("cost_per_success") or 9e9)
            orders[f"{m}|{e}"] = rank
    out["ordering"] = orders
    # sensitivity: leave-one-task-out on the primary all|9gate-vs-baseline cost
    a, b = ARMS[2], ARMS[0]
    tasks = sorted({r["task_id"] for r in rows})
    loo = {}
    for t in tasks:
        res = paired(rows, a, b, lambda r: r.get("cost_usd"),
                     lambda r: r["task_id"] != t)
        if res:
            loo[t] = round(res["mean"], 5)
    out["leave_one_out_9gate_vs_baseline_cost"] = loo
    txt = json.dumps(out, indent=1, default=str)
    if args.out:
        Path(args.out).write_text(txt)
    # console digest
    print(f"rows={len(rows)}")
    for k, v in head.items():
        if v:
            print(f"{k:60s} sr={v['success_rate']} cpa=${v['cost_attempted']} "
                  f"cps={v['cost_per_success']} turns={v['mean_turns']}")
    print("\nFDR-kept cost contrasts (screening):")
    for k in out["fdr_kept_cost_contrasts"]:
        c = comps[k]["cost"]
        print(f"  {k:70s} d=${c['mean']:+.5f} CI[{c['lo']:+.5f},{c['hi']:+.5f}] "
              f"tasks={c['n_tasks']}")
    print("\nrepetition:", out["repetition"])
    print("ordering by cost/success:", json.dumps(orders, indent=0))


if __name__ == "__main__":
    main()

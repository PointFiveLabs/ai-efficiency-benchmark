#!/usr/bin/env python3
"""FROZEN expansion statistics (v2) — adds to stats.py:
 - repository-clustered bootstrap CIs (resample repos, then tasks within)
 - leave-one-repository-out (LORO) sensitivity
 - direct interaction-difference tests: bootstrap of (delta in stratum A −
   delta in stratum B), clustered by task — arm×model, arm×effort,
   arm×retrieval-intensity, arm×output-size, arm×lexical/semantic,
   arm×session-length
 - pipe-eligibility stratum reporting for rtk_v0.7.6
Original stats.py stays frozen for the base campaign; this file is frozen at
expansion E2 before any expansion characterization run is analyzed.
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
from collections import defaultdict
from pathlib import Path

ARMS = ["baseline_claude_code", "rtk_v0.7.6",
        "observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0"]
PAIRS = [("rtk_v0.7.6", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "baseline_claude_code"),
         ("headroom_v0.27.0", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "rtk_v0.7.6")]


def load(path, splits, man):
    seen = {}
    for l in Path(path).read_text().splitlines():
        r = json.loads(l)
        if r.get("run_id"):
            seen[r["run_id"]] = r
    rows = [r for r in seen.values() if r.get("split") in splits
            and r.get("status") == "completed" and not r.get("infra_failure")
            and r.get("task_id") in man and not man[r["task_id"]].get("defective")]
    return rows


def task_deltas(rows, a, b, metric=lambda r: r.get("cost_usd"), cond=None):
    bb = defaultdict(dict)
    for r in rows:
        if cond and not cond(r):
            continue
        bb[(r["task_id"], r["model"], r["effort"], r["rep"])][r["arm"]] = r
    d = defaultdict(list)
    for k, arms in bb.items():
        if a in arms and b in arms:
            va, vb = metric(arms[a]), metric(arms[b])
            if va is not None and vb is not None:
                d[k[0]].append(va - vb)
    return {t: st.mean(v) for t, v in d.items()}


def boot_tasks(pt, n=10000, seed=7):
    vals = list(pt.values())
    if len(vals) < 3:
        return None
    rng = random.Random(seed)
    ms = sorted(st.mean(rng.choice(vals) for _ in vals) for _ in range(n))
    return {"mean": st.mean(vals), "lo": ms[int(.025 * n)], "hi": ms[int(.975 * n)],
            "n_tasks": len(vals)}


def boot_repos(pt, task_repo, n=10000, seed=7):
    byrepo = defaultdict(list)
    for t, v in pt.items():
        byrepo[task_repo[t]].append(v)
    repos = sorted(byrepo)
    if len(repos) < 3:
        return None
    rng = random.Random(seed)
    ms = []
    for _ in range(n):
        samp = [rng.choice(repos) for _ in repos]
        vals = [v for rp in samp for v in byrepo[rp]]
        ms.append(st.mean(vals))
    ms.sort()
    return {"mean": st.mean(list(pt.values())), "lo": ms[int(.025 * n)],
            "hi": ms[int(.975 * n)], "n_repos": len(repos)}


def loro(pt, task_repo):
    out = {}
    for rp in sorted({task_repo[t] for t in pt}):
        rest = {t: v for t, v in pt.items() if task_repo[t] != rp}
        if len(rest) >= 3:
            out[f"minus:{rp}"] = round(st.mean(rest.values()), 5)
    return out


def interaction(rows, a, b, strat_fn, s1, s2, metric=lambda r: r.get("cost_usd"),
                n=10000, seed=11):
    """Bootstrap CI of (mean per-task delta in stratum s1) − (in s2)."""
    d1 = task_deltas(rows, a, b, metric, lambda r: strat_fn(r) == s1)
    d2 = task_deltas(rows, a, b, metric, lambda r: strat_fn(r) == s2)
    common_free = True  # strata may share tasks (model/effort) or not (task attrs)
    v1, v2 = list(d1.values()), list(d2.values())
    if len(v1) < 3 or len(v2) < 3:
        return None
    rng = random.Random(seed)
    ms = sorted((st.mean(rng.choice(v1) for _ in v1)
                 - st.mean(rng.choice(v2) for _ in v2)) for _ in range(n))
    return {"diff": st.mean(v1) - st.mean(v2), "lo": ms[int(.025 * n)],
            "hi": ms[int(.975 * n)], "n1": len(v1), "n2": len(v2),
            "sig": ms[int(.025 * n)] > 0 or ms[int(.975 * n)] < 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--splits", default="characterization,e_characterization")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    man = {json.loads(l)["task_id"]: json.loads(l)
           for l in Path(args.manifest).read_text().splitlines()}
    rows = load(args.results, tuple(args.splits.split(",")), man)
    task_repo = {t: man[t]["repo"] for t in man}
    out = {"splits": args.splits, "n_rows": len(rows),
           "n_tasks": len({r["task_id"] for r in rows}),
           "n_repos": len({r["repo"] for r in rows})}
    res = {}
    for a, b in PAIRS:
        key = f"{a.split('_')[-1][:8]}-vs-{b.split('_')[-1][:8]}"
        pt = task_deltas(rows, a, b)
        res[key] = {"task_ci": boot_tasks(pt), "repo_ci": boot_repos(pt, task_repo),
                    "loro": loro(pt, task_repo)}
        inter = {}
        inter["model:haiku-vs-sonnet"] = interaction(
            rows, a, b, lambda r: r["model"], "claude-haiku-4-5", "claude-sonnet-5")
        inter["model:sonnet-vs-opus"] = interaction(
            rows, a, b, lambda r: r["model"], "claude-sonnet-5", "claude-opus-4-8")
        inter["effort:low-vs-high"] = interaction(
            rows, a, b, lambda r: r["effort"], "low", "high")
        inter["outband:large-vs-tiny/small"] = interaction(
            rows, a, b,
            lambda r: "L" if man[r["task_id"]]["raw_output_band"] == "large" else "S",
            "L", "S")
        inter["retrieval:lex-vs-sem"] = interaction(
            rows, a, b, lambda r: man[r["task_id"]]["retrieval_mode"],
            "lexical", "semantic")
        inter["session:long-vs-short"] = interaction(
            rows, a, b, lambda r: man[r["task_id"]]["session_band"], "long", "short")
        res[key]["interactions"] = inter
    out["pairs"] = res
    # v0.7.6 pipe-eligibility stratum
    pe = lambda r: man[r["task_id"]].get("pipe_eligible", man[r["task_id"]]["pipes_expected"])
    for label, cond in (("pipe_eligible", pe), ("pipe_safe", lambda r: not pe(r))):
        pt = task_deltas(rows, "rtk_v0.7.6", "baseline_claude_code",
                         cond=cond)
        sr = [r for r in rows if r["arm"] == "rtk_v0.7.6" and cond(r)]
        out[f"v076_{label}"] = {"cost_ci": boot_tasks(pt),
                                "success_rate": round(sum(1 for r in sr if r.get("success"))
                                                      / len(sr), 3) if sr else None,
                                "n_runs": len(sr)}
    Path(args.out).write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, indent=1))
    for k, v in res.items():
        t = v["task_ci"]
        rc = v["repo_ci"]
        print(f"\n{k}: task-CI d=${t['mean']:+.5f} [{t['lo']:+.5f},{t['hi']:+.5f}] n={t['n_tasks']}"
              + (f" | repo-CI [{rc['lo']:+.5f},{rc['hi']:+.5f}] n_repos={rc['n_repos']}" if rc else ""))
        for ik, iv in v["interactions"].items():
            if iv:
                print(f"  int {ik:26s} diff=${iv['diff']:+.5f} "
                      f"[{iv['lo']:+.5f},{iv['hi']:+.5f}] {'SIG' if iv['sig'] else '-'}")


if __name__ == "__main__":
    main()

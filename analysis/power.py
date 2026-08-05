#!/usr/bin/env python3
"""Statistical power & effective-sample-size analysis (post-hoc, frozen data).

Task is the independent unit. Within-task repetitions are clustered:
  ICC (one-way ANOVA), Kish design effect DE = 1+(m-1)*ICC, n_eff = n/DE.
MDE for paired task-level mean deltas (two-sided alpha .05):
  MDE = (z_a/2 + z_pow) * sd(per-task deltas)/sqrt(n_tasks)
  z: 80% -> 2.802, 90% -> 3.242; FDR screen approximated at alpha .0125
  (the campaign's BH q=.10 with ~40 screened contrasts) -> z_a/2=2.50.
Observed power = Phi(|mean|/SE - 1.96). Subgroups with <6 tasks flagged UNSTABLE.
"""
from __future__ import annotations

import json
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

D = Path("deliverables")
ARMS = ["baseline_claude_code", "rtk_v0.7.6",
        "observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0"]
SHORT = dict(zip(ARMS, ["base", "v076", "9gate", "headroom"]))
PAIRS = [("rtk_v0.7.6", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "baseline_claude_code"),
         ("headroom_v0.27.0", "baseline_claude_code"),
         ("observer_rtk_full_9gate_f1d7d32", "rtk_v0.7.6"),
         ("rtk_v0.7.6", "headroom_v0.27.0"),
         ("observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0")]

seen = {}
for l in open(D / "results.jsonl"):
    r = json.loads(l)
    if r.get("run_id"):
        seen[r["run_id"]] = r
ROWS = [r for r in seen.values() if r.get("status") == "completed"
        and not r.get("infra_failure") and r.get("split") in
        ("characterization", "holdout") and r.get("task_id") != "ref_ledger_key"]
MAN = {json.loads(l)["task_id"]: json.loads(l)
       for l in (D / "FROZEN_TASK_MANIFEST.jsonl").read_text().splitlines()}
# tool calls per run + first-edit turn from ledgers
TC = defaultdict(int)
for f in ("ledger_tool_calls.jsonl",):
    for l in open(D / f):
        t = json.loads(l)
        TC[t["run_id"]] += 1
FE = {}
for l in open(D / "phase_assignments.jsonl"):
    p = json.loads(l)
    if p["phase"] == "P5_implementation" and p["run_id"] not in FE:
        FE[p["run_id"]] = p["turn"]

METRICS = {
    "success": lambda r: 1.0 if r.get("success") else 0.0,
    "cost_usd": lambda r: r.get("cost_usd"),
    "uncached_input": lambda r: r.get("input_tokens"),
    "cache_creation": lambda r: r.get("cache_creation_tokens"),
    "cache_read": lambda r: r.get("cache_read_tokens"),
    "generated_tokens": lambda r: r.get("output_tokens"),
    "turns": lambda r: r.get("num_turns"),
    "tool_calls": lambda r: TC.get(r["run_id"]),
    "elapsed_s": lambda r: r.get("wall_s"),
    "first_edit_turn": lambda r: FE.get(r["run_id"]),
    "tool_raw_tok_TSarms": lambda r: r.get("tool_orig_tok"),
    "tool_delivered_tok_TSarms": lambda r: r.get("tool_comp_tok"),
}
Z = {"80": 2.802, "90": 3.242, "fdr80": 3.302}  # 2.50+0.802 for FDR-adjusted 80%


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def icc(groups):
    groups = [g for g in groups if len(g) >= 2]
    if len(groups) < 3:
        return None
    k = st.mean(len(g) for g in groups)
    gm = st.mean(x for g in groups for x in g)
    msb = sum(len(g) * (st.mean(g) - gm) ** 2 for g in groups) / (len(groups) - 1)
    msw = sum(sum((x - st.mean(g)) ** 2 for x in g) for g in groups) / \
        sum(len(g) - 1 for g in groups)
    if msb + (k - 1) * msw <= 0:
        return 0.0
    return max(0.0, (msb - msw) / (msb + (k - 1) * msw))


def paired_deltas(rows, a, b, metric):
    bb = defaultdict(dict)
    for r in rows:
        bb[(r["task_id"], r["model"], r["effort"], r["rep"])][r["arm"]] = r
    d = defaultdict(list)
    for k, arms in bb.items():
        if a in arms and b in arms:
            va, vb = metric(arms[a]), metric(arms[b])
            if va is not None and vb is not None:
                d[k[0]].append(va - vb)
    return d


def analyze(rows, a, b, metric_name, metric, base_mean=None):
    d = paired_deltas(rows, a, b, metric)
    per_task = {t: st.mean(v) for t, v in d.items()}
    n = len(per_task)
    if n < 3:
        return None
    vals = list(per_task.values())
    mean = st.mean(vals)
    sd = st.pstdev(vals) * math.sqrt(n / (n - 1)) if n > 1 else 0
    se = sd / math.sqrt(n)
    out = {"n_tasks": n, "n_pairs": sum(len(v) for v in d.values()),
           "mean": mean, "se": se,
           "mde80": Z["80"] * se, "mde90": Z["90"] * se, "mde_fdr80": Z["fdr80"] * se,
           "power_observed": round(phi(abs(mean) / se - 1.96), 3) if se > 0 else None,
           "unstable": n < 6}
    if base_mean:
        out["mde80_pct"] = round(100 * out["mde80"] / base_mean, 1)
        out["mean_pct"] = round(100 * mean / base_mean, 1)
    return out


def main():
    res = {"design": {}}
    # design / ESS summary
    for scope, rows in (("characterization+holdout", ROWS),):
        tasks = {r["task_id"] for r in rows}
        repos = {r["repo"] for r in rows}
        res["design"][scope] = {
            "runs": len(rows), "blocks": len({r["block_id"] for r in rows}),
            "tasks": len(tasks), "repos": len(repos),
            "reps_per_task_mean": round(len(rows) / 4 / len(tasks), 1),
            "tasks_per_family": {f: sum(1 for t in tasks if MAN[t]["family"] == f)
                                 for f in sorted({MAN[t]["family"] for t in tasks})},
            "tasks_per_model": {m: len({r["task_id"] for r in rows if r["model"] == m})
                                for m in sorted({r["model"] for r in rows})},
            "tasks_per_effort": {e: len({r["task_id"] for r in rows if r["effort"] == e})
                                 for e in sorted({r["effort"] for r in rows})},
            "tasks_per_difficulty": {d: sum(1 for t in tasks if MAN[t]["difficulty"] == d)
                                     for d in ("easy", "medium", "hard", "very_hard")},
        }
        # ICC on cost within (task, model, effort, arm) rep groups
        iccs = {}
        for arm in ARMS:
            groups = defaultdict(list)
            for r in rows:
                if r["arm"] == arm and r.get("cost_usd") is not None:
                    groups[(r["task_id"], r["model"], r["effort"])].append(r["cost_usd"])
            iccs[SHORT[arm]] = round(icc(list(groups.values())), 3)
        res["design"][scope]["icc_cost_across_reps"] = iccs
        m = len(rows) / 4 / len(tasks)
        res["design"][scope]["n_eff_kish_per_arm"] = {
            k: round(len(rows) / 4 / (1 + (m - 1) * v), 1) for k, v in iccs.items()}
    # MDE / power tables
    base_cost = {mdl: st.mean(r["cost_usd"] for r in ROWS
                              if r["arm"] == ARMS[0] and r["model"] == mdl)
                 for mdl in {r["model"] for r in ROWS}}
    subgroups = {"all": lambda r: True}
    for mdl in sorted({r["model"] for r in ROWS}):
        subgroups[f"model:{mdl.split('-')[1]}"] = (lambda m: lambda r: r["model"] == m)(mdl)
    for e in sorted({r["effort"] for r in ROWS}):
        subgroups[f"effort:{e}"] = (lambda e: lambda r: r["effort"] == e)(e)
    for dif in ("easy", "medium", "hard", "very_hard"):
        subgroups[f"diff:{dif}"] = (lambda d: lambda r: r["difficulty"] == d)(dif)
    subgroups["retrieval_heavy"] = lambda r: MAN[r["task_id"]]["raw_output_band"] in ("large",)
    subgroups["low_retrieval"] = lambda r: MAN[r["task_id"]]["raw_output_band"] in ("tiny", "small")
    subgroups["long_session"] = lambda r: MAN[r["task_id"]]["session_band"] == "long"
    subgroups["short_task"] = lambda r: MAN[r["task_id"]]["session_band"] == "short"
    subgroups["shell"] = lambda r: not MAN[r["task_id"]]["native_expected"]
    subgroups["native"] = lambda r: MAN[r["task_id"]]["expected_tools"] == "native"
    subgroups["lexical"] = lambda r: MAN[r["task_id"]]["retrieval_mode"] == "lexical"
    subgroups["semantic"] = lambda r: MAN[r["task_id"]]["retrieval_mode"] == "semantic"
    fams = {MAN[t]["family"] for t in {r["task_id"] for r in ROWS}}
    for f in sorted(fams):
        subgroups[f"family:{f}"] = (lambda f: lambda r: MAN[r["task_id"]]["family"] == f)(f)

    res["power"] = {}
    for a, b in PAIRS:
        key = f"{SHORT[a]}-vs-{SHORT[b]}"
        res["power"][key] = {}
        for sg, cond in subgroups.items():
            rows = [r for r in ROWS if cond(r)]
            r_cost = analyze(rows, a, b, "cost_usd", METRICS["cost_usd"],
                             st.mean(x["cost_usd"] for x in rows if x["arm"] == ARMS[0])
                             if any(x["arm"] == ARMS[0] for x in rows) else None)
            r_succ = analyze(rows, a, b, "success", METRICS["success"])
            if r_cost:
                res["power"][key][sg] = {"cost": r_cost, "success": r_succ}
    # full metric MDEs for the primary pair set on 'all'
    res["metric_mde_all"] = {}
    for a, b in PAIRS[:3]:
        key = f"{SHORT[a]}-vs-{SHORT[b]}"
        res["metric_mde_all"][key] = {}
        for mname, mfn in METRICS.items():
            r = analyze(ROWS, a, b, mname, mfn)
            if r:
                res["metric_mde_all"][key][mname] = {
                    k: (round(v, 5) if isinstance(v, float) else v)
                    for k, v in r.items()}
    res["not_instrumented"] = ["time_to_first_correct_file (not captured)",
                               "thinking_tokens (provider does not expose)",
                               "raw_tool_tokens for baseline/headroom (boundary unobservable)"]
    (D / "power_analysis.json").write_text(json.dumps(res, indent=1, default=str))
    # digest
    dd = res["design"]["characterization+holdout"]
    print(f"runs={dd['runs']} blocks={dd['blocks']} tasks={dd['tasks']} repos={dd['repos']}")
    print("ICC(cost, reps):", dd["icc_cost_across_reps"])
    print("Kish n_eff/arm:", dd["n_eff_kish_per_arm"])
    print("tasks/model:", dd["tasks_per_model"])
    print("tasks/effort:", dd["tasks_per_effort"])
    print("\n== cost MDE80 (abs / % of baseline) + observed power, key comparisons ==")
    for key in ("v076-vs-base", "9gate-vs-base", "headroom-vs-base"):
        for sg in ("all", "model:haiku", "model:sonnet", "model:opus",
                   "retrieval_heavy", "low_retrieval", "long_session", "lexical", "semantic"):
            c = res["power"][key].get(sg, {}).get("cost")
            if c:
                flag = " UNSTABLE" if c["unstable"] else ""
                print(f"{key:18s} {sg:16s} n_task={c['n_tasks']:2d} obs=${c['mean']:+.5f} "
                      f"MDE80=${c['mde80']:.5f} ({c.get('mde80_pct','?')}%) "
                      f"power={c['power_observed']}{flag}")


if __name__ == "__main__":
    main()

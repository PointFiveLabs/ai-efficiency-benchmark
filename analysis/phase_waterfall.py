#!/usr/bin/env python3
"""Phase-level waterfall decomposition (descriptive, post-campaign, $0).

Allocates each run's ACTUAL billed cost across its turns proportionally to
price-weighted token usage (standard Anthropic ratios within a model:
input 1 : output 5 : cache-create 1.25 : cache-read 0.1), then sums by frozen
phase. Paired within blocks (task×model×effort×rep) vs baseline. Strata:
bulk-retrieval (raw_output_band=large) vs rest; v0.7.6 git-pipe-corruption
stratum (shellwork_git_summary) reported separately. Thinking tokens: not
exposed by the provider — unavailable. Phase elapsed time: turns-share proxy
of run wall time (labeled proxy). Raw tool tokens: RTK arms only (stats.db);
delivered tool tokens: transcript estimate for all arms.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

D = Path("deliverables")
ARMS = ["baseline_claude_code", "rtk_v0.7.6",
        "observer_rtk_full_9gate_f1d7d32", "headroom_v0.27.0"]
SHORT = dict(zip(ARMS, ["base", "v076", "9gate", "headroom"]))
PH = ["P1_orientation", "P2_retrieval", "P3_diagnosis", "P4_planning",
      "P5_implementation", "P6_testing_debug", "P7_verification",
      "P8_final_response", "ambiguous_or_mixed"]
W = {"in": 1.0, "out": 5.0, "cc": 1.25, "cr": 0.1}

seen = {}
for l in open(D / "results.jsonl"):
    r = json.loads(l)
    if r.get("run_id"):
        seen[r["run_id"]] = r
RES = {rid: r for rid, r in seen.items() if r.get("status") == "completed"}
MAN = {json.loads(l)["task_id"]: json.loads(l)
       for l in (D / "MANIFEST_COMBINED.jsonl").read_text().splitlines()}

phases = defaultdict(list)   # run_id -> [phase rows]
for src in (D / "phase_assignments.jsonl", D / "e_ledgers" / "phase_assignments.jsonl"):
    if src.exists():
        for l in open(src):
            p = json.loads(l)
            phases[p["run_id"]].append(p)
tcalls = defaultdict(list)   # (run_id, turn) -> tool calls
for src in (D / "ledger_tool_calls.jsonl", D / "e_ledgers" / "ledger_tool_calls.jsonl"):
    if src.exists():
        for l in open(src):
            t = json.loads(l)
            tcalls[(t["run_id"], t["turn"])].append(t)
turns_in = defaultdict(dict)  # run_id -> turn -> input_tokens (uncached)
for src in (D / "ledger_turns.jsonl", D / "e_ledgers" / "ledger_turns.jsonl"):
    if src.exists():
        for l in open(src):
            t = json.loads(l)
            turns_in[t["run_id"]][t["turn"]] = t.get("input_tokens") or 0


def run_phase_table(rid):
    r = RES.get(rid)
    ps = phases.get(rid)
    if not r or not ps or r.get("cost_usd") is None:
        return None
    tw = []
    for p in ps:
        uin = turns_in.get(rid, {}).get(p["turn"], 0)
        w = (uin * W["in"] + (p.get("output_tokens") or 0) * W["out"]
             + (p.get("cache_creation_tokens") or 0) * W["cc"]
             + (p.get("cache_read_tokens") or 0) * W["cr"])
        tw.append(w)
    tot = sum(tw) or 1
    out = {}
    nturns = len(ps)
    for p, w in zip(ps, tw):
        ph = p["phase"]
        d = out.setdefault(ph, defaultdict(float))
        d["turns"] += 1
        d["out_tok"] += p.get("output_tokens") or 0
        d["cc_tok"] += p.get("cache_creation_tokens") or 0
        d["cr_tok"] += p.get("cache_read_tokens") or 0
        d["in_tok"] += turns_in.get(rid, {}).get(p["turn"], 0)
        d["tool_calls"] += p.get("tool_calls") or 0
        d["tool_deliv_tok"] += p.get("tool_output_tokens_est") or 0
        d["cost"] += r["cost_usd"] * w / tot
        d["wall_proxy_s"] += (r.get("wall_s") or 0) / nturns
        for t in tcalls.get((rid, p["turn"]), []):
            if t.get("repeated_retrieval"):
                d["repeat_tok"] += t.get("output_tokens_est") or 0
                d["repeat_calls"] += 1
    # re-entry: P2 turns occurring after the first P5 turn
    p5 = [p["turn"] for p in ps if p["phase"] == "P5_implementation"]
    if p5:
        fe = min(p5)
        out.setdefault("_meta", defaultdict(float))["reentry_P2_after_edit"] = \
            sum(1 for p in ps if p["phase"] == "P2_retrieval" and p["turn"] > fe)
        out["_meta"]["first_edit_turn"] = fe
    return out


def paired_phase_delta(arm, cond=None, splits=None):
    bb = defaultdict(dict)
    for rid, r in RES.items():
        if splits and r.get("split") not in splits:
            continue
        if r.get("task_id") not in MAN or MAN[r["task_id"]].get("defective"):
            continue
        if cond and not cond(r):
            continue
        bb[(r["task_id"], r["model"], r["effort"], r["rep"])][r["arm"]] = rid
    agg = defaultdict(lambda: defaultdict(list))
    npairs = 0
    for k, arms in bb.items():
        if arm in arms and ARMS[0] in arms:
            ta, tb = run_phase_table(arms[arm]), run_phase_table(arms[ARMS[0]])
            if not ta or not tb:
                continue
            npairs += 1
            for ph in PH + ["_meta"]:
                da, db = ta.get(ph, {}), tb.get(ph, {})
                for m in set(da) | set(db):
                    agg[ph][m].append((da.get(m, 0) or 0) - (db.get(m, 0) or 0))
    return agg, npairs


def fmt(agg, npairs, metrics=("cost", "turns", "cr_tok", "out_tok",
                              "tool_deliv_tok", "tool_calls", "repeat_tok")):
    lines = []
    for ph in PH:
        d = agg.get(ph)
        if not d:
            continue
        parts = []
        for m in metrics:
            v = d.get(m)
            if v:
                mv = st.mean(v)
                parts.append(f"{m}={mv:+.4f}" if m == "cost" else f"{m}={mv:+.0f}")
        if parts:
            lines.append(f"  {ph:22s} " + " ".join(parts))
    meta = agg.get("_meta", {})
    if meta.get("first_edit_turn"):
        lines.append(f"  first_edit_turn delta {st.mean(meta['first_edit_turn']):+.2f}; "
                     f"P2-reentry-after-edit delta {st.mean(meta.get('reentry_P2_after_edit', [0])):+.2f}")
    return "\n".join(lines) + f"\n  (n_pairs={npairs})"


def main():
    all_splits = ("characterization", "holdout", "e_characterization", "e_holdout")
    conds = {
        "ALL": (None, all_splits),
        "bulk_retrieval": (lambda r: MAN[r["task_id"]]["raw_output_band"] == "large", all_splits),
        "read_only_mix": (lambda r: MAN[r["task_id"]]["raw_output_band"] != "large", all_splits),
    }
    report = {}
    for arm in ARMS[1:]:
        print(f"\n===== {SHORT[arm]} - baseline: per-phase paired deltas (per run) =====")
        for cname, (cond, sp) in conds.items():
            c2 = cond
            if arm == ARMS[1]:  # v076: exclude the corrupted-git stratum from main view
                c2 = (lambda r: (cond(r) if cond else True)
                      and r["task_id"] != "shellwork_git_summary")
            agg, n = paired_phase_delta(arm, c2, sp)
            print(f"-- {cname}")
            print(fmt(agg, n))
            report[f"{SHORT[arm]}|{cname}"] = {
                ph: {m: round(st.mean(v), 5) for m, v in d.items() if v}
                for ph, d in agg.items()}
    # v076 corrupted stratum separately
    agg, n = paired_phase_delta(ARMS[1],
                                lambda r: r["task_id"] == "shellwork_git_summary",
                                all_splits)
    print("\n===== v076 GIT-PIPE-CORRUPTION stratum (separate; NOT efficiency) =====")
    print(fmt(agg, n))
    report["v076|pipe_corrupted"] = {ph: {m: round(st.mean(v), 5) for m, v in d.items() if v}
                                     for ph, d in agg.items()}
    (D / "phase_waterfall.json").write_text(json.dumps(report, indent=1))
    print("\nwritten deliverables/phase_waterfall.json")


if __name__ == "__main__":
    main()

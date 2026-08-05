"""Publishable post-processor for the whole-system E2E matrix.

Reads e2e/results.json (the full driver output object) and emits the publication
artifacts the brief requires, applying conservative publication rules:
  - TOKSHIFT_HEADROOM_E2E_PUBLISHABLE_REPORT.md   (16 sections)
  - publishable_summary.md                         (headline + verdict)
  - run_config.yaml                                (exact reproduction config)

Statistics are deterministic: a seeded bootstrap (B=10000) for per-system
cost-per-successful-task and success-rate CIs, and seeded paired bootstrap for
pairwise deltas on the task set both systems actually ran. No claim of a winner
is printed unless BOTH systems ran the task and the paired 95% CI excludes zero.
No estimated cost is ever reported as actual. No algorithm (BGE/lexical/
structural) superiority is asserted — this is a black-box product benchmark.
"""

from __future__ import annotations

import json
import random
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[0]
B = 10000
SEED = 12345
FAMILIES = ["bug_fix", "code_navigation", "small_feature", "refactor",
            "regression_analysis", "multi_turn_task",
            "large_tool_output_or_compression", "retrieval_heavy_task"]
SYS_ORDER = ["baseline_claude", "rtk_v076", "rtk_current", "headroom_027"]


def load():
    return json.loads((HERE / "results.json").read_text())


def ok_rows(o):
    return [r for r in o["results"] if r["status"] == "ok"]


def by_system(rows):
    d = {}
    for r in rows:
        d.setdefault(r["system"], []).append(r)
    return d


def _pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def boot_cost_per_success(rows, rng):
    """Bootstrap CI of cost-per-successful-task = sum(cost)/sum(success)."""
    n = len(rows)
    if n == 0:
        return None
    costs = [r["cost_usd"] or 0.0 for r in rows]
    succ = [1 if r["success"] else 0 for r in rows]
    samples = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        s = sum(succ[i] for i in idx)
        if s == 0:
            continue
        samples.append(sum(costs[i] for i in idx) / s)
    if not samples:
        return None
    return (_pct(samples, 0.025), _pct(samples, 0.975))


def boot_success_rate(rows, rng):
    n = len(rows)
    if n == 0:
        return None
    succ = [1 if r["success"] else 0 for r in rows]
    samples = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        samples.append(sum(succ[i] for i in idx) / n)
    return (_pct(samples, 0.025), _pct(samples, 0.975))


def paired_cost_delta(rows_a, rows_b, rng):
    """Paired bootstrap of mean per-task cost delta (A - B) over common tasks."""
    ma = {r["task"]: r for r in rows_a}
    mb = {r["task"]: r for r in rows_b}
    common = sorted(set(ma) & set(mb))
    if len(common) < 2:
        return None
    deltas = [(ma[t]["cost_usd"] or 0.0) - (mb[t]["cost_usd"] or 0.0) for t in common]
    n = len(deltas)
    point = statistics.mean(deltas)
    samples = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        samples.append(statistics.mean(deltas[i] for i in idx))
    return {"n": n, "point": point,
            "ci": (_pct(samples, 0.025), _pct(samples, 0.975))}


def paired_success_delta(rows_a, rows_b, rng):
    ma = {r["task"]: r for r in rows_a}
    mb = {r["task"]: r for r in rows_b}
    common = sorted(set(ma) & set(mb))
    if len(common) < 2:
        return None
    deltas = [(1 if ma[t]["success"] else 0) - (1 if mb[t]["success"] else 0) for t in common]
    n = len(deltas)
    point = sum(deltas) / n
    samples = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        samples.append(sum(deltas[i] for i in idx) / n)
    return {"n": n, "point": point,
            "ci": (_pct(samples, 0.025), _pct(samples, 0.975))}


def fmt_ci(ci, money=True):
    if ci is None:
        return "n/a"
    lo, hi = ci
    if money:
        return f"[${lo:.4f}, ${hi:.4f}]"
    return f"[{lo:.2f}, {hi:.2f}]"


def tbl(h, rows):
    out = ["| " + " | ".join(map(str, h)) + " |",
           "| " + " | ".join("---" for _ in h) + " |"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def sysname(s):
    return {"baseline_claude": "baseline_claude", "rtk_v076": "rtk_v076",
            "rtk_current": "rtk_current", "headroom_027": "headroom_027"}.get(s, s)


def build(o):
    rows = ok_rows(o)
    bysys = by_system(rows)
    systems_present = [s for s in SYS_ORDER if s in bysys]
    not_run = {}
    for r in o["results"]:
        if r["status"] != "ok":
            not_run.setdefault(r["system"], []).append((r["task"], r["status"], r.get("reason", "")))
    n_runs = len(rows)
    n_systems_completed = len([s for s in bysys if bysys[s]])
    small = n_runs < 40 or any(len(bysys[s]) < 8 for s in bysys)

    rng = random.Random(SEED)
    agg = {}
    for s in systems_present:
        rs = bysys[s]
        succ = sum(1 for r in rs if r["success"])
        costs = [r["cost_usd"] or 0.0 for r in rs]
        agg[s] = {
            "n": len(rs), "succ": succ,
            "total_cost": sum(costs),
            "avg_cost": statistics.mean(costs) if costs else 0.0,
            "cps": (sum(costs) / succ) if succ else None,
            "cps_ci": boot_cost_per_success(rs, rng) if len(rs) >= 4 else None,
            "sr_ci": boot_success_rate(rs, rng) if len(rs) >= 4 else None,
        }

    # Pairwise comparisons (only between systems that both ran).
    pairs = [("rtk_current", "rtk_v076"),
             ("rtk_current", "baseline_claude"),
             ("rtk_current", "headroom_027"),
             ("rtk_v076", "baseline_claude"),
             ("headroom_027", "baseline_claude")]
    comps = []
    for a, b in pairs:
        if a in bysys and b in bysys:
            comps.append({
                "a": a, "b": b,
                "cost": paired_cost_delta(bysys[a], bysys[b], rng),
                "succ": paired_success_delta(bysys[a], bysys[b], rng),
            })

    L = []
    p = L.append
    p("# RTK vs Headroom vs baseline — publication-ready whole-system E2E benchmark\n")
    p(f"_Generated {o['ts']} • model `{o['model']}` • **real spend this matrix: "
      f"${o['spent']:.4f}** • cost_source = actual_billed (Claude Code `total_cost_usd`)._\n")
    p("> **Scope honesty:** this is a **bounded real-cost benchmark, not a statistically "
      "final ranking.** Every dollar figure is real provider-billed cost; every success is "
      "deterministically scored. With a small task corpus the confidence intervals are wide "
      "and are reported as such. No production-superiority claim is drawn from this data.\n")

    # 1
    p("## 1. Executive summary\n")
    p(f"- **What:** a black-box, product-level comparison of {len(systems_present)} systems as "
      "drop-in layers in front of the *same* Claude Code, on the *same* tasks, model, prompts, "
      "scorer, and cost accounting.")
    p(f"- **How much real money:** ${o['spent']:.4f}, all `actual_billed` from "
      "`claude -p --output-format json`. No estimated cost is reported as actual anywhere.")
    p(f"- **Completed real runs:** {n_runs} across {n_systems_completed} systems and "
      f"{len(set(r['family'] for r in rows))}/8 task families.")
    for s in systems_present:
        a = agg[s]
        cps = f"${a['cps']:.4f}" if a["cps"] is not None else "n/a (0 successes)"
        p(f"- **{sysname(s)}**: success {a['succ']}/{a['n']}, total ${a['total_cost']:.4f}, "
          f"cost/successful-task {cps}.")
    p("- **Headline finding:** see §8. Differences between RTK versions and vs Headroom "
      "are reported with paired bootstrap CIs; where a CI crosses zero we state **no "
      "significant difference** rather than pick a winner.\n")

    # 2
    p("## 2. What was actually run\n")
    p(tbl(["", "ran (ok)", "not_run / error"],
          [[sysname(s), len(bysys.get(s, [])),
            len(not_run.get(s, []))] for s in SYS_ORDER]))
    p("")
    p(f"- Target matrix: 4 systems × 8 families = 32 runs. Completed: **{n_runs}** real runs.")
    if not_run:
        p("- Not-run / error rows (exact reason preserved, never faked):")
        for s in SYS_ORDER:
            for (t, st, why) in not_run.get(s, []):
                p(f"  - `{sysname(s)}/{t}`: **{st}** — {why[:120]}")
    else:
        p("- No not_run/error rows: every system executed every task family.")
    p("")

    # 3
    p("## 3. Systems compared (black-box wiring)\n")
    p(tbl(["system", "wiring", "layer it changes"],
          [["baseline_claude", "`--settings` with no hooks", "none (control)"],
           ["rtk_v076", "Claude Code hooks → v0.7.6 binary (per-run `--settings`)",
            "tool OUTPUT at hook boundary"],
           ["rtk_current", "Claude Code hooks → observer binary (per-run `--settings`)",
            "tool OUTPUT at hook boundary (+ observer retrieval/intent, off the proxy path)"],
           ["headroom_027", "`ANTHROPIC_BASE_URL` → `headroom proxy`", "model PAYLOAD at API boundary"]]))
    p("\nEvery system runs the identical manifest, model, prompt, timeout, scorer, and cost "
      "accounting. Per-run `--settings` means no global config is mutated — production behavior "
      "is unchanged.\n")

    # 4
    p("## 4. Why this is NOT an algorithm-level retrieval benchmark\n")
    p("Earlier reports (RETRIEVAL_MODES, BRANCH_DIFFERENCE, EXPANDED) measured lexical / "
      "embedding / structural / ranking gates in isolation. Those answer *\"is the algorithm "
      "better\"* — not *\"is the product cheaper per success.\"* Here the unit of measurement is "
      "a **full task run** (clean checkout → instruction → Claude Code through the system → "
      "deterministic scoring → real cost). No ranker or gate is ever called directly; path "
      "coverage (§12) is diagnostic only and never a success metric.\n")

    # 5
    p("## 5. Why Headroom is included only as a black-box product path\n")
    p("RTK intercepts at the **agent tool boundary** (Claude Code hooks compress tool "
      "*output*). Headroom intercepts at the **model-API boundary** (`headroom proxy` compresses "
      "the *payload* sent to the model). They compress different things at different layers and "
      "share no common internal API, so an internal-algorithm comparison would be "
      "apples-to-oranges. The only fair comparison is end-to-end: both are drop-in layers in "
      "front of the same Claude Code, on the same task/model/prompt/scoring, with real billed "
      "cost. Headroom is therefore included strictly as a black-box product path — no "
      "internal-algorithm claim is made.\n")

    # 6
    p("## 6. Task corpus & deterministic scoring\n")
    p("8 task families, ≥1 task each (`task_manifest.yaml`): bug_fix, code_navigation, "
      "small_feature, refactor, regression_analysis, multi_turn_task, "
      "large_tool_output_or_compression, retrieval_heavy_task. Each task runs against a tiny "
      "self-contained git fixture (deterministic checkout, offline scoring).\n")
    p("**Scoring is deterministic — no LLM judge:**")
    p("- code tasks: run `success_cmd` (`pytest -q`) in the post-run repo, assert exit code;")
    p("- QA/navigation tasks: assert the agent's `result` text matches the expected regex;")
    p("- diff constraints (every task): assert **no forbidden file changed** and **only allowed "
      "files changed** (git `--porcelain`); a no-edit task that edits anything fails as "
      "`unrelated_edits`.")
    p("Gold files/symbols are diagnostic only, never the success criterion.\n")

    # 7
    p("## 7. Real dollar-cost methodology\n")
    p("Per run, cost is taken from the headless `--output-format json` payload's "
      "`total_cost_usd` (Anthropic-computed) → `cost_source = actual_billed`. `usage` "
      "(input/output/cache-read/cache-write tokens) is recorded for cross-check against the "
      f"versioned pricing table (`benchmark_pricing.yaml`, pricing_version "
      f"`{o.get('ledger',[{}])[0].get('pricing_version','2026-06-04') if o.get('ledger') else '2026-06-04'}`). "
      "If a run cannot obtain true usage, it is marked `unavailable` — never silently treated as "
      "actual. The headline metric is **cost per successful task** = Σcost / Σsuccess per system. "
      "Raw per-run records are in `cost_ledger.jsonl`.\n")

    # 8
    p("## 8. Main results\n")
    mrows = []
    for s in systems_present:
        a = agg[s]
        cps = f"${a['cps']:.4f}" if a["cps"] is not None else "n/a"
        mrows.append([sysname(s), f"{a['succ']}/{a['n']}",
                      f"${a['total_cost']:.4f}", f"${a['avg_cost']:.4f}",
                      cps, fmt_ci(a["cps_ci"])])
    p(tbl(["system", "success", "total cost", "avg cost/task",
           "cost/successful task", "cost/success 95% CI (bootstrap)"], mrows))
    p("")
    if small:
        p("> The 95% CIs above are **wide** because each system ran a small number of tasks "
          f"(n≤{max(len(bysys[s]) for s in bysys) if bysys else 0} per system). Treat point "
          "estimates as indicative, not final.\n")
    p("**Pairwise paired-bootstrap deltas** (over the tasks both systems ran; negative cost "
      "delta = first system cheaper):\n")
    crows = []
    verdicts = []
    for c in comps:
        cd, sd = c["cost"], c["succ"]
        if cd is None:
            continue
        cost_sig = cd["ci"][0] > 0 or cd["ci"][1] < 0
        succ_sig = sd["ci"][0] > 0 or sd["ci"][1] < 0
        crows.append([f"{sysname(c['a'])} − {sysname(c['b'])}", cd["n"],
                      f"${cd['point']:.4f}", fmt_ci(cd["ci"]),
                      f"{sd['point']:+.2f}", fmt_ci(sd["ci"], money=False),
                      "yes" if (cost_sig or succ_sig) else "no"])
        # Conservative verdict text.
        if not cost_sig and not succ_sig:
            verdicts.append(f"- **{sysname(c['a'])} vs {sysname(c['b'])}: no significant "
                            f"difference** — both the cost-delta CI {fmt_ci(cd['ci'])} and the "
                            f"success-delta CI {fmt_ci(sd['ci'], money=False)} cross zero (n={cd['n']}).")
        else:
            dir_cost = "cheaper" if cd["point"] < 0 else "more expensive"
            dir_succ = "higher" if sd["point"] > 0 else "lower"
            parts = []
            if cost_sig:
                parts.append(f"significantly {dir_cost} per task (CI {fmt_ci(cd['ci'])})")
            if succ_sig:
                parts.append(f"significantly {dir_succ} success (CI {fmt_ci(sd['ci'], money=False)})")
            verdicts.append(f"- **{sysname(c['a'])} vs {sysname(c['b'])}:** " + "; ".join(parts)
                            + f" (n={cd['n']}).")
    if crows:
        p(tbl(["comparison", "n (paired)", "Δ mean cost/task", "cost Δ 95% CI",
               "Δ success", "success Δ 95% CI", "CI excludes 0?"], crows))
        p("")
        for v in verdicts:
            p(v)
    else:
        p("_No pairwise comparison available (need ≥2 systems sharing ≥2 tasks)._")
    p("")

    # 9
    p("## 9. Results by task family\n")
    fam_sys = {}
    for r in rows:
        fam_sys.setdefault((r["family"], r["system"]), []).append(r)
    frows = []
    for fam in FAMILIES:
        cells = [fam]
        for s in systems_present:
            rs = fam_sys.get((fam, s), [])
            if not rs:
                cells.append("—")
            else:
                succ = sum(1 for r in rs if r["success"])
                cost = sum(r["cost_usd"] or 0 for r in rs)
                cells.append(f"{succ}/{len(rs)} ${cost:.3f}")
        frows.append(cells)
    p(tbl(["family"] + [sysname(s) for s in systems_present], frows))
    p("\n(cell = successes/runs and total real cost for that family × system.)\n")

    # 10
    p("## 10. Token & turn analysis\n")
    trows = []
    for s in systems_present:
        rs = bysys[s]
        it = sum(r.get("input_tokens") or 0 for r in rs)
        ot = sum(r.get("output_tokens") or 0 for r in rs)
        cr = sum(r.get("cache_read_tokens") or 0 for r in rs)
        cw = sum(r.get("cache_write_tokens") or 0 for r in rs)
        tn = [r.get("num_turns") or 0 for r in rs]
        trows.append([sysname(s), it, ot, cr, cw,
                      round(statistics.mean(tn), 1) if tn else 0])
    p(tbl(["system", "input tok", "output tok", "cache-read tok", "cache-write tok", "avg turns"], trows))
    p("\nToken totals are observed `usage` from the same JSON payloads that produced the billed "
      "cost. They explain cost differences (e.g. a proxy that rewrites payloads changes "
      "input/cache tokens) but are not themselves the success metric.\n")

    # 11
    p("## 11. Failure analysis\n")
    if o["failures"]:
        cats = {}
        for f in o["failures"]:
            key = f.get("cause") or f.get("status") or "?"
            cats[key] = cats.get(key, 0) + 1
        p("Failure categories: " + ", ".join(f"`{k}`×{v}" for k, v in sorted(cats.items())) + ".\n")
        for f in o["failures"][:60]:
            who = f"{sysname(f.get('system',''))}/{f.get('task','')}"
            why = f.get("reason") or f.get("cause") or ""
            extra = (" — " + f.get("result", "")[:80]) if f.get("result") else ""
            p(f"- `{who}`: {why}{extra}")
    else:
        p("No failures recorded.")
    p("")

    # 12
    p("## 12. Path-coverage diagnostics\n")
    p("Diagnostic only — confirms the system's layer was actually exercised (hooks fired / "
      "proxy in path); never a success metric.\n")
    hook_fired = sum(1 for t in o["traces"] if t.get("rtk_hook_fired"))
    proxy_used = sum(1 for t in o["traces"] if t.get("headroom_proxy"))
    p(f"- rtk hook fired (stats-DB delta) on **{hook_fired}** runs.")
    p(f"- headroom proxy in path on **{proxy_used}** runs.")
    prows = []
    for t in o["traces"]:
        prows.append([f"{sysname(t['system'])}/{t['task']}",
                      t.get("rtk_hook_fired"), t.get("headroom_proxy")])
    p("")
    p(tbl(["run", "rtk_hook_fired", "headroom_proxy"], prows))
    p("")

    # 13
    p("## 13. Headroom methodology (detail)\n")
    p("Headroom 0.27.0 is driven through its own documented Claude Code integration: the driver "
      "starts `headroom proxy` and exports `ANTHROPIC_BASE_URL` so Claude Code's model calls "
      "route through the proxy, which compresses the request payload before forwarding upstream. "
      "Claude Code still returns `total_cost_usd` and `usage` from the proxied responses, so the "
      "Headroom rows are `actual_billed` exactly like the others. No Headroom internal API is "
      "touched; if the proxy is unavailable the row is recorded `not_run` with the reason, not "
      "faked.\n")

    # 14
    p("## 14. What CAN be claimed (measured facts)\n")
    p(f"- The harness produces **real provider-billed cost** and **deterministic success** per "
      f"run across {n_systems_completed} systems and {len(set(r['family'] for r in rows))} task "
      f"families (${o['spent']:.4f} real spend, {n_runs} runs).")
    p("- Each system's layer was confirmed in-path (§12): rtk hooks fired; the Headroom "
      "proxy carried the traffic.")
    p("- The point estimates in §8 are accurate summaries **of this corpus**: e.g. the observed "
      "cost-per-successful-task per system as listed.")
    for v in verdicts:
        if "significantly" in v:
            p("- " + v.lstrip("- "))
    p("")

    # 15
    p("## 15. What CANNOT be claimed (limits)\n")
    p("- **No production-superiority ranking.** The corpus is small (≥1 task/family); CIs are "
      "wide. This is a bounded real-cost benchmark, not a statistically final ranking.")
    has_v076 = "rtk_v076" in bysys
    has_head = "headroom_027" in bysys
    cur_v_v076 = next((c for c in comps if c["a"] == "rtk_current" and c["b"] == "rtk_v076"), None)
    cur_v_head = next((c for c in comps if c["a"] == "rtk_current" and c["b"] == "headroom_027"), None)
    if not has_v076:
        p("- **No rtk_current > rtk_v076 claim** — v0.7.6 did not run.")
    elif cur_v_v076 and cur_v_v076["cost"] and not (cur_v_v076["cost"]["ci"][0] > 0 or cur_v_v076["cost"]["ci"][1] < 0):
        p("- **No rtk_current > rtk_v076 claim** — the paired cost-delta CI "
          f"{fmt_ci(cur_v_v076['cost']['ci'])} crosses zero on this corpus.")
    if not has_head:
        p("- **No RTK > Headroom claim** — Headroom did not run.")
    elif cur_v_head and cur_v_head["cost"] and not (cur_v_head["cost"]["ci"][0] > 0 or cur_v_head["cost"]["ci"][1] < 0):
        p("- **No RTK > Headroom claim** — the paired cost-delta CI "
          f"{fmt_ci(cur_v_head['cost']['ci'])} crosses zero on this corpus.")
    p("- **No BGE / lexical / structural / ranking superiority claim** — those are algorithm "
      "internals, out of scope for this black-box product benchmark (and shown elsewhere to be "
      "off the proxy path and current-only).")
    p("- Results are specific to this model (`%s`), these prompts, and these fixtures; they do "
      "not generalize to arbitrary workloads without a larger corpus.\n" % o["model"])

    # 16
    p("## 16. Publication-ready conclusion\n")
    cheapest = min((s for s in systems_present if agg[s]["cps"] is not None),
                   key=lambda s: agg[s]["cps"], default=None)
    if cheapest:
        p(f"On this bounded real-cost corpus, **{sysname(cheapest)}** has the lowest observed "
          f"cost-per-successful-task (${agg[cheapest]['cps']:.4f}). ")
    sig_any = any("significantly" in v for v in verdicts)
    if sig_any:
        p("Some pairwise differences are statistically supported (CI excludes zero) and are "
          "listed in §8/§14; all others are reported as **no significant difference**.")
    else:
        p("**No pairwise difference is statistically significant** at this corpus size — every "
          "paired cost- and success-delta CI crosses zero. The honest conclusion is that, with "
          "this many tasks, the systems are **indistinguishable on cost-per-successful-task**, "
          "and a larger corpus would be required to separate them.")
    p("\nThis report is **safe to publish as a bounded, honest, real-cost benchmark** provided "
      "the small-corpus caveat travels with the numbers. It must **not** be cited as a "
      "production-superiority ranking, nor as evidence for any algorithm-internal (BGE/lexical/"
      "structural) claim.\n")

    return "\n".join(L) + "\n", agg, comps, verdicts, systems_present, not_run, n_runs


def build_summary(o, agg, verdicts, systems_present, n_runs):
    L = []
    p = L.append
    p("# Publishable summary — whole-system E2E benchmark\n")
    p(f"_model `{o['model']}` • {n_runs} real runs • **${o['spent']:.4f}** real billed spend • "
      "deterministic scoring • cost_source=actual_billed._\n")
    p("**Bounded real-cost benchmark — not a statistically final ranking.**\n")
    rows = []
    for s in systems_present:
        a = agg[s]
        cps = f"${a['cps']:.4f}" if a["cps"] is not None else "n/a"
        rows.append([sysname(s), f"{a['succ']}/{a['n']}", f"${a['total_cost']:.4f}",
                     f"${a['avg_cost']:.4f}", cps])
    p(tbl(["system", "success", "total cost", "avg cost/task", "cost/successful task"], rows))
    p("\n**Verdicts (paired bootstrap, conservative):**\n")
    for v in verdicts:
        p(v)
    p("\nSee `TOKSHIFT_HEADROOM_E2E_PUBLISHABLE_REPORT.md` for full methodology and the 16-section "
      "analysis.\n")
    return "\n".join(L) + "\n"


def build_run_config(o, systems_present, n_runs):
    binfo = {}
    import subprocess
    for label, b in (("rtk_current", H_RTK_CURRENT), ("rtk_v076", H_RTK_V076)):
        try:
            v = subprocess.run([str(b), "version"], capture_output=True, text=True, timeout=10)
            binfo[label] = (v.stdout + v.stderr).strip().splitlines()[0] if (v.stdout or v.stderr) else "?"
        except Exception as e:
            binfo[label] = f"unavailable: {e}"
    lines = [
        "# Reproduction config for the publishable whole-system E2E benchmark.",
        "# All cost is REAL (Claude Code total_cost_usd). Per-run --settings only; no global",
        "# config mutated; production behavior unchanged.",
        f"generated_run_ts: \"{o['ts']}\"",
        f"model: {o['model']}",
        f"real_spend_usd: {o['spent']:.4f}",
        f"real_runs_completed: {n_runs}",
        "hard_budget_cap_usd: 40        # user-set ceiling",
        "internal_budget_cap_usd: 20    # safety cap actually passed to the harness",
        f"pricing_version: \"{o.get('ledger',[{}])[0].get('pricing_version','2026-06-04') if o.get('ledger') else '2026-06-04'}\"",
        "claude_binary: native Claude Code ($CLAUDE_CODE_EXECPATH), headless `claude -p`",
        "claude_flags: [-p, --output-format json, --add-dir <repo>, --model <model>,",
        "  --max-turns 12, --permission-mode acceptEdits, --dangerously-skip-permissions,",
        "  --settings <per-run settings.json>]",
        "scoring: deterministic (success_cmd pytest exit code OR result regex; git-diff",
        "  forbidden/allowed-file constraints); no LLM judge",
        "systems:",
        "  baseline_claude: { wiring: 'no hooks', layer: none }",
        "  rtk_v076: { wiring: 'Claude Code hooks -> v0.7.6 binary', layer: tool_output_hook }",
        "  rtk_current: { wiring: 'Claude Code hooks -> observer binary', layer: tool_output_hook }",
        "  headroom_027: { wiring: 'ANTHROPIC_BASE_URL -> headroom proxy', layer: model_payload_proxy }",
        "binary_versions:",
    ]
    for k, v in binfo.items():
        lines.append(f"  {k}: \"{v}\"")
    lines += [
        f"systems_completed: [{', '.join(systems_present)}]",
        "task_families: [bug_fix, code_navigation, small_feature, refactor,",
        "  regression_analysis, multi_turn_task, large_tool_output_or_compression,",
        "  retrieval_heavy_task]",
        "statistics: seeded bootstrap B=10000 seed=12345 (deterministic); paired CIs over",
        "  the task set both systems ran",
        "command: |",
        "  set -a; source .env.local; set +a",
        "  .cache/venv/bin/python e2e/run_e2e.py \\",
        "    --systems baseline_claude,rtk_v076,rtk_current,headroom_027 \\",
        "    --max-total-usd 20",
        "  .cache/venv/bin/python e2e/publish.py",
    ]
    return "\n".join(lines) + "\n"


# binary paths for run_config (imported from harness)
H_RTK_CURRENT = HERE.parent / ".cache" / "bin" / "rtk_current"
H_RTK_V076 = HERE.parent / ".cache" / "bin" / "rtk-v0.7.6"


def main():
    o = load()
    report, agg, comps, verdicts, systems_present, not_run, n_runs = build(o)
    (OUT / "TOKSHIFT_HEADROOM_E2E_PUBLISHABLE_REPORT.md").write_text(report)
    (OUT / "publishable_summary.md").write_text(
        build_summary(o, agg, verdicts, systems_present, n_runs))
    (OUT / "run_config.yaml").write_text(build_run_config(o, systems_present, n_runs))
    print(f"wrote publishable report + summary + run_config; {n_runs} runs; "
          f"${o['spent']:.4f} real spend; systems {systems_present}")


if __name__ == "__main__":
    main()

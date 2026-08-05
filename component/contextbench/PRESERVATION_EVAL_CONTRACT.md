# ContextBench Preservation / Oracle-Equivalence Evaluation — results index

This directory holds all **ContextBench-like preservation/equivalence** evaluation results.
Read the contract first: [`docs/contextbench_preservation_eval_readme.md`](../../docs/contextbench_preservation_eval_readme.md).

## What this evaluation is (and is NOT)

- **IS:** a check that for `contextbench_like_high_recall` tasks, RTK **detects the family and preserves evidence** (aggressive compression off, `search_group` unlimited/no-cap), so the model sees ~the same task-critical evidence as raw/no-RTK. Success = **equivalence to raw/oracle at recall ≥ 85%**, savings may be **zero**.
- **IS NOT:** a token-savings benchmark. Do **not** report "RTK savings" as the success metric here. Do **not** run normal aggressive compression as the primary arm. `ContextBench is a danger detector, not a compression target.`

## Arms

1. `raw_no_rtk`
2. `rtk_preserve_search_group_unlimited` (family=`contextbench_like_high_recall`; aggressive compression off; `search_group` unlimited; no BGE/union/Caveman)
3. (optional) `oracle` — harness/solvability check only

## Per-run report naming

`contextbench_preservation_eval_<YYYY-MM-DD>.md` — must include: run command · branch/commit · model · rows · arms · `search_group` cap setting · gold-survival/recall · task_success (if E2E) · raw-vs-preserve output comparison · failure attribution · final verdict.

## Runs

| date | rows | arms | search_group cap | gold-survival | task_success | verdict |
|---|---|---|---|---|---|---|
| _(none yet — preservation policy under design on `rtk_lm_contextbench_preservation_policy`; first run pending)_ | | | | | | |

## Context — why this directory exists

Earlier E2E runs (C3 / D3 / E / G2) measured *aggressive* rtk on ContextBench-Go and found apply/solve regressions vs raw. That is the **correct danger-detector signal** ("compression is unsafe for this family"), captured in `outputs/grounded_g2_report_2026-06-09.md` and `outputs/benchmark_sweep_2026-06-07.md` — **not** a product verdict. The product behavior for this family is **preservation**, which this evaluation measures.

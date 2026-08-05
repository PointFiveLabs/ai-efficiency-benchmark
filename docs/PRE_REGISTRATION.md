# PRE-REGISTRATION — benchmark_validation_campaign_20260707

Frozen BEFORE any characterization/holdout spend. Amendments after the first
characterization run are prohibited except documented fixture/infrastructure
defects (logged in FAILURE_AUDIT.md).

## Purpose (primary)

Validate the benchmark suite and measurement methodology — reliability,
repeatability, internal consistency, and explanatory power across task family,
difficulty, model, effort, session length, and output size. System comparison
is the instrument, not the product. No universal-winner claim is sought.

## Arms (exact; full provenance in ARM_PROVENANCE.md)

1. `baseline_claude_code` — Claude Code 2.1.201 (official extension binary), no layers.
2. `rtk_v0.7.6` — release tag v0.7.6, built from its own worktree
   (bin/rtk_v076, sha256 b74f754e…). No gate env vars. Label is exact: no patches.
3. `observer_rtk_full_9gate_f1d7d32` — development build
   f1d7d32 (bin/rtk_gates_phase1_guarded, sha256 d31be0de…), ALL gate flags on
   (query propagation, retrieval routing, query-aware ranking, lexical +
   embedding legs via BGE ONNX sidecar, task-family router + preserve,
   structural retrieval [ast-grep], focus cache, gate trace) + safety router
   default-enforce + pipe/redirect guard (in f1d7d32). The compiled-in
   observer-lineage components are the task-family/activity classifiers; the
   standalone Python Observer daemon is NOT part of this build (documented).
4. `headroom_v0.27.0` — verified installed version 0.27.0 (NOT v0.2.7);
   API-boundary proxy via ANTHROPIC_BASE_URL. No hooks.

## Frozen matrix

Blocks = task × model × effort × repetition; all 4 arms per block, identical
fresh workdir per arm, arm order randomized per block (seed 20260707+block).

- Calibration (6 tasks): haiku/high ×1 rep; + effort-support probe per model;
  + 1 sonnet & 1 opus sanity block. Budget ≤ $60.
- Characterization (27 tasks):
  C1 haiku × {low, high} × 2 reps            (432 runs)
  C2 sonnet × high × 2 reps                  (216 runs)
  C3 effort slice (8 tasks*) haiku × {medium, xhigh, max} × 1 rep (96 runs)
  C4 effort slice sonnet × low × 1 rep       (32 runs)
  Budget ≤ $570.
  *effort slice: lex_cobra_setargs, sem_click_ansi, log_prod_hard,
   dbg_local_window, dbg_multi_orders, long_click_audit, review_security,
   neg_tiny_ls (spans families & difficulties).
- Stress slice: opus-4-8 × high × 1 rep on 6 tasks (log_prod_hard,
  long_synth_incident, dbg_multi_batch, arch_click_cmdname, ref_migrate_retry,
  neg_sum_numbers). Budget ≤ $90.
- Holdout (12 tasks): {haiku, sonnet} × high × 3 reps (288 runs). Budget ≤ $230.
  NOT analyzed until characterization conclusions + analysis scripts frozen
  (enforced via CAMPAIGN_STATE.md phase gates).
- Reserve ≤ $50. HARD CAP $1,000 total; ledger = actual billed only.

## Primary metrics (preregistered)

P1 success rate; P2 cost per attempted task; P3 cost per successful task;
P4 paired cost delta conditional on both arms succeeding (clustered bootstrap
by task, 10k resamples, 95% CI); P5 repetition agreement (same-block success
agreement + cost CV); P6 system-ordering stability across model/effort.

## Secondary/exploratory

Token decomposition (cache-read/creation/uncached/output), per-tool-call
compression + repeated-retrieval, phase-level cost shares (frozen taxonomy in
analysis/phase_classify.py), context-growth landmarks, activation-conditioned
effects, arm×{family, difficulty, model, effort, output-band, session-band,
retrieval-mode, tool-route} interactions with FDR (Benjamini–Hochberg, q=0.10),
subgroup-difference tests (not sig-in-one-group claims). Thinking tokens: NOT
exposed by the CLI → recorded unavailable; proxies (output tokens, turns) labeled.

## Decision rules

- A family is "reliable & sensitive" if repetition agreement ≥ 0.75 AND ≥1
  preregistered arm contrast has |Δ| > 10% of family mean cost with CI
  excluding 0 in characterization AND the direction reproduces in holdout.
- "Reliable but insensitive": agreement ≥ 0.75, all CIs cross 0, CI width
  < family mean cost (informative null).
- "Noisy/saturated/turn-starved/confounded/invalid": per BENCHMARK_MAP rubric
  (§20 of the protocol) with evidence.
- No tuning of any system during the campaign; improvement ideas → recorded
  as hypotheses only.

## Stop rules

Broken pairing, incomplete provenance, unreliable judges (audit disagreement
> 10%), unreconcilable billing, cross-arm contamination, credit exhaustion,
cap risk. On stop: report what ran, spend, and cause.

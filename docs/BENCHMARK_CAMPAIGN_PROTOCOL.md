# BENCHMARK_CAMPAIGN_PROTOCOL — benchmark_validation_campaign_20260707

Authoritative procedure. Companion frozen documents: PRE_REGISTRATION.md
(matrix, metrics, decision rules), ARM_PROVENANCE.md (artifacts),
FROZEN_TASK_MANIFEST.jsonl (45 tasks, all §6 fields).

## Reproduction pipeline
1. fixtures: `python3 fixtures/build_synth.py <synth_dir>` then
   `python3 tasks/tasks.py deliverables/FROZEN_TASK_MANIFEST.jsonl <synth_dir>`
   (also materializes the doc-impl fixture). Real repos: pinned SHAs in
   fixtures/repos/*.pinned_sha (trees vendored, .git stripped).
2. sidecar: `.venv python embed_sidecar.py 8876` (copied from stage2; BGE offline).
3. runs: `python3 runner.py --phase {calibration|C1|C2|C3|C4|stress|holdout}
   --spent-so-far <cum$> --phase-cap <cum-ceiling$>` — blocks = task×model×
   effort×rep; 4 arms per block, randomized order, identical fresh workdirs;
   ledger deliverables/COST_LEDGER.csv (billed only).
4. analysis: frozen scripts under analysis/ (extract_ledgers.py,
   phase_classify.py, stats.py) run only on raw artifacts in scratch runs dir +
   results.jsonl. Holdout rows are NOT read until CAMPAIGN_STATE gate flips.

## Phase gates (CAMPAIGN_STATE.md is the lock)
0 scaffolding → 1 suite → 2 freeze (this doc + prereg + manifest + runner) →
3 calibration (≤$60) → 3.5 defect-fix window (fixtures/judges only, logged) →
4 characterization C1..C4 (≤$570 cum ceiling per prereg) → 5 analysis freeze +
characterization reports → 6 stress + holdout runs (≤$90+$230) → 6.5 holdout
analysis → 7 verdicts. No system tuning at any point.

## Failure taxonomy
task_failure (wrong answer/tests fail/constraint violated), max_turns_exhausted,
timeout_wall, infra_failure (no_json, credit, judge_exception, sidecar/proxy
outage — excluded from success metrics, counted in FAILURE_AUDIT), not_run
(budget gate). is_error rows with billed cost are kept in cost ledgers.

## Data retention
Per run: out.json, gzipped full transcripts, gate_trace.jsonl, stats.db,
work.diff. Per campaign: headroom_proxy.log, sidecar log, ledgers, manifests.

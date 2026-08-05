# RUN_PROVENANCE

Every run row (results.jsonl) carries: run_id, block_id/idx, phase, arm,
task_id/family/difficulty/split, repo + pinned rev, model id (requested +
resolved via modelUsage), effort, rep, arm-order position, Claude Code version
(2.1.201), wall time, timestamp, billed cost + source, full token usage,
gate-trace counters, RTK stats.db aggregates. Per-run artifact dirs
(scratch bvc_runs/<phase>/<run_id>/): out.json (full CLI JSON), gzipped
transcripts (every run), gate_trace.jsonl, stats.db, work.diff.

Arm artifacts: ARM_PROVENANCE.md (sha256-pinned binaries; sidecar model+libs;
headroom version; env-var sets). Fixtures: fixtures/repos/*.pinned_sha +
seeded generators (build_synth.py seed 20260706+20260707). Manifest:
FROZEN_TASK_MANIFEST.jsonl (judge fixes logged in FAILURE_AUDIT.md with dates
and affected rows; rescored rows appended, never overwritten — full history
preserved in results.jsonl).

Isolation guarantees verified: per-run fake $HOME; env scrubbed of
^(CLAUDE|ANTHROPIC|RTK); per-arm settings via --setting-sources project
(user settings, which carry production RTK hooks, never load); workdirs
outside any repo (no CLAUDE.md walk-up); shared services (embedding sidecar,
headroom proxy) are stateless w.r.t. runs; model/tokenizer artifacts read from
caches with HF_HUB_OFFLINE=1 (no test can overwrite them — sidecar is
read-only over the cache). Billing: single API key; COST_LEDGER.csv monotonic
cumulative column reconciles with per-run sums.

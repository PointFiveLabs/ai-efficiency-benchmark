# ARM_PROVENANCE — frozen 2026-07-07T20:48:51Z

## Shared harness
- Claude Code: 2.1.201 (official VS Code extension native binary: ~/.vscode/extensions/anthropic.claude-code-2.1.201-linux-x64/resources/native-binary/claude)
- Invocation: claude -p <prompt> --output-format json --model <id> --effort <level> --max-turns <task> --permission-mode acceptEdits --settings <arm file> --setting-sources project --max-budget-usd 4.00
- Auth: ANTHROPIC_API_KEY (.env.local); cost = total_cost_usd (actual billed)
- Isolation: per-run fake $HOME, env scrubbed of ^(CLAUDE|ANTHROPIC|RTK), workdirs outside any repo, per-arm settings, permission allowlist (see runner.py ALLOW)
- Models: haiku=claude-haiku-4-5, sonnet=claude-sonnet-5, opus=claude-opus-4-8 (acceptance verified in calibration)

## Arm 1: baseline_claude_code — no layers, base settings only

## Arm 2: rtk_v0.7.6
- release tag v0.7.6, built from its own clean worktree; binary identified by sha256 below
- binary: b74f754e55b9ec7ff7f27567fdd5e46630efcdede94a0536344d24dd4fd1a5d5  rtk_v076
- version: rtk 0.7.6 (commit: unknown, built: unknown)
- env: none. Hooks: canonical installer wiring (install --agent claude-code), hook path pinned to this binary. NO patches on top of the tag.

## Arm 3: observer_rtk_full_9gate_f1d7d32
- internal development build, id f1d7d32: stdout-consumer guard on top of the Phase 1 gates
- binary: d31be0de108dc436d01d9b25b1b39aac5d45a811a7957d2776ca13e55e141cdc  rtk_gates_phase1_guarded
- gate env (all on): RTK_{GATE_TRACE,QUERY_PROPAGATION,RETRIEVAL_RANKING,QUERY_AWARE_RANKING,LEXICAL_RANKING,EMBEDDING_RANKING,TASK_FAMILY_ROUTER,TASK_FAMILY_PRESERVE,STRUCTURAL_RETRIEVAL,STATE_FOCUS_CACHE}=1, RTK_EMBEDDING_URL=http://127.0.0.1:8876/embed
- safety router: default enforce; pipe/redirect stdout-consumer guard compiled in (f1d7d32); fail-open embedding
- embedding sidecar: embed_sidecar.py (this campaign dir), fastembed/ONNX, model BAAI/bge-small-en-v1.5 (384-dim, local HF cache, HF_HUB_OFFLINE=1)
- model artifact hash: 
- fastembed cache: /tmp/fastembed_cache/models--qdrant--bge-small-en-v1.5-onnx-q/snapshots/52398278842ec682c6f32300af41344b1c0b0bb2/model_optimized.onnx
- onnxruntime: 1.25.1; fastembed: 
- ast-grep: ast-grep 0.43.0 (on PATH)
- NOTE: compiled-in observer-lineage components = task-family/activity classifiers + ranking gates. The standalone Python Observer daemon (observer/ repo) is NOT part of this build; the classifier-intent branch (intent daemon) is a different, unvalidated lineage and is NOT in this arm.
- thresholds/weights: as compiled at f1d7d32 (no runtime overrides beyond the env flags above)

## Arm 4: headroom_v0.27.0
- verified: headroom, version 0.27.0
- package: pip name: headroom (see venv)
- integration: ANTHROPIC_BASE_URL -> local proxy (headroom proxy --port 8799), HEADROOM_TELEMETRY=off, no hooks, no local modifications; activation log: headroom_proxy.log
- NOTE: user-referenced 'v0.2.7' does not match the installed artifact; verified version is 0.27.0.

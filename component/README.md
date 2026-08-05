# Component benchmarks

The end-to-end campaign (repo root) answers the money question. These
component benchmarks answer a narrower one first: **does a compression or
retrieval layer preserve the evidence it is supposed to preserve?** They
are cheap screens — they catch safety failures before any paid end-to-end
run, but they do not predict billed cost or task success.

| Folder | Benchmark | What it measures | Dataset provenance |
|---|---|---|---|
| `contextbench/` | ContextBench sweeps + policy study | gold-span token survival under compression | external Hugging Face dataset (revision hash not recorded; retained row identifiers: 445, 4, 138, 210, 135, 324, 307, 492, 454, 198) — not redistributed here |
| `locoeval/` | LoCoEval preservation study (50 rows) | reference-answer survival in long conversations | external anonymized artifact (`anonymous.4open.science/r/LoCoEval`); its fetched data files are not redistributed |
| `intercode_proxy/` | InterCode-style proxy (12 MBPP tasks × pass/bug) | traceback / marker recall ≥95% under compression | built on MBPP (public dataset); traces included |
| `structural_retrieval/` | Go structural retrieval (8 tasks / 38 queries) | test-grounded definition-site retrieval quality | queries + gold defined against the pinned `gin`/`cobra` snapshots |
| `caveman/` | Caveman prose-compressor fixtures (7 synthetic) | critical-marker drops | synthetic, authored for the study |
| `grounding_pilot/` | Single-shot grounding program (per-task results) | patch apply / resolve on SWE-bench-derived Go rows | row results only; trajectory traces withheld (third-party repository content) |
| `e2e_comparison/` | Early comprehensive E2E pilot | 21 tasks × 4 systems, pytest-judged | synthetic fixture set authored for the study — fully included (fixtures, diffs, harness, cost ledger) |

## Why component screens exist at all

Two of the study's most important findings were caught here, not in the
end-to-end campaign:

- the shell-pipeline corruption class (ranked output fed into a program
  that expected raw bytes) surfaced in the InterCode proxy;
- traceback truncation was caught by marker-recall screens and fixed with
  a preservation-first rule (`intercode_proxy/preservation_fix_results.jsonl`
  holds the before/after rows).

Component metrics are necessary screens, not sufficient evidence: a layer
must pass them, but passing them says nothing about the provider bill.
That is what the campaign at the repo root measures.

## What is deliberately not here

- ContextBench sweep run directories and embedding caches (~4.9 GB of
  per-row artifacts and model caches) — regenerable, not data.
- LoCoEval's fetched conversation files — third-party content;
  re-fetch from the upstream artifact.
- Grounding-pilot trajectory traces — they embed third-party repository
  code, consistent with the transcript policy at the repo root.
- Result narratives and verdict documents — this repo ships data and
  scripts only.

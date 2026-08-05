# PRE_REGISTRATION_EXPANSION — frozen before any expansion characterization run

Cap: +$300 (hard). Purpose: answer the six underpowered questions from
STATISTICAL_POWER_AND_EXPANSION_PLAN §11 (v076 strong-model advantage; 9gate
model-tier interaction; retrieval-heavy/large-output interaction; effort
effects; semantic-vs-lexical; real-repo generalization). Closed findings
(headroom, pipe bug, reliability, 9gate safety) receive NO new targeted runs.

Suite: FROZEN_TASK_MANIFEST_EXPANSION.jsonl — 65 individually-authored tasks
(anchors verified; scout transcripts retained), repos: flask 14 / gin 12 /
express 12 / synth 10 (mechanism probes only) / click 6 / requests 6 /
cobra 5; max repo share 21.5%. pipe_eligible stratum labeled on ALL 110 tasks
(old manifest annotated additively; ref_ledger_key marked defective).

Matrix (blocks = task×model×effort×rep; 4 arms/block, randomized order):
  e_cal:      8 tasks × haiku/high ×1                     (32 runs)
  e_char_c1:  49 × haiku × {low,high} × 2                 (784)
  e_char_c2:  49 × sonnet × high × 2                      (392)
  e_char_c3:  16 effort-slice × (haiku×{med,xhigh,max} + sonnet×low) ×1 (256)
  e_char_opus: 25∩char opus_set × opus/high ×1 + slice × opus/low ×1  (~112)
  e_holdout:  16 × {haiku,sonnet} × high × 2 + opus_set∩holdout × opus ×1 (~288)
Reps = 2 (ICC-justified); rep 3 only per documented exception. Estimated
$180–260; stop-before-cap if primary questions reach MDE ≤ ~5–7%.

Primary preregistered analyses (stats2.py, frozen): task-clustered AND
repo-clustered CIs; LORO; direct interaction-difference bootstraps for
arm×{model, effort, output-band, retrieval-mode, session-band}; v0.7.6
pipe-eligible vs pipe-safe strata reported separately (corrupted-output runs
can NEVER count as efficiency wins — success gate applies first). New holdout
analyzed only after expansion characterization conclusions are written.
No product tuning. Classification rubric: established / holdout-confirmed /
composition-dependent / directionally suggestive / exploratory / not supported.

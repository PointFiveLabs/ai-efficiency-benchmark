# TASK_DIFFICULTY_ANALYSIS

Pre-assigned vs empirical (baseline arm): easy sr 1.00/2.9 turns/$0.036 →
medium .955/4.3/$0.048 → hard .841/11.5/$0.119 — monotonic, labels valid.
**very_hard miscalibrated**: sr .909, 8.7 turns, $0.072 (easier than hard).
Cause: 2 of 4 very_hard tasks (long_click_audit, long_synth_incident) are
read-only chains that models handle above expectation; dbg_multi_batch and
log_prod_hard behave as intended. Action: labels kept frozen; flagged for the
next suite revision (split "long" from "hard").

Arm × difficulty (cost/success, all models pooled; tables_characterization.json):
- easy/medium: arms within noise except headroom (+40–60%).
- hard: largest spreads — 9gate wins hard on haiku (count/refactor mechanics)
  and loses hard on sonnet (architecture/long-session over-exploration).
- Difficulty does NOT change the model-gradient conclusion; it amplifies it.

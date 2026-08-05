# RTK_V076_ANALYSIS (rtk_v0.7.6, tag 985e04e)

- Best arm on sonnet & opus by cost/success ($0.1095/$0.1643); ~neutral on
  haiku (−3% cost vs baseline, −2.3pt success). Mechanism: NOT compression
  (−0.9% tool tokens on haiku; rules rarely match) but slightly fewer turns —
  a light-touch layer that doesn't perturb strong models.
- **Production defect found (headline)**: deterministic pipe corruption —
  `git ls-files | wc -l` → 126 (compressed line count) instead of 759, 100%
  reproducible across models/efforts (shell_workflow 0/12 in characterization
  + 0/2 calibration... 6/6 failures). v0.7.6 wraps git commands whose stdout
  feeds a pipe; the f1d7d32 stdout-consumer guard class covers only the
  retrieval-ranking route; v0.7.6's own rule set predates the guard entirely.
  Product hypothesis (NOT implemented in-campaign): backport the guard to all
  rewrite decisions, not only gate routes.
- Its higher repeated-search rate (36%) on count tasks it failed shows the
  cost of lossy compression without query awareness: information dropped →
  agent re-greps → savings partially refunded.

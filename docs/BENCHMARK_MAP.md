# BENCHMARK_MAP — what each family measures, and whether it works

Classification rubric per PRE_REGISTRATION (reliability = repetition agreement;
sensitivity = ≥1 preregistered contrast with CI excluding 0 OR reproducible
arm disagreement; validity = intended mechanism observed in traces).
n(tasks/family) is small (1–3) — classifications are per-family evidence
statements, to be confirmed on holdout where marked.

| family | intended mechanism | verdict | evidence |
|---|---|---|---|
| lexical_search | bulk grep comprehension & count fidelity | **reliable & sensitive** | count task splits arms deterministically (9gate/base pass; v076/headroom fail); reps agree |
| semantic_search | paraphrase→code mapping | **reliable but insensitive** | 100% success all arms after turn-budget fix; cost spread small; embedding leg never decisive |
| symbol_location | native-tool floor | **reliable, negative control** | all arms 100%, cost within noise — behaves as designed |
| architecture | multi-file comprehension | **conditionally useful** | discriminated after judge fix (real wrong answers remain); ground-truth ambiguity risk documented |
| dependency_tracing | reverse-dep enumeration | reliable & sensitive (haiku) | count-fidelity variant discriminates |
| root_cause_log | large-log triage + correlation | **reliable & sensitive** | 1MB correlated case produces real failures on all arms; compression arms not harmed — preservation holds |
| localized_debug / multi_file_debug | traceback→fix | reliable but insensitive | all arms ~100%; tests dominate; compression irrelevant at these sizes |
| feature_impl / performance | reasoning-bound controls | reliable, negative control | equal success; 9gate/headroom cost overhead visible on performance |
| refactor / migration | repo-wide edit enumeration | conditionally useful | discriminative at low effort (turn starvation interacts); high variance |
| test_repair / config_dependency / doc_grounded_impl | truth-source discrimination | reliable but insensitive | ~100% all arms |
| code_review | diff comprehension w/ exact bytes | reliable but insensitive (headroom weakest .75) |
| security_analysis | semantic vuln sweep | **conditionally useful** | genuinely hard (sr .5–.7 everywhere); judge needed care; discriminates headroom↓ |
| structured_data | pipeline vs native aggregation | reliable & sensitive to guards | pipe guard correctness measured directly; all RTK arms pass |
| shell_pipeline / shell_workflow | byte-fidelity through pipes | **reliable & MAXIMALLY sensitive** | found the v0.7.6 production pipe bug (0% deterministic failure); artifact byte-compare judge |
| exact_preservation | byte-exact reproduction | reliable but insensitive (all pass) — keeps arms honest |
| negative_control | overhead floor | **reliable & sensitive to overhead** | headroom +60% cost on nothing-to-optimize tasks; RTK arms ≈ baseline |
| long_session | compounding + over-exploration | **reliable & sensitive** | reproduces the model-gradient; the sonnet/opus 9gate cost lives here |
| regression_investigation | diagnosis-only quality | conditionally useful | small n; discriminated headroom (.5) |

Saturated/too-easy: symbol_location, tiny controls (by design — kept as floors).
Turn-starved: none post-calibration-fix (ref_migrate_retry at haiku/low remains
borderline: 3 max-turns exhaustions across arms — labeled, kept: it measures
turn-budget pressure honestly). Invalid: none after the three judge fixes.
Confounded: architecture (ground-truth ambiguity now mitigated); noted.

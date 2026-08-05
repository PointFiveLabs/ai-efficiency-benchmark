# Retrieval-quality matrix — 7 policies × 3 benchmark families

_2026-05-31. Retrieval quality ONLY — no task success, no agent loop, no API key, no SWE execution. BGE = local `BAAI/bge-small-en-v1.5` sidecar (fastembed, brought up offline on :8765 for this run)._

## Important structural caveat (why this isn't a dense 7×3 grid)

The seven policies are **not all defined on every family** — they operate at different layers:

- `rg` / `ast_grep` / `hybrid` / `classifier_routed` are **live-repo search** → only meaningful on the **AST/structural** family. ContextBench and InterCode hand the ranker *pre-extracted candidate text* (a `cat`/`grep` dump, a pytest stdout); there is no repo to ast-grep, so these four are **N/A** there.
- `BGE-only` / `lexical` / `union` are **candidate rankers** → meaningful on ContextBench and InterCode. On the structural family, "BGE" only exists as a **rerank stage over rg/ast-grep candidates** (added as bench-only code this session; reuses `embedder.Service` + the structural port — no production change).
- `ast_grep+BGE` / `rg+BGE` therefore only exist on the structural family (rerank of structural candidates).

Cells marked **N/A** below say so directly with the reason. Nothing is fabricated.

---

## Family 1 — AST / structural retrieval (FRESH this run; real BGE)

Source: `outputs/ast_retrieval/go_structural_bge_matrix.md` — `internal/retrieval/structural` over offline Python/Go/TS fixtures, def + call queries, top-K=3. Per-policy mean across all lang×query:

| policy | recall | precision | recall@3 | savings% | fallback | backend |
|---|---:|---:|---:|---:|---:|---|
| **rg** | 0.50 | 0.17 | 0.50 | 37.6 | 0% | rg |
| **ast_grep** | **1.00** | **0.67** | **1.00** | **81.7** | 0% | ast_grep |
| **hybrid** | **1.00** | **0.67** | **1.00** | **81.7** | 0% | ast_grep (no fallback needed) |
| **classifier_routed** | **1.00** | **0.67** | **1.00** | **81.7** | 0% | ast_grep |
| rg+bge | 1.00 | 0.33 | 1.00 | 49.7 | 0% | rg→BGE rerank |
| **ast_grep+bge** | **1.00** | **0.67** | **1.00** | **81.7** | 0% | ast_grep→BGE rerank |
| bge_only (rg-pool) | 1.00 | 0.33 | 1.00 | 49.7 | 0% | BGE over rg pool |

Read-outs:
- **rg alone is the floor** — recall 0.50 (on call queries the gold call-site isn't in rg's top-K by file order), precision 0.17, savings 37.6%.
- **BGE rerank *rescues* rg** (recall 0.50→1.00) but can't fix rg's precision (still 0.33) — rg+bge and bge_only sit mid-table.
- **ast_grep+bge is byte-for-byte identical to ast_grep** (recall 1.0, prec 0.67, savings 81.7). BGE has nothing to improve once candidates are already structural — it only adds an embed round-trip of latency.
- **classifier_routed == hybrid == ast_grep** here (every fixture query is structural → routed to hybrid). Matches the best fixed policy; no gain, no regression (no literal queries in the fixtures to exercise the rg lane).

**Family-1 winner: `ast_grep` / `hybrid` (BGE redundant).**

## Family 2 — ContextBench (candidate ranking; real BGE, committed run)

Source: `outputs/contextbench/matrix-limit10-seed42/matrix.md` (n=10, seed=42, BGE-small, 0 fallbacks). `rg`/`ast_grep`/`hybrid`/`classifier` = **N/A** (pre-extracted `cat` candidates, no live repo). Gold-token metrics:

| policy | recall% | precision% | savings% | latency | backend |
|---|---:|---:|---:|---|---|
| raw (no retrieval) | 100.0 | 81.2 | 0.0 | — | none |
| **lexical** (≈ token-overlap, rg-flavored) | 42.4 | 74.6 | 56.9 | 875µs | lexical |
| **BGE-only** (embedding) | 59.1 | 82.0 | 42.6 | 3.6s | BGE |
| **union** (lexical + BGE) | **69.2** | 80.4 | 31.8 | 3.6s | both |
| rg / ast_grep / hybrid / classifier | **N/A** | | | | no repo to search |
| ast_grep+bge / rg+bge | **N/A** | | | | no repo to search |

Read-outs: **BGE-only (59.1) > lexical (42.4)** on recall; **union (lexical+BGE) 69.2 is the best non-raw**; all trade recall for savings vs raw. BGE costs ~3.6s/row vs 875µs for lexical.

**Family-2 winner: `union` (lexical+BGE)** for recall-at-savings (BGE alone beats lexical alone).

## Family 3 — InterCode observation (tool-output; real BGE, committed run)

Source: `outputs/intercode_proxy/ic_python_summary.md` (rich pytest tracebacks, n=12). Metric = load-bearing **marker-recall**. `rg`/`ast_grep`/`hybrid` = **N/A** (tool stdout, no repo).

| policy | marker-recall% | savings% |
|---|---:|---:|
| **rtk_only** (deterministic, no retrieval) | **99.2** | 15.3 |
| BGE-only (embedding) | 32.0 | 46.4 |
| union (lexical+BGE) | 37.7 | 43.2 |
| lexical | 9.4 | 79.0 |
| rg / ast_grep / hybrid / classifier / *+bge | **N/A** | — |

Read-outs: **retrieval is actively harmful here** — lexical/BGE/union shred the markers (9–38% recall). Only deterministic compression preserves them (99.2%).

**Family-3 winner: deterministic `rtk_only` (no retrieval / no BGE).**

---

## Per-benchmark winner

| benchmark | winner | runner-up | note |
|---|---|---|---|
| AST/structural | **ast_grep / hybrid** | classifier_routed (tie) | BGE rerank adds 0 recall/precision, only latency |
| ContextBench (candidate rank) | **union (lexical+BGE)** | BGE-only | BGE-only > lexical; rg/ast_grep N/A |
| InterCode (tool output) | **deterministic rtk_only** | — | retrieval/BGE harmful |

## Global winner

**There is no single global winner — the best policy *inverts* by family:** structural-search wants `ast_grep/hybrid`; pre-extracted candidate ranking wants `union/BGE`; tool output wants `deterministic, no retrieval`. A policy that wins one family loses another (e.g. `union` is best on ContextBench but near-worst on InterCode; `ast_grep` is best on structural but undefined elsewhere).

## Primary question — does ast_grep+BGE beat rg / ast_grep / BGE?

| comparison | verdict | evidence (structural family) |
|---|---|---|
| ast_grep+BGE vs **rg** | **YES** | recall 1.00 vs 0.50; savings 81.7 vs 37.6; prec 0.67 vs 0.17 |
| ast_grep+BGE vs **BGE-only** | **YES** | prec 0.67 vs 0.33; savings 81.7 vs 49.7 (equal recall 1.00) |
| ast_grep+BGE vs **ast_grep alone** | **NO — identical** | recall 1.00, prec 0.67, savings 81.7 for both; BGE adds only latency |

**Answer: ast_grep+BGE beats rg and BGE-only, but does NOT beat ast_grep alone — the BGE rerank is redundant on an already-structural candidate set.** The value of BGE is narrow: it *rescues* a noisy rg candidate set (rg 0.50→1.00 recall), but rg+BGE still trails ast_grep on precision/savings. So adding BGE on top of ast-grep is not worth the cost.

## Secondary question — does classifier routing beat any single fixed policy?

- **Within the structural family: no improvement shown** — `classifier_routed == hybrid == ast_grep` because every fixture query is structural (all route to hybrid). It *matches* the best fixed policy and never regresses; it would only pull ahead on a mixed set containing literal/log queries (which route to rg and avoid ast-grep zero-matches) — not exercised by these fixtures.
- **Across families: YES, decisively** — since the winner inverts by family and **no single fixed policy clears all three**, a workload-family router (structural-query→`ast_grep/hybrid`, candidate-ranking→`union`, tool-output→`deterministic`) beats every fixed policy. This is the *coarse, command-determined* routing established earlier (static rule wiring already captures it), not fine within-structural selection.

## Recommendation — default retrieval policy

1. **Code search (the `rg`/`grep` rule path): `hybrid` (ast-grep, rg fallback). Do NOT add a BGE rerank** — it's redundant on structural candidates (identical metrics, extra latency + a sidecar dependency). Already wired in `08-ripgrep`.
2. **Tool output (pytest/logs/docker): deterministic, no retrieval, no BGE** — retrieval destroys markers (9–38% recall). Already the static-rule design.
3. **Pre-extracted candidate ranking (compression layer): `union` (lexical+BGE)** when recall matters and a sidecar is available; `lexical`-only when it isn't (BGE costs ~3.6s/row). This is the compaction layer, not the search layer.
4. **Routing: keep coarse, command-determined routing** (the static-rule conclusion). The structural `Classify` lane (→hybrid) is sufficient within code search; BGE belongs only in the candidate-ranking layer, never bolted onto ast-grep.

_Caveats: the structural numbers are offline Py/Go/TS fixtures with one gold site per query (direction, not SWE-bench magnitudes — the real-repo study is in `ast_search_experiment.md`). The candidate-ranking numbers are the committed real-BGE runs (n=10 ContextBench, n=12 InterCode-rich). A live ContextBench re-run with the freshly-started sidecar was launched to confirm; if it diverges materially this doc will be updated._

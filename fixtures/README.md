# Fixtures — the benchmark datasets

The benchmark runs on two kinds of fixtures. They exist for different
reasons, and every task in the manifests targets exactly one of them.

## 1. Six real open-source repositories (pinned)

| Name | Upstream | Language |
|---|---|---|
| `click` | pallets/click | Python |
| `flask` | pallets/flask | Python |
| `requests` | psf/requests | Python |
| `cobra` | spf13/cobra | Go |
| `gin` | gin-gonic/gin | Go |
| `express` | expressjs/express | JavaScript |

**Why real repos:** context-reduction layers live or die on real code —
real directory layouts, real search results, real cross-file references.
Task families that test retrieval and navigation on realistic code
(`architecture`, `semantic_search`, `symbol_location`, `lexical_search`,
`dependency_tracing`) run here.

**Why pinned SHAs instead of vendored code:** the `*.pinned_sha` files
freeze the exact commit every campaign run saw, so runs are byte-for-byte
reproducible — without redistributing third-party code. Re-fetch with:

```sh
declare -A ORG=( [click]=pallets [cobra]=spf13 [express]=expressjs
                 [flask]=pallets [gin]=gin-gonic [requests]=psf )
for f in fixtures/repos/*.pinned_sha; do
  name=$(basename "$f" .pinned_sha)
  git clone "https://github.com/${ORG[$name]}/$name" "fixtures/repos/$name"
  git -C "fixtures/repos/$name" checkout "$(cat "$f")"
done
```

## 2. One synthetic monorepo (generated)

A ~709-file monorepo built deterministically from fixed seeds, in three
layers:

- `gen_fixture.py` — the backbone: services/libs layout with planted
  navigation, bug, and refactor truths. The base tree is pristine (all
  tests pass); each task applies exactly one overlay with exactly one
  defect, so a pytest-based judge is unambiguous.
- `build_synth.py` — mechanism plants the real repos can't provide
  cleanly: known security flaws, a reviewable patch, structured data with
  known counts, a performance anti-pattern, a migration surface,
  multi-file bugs, feature-implementation test suites, a test-repair
  case, exact-byte blocks, and a 1 MB correlated log.
- `build_synth_ext.py` — expansion probes, added without modifying any
  earlier content, so the original campaign stays reproducible.

**Why synthetic:** mechanism isolation and verifiable ground truth. To
judge a run deterministically you must *know* the answer — which line is
the bug, which bytes must survive compression, how many records the log
really contains. Planting those truths is only possible in generated
code. It also cannot appear in any model's training data. Task families
that need known answers (`localized_debug`, `multi_file_debug`,
`code_review`, `migration`, `exact_preservation`, `feature_impl`,
`test_repair`, `config_dependency`, `shell_pipeline`, …) run here.

Build it (deterministic — fixed seeds, same bytes every time):

```sh
PYTHONPATH=fixtures python3 fixtures/build_synth.py     "$BVC_SYNTH"
PYTHONPATH=fixtures python3 fixtures/build_synth_ext.py "$BVC_SYNTH"
```

This writes `base/`, per-task `overlays/`, and `ground_truth.json`. The
retained reference copy at the repo root (`fixtures_ground_truth.json`)
must appear exactly inside a rebuilt `ground_truth.json`: every retained
key matches byte-for-byte, and the rebuild adds five further keys planted
by `build_synth_ext.py` (the retained snapshot predates them).

(`build_synth.py` looks for the backbone on an internal research path
first; the `PYTHONPATH=fixtures` prefix makes it fall back to the
`gen_fixture.py` bundled here.)

## How the task mix uses them

Manifest tasks per fixture: synth 43 · flask 14 · gin 12 · express 12 ·
click 11 · requests 10 · cobra 8. The split is deliberate: realism where
realism is the point (retrieval on real code), verifiability where
correctness is the point (planted, machine-checkable truths).

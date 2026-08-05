# Go-path structural retrieval bench (offline Python/Go/TS fixtures)

_Drives internal/retrieval/structural.Search through ast-grep 0.43 / rg 15.0. Recall/precision/savings/latency per backend. Reproduces the gain DIRECTION; exact study magnitudes need the real SWE-bench repos._

| lang | query | mode | backend | matches | cand_tokens | recall | precision | savings% | gold@150 | latency_ms |
|---|---|---|---|---:|---:|---:|---:|---:|:--:|---:|
| python | definition: index | rg | rg | 10 | 75 | 1.00 | 0.10 | 0.0 | true | 5 |
| python | definition: index | ast_grep | ast_grep | 3 | 20 | 1.00 | 0.33 | 73.3 | true | 6 |
| python | definition: index | hybrid | ast_grep | 3 | 20 | 1.00 | 0.33 | 73.3 | true | 6 |
| python | call: index callers | rg | rg | 10 | 75 | 1.00 | 0.10 | 0.0 | true | 7 |
| python | call: index callers | ast_grep | ast_grep | 1 | 7 | 1.00 | 1.00 | 90.7 | true | 8 |
| python | call: index callers | hybrid | ast_grep | 1 | 7 | 1.00 | 1.00 | 90.7 | true | 8 |
| go | definition: index | rg | rg | 4 | 39 | 1.00 | 0.25 | 0.0 | true | 7 |
| go | definition: index | ast_grep | ast_grep | 3 | 10 | 1.00 | 0.33 | 74.4 | true | 7 |
| go | definition: index | hybrid | ast_grep | 3 | 10 | 1.00 | 0.33 | 74.4 | true | 6 |
| go | call: index callers | rg | rg | 4 | 39 | 1.00 | 0.25 | 0.0 | true | 6 |
| go | call: index callers | ast_grep | ast_grep | 1 | 4 | 1.00 | 1.00 | 89.7 | true | 6 |
| go | call: index callers | hybrid | ast_grep | 1 | 4 | 1.00 | 1.00 | 89.7 | true | 7 |
| typescript | definition: index | rg | rg | 5 | 45 | 1.00 | 0.20 | 0.0 | true | 6 |
| typescript | definition: index | ast_grep | ast_grep | 3 | 13 | 1.00 | 0.33 | 71.1 | true | 8 |
| typescript | definition: index | hybrid | ast_grep | 3 | 13 | 1.00 | 0.33 | 71.1 | true | 7 |
| typescript | call: index callers | rg | rg | 5 | 45 | 1.00 | 0.20 | 0.0 | true | 7 |
| typescript | call: index callers | ast_grep | ast_grep | 1 | 4 | 1.00 | 1.00 | 91.1 | true | 9 |
| typescript | call: index callers | hybrid | ast_grep | 1 | 4 | 1.00 | 1.00 | 91.1 | true | 8 |

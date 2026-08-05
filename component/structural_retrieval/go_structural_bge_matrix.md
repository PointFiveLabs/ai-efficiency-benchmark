# Structural retrieval — BGE matrix (offline Py/Go/TS fixtures, K=3)

_rg/ast_grep/hybrid/classifier = live structural backends; +bge = those candidates reranked by BAAI/bge-small-en-v1.5; bge_only = BGE ranking of the rg candidate pool. Direction, not SWE-bench magnitudes._

| lang | query | policy | backend | matches | cand_tok | recall | prec | recall@3 | prec@3 | gold@150 | savings% |
|---|---|---|---|---:|---:|---:|---:|---:|---:|:--:|---:|
| python | definition: index | rg | rg | 3 | 18 | 1.00 | 0.33 | 1.00 | 0.33 | true | 76.0 |
| python | definition: index | ast_grep | ast_grep | 3 | 20 | 1.00 | 0.33 | 1.00 | 0.33 | true | 73.3 |
| python | definition: index | hybrid | ast_grep | 3 | 20 | 1.00 | 0.33 | 1.00 | 0.33 | true | 73.3 |
| python | definition: index | classifier_routed | ast_grep | 3 | 20 | 1.00 | 0.33 | 1.00 | 0.33 | true | 73.3 |
| python | definition: index | rg+bge | rg+bge | 3 | 25 | 1.00 | 0.33 | 1.00 | 0.33 | true | 66.7 |
| python | definition: index | ast_grep+bge | ast_grep+bge | 3 | 20 | 1.00 | 0.33 | 1.00 | 0.33 | true | 73.3 |
| python | definition: index | bge_only | bge(rg-pool) | 3 | 25 | 1.00 | 0.33 | 1.00 | 0.33 | true | 66.7 |
| python | call: index callers | rg | rg | 3 | 18 | 0.00 | 0.00 | 0.00 | 0.00 | false | 76.0 |
| python | call: index callers | ast_grep | ast_grep | 1 | 7 | 1.00 | 1.00 | 1.00 | 0.33 | true | 90.7 |
| python | call: index callers | hybrid | ast_grep | 1 | 7 | 1.00 | 1.00 | 1.00 | 0.33 | true | 90.7 |
| python | call: index callers | classifier_routed | ast_grep | 1 | 7 | 1.00 | 1.00 | 1.00 | 0.33 | true | 90.7 |
| python | call: index callers | rg+bge | rg+bge | 3 | 18 | 1.00 | 0.33 | 1.00 | 0.33 | true | 76.0 |
| python | call: index callers | ast_grep+bge | ast_grep+bge | 1 | 7 | 1.00 | 1.00 | 1.00 | 0.33 | true | 90.7 |
| python | call: index callers | bge_only | bge(rg-pool) | 3 | 18 | 1.00 | 0.33 | 1.00 | 0.33 | true | 76.0 |
| go | definition: index | rg | rg | 3 | 35 | 1.00 | 0.33 | 1.00 | 0.33 | true | 10.3 |
| go | definition: index | ast_grep | ast_grep | 3 | 10 | 1.00 | 0.33 | 1.00 | 0.33 | true | 74.4 |
| go | definition: index | hybrid | ast_grep | 3 | 10 | 1.00 | 0.33 | 1.00 | 0.33 | true | 74.4 |
| go | definition: index | classifier_routed | ast_grep | 3 | 10 | 1.00 | 0.33 | 1.00 | 0.33 | true | 74.4 |
| go | definition: index | rg+bge | rg+bge | 3 | 26 | 1.00 | 0.33 | 1.00 | 0.33 | true | 33.3 |
| go | definition: index | ast_grep+bge | ast_grep+bge | 3 | 10 | 1.00 | 0.33 | 1.00 | 0.33 | true | 74.4 |
| go | definition: index | bge_only | bge(rg-pool) | 3 | 26 | 1.00 | 0.33 | 1.00 | 0.33 | true | 33.3 |
| go | call: index callers | rg | rg | 3 | 35 | 0.00 | 0.00 | 0.00 | 0.00 | false | 10.3 |
| go | call: index callers | ast_grep | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 89.7 |
| go | call: index callers | hybrid | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 89.7 |
| go | call: index callers | classifier_routed | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 89.7 |
| go | call: index callers | rg+bge | rg+bge | 3 | 26 | 1.00 | 0.33 | 1.00 | 0.33 | true | 33.3 |
| go | call: index callers | ast_grep+bge | ast_grep+bge | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 89.7 |
| go | call: index callers | bge_only | bge(rg-pool) | 3 | 26 | 1.00 | 0.33 | 1.00 | 0.33 | true | 33.3 |
| typescript | definition: index | rg | rg | 3 | 33 | 1.00 | 0.33 | 1.00 | 0.33 | true | 26.7 |
| typescript | definition: index | ast_grep | ast_grep | 3 | 13 | 1.00 | 0.33 | 1.00 | 0.33 | true | 71.1 |
| typescript | definition: index | hybrid | ast_grep | 3 | 13 | 1.00 | 0.33 | 1.00 | 0.33 | true | 71.1 |
| typescript | definition: index | classifier_routed | ast_grep | 3 | 13 | 1.00 | 0.33 | 1.00 | 0.33 | true | 71.1 |
| typescript | definition: index | rg+bge | rg+bge | 3 | 29 | 1.00 | 0.33 | 1.00 | 0.33 | true | 35.6 |
| typescript | definition: index | ast_grep+bge | ast_grep+bge | 3 | 13 | 1.00 | 0.33 | 1.00 | 0.33 | true | 71.1 |
| typescript | definition: index | bge_only | bge(rg-pool) | 3 | 29 | 1.00 | 0.33 | 1.00 | 0.33 | true | 35.6 |
| typescript | call: index callers | rg | rg | 3 | 33 | 0.00 | 0.00 | 0.00 | 0.00 | false | 26.7 |
| typescript | call: index callers | ast_grep | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 91.1 |
| typescript | call: index callers | hybrid | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 91.1 |
| typescript | call: index callers | classifier_routed | ast_grep | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 91.1 |
| typescript | call: index callers | rg+bge | rg+bge | 3 | 21 | 1.00 | 0.33 | 1.00 | 0.33 | true | 53.3 |
| typescript | call: index callers | ast_grep+bge | ast_grep+bge | 1 | 4 | 1.00 | 1.00 | 1.00 | 0.33 | true | 91.1 |
| typescript | call: index callers | bge_only | bge(rg-pool) | 3 | 21 | 1.00 | 0.33 | 1.00 | 0.33 | true | 53.3 |

## Per-policy aggregate (mean over all lang×query)

| policy | mean recall | mean prec | mean recall@3 | mean savings% |
|---|---:|---:|---:|---:|
| rg | 0.50 | 0.17 | 0.50 | 37.6 |
| ast_grep | 1.00 | 0.67 | 1.00 | 81.7 |
| hybrid | 1.00 | 0.67 | 1.00 | 81.7 |
| classifier_routed | 1.00 | 0.67 | 1.00 | 81.7 |
| rg+bge | 1.00 | 0.33 | 1.00 | 49.7 |
| ast_grep+bge | 1.00 | 0.67 | 1.00 | 81.7 |
| bge_only | 1.00 | 0.33 | 1.00 | 49.7 |

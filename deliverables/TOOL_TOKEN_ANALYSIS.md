# TOOL_TOKEN_ANALYSIS (ledger_tool_calls.jsonl; 4,827 characterization tool calls)

| arm | calls | native share | search calls | repeated searches | delivered bytes | piped |
|---|---|---|---|---|---|---|
| baseline | 1,171 | 40% | 887 | 272 (31%) | 1.33 MB | 461 |
| v0.7.6 | 1,149 | 47% | 882 | 314 (36%) | 1.23 MB | 396 |
| 9gate | 1,217 | 42% | 902 | 266 (29%) | 1.17 MB | 467 |
| headroom | 1,290 | 42% | 1,006 | 329 (33%) | 1.75 MB | 511 |

- Fewer delivered tool tokens is NOT automatically good (§12): 9gate delivers
  the least bytes AND has the lowest repeated-search rate (29%) on haiku-heavy
  blocks — reduction without compensating retrieval there. v0.7.6's higher
  repeat rate (36%) partially reflects re-greps after compressed output lost
  needed detail (visible in transcripts of count tasks it failed).
- headroom induces MORE tool work (+10% calls, most searches, most repeats,
  +32% delivered bytes vs baseline): consistent with its context inflation
  changing agent behavior, not just payload size.
- Native-vs-shell route matters: only ~53–60% of tool calls are shell → the
  RTK-addressable surface; the 9-gate guard suppressed ranking on 131
  of 295 routed-eligible calls on haiku (44% — consistent with Stage 2's
  30–42%) — pipe-heavy agent behavior remains the biggest activation limiter.
- Per-family/difficulty/model tool-token tables: tables_characterization.json.

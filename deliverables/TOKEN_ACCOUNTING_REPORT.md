# TOKEN_ACCOUNTING_REPORT (characterization; means per run; full: token_digest.txt, ledger_turns.jsonl)

| model/arm | uncached_in | cache_create | cache_read | model_out | tool raw→delivered (RTK-instrumented) |
|---|---|---|---|---|---|
| haiku/base | 30 | 13,157 | 144,492 | 1,104 | n/a (no layer) |
| haiku/v076 | 25 | 12,653 | 137,597 | 1,094 | 24,752→24,518 (−0.9%) |
| haiku/9gate | 27 | 13,326 | 157,482 | 1,236 | **29,057→13,359 (−54%)** |
| haiku/headroom | 25 | 15,660 | **206,047** | 1,100 | n/a (API-boundary) |
| sonnet/base | 10 | 12,289 | 158,560 | 1,144 | n/a |
| sonnet/v076 | 9 | 11,909 | 147,338 | 1,021 | 1,845→1,648 |
| sonnet/9gate | 11 | 13,741 | 180,420 | 1,299 | 2,573→1,626 |
| sonnet/headroom | 8* | 15,439* | 203k* | ~1,2k* | n/a |
| opus/base | 2,991 | 8,418 | 117,133 | 1,894 | n/a |
| opus/v076 | 3,056 | 8,303 | 109,950 | 1,686 | 10,007→9,904 |
| opus/9gate | 3,157 | 8,911 | 168,798 | 2,133 | 1,105→996 |
| opus/headroom | 2,272 | 15,741 | 208,001 | 2,027 | n/a |

(*sonnet/headroom row from token_digest.txt.) Unavailable categories (marked,
never estimated): provider thinking/reasoning tokens; raw pre-transform tool
output for baseline/headroom (only delivered bytes observable at transcripts);
Headroom's internal payload before/after (API-boundary; activation inferred
from cost/cache structure + proxy log).

## Reading
1. **Where the money goes**: cache_read dominates total token flow on every
   arm (100–200k/run vs ~1–3k uncached input). Any layer that inflates context
   (headroom: +43–78% cache_read; 9gate on strong models: +14–44%) pays for it
   on every subsequent turn.
2. **Genuine efficiency vs cost transfer** (§16): haiku/9gate is genuine —
   54% tool-token reduction, highest success, lowest cost, despite +0.6 turns.
   sonnet+opus/9gate is **cost transfer** — negligible compressible payload
   (1.6–2.6k tool tokens raw), yet +22–52k cache_read and +150–240 output
   tokens from extra exploration turns → higher total cost at equal-or-lower
   success. headroom is **negative transfer everywhere measured**: no success
   gain, largest context, largest cost (incl. +60% on negative controls where
   there is nothing to optimize).
3. **v0.7.6 barely compresses on this suite** (−0.9% haiku): its rules rarely
   match these workloads' commands; its sonnet/opus win comes from slightly
   fewer turns (5.5 vs 6.1), not compression — consistent with an
   only-light-touch layer being safest for strong models. Its one catastrophic
   behavior (pipe corruption) is a correctness bug, not an efficiency issue.

---
# ADDENDUM: phase-resolved token accounting (see PHASE_EFFICIENCY addendum for method)
Per-run paired deltas vs baseline, combined campaigns: the 9-gate arm's tool-
token reduction (−54% delivered on bulk retrieval) is offset by +49k cache-read
tokens across P3–P7 and +~380 output tokens (extra turns/re-reads); v0.7.6
shows −0.4–3.1k cache-read in P2/P5/P6 with no downstream growth (the only arm
whose token ledger narrows anywhere without widening elsewhere); headroom adds
cache-read in EVERY phase (+8.5k already at orientation; +90k by end of
diagnosis). Repeated-retrieval tokens: v076 +196/run (re-greps after lossy
compression), 9gate +301/run, headroom +345/run (all vs baseline).
Thinking tokens remain unavailable (provider-hidden); all "reasoning" effects
are proxied by output tokens + diagnosis-phase cache reads, labeled as such.

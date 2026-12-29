# Gate 1: CPU feasibility screen

**Result (2026-12-29): continue to Phase 3.** The fixed rule needed the best-case saving to be clearly above 20 ms per offered turn. It is 151 ms, with a 95% interval of 110 to 191 ms.

This is an upper limit on what drafting could save. It assumes text generation takes 400 ms. No reply was generated and no cost was measured.

## Data
One hour of natural conversation from 16 conversations, with each person replayed as the caller. There are 8 speakers but only 4 independent pairs, so intervals are wide. The sample is hand-picked by its publisher, so these are not natural prevalence rates.

## What happened to drafts

| Step | Count |
|---|---|
| Pauses detected | 1,979 |
| Still open at 200 ms | 1,285 |
| Transcript not empty | 1,203 |
| Outcome known | 1,184 |
| **Draft survived** | **221 (18.7%, 95% interval 6 to 31%)** |
| Transcript changed | 493 (85 of them only in punctuation or capitals) |
| Caller continued before confirmation | 435 |
| Caller resumed after confirmation, before the final text | 35 |

Survival by independent pair: 63 of 507, 72 of 332, 67 of 241 and 19 of 104.

## Best-case saving per offered turn (501 turns)

| Assumed generation time | Saving | 95% interval |
|---|---|---|
| 50 ms | 22 ms | 17 to 27 |
| 100 ms | 44 ms | 34 to 54 |
| 200 ms | 88 ms | 69 to 108 |
| 400 ms | 151 ms | 110 to 191 |

## Timing
- 256 turns were confirmed by the fast path and 245 by the 1,200 ms fallback.
- Median usable lead for surviving drafts: 280 ms on the fast path (112) and 1,163 ms on the fallback (109).
- One missed 200 ms trigger, 22 resumptions detected too late, no causality violations.

## Cautions
- **Suspected premature confirmations: 214 of 501 (42.7%, 28 to 58%).** This is an automatic proxy and has not been checked by ear. These are conversations between two people, where long pauses within a thought are common.
- **Transcript changes are mostly a recognizer delay.** 440 of the 493 came before confirmation, a median of 59 ms after the 200 ms mark. The text for the latest words is often not ready at 200 ms.
- **No group of pauses is clearly predictable yet.** All five pre-set comparisons have overlapping adjusted intervals. The largest differences are short turns (42.7% against 11.2%) and first pauses (39.4% against 11.3%).

## Extra checks, not planned in advance
Counting no saving for turns suspected of premature confirmation gives 105 ms per offered turn (72 to 138). The gate would still pass.

## Scripted lines (one speaker, kept separate)

| Lines | Candidates | Survived |
|---|---|---|
| Plain, 1-20 | 21 | 13 |
| Corrections, 21-40 | 45 | 20 |
| Long pauses, 41-60 | 45 | 28 |

## Still to do
- base.en sensitivity run. It does not affect the gate.
- Listening check of 50 flagged and 50 unflagged confirmations.

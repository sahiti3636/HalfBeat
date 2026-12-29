# Gate 1: CPU feasibility screen

**Result (2026-12-29): continue to Phase 3.** The fixed rule needed the best-case saving to be clearly above 20 ms per offered turn. It is 151 ms, with a 95% interval of 110 to 191 ms.

This is an upper limit on what drafting could save. It assumes text generation takes 400 ms. **With generation time measured later the same night, it falls to 47 ms (34 to 59)**; see "Measured generation time".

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

## Exploratory: when to start the draft
Added after a review of the result above. Computed from the same logs, so any change must be confirmed on new conversations. Saving assumes 400 ms generation.

| Draft starts | Drafts | Survive | Median lead, fast / fallback | Saving per turn | Change from 200 ms | Discarded drafts per turn |
|---|---|---|---|---|---|---|
| 200 ms | 1,202 | 209 (17.4%) | 282 / 1,167 ms | 144 ms | | 1.98 |
| 250 ms | 1,111 | 280 (25.2%) | 232 / 1,119 ms | 177 ms | +33 (27 to 38) | 1.66 |
| 300 ms | 1,016 | 289 (28.4%) | 183 / 1,070 ms | 169 ms | +25 (11 to 38) | 1.45 |
| 400 ms | 660 | 148 (22.4%) | none / 972 ms | 118 ms | -26 (-53 to 2) | 1.02 |
| When the text is ready, 200 ms at the earliest | 1,072 | 298 (27.8%) | 278 / 1,152 ms | 200 ms | +56 (40 to 73) | 1.54 |

- The best fixed time is about 250 ms, but it depends on this recognizer's speed. Starting when the text is ready does better and does not depend on a chosen number.
- From about 350 ms the fast path has already confirmed, so only slow turns can gain.
- The 200 ms row uses the exact mark and gives 209 survivors. The live run gave 221, because its timers fired about 3 ms late and text arrived in that gap for all 12 of the others.

**Ignoring case and punctuation** raises survival at 200 ms from 17.4% to 21.0% and saving from 144 to 177 ms. It does not recover all 85 punctuation-only changes, because in many of those the caller then kept talking or the words changed later. Whether such drafts give the same answer is not yet known.

## Measured generation time
Qwen2.5-1.5B on one A10G, WAIT only, 459 turns with text (the other 42 count as zero). This replaces the assumed 400 ms. No stop: the interval is above 20 ms.

| Simultaneous calls | First sentence, median / p95 | Best-case saving per turn, 200 ms trigger | Starting when text is ready (exploratory) |
|---|---|---|---|
| One request at a time | 94 / 187 ms | **47 ms (34 to 59)** | 62 ms (44 to 80) |
| 20 | 97 / 218 ms | 48 ms (35 to 62) | 64 ms (45 to 83) |
| 100 | 120 / 243 ms | 60 ms (43 to 76) | 79 ms (55 to 103) |
| 300 | 185 / 437 ms | 89 ms (65 to 113) | 118 ms (82 to 154) |
| 600 | 1,416 / 2,980 ms | 305 ms (181 to 428) | 404 ms (261 to 547) |

- When a draft is used, the best-case saving is about 105 ms on both the fast (84 to 125) and fallback (83 to 130) paths, one request at a time.
- **600 calls meets the written definition of heavy load but was overloaded:** the median first sentence took 1.4 s. The definition was too loose. That row is not a realistic gain, because drafts would add to the same queue. None of these figures include the extra load that drafts create.
- **Extra check, not planned in advance:** counting no saving for turns suspected of premature confirmation gives 32 ms (18 to 46), one request at a time. That interval includes 20 ms, so the listening check matters.

## Sensitivity: a faster, more accurate recognizer
base.en in simulated time with 50 ms per decode, on the same audio. It does not change the gate.

| | tiny.en on CPU (main) | base.en at 50 ms (simulated) |
|---|---|---|
| Drafts that survive at 200 ms | 221 of 1,184 (18.7%) | 327 of 1,253 (26.1%) |
| Transcript changed | 493 | 142 |
| Caller continued, or resumed after confirmation | 470 | 784 |
| Best-case saving per turn, 100 ms generation | 44 ms (34 to 54) | 65 ms (48 to 82) |
| Suspected premature confirmations | 42.7% | 42.8% |

- Most transcript changes go away. The caller carrying on becomes the main reason drafts fail.
- A later trigger no longer helps: 200 ms and "when ready" are the same, and 250 ms saves less. The benefit of waiting came from the slow recognizer.
- Speed and accuracy were changed together, so this does not show which one helps. Simulated timing is also ideal.

## Scripted lines (one speaker, kept separate)

| Lines | Candidates | Survived |
|---|---|---|
| Plain, 1-20 | 21 | 13 |
| Corrections, 21-40 | 45 | 20 |
| Long pauses, 41-60 | 45 | 28 |

## Still to do
- Listening check of 50 flagged and 50 unflagged confirmations: `scripts/listening_check.py`.
- Confirm the draft start rule on conversations not used here.

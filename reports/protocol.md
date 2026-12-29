# HalfBeat protocol

Rules fixed before results are seen. Approved by the project owner on 2026-12-28 unless marked otherwise.
Changes go in the log at the bottom, with a date and reason, before the affected result is interpreted.

## Definitions
- **Prompt change:** any difference after NFC and whitespace cleanup, including punctuation and capitals. Punctuation-only changes are also counted separately.
- **True endpoint:** end of the caller's last word from the best available alignment, checked by hand on a sample.
- **Three times per event:** actual, available, action. Runtime decisions use only what is available. An exact tie goes to resumed speech.
- **Premature confirmation (proxy):** the caller had already resumed but was detected late, or resumes within 2 s before the other person takes a real turn.
- **Premature playback:** audio actually started before the caller had finished. Only this gets the 5,000 ms penalty.
- **Successful cancellation:** a premature confirmation cancelled before any audio.
- **Proxy audit:** 50 flagged and 50 unflagged confirmations, at random across conversations.
- **Interval unit:** speaker-linked group, or conversation if speaker IDs are missing.

## Finalization rule (Phase 2, part A)
Candidates: `redecode` (decode the whole turn again at confirmation) and `reuse` (keep the latest text that already covers the last voiced frame; if none does, wait for one).
Choose by fewer critical-entity errors; if exactly tied, lower word error rate; if exactly tied, lower median finalization latency. Uncertainty is reported and does not change the choice.
**Chosen rule: `redecode`** (2026-12-29), on the first measure: fewer critical-entity errors.

| Source | Rule | Critical errors | Word error rate | Median finalization latency | Turns the caller resumed before final text |
|---|---|---|---|---|---|
| Natural, 32 clips, 4 speaker groups | redecode | 23 of 122 | 0.131 | 151 ms | 15 of 115 |
| | reuse | 24 of 122 | 0.131 | 0 ms | 0 of 115 |
| Scripted, 59 clips, 1 speaker | redecode | 32 of 120 | 0.179 | 131 ms | 6 of 92 |
| | reuse | 35 of 120 | 0.177 | 0 ms | 0 of 92 |
| **Total** | **redecode** | **55 of 242** | 0.141 | 137 ms | 21 of 207 |
| | reuse | 59 of 242 | 0.140 | 0 ms | 0 of 207 |

Difference in critical errors, redecode minus reuse: -4 (95% interval -12 to 2, resampling clips). The data do not show that one rule is more accurate; the choice follows the fixed order. Of the 32 natural drafts checked by ear, 3 were edited.

## Candidate groups (fixed before survival is examined)
1. A word changed in the last two partials, or not.
2. Partial ends in `.`, `?` or `!`, or not.
3. Last word is a filler, conjunction, preposition or article, or not.
4. Fewer than 4 words so far, or 4 and more.
5. An earlier pause in this turn, or not.

Intervals are adjusted for five groups. Later ideas are exploratory only.

## Gate 1
Best-case saving at 400 ms generation time, per offered turn: upper 95% limit below 20 ms is a provisional stop, followed by a hardware check of at most 2 GPU hours. An interval that includes 20 ms means expand the sample.

## Gate 2
- B: stop only if the upper 95% limit is below 30 ms in both gate paths.
- Reuse predictor: a group above holding at least 10% of candidates differs by at least 10 points, **and** it helps in at least one of six regimes.
- Six regimes: three load bands at 100,000 and 1,000,000 ms/$.
- Load controller: the better action changes between load states where a draft could be admitted.

## Load bands (Freeze 0)
WAIT only. Capacity is the highest stream count whose queue does not keep growing over 10 minutes with p95 queue delay at or below 500 ms. Bands are 25%, 60% and 90% of it.

## Implementation settings chosen while building (for review)
- **Speech detection:** starts at probability 0.5, ends below 0.35.
- **Partial transcripts:** decode every 500 ms during speech, and once as soon as speech stops.
- **Missed trigger:** a 200 ms callback more than 50 ms late.
- **Recognizer size, rule written before benchmarking:** the largest of tiny.en, base.en and small.en whose p95 decode time is at most 150 ms on this Mac, so that a decode started when speech stops can be visible at 200 ms. If none qualifies, use the fastest.
- **Excerpts:** part B uses 3 min 45 s from 25% into each conversation. Part A and all development checks use audio from after 60%.

## Part A scoring (fixed before any comparison, for review)
- **Critical word:** in the hand-checked text, any token containing a digit, a weekday, a month, a negation (such as no, not, never, nobody, cannot), or a name or place. Names and places are capitalized words that do not start a sentence, or words marked with `*`. A two-word name counts as two.
- **Critical error:** a critical word that is missing or replaced, or a number, weekday, month or negation that the recognizer made up.
- **Same meaning, no error:** "four thirty" and "4:30", "K seven four" and "K74", and similar, are put in one form first. "Um" and "uh" are ignored.
- **Total:** scripted lines and natural clips are added together, and one critical error counts the same in either. Results are also shown separately.
- **Scripted lines are scored against what was actually said.** The recording departs from the script in 21 of 59 clips (lines 17 and 18 were spoken together). Those 21 are checked by ear; the other 38 matched the script when transcribed with small.en. The texts are in `reports/scripted_lines.json`.
- **Text of a turn:** its latest transcript, even if the caller resumed before the final one was ready.
- **Natural clips:** 32 clips, 14.9 minutes, 4 per speaker, chosen with a fixed seed from audio after 60%. The draft text for correction is the supplied transcript, not our recognizer's output.
- **Incomplete data:** no rule is chosen until both sources are finished.

## Part B definitions (fixed before any replay of the reserved excerpts)
- **Streams:** 16 excerpts, one hour of unique conversation. Each person is replayed in turn as the caller, one stream at a time, so 32 streams and 2 hours of replay.
- **Candidate:** a pause still open when the 200 ms callback runs. **Eligible:** it also has a nonempty transcript.
- **Survives:** the draft's text is still the exact prompt when the final text is ready. A stricter count that also removes suspected premature confirmations is shown beside it. Gate 1 uses the more generous count, because it asks for the best case.
- **Caller continues** includes a caller who resumes after confirmation but before the final text; that part is also counted separately.
- **Unresolved:** the outcome would depend on audio after the end of the excerpt.
- **Usable lead:** from the 200 ms callback to the moment the final prompt is ready.
- **Offered turn:** every confirmed turn. Its best-case saving is the smaller of the lead and the assumed generation time if its draft survived, and zero otherwise.
- **Real turn by the other person:** at least 3 words in the supplied transcript, with gaps under 700 ms. For the premature-confirmation proxy it may start any time after the caller's pause began.
- **Overlap:** the other person has a transcribed word between 1 s before the pause and the 200 ms mark.
- **Changed word:** the latest partial does not simply extend the one before it, ignoring case and punctuation.
- **Last-word list:** the fillers, conjunctions, prepositions and articles in `halfbeat/evaluate.py`.
- **Intervals:** ratio estimate with speaker-linked groups as the unit and a t interval on (groups - 1) degrees of freedom, so 3 here. A bootstrap over only 4 groups would be too narrow. Conversation-level intervals are shown for comparison only.
- **Almost no invalidations:** below 5% of classified candidates.
- **Scripted lines:** taken from the part A `redecode` replays and never pooled with natural speech.
- **Sensitivity run:** base.en in simulated time, 50 ms per decode and 50 ms per gate call. It does not decide Gate 1.

## Exploratory: draft trigger sweep and looser matching (after Gate 1)
Suggested in review after the Gate 1 result was seen, so it is exploratory. It cannot change Gate 1, and a new trigger or matching rule must be confirmed on conversations not used here.
- **Trigger:** 100 to 1,000 ms after speech stops, one draft per pause, from the same logs. Also "when ready": the later of 200 ms and the first partial that covers all the speech before the pause.
- **Compared on** best-case saving per offered turn and discarded drafts per offered turn, not survival alone. Survival rises with a later trigger simply because fewer unfinished pauses are left.
- **Looser matching:** a draft also survives if its words equal the final words, ignoring case and punctuation, and the caller did not resume. Whether such drafts give the same answer is unknown until the answer audit in Phase 3.

## Generation-time test (fixed before the GPU was started)
- **Question:** how long the reply text takes, which replaces the assumed 400 ms in the best-case saving. WAIT only, no drafting and no speech, at most 2 GPU hours.
- **Setup:** pinned Qwen2.5-1.5B-Instruct on vLLM, greedy, 64-token cap, one A10G (g5.xlarge). The client runs on the same machine, so network time is excluded.
- **Prompts:** every offered turn from part B. A fixed system prompt, then up to 20 earlier turns from both people using only text available by that moment, then the caller's final text. If a turn never got a final text, its latest text is used.
- **Generation time (main measure):** from sending the request to the end of the first complete sentence, or of the whole reply if shorter. That is enough text to start speech. First-token and full-reply times are reported beside it.
- **Turns with no transcribed text** have no reply to time and count as zero saving.
- **Load:** one request at a time, then random arrivals matching 20, 100, 300 and 600 simultaneous calls at part B's rate of 501 turns per 2 hours of caller audio. **Heavy load** is the highest of these where at least 95% of requests finish within the run and 10 s after it.
- **Result:** for each turn, the smaller of its own lead and its own measured generation time, zero if its draft did not survive. Under heavy load, each turn's own time is scaled by the ratio of the median times. Same groups and intervals as Gate 1. Shown for the 200 ms trigger and for the exploratory "when ready" trigger.
- **Reading it:** an upper 95% limit below 20 ms at both one request at a time and heavy load means stop and review before building the rest of the pilot.

## Change log
| Date | Change | Reason |
|---|---|---|
| 2026-12-28 | Recognizer set to tiny.en by the rule above | p95 decode time over clips of 2 to 24 s: tiny.en 382 ms, base.en 657 ms, small.en 1,818 ms. None met 150 ms, so the fastest applies. Confirmed by the owner on 2026-12-28 |
| 2026-12-28 | Noted: the sample has 4 independent speaker groups, not 8 or 16 | The 8 speakers always appear in the same 4 pairs. One pair accounts for 8 of the 16 conversations |
| 2026-12-28 | Added a labelled sensitivity run: base.en with simulated GPU-speed decoding | tiny.en made more errors than base.en in a rough check (32% and 19% against machine transcripts, 8 one-minute clips). The main result stays tiny.en on CPU |
| 2026-12-29 | Added the part A scoring definitions | Written before the recording and corrected transcripts existed |
| 2026-12-29 | Scripted lines scored against the spoken wording, not the script. Line boundaries set from the recording. Repeated-line rule removed, as no line was repeated | The speaker added fillers and changed some words. Decided before either rule was scored; the script refuses to report until all texts are checked |
| 2026-12-29 | Finalization rule set to `redecode` | Result of the fixed choice order. No survival number had been calculated |
| 2026-12-29 | Added the part B definitions; both people in each excerpt are replayed as callers | Written before the reserved excerpts were replayed |
| 2026-12-29 | Added an exploratory trigger sweep and looser-matching check | Raised in review of Gate 1. The 200 ms trigger and the exact-prompt rule stay in force |
| 2026-12-29 | Added the generation-time test ahead of the rest of the serving pilot | Agreed in review of Gate 1: 400 ms was an assumption |

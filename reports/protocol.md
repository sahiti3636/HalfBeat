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
**Chosen rule:** _not yet chosen. No survival number may be calculated until this line is filled in._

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

## Change log
| Date | Change | Reason |
|---|---|---|
| 2026-12-28 | Recognizer set to tiny.en by the rule above | p95 decode time over clips of 2 to 24 s: tiny.en 382 ms, base.en 657 ms, small.en 1,818 ms. None met 150 ms, so the fastest applies. Confirmed by the owner on 2026-12-28 |
| 2026-12-28 | Noted: the sample has 4 independent speaker groups, not 8 or 16 | The 8 speakers always appear in the same 4 pairs. One pair accounts for 8 of the 16 conversations |
| 2026-12-28 | Added a labelled sensitivity run: base.en with simulated GPU-speed decoding | tiny.en made more errors than base.en in a rough check (32% and 19% against machine transcripts, 8 one-minute clips). The main result stays tiny.en on CPU |

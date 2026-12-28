# HalfBeat execution plan

Based on *HalfBeat voice inference specification v1.2*. Written 2026-12-28, revised the same day after two rounds of review (changes listed in §12). Approved 2026-12-28. Phases 0 and 1 are built; no feasibility result exists yet.

Labels used below:

- **[Spec]**: required by the specification.
- **[Checked]**: looked up on 2026-12-28 from the public dataset, model or package page.
- **[Proposed]**: my choice where the spec is silent. Change any of these before the freeze point that uses it.

---

## 1. What the project is

A voice assistant normally waits until it is sure the caller has finished, then starts writing a reply. HalfBeat starts writing silently during the pause, before it is sure. If the caller has finished, the reply is ready sooner. If the caller continues, the draft is thrown away, and the wasted work may slow down other callers.

**Two questions, answered separately:**

- **Value of speculation:** does drafting early beat waiting?
- **Value of intelligence:** does an adaptive controller beat the best *simple* policy, by enough to matter?

**What happens in one pause [Spec]:**

| Silence so far | Event |
|---|---|
| 0 ms | Last voiced frame |
| 200 ms | Draft opportunity: score once, if there is a nonempty partial transcript and no active draft |
| 300 ms | The frozen turn detector scores once. A score of 0.5 or more confirms the turn ("fast") |
| 1,200 ms | Fallback confirmation, if the caller has not resumed |
| On confirmation | Finalize the transcript, accept the draft only if it still matches, then start speech |

The head start is therefore nominally 100 ms (fast) or 1,000 ms (fallback). The real saving is also limited by how long text generation takes.

**The spec can end the project early.** Two feasibility gates come before any training. "Drafting is not worth it" is a valid result, and so is "always draft is good enough".

---

## 2. Decisions and actions needed from you

| # | Item | Why it matters | My recommendation | Needed by |
|---|---|---|---|---|
| 1 | **Request the full Open Yap 1K corpus** | Main natural-speech pool, up to 1,000 h. The form asks who you are and what you are building, so you must submit it | Do this first. The publisher says it replies within a few hours | Phase 0 |
| 2 | **Request otoSpeech 104h access** | Natural overlap and interruptions. Custom licence, with a form asking for personal details | Read the licence first, then submit | Phase 0 |
| 3 | **Choose a GPU** | Phase 3 onward needs one dedicated NVIDIA GPU, with nothing else running during measurements | One machine for the whole project, because changing hardware invalidates comparisons | End of Phase 2 |
| 4 | **Set the GPU price ($/hour)** | Converts wasted work into dollars. The spec requires a declared rate | Use the rental price, or a stated market rate if the machine is free to you | Phase 3 |
| 5 | **Approve the GPU-hour budget** (§8) | The whole project needs far more than the 105 h final evaluation | Approve only the 15 h pilot now, and the rest at Gate 2 using measured variance | Before Phase 3 |
| 6 | **Recruit speakers for mock calls** | Correct-answer checks need calls with a known goal, plus consent | Start small, and expand after the feasibility decision | Phase 4 |
| 7 | **Approve this revised plan** | Your amendments are in. Four new details are mine: the five groups (Phase 2), the load-band rule, the six regimes (Phase 3) and the audit size (§7) | Check those four, then approve | Before Phase 0 |

---

## 3. Phases at a glance

| Phase | Result | Main machine time | Stop point |
|---|---|---|---|
| 0. Setup and access | Environment, pinned versions, access requests | Downloads | |
| 1. Streaming replay harness | Audio in, timestamped pause events out | Minutes | Tests pass |
| 2. CPU feasibility screen | Lead-time and draft-survival numbers | 1 h per pass over 1 h of audio | **Gate 1** |
| 3. Serving pilot | Measured B and W on a GPU | Up to 15 GPU h | **Gate 2: which parts to build, or stop** |
| 4. Corpus and splits | Manifest and five separated partitions | Downloads, transcription | Split freeze |
| 5. Reuse model | Calibrated probability that a draft is used | ~28 stream-hours of replay, less with parallel streams | Calibration check |
| 6. Loss accounting and paired replay | WAIT vs DRAFT difference at a single pause | Included in Phases 7 and 8 | Identity tests pass |
| 7. Controllers and weight sweep | C₀, L₀ and three frozen cost weights | ~7 GPU h for shared pairs, then offline repricing | Weight freeze |
| 8. Symmetric refresh | C₁, L₁ and stability verdicts | ~80 GPU h, plus validation | Controller freeze |
| 9. Regret and global check | Headline diagnostic | ~46 GPU h | |
| 10. Locked evaluation | Load, latency, quality and cost results | 105 to 165 GPU h (calculated in Phase 10) | |
| 11. Release decision and report | Ship a policy, or keep WAIT | ~8 GPU h | Done |

The calendar will be set by data access, speaker recruitment, real-time replay and your reviews. Writing the code is a small part of it.

---

## 4. What I checked, and what it changes

1. **The first-day hour must be spread across conversations.** The Open Yap sample has 16 conversations but only **8 speakers, always in the same 4 pairs** (found after download), so it holds just **4 independent groups**, and its publisher calls it hand-picked and not representative [Checked]. One continuous hour could be just two or three conversations. *Change:* take about 3 min 45 s from each of the 16. Treat pilot confidence intervals as rough, and do not quote pilot rates as natural prevalence.

2. **A 12-hour locked set is thin.** The sample's conversations average 33 minutes, so 12 h is only about 21 conversations. At the sample's turn rate, 12 h gives roughly 3,700 caller turns (assuming the published rate counts both speakers). *Change:* if the full corpus is granted, lock **at least 50 unique hours**. That also permits five disjoint 30-minute runs at 20 streams, which the spec prefers.

3. **The 0.5-point quality limits need thousands of turns.** Showing no more than a 0.5-point worsening (two-sided 95% interval, 80% power, no true difference) needs this many independent paired turns:

   | Turns where the two policies differ in outcome | Paired turns needed |
   |---|---|
   | 0.5% | 1,570 |
   | 1% | 3,140 |
   | 2% | 6,280 |

   Clustering by speaker raises these. The *task success* limit applies only to calls with a known goal, so the mock-call set may be what limits a release. If it is too small, the spec's answer is to withhold release.

4. **The ±5 ms stability rule may be unreachable.** If the paired difference has a standard deviation of 200 ms, an interval of ±5 ms needs about 6,150 independent turns, even with a true change of zero. *Change:* measure that deviation in Phase 6 and state in advance whether the test can pass. "Not shown stable" will not be reported as "unstable".

5. **Frame sizes do not line up.** The spec streams 20 ms frames, but Silero accepts only 512-sample (32 ms) windows at 16 kHz [Checked]. Neither 200 nor 300 ms is a multiple of 32. *Change:* re-buffer the audio, run triggers from an audio-clock timer, and log scheduled and actual times separately.

6. **Transcript finalization can inflate reuse.** faster-whisper is not itself a streaming recognizer, so our wrapper chooses when to re-decode. Re-decoding at the end can invalidate good drafts over punctuation. Reusing the 200 ms text makes survival almost automatic *and* keeps its transcription mistakes. *Change:* choose the rule on transcription quality and latency alone, and freeze it **before** calculating any draft-survival number (Phase 2, part A).

7. **Paired branches are expensive in real time.** A live GPU server's queue and cache cannot simply be snapshotted, so each branch replays its prefix. With 30 s of warm-up and a 30 s horizon, 1,000 pairs take about **33 hours**. One refresh pass at three cost weights needs about 13 such sets, or roughly **430 hours**. Validation traces are extra. *Change:* start with about 200 pairs per set on hardware (about 87 hours for 13 sets) and the reference weight first. A simulator is a fallback only (Phase 6). The price is precision: with 200 pairs, the 95% interval on a mean is about ±0.14 standard deviations, or ±28 ms if the deviation is 200 ms.

8. **Data and disk.**

   | Source | Checked facts | Effect |
   |---|---|---|
   | Smart Turn v3.1 train | 270,429 clips, multilingual, 37 GB, CC-BY-4.0, `spoken_text` is empty | Filter to English. Usable for the audio branch only |
   | Open Yap sample | 8.92 h, CC-BY-4.0, about 1.9 GB | Start here |
   | Open Yap full | 1,000 h, 1,602 conversations, 239 speakers, on request, redistribution not allowed | Never commit or republish its audio |
   | otoSpeech | 420 conversations, 104.94 h, about 290 GB. **Non-commercial research licence**; speaker identification is prohibited; access is approved automatically | Does not fit on this Mac (about 133 GB free). The separate speaker tracks alone are about 145 GB, so use other storage or a subset. Never match its speakers by voice |
   | LiveKit EoT | 2,288 English rows: 400 general, 800 accented, 1,088 short | Pin the revision and report the three cohorts separately |

9. **Software.** This Mac's Python is 3.15, and vLLM needs a version below 3.15 [Checked], so use Python 3.12 throughout. Current `piper-tts` is GPL-3.0: fine for research, but it needs a decision before distributing a product.

---

## 5. Repository layout

`HalfBeat/` currently sits inside a git repository rooted at your **home folder**. Give it its own repository so audio and credentials cannot be mixed in. You run all git commands.

```
HalfBeat/
  PLAN.md
  configs/        pinned models, thresholds, load bands, cost rates
  halfbeat/
    audio/        frame streaming, resampling, re-buffering
    vad.py  asr.py  gate.py  tts.py
    turns.py      per-call state: turn, transcript and prompt revisions
    scheduler.py  slots, admission, cancellation
    engine/       real GPU engine; a simulator is added only if triggered
    events.py     timestamped event log
    policies/     wait, always, fixed08, A, B, C, lightgbm
    reuse/        features, model, calibration
    replay/       open-loop load, paired branching
    accounting.py loss, compute allocation, repricing
    stats.py      cluster bootstrap, paired intervals
  scripts/        one entry point per phase
  tests/
  data/           git-ignored; manifests only are tracked
  runs/           git-ignored raw logs, one folder per run
  reports/        feasibility memo, freeze records, final report
```

---

## 6. Step-by-step execution

### Phase 0. Setup and access

1. Create the separate repository. Ignore `data/`, `runs/`, model weights and credentials.
2. Create a Python 3.12 environment with a lock file.
3. Pin model revisions in `configs/models.yaml`: Silero VAD, faster-whisper model size, `smart-turn-v3.2-cpu.onnx` **[Proposed]** (the repository also holds 3.0 and 3.1), Qwen2.5-1.5B-Instruct, one Piper voice, Whisper Tiny and MiniLM.
4. Submit the two access requests (decisions 1 and 2). Save the terms and dates in `reports/data_rights.md`.
5. Draft the consent form and recording plan for mock calls, the spec's fallback if access is refused.
6. Download the Open Yap sample and verify its published SHA-256 checksums.
7. Write `reports/protocol.md` with the definitions in §7 and the gate thresholds, **before** looking at results.

**Done when:** every component loads and runs on one clip, and versions are recorded.

### Phase 1. Streaming replay harness

1. **Audio source.** Convert to 16 kHz mono and send 20 ms frames at original pace on a monotonic clock. One channel is the caller; the other is used only for overlap and context.
2. **Voice activity.** Re-buffer to 32 ms windows. Keep three separate times for every speech stop and resumption: when it **actually happened**, when the detector **made it available**, and when the controller **acted**.
3. **Pause timer.** Schedule 200, 300 and 1,200 ms from the last voiced frame. Log scheduled and actual callback times.
   - **Runtime decisions use only what was available at that moment.** Actual times are used only for evaluation.
   - Example: speech resumes at 299 ms but is reported at 320 ms. A gate decision made at 300 ms stands. Evaluation then marks it as a premature confirmation, and as premature playback only if audio also started.
4. **Recognizer wrapper.** Produce versioned partial transcripts, and support both finalization rules (§4, finding 6).
5. **Gate.** Give Smart Turn the current turn's audio, up to the last 8 s and padded at the front as its documentation requires. Score once per pause, at 300 ms. If a resumption is *reported* while Smart Turn is still running, discard its result. If it is reported after confirmation, cancel generation and stop any playback.
6. **Turn state.** Track call, turn, transcript and prompt revisions. Any change makes the older revision permanently invalid, even if the text later reverts **[Spec]**.
7. **Event log.** One record per event with call, turn, pause, revision and all three timestamps (actual, available, action).
8. **Tests:**
   - Synthetic tone and silence files produce triggers at known times.
   - Speech resuming at 199, 250, 299, 301 and 1,199 ms, each with 0, 21 and 64 ms of detection delay, gives the action allowed by the *available* time and the evaluation label given by the *actual* time.
   - Speech resuming, and being reported, while Smart Turn is executing.
   - Speech resuming before confirmation but reported after it, both before and after playback starts. The first must log a successful cancellation, the second a premature playback.
   - A replay check confirms that no decision used an event before it was available.
   - Resumed pauses are never logged as slow confirmations.
   - Empty transcripts are ineligible but still logged.
   - Two concurrent calls never share state.

**Done when:** tests pass and two replays of a file give the same pause list, with timing jitter reported.

### Phase 2. CPU feasibility screen (Gate 1)

No classifier and no reply generation in this phase **[Spec]**.

**Part A. Choose the finalization rule, without looking at reuse**

1. Record about 60 scripted lines **[Proposed]** containing names, dates, numbers and corrections ("Mumbai… actually, Delhi"), with exact known text.
2. Hand-transcribe about 15 minutes from Open Yap sample excerpts that are not used in Part B. The supplied transcripts are machine-made, so they cannot be the reference.
3. Compare the two finalization rules on word error rate, critical-entity errors (places, dates, numbers, negation) and finalization latency.
4. Choose by this fixed rule, with no judgement calls:
   1. Fewer critical-entity errors wins.
   2. If exactly tied, lower word error rate wins.
   3. If still exactly tied, lower median finalization latency wins.

   Report the uncertainty of each measure separately. It does not change the choice.
5. Freeze the choice in `reports/protocol.md`. The analysis script does not report survival until this record exists. The rejected rule may be run later as a labelled sensitivity check, never to reopen the choice.

**Part B. Measure the opportunity**

1. Build the one-hour set: 16 excerpts covering all 8 speakers. Write the candidate groups below into `reports/protocol.md` **before** any survival rate is calculated.

   | Group, using only what is visible at 200 ms [Proposed] | Split |
   |---|---|
   | Transcript stability | Any word changed in the last two partials, or not |
   | Sentence ending | Partial ends in `.`, `?` or `!`, or not |
   | Last word | Filler, conjunction, preposition or article, or anything else |
   | Length so far | Fewer than 4 words, or 4 and more |
   | Earlier pause in this turn | Yes or no |

   Adjust the intervals for testing five groups. Any group thought of later is exploratory and cannot pass Gate 2.
2. Report the scripted corrections separately from natural speech.
3. Replay in real time with the frozen rule, **one stream at a time** so that CPU contention does not distort timings.
4. For every 200 ms opportunity, save the visible transcript and prompt, then assign the first outcome and all applicable flags: *caller continues*, *recognizer revises*, *prompt survives* or *unresolved*.
5. For each revision, record whether only punctuation or capitalization changed. This is diagnostic and does not alter the label.
6. Produce these outputs:
   - Count funnel: detected pauses → 200 ms candidates → eligible → survived or invalidated.
   - Rates of fast confirmation, fallback, resumed speech, premature confirmation (proxy) and missed triggers. No audio is played in this phase, so premature playback starts in Phase 3.
   - Median, p90 and p95 of confirmation time and usable lead, by corpus and outcome, and again for pauses that pass the transcript check.
   - Survival rate by gate path, source, recent edits, pause context and overlap, with conversation and speaker counts beside every rate.
   - Detection delay: actual versus available time, and how often it changed the outcome.
   - Upper bound on saving: the smaller of the lead and an assumed text-generation time, tried at 50, 100, 200 and 400 ms.
7. If there are too few pauses, expand to the full 8.92 h sample before concluding.

**Gate 1 [Proposed]:**

| Result | Action |
|---|---|
| Best-case saving, at 400 ms generation time, has an upper 95% limit below 20 ms per offered turn | **Provisional stop.** Run the small hardware check below before stopping for good |
| That interval includes 20 ms | Undecided: expand to the full sample |
| Almost no invalidations | Continue, but add the overlap and correction cohorts |
| Otherwise | Continue to Phase 3 |

**Hardware check after a failed Gate 1 [Proposed].** The 400 ms figure is an assumption, not a true ceiling, and generation can be slower under contention. Measure real text-generation time on the GPU with WAIT only, both idle and under heavy load, using at most 2 GPU hours of the pilot budget. Recalculate the saving with the measured times. Stop only if its upper 95% limit is still below 20 ms.

### Phase 3. Generation service and serving pilot (Gate 2)

1. **Engine.** Run Qwen2.5-1.5B-Instruct with greedy decoding and a 64-token cap on vLLM **[Proposed]**. It supports continuous batching, request cancellation, prefix caching and a per-session cache salt for isolating calls.
2. **Scheduler [Spec]:**
   - S = total generation slots. No drafting when S < 2.
   - At most floor(S/2) drafts server-wide, and one per call.
   - Admit a draft atomically, only if a slot is free and no confirmed reply is waiting.
   - A cancelling draft keeps its slot until actually released.
   - A late score cannot start a draft after confirmation.
3. **Draft safety.** Bind drafts to call, turn, prompt and transcript revision. No tools, playback or external actions before confirmation.
4. **Playback.** Start Piper only after validation, stop on interruption, and record first audible audio at a simulated client.
5. **Regression test [Spec].** Force a late "Mumbai" token after cancellation and verify that only the Delhi reply plays. Run it on every code change.
6. **Tests.** Randomized scheduler tests for slot limits, double release, cancellation races and late tokens.
7. **Accounting spike.** Confirm that per-step busy time and tokens per job can be read from the engine. Phase 6 depends on this, so find out now.
8. **Define the load bands before any policy is compared.** Run WAIT only, with no drafting, and increase the number of streams.
   - **Capacity** is the highest stream count where the reply queue does not keep growing over a 10-minute run and the 95th percentile queue delay stays at or below 500 ms **[Proposed]**.
   - Fix the slot count S during this step.

   | Band [Proposed] | Share of WAIT-only capacity, rounded to whole streams |
   |---|---|
   | Light | 25% |
   | Moderate | 60% |
   | Near-saturated | 90% |

   **Freeze 0:** record capacity, S and the three bands. They do not change after drafting results are seen. If capacity is too small to give three distinct stream counts, report that and use fewer bands.
9. **Paired pilot.** Force WAIT and DRAFT on the same pauses with matched seeds and arrivals. Measure:
   - **B**: loss reduction when the draft is reused, net of extra compute.
   - **W**: added loss when it is discarded.
   - The change in **other callers'** loss, for both outcomes.
   - All by gate path and by the three frozen load bands, about 100 pairs each. Report negative savings as they are.
   - The spread of paired differences, which sets later pair counts and the GPU budget.
10. Compare measured discard cost with the spec's example of $0.00015. At $0.50/hour, that equals about 1.1 s of a whole GPU.
11. Write the one-page `reports/feasibility_decision.md` with timings, counts, causes, B, W, uncertainty and the decision.

**Gate 2 [Proposed thresholds, spec's categories].** This gate asks three separate questions.

**Question 1: is there a worthwhile saving?** B is judged by its 95% interval in each gate path.

| Interval for B | Action |
|---|---|
| **Upper** limit below 30 ms in both paths | Fix the critical path. If still small, **stop** |
| Lower limit above 30 ms in either path | Saving is established. Go to questions 2 and 3 |
| Anything else | Undecided, not a failure. Add pairs within the pilot budget, then bring it to you |

**Questions 2 and 3: is there anything worth adapting to?** Either one alone justifies continuing.

Reuse that is *predictable* is not automatically *useful*. If two groups survive 85% and 97% of the time but drafting pays off above 13%, both should draft and a predictor changes nothing. The predictor track therefore needs both kinds of evidence.

| Track | Evidence for building it | What gets built |
|---|---|---|
| **Reuse predictor** | **Predictable:** a prespecified group, holding at least 10% of candidates, differs in survival by at least 10 points. **And useful:** in at least one relevant regime (below), using the group changes the better action for some pauses, or improves expected utility over a single constant reuse rate | Phase 5 model |
| **Load-adaptive controller** | The better action changes between load states where a draft could *actually be admitted* | Phases 6 to 8 |

**Relevant regimes, fixed in advance [Proposed]:** the three frozen load bands at two cost weights, the spec's reference of 100,000 ms/$ and a higher-cost 1,000,000 ms/$. These six are the only ones that count. Without this limit, the sweep up to 30 million ms/$ could almost always find *some* weight where a predictor looks useful.

**How usefulness is checked:** estimate group rates on some conversations and score the decisions on others, so that a group is not rewarded for noise. Report the expected gain in ms per offered turn with its interval.

| Result | Action |
|---|---|
| Both tracks supported | Full plan |
| Load only | Skip the fused model. Use one calibrated reuse rate as p, and let B, W and the contention terms vary with load |
| Reuse is predictable, but not useful in any of the six regimes | Report it. Do not build the fused model; use a constant reuse rate |
| Predictor only | Build the model, and use pooled contention terms unless later data supports more |
| Neither, with intervals narrow enough to rule both out | Keep the best simple policy, and report that |
| Neither, but intervals still wide | Undecided. Expand the pilot before dropping a track |
| Few invalidations in natural calls | Add overlap and correction cohorts, and keep their results separate |

Two cautions on the load track:

- The capacity rule already blocks drafts when no slot is free, and every policy has it. Load adaptation counts only if it improves on that guard.
- If p is the same everywhere, the fixed 0.8 rule becomes always-draft or never-draft. It is then not a separate baseline.

### Phase 4. Corpus, splits and manifest

1. Ingest the approved sources, preserving separate channels.
2. Remove the pilot recordings, and any speakers that can be matched to them.
3. Remove duplicate audio. Link conversations that share a speaker, and assign whole linked groups to one partition **before** extracting pauses. If speaker IDs are missing, group by conversation and disclose it.
4. Fill the partitions:

   | Partition | Spec hours | If the full corpus is granted [Proposed] |
   |---|---|---|
   | Reuse training | 20 | 20, more if invalidations are sparse |
   | Policy fitting | 8 | 8 or more |
   | Calibration | 4 | 4 or more |
   | Development validation | 4 | 4 or more |
   | Locked evaluation | 12 | **50 or more** |

5. Check yield against the pilot. Training needs at least 500 invalidations and 500 survivors; calibration needs 100 of each. Both imply at least **25 invalidations per hour** at the spec's hours. Otherwise use `500 / rate` and `100 / rate`.
6. Collect consented mock calls covering flights, dates, repairs, accents, long pauses and interruptions. Split speakers *and* scenario families. Keep a separate scripted challenge set with known final intent. Size it from the measured disagreement rate (§4, finding 3).
7. Manifest fields: source, rights, duration, speaker group, scenario, split, eligible pauses, invalidations and file hash.
8. Keep LiveKit isolated in its own folder, to be read only by the final evaluation script.
9. Reserve part of the locked set, untouched, for the final ship comparison in Phase 11.

**Freeze 1:** hash the manifest. The locked partition is not opened again until Phase 10.

### Phase 5. Reuse model

*Runs in full only if Gate 2 supports the reuse-predictor track. Otherwise do steps 2, 5 and 6 for a single calibrated rate.*

1. **Pretrain.** Extract Whisper Tiny features from the English Smart Turn clips and train an audio projection on `endpoint_bool`. The playback gate stays separate and unchanged.
2. **Make labels.** Replay the training and calibration audio with drafting forced. Positive means the gate actually consumed the draft or its valid in-flight continuation. Cancelled or rejected drafts are negative. Capacity rejections are recorded separately and are not labels.
3. **Inputs, all available at 200 ms.** Audio features, MiniLM embedding of the partial text, recent transcript edits and queue depth. An automated test truncates the audio at the decision time and confirms the features are identical.
4. **Train** the fused classifier. Compare it with a constant rate, the stable-versus-revised rule and logistic regression on a few features.
5. **Calibrate** with temperature scaling on the calibration partition only.
6. **Report** Brier score, log loss, ten-bin calibration error and reliability diagrams, before and after calibration, by load and source.
7. **Missed-reuse audit.** Generate one offline reply per final turn and per distinct partial prompt. Compare after NFC and whitespace normalization, and review 50 matches and 50 mismatches by hand. This never authorizes playback.

If the fused model does not beat the simple baselines, use the simplest one and say so. Changing the recognizer, finalization rule, generator or cancellation rules means repeating steps 2, 5 and 6.

### Phase 6. Loss accounting and paired replay

1. **Loss per offered turn [Spec]:** response delay in ms + λ × compute dollars. Delay is capped at 5,000 ms, and that value applies once for a timeout, drop, premature playback or wrong answer. A premature confirmation cancelled before any audio does not trigger it (§7). Compute is always included.
2. Store milliseconds and dollars **separately**, so any λ can be applied later without rerunning.
3. Split measured busy time across jobs by tokens processed per step, and reconcile it to the device total. Report the actual bill, including idle time, separately.
4. **Paired branches.** Match audio, arrivals, network delay, seeds, queue, cache state and hardware. Force each action once, keep the named continuation policy, finish the trace and drain the queues.
5. Record focal gain and background change for each pair. Report unmatched pairs.
6. **Hardware first.** Start with about 200 pairs per set at the reference weight. Use the measured spread to decide whether more are needed.
   - **Consider a simulator only if** the required pairs exceed the approved GPU budget *and* fewer pairs or a narrower claim would not answer the question. It would be a separate decision for you.
   - **If built, validate it by the cost of its mistakes, not agreement rate:**
     - Utility lost, measured on hardware, by following the simulator's preferred action. Report the mean and the worst 10% of states.
     - Errors in each contention term separately (draft reused, draft discarded), by load band.
     - 95% intervals for the paired simulator-minus-hardware error.
   - Set the tolerances before validating. Action agreement is reported, but is never a pass condition. Locked evaluation always runs on hardware.
7. **Tests:**
   - Focal gain minus background displacement equals the total difference, within rounding.
   - Pairs with the same action on both sides show near-zero mean displacement.
   - The spec's arithmetic is reproduced. I recomputed its table and it is correct (13.04% and 4.76% thresholds, and all six weights).
8. Measure the variance of paired differences and publish the achievable precision (§4, finding 4).

### Phase 7. Controllers and cost-weight sweep

1. Implement the seven policies: WAIT, always-draft, fixed 0.8, A (pooled displacement), B (zero reuse displacement), C (two conditional estimates) and LightGBM.
2. The analytical decision **[Spec]**:

   ```
   ΔU = p · (B − C_shift) − (1 − p) · (W + C_full)
   ```

   | Term | Meaning |
   |---|---|
   | p | Calibrated chance that the draft is used |
   | B | Focal loss saved when it is used |
   | W | Extra focal loss when it is discarded |
   | C_shift | Change in all other turns' loss when it is used |
   | C_full | Change in all other turns' loss when it is discarded |

   Draft only if ΔU > 0 and capacity allows. Wait on ties, invalid inputs or a missed scoring deadline. Keep signs as measured and never clip the threshold.
3. Collect pairs under the 0.8 rule. Fit **C₀** and **L₀** on exactly the same pairs. Estimate terms by queue depth, prompt length and recent service time; pool sparse cells and report support.
4. Sweep λ over zero, log-spaced points from 10,000 to 30 million ms/$, and the 100,000 reference. Extend or refine until the switching region is covered, or report that none exists.
5. For each load and λ, publish distributions of p and valid thresholds, proposed and admitted draft rates, pairwise disagreement and capacity overrides. Flag a policy as effectively constant if one action covers at least 95% of opportunities.
6. Select three weights: the reference, the point nearest a 50% draft rate, and a high-cost extreme.
7. Record the spec's prediction: at light load and the reference weight, C and the learned controller should approach always-draft, with at most 5% pairwise disagreement counted as convergence.

**Freeze 2:** the three weights and the prediction. Load bands were already fixed at Freeze 0.

### Phase 8. Symmetric refresh

Repeat for each of the three weights, starting with the reference weight and checking its cost and spread before the other two. Use equal pair counts, load strata, fitting budgets and splits for both families.

1. **Fixed-state check.** Re-branch the common states using C₀, then L₀, for later decisions.
2. **Own-policy collection.** Run C₀ and L₀ from the start on matched arrivals, sample visited states, and branch with each as its own continuation.
3. **Update.** Refit all C terms to get **C₁**. Refit utility to get **L₁**. The reuse predictor stays frozen; monitor its calibration.
4. **Validate** C₀ vs C₁ and L₀ vs L₁ on the same states and full traces.
5. **Cross-check.** Refit both on an equal mixture of C₀ and L₀ pairs, and evaluate under both continuations.
6. **Stability [Spec].** The upper 95% limit on action disagreement is below 2%, *and* the 95% interval for utility change is within ±5 ms per offered turn. Even zero disagreements need about 183 independent decisions to pass the first part.
7. If either family fails, refresh **both**, up to three passes in total. Then use the last pass and document the instability. Any C₂/L₂ or C₃/L₃ joins the Phase 10 matrix.
8. **Choose the best simple policy** on development data only, from WAIT, always-draft and fixed 0.8. Choose the best adaptive controller the same way. If the best simple policy is WAIT, the two Phase 11 comparisons become one.

**Freeze 3:** the chosen simple policy and adaptive controller, all other controllers, prompts, hardware, prices, deadlines, schedules and analysis code.

### Phase 9. Regret and global check

1. Build one locked bank of states, balanced between the two families.
2. Score every candidate under both final continuations. Publish each, their equal-weight mean, and the 0.8 continuation as sensitivity.
3. Regret = `max(U_wait, U_draft) − U_chosen`, averaging repeats *before* taking the maximum, reported per 1,000 decisions. Separate missed opportunities from unnecessary drafts.
4. Compute paired 95% intervals by resampling whole speaker or trace groups.
5. **Global check.** On deterministic traces with at most eight decisions, enumerate all sequences (up to 256), recomputing queues, cache and feasibility each time. Report local sum minus global gap. On hardware, one 1-minute trace with eight decisions takes 4.3 h, so use mostly six-decision traces (64 sequences, about 1.1 h).
6. Turn batching and prefix caching off in turn, and record batch sizes and cache hits.

### Phase 10. Locked evaluation

1. Open the locked partition once, on hardware, with frozen code.
2. **Quality and utility track.** Held-out conversations with natural pauses at 1, 5, 10 and 20 streams, then more until queues keep growing. Use matched traces for every policy.
3. **Capacity track.** Five 30-minute runs with different offsets, schedules and seeds. Audio may repeat, so report unique hours, replay factor and cache handling. Repeats are system variation, not new conversations.
4. **Burst test.** A 5× arrival burst for 30 seconds.
5. **Time needed.** WAIT, always-draft and 0.8 do not depend on λ. A, B, C₀, C₁, L₀ and L₁ do, at three weights, giving 21 configurations:
   - Quality: 21 × 5 loads × 5 runs × 6 min = **52.5 h**. This becomes 262.5 h with 30-minute runs, so lengthen only the 20-stream runs if time is short.
   - Endurance at one load: 21 × 5 × 30 min = **52.5 h**.
   - Total: **105 h**. Each extra refreshed pair, such as C₂ and L₂, adds 6 configurations and **30 h**: 135 h with one, 165 h with two.
   - Bursts, cache on/off comparisons and reruns are extra.
6. **Report:** p50, p95 and p99 time to first audio, premature confirmations, premature playbacks and successful cancellations per hold, successful turns per second, stale replies, invalidations, drops, timeouts, wasted tokens, GPU-seconds, queue depth, utility and cost per 1,000 successful turns. Include calibration within 0.05 of each threshold.
7. Run the LiveKit benchmark once for the gate's pause decisions, by cohort. Use LiveKit's load tool for session checks only.
8. Keep natural, overlap-heavy and scripted results separate. State mixture weights for any pooled number.

### Phase 11. Release decision and report

Run WAIT, the chosen simple policy and the chosen adaptive controller on the reserved fresh traces, at the reference weight. Make two comparisons, in this order.

1. **Value of speculation:** best speculative policy vs WAIT. This is the spec's release test. A policy may ship only if **all** of these hold:

   | Requirement | Limit |
   |---|---|
   | Stale playback | None |
   | Scripted calls | Uses the final destination and date or asks for a missing detail; audio starts within 2 s of the true endpoint |
   | Cutoffs (premature playback) vs WAIT | Worse by at most 0.5 percentage points |
   | Task success vs WAIT | Worse by at most 0.5 percentage points |
   | Full-run utility gain | Paired 95% interval entirely above zero |

2. **Value of intelligence:** best adaptive controller vs the chosen simple policy. **[Proposed]** addition to the spec. Report the paired difference and interval for utility and latency, by load.

   | Result | Conclusion |
   |---|---|
   | Interval entirely above zero | The adaptive controller adds value. State how much |
   | Interval includes zero | Added value not shown. **Ship the simple policy** if it passes the release test, and state the smallest gain we could have detected |
   | Interval entirely below zero | The simple policy is better |

   A small gain is hard to prove. Detecting 5 ms with 80% power needs about 3,100 independent turns if paired differences have a 100 ms standard deviation, and 12,600 at 200 ms. Set the smallest gain worth its complexity before Freeze 3.
3. If nothing passes the release test, keep WAIT. If quality is unresolved because the sample is too small, withhold release and say that is the reason.
4. Publish reference and sensitivity results together, including ties, failed predictions and deviations.
5. Archive the required records: manifest, timestamps, revisions, trace IDs, occupancy, cache hits, cancellation timing, both action outcomes, prices, seeds, refresh history and scorecards.

---

## 7. Gaps in the spec and my defaults

All **[Proposed]**. They are recorded in `reports/protocol.md` before Phase 2.

| Gap | Default |
|---|---|
| What counts as a prompt change? | Any difference after NFC and whitespace cleanup, including punctuation. Report punctuation-only changes separately |
| What is the true endpoint? | End of the caller's last word from the best available alignment, with a hand-checked sample to measure its error |
| What counts as ending a turn too early? | Three separate events, defined in the table below |
| What prompt is used on human-to-human calls? | A fixed system prompt plus earlier turns from both speakers, using only text available by that moment |
| "Incorrect answer" on natural calls | Not scored, because no correct answer exists. Scored only on calls with a known goal |
| Recorded callers cannot react to our assistant | Stated as a limitation. Results describe replayed calls |
| Speech resumes close to confirmation | At runtime, whichever event is *available* first wins, and an exact tie goes to resumption. Evaluation uses the actual time, so a late detection counts as a premature confirmation |
| Unit for confidence intervals | Speaker-linked group, or conversation if speaker IDs are missing |

**Ending a turn too early: three events**

| Event | Definition | 5,000 ms penalty? |
|---|---|---|
| Premature confirmation | The gate confirmed while the caller was still completing their turn | No, not by itself |
| Premature playback | The assistant's audio actually started before the caller had completed their turn | **Yes, once** |
| Successful cancellation | A premature confirmation happened, but was cancelled before any audio reached the caller | No. Its wasted compute is still charged |

- **Automatic proxy.** Flag a possible premature confirmation when the caller had already resumed but was detected late, or resumes within 2 s of confirmation before the other person takes a real turn. Backchannels such as "mm-hm" are not turns.
- **Known weakness.** The 2 s rule can mistake a legitimate follow-up question for an interrupted turn.
- **Manual audit [Proposed].** Listen to 50 flagged and 50 unflagged confirmations, chosen at random across conversations, or all if fewer. Report how often the proxy is wrong in each group, and correct the published rates for it.
- **Release limit.** The "cutoffs" limit in Phase 11 uses premature playback, because that is what the caller hears. Premature confirmations are reported beside it.
- **Why this matters for HalfBeat.** A ready draft starts speaking sooner, which leaves less time to cancel. Drafting can therefore raise premature playback even though every policy uses the same frozen gate.

---

## 8. GPU-hour budget

All **[Proposed]** estimates, using 2 minutes per pair. Update them with Phase 3 timings before Gate 2.

| Item | Basis | Hours |
|---|---|---|
| Phase 3 pilot | 3 loads × 100 pairs = 10 h, about 2 h for load bands, 3 h for setup and tests | 15 |
| Phase 5 labels and training | 28 stream-hours at 4 streams = 7 h, plus training | 15 |
| Phases 7 and 8 fitting | 13 sets × 200 pairs, one refresh, 3 weights | 90 |
| Fitting one extra refresh, if needed | 6 more sets × 200 pairs | 40 |
| Phase 8 validation and cross-check | Allowance | 40 |
| Phase 9 regret bank | 100 states × 3 continuations × 3 repeats, reference weight | 30 |
| Phase 9 global check | 5 six-decision traces × 3 batching/cache settings | 16 |
| Phase 10 locked evaluation | 105 h, plus 30 h for one extra refresh | 135 |
| Bursts, cache comparisons, ablations | Allowance | 15 |
| Phase 11 final comparison | 3 policies × 5 runs × 30 min | 8 |
| **Subtotal** | | **404** |
| **With 20% contingency** | | **about 485** |

- **If Gate 1 fails,** its hardware check uses at most 2 h of the pilot's 15.
- **Release in stages:** 15 h before Phase 3, and the rest only after Gate 2.
- **Largest uncertainty:** with 1,000 pairs per set instead of 200, fitting alone rises from about 87 h to 433 h.
- **A second extra refresh** adds about 70 h: 40 h of fitting and 30 h of evaluation.
- **If the budget runs short,** cut in this order and log each cut as a deviation: ablations, endurance runs away from the reference weight, then the high-cost weight. Never cut the Phase 11 comparisons.

---

## 9. Main risks

| Risk | Early sign | Response |
|---|---|---|
| Text generation is already so fast that drafting saves little | Phase 2 bound, Phase 3 B | Stop at a gate and publish the negative result |
| Always-draft wins almost everywhere | Low discard cost, high survival | Report it. The spec treats this as informative |
| Finalization rule drives the result | Large gap in a later sensitivity run | The rule was chosen on accuracy first, so keep it and report the sensitivity |
| Data access refused | No reply after the request | Use consented recordings and narrow the claims |
| Too few speakers or mock calls | Manifest counts | Collect more, or withhold the release claim |
| Too few hardware pairs for a clear answer | Phase 3 spread of paired differences | Add pairs, narrow the claim, or propose the simulator |
| Adaptive controller barely beats the simple policy | Small gap on development data | Report it as the result, and ship the simple policy |
| GPU shared or replaced mid-project | Timing drift in a daily fixed benchmark | Dedicated machine; rerun affected comparisons |
| Faster replies leave less time to cancel, so callers hear more interruptions | Premature playback rises vs WAIT while premature confirmations do not | Report it per policy. The release limit applies |
| Drafting slows the recognizer or gate, changing cutoffs | Gate timing differs between policies | Run them on separate resources and log their timing |

---

## 10. Working rules

- Stop for your review at Gates 1 and 2, at each freeze, and before opening the locked set.
- Report independent speaker and conversation counts beside every pause count.
- Stop or drop a track only when the interval rules out a useful effect, never because the pilot was too small.
- Never describe an underpowered comparison as "no difference". State the smallest effect it could have detected.
- Save raw logs first and compute summaries from them, so every number can be traced.
- Log any deviation from the spec **before** interpreting the affected result.
- You make all commits, including those that timestamp each freeze.

---

## 11. Where each spec section is covered

| Spec section | Plan |
|---|---|
| 1.1 Time available to save | Phases 1, 2 and 3 |
| 1.2 Predictability of reuse | Phase 2 |
| 1.3 Proceed, change or stop | Gates 1 and 2 |
| 2 Corpus and splits | Phases 0 and 4; load tracks in Phase 10 |
| 3 Runtime and model | Phases 1, 3 and 5 |
| 4 Utility and sweep | Phases 6 and 7 |
| 5 Paired replay and refresh | Phases 6 and 8 |
| 6 Regret and global check | Phase 9 |
| 7 Benchmark and release | Phases 10 and 11 |

---

## 12. Revision record

| Review point | Change |
|---|---|
| Gate 2 could stop a useful project | Predictor and load tracks judged separately; stopping requires the *upper* limit to be small. Gate 1 now follows the same logic |
| Final test compared only with WAIT | Second comparison against the best simple policy |
| Simulator scope | Hardware first; the simulator is a fallback, validated by the cost of its mistakes |
| Timing causality | Actual, available and action times kept separate; late-detection tests added; the old tie rule in §7 corrected |
| Finalization could inflate reuse | Chosen on accuracy and latency, frozen before survival is calculated |
| GPU budget too low (round 1) | Full budget added, including later refreshes and Phase 9, which neither version had costed |
| Finalization rule left room for judgement (round 2) | Strict order with exact ties only; uncertainty reported separately |
| Gate 1's bound is not a true ceiling | A failure is provisional until a small hardware check |
| Gate 2 confused predictable with useful | The predictor track must also show a benefit in one of six prespecified regimes; groups fixed before survival is examined |
| 2 s rule could mislabel follow-up questions | Three separate events, penalty only for premature playback, and a manual audit |
| Load bands undefined | Set by WAIT-only calibration at Freeze 0, before any policy comparison |

---

## 13. First actions

1. **You:** check and approve this revision, and submit the Open Yap and otoSpeech requests. Record about 60 scripted lines for Phase 2, part A; I will write the script.
2. **Me, after approval:** set up the environment, write the protocol file, and build and test the replay harness (Phases 0 and 1).
3. **Me:** choose the finalization rule, then run the one-hour CPU screen on this Mac and bring you the Gate 1 result. This needs neither the access requests nor a GPU.

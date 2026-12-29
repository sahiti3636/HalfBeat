"""Labels computed after a run. This is the only place that may use actual times."""
import re

WEAK_LAST_WORDS = set("""um uh er erm ah hmm mm like so well you know
and but or nor because cause if when while although though since unless until that than whether as
of to in on at by for from with about into onto over under after before between through during without within against
a an the""".split())


def words(text):
    return re.findall(r"[\w']+", text.lower().replace("\u2019", "'"))


def other_turns(transcript, start_ms, end_ms, min_words=3, gap_ms=700):
    """Start times (ms from the excerpt start) of real turns by the other person."""
    runs = []
    for w in transcript:
        s, e = w["start"] * 1000 - start_ms, w["end"] * 1000 - start_ms
        if e < 0 or s > end_ms:
            continue
        if runs and s - runs[-1][1] < gap_ms:
            runs[-1][1:] = [e, runs[-1][2] + 1]
        else:
            runs.append([s, e, 1])
    return [s for s, _, n in runs if n >= min_words]


def candidates(log, end_ms=float("inf"), other_words=()):
    """One row per pause that reached the 200 ms callback. other_words: [(start_ms, end_ms)]."""
    by = {}
    for r in log.records:
        by.setdefault((r["event"], r["pause"] if r["pause"] is not None else ("turn", r["turn"])), r)
    decodes = {}
    for r in log.of("decode"):
        decodes.setdefault(r["turn"], []).append(r["t_available"])
    texts = {}
    for r in log.of("transcript"):
        texts.setdefault(r["turn"], []).append(r)
    rows = []
    for o in log.of("draft_opportunity"):
        t, k, now = o["turn"], o["pause"], o["t_action"]
        stop, resumed, conf, inv = (by.get((e, k)) for e in ("pause_started", "pause_resumed", "confirmed", "draft_invalidated"))
        ready, cut = by.get(("prompt_ready", ("turn", t))), by.get(("reply_interrupted", ("turn", t)))
        if not conf:
            ready = cut = None                                    # they belong to a later pause of this turn
        resolved = min([r["t_action"] for r in (resumed, conf, inv) if r], default=float("inf"))
        if not o["eligible"]:
            out = "ineligible"
        elif resolved > end_ms:
            out = "unresolved"
        elif inv:
            out = inv["reason"]
        elif ready and ready["draft_survived"] and ready["draft_pause"] == k:
            out = "survives"
        elif cut:
            out = "resumed_after_confirmation"
        else:
            out = "unresolved"
        last = [d for d in decodes.get(t, []) if d <= now][-1:]
        edit = next((r for r in texts.get(t, []) if last and r["t_available"] == last[0]), None)
        a, b = (words(edit["previous"]), words(edit["text"])) if edit else ([], [])
        w = words(o["text"])
        until = min([r["t_action"] for r in (resumed, ready, cut) if r], default=float("inf"))
        rows.append(dict(
            turn=t, pause=k, outcome=out, path=conf["path"] if conf else None, late_ms=o["late_ms"], missed=o["missed"],
            lead_ms=ready["t_action"] - now if ready else None,
            confirm_ms=conf["silence_ms"] if conf else None,
            detect_ms=stop["t_available"] - stop["t_actual"],
            flag_continues=bool(resumed or (cut and not ready)),      # after the final text, new speech is the next turn
            flag_revised=any(now < r["t_action"] <= until for r in texts.get(t, [])),
            punctuation_only=bool(inv and inv["reason"] == "recognizer_revises" and words(inv["draft_text"]) == words(inv["new_text"])),
            overlap=any(s < stop["t_actual"] + 200 and e > stop["t_actual"] - 1000 for s, e in other_words),
            groups=dict(word_changed=b[:len(a)] != a, sentence_end=o["text"].rstrip().endswith((".", "?", "!")),
                        weak_last_word=bool(w) and w[-1] in WEAK_LAST_WORDS, under_4_words=len(w) < 4,
                        earlier_pause=o["pauses_in_turn"] > 1)))
    return rows


def sweep(log, trigger, end_ms=float("inf")):
    """What a single draft per pause would have done with another trigger. Drafts are shadows, so the logged
    pauses, transcripts and confirmations do not depend on when they start.
    trigger: ms after speech stops, or 'ready' (200 ms or the first partial covering the speech, if later)."""
    get = lambda e, k="pause": {r[k]: r for r in log.of(e)}
    resumed, conf, ready, cut = get("pause_resumed"), get("confirmed"), get("prompt_ready", "turn"), get("reply_interrupted", "turn")
    texts, dec = log.of("transcript"), log.of("decode")
    rows = []
    for p in log.of("pause_started"):
        k, t, stop = p["pause"], p["turn"], p["t_actual"]
        if trigger == "ready":
            covering = [d["t_available"] for d in dec if d["turn"] == t and d["t_actual"] >= stop and d["t_available"] >= p["t_available"]]
            if not covering: continue
            at = max(stop + 200, min(covering))
        else:
            at = max(stop + trigger, p["t_available"])
        close = min([r[k]["t_action"] for r in (resumed, conf) if k in r], default=float("inf"))
        if at >= close or close > end_ms: continue                  # the pause ended first, or its end was not recorded
        mine = [r for r in texts if r["turn"] == t]
        text = next((r["text"] for r in reversed(mine) if r["t_action"] <= at), "")
        if not text: continue
        final = ready.get(t) if k in conf else None
        change = next((r["t_action"] for r in mine if r["t_action"] > at), float("inf"))
        exact = bool(final) and change > final["t_action"]
        over = [change, resumed[k]["t_action"] if k in resumed else float("inf"), cut[t]["t_action"] if k in conf and t in cut else float("inf")]
        rows.append(dict(turn=t, pause=k, path=conf[k]["path"] if k in conf else None, exact=exact,
                         loose=bool(final) and words(final["text"]) == words(text),
                         lead_ms=final["t_action"] - at if final else None, ran_ms=min(over) - at))
    return rows


def turn_endings(log, proxy_ms=2000, other_turns=()):
    """One row per confirmation. other_turns: start times (ms) of real turns by the other person,
    counted from the moment the caller's pause began."""
    rows = []
    stops = {r["pause"]: r["t_actual"] for r in log.of("pause_started")}
    starts = sorted((r["t_actual"], r["t_available"], r["call"]) for r in log.of("turn_started"))
    for c in log.of("confirmed"):
        t = c["t_action"]
        nxt = next((s for s in starts if s[2] == c["call"] and s[1] >= t), None)
        cut = log.of("reply_interrupted", call=c["call"], turn=c["turn"])
        late = bool(nxt and nxt[0] <= t)
        other = any(stops.get(c["pause"], t) < o < nxt[0] for o in other_turns) if nxt else False
        proxy = late or bool(nxt and nxt[0] - t <= proxy_ms and not other)
        play = log.of("playback_started", call=c["call"], turn=c["turn"])
        audio = bool(play and nxt and (not cut or cut[0]["audio_had_started"]))
        rows.append(dict(call=c["call"], turn=c["turn"], pause=c["pause"], path=c["path"], late_detection=late,
                         premature_confirmation=proxy, premature_playback=proxy and audio,
                         successful_cancellation=proxy and bool(cut) and not audio))
    return rows


def causality_violations(log):
    """Records whose action precedes the moment the information was available."""
    return [r for r in log.records
            if r["t_available"] is not None and r["t_action"] is not None and r["t_action"] < r["t_available"]]

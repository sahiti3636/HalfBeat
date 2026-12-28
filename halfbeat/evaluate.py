"""Labels computed after a run. This is the only place that may use actual times."""


def turn_endings(log, proxy_ms=2000, other_turns=()):
    """One row per confirmation. other_turns: start times (ms) of real turns by the other person."""
    rows = []
    starts = sorted((r["t_actual"], r["t_available"], r["call"]) for r in log.of("turn_started"))
    for c in log.of("confirmed"):
        t = c["t_action"]
        nxt = next((s for s in starts if s[2] == c["call"] and s[1] >= t), None)
        cut = log.of("reply_interrupted", call=c["call"], turn=c["turn"])
        late = bool(nxt and nxt[0] <= t)
        other = any(t < o < nxt[0] for o in other_turns) if nxt else False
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

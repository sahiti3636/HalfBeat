"""Whole loop on a simulated clock with scripted voice activity."""
import pathlib
import numpy as np
import pytest
import yaml
from halfbeat.evaluate import causality_violations
from halfbeat.events import EventLog
from halfbeat.harness import Harness, SimWorker

CFG = yaml.safe_load(open(pathlib.Path(__file__).parents[1] / "configs/runtime.yaml"))
W = 32


def scripted(voiced):
    """voiced: [(first_window, last_window_exclusive)]"""
    def make(_):
        i = iter(range(10 ** 9))
        return lambda w: 0.9 if any(a <= k < b for k in [next(i)] for a, b in voiced) else 0.0
    return make


def run(voiced, secs=6, rule="redecode", text=None, asr_ms=40, score=0.9, calls=("a",), vads=None, seen=None):
    def asr(clip, prefix):
        if seen is not None:
            seen.append(len(clip))
        return [(text(clip) if text else "hello there", len(clip) / 16000)]
    log = EventLog()
    x = {c: np.zeros(secs * 16000, np.float32) for c in calls}
    vad = (lambda n: scripted(vads[n])(n)) if vads else scripted(voiced)
    Harness(x, CFG, log, vad, SimWorker(asr, asr_ms), SimWorker(lambda a: score, 15), rule, realtime=False).run()
    assert not causality_violations(log)
    return log


def test_triggers_at_known_times():
    log = run([(10, 50)])                         # last voiced frame ends at 50*32 = 1600 ms
    assert log.of("pause_started")[0]["t_actual"] == 50 * W
    assert log.of("draft_opportunity")[0]["t_action"] == 1800
    assert log.of("gate_started")[0]["t_action"] == 1900
    c = log.of("confirmed")[0]
    assert c["path"] == "fast" and c["t_action"] == 1915


def test_fallback_time():
    c = run([(10, 50)], score=0.2).of("confirmed")[0]
    assert c["path"] == "fallback" and c["t_action"] == 2800


@pytest.mark.parametrize("rule", ["redecode", "reuse"])
def test_finalization_rules(rule):
    # Text depends on clip length, so a second decode of more audio changes the prompt.
    log = run([(10, 50)], rule=rule, text=lambda c: f"n{len(c) // 1600}")
    assert log.of("prompt_ready")[0]["draft_survived"] is (rule == "reuse")


def test_reuse_waits_when_no_decode_covers_the_last_word():
    log = run([(10, 50)], rule="reuse", asr_ms=700, text=lambda c: f"n{len(c) // 1600}")
    r = log.of("prompt_ready")[0]
    assert r["t_action"] > log.of("confirmed")[0]["t_action"] and r["t_actual"] >= 1600


def test_calls_do_not_share_state():
    alone = run([(10, 50)])
    both = run(None, calls=("a", "b"), vads={"a": [(10, 50)], "b": [(20, 90), (100, 130)]})
    key = lambda log: [(r["event"], r["turn"], r["pause"], r["t_actual"]) for r in log.records
                       if r["call"] == "a" and r["event"] in ("turn_started", "pause_started", "draft_opportunity", "gate_started")]
    assert key(alone) == key(both)
    # b confirms at 3195 ms and speaks again at 3200 ms, so it has two turns, numbered from 0.
    assert [r["turn"] for r in both.of("turn_started", call="b")] == [0, 1]


def test_long_turn_commits_and_bounds_decode_window():
    seen = []

    def asr(clip, prefix):
        seen.append(len(clip) / 16000)
        n = max(1, int(len(clip) / 16000 // 5))
        return [(f" s{i}", (i + 1) * 5) for i in range(n)]
    log = EventLog()
    Harness({"a": np.zeros(70 * 16000, np.float32)}, CFG, log, scripted([(10, 2000)]), SimWorker(asr, 40),
            SimWorker(lambda a: 0.9, 15), "redecode", realtime=False).run()
    assert max(seen) < 30 and log.of("confirmed")


def test_simulated_replay_is_identical():
    assert run([(10, 50), (56, 90)]).records == run([(10, 50), (56, 90)]).records


def test_gate_clip_ignores_timer_jitter():
    """The clip ends at the scheduled mark even if later audio has already arrived."""
    clips = []
    for late in (0, 45):
        log = EventLog()
        h = Harness({"a": np.zeros(4 * 16000, np.float32)}, CFG, log, scripted([(10, 50)]),
                    SimWorker(lambda c, p: [("hi", 1.0)], 40), SimWorker(lambda a: clips.append(len(a)) or 0.9, 15),
                    "redecode", realtime=False)
        real = h.timer
        h.timer = lambda at, n, p, k, real=real, h=h, late=late: h.loop.at(
            at + late, 2, lambda now: h.c[n]["ctl"].timer(p, k, at, now))
        h.run()
        assert log.of("gate_started")[0]["late_ms"] == late
    assert clips[0] == clips[1]

"""Controller timing, driven directly so actual and available times can be set exactly."""
import heapq
import itertools
import pytest
from halfbeat.evaluate import causality_violations, turn_endings
from halfbeat.events import EventLog
from halfbeat.turns import CallController, canonical

CFG = dict(draft_ms=200, gate_ms=300, fallback_ms=1200, gate_threshold=0.5, missed_trigger_late_ms=50)


class Sim:
    """Heap driven. Inputs at the same time are ordered: speech, results, timers."""

    def __init__(self, score=0.9, gate_ms=0, final_ms=0, reply=None, call="a"):
        self.h, self.n, self.log = [], itertools.count(), EventLog()
        self.score, self.gate_ms, self.final_ms, self.reply = score, gate_ms, final_ms, reply
        self.stopped, self.cancelled = [], []
        self.c = CallController(call, CFG, self.log, self)
        self.speak(0, 0)
        self.at(500, 1, lambda t: self.c.transcript(0, "book a flight", 500, t))
        self.at(1000, 0, lambda t: self.c.speech_stopped(1000, t))      # pause clock starts at 1000

    def at(self, t, p, f): heapq.heappush(self.h, (t, p, next(self.n), f))
    def speak(self, actual, delay): self.at(actual + delay, 0, lambda t: self.c.speech_started(actual, t))
    def timer(self, at, call, pause, kind): self.at(at, 2, lambda t: self.c.timer(pause, kind, at, t))
    def start_gate(self, call, pause, scheduled, now): self.at(now + self.gate_ms, 1, lambda t: self.c.gate_scored(pause, self.score, t))
    def cancel_generation(self, call, turn, now): self.cancelled.append((turn, now))
    def stop_playback(self, call, turn, now): self.stopped.append((turn, now))

    def start_finalize(self, call, turn, lv, now):
        def done(t):
            self.c.transcript(turn, "book a flight", now, t, True)
            if self.reply is not None:
                self.at(t + self.reply, 2, lambda t2: self.c.playback_started(turn, t2))
        self.at(now + self.final_ms, 1, done)

    def run(self):
        while self.h:
            t, _, _, f = heapq.heappop(self.h)
            f(t)
        assert not causality_violations(self.log)
        return self.log


@pytest.mark.parametrize("delay", [0, 21, 64])
@pytest.mark.parametrize("resume", [199, 250, 299, 301, 1199])
@pytest.mark.parametrize("path", ["fast", "fallback"])
def test_resume_matrix(resume, delay, path):
    s = Sim(score=0.9 if path == "fast" else 0.1)
    s.speak(1000 + resume, delay)
    log = s.run()
    confirm_at = 300 if path == "fast" else 1200
    first = log.of("confirmed", pause=0)
    # The action follows the time the resumption became available...
    assert bool(first) == (resume + delay > confirm_at)
    assert bool(log.of("pause_resumed", pause=0)) == (not first)
    assert bool(log.of("draft_opportunity", pause=0)) == (resume + delay > 200)
    # ...and the label follows the time it actually happened.
    if first:
        assert first[0]["path"] == path and first[0]["silence_ms"] == confirm_at
        assert turn_endings(log)[0]["late_detection"] == (resume <= confirm_at)
        assert turn_endings(log)[0]["premature_confirmation"]


def test_exact_tie_goes_to_resumption():
    s = Sim()
    s.speak(1300, 0)
    assert not s.run().of("confirmed", pause=0)


@pytest.mark.parametrize("delay,used", [(10, False), (80, True)])
def test_resume_while_gate_is_running(delay, used):
    s = Sim(gate_ms=65)                       # gate runs 1300 -> 1365
    s.speak(1310, delay)
    log = s.run()
    assert log.of("gate_scored")[0]["used"] is used
    assert bool(log.of("confirmed", pause=0)) is used
    if not used:
        assert log.of("pause_resumed")[0]["gate_running"]


def test_late_report_before_audio_is_a_successful_cancellation():
    s = Sim(reply=100)
    s.speak(1290, 40)                         # confirmed 1300, reported 1330, audio due 1400
    row = turn_endings(s.run())[0]
    assert row["late_detection"] and row["successful_cancellation"] and not row["premature_playback"]
    assert not s.log.of("playback_started", turn=0) and not s.stopped


def test_late_report_after_audio_is_premature_playback():
    s = Sim(reply=10)
    s.speak(1290, 40)                         # audio starts 1310
    row = turn_endings(s.run())[0]
    assert row["premature_playback"] and not row["successful_cancellation"]
    assert s.stopped == [(0, 1330)]


def test_followup_after_other_person_speaks_is_not_premature():
    s = Sim()
    s.speak(2500, 0)
    s.run()
    assert turn_endings(s.log)[0]["premature_confirmation"]
    assert not turn_endings(s.log, other_turns=[1800])[0]["premature_confirmation"]


def test_resumed_pause_is_never_a_slow_confirmation():
    s = Sim(score=0.1)
    s.speak(1900, 0)
    s.at(2500, 0, lambda t: s.c.speech_stopped(2500, t))
    log = s.run()
    assert [r["pause"] for r in log.of("confirmed")] == [1]
    assert [r["pause"] for r in log.of("pause_resumed")] == [0]


def test_empty_transcript_is_logged_but_ineligible():
    s = Sim()
    s.h = [e for e in s.h if e[0] != 500]
    heapq.heapify(s.h)
    d = s.run().of("draft_opportunity")[0]
    assert not d["eligible"] and d["reason"] == "empty_transcript"


def test_revert_does_not_revive_a_draft():
    s = Sim(score=0.1)
    s.at(1400, 1, lambda t: s.c.transcript(0, "book a fight", 1100, t))
    s.at(1500, 1, lambda t: s.c.transcript(0, "book a flight", 1100, t))
    log = s.run()
    assert log.of("draft_invalidated")[0]["reason"] == "recognizer_revises"
    assert log.of("prompt_ready")[0]["draft_survived"] is False


def test_unchanged_prompt_survives():
    p = Sim().run().of("prompt_ready")[0]
    assert p["draft_survived"] and p["draft_pause"] == 0


def test_canonical_keeps_punctuation():
    assert canonical(" cafe\u0301  now ") == "caf\u00e9 now"
    assert canonical("Delhi.") != canonical("Delhi")

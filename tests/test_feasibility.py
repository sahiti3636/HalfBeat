import math

import numpy as np

from halfbeat.evaluate import candidates, other_turns, sweep, turn_endings, words
from halfbeat.events import EventLog
from halfbeat.stats import ratio


def log_of(*rows):
    log = EventLog()
    for e, t, k in rows:
        d = dict(k)
        log.add(e, "c", turn=d.pop("turn", 0), pause=d.pop("pause", None), actual=d.pop("actual", t), available=t, action=t, **d)
    return log


def opp(t, text="book it", pause=0, n=1, ok=True):
    return ("draft_opportunity", t, dict(pause=pause, eligible=ok, late_ms=1.0, missed=False, text=text, pauses_in_turn=n))


def stop(t, pause=0): return ("pause_started", t, dict(pause=pause))
def conf(t, pause=0): return ("confirmed", t, dict(pause=pause, path="fast", silence_ms=350.0))
def inv(t, reason, new="Book it."): return ("draft_invalidated", t, dict(pause=0, reason=reason, draft_text="book it", new_text=new))
def ready(t, ok, pause=0): return ("prompt_ready", t, dict(draft_survived=ok, draft_pause=pause if ok else None))


def test_each_outcome():
    a = candidates(log_of(stop(0), opp(200), conf(350), ready(480, True)))[0]
    assert a["outcome"] == "survives" and a["lead_ms"] == 280
    later = candidates(log_of(stop(0), opp(200), conf(350), ready(480, True), ("reply_interrupted", 5000, {})))[0]
    assert later["outcome"] == "survives" and not later["flag_continues"]
    b = candidates(log_of(stop(0), opp(200), inv(300, "recognizer_revises"), conf(350), ready(480, False)))[0]
    assert b["outcome"] == "recognizer_revises" and b["punctuation_only"]
    c = candidates(log_of(stop(0), opp(200), ("pause_resumed", 290, dict(pause=0)), inv(290, "caller_continues")))[0]
    assert c["outcome"] == "caller_continues" and c["path"] is None and c["flag_continues"]
    d = candidates(log_of(stop(0), opp(200), conf(350), ("reply_interrupted", 400, {})))[0]
    assert d["outcome"] == "resumed_after_confirmation"
    assert candidates(log_of(stop(0), opp(200, "", ok=False), conf(350), ready(480, False)))[0]["outcome"] == "ineligible"


def test_outcome_after_the_end_is_unresolved():
    rows = (stop(0), opp(200), conf(350), ready(480, True))
    assert candidates(log_of(*rows), end_ms=300)[0]["outcome"] == "unresolved"
    assert candidates(log_of(*rows), end_ms=400)[0]["outcome"] == "survives"


def test_an_earlier_pause_does_not_borrow_the_later_confirmation():
    rows = candidates(log_of(stop(0), opp(200), ("pause_resumed", 250, dict(pause=0)), inv(250, "caller_continues"),
                             stop(1000, 1), opp(1200, pause=1, n=2), conf(1350, 1), ready(1500, True, 1)))
    assert [r["outcome"] for r in rows] == ["caller_continues", "survives"]
    assert rows[0]["lead_ms"] is None and rows[1]["groups"]["earlier_pause"] and not rows[0]["groups"]["earlier_pause"]


def test_changed_word_ignores_additions_case_and_punctuation():
    def last(prev, new):
        return candidates(log_of(("decode", 50, {}), ("decode", 100, {}), ("transcript", 100, dict(previous=prev, text=new, final=False)),
                                 stop(0), opp(200, new)))[0]["groups"]["word_changed"]
    assert not last("I want", "i want, to go") and last("I want", "I went to")


def test_other_turns_need_three_words():
    w = [dict(start=s, end=s + .2) for s in (10.0, 11.5, 11.8, 12.1, 20.0)]
    assert np.allclose(other_turns(w, 10000, 60000), [1500])


def test_other_person_starting_during_the_pause_is_not_premature():
    def end(other):
        return turn_endings(log_of(("turn_started", 0, {}), stop(1000), conf(2200), ("turn_started", 3000, dict(turn=1))), other_turns=other)[0]["premature_confirmation"]
    assert end(()) and not end((1500,)) and not end((2500,)) and end((900,))


def test_ratio_interval_matches_hand_calculation():
    r, lo, hi, m = ratio([("a", 10, 100), ("b", 30, 100), ("c", 20, 100), ("c", 0, 0), ("d", 20, 100)])
    assert r == .2 and m == 4 and math.isclose(hi - r, 3.182 * math.sqrt(4 / 3 * 200) / 400)
    assert words("Don’t go.") == ["don't", "go"]


def test_sweep_moves_the_trigger_past_a_late_transcript():
    def tx(t, text): return ("transcript", t, dict(previous="", text=text, final=False))
    log = log_of(tx(-100, "book"), stop(0), ("decode", 260, dict(actual=20)), tx(260, "book it"), conf(350), tx(480, "Book it."), ready(480, False))
    log.of("prompt_ready")[0]["text"] = "Book it."
    a, b, c = sweep(log, 200)[0], sweep(log, 275)[0], sweep(log, "ready")[0]
    assert (a["exact"], a["loose"], a["ran_ms"]) == (False, False, 60) and (b["exact"], b["loose"], b["lead_ms"]) == (False, True, 205)
    assert c["lead_ms"] == 220 and sweep(log, 400) == []

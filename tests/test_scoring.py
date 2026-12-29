import json
import pathlib

from halfbeat.scoring import choose, critical, names, normalize, score
from halfbeat.scripted import script_lines

SCRIPT = pathlib.Path(__file__).parents[1] / "reports/recording_script.md"


def test_same_thing_written_differently_is_not_an_error():
    for a, b in [("at four thirty", "at 4:30"), ("six fifteen in the morning", "6.15 in the morning"),
                 ("K seven four two nine", "K7429"), ("four thousand five hundred rupees", "₹4,500"),
                 ("the fourteenth of March", "the 14th of March"), ("eighteen C", "18C"), ("don’t", "do not"),
                 ("eleven twenty", "11:20"), ("the ninth", "the 9th"), ("Twenty-ninth of May", "29th of May"), ("um can I", "Can I")]:
        assert normalize(a) == normalize(b), (a, b)


def test_names_need_a_capital_or_a_star():
    assert names("Book it. Paris is nice, I'm sure.") == set()
    assert names("Book it. *Paris is nice, I think Rohit's in.") == {"paris", "rohit"}
    assert names("Mumbai ... Actually, Delhi.") == {"actually", "delhi"}      # an ellipsis does not end a sentence


def test_critical_errors():
    ref = "Book a flight to Mumbai, not Delhi, on Monday."
    assert critical(ref) == ["mumbai", "not", "delhi", "monday"]
    assert score(ref, ref)["critical_errors"] == 0
    assert score(ref, "book a flight to Mumbai Delhi on Sunday")["critical_errors"] == 2
    assert score(ref, "Book the flight to Mumbai, not Delhi, on Monday.") == dict(words=9, word_errors=1, critical=4, critical_errors=0)
    assert score("I can go", "I cannot go")["critical_errors"] == 1            # made-up negation
    assert score(ref, "")["critical_errors"] == 4


def test_choice_order():
    assert choose(dict(redecode=(3, .2, 400), reuse=(4, .1, 1))) == "redecode"
    assert choose(dict(redecode=(3, .2, 400), reuse=(3, .1, 900))) == "reuse"
    assert choose(dict(redecode=(3, .2, 400), reuse=(3, .2, 1))) == "reuse"
    assert choose(dict(redecode=(3, .2, 1), reuse=(3, .2, 1))) is None


def test_script_has_sixty_lines_each_with_words():
    s = script_lines(SCRIPT)
    assert sorted(s) == list(range(1, 61)) and "[pause]" not in "".join(s.values())
    assert critical(s[21]) == ["mumbai", "delhi"]


def test_recorded_lines_cover_the_script_once_and_do_not_overlap():
    rows = json.load(open(SCRIPT.parent / "scripted_lines.json"))
    assert sorted(n for r in rows for n in r["lines"]) == list(range(1, 61))
    for a, b in zip(rows, rows[1:]):
        assert a["start"] < a["end"] and (a["file"] != b["file"] or a["end"] <= b["start"])
    said = script_lines(SCRIPT)
    assert all(r["changed"] or r["text"] == said[r["lines"][0]] for r in rows)

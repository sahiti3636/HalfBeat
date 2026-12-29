"""Word and critical-entity errors for choosing the finalization rule. Rules are fixed in reports/protocol.md."""
import re
from functools import lru_cache

import jiwer

DAYS = {d + s for d in "monday tuesday wednesday thursday friday saturday sunday".split() for s in ("", "s")}
MONTHS = set("january february april june july august september october november december".split())  # March and May need a capital
NEGATION = set("no not never none nobody nothing nowhere neither nor cannot without".split())
TENS = dict(twenty=2, thirty=3, forty=4, fifty=5, sixty=6, seventy=7, eighty=8, ninety=9)
PRONOUN = {"i", "i'm", "i'd", "i'll", "i've"}


@lru_cache(1)
def _whisper():
    from transformers.models.whisper.english_normalizer import EnglishTextNormalizer
    return EnglishTextNormalizer({})


def normalize(text):
    """Whisper's English normalizer, plus one form for clock times, codes and rupees."""
    t = text.replace("*", "").replace("\u2019", "'")
    t = re.sub(r"(?:₹|\bRs\.?)\s*([\d,]*\d)", r"\1 rupees", t)
    t = re.sub(r"\b(\d{1,2})[:.](\d\d)\b", r"\1\2", t)
    t = re.sub(rf"\b(?:({'|'.join(TENS)})[ -])?ninth\b",             # the normalizer misses this one ordinal
               lambda m: f"{TENS[m[1].lower()] if m[1] else ''}9th", t, flags=re.I)
    out = []
    for w in _whisper()(t).split():
        if out and w.isdigit() and out[-1].isdigit():
            out[-1] += w                               # "4 30" and "430" are the same time
        else:
            out.append(w)
    return " ".join(out)


def names(text):
    """Capitalized words that do not start a sentence, plus any word marked with *."""
    found, start = set(), True
    for raw in text.replace("\u2019", "'").split():
        w = raw.strip("\"'(),.?!;:-*")
        w = re.sub(r"'s$", "", w)
        if w and (raw.startswith("*") or (w[0].isupper() and not start and w.lower() not in PRONOUN)):
            found |= set(normalize(w).split())
        if w or raw.strip("-"):
            start = bool(re.search(r"[.?!][\"')]*$", raw)) and not re.search(r"\.\.$|\u2026$", raw)
    return found


def obvious(token):
    """Critical without any capital letter to go by."""
    return any(c.isdigit() for c in token) or token in DAYS or token in MONTHS or token in NEGATION


def critical(text):
    marked = names(text)
    return [w for w in normalize(text).split() if obvious(w) or w in marked]


def score(reference, hypothesis):
    """Critical errors: reference tokens that were missed or replaced, plus numbers, dates or negations made up."""
    ref, hyp = normalize(reference).split(), normalize(hypothesis).split()
    assert ref, "empty reference"
    marked = names(reference)
    is_crit = [obvious(w) or w in marked for w in ref]
    if not hyp:
        return dict(words=len(ref), word_errors=len(ref), critical=sum(is_crit), critical_errors=sum(is_crit))
    r = jiwer.process_words(" ".join(ref), " ".join(hyp))
    wrong = 0
    for c in r.alignments[0]:
        rs, hs = range(c.ref_start_idx, c.ref_end_idx), range(c.hyp_start_idx, c.hyp_end_idx)
        if c.type == "delete":
            wrong += sum(is_crit[i] for i in rs)
        elif c.type == "insert":
            wrong += sum(obvious(hyp[j]) for j in hs)
        elif c.type == "substitute":
            wrong += sum(is_crit[i] or obvious(hyp[j]) for i, j in zip(rs, hs))
    return dict(words=len(ref), word_errors=r.substitutions + r.deletions + r.insertions,
                critical=sum(is_crit), critical_errors=wrong)


def choose(totals):
    """totals: {rule: (critical_errors, word_error_rate, median_latency_ms)}. Exact ties only move to the next measure."""
    best = min(totals.values())
    winners = [r for r, v in totals.items() if v == best]
    return winners[0] if len(winners) == 1 else None

"""Intervals for ratios when only a few independent groups exist."""
import math

T = {.95: {1: 12.706, 2: 4.303, 3: 3.182, 6: 2.447, 10: 2.228, 15: 2.131},
     .99: {1: 63.657, 2: 9.925, 3: 5.841, 6: 3.707, 10: 3.169, 15: 2.947}}


def t_value(df, level):
    """Rounds down to a tabulated df, which can only widen the interval."""
    return T[level][max(k for k in T[level] if k <= df)]


def ratio(rows, level=.95, lo=0.0, hi=float("inf")):
    """rows: [(group, numerator, denominator)]. Returns (estimate, low, high, number of groups)."""
    g = {}
    for k, n, d in rows:
        a = g.setdefault(k, [0.0, 0.0])
        a[0] += n
        a[1] += d
    g = {k: v for k, v in g.items() if v[1]}
    den = sum(d for _, d in g.values())
    if not den:
        return float("nan"), lo, hi, 0
    r, m = sum(n for n, _ in g.values()) / den, len(g)
    if m < 2:
        return r, lo, hi, m
    se = math.sqrt(m / (m - 1) * sum((n - r * d) ** 2 for n, d in g.values())) / den
    h = t_value(m - 1, level) * se
    return r, max(lo, r - h), min(hi, r + h), m

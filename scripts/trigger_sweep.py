"""Exploratory: other draft triggers and looser matching, from saved part B logs. See reports/protocol.md."""
import json, pathlib, sys
from collections import defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.evaluate import sweep
from halfbeat.events import EventLog
from halfbeat.stats import ratio
import numpy as np

R, which, G, END = pathlib.Path(__file__).resolve().parents[1], (sys.argv[1:] or ["main"])[0], 400, 225000
logs = []
for f in sorted((R / "runs/part_b" / which).glob("*.jsonl")):
    d = json.load(open(R / "data/openyap_sample/audio" / (f.stem[:-2] + ".json")))
    log = EventLog(); log.records = [json.loads(l) for l in open(f)]
    logs.append(("+".join(sorted(s["speaker_id"] for s in d["speakers"].values())), log))
offered = {i: sum(r["t_action"] <= END for r in l.of("confirmed")) for i, (_, l) in enumerate(logs)}
base, out = None, []
print(f"{len(logs)} streams, {sum(offered.values())} offered turns. Saving: ms per offered turn, best case. Discarded: drafts per offered turn.")
print("trigger drafts exact(fast) surv% | lead fast fallbk | save@100 save@400 [95%] vs 200 [95%] | discarded wasted_ms | loose: surv% save@400")
for t in (200, *range(100, 401, 25), 500, 700, 1000, "ready"):
    rows = [(i, g, r) for i, (g, l) in enumerate(logs) for r in sweep(l, t, END)]
    def per(fn):
        s = defaultdict(float)
        for i, _, r in rows: s[i] += fn(r)
        return [(logs[i][0], s[i], n) for i, n in offered.items()]
    save = lambda key, g: per(lambda r: min(r["lead_ms"], g) if r[key] else 0)
    s4 = save("exact", G)
    if base is None: base = s4; first = True
    diff = ratio([(a[0], a[1] - b[1], a[2]) for a, b in zip(s4, base)], lo=-float("inf"))
    e = [r for *_, r in rows if r["exact"]]
    med = lambda p: float(np.median([r["lead_ms"] for r in e if r["path"] == p] or [np.nan]))
    v, lo, hi, _ = ratio(s4)
    o = dict(trigger=t, drafts=len(rows), exact=len(e), survival=100 * len(e) / len(rows), save=v, lo=lo, hi=hi,
             discarded=ratio(per(lambda r: not r["exact"]))[0], loose=100 * sum(r["loose"] for *_, r in rows) / len(rows))
    if not (t == 200 and out and out[0]["trigger"] == 200): out.append(o)
    print(f"{t!s:>6} {len(rows):6} {len(e):4}({sum(r['path'] == 'fast' for r in e):3}) {o['survival']:5.1f} | {med('fast'):5.0f} {med('fallback'):5.0f} | "
          f"{ratio(save('exact', 100))[0]:5.1f} {v:6.1f} [{lo:.0f},{hi:.0f}] {diff[0]:+6.1f} [{diff[1]:+.0f},{diff[2]:+.0f}] | "
          f"{o['discarded']:.2f} {ratio(per(lambda r: 0 if r['exact'] else min(r['ran_ms'], G)))[0]:6.0f} | {o['loose']:5.1f} {ratio(save('loose', G))[0]:6.1f}")
json.dump(out, open(R / f"runs/part_b/sweep_{which}.json", "w"), indent=1)

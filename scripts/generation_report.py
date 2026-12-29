"""Best-case saving per offered turn using measured generation times. Rules: reports/protocol.md."""
import json, pathlib, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.evaluate import candidates, sweep, turn_endings
from halfbeat.events import EventLog
from halfbeat.stats import ratio

R, END = pathlib.Path(__file__).resolve().parents[1], 225000
res = json.load(open(R / "runs/gen/result.json"))
want = {p["id"] for p in json.load(open(R / "runs/gen/prompts.json"))}
q = lambda v: f"median {np.median(v):4.0f}  p95 {np.percentile(v, 95):4.0f}"
heavy = None
for k, v in res.items():
    r = v["rows"]
    ok = k == "single" or len(r) >= .95 * v["sent"]
    if k != "single" and ok: heavy = k
    print(f"{k:9} n={len(r):4}{'' if k == 'single' else f' of {v['sent']} sent, errors {v['errors']}'} | first token {q([x['first_ms'] for x in r])} | "
          f"FIRST SENTENCE {q([x['speak_ms'] for x in r])} | full {q([x['done_ms'] for x in r])} | tokens median {np.median([x['tokens'] for x in r]):.0f}"
          f" | hit cap {sum(x['finish'] == 'length' for x in r)}{'' if ok else '  OVERLOADED'}")
print("heavy load =", heavy)
single = {x["id"]: x for x in res["single"]["rows"]}
assert set(single) == want, "some prompts have no measured time"
logs = []
for f in sorted((R / "runs/part_b/main").glob("*.jsonl")):
    d = json.load(open(R / "data/openyap_sample/audio" / (f.stem[:-2] + ".json")))
    log = EventLog(); log.records = [json.loads(l) for l in open(f)]
    logs.append((f.stem, "+".join(sorted(s["speaker_id"] for s in d["speakers"].values())), log))
# Under load a turn has no time of its own, so its idle time is scaled by the ratio of medians.
def times(load, key):
    m = 1 if load == "single" else np.median([x[key] for x in res[load]["rows"]]) / np.median([x[key] for x in single.values()])
    return {i: x[key] * m for i, x in single.items()}
for name, rows in (("200 ms trigger", lambda l: [(r["turn"], r["lead_ms"]) for r in candidates(l, END) if r["outcome"] == "survives"]),
                   ("when ready (exploratory)", lambda l: [(r["turn"], r["lead_ms"]) for r in sweep(l, "ready", END) if r["exact"]])):
    good = [dict(rows(l)) for *_, l in logs]
    for load in res:
        for key in ("speak_ms", "done_ms"):
            g, out = times(load, key), []
            for (stem, group, log), lead in zip(logs, good):
                for c in log.of("confirmed"):
                    if c["t_action"] <= END:
                        out.append((group, min(lead[c["turn"]], g.get(f"{stem}.{c['turn']}", 0)) if c["turn"] in lead else 0, 1))
            v, lo, hi, m = ratio(out)
            used = [x[1] for x in out if x[1] > 0]
            print(f"{name:25} {load:9} {'first sentence (main)' if key == 'speak_ms' else 'full reply':22} {v:6.1f} ms per offered turn [{lo:.1f}, {hi:.1f}]  {sum(x[1] > 0 for x in out)}/{len(out)} turns; when a draft was used: mean {np.mean(used):.0f} ms")

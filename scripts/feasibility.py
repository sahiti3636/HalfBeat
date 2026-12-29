"""Phase 2 part B: replay the reserved excerpts with the frozen rule, then report Gate 1.
Steps: run (real time, about 2 h, resumable), sim (base.en sensitivity), report [main|sim]."""
import argparse, json, pathlib, re, sys
from collections import Counter
import numpy as np, yaml
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.audio import load_mono16k
from halfbeat.evaluate import candidates, causality_violations, other_turns, turn_endings
from halfbeat.events import EventLog
from halfbeat.stats import ratio

R = pathlib.Path(__file__).resolve().parents[1]
SRC, SECS, START, GEN = R / "data/openyap_sample/audio", 225, .25, (50, 100, 200, 400)
ap = argparse.ArgumentParser()
ap.add_argument("step", choices=["run", "sim", "report"]); ap.add_argument("which", nargs="?", default="main", choices=["main", "sim"])
ap.add_argument("--out", default=str(R / "runs/part_b")); ap.add_argument("--limit", type=int); ap.add_argument("--secs", type=float, default=SECS)
ap.add_argument("--part", default="0/1", help="i/n: this process takes every n-th stream (sim only)")
a = ap.parse_args()
RULE = re.search(r"\*\*Chosen rule: `(\w+)`\*\*", (R / "reports/protocol.md").read_text())
if not RULE: sys.exit("No finalization rule is recorded in reports/protocol.md")
RULE, OUT = RULE[1], pathlib.Path(a.out)


def streams():
    for f in sorted(SRC.glob("*.json")):
        d = json.load(open(f))
        ids = {c: d["speakers"][c]["speaker_id"] for c in "ab"}
        for c in "ab":
            yield dict(id=f"{d['conversation_id']}.{c}", conversation=d["conversation_id"], channel=c, speaker=ids[c],
                       group="+".join(sorted(ids.values())), start=START * d["duration_seconds"],
                       other=d["transcripts"]["b" if c == "a" else "a"]["words"])


def replay(sim):
    from halfbeat.asr import Whisper
    from halfbeat.gate import SmartTurn
    from halfbeat.harness import Harness, RealWorker, SimWorker
    from halfbeat.vad import Silero
    m, cfg = R / "data/models", yaml.safe_load(open(R / "configs/runtime.yaml"))
    asr, gate, vad = Whisper(m / ("base.en" if sim else cfg["asr_model"])), SmartTurn(m / "smart-turn-v3.2-cpu.onnx"), Silero(m / "silero_vad.onnx")
    asr(np.zeros(16000, np.float32)); gate(np.zeros(16000, np.float32))
    d = OUT / ("sim" if sim else "main"); d.mkdir(parents=True, exist_ok=True)
    i, n = map(int, a.part.split("/")) if sim else (0, 1)
    todo = list(streams())[i::n][:a.limit]
    for k, s in enumerate(todo, 1):
        f = d / f"{s['id']}.jsonl"
        if f.exists(): continue
        x, tmp = load_mono16k(SRC / f"{s['id']}.flac", s["start"], a.secs), f.with_suffix(".part")
        log = EventLog(tmp)
        w = (SimWorker(asr, 50), SimWorker(gate, 50)) if sim else (RealWorker(asr), RealWorker(gate))
        Harness({"call": x}, cfg, log, lambda _: vad.stream(), *w, RULE, realtime=not sim).run()
        log.close(); tmp.rename(f)
        print(k, "of", len(todo), s["id"], flush=True)


def load(f):
    log = EventLog()
    log.records = [json.loads(l) for l in open(f)]
    return log


def q(v):
    v = [x for x in v if x is not None]
    return f"n={len(v)} median {np.median(v):.0f}, p90 {np.percentile(v, 90):.0f}, p95 {np.percentile(v, 95):.0f}" if v else "n=0"


def show(name, rows, level=.95, unit="", scale=1, hi=float("inf")):
    r, lo, up, m = ratio(rows, level, hi=hi)
    print(f"  {name:34} {r*scale:7.1f}{unit}  [{lo*scale:.1f}, {up*scale:.1f}]  {sum(x[1] for x in rows):.0f}/{sum(x[2] for x in rows):.0f}  {m} groups")
    return r, lo, up


def analyse(items, natural):
    """items: [(meta, log, end_ms, other person's words)]"""
    P, C, V, late = [], [], 0, 0
    for s, log, end, other in items:
        V += len(causality_violations(log))
        conf = {e["turn"]: e for e in turn_endings(log, other_turns=other_turns(other, s["start"] * 1000, end) if natural else ())}
        t = {r["turn"]: r["t_action"] for r in log.of("confirmed")}
        rows = candidates(log, end, [(w["start"] * 1000 - s["start"] * 1000, w["end"] * 1000 - s["start"] * 1000) for w in other])
        for r in rows:
            C.append({**r, **{k: s[k] for k in ("group", "conversation", "speaker")}, "premature": conf[r["turn"]]["premature_confirmation"] if r["path"] else None})
        good = {r["turn"]: r for r in rows if r["outcome"] == "survives"}
        for k, e in conf.items():
            if t[k] <= end: P.append({**e, **{x: s[x] for x in ("group", "conversation")}, "lead": good[k]["lead_ms"] if k in good else 0, "near_end": t[k] + 2000 > end})
    logs = [l for _, l, _, _ in items]
    pauses, resumed = sum(len(l.of("pause_started")) for l in logs), sum(len(l.of("pause_resumed")) for l in logs)
    elig = [c for c in C if c["outcome"] != "ineligible"]
    done = [c for c in elig if c["outcome"] != "unresolved"]
    print(f"{len(items)} streams, {len({s['conversation'] for s, *_ in items})} conversations, {len({s['speaker'] for s, *_ in items})} speakers, {len({s['group'] for s, *_ in items})} independent groups; causality violations {V}")
    print("FUNNEL", dict(pauses=pauses, reached_200ms=len(C), eligible=len(elig), unresolved=len(elig) - len(done), classified=len(done)))
    print("OUTCOMES", dict(Counter(c["outcome"] for c in done)))
    rev = [c for c in done if c["outcome"] == "recognizer_revises"]
    print("  revised only in punctuation or capitals:", sum(c["punctuation_only"] for c in rev), "of", len(rev))
    print("  flags: caller continues", sum(c["flag_continues"] for c in done), "| recognizer revises", sum(c["flag_revised"] for c in done), "| both", sum(c["flag_continues"] and c["flag_revised"] for c in done))
    print("TURNS", dict(offered=len(P), fast=sum(p["path"] == "fast" for p in P), fallback=sum(p["path"] == "fallback" for p in P), pauses_resumed_before_confirmation=resumed),
          "missed triggers", sum(c["missed"] for c in C), "| detected late", sum(p["late_detection"] for p in P))
    pr = [p for p in P if not (p["near_end"] and not p["premature_confirmation"])]
    if natural: show("suspected premature confirmations", [(p["group"], p["premature_confirmation"], 1) for p in pr], unit="%", scale=100, hi=1)
    print("TIMING (ms)")
    for n, v in (("detecting that speech stopped", [c["detect_ms"] for c in C]), ("confirmation after speech, all", [c["confirm_ms"] for c in C]),
                 ("  confirmation, prompt survives", [c["confirm_ms"] for c in done if c["outcome"] == "survives"]),
                 ("usable lead, all with final text", [c["lead_ms"] for c in elig]), ("  lead, prompt survives, fast", [c["lead_ms"] for c in done if c["outcome"] == "survives" and c["path"] == "fast"]),
                 ("  lead, prompt survives, fallback", [c["lead_ms"] for c in done if c["outcome"] == "survives" and c["path"] == "fallback"]),
                 ("  lead, recognizer revised", [c["lead_ms"] for c in rev])): print(f"  {n:34}", q(v))
    def surv(rows, strict=False): return [(c["group"], c["outcome"] == "survives" and not (strict and c["premature"]), 1) for c in rows]
    print("SURVIVAL (% of classified candidates)")
    s_all = show("all", surv(done), unit="%", scale=100, hi=1)
    if natural: show("strict: not suspected premature", surv(done, True), unit="%", scale=100, hi=1)
    for name, key in (("fast", "fast"), ("fallback", "fallback")): show("confirmed, " + name, surv([c for c in done if c["path"] == key]), unit="%", scale=100, hi=1)
    if natural:
        for v in (True, False): show(f"overlap {'yes' if v else 'no'}", surv([c for c in done if c["overlap"] == v]), unit="%", scale=100, hi=1)
        for g in sorted({c["group"] for c in done}): 
            x = [c["outcome"] == "survives" for c in done if c["group"] == g]; print(f"    group {g.replace('spk_', '')}: {sum(x)}/{len(x)}")
    print("CANDIDATE GROUPS at 200 ms (99% intervals, adjusted for five groups)")
    for g in done[0]["groups"]:
        for v in (True, False): show(f"{g} {'yes' if v else 'no'}", surv([c for c in done if c["groups"][g] == v]), .99, "%", 100, 1)
    print("BEST-CASE SAVING (ms per offered turn)")
    for G in GEN: last = show(f"generation {G} ms", [(p["group"], min(p["lead"], G), 1) for p in P])
    r, lo, up, _ = ratio([(p["conversation"], min(p["lead"], GEN[-1]), 1) for p in P])
    print(f"  400 ms, conversation-level interval, comparison only: {r:.1f} [{lo:.1f}, {up:.1f}]")
    return last, 1 - s_all[0]


def report():
    items = []
    for s in streams():
        f = OUT / a.which / f"{s['id']}.jsonl"
        if not f.exists(): sys.exit(f"Not finished: {f.name} is missing")
        items.append((s, load(f), a.secs * 1000, s["other"]))
    print(f"=== NATURAL SPEECH ({a.which}) ===")
    (est, lo, up), bad = analyse(items, True)
    if a.which == "main":
        print("GATE 1:", "PROVISIONAL STOP, run the hardware check" if up < 20 else "UNDECIDED, expand to the full sample" if lo <= 20 else
              "CONTINUE, and add overlap and correction cohorts" if bad < .05 else "CONTINUE to Phase 3")
        print("\n=== SCRIPTED LINES, one speaker, reported separately; intervals do not apply ===")
        rows = json.load(open(R / "reports/scripted_lines.json"))
        for name, keep in (("plain, 1-20", range(1, 21)), ("corrections, 21-40", range(21, 41)), ("long pauses, 41-60", range(41, 61))):
            c = [x for r in rows if r["lines"][0] in keep for x in candidates(load(R / f"runs/part_a/events/line{r['id']}.redecode.jsonl"))]
            print(f"{name}: {len(c)} candidates", dict(Counter(x["outcome"] for x in c)))


dict(run=lambda: replay(False), sim=lambda: replay(True), report=report)[a.step]()

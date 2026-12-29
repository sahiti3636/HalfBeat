"""Phase 2 part A: compare the finalization rules on transcription quality and latency only.
Never reads or prints draft survival. Items run in real time, one at a time; finished items are kept."""
import argparse, json, pathlib, subprocess, sys
import numpy as np, soundfile as sf, yaml
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.audio import load_mono16k
from halfbeat.events import EventLog
from halfbeat.scoring import choose, score

R, RULES = pathlib.Path(__file__).resolve().parents[1], ("redecode", "reuse")
ap = argparse.ArgumentParser()
ap.add_argument("step", choices=["run", "report"]); ap.add_argument("--data", default=str(R / "data"))
ap.add_argument("--out", default=str(R / "runs/part_a")); ap.add_argument("--limit", type=int)
a = ap.parse_args()
DATA, OUT = pathlib.Path(a.data), pathlib.Path(a.out)
OUT.mkdir(parents=True, exist_ok=True)


def models():
    from halfbeat.asr import Whisper
    from halfbeat.gate import SmartTurn
    from halfbeat.vad import Silero
    m, cfg = R / "data/models", yaml.safe_load(open(R / "configs/runtime.yaml"))
    return cfg, Whisper(m / cfg["asr_model"]), SmartTurn(m / "smart-turn-v3.2-cpu.onnx"), Silero(m / "silero_vad.onnx")


def items(checked):
    """checked=True gives only items whose text has been confirmed by ear, or matched the script."""
    def fixes(name):
        f = DATA / name / "corrected.json"
        return json.load(open(f)) if f.exists() else {}
    done = fixes("scripted_check")
    for r in json.load(open(R / "reports/scripted_lines.json")):
        fix = done.get(r["id"], {})
        if checked and r["changed"] and fix.get("status") != "done": continue
        yield dict(id=f"line{r['id']}", source="scripted", ref=fix.get("text", r["text"]), file=OUT / f"{r['file']}.wav",
                   span=(int(r["start"] * 16000), int(r["end"] * 16000)))
    done = fixes("transcript_check")
    for c in json.load(open(DATA / "transcript_check/clips.json")):
        fix = done.get(c["id"], {})
        if checked and fix.get("status") != "done": continue
        yield dict(id=f"clip{c['id']}", source="natural", group=c["group"], ref=fix.get("text", c["draft"]),
                   file=DATA / f"transcript_check/clips/{c['id']}.wav", span=None)


def unchecked():
    n = {}
    for name in ("scripted_check", "transcript_check"):
        f = DATA / name / "corrected.json"
        done = json.load(open(f)) if f.exists() else {}
        n[name] = sum(not done.get(c["id"], {}).get("status") for c in json.load(open(DATA / name / "clips.json")))
    return n


def run():
    from halfbeat.harness import Harness, RealWorker
    cfg, asr, gate, vad = models()
    asr(np.zeros(16000, np.float32)); gate(np.zeros(16000, np.float32))
    for f in (DATA / "scripted").glob("*.m4a"):
        if not (OUT / f"{f.stem}.wav").exists():
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", str(f), str(OUT / f"{f.stem}.wav")], check=True)
    todo = list(items(False))[:a.limit]
    for n, it in enumerate(todo):
        x = load_mono16k(it["file"])
        x = x[slice(*it["span"])] if it["span"] else x
        for rule in (RULES if n % 2 else RULES[::-1]):           # alternate the order
            f = OUT / f"{it['id']}.{rule}.json"
            if f.exists(): continue
            ev = OUT / "events" / f"{it['id']}.{rule}.jsonl"
            ev.parent.mkdir(exist_ok=True); ev.unlink(missing_ok=True)
            log = EventLog(ev)
            Harness({"call": x}, cfg, log, lambda _: vad.stream(), RealWorker(asr), RealWorker(gate), rule).run()
            log.close()
            text = {r["turn"]: r["text"] for r in log.of("transcript")}
            conf = {r["turn"]: r["t_action"] for r in log.of("confirmed")}
            ready = {r["turn"]: r["t_action"] for r in log.of("prompt_ready")}
            f.write_text(json.dumps(dict(text=" ".join(text[t] for t in sorted(text)), turns=len(conf),
                                         unfinished=len(set(conf) - set(ready)),
                                         latency_ms=[ready[t] - conf[t] for t in ready if t in conf])))
        print(n + 1, "of", len(todo), it["id"], flush=True)


def report():
    left = unchecked()
    if any(left.values()):
        sys.exit(f"Not shown yet: texts still to check by ear {left}")
    rows, pending = [], 0
    for it in items(True):
        fs = {r: OUT / f"{it['id']}.{r}.json" for r in RULES}
        if not all(f.exists() for f in fs.values()):
            pending += 1; continue
        res = {r: json.loads(f.read_text()) for r, f in fs.items()}
        rows.append((it, {r: {**score(it["ref"], v["text"]), **v} for r, v in res.items()}))
    def total(rs, rule, key): return sum(s[rule][key] for _, s in rs)
    def line(name, rs):
        for r in RULES:
            lat = [v for _, s in rs for v in s[r]["latency_ms"]]
            print(f"{name:10} {r:9} critical {total(rs, r, 'critical_errors')}/{total(rs, r, 'critical')}  "
                  f"WER {total(rs, r, 'word_errors') / total(rs, r, 'words'):.3f}  median latency {np.median(lat) if lat else float('nan'):.0f} ms  "
                  f"turns {total(rs, r, 'turns')}, without final text {total(rs, r, 'unfinished')}")
    if not rows: sys.exit("nothing finished yet")
    src = {it["source"] for it, _ in rows}
    groups = len({it.get("group") for it, _ in rows if it["source"] == "natural"})
    print(len(rows), "items,", pending, "still to run; natural clips come from", groups, "speaker groups")
    for s in sorted(src): line(s, [r for r in rows if r[0]["source"] == s])
    line("all", rows)
    d = np.array([[s["redecode"][k] - s["reuse"][k] for k in ("critical_errors", "word_errors")] for _, s in rows])
    b = np.random.default_rng(0).integers(0, len(d), (5000, len(d)))
    lo, hi = np.percentile(d[b].sum(1), [2.5, 97.5], axis=0)
    for i, k in enumerate(("critical errors", "word errors")):
        print(f"redecode minus reuse, {k}: {d[:, i].sum()} (95% {lo[i]:.0f} to {hi[i]:.0f}, resampling items; does not affect the choice)")
    if pending or src != {"scripted", "natural"}:
        return print("Incomplete: no rule is chosen until both sources are finished.")
    lat = {r: float(np.median([v for _, s in rows for v in s[r]["latency_ms"]])) for r in RULES}
    pick = choose({r: (total(rows, r, "critical_errors"), total(rows, r, "word_errors") / total(rows, r, "words"), lat[r]) for r in RULES})
    print("Chosen by the fixed rule:", pick or "exact tie on all three")


dict(run=run, report=report)[a.step]()

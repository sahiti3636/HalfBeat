"""Phase 1 check: replay one excerpt in real time and report timing and causality only.
Deliberately prints nothing about draft survival (see reports/protocol.md)."""
import argparse, json, pathlib, sys
import numpy as np, soundfile as sf, yaml
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.asr import Whisper
from halfbeat.audio import load_mono16k
from halfbeat.evaluate import causality_violations
from halfbeat.events import EventLog
from halfbeat.gate import SmartTurn
from halfbeat.harness import Harness, RealWorker
from halfbeat.vad import Silero

ap = argparse.ArgumentParser()
ap.add_argument("file"); ap.add_argument("--start-frac", type=float, default=0.65)
ap.add_argument("--secs", type=float, default=50); ap.add_argument("--asr")
ap.add_argument("--rule", default="redecode"); ap.add_argument("--out", required=True)
a = ap.parse_args()
assert a.start_frac >= 0.6, "audio before 60% is reserved for the feasibility screen"
R = pathlib.Path(__file__).resolve().parents[1]
cfg = yaml.safe_load(open(R / "configs/runtime.yaml"))
x = load_mono16k(a.file, a.start_frac * sf.info(a.file).duration, a.secs)
asr, gate, vad = Whisper(R / "data/models" / (a.asr or cfg["asr_model"])), SmartTurn(R / "data/models/smart-turn-v3.2-cpu.onnx"), Silero(R / "data/models/silero_vad.onnx")
asr(x[:16000]); gate(x[:16000])                                   # warm up before the clock starts
out = pathlib.Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
log = EventLog(out)
Harness({"call": x}, cfg, log, lambda n: vad.stream(), RealWorker(asr), RealWorker(gate), a.rule).run()
log.close()


def q(v): return dict(n=len(v), median=round(float(np.median(v)), 1), p95=round(float(np.percentile(v, 95)), 1), max=round(float(max(v)), 1)) if v else dict(n=0)


g = {r["pause"]: r["t_action"] for r in log.of("gate_started")}
print(json.dumps(dict(
    pauses=[r["t_actual"] for r in log.of("pause_started")],
    paths=[r["path"] for r in log.of("confirmed")], resumed=len(log.of("pause_resumed")),
    causality_violations=len(causality_violations(log)),
    detect_stop_delay_ms=q([r["t_available"] - r["t_actual"] for r in log.of("pause_started")]),
    draft_timer_late_ms=q([r["late_ms"] for r in log.of("draft_opportunity")]),
    gate_timer_late_ms=q([r["late_ms"] for r in log.of("gate_started")]),
    gate_run_ms=q([r["t_action"] - g[r["pause"]] for r in log.of("gate_scored")]),
    decode_ms=q([r["decode_ms"] for r in log.of("decode")])), indent=1))

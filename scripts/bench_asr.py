"""Decode latency per recognizer size. Run with nothing else heavy on the machine."""
import pathlib, sys, time
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from halfbeat.asr import Whisper
from halfbeat.audio import load_mono16k

ROOT = pathlib.Path(__file__).resolve().parents[1]
f = sorted((ROOT / "data/openyap_sample/audio").glob("*.a.flac"))[0]
import soundfile as sf
x = load_mono16k(f, 0.7 * sf.info(str(f)).duration, 90)
print("model     clip_s  n  median_ms  p95_ms")
for m in sys.argv[1:] or ["tiny.en", "base.en", "small.en"]:
    w = Whisper(ROOT / "data/models" / m)
    w(x[:16000])
    every = []
    for s in (2, 6, 12, 24):
        t = []
        for i in range(8):
            c = x[i * 8 * 16000:][:s * 16000]
            a = time.perf_counter(); w(c); t.append((time.perf_counter() - a) * 1000)
        every += t
        print(f"{m:9} {s:5} {len(t):3} {np.median(t):9.0f} {np.percentile(t, 95):8.0f}")
    print(f"{m:9}   all {len(every):3} {np.median(every):9.0f} {np.percentile(every, 95):8.0f}")

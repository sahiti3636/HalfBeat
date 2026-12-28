import numpy as np
from halfbeat.audio.stream import Rebuffer, frames
from halfbeat.vad import SpeechEdges


def test_frames_and_rebuffer_lose_nothing():
    x = np.arange(16000 + 77, dtype=np.float32)
    fs = list(frames(x))
    assert all(len(f) == 320 for _, f in fs) and fs[0][0] == 20.0
    r, out = Rebuffer(), []
    for _, f in fs:
        out += list(r.push(f))
    assert all(len(w) == 512 for *_, w in out)
    assert out[1][:2] == (32.0, 64.0)
    got = np.concatenate([w for *_, w in out])
    assert np.array_equal(got[:len(x)], x[:len(got)]) and len(r.buf) < 512    # only a partial window may wait


def test_edges_report_actual_times_with_hysteresis():
    e = SpeechEdges(0.5, 0.35)
    probs = [0.1, 0.9, 0.4, 0.2, 0.4, 0.6]
    got = [e.push(i * 32, (i + 1) * 32, p) for i, p in enumerate(probs)]
    assert got == [None, ("start", 32), None, ("stop", 96), None, ("start", 160)]

"""Audio loading, 20 ms framing and re-buffering to the detector's 512-sample windows."""
import numpy as np

SR = 16000


def load_mono16k(path, start_s=0.0, dur_s=None):
    import soundfile as sf
    import soxr
    with sf.SoundFile(str(path)) as f:
        f.seek(int(start_s * f.samplerate))
        x = f.read(-1 if dur_s is None else int(dur_s * f.samplerate), dtype="float32", always_2d=True)
        sr = f.samplerate
    x = x.mean(axis=1)
    return x if sr == SR else soxr.resample(x, sr, SR).astype(np.float32)


def frames(x, frame_ms=20):
    """Yield (end_ms, samples). A short tail is zero-padded so no audio is dropped."""
    n = SR * frame_ms // 1000
    for i in range(0, len(x), n):
        f = x[i:i + n]
        if len(f) < n:
            f = np.pad(f, (0, n - len(f)))
        yield (i + n) * 1000 / SR, f


class Rebuffer:
    """Turns any frame size into fixed windows; yields (start_ms, end_ms, window)."""

    def __init__(self, size=512):
        self.size, self.buf, self.pos = size, np.zeros(0, np.float32), 0

    def push(self, f):
        self.buf = np.concatenate([self.buf, f])
        while len(self.buf) >= self.size:
            w, self.buf = self.buf[:self.size], self.buf[self.size:]
            s = self.pos
            self.pos += self.size
            yield s * 1000 / SR, self.pos * 1000 / SR, w

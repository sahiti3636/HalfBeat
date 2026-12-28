"""Silero VAD (ONNX, no torch) and the speech start/stop detector."""
import numpy as np


class Silero:
    CONTEXT = 64

    def __init__(self, path):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.inter_op_num_threads = o.intra_op_num_threads = 1
        self.s = ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])

    def stream(self):
        """Independent recurrent state per call."""
        state, ctx = np.zeros((2, 1, 128), np.float32), np.zeros((1, self.CONTEXT), np.float32)

        def prob(w):
            nonlocal state, ctx
            x = np.concatenate([ctx, w[None]], axis=1).astype(np.float32)
            out, state = self.s.run(None, {"input": x, "state": state, "sr": np.array(16000, np.int64)})
            ctx = x[:, -self.CONTEXT:]
            return float(out[0, 0])
        return prob


class SpeechEdges:
    """Turns window probabilities into ('start'|'stop', actual_ms) edges."""

    def __init__(self, on=0.5, off=0.35):
        self.on, self.off, self.speech, self.last_voiced = on, off, False, None

    def push(self, start_ms, end_ms, p):
        if not self.speech and p >= self.on:
            self.speech, self.last_voiced = True, end_ms
            return "start", start_ms
        if self.speech:
            if p < self.off:
                self.speech = False
                return "stop", self.last_voiced
            self.last_voiced = end_ms
        return None

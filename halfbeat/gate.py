"""Frozen Smart Turn gate. Mirrors the publisher's inference.py: last 8 s, zeros padded at the front."""
import numpy as np


class SmartTurn:
    def __init__(self, path, seconds=8):
        import onnxruntime as ort
        from transformers import WhisperFeatureExtractor
        o = ort.SessionOptions()
        o.inter_op_num_threads = o.intra_op_num_threads = 1
        self.s = ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])
        self.n, self.fe = seconds * 16000, WhisperFeatureExtractor(chunk_length=seconds)

    def prepare(self, audio):
        a = np.asarray(audio, np.float32)[-self.n:]
        return np.pad(a, (self.n - len(a), 0))

    def __call__(self, audio):
        f = self.fe(self.prepare(audio), sampling_rate=16000, return_tensors="np", padding="max_length",
                    max_length=self.n, truncation=True, do_normalize=True).input_features
        return float(self.s.run(None, {"input_features": f.astype(np.float32)})[0].reshape(-1)[0])

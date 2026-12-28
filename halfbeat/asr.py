"""faster-whisper decoding for one growing turn. Streaming policy lives in harness.py."""


class Whisper:
    def __init__(self, path, threads=4):
        from faster_whisper import WhisperModel
        self.m = WhisperModel(str(path), device="cpu", compute_type="int8", cpu_threads=threads, num_workers=1)

    def __call__(self, audio, prefix=""):
        """Returns [(text, end_s)] segments. Greedy, no temperature fallback, so results repeat."""
        segs, _ = self.m.transcribe(audio, language="en", beam_size=1, temperature=0.0,
                                    condition_on_previous_text=False, initial_prompt=prefix[-200:] or None,
                                    without_timestamps=False, vad_filter=False)
        return [(s.text, s.end) for s in segs]

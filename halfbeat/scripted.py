"""Reads the recording script and cuts a recording into its lines."""
import re

import numpy as np

from .audio.stream import SR, Rebuffer
from .vad import SpeechEdges


def script_lines(path):
    out = {}
    for m in re.finditer(r"^(\d+)\. (.+)$", open(path).read().split("## Lines 1-20", 1)[1], re.M):
        out[int(m[1])] = re.sub(r"\s+", " ", m[2].replace("**[pause]**", " ")).strip()
    return out


def split_lines(x, prob, gap_s=2.0, lead_s=0.3, tail_s=1.4):
    """Cuts at silences of gap_s or longer. Returns [(start, end)] in samples."""
    spans, edges, on = [], SpeechEdges(0.5, 0.35), None
    for s, e, w in Rebuffer().push(np.concatenate([x, np.zeros(SR, np.float32)])):
        ev = edges.push(s, e, prob(w))
        if ev and ev[0] == "start":
            on = ev[1]
        elif ev:
            spans.append([on, ev[1]])
    if edges.speech:
        spans.append([on, len(x) * 1000 / SR])
    joined = []
    for s, e in spans:
        if joined and s - joined[-1][1] < gap_s * 1000:
            joined[-1][1] = e
        else:
            joined.append([s, e])
    k = SR / 1000
    return [(max(0, int((s - lead_s * 1000) * k)), min(len(x), int((e + tail_s * 1000) * k))) for s, e in joined]

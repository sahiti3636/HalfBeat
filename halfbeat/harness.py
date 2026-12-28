"""Replays calls through VAD, recognizer, gate and turn logic.

One event loop serves two modes. Real time uses the wall clock and worker threads.
Simulated time uses an event heap and declared latencies, so tests are exact.
"""
import heapq
import itertools
import queue
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .audio.stream import SR, Rebuffer, frames
from .turns import CallController
from .vad import SpeechEdges

PREROLL_MS = 200
AUDIO, RESULT, TIMER = 0, 1, 2      # order at identical times: resumption beats a timer


class RealWorker:
    def __init__(self, fn):
        self.fn, self.ex = fn, ThreadPoolExecutor(1)

    def submit(self, loop, args, done):
        def job():
            t0 = loop.now()
            try:
                out = self.fn(*args)
            except Exception as e:           # surfaced in the main loop, never swallowed
                out = e
            loop.inbox.put((lambda now: done(out, t0, now), out if isinstance(out, Exception) else None))
        self.ex.submit(job)


class SimWorker:
    def __init__(self, fn, latency_ms):
        self.fn, self.latency, self.free = fn, latency_ms, 0.0

    def submit(self, loop, args, done):
        t0 = max(loop.now(), self.free)
        self.free = t0 + self.latency
        out = self.fn(*args)
        loop.at(self.free, RESULT, lambda now: done(out, t0, now))


class Loop:
    def __init__(self, realtime):
        self.realtime, self.heap, self.inbox = realtime, [], queue.Queue()
        self.n, self.t, self.t0, self.pending = itertools.count(), 0.0, None, 0

    def now(self):
        return (time.perf_counter() - self.t0) * 1000 if self.realtime else self.t

    def at(self, t, prio, fn):
        heapq.heappush(self.heap, (t, prio, next(self.n), fn))

    def run(self):
        self.t0 = time.perf_counter()
        while self.heap or (self.realtime and self.pending):
            if not self.realtime:
                t, _, _, fn = heapq.heappop(self.heap)
                self.t = max(self.t, t)
                fn(self.t)
                continue
            wait = (self.heap[0][0] - self.now()) / 1000 if self.heap else 5
            try:
                fn, err = self.inbox.get(timeout=wait) if wait > 0 else self.inbox.get_nowait()
                if err:
                    raise err
                fn(self.now())
                continue
            except queue.Empty:
                pass
            if self.heap and self.heap[0][0] <= self.now():
                heapq.heappop(self.heap)[3](self.now())


class TurnAudio:
    """Recognizer state for one turn."""

    def __init__(self, start_ms):
        self.start = self.gate_start = start_ms      # start moves when old text is committed; gate_start does not
        self.prefix, self.busy, self.queued = "", False, False
        self.covers, self.text, self.final_for, self.closed = -1.0, "", None, False


class Harness:
    def __init__(self, calls, cfg, log, vad, asr, gate, rule, realtime=True, vad_delay_ms=0.0, reply=None):
        """calls: {name: 16 kHz mono}. vad(name) -> window probability function.
        rule: 'redecode' or 'reuse'. reply: (delay_ms, duration_ms) for a silent stand-in reply."""
        assert rule in ("redecode", "reuse")
        self.cfg, self.log, self.asr, self.gate, self.rule = cfg, log, asr, gate, rule
        self.loop, self.vad_delay, self.reply = Loop(realtime), vad_delay_ms, reply
        self.c = {}
        for name, x in calls.items():
            x = np.concatenate([x, np.zeros(2 * SR, np.float32)])      # lets the last pause resolve
            self.c[name] = dict(x=x, ready=0, frames=frames(x, cfg["frame_ms"]), reb=Rebuffer(cfg["vad_window"]),
                                prob=vad(name), edges=SpeechEdges(cfg["vad_on"], cfg["vad_off"]),
                                ctl=CallController(name, cfg, log, self), turns={}, next_asr=0.0)
            self._next_frame(name)

    def run(self):
        self.loop.run()
        return self.log

    # --- audio ----------------------------------------------------------
    def _next_frame(self, name):
        f = next(self.c[name]["frames"], None)
        if f:
            self.loop.at(f[0], AUDIO, lambda now: self._frame(name, *f))

    def _frame(self, name, end_ms, samples):
        c = self.c[name]
        c["ready"] += len(samples)
        for s, e, w in c["reb"].push(samples):
            edge = c["edges"].push(s, e, c["prob"](w))
            if edge:
                if self.vad_delay:
                    self.loop.at(self.loop.now() + self.vad_delay, AUDIO,
                                 lambda now, edge=edge: self._edge(name, edge, now))
                else:
                    self._edge(name, edge, self.loop.now())
        ctl = c["ctl"]
        if c["edges"].speech and ctl.turn and self.loop.now() >= c["next_asr"]:
            self._decode(name, ctl.turn.id)
        self._next_frame(name)

    def _edge(self, name, edge, now):
        c, (kind, actual) = self.c[name], edge
        ctl = c["ctl"]
        if kind == "start":
            ctl.speech_started(actual, now)
            if ctl.turn.id not in c["turns"]:
                c["turns"][ctl.turn.id] = TurnAudio(max(0.0, actual - PREROLL_MS))
                c["next_asr"] = now + self.cfg["asr_interval_ms"]
        elif ctl.turn:
            ctl.speech_stopped(actual, now)
            self._decode(name, ctl.turn.id)

    def audio(self, name, start_ms, end_ms=None):
        """Only audio already delivered can ever be returned."""
        c = self.c[name]
        end = c["ready"] if end_ms is None else min(c["ready"], int(end_ms * SR / 1000))
        return c["x"][int(start_ms * SR / 1000):end]

    # --- recognizer -----------------------------------------------------
    def _decode(self, name, tid):
        c, a = self.c[name], self.c[name]["turns"].get(tid)
        if a is None or a.closed:
            return
        if a.busy:
            a.queued = True
            return
        a.busy, a.queued = True, False
        c["next_asr"] = self.loop.now() + self.cfg["asr_interval_ms"]
        clip, end = self.audio(name, a.start), c["ready"] * 1000 / SR
        self.loop.pending += 1
        self.asr.submit(self.loop, (clip, a.prefix), lambda out, t0, now: self._decoded(name, tid, out, end, t0, now))

    def _decoded(self, name, tid, segs, end, t0, now):
        self.loop.pending -= 1
        c, a = self.c[name], self.c[name]["turns"][tid]
        a.busy = False
        self.log.add("decode", name, turn=tid, actual=end, available=now, action=now, decode_ms=now - t0,
                     audio_ms=end - a.start)
        if a.closed:
            return
        a.text = (a.prefix + " " + "".join(s for s, _ in segs)).strip()
        a.covers = end
        final = a.final_for is not None and end >= a.final_for
        c["ctl"].transcript(tid, a.text, end, now, final)
        if final:
            return self._ready(name, tid, now)
        if end - a.start > self.cfg["asr_max_window_s"] * 1000 and len(segs) > 1:
            a.prefix = (a.prefix + " " + "".join(s for s, _ in segs[:-1])).strip()
            a.start += segs[-2][1] * 1000
        if a.queued or a.final_for is not None:
            self._decode(name, tid)

    def _ready(self, name, tid, now):
        self.c[name]["turns"][tid].closed = True
        if self.reply and self.c[name]["ctl"].reply:
            delay, dur = self.reply

            def start(t):
                if self.c[name]["ctl"].playback_started(tid, t):
                    self.loop.at(t + dur, TIMER, lambda t2: self.c[name]["ctl"].playback_finished(tid, t2))
            self.loop.at(now + delay, TIMER, start)

    # --- effects requested by the controller ------------------------------
    def timer(self, at, name, pause, kind):
        self.loop.at(at, TIMER, lambda now: self.c[name]["ctl"].timer(pause, kind, at, now))

    def start_gate(self, name, pause, scheduled, now):
        # End the clip on the last frame due by the scheduled time, so timer jitter cannot change the score.
        a, step = self.c[name]["turns"][self.c[name]["ctl"].turn.id], self.cfg["frame_ms"]
        end = scheduled // step * step
        clip = self.audio(name, max(a.gate_start, end - self.cfg["gate_audio_s"] * 1000), end)
        self.loop.pending += 1

        def done(score, t0, t):
            self.loop.pending -= 1
            self.c[name]["ctl"].gate_scored(pause, score, t)
        self.gate.submit(self.loop, (clip,), done)

    def start_finalize(self, name, tid, last_voiced, now):
        a = self.c[name]["turns"][tid]
        if self.rule == "reuse" and a.covers >= last_voiced:
            self.c[name]["ctl"].transcript(tid, a.text, a.covers, now, True)
            return self._ready(name, tid, now)
        a.final_for = last_voiced if self.rule == "reuse" else self.c[name]["ready"] * 1000 / SR
        self._decode(name, tid)

    def cancel_generation(self, name, tid, now):
        c = self.c[name]
        r = c["ctl"].reply
        if not (c["ctl"].turn and c["ctl"].turn.id == tid) and not (r and r.id == tid):
            c["turns"][tid].closed = True         # an interrupted reply needs no final transcript

    def stop_playback(self, name, tid, now):
        pass                                      # real audio arrives in Phase 3

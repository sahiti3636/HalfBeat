"""Per-call turn state machine. Pure logic: it never reads a clock or runs a model.

The harness delivers inputs in order of availability and carries out the returned
effects through `fx`. All decisions therefore use only what was available at `now`.

fx must provide:
  timer(at_ms, call, pause, kind)          kind: draft | gate | fallback
  start_gate(call, pause, scheduled, now)  score audio up to the scheduled time
  start_finalize(call, turn, last_voiced, now)
  cancel_generation(call, turn, now)
  stop_playback(call, turn, now)
"""
import unicodedata
from dataclasses import dataclass, field


def canonical(text):
    """NFC plus whitespace cleanup. Punctuation and case are kept on purpose."""
    return " ".join(unicodedata.normalize("NFC", text).split())


@dataclass
class Pause:
    id: int
    turn: int
    actual: float                 # end of last voiced audio
    available: float
    open: bool = True
    gate_started: bool = False
    drafted: bool = False


@dataclass
class Turn:
    id: int
    text: str = ""
    rev: int = 0
    pauses: int = 0
    draft: dict = None            # shadow draft in Phases 1-2, real one later
    state: str = "listening"      # listening | confirmed | ready | playing | done | cancelled
    history: list = field(default_factory=list)


class CallController:
    def __init__(self, call, cfg, log, fx):
        self.call, self.cfg, self.log, self.fx = call, cfg, log, fx
        self.turn, self.pause = None, None
        self.reply = None                      # confirmed turn whose reply is pending or playing
        self._turns = self._pauses = 0

    # --- voice activity -------------------------------------------------
    def speech_started(self, actual, available):
        """First speech, or speech resuming after a pause."""
        p = self.pause
        if p and p.open:
            p.open = False
            self.log.add("pause_resumed", self.call, turn=p.turn, pause=p.id, actual=actual,
                         available=available, action=available, gate_running=p.gate_started)
            self._invalidate("caller_continues", available, actual)
            return
        self._interrupt_reply(actual, available)
        if self.turn is None:
            self.turn = Turn(self._turns)
            self._turns += 1
            self.log.add("turn_started", self.call, turn=self.turn.id, actual=actual,
                         available=available, action=available)

    def speech_stopped(self, actual, available):
        t = self.turn
        if t is None:
            return
        p = self.pause = Pause(self._pauses, t.id, actual, available)
        self._pauses += 1
        t.pauses += 1
        self.log.add("pause_started", self.call, turn=t.id, pause=p.id, rev=t.rev,
                     actual=actual, available=available, action=available)
        for kind in ("draft", "gate", "fallback"):
            self.fx.timer(actual + self.cfg[kind + "_ms"], self.call, p.id, kind)

    # --- timers ---------------------------------------------------------
    def timer(self, pause_id, kind, scheduled, now):
        p = self.pause
        if not (p and p.open and p.id == pause_id):
            return
        getattr(self, "_on_" + kind)(p, scheduled, now)

    def _on_draft(self, p, scheduled, now):
        t = self.turn
        reason = "empty_transcript" if not t.text else "active_draft" if t.draft else None
        self.log.add("draft_opportunity", self.call, turn=t.id, pause=p.id, rev=t.rev, actual=scheduled,
                     available=now, action=now, late_ms=now - scheduled,
                     missed=now - scheduled > self.cfg["missed_trigger_late_ms"],
                     eligible=reason is None, reason=reason, text=t.text, pauses_in_turn=t.pauses)
        if reason is None:
            t.draft = dict(call=self.call, turn=t.id, pause=p.id, rev=t.rev, text=t.text, at=now)
            p.drafted = True

    def _on_gate(self, p, scheduled, now):
        p.gate_started = True
        self.log.add("gate_started", self.call, turn=p.turn, pause=p.id, actual=scheduled,
                     available=now, action=now, late_ms=now - scheduled)
        self.fx.start_gate(self.call, p.id, scheduled, now)

    def _on_fallback(self, p, scheduled, now):
        self._confirm(p, "fallback", scheduled, now)

    def gate_scored(self, pause_id, score, now):
        p = self.pause
        live = bool(p and p.open and p.id == pause_id)
        self.log.add("gate_scored", self.call, pause=pause_id, available=now, action=now, score=score, used=live)
        if live and score >= self.cfg["gate_threshold"]:
            self._confirm(p, "fast", now, now)

    def _confirm(self, p, path, actual, now):
        t = self.turn
        p.open = False
        t.state = "confirmed"
        self.log.add("confirmed", self.call, turn=t.id, pause=p.id, rev=t.rev, actual=actual, available=now,
                     action=now, path=path, silence_ms=now - p.actual)
        self.reply, self.turn = t, None
        self.fx.start_finalize(self.call, t.id, p.actual, now)

    # --- transcript -----------------------------------------------------
    def transcript(self, turn_id, text, audio_end, now, final=False):
        t = self.turn if self.turn and self.turn.id == turn_id else \
            self.reply if self.reply and self.reply.id == turn_id else None
        if t is None or t.state in ("ready", "playing", "done", "cancelled"):
            return
        new = canonical(text)
        if new != t.text:
            old, t.text, t.rev = t.text, new, t.rev + 1
            self.log.add("transcript", self.call, turn=t.id, rev=t.rev, actual=audio_end, available=now,
                         action=now, text=new, previous=old, final=final)
            self._invalidate("recognizer_revises", now, now, t)
        if final:
            t.state = "ready"
            d = t.draft
            ok = bool(d and d["rev"] == t.rev)
            self.log.add("prompt_ready", self.call, turn=t.id, rev=t.rev, actual=audio_end, available=now,
                         action=now, text=t.text, draft_survived=ok, draft_pause=d["pause"] if d else None)

    def _invalidate(self, reason, now, actual, t=None):
        t = t or self.turn
        if t and t.draft:
            d, t.draft = t.draft, None
            self.log.add("draft_invalidated", self.call, turn=t.id, pause=d["pause"], rev=d["rev"],
                         actual=actual, available=now, action=now, reason=reason, draft_text=d["text"],
                         new_text=t.text)
            self.fx.cancel_generation(self.call, t.id, now)

    # --- reply ----------------------------------------------------------
    def playback_started(self, turn_id, now):
        """Returns False, and nothing may be played, unless this turn is still live."""
        r = self.reply
        if not (r and r.id == turn_id and r.state == "ready"):
            return False
        r.state = "playing"
        self.log.add("playback_started", self.call, turn=turn_id, rev=r.rev, actual=now, available=now, action=now)
        return True

    def playback_finished(self, turn_id, now):
        r = self.reply
        if r and r.id == turn_id and r.state == "playing":
            r.state, self.reply = "done", None
            self.log.add("playback_finished", self.call, turn=turn_id, actual=now, available=now, action=now)

    def _interrupt_reply(self, actual, available):
        r = self.reply
        if r is None:
            return
        playing, self.reply = r.state == "playing", None
        r.state, r.draft = "cancelled", None
        if playing:
            self.fx.stop_playback(self.call, r.id, available)
        self.fx.cancel_generation(self.call, r.id, available)
        self.log.add("reply_interrupted", self.call, turn=r.id, actual=actual, available=available,
                     action=available, audio_had_started=playing)

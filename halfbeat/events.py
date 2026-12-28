"""Event log. Every record carries three times in ms on the common (audio) clock:
actual (when it happened), available (when software could know) and action (when we acted)."""
import json


class EventLog:
    def __init__(self, path=None):
        self.records, self._f = [], open(path, "w") if path else None

    def add(self, event, call, *, turn=None, pause=None, rev=None, actual=None, available=None, action=None, **data):
        r = dict(event=event, call=call, turn=turn, pause=pause, rev=rev,
                 t_actual=actual, t_available=available, t_action=action, **data)
        self.records.append(r)
        if self._f:
            self._f.write(json.dumps(r) + "\n")
        return r

    def of(self, event, **match):
        return [r for r in self.records if r["event"] == event and all(r.get(k) == v for k, v in match.items())]

    def close(self):
        if self._f:
            self._f.close()

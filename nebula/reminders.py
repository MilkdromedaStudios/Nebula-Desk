"""Reminders and routines, kept on this PC. A reminder is something Nebula
says at a set time (optionally repeating); a routine is a background agent
task that runs on a schedule ("every weekday at 8: summarize tech news")."""
import datetime as dt, json, threading, time, uuid
from pathlib import Path
from . import settings
from .core import next_run

REPEATS = ("", "hourly", "daily", "weekdays", "weekly")
KINDS = ("hourly", "daily", "weekdays", "weekly")
CATCH_UP = 12 * 3600      # a routine missed while the PC was off runs once if it's this recent


def _local(ts): return dt.datetime.fromtimestamp(ts)


class _Store:
    """A small thread-safe JSON list, shared by the UI and worker threads."""
    NAME = ""
    def __init__(self, path=None):
        self.path = Path(path) if path else settings.ROOT / self.NAME; self.lock = threading.RLock(); self._items = None
    def _load(self):
        if self._items is None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._items = [d for d in data if self.valid(d)] if isinstance(data, list) else []
            except (OSError, ValueError): self._items = []
        return self._items
    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self._items, indent=2, ensure_ascii=False), encoding="utf-8"); tmp.replace(self.path)
    @staticmethod
    def valid(d): return isinstance(d, dict) and bool(d.get("id"))
    def all(self):
        with self.lock: return [dict(d) for d in self._load()]
    def get(self, ident):
        with self.lock: return next((dict(d) for d in self._load() if d["id"] == ident), None)
    def remove(self, ident):
        with self.lock:
            items = self._load(); keep = [d for d in items if d["id"] != ident]
            if len(keep) == len(items): return False
            self._items = keep; self._save(); return True
    def clear(self):
        with self.lock:
            self._items = []
            try: self.path.unlink()
            except FileNotFoundError: pass


class Reminders(_Store):
    NAME = "reminders.json"
    @staticmethod
    def valid(d):
        return isinstance(d, dict) and bool(d.get("id")) and isinstance(d.get("text"), str) and isinstance(d.get("due"), (int, float))

    def add(self, text, when, repeat="", now=None):
        """when: a datetime (local) or epoch seconds."""
        text = " ".join(str(text or "").split())[:300] or "Here's your reminder."
        due = when.timestamp() if isinstance(when, dt.datetime) else float(when)
        now = time.time() if now is None else now
        if due < now - 60: raise ValueError("That time has already passed.")
        if due > now + 400 * 86400: raise ValueError("That's more than a year away.")
        item = dict(id=uuid.uuid4().hex[:10], text=text, due=due, repeat=repeat if repeat in REPEATS else "", created=now)
        with self.lock:
            items = self._load()
            if len(items) >= 300: raise ValueError("You have too many reminders. Remove some in Nebula's hub first.")
            items.append(item); self._save()
        return item

    def upcoming(self):
        return sorted(self.all(), key=lambda d: d["due"])

    def pop_due(self, now=None):
        """Reminders that are due: one-offs are removed, repeating ones move to their next time."""
        now = time.time() if now is None else now; out = []
        with self.lock:
            items = self._load(); changed = False
            for d in list(items):
                if d["due"] > now: continue
                out.append(dict(d)); changed = True
                if d.get("repeat"):
                    when = _local(d["due"])
                    sched = dict(kind=d["repeat"], time=f"{when:%H:%M}", day=when.weekday())
                    d["due"] = next_run(sched, max(_local(now), when)).timestamp()
                else: items.remove(d)
            if changed: self._save()
        return out

    def snooze(self, item, minutes=10, now=None):
        now = time.time() if now is None else now
        return self.add(item.get("text", ""), now + minutes * 60, "", now)


class Routines(_Store):
    NAME = "routines.json"
    @staticmethod
    def valid(d):
        return (isinstance(d, dict) and bool(d.get("id")) and isinstance(d.get("prompt"), str) and isinstance(d.get("schedule"), dict)
                and d["schedule"].get("kind") in KINDS)

    def add(self, prompt, schedule, now=None):
        prompt = " ".join(str(prompt or "").split())[:2000]
        if len(prompt) < 4: raise ValueError("Describe what the routine should do.")
        kind = schedule.get("kind")
        if kind not in KINDS: raise ValueError("Pick how often it runs.")
        sched = dict(kind=kind, time=str(schedule.get("time") or "09:00")[:5], day=int(schedule.get("day") or 0) % 7)
        now = time.time() if now is None else now
        item = dict(id=uuid.uuid4().hex[:10], prompt=prompt, schedule=sched, enabled=True, created=now, last_run=None,
                    next=next_run(sched, _local(now)).timestamp())
        with self.lock:
            items = self._load()
            if len(items) >= 50: raise ValueError("That's a lot of routines. Remove some in Nebula's hub first.")
            items.append(item); self._save()
        return item

    def set_enabled(self, ident, enabled, now=None):
        now = time.time() if now is None else now
        with self.lock:
            for d in self._load():
                if d["id"] == ident:
                    d["enabled"] = bool(enabled)
                    if enabled: d["next"] = next_run(d["schedule"], _local(now)).timestamp()
                    self._save(); return True
        return False

    def mark_run(self, ident, now=None):
        now = time.time() if now is None else now
        with self.lock:
            for d in self._load():
                if d["id"] == ident:
                    d["last_run"] = now; d["next"] = next_run(d["schedule"], _local(now)).timestamp(); self._save(); return True
        return False

    def pop_due(self, now=None):
        """Enabled routines whose time has come. A run missed long ago (the PC
        was off) is skipped rather than replayed; one missed recently runs once."""
        now = time.time() if now is None else now; out = []
        with self.lock:
            changed = False
            for d in self._load():
                nxt = d.get("next")
                if not isinstance(nxt, (int, float)):
                    d["next"] = next_run(d["schedule"], _local(now)).timestamp(); changed = True; continue
                if not d.get("enabled", True) or nxt > now: continue
                if now - nxt <= CATCH_UP: out.append(dict(d)); d["last_run"] = now
                d["next"] = next_run(d["schedule"], _local(now)).timestamp(); changed = True
            if changed: self._save()
        return out


REMINDERS = Reminders()
ROUTINES = Routines()

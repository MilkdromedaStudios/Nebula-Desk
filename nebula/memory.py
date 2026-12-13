"""Nebula's long-term memory: short facts you told it (or that it noticed you
rely on), plus the recent conversation, kept only on this PC and handed back
to the model as context when they're relevant. Never screenshots."""
import json, re, threading, time, uuid
from pathlib import Path
from . import settings
from .core import words

FILE = settings.ROOT / "memory.json"
HISTORY = settings.ROOT / "history.json"
MAX = 150
HISTORY_TURNS = 6
HISTORY_TTL = 12 * 3600          # older conversations aren't picked up again
SECRET = re.compile(r"\b(passwords?|passcodes?|pin(?: code| number)?|ssn|social security|credit card|card number|cvv|cvc|"
                    r"api key|secret key|private key|seed phrase|recovery phrase|bank account|routing number|2fa|otp)\b", re.I)


def _norm(text):
    return " ".join(sorted(words(text)))


class Memory:
    """Thread-safe list of dict(id, text, created, source) in memory.json."""
    def __init__(self, path=None):
        self.path = Path(path) if path else FILE; self.lock = threading.Lock()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return [m for m in data if isinstance(m, dict) and isinstance(m.get("text"), str) and m.get("id")] if isinstance(data, list) else []
        except (OSError, ValueError): return []

    def _save(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8"); tmp.replace(self.path)

    def all(self):
        with self.lock: return sorted(self._load(), key=lambda m: -float(m.get("created") or 0))

    def count(self): return len(self.all())

    def add(self, text, source="user", now=None):
        """Store a fact. Raises ValueError for empty, oversized or secret-looking text."""
        text = " ".join(str(text or "").split()).strip(" .")
        if len(text) < 3: raise ValueError("That's too short to remember.")
        if len(text) > 300: raise ValueError("That's too long to remember. Keep it to a sentence or two.")
        if SECRET.search(text): raise ValueError("I don't keep passwords, card numbers or other secrets.")
        now = time.time() if now is None else now; key = _norm(text)
        with self.lock:
            items = [m for m in self._load() if _norm(m["text"]) != key]
            item = dict(id=uuid.uuid4().hex[:10], text=text, created=now, source=source if source in ("user", "auto") else "user")
            items.insert(0, item)
            if len(items) > MAX:   # drop the oldest automatic notes first, then the oldest of all
                autos = sorted((m for m in items if m.get("source") == "auto"), key=lambda m: float(m.get("created") or 0))
                for m in autos[:len(items) - MAX]: items.remove(m)
                items = sorted(items, key=lambda m: -float(m.get("created") or 0))[:MAX]
            self._save(items); return item

    def remove(self, ident):
        with self.lock:
            items = self._load(); keep = [m for m in items if m.get("id") != ident]
            if len(keep) != len(items): self._save(keep)
            return len(items) - len(keep)

    def forget(self, query):
        """Remove the memories that best match the words in query. Returns their texts."""
        want = words(query)
        if not want: return []
        with self.lock:
            items = self._load(); scored = []
            for m in items:
                have = words(m["text"]); overlap = len(want & have)
                if overlap and overlap / len(want) >= .5: scored.append((overlap / len(want), m))
            if not scored: return []
            best = max(s for s, _ in scored); gone = [m for s, m in scored if s >= best]
            self._save([m for m in items if m not in gone]); return [m["text"] for m in gone]

    def clear(self):
        with self.lock:
            for p in (self.path, self.path.with_suffix(".tmp")):
                try: p.unlink()
                except FileNotFoundError: pass

    def recall(self, prompt, n=6):
        """Memories worth giving the model for this prompt: the relevant ones,
        topped up with the newest things the user asked Nebula to remember."""
        items = self.all(); want = words(prompt); scored = []
        for m in items:
            overlap = len(want & words(m["text"]))
            if overlap: scored.append((overlap, float(m.get("created") or 0), m["text"]))
        out = [t for _, _, t in sorted(scored, reverse=True)[:n]]
        for m in items:
            if len(out) >= min(n, 3): break
            if m.get("source") == "user" and m["text"] not in out: out.append(m["text"])
        return out[:n]


def load_history(path=None, now=None):
    """Recent conversation turns from the last session, if it was recent."""
    path = Path(path) if path else HISTORY; now = time.time() if now is None else now
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or now - float(data.get("saved") or 0) > HISTORY_TTL: return []
        return [dict(user=str(t.get("user", ""))[:1200], assistant=str(t.get("assistant", ""))[:1200])
                for t in data.get("turns", []) if isinstance(t, dict)][-HISTORY_TURNS:]
    except (OSError, ValueError, TypeError): return []


def save_history(turns, path=None, now=None):
    path = Path(path) if path else HISTORY
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(saved=time.time() if now is None else now, turns=list(turns)[-HISTORY_TURNS:])
        tmp = path.with_suffix(".tmp"); tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8"); tmp.replace(path)
    except OSError: pass


def clear_history(path=None):
    try: (Path(path) if path else HISTORY).unlink()
    except FileNotFoundError: pass


STORE = Memory()

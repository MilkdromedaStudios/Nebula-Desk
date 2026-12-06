"""Skills Nebula teaches itself: short how-tos for operating apps, kept only
on this PC and fed back to the model when a later request looks similar."""
import json, threading, time
from . import settings
from .core import upsert_skill, relevant_skills

FILE = settings.ROOT / "skills.json"
_lock = threading.Lock()

def load():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return [s for s in data if isinstance(s, dict)] if isinstance(data, list) else []
    except (OSError, ValueError): return []

def save(skills):
    settings.ROOT.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp"); tmp.write_text(json.dumps(skills, indent=2, ensure_ascii=False), encoding="utf-8"); tmp.replace(FILE)

def learn(app, task, how):
    with _lock: save(upsert_skill(load(), app, task, how, time.time()))

def recall(prompt, app=""):
    with _lock: return relevant_skills(load(), prompt, app)

def count(): return len(load())

def forget():
    with _lock:
        try: FILE.unlink()
        except FileNotFoundError: pass

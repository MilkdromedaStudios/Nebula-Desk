"""Nebula's natural voice: Supertonic 2 (Supertone Inc., OpenRAIL-M model,
MIT sample code) run on this PC with ONNX Runtime. Free, offline after a
one-time download, and it never uses the Groq quota.

The model (about 255 MB) isn't shipped in the installer: the user downloads it
from Hugging Face in Settings. Every file is pinned to a revision and checked
against its SHA-256 before it's used."""
import hashlib, json, os, queue, re, threading, time, unicodedata
from pathlib import Path
from . import settings

REV = "75e6727618a02f323c720cba9478152d4bc16ca4"
BASE = f"https://huggingface.co/Supertone/supertonic-2/resolve/{REV}/"
FILES = {   # path: (sha256, bytes)
    "onnx/duration_predictor.onnx": ("6d556b3691165c364be91dc0bd894656b5949f5acd2750d8ec2f954010845011", 1521526),
    "onnx/text_encoder.onnx": ("dd5f535ed629f7df86071043e15f541ce1b2ab7f1bdbce4c7892b307bca79fa3", 27431318),
    "onnx/vector_estimator.onnx": ("105e9d66fd8756876b210a6b4aa03fc393b1eaca3a8dadcc8d9a3bc785c86a35", 132471364),
    "onnx/vocoder.onnx": ("19bd51f47a186069c752403518a40f7ea4c647455056d2511f7249691ecddf7c", 101405066),
    "onnx/tts.json": ("ee531d9af9b80438a2ed703e22155ee6c83b12595ab22fd3bb6de94c7502fe96", None),
    "onnx/unicode_indexer.json": ("b7662a73a0703f43b97c0f2e089f8e8325e26f5d841aca393b5a54c509c92df1", None),
    "voice_styles/F1.json": ("6106950ebeb8a5da29ea22075f605db659cd07dbc288a68292543d9129aa250f", None),
    "voice_styles/F2.json": ("8b97feb16d79ac0447136796708feac5f83dbabe92a5be1168212653c38729ae", None),
    "voice_styles/F3.json": ("7eda5bccb4e6eb7f228fa182462d5fcf982d77628234603599027f0734d70c29", None),
    "voice_styles/F4.json": ("e056fc2bee393edc8bff761eb28f33fb461e8dad828c3b05348a010ac1b7bb79", None),
    "voice_styles/F5.json": ("ce7645ad7e3c13cca04e0d62bf890ef9ac401988005ba8f5e9c9b59257bc6931", None),
    "voice_styles/M1.json": ("a04c823cbda6dd1c7de131ec68fea83bbb70d7f29d61623304eb871e3b83b5a1", None),
    "voice_styles/M2.json": ("7ddd07bf873a3fd67d09ef4e8293b486beb658158b47e371166198e4c6926072", None),
    "voice_styles/M3.json": ("e8e77a56459e4dc8cdfeb88e6f778dc9a0adf22e1184414f4b0e82a5d1edbe72", None),
    "voice_styles/M4.json": ("95322725e4d25d9ed4e7dcccbf0f3726b0e9a2471d876b7942373218dbd30174", None),
    "voice_styles/M5.json": ("be52f82327da63ff18481ce2dd8060c7df432e0168d748745ef3e21b92d706a5", None),
    "LICENSE": (None, None),
}
SIZE_MB = 255
STYLES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
PREFIX = "natural:"
DEFAULT = PREFIX + "F1"
STEPS = 8          # denoising steps: 8 is the reference default and costs ~10% more than 5
LANGS = {"en", "es", "pt", "fr", "ko"}

def label(style):
    return f"Natural · {'Woman' if style.startswith('F') else 'Man'} {style[1:]}"

def natural_choices():
    return [(label(s), PREFIX + s) for s in STYLES]

def folder():
    return settings.ROOT / "voices" / "supertonic-2"

def installed(root=None):
    root = Path(root or folder())
    return all((root / p).is_file() and (size is None or (root / p).stat().st_size == size) for p, (_, size) in FILES.items())

def download(progress=lambda done, total: None, cancelled=lambda: False, root=None):
    """Fetch the model once, checking each file's SHA-256; resumable per file."""
    import requests
    root = Path(root or folder()); total = sum(s for _, s in FILES.values() if s) ; done = 0
    for path, (want, size) in FILES.items():
        dest = root / path
        if dest.is_file() and (size is None or dest.stat().st_size == size) and (want is None or _sha(dest) == want):
            done += size or 0; progress(done, total); continue
        dest.parent.mkdir(parents=True, exist_ok=True); h = hashlib.sha256(); part = dest.with_suffix(dest.suffix + ".part")
        with requests.get(BASE + path, stream=True, timeout=(10, 60), headers={"User-Agent": "NebulaDesk"}) as r:
            r.raise_for_status()
            with open(part, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    if cancelled(): f.close(); part.unlink(missing_ok=True); raise RuntimeError("Download cancelled.")
                    f.write(chunk); h.update(chunk)
                    if size: done += len(chunk); progress(done, total)
        if want and h.hexdigest() != want:
            part.unlink(missing_ok=True); raise RuntimeError("A voice file didn't match its checksum, so it was discarded. Try again.")
        os.replace(part, dest)
    return root

def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

# ---------------------------------------------------------------- text -----

_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿️‍]+")
_SWAP = {"–": "-", "‑": "-", "—": ", ", "“": '"', "”": '"', "‘": "'", "’": "'", "´": "'", "`": "'", "_": " ", "|": ", ",
         "#": " number ", "=": " equals ", "@": " at ", "&": " and ", "→": ", then ", "←": " ", "•": ", ", "…": "...",
         "×": " times ", "°": " degrees", "\\": " ", "[": " ", "]": " ", "{": " ", "}": " ", "^": " ", "*": " ", "<": " ", ">": " "}

def prepare(text, allowed=None):
    """Plain sentence the model can read: unsupported characters dropped, spacing
    tidied, closing punctuation added. `allowed` is the model's character set."""
    t = _EMOJI.sub(" ", str(text))
    for a, b in _SWAP.items(): t = t.replace(a, b)
    t = re.sub(r"\b(e\.g\.|eg\.),?", "for example,", t); t = re.sub(r"\bi\.e\.,?", "that is,", t)
    t = unicodedata.normalize("NFKD", t)
    if allowed is not None: t = "".join(c if c in allowed else " " for c in t)
    t = re.sub(r"\s+", " ", t).strip(); t = re.sub(r" ([,.!?;:])", r"\1", t); t = re.sub(r"([,.!?;:])\1+", r"\1", t)
    t = re.sub(r"^[,.;: ]+", "", t)
    if t and not re.search(r"[.!?;:,'\")»]$", t): t += "."
    return t

def chunks(text, limit=240):
    """Sentences grouped up to `limit` characters, so speech can start after the first."""
    out, cur = [], ""
    for s in re.split(r"(?<=[.!?;])\s+", text.strip()):
        while len(s) > limit:
            cut = s.rfind(" ", 0, limit); cut = cut if cut > 0 else limit
            if cur: out.append(cur); cur = ""
            out.append(s[:cut].strip()); s = s[cut:].strip()
        if cur and len(cur) + 1 + len(s) > limit: out.append(cur); cur = s
        else: cur = (cur + " " + s).strip()
    if cur: out.append(cur)
    return [c for c in out if c]

def level(wav, target=.1, ceiling=.95):
    """Bring speech to a comfortable loudness (about -20 dBFS) without clipping."""
    import numpy as np
    if not len(wav): return wav
    rms = float(np.sqrt(np.mean(wav ** 2))); peak = float(np.max(np.abs(wav)))
    if rms < 1e-5: return wav
    return (wav * min(target / rms, ceiling / peak)).astype(np.float32)

def speed_for(rate):
    """Settings speed -5..5 → model speed (1.05 is the model's natural pace)."""
    return round(1.05 * 1.08 ** max(-5, min(5, int(rate or 0))), 3)

# --------------------------------------------------------------- engine ----

class Engine:
    """Text → 44.1 kHz mono float32 samples."""
    def __init__(self, root=None):
        import numpy as np, onnxruntime as ort
        self.np = np; root = Path(root or folder())
        cfg = json.loads((root / "onnx/tts.json").read_text("utf-8"))
        self.rate = cfg["ae"]["sample_rate"]; self.chunk = cfg["ae"]["base_chunk_size"] * cfg["ttl"]["chunk_compress_factor"]
        self.ldim = cfg["ttl"]["latent_dim"] * cfg["ttl"]["chunk_compress_factor"]
        self.index = np.array(json.loads((root / "onnx/unicode_indexer.json").read_text("utf-8")), dtype=np.int64)
        self.allowed = {chr(i) for i in np.nonzero(self.index >= 0)[0]} - {"<", ">"}
        o = ort.SessionOptions(); o.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) - 1)); o.log_severity_level = 3
        load = lambda n: ort.InferenceSession(str(root / "onnx" / n), sess_options=o, providers=["CPUExecutionProvider"])
        self.dp, self.enc, self.est, self.voc = (load(n) for n in ("duration_predictor.onnx", "text_encoder.onnx", "vector_estimator.onnx", "vocoder.onnx"))
        self.root = root; self.styles = {}; self.rng = np.random.default_rng()

    def style(self, name):
        if name not in self.styles:
            d = json.loads((self.root / "voice_styles" / f"{name}.json").read_text("utf-8")); np = self.np
            self.styles[name] = tuple(np.array(d[k]["data"], dtype=np.float32).reshape(d[k]["dims"]) for k in ("style_ttl", "style_dp"))
        return self.styles[name]

    def synth(self, text, style="F1", speed=1.05, lang="en", steps=STEPS):
        np = self.np; text = prepare(text, self.allowed)
        if not text: return np.zeros(0, np.float32)
        lang = lang if lang in LANGS else "en"; tagged = f"<{lang}>{text}</{lang}>"
        ids = self.index[[min(ord(c), len(self.index) - 1) for c in tagged]]; ids = np.where(ids < 0, self.index[ord(" ")], ids)[None, :]
        mask = np.ones((1, 1, ids.shape[1]), np.float32); ttl, dp = self.style(style)
        dur, *_ = self.dp.run(None, {"text_ids": ids, "style_dp": dp, "text_mask": mask}); dur = dur / speed
        emb, *_ = self.enc.run(None, {"text_ids": ids, "style_ttl": ttl, "text_mask": mask})
        n = int(dur[0] * self.rate); frames = max(1, -(-n // self.chunk))
        x = self.rng.standard_normal((1, self.ldim, frames)).astype(np.float32); lmask = np.ones((1, 1, frames), np.float32)
        total = np.array([steps], np.float32)
        for i in range(steps):
            x, *_ = self.est.run(None, {"noisy_latent": x, "text_emb": emb, "style_ttl": ttl, "text_mask": mask,
                                        "latent_mask": lmask, "current_step": np.array([i], np.float32), "total_step": total})
        wav, *_ = self.voc.run(None, {"latent": x})
        return level(wav[0, :n].astype(np.float32))

# -------------------------------------------------------------- speaker ----

class NaturalSpeaker:
    """Same interface as windows.Speaker. One worker thread synthesises the next
    sentence while the current one plays, so long replies start quickly."""
    def __init__(self, player_factory, root=None, engine_factory=None):
        self.player_factory = player_factory; self.root = root; self.engine = None; self.error = ""
        self.engine_factory = engine_factory or Engine
        self.q = queue.Queue(); self.gen = 0; self.busy = False; self.player = None; self.lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True, name="nebula-voice").start()
    def available(self): return installed(self.root)
    def voices(self): return natural_choices() if self.available() else []
    def speak(self, text, voice=DEFAULT, rate=0, lang="en"):
        style = voice[len(PREFIX):] if str(voice).startswith(PREFIX) else "F1"
        with self.lock:
            self.gen += 1; self.busy = bool(text)
            self._drain(); self._halt()
            if text: self.q.put((self.gen, str(text), style if style in STYLES else "F1", speed_for(rate), lang))
    def speaking(self):
        p = self.player
        return self.busy or bool(p and p.playing())
    def stop(self):
        with self.lock: self.gen += 1; self.busy = False; self._drain(); self._halt()
    def warm(self):
        """Load the model ahead of a reply (e.g. while the user is still talking)."""
        if self.available(): self.q.put(None)
    def _drain(self):
        try:
            while True: self.q.get_nowait()
        except queue.Empty: pass
    def _halt(self):
        if self.player:
            try: self.player.stop()
            except Exception: pass
    IDLE = 300   # seconds before the model is unloaded to give back its ~300 MB
    def _run(self):
        while True:
            try: job = self.q.get(timeout=self.IDLE)
            except queue.Empty:
                self.engine = None; continue
            try:
                if self.engine is None: self.engine = self.engine_factory(self.root)
                if job is None: continue
                gen, text, style, speed, lang = job
                if self.player is None: self.player = self.player_factory(self.engine.rate)
                for part in chunks(text):
                    if gen != self.gen: break
                    wav = self.engine.synth(part, style, speed, lang)
                    while gen == self.gen and self.player.playing(): time.sleep(.02)
                    with self.lock:
                        if gen != self.gen: break
                        self.player.play(wav)
                while gen == self.gen and self.player.playing(): time.sleep(.02)
                with self.lock:
                    if gen == self.gen: self.player.close()
            except Exception as e:
                self.error = str(e) or e.__class__.__name__
            finally:
                if job is not None and job[0] == self.gen: self.busy = False


class Voices:
    """What Nebula speaks with: the natural voice once it's downloaded, otherwise
    (or if it fails) a built-in Windows voice. A saved choice of a Windows
    voice is respected."""
    def __init__(self, classic, natural):
        self.classic = classic; self.natural = natural
    def natural_ready(self):
        return bool(self.natural and self.natural.available() and not self.natural.error)
    def choices(self):
        """[(label, value)] for Settings; value "" means the best voice available."""
        out = [("Best available", "")]
        if self.natural and self.natural.available(): out += natural_choices()
        return out + [(f"Windows · {n}", n) for n in self.classic.voices()]
    def speak(self, text, voice="", rate=0, lang="en"):
        voice = voice or (DEFAULT if self.natural_ready() else "")
        if voice.startswith(PREFIX) and self.natural_ready():
            self.classic.stop(); self.natural.speak(text, voice, rate, lang)
        else:
            if self.natural: self.natural.stop()
            self.classic.speak(text, "" if voice.startswith(PREFIX) else voice, int(rate) * 2)
    def speaking(self):
        return bool((self.natural and self.natural.speaking()) or self.classic.speaking())
    def stop(self):
        if self.natural: self.natural.stop()
        self.classic.stop()
    def warm(self):
        if self.natural_ready(): self.natural.warm()

import hashlib, os, tempfile, time, unittest
from pathlib import Path
from unittest import mock
import numpy as np
from nebula import voice


class FakePlayer:
    def __init__(self, rate): self.rate = rate; self.played = []; self.until = 0; self.stops = 0; self.closed = 0
    def play(self, wav): self.played.append(len(wav)); self.until = time.monotonic() + len(wav) / self.rate
    def playing(self): return time.monotonic() < self.until
    def stop(self): self.stops += 1; self.until = 0
    def close(self): self.closed += 1; self.until = 0


class FakeEngine:
    rate = 1000
    def __init__(self, root): self.calls = []
    def synth(self, text, style, speed, lang): self.calls.append((text, style, speed, lang)); return np.zeros(100, np.float32)  # 0.1 s


def wait(pred, limit=3):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if pred(): return True
        time.sleep(.01)
    return False


class Text(unittest.TestCase):
    def test_prepare_keeps_only_what_the_model_reads(self):
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?'%-")
        t = voice.prepare("Open **Settings** → Display #2 & set scale = 125% 🙂", allowed)
        self.assertEqual(t, "Open Settings, then Display number 2 and set scale equals 125%.")
        self.assertTrue(set(t) <= allowed)
        self.assertEqual(voice.prepare("Café — e.g. this"), "Café, for example, this.")
        self.assertEqual(voice.prepare("  "), "")
        self.assertEqual(voice.prepare("Done!"), "Done!")

    def test_chunks_split_on_sentences_and_cap_length(self):
        self.assertEqual(voice.chunks("One. Two? Three!", limit=10), ["One. Two?", "Three!"])
        long = voice.chunks("word " * 120, limit=60)
        self.assertTrue(all(len(c) <= 60 for c in long)); self.assertEqual(" ".join(long).split(), ["word"] * 120)

    def test_speed_and_level(self):
        self.assertEqual(voice.speed_for(0), 1.05)
        self.assertLess(voice.speed_for(-5), 1.05); self.assertGreater(voice.speed_for(5), voice.speed_for(4))
        self.assertEqual(voice.speed_for(99), voice.speed_for(5))
        quiet = (np.sin(np.linspace(0, 200, 4000)) * .02).astype(np.float32)
        loud = voice.level(quiet)
        self.assertAlmostEqual(float(np.sqrt(np.mean(loud ** 2))), .1, places=3); self.assertLessEqual(float(np.abs(loud).max()), .95)
        spike = np.zeros(1000, np.float32); spike[10] = .5
        self.assertAlmostEqual(float(np.abs(voice.level(spike)).max()), .95, places=4)   # never clips
        self.assertEqual(len(voice.level(np.zeros(0, np.float32))), 0)


class Download(unittest.TestCase):
    def fake_files(self, bad=None):
        files = {}
        for p in voice.FILES:
            data = (p * 3).encode() if p != bad else b"tampered"
            files[p] = data
        pinned = {p: (hashlib.sha256((p * 3).encode()).hexdigest(), None) for p in voice.FILES}
        return files, pinned

    def run_download(self, files, pinned, root):
        class R:
            def __init__(self, data): self.data = data
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def raise_for_status(self): pass
            def iter_content(self, n): yield self.data
        get = lambda url, **k: R(files[url[len(voice.BASE):]])
        with mock.patch.dict(voice.FILES, pinned), mock.patch("requests.get", side_effect=get) as g:
            return voice.download(root=root), g

    def test_download_verifies_and_installs(self):
        files, pinned = self.fake_files()
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(voice.FILES, pinned): self.assertFalse(voice.installed(d))
            self.run_download(files, pinned, d)
            with mock.patch.dict(voice.FILES, pinned): self.assertTrue(voice.installed(d))
            _, g = self.run_download(files, pinned, d)          # already there: nothing fetched again
            self.assertEqual(g.call_count, 0)

    def test_tampered_file_is_discarded(self):
        files, pinned = self.fake_files(bad="onnx/vocoder.onnx")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError): self.run_download(files, pinned, d)
            self.assertFalse((Path(d) / "onnx/vocoder.onnx").exists()); self.assertFalse(list(Path(d).rglob("*.part")))

    def test_pinned_to_a_revision_over_https(self):
        self.assertTrue(voice.BASE.startswith("https://huggingface.co/Supertone/supertonic-2/resolve/"))
        self.assertRegex(voice.REV, r"^[0-9a-f]{40}$")
        self.assertTrue(all(len(s) == 64 for s, _ in voice.FILES.values() if s))


class Speaking(unittest.TestCase):
    def speaker(self):
        players = []
        def factory(rate): p = FakePlayer(rate); players.append(p); return p
        s = voice.NaturalSpeaker(factory, root="x", engine_factory=FakeEngine)
        s.available = lambda: True
        return s, players

    def test_speaks_each_sentence_then_releases_the_device(self):
        s, players = self.speaker()
        s.speak("First sentence. Second one!", "natural:M2", 2, "fr")
        self.assertTrue(s.speaking())                       # busy before any audio is ready
        self.assertTrue(wait(lambda: not s.speaking()))
        self.assertEqual([c[1:] for c in s.engine.calls], [("M2", voice.speed_for(2), "fr")])
        self.assertEqual(players[0].played, [100]); self.assertGreaterEqual(players[0].closed, 1)

    def test_stop_cuts_off_and_new_speech_replaces_old(self):
        s, players = self.speaker()
        s.speak(". ".join(f"Sentence {i}" for i in range(40)) + ".", "natural:F1")
        self.assertTrue(wait(lambda: players and players[0].played))
        s.stop(); self.assertFalse(s.busy)
        self.assertTrue(wait(lambda: not s.speaking()))
        self.assertLess(len(s.engine.calls), 40)
        s.speak("Hello.", "natural:nope"); self.assertTrue(wait(lambda: not s.speaking()))
        self.assertEqual(s.engine.calls[-1][1], "F1")       # unknown style falls back

    def test_engine_failure_falls_back_to_windows_voice(self):
        class Broken(FakeEngine):
            def __init__(self, root): raise RuntimeError("bad model")
        s = voice.NaturalSpeaker(FakePlayer, root="x", engine_factory=Broken); s.available = lambda: True
        classic = mock.Mock(); classic.voices.return_value = ["Microsoft Zira"]; classic.speaking.return_value = False
        v = voice.Voices(classic, s)
        v.speak("Hi."); self.assertTrue(wait(lambda: s.error))
        v.speak("Hi again.", "", 1); classic.speak.assert_called_with("Hi again.", "", 2)


class Routing(unittest.TestCase):
    def test_choices_and_routing(self):
        classic = mock.Mock(); classic.voices.return_value = ["Microsoft Zira"]; classic.speaking.return_value = False
        natural = mock.Mock(error=""); natural.available.return_value = False
        v = voice.Voices(classic, natural)
        self.assertEqual(v.choices(), [("Best available", ""), ("Windows · Microsoft Zira", "Microsoft Zira")])
        v.speak("a", "", 1); classic.speak.assert_called_with("a", "", 2)                # not downloaded yet
        v.speak("b", "natural:F2", 0); classic.speak.assert_called_with("b", "", 0)     # saved natural voice, model missing
        natural.available.return_value = True
        self.assertEqual(len(v.choices()), 1 + len(voice.STYLES) + 1)
        v.speak("c"); natural.speak.assert_called_with("c", voice.DEFAULT, 0, "en"); classic.stop.assert_called()
        v.speak("d", "Microsoft Zira", -1); classic.speak.assert_called_with("d", "Microsoft Zira", -2)
        v.stop(); natural.stop.assert_called(); classic.stop.assert_called()
        self.assertEqual(voice.Voices(classic, None).choices()[0], ("Best available", ""))


@unittest.skipUnless(os.environ.get("NEBULA_VOICE_DIR"), "set NEBULA_VOICE_DIR to a downloaded Supertonic 2 folder")
class RealModel(unittest.TestCase):
    def test_synthesises_speech(self):
        e = voice.Engine(os.environ["NEBULA_VOICE_DIR"])
        wav = e.synth("Hi, I'm Nebula. It's 2026.", "F1", 1.05)
        self.assertEqual(e.rate, 44100); self.assertGreater(len(wav) / e.rate, 1); self.assertLess(len(wav) / e.rate, 6)
        self.assertLessEqual(float(np.abs(wav).max()), .95)

import io, json, os, tempfile, unittest
from pathlib import Path
from unittest import mock
from PIL import Image
from nebula import providers, settings, brand
from nebula.providers import Profile, Api, PRESETS
from nebula.agent import Agent
from nebula.tools import Toolbox
from test_tools import Resp, reply


def models(*ids): return Resp({"object": "list", "data": [{"id": i} for i in ids]})
FINAL = json.dumps({"steps": [{"text": "Done."}]})


class Profiles(unittest.TestCase):
    def test_every_preset_once_and_customs_kept(self):
        raw = [{"id": "openai", "preset": "openai", "model": "gpt-5", "base": "https://evil.example/v1"},
               {"id": "ollama", "preset": "ollama", "base": "http://192.168.1.20:11434/v1"},
               {"id": "custom-1", "preset": "custom", "name": "Work", "base": "https://llm.example.com/v1"},
               {"id": "custom-2", "preset": "custom", "base": ""}, {"id": "../x", "preset": "custom", "base": "https://a/v1"}, "junk"]
        ps = providers.load(raw); ids = [p.id for p in ps]
        self.assertEqual(ids[:len(PRESETS)], [p.id for p in PRESETS]); self.assertEqual(ids[len(PRESETS):], ["custom-1"])
        by = {p.id: p for p in ps}
        self.assertEqual(by["openai"].model, "gpt-5"); self.assertEqual(by["openai"].url, "https://api.openai.com/v1")   # a fixed preset's address can't be redirected
        self.assertEqual(by["ollama"].url, "http://192.168.1.20:11434/v1"); self.assertEqual(by["custom-1"].label, "Work")
        self.assertEqual(providers.new_custom_id(ps), "custom-2")
        self.assertEqual(providers.load(None)[0].id, "groq")

    def test_base_urls_must_not_leak_keys(self):
        ok = ("https://api.example.com/v1/", "http://localhost:11434/v1", "http://127.0.0.1:1234/v1", "http://192.168.1.5:8000/v1", "http://box.local/v1")
        for u in ok: self.assertTrue(providers.check_base(u).startswith("http"), u)
        self.assertEqual(providers.check_base("https://api.example.com/v1/"), "https://api.example.com/v1")
        for u in ("http://api.example.com/v1", "ftp://x/v1", "https://user:pw@x.com/v1", "api.example.com", "", "http://8.8.8.8/v1"):
            with self.assertRaises(ValueError, msg=u): providers.check_base(u)

    def test_suggestions_pick_sensible_models(self):
        p = lambda pid: Profile(pid, pid)
        self.assertEqual(providers.suggest(p("openai"), {"gpt-5-mini", "gpt-5", "gpt-5-mini-2025-08-07", "whisper-1", "gpt-5.1-mini"}), "gpt-5.1-mini")
        self.assertEqual(providers.suggest(p("gemini"), {"models/gemini-2.5-flash", "models/gemini-3-flash", "models/gemini-2.5-pro", "models/text-embedding-004"}), "models/gemini-3-flash")
        self.assertEqual(providers.suggest(p("ollama"), {"nomic-embed-text", "llama3.2"}), "llama3.2")
        self.assertIsNone(providers.suggest(Profile("custom-1", "custom"), {"anything"}))
        self.assertEqual(providers.chat_models({"gpt-5", "whisper-1", "text-embedding-3-small", "tts-1", "dall-e-3"}), ["gpt-5"])

    def test_ready_and_headers(self):
        self.assertFalse(Api(Profile("openai", "openai")).ready()); self.assertTrue(Api(Profile("openai", "openai"), "k").ready())
        self.assertTrue(Api(Profile("ollama", "ollama")).ready()); self.assertEqual(Api(Profile("ollama", "ollama")).headers(), {})
        self.assertFalse(Api(Profile("custom-1", "custom")).ready())
        self.assertTrue(Api(Profile("custom-1", "custom", base="https://x/v1")).ready())
        self.assertTrue(providers.as_api("gsk").groq); self.assertFalse(Api(Profile("groq", "groq", base="https://proxy/v1")).groq)


class OtherProviders(unittest.TestCase):
    def openai(self, **kw): return Api(Profile("openai", "openai", **kw), "sk-test")

    def run_ask(self, api, replies, image=None, toolbox=None, model_ids=("gpt-5-mini", "gpt-5")):
        sent = []
        def post(url, **kw): sent.append((url, json.loads(json.dumps(kw)))); return replies.pop(0)
        with mock.patch("nebula.agent.requests.get", return_value=models(*model_ids)) as g, mock.patch("nebula.agent.requests.post", side_effect=post):
            a = Agent(); out = a.ask(api, "hi", image, (), False, False, toolbox)
        return a, out, sent, g

    def test_requests_go_to_the_provider_with_its_key_and_limits(self):
        a, (plan, model, _), sent, g = self.run_ask(self.openai(), [reply(FINAL)])
        self.assertEqual(g.call_args[0][0], "https://api.openai.com/v1/models")
        url, kw = sent[0]
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions"); self.assertEqual(kw["headers"], {"Authorization": "Bearer sk-test"})
        self.assertEqual(model, "gpt-5-mini"); self.assertIn("max_completion_tokens", kw["json"]); self.assertNotIn("reasoning_effort", kw["json"])
        _, _, sent, _ = self.run_ask(Api(Profile("mistral", "mistral", model="mistral-small-latest"), "k"), [reply(FINAL)], model_ids=("mistral-small-latest",))
        self.assertIn("max_tokens", sent[0][1]["json"]); self.assertNotIn("max_completion_tokens", sent[0][1]["json"])

    def test_needs_a_model_when_none_can_be_picked(self):
        api = Api(Profile("custom-1", "custom", base="https://x.example/v1"))
        with mock.patch("nebula.agent.requests.get", return_value=models("a", "b")), self.assertRaisesRegex(RuntimeError, "Choose a model"):
            Agent().ask(api, "hi", None, (), False)

    def png(self):
        b = io.BytesIO(); Image.new("RGB", (64, 64), "white").save(b, "PNG"); return b.getvalue()

    def test_text_only_model_drops_the_screenshot_and_remembers(self):
        a, (_, model, _), sent, _ = self.run_ask(self.openai(model="gpt-5"), [Resp({"error": "no images"}, 400), reply(FINAL)], image=self.png())
        self.assertIsInstance(sent[0][1]["json"]["messages"][1]["content"], list)
        retry = sent[1][1]["json"]["messages"][1]["content"]
        self.assertIsInstance(retry, str); self.assertFalse(json.loads(retry)["screenshot"])
        self.assertIn(("https://api.openai.com/v1", "gpt-5"), a.no_vision)

    def test_vision_none_never_sends_images_and_separate_vision_model(self):
        _, (_, model, _), sent, _ = self.run_ask(self.openai(model="gpt-5", vision="none"), [reply(FINAL)], image=self.png())
        self.assertIsInstance(sent[0][1]["json"]["messages"][1]["content"], str); self.assertEqual(model, "gpt-5")
        _, (_, model, _), sent, _ = self.run_ask(self.openai(model="gpt-5-mini", vision="gpt-5"), [reply(FINAL)], image=self.png())
        self.assertEqual(model, "gpt-5"); self.assertIsInstance(sent[0][1]["json"]["messages"][1]["content"], list)

    def test_model_without_tools_or_json_mode_still_answers(self):
        box = Toolbox(self.openai(), None, web=True, controls=False, learn=False)
        a, (plan, _, _), sent, _ = self.run_ask(self.openai(), [Resp({}, 400), Resp({}, 400), reply(FINAL)], toolbox=box)
        self.assertIn("tools", sent[0][1]["json"]); self.assertNotIn("tools", sent[1][1]["json"])
        self.assertIn("response_format", sent[1][1]["json"]); self.assertNotIn("response_format", sent[2][1]["json"])
        self.assertEqual(plan.steps[0].text, "Done.")

    def test_groq_only_search_is_not_used_elsewhere(self):
        box = Toolbox(self.openai()); box.models = {"openai/gpt-oss-20b"}
        with mock.patch.object(Toolbox, "_duckduckgo", return_value=[]), mock.patch.object(Toolbox, "_wikipedia", return_value=[("T", "https://en.wikipedia.org/wiki/T", "s")]), \
             mock.patch("nebula.tools.requests.post") as post:
            self.assertIn("wikipedia", box.web_search("x")); post.assert_not_called()

    def test_transcription_uses_the_providers_speech_model(self):
        with mock.patch("nebula.agent.requests.get", return_value=models("gpt-5", "whisper-1")), \
             mock.patch("nebula.agent.requests.post", return_value=Resp({"text": " hello "})) as post:
            self.assertEqual(Agent().transcribe(self.openai(), b"RIFF"), "hello")
        self.assertEqual(post.call_args[0][0], "https://api.openai.com/v1/audio/transcriptions"); self.assertEqual(post.call_args[1]["data"]["model"], "whisper-1")
        with mock.patch("nebula.agent.requests.get", return_value=models("deepseek-chat")), self.assertRaises(RuntimeError):
            Agent().transcribe(Api(Profile("deepseek", "deepseek"), "k"), b"RIFF")

    def test_errors_name_the_provider(self):
        from nebula import groq
        groq.active["name"] = "OpenAI"
        try:
            with self.assertRaisesRegex(RuntimeError, "OpenAI rejected"): groq.check(Resp({}, 401))
            with self.assertRaisesRegex(RuntimeError, "OpenAI doesn't have that model"): groq.check(Resp({}, 404))
        finally: groq.active["name"] = "Groq"


class Keys(unittest.TestCase):
    def test_each_provider_has_its_own_key_store(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(settings, "ROOT", Path(d)), mock.patch.object(settings, "KEYFILE", Path(d) / "groq.key"):
            self.assertEqual(settings._keyfile("groq"), Path(d) / "groq.key"); self.assertEqual(settings._keyfile("openai"), Path(d) / "keys" / "openai.key")
            self.assertEqual(settings._account("groq"), "groq"); self.assertEqual(settings._account("custom-1"), "api:custom-1")
            for bad in ("../x", "A", ""):
                with self.assertRaises(ValueError): settings.get_key(bad)
            store = {}
            fake = mock.Mock(get_password=lambda s, a: store.get(a), set_password=lambda s, a, v: store.__setitem__(a, v), delete_password=lambda s, a: store.pop(a))
            with mock.patch.dict("sys.modules", keyring=fake), mock.patch("sys.platform", "linux"):
                settings.set_key("sk-1", "openai"); settings.set_key("gsk-1")
                self.assertEqual((settings.get_key("openai"), settings.get_key(), settings.get_key("gemini")), ("sk-1", "gsk-1", ""))
                settings.set_key("", "openai"); self.assertEqual(settings.get_key("openai"), "")


class CursorLook(unittest.TestCase):
    def test_colors_and_settings(self):
        self.assertEqual(brand.cursor_colors({}), (None, "#ffffff", (brand.VIOLET, brand.CYAN)))
        self.assertEqual(brand.cursor_colors({"cursor_style": "white"})[:2], ("#ffffff", "#111111"))
        fill, outline, trail = brand.cursor_colors({"cursor_style": "custom", "cursor_fill": "#34d399", "cursor_outline": "#064e3b"})
        self.assertEqual((fill, outline, trail[0]), ("#34d399", "#064e3b", "#34d399"))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(settings, "CONFIG", Path(d) / "s.json"):
            (Path(d) / "s.json").write_text(json.dumps({"size": 38, "cursor_fill": "red", "cursor_style": "zebra", "provider": "../x", "providers": "no"}))
            c = settings.load()
            self.assertEqual((c["size"], c["cursor_fill"], c["cursor_style"], c["provider"], c["providers"]), (38, "#8b5cf6", "nebula", "groq", []))
            (Path(d) / "s.json").write_text(json.dumps({"size": 38})); self.assertEqual(settings.load()["size"], 28)   # old default → new smaller arrow
            (Path(d) / "s.json").write_text(json.dumps({"size": 50})); self.assertEqual(settings.load()["size"], 50)

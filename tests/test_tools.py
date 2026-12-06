import json, tempfile, unittest
from pathlib import Path
from unittest import mock
from nebula.core import *
from nebula import agent as agent_mod, tools as tools_mod, skills
from nebula.agent import Agent
from nebula.groq import RateLimited
from nebula.tools import Toolbox

class Resp:
    def __init__(self, data=None, status=200, headers=None, text=""):
        self._d = data; self.status_code = status; self.headers = headers or {}; self.text = text; self.ok = status < 400
    def json(self): return self._d

def reply(content=None, calls=None):
    return Resp({"choices": [{"message": {"content": content, "tool_calls": calls}}]})

def call(name, args, i="c1"):
    return {"id": i, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}

MODELS = Resp({"data": [{"id": "openai/gpt-oss-120b"}, {"id": "openai/gpt-oss-20b"}]})
FINAL = json.dumps({"steps": [{"text": "Open Format, then Word Wrap.", "element_id": "e2", "action": "click"}], "sources": ["https://example.com/a", "javascript:alert(1)"]})

class CoreTools(unittest.TestCase):
    def test_extract_json_tolerates_prose(self):
        self.assertEqual(extract_json('Sure! {"steps": []} hope that helps')["steps"], [])
        with self.assertRaises(ValueError): extract_json("no json here")
    def test_element_targets_become_physical_clicks(self):
        p = parse_plan(FINAL, (), False, {"2": (640, 32)})
        s = p.steps[0]; self.assertEqual(s.physical, (640, 32)); self.assertIsNone(s.point); self.assertEqual(s.action.kind, "click")
        self.assertEqual(p.sources, ("https://example.com/a",))
        self.assertEqual(allowed_actions(p, False).steps[0].physical, (640, 32))
        self.assertIsNone(allowed_actions(p, False).steps[0].action)
        self.assertIsNone(parse_plan(FINAL, (), False, {}).steps[0].action)   # unknown element: no blind click
    def test_skills_dedupe_cap_and_recall(self):
        s = upsert_skill([], "Notepad", "turn on word wrap", "Format > Word Wrap", 1)
        s = upsert_skill(s, "notepad", "Turn on word-wrap", "View > Word wrap", 2)
        self.assertEqual(len(s), 1); self.assertEqual(s[0]["how"], "View > Word wrap")
        s = upsert_skill(s, "msedge", "clear browsing history", "ctrl+shift+delete", 3)
        self.assertEqual(relevant_skills(s, "how do I turn on word wrap?", "notepad")[0]["app"], "notepad")
        self.assertEqual(relevant_skills(s, "what's the weather", "notepad"), [])
        many = []
        for i in range(MAX_SKILLS + 5): many = upsert_skill(many, "a", f"task {i}", "x", i)
        self.assertEqual(len(many), MAX_SKILLS)
        with self.assertRaises(ValueError): upsert_skill([], "a", "", "x", 0)
    def test_urls_and_addresses(self):
        self.assertEqual(check_url("https://example.com/x")[1], "example.com")
        for bad in ("file:///C:/x", "http://localhost:8080", "http://printer.local/", "http://intranet/", "https://u:p@example.com"):
            with self.assertRaises(ValueError): check_url(bad)
        for ip in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "::ffff:10.0.0.1"): self.assertTrue(blocked_ip(ip))
        self.assertFalse(blocked_ip("93.184.216.34"))
    def test_html_text(self):
        t, body = html_text("<html><title> Hi </title><script>x()</script><nav>menu</nav><p>Hello <b>world</b></p><p>Two</p></html>")
        self.assertEqual(t, "Hi"); self.assertEqual(body, "Hello world\nTwo")
    def test_parse_ddg(self):
        html = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fp&rut=1">Example <b>page</b></a>'
                '<a class="result__snippet" href="x">A <b>useful</b> snippet</a>'
                '<a class="result__a" href="https://duckduckgo.com/y.js?ad=1">Ad</a>')
        self.assertEqual(parse_ddg(html), [("Example page", "https://example.com/p", "A useful snippet")])
    def test_logical_point(self):
        screens = [(0, 0, 1280, 720, 1.5), (1920, 0, 1920, 1080, 1.0)]
        self.assertEqual(logical_point((960, 540), screens), (640, 360))
        self.assertEqual(logical_point((2000, 10), screens), (2000, 10))

class ToolLoop(unittest.TestCase):
    def box(self):
        b = Toolbox("k", None, web=True, controls=False, learn=True); return b
    def test_searches_then_answers(self):
        b = self.box(); posts = [reply(None, [call("web_search", {"query": "notepad word wrap"})]), reply(FINAL)]
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agent.requests.post", side_effect=posts) as post, \
             mock.patch.object(Toolbox, "web_search", return_value="- Word wrap is under Format\n  https://example.com/a") as ws:
            plan, model, _ = Agent().ask("k", "how do I turn on word wrap in notepad", None, (), False, False, b)
        ws.assert_called_once_with(query="notepad word wrap")
        msgs = post.call_args_list[1].kwargs["json"]["messages"]
        self.assertEqual(msgs[-1]["role"], "tool"); self.assertIn("Format", msgs[-1]["content"])
        self.assertEqual(msgs[-2]["tool_calls"][0]["function"]["name"], "web_search")
        self.assertEqual(plan.steps[0].text, "Open Format, then Word Wrap."); self.assertEqual(plan.sources, ("https://example.com/a",))
        ctx = json.loads(post.call_args_list[0].kwargs["json"]["messages"][1]["content"])
        self.assertEqual(ctx["tools"], ["web_search", "read_page", "remember"])
    def test_tool_rounds_are_capped(self):
        b = self.box(); looping = [reply(None, [call("web_search", {"query": f"q{i}"})]) for i in range(agent_mod.MAX_TOOL_ROUNDS)] + [reply(FINAL)]
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", side_effect=looping) as post, \
             mock.patch.object(Toolbox, "web_search", return_value="r"):
            Agent().ask("k", "q", None, (), False, False, b)
        self.assertEqual(post.call_args_list[-1].kwargs["json"]["tool_choice"], "none")
    def test_repairs_a_non_json_reply_once(self):
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", side_effect=[reply("Sure, here you go"), reply(FINAL)]):
            plan, _, _ = Agent().ask("k", "q", None, (), False, False, self.box())
        self.assertEqual(len(plan.steps), 1)
    def test_without_tools_uses_json_mode(self):
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", return_value=reply(FINAL)) as post:
            Agent().ask("k", "q", None, (), False)
        sent = post.call_args.kwargs["json"]; self.assertNotIn("tools", sent); self.assertEqual(sent["response_format"], {"type": "json_object"})
    def test_rate_limit_inside_a_tool_propagates(self):
        b = self.box(); b.models = {"openai/gpt-oss-20b"}
        with mock.patch("nebula.tools.requests.post", return_value=Resp({}, 429, {"retry-after": "30"})):
            with self.assertRaises(RateLimited) as e: b.run("web_search", '{"query":"x"}')
        self.assertEqual(e.exception.wait, 30)

class Toolbox_(unittest.TestCase):
    def test_unavailable_and_bad_arguments(self):
        b = Toolbox("k", None, web=False, controls=False, learn=False)
        self.assertEqual(b.names(), []); self.assertIn("not available", b.run("web_search", '{"query":"x"}'))
        b = Toolbox("k"); self.assertIn("not valid JSON", b.run("web_search", "{oops"))
    def test_search_falls_back_to_duckduckgo(self):
        b = Toolbox("k"); b.models = set()
        html = '<a class="result__a" href="https://example.com/">Ex</a><a class="result__snippet" href="x">Snip</a>'
        with mock.patch("nebula.tools.requests.post", return_value=Resp(text=html)) as post:
            out = b.run("web_search", '{"query":"nebula"}')
        self.assertIn("https://example.com/", out); self.assertIn("duckduckgo", post.call_args.args[0])
        wiki = Resp({"query": {"search": [{"title": "Notepad (software)", "snippet": "a <span>text</span> editor"}]}})
        with mock.patch("nebula.tools.requests.post", return_value=Resp(status=202)), mock.patch("nebula.tools.requests.get", return_value=wiki):
            out = b.run("web_search", '{"query":"notepad"}')
        self.assertIn("https://en.wikipedia.org/wiki/Notepad_%28software%29", out); self.assertIn("a text editor", out)
        with mock.patch("nebula.tools.requests.post", side_effect=OSError), mock.patch("nebula.tools.requests.get", side_effect=OSError):
            self.assertIn("isn't reachable", b.run("web_search", '{"query":"x"}'))
    def test_groq_browser_search_used_when_available(self):
        b = Toolbox("k"); b.models = {"openai/gpt-oss-20b"}
        with mock.patch("nebula.tools.requests.post", return_value=reply("- fact (https://example.com)")) as post:
            out = b.run("web_search", '{"query":"nebula"}')
        sent = post.call_args.kwargs["json"]; self.assertEqual(sent["tools"], [{"type": "browser_search"}]); self.assertIn("fact", out)
    def test_read_page_refuses_internal_addresses(self):
        b = Toolbox("k")
        with mock.patch("nebula.tools.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("192.168.0.10", 0))]), mock.patch("nebula.tools.requests.get") as get:
            out = b.run("read_page", '{"url":"https://sneaky.example.com"}')
        self.assertIn("inside this PC", out); get.assert_not_called()
    def test_skills_saved_only_after_success(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(skills, "FILE", Path(d) / "skills.json"), mock.patch.object(skills.settings, "ROOT", Path(d)):
            b = Toolbox("k"); b.app = "notepad"
            self.assertIn("Noted", b.run("remember", '{"task":"turn on word wrap","how":"Format > Word Wrap"}'))
            self.assertEqual(skills.count(), 0)
            b.commit(); self.assertEqual(skills.count(), 1)
            self.assertEqual(skills.recall("word wrap please", "notepad")[0]["how"], "Format > Word Wrap")
            skills.forget(); self.assertEqual(skills.count(), 0)

if __name__ == "__main__": unittest.main()

class ScreenRouting(unittest.TestCase):
    def test_hint(self):
        for p in ["what's on my screen?", "explain this error", "where is the save button", "click here", "summarize this page",
                  "what does this window do", "translate that", "what am I looking at"]:
            self.assertTrue(screen_hint(p), p)
        for p in ["What is the best coding agent by benchmark?", "write a haiku about rain", "what's 15% of 80", "open notepad",
                  "here's a question: who won the 2022 world cup?", "explain this code:\ndef f(): pass", "where were the 2024 olympics held"]:
            self.assertFalse(screen_hint(p), p)
    def test_parse_route(self):
        self.assertFalse(parse_route('{"screen": false}')); self.assertTrue(parse_route('{"screen": true}'))
        self.assertTrue(parse_route("not sure")); self.assertTrue(parse_route('{"screen": "no"}'))
    def router(self, *posts):
        a = Agent(); get = mock.patch("nebula.agent.requests.get", return_value=MODELS); post = mock.patch("nebula.agent.requests.post", side_effect=list(posts))
        return a, get, post
    def test_router_skips_screen_for_general_questions(self):
        a, get, post = self.router(reply('{"screen": false}'))
        with get, post as p:
            self.assertFalse(a.needs_screen("k", "What is the best coding agent by benchmark?"))
        sent = p.call_args.kwargs["json"]; self.assertEqual(sent["model"], "openai/gpt-oss-20b"); self.assertEqual(sent["reasoning_effort"], "low")
        self.assertNotIn("image_url", json.dumps(sent))
    def test_obvious_screen_requests_skip_the_router(self):
        a, get, post = self.router()
        with get, post as p: self.assertTrue(a.needs_screen("k", "what's this error on my screen?"))
        p.assert_not_called()
    def test_router_failure_falls_back_to_looking(self):
        a, get, post = self.router(Resp({}, 500))
        with get, post: self.assertTrue(a.needs_screen("k", "is it good?"))
        a, get, post = self.router(Resp({}, 429, {"retry-after": "9"}))
        with get, post, self.assertRaises(RateLimited): a.needs_screen("k", "is it good?")
    def test_model_list_is_cached(self):
        a = Agent()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS) as g:
            a.models("k"); a.models("k"); self.assertEqual(g.call_count, 1)
            a.models("other"); self.assertEqual(g.call_count, 2)

class Voice(unittest.TestCase):
    def tone(self, amp, ms=100):
        import math, struct
        n = 16 * ms; return struct.pack("<%dh" % n, *(int(amp * math.sin(i / 3)) for i in range(n)))
    def test_gate_hears_speech_then_pause(self):
        g = VoiceGate(); states = [g.feed(pcm_rms(self.tone(a)), .1) for a in [80] * 4 + [6000] * 15 + [90] * 14]
        self.assertTrue(g.spoke); self.assertEqual(states[-1], "done"); self.assertIn("speaking", states)
        self.assertNotIn("done", states[:19 + 10])   # a short breath doesn't end it
    def test_gate_silence_and_limit(self):
        g = VoiceGate(); self.assertEqual([g.feed(120, .1) for _ in range(80)][-1], "silent"); self.assertFalse(g.spoke)
        g = VoiceGate(limit=5); self.assertEqual([g.feed(r, .1) for r in [100] * 4 + [5000] * 60][-1], "done")
        self.assertTrue(0 <= g.level(99999) <= 1 and g.level(0) == 0)
    def test_wav(self):
        import io, wave
        w = wave.open(io.BytesIO(wav_bytes(self.tone(1000, 500))))
        self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()), (16000, 1, 2, 8000))
    def test_transcribe(self):
        a = Agent(); models = Resp({"data": [{"id": "whisper-large-v3"}, {"id": "whisper-large-v3-turbo"}]})
        with mock.patch("nebula.agent.requests.get", return_value=models), \
             mock.patch("nebula.agent.requests.post", return_value=Resp({"text": "  open   notepad "})) as post:
            self.assertEqual(a.transcribe("k", b"RIFF", "en"), "open notepad")
        kw = post.call_args.kwargs; self.assertTrue(post.call_args.args[0].endswith("/audio/transcriptions"))
        self.assertEqual(kw["data"]["model"], "whisper-large-v3-turbo"); self.assertEqual(kw["data"]["language"], "en")
        self.assertEqual(kw["files"]["file"][0], "speech.wav")
        b = Agent()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), self.assertRaises(RuntimeError): b.transcribe("k", b"RIFF")

class Today(unittest.TestCase):
    def test_context(self):
        import datetime as dt
        c = today_context(dt.datetime(2026, 12, 6, 15, 4, tzinfo=dt.timezone.utc))
        self.assertEqual(c["date"], "Sunday 6 December 2026"); self.assertEqual(c["year"], 2026); self.assertEqual(c["time"], "15:04")
    def test_every_request_knows_the_date(self):
        import datetime as dt
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", return_value=reply(FINAL)) as post:
            Agent().ask("k", "what is the latest windows version?", None, (), False)
        sent = post.call_args.kwargs["json"]["messages"]
        self.assertEqual(json.loads(sent[1]["content"])["today"]["year"], dt.datetime.now().year)
        self.assertIn("never assume an earlier year", sent[0]["content"])

class Savings(unittest.TestCase):
    def test_gpt_oss_low_reasoning_and_small_budget(self):
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", return_value=reply(FINAL)) as post:
            Agent().ask("k", "what's the capital of france", None, [dict(user="x" * 900, assistant="y" * 900)] * 5, False)
            sent = post.call_args.kwargs["json"]
            self.assertEqual(sent["reasoning_effort"], "low"); self.assertEqual(sent["max_completion_tokens"], 2500)   # gpt-oss reasons inside this budget
            turns = json.loads(sent["messages"][1]["content"])["previous_turns"]
            self.assertEqual(len(turns), 3); self.assertLessEqual(len(turns[0]["assistant"]), 400)
            Agent().ask("k", "write a python script that renames files", None, (), False)
            self.assertEqual(post.call_args.kwargs["json"]["max_completion_tokens"], 4096)
    def test_screenshot_is_downscaled(self):
        import base64, io
        from PIL import Image
        buf = io.BytesIO(); Image.new("RGB", (3840, 2160), "white").save(buf, "PNG")
        vision = Resp({"data": [{"id": "qwen/qwen3.8-27b"}]})
        with mock.patch("nebula.agent.requests.get", return_value=vision), mock.patch("nebula.agent.requests.post", return_value=reply(FINAL)) as post:
            Agent().ask("k", "what's this", buf.getvalue(), (), False)
        url = post.call_args.kwargs["json"]["messages"][1]["content"][1]["image_url"]["url"]
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).size, (1280, 720))
        self.assertNotIn("reasoning_effort", post.call_args.kwargs["json"])   # only for gpt-oss
    def test_free_search_first(self):
        b = Toolbox("k"); b.models = {"openai/gpt-oss-20b"}
        html = '<a class="result__a" href="https://example.com/">Ex</a><a class="result__snippet" href="x">Snip</a>'
        with mock.patch("nebula.tools.requests.post", return_value=Resp(text=html)) as post:
            b.run("web_search", '{"query":"x"}')
        self.assertEqual(post.call_count, 1); self.assertIn("duckduckgo", post.call_args.args[0])
    def test_usage_meter(self):
        from nebula.groq import Usage
        u = Usage()
        u.record(Resp({"data": []}))   # /models: not a Groq request against the limits
        u.record(Resp({"model": "openai/gpt-oss-20b", "choices": [], "usage": {"total_tokens": 1200}},
                      headers={"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "812"}))
        u.record(Resp({"text": "hi"}))
        self.assertEqual(u.summary(), "Groq: 2 requests · 1,200 tokens")
        self.assertEqual(u.left("openai/gpt-oss-20b"), "812 of 1,000 requests left today"); self.assertEqual(u.left("other"), "")
        u.begin(); self.assertEqual(u.summary(), "")

class Speech(unittest.TestCase):
    def test_speakable(self):
        self.assertEqual(speakable("Open **Format** → Word Wrap (e2). See https://x.com/a and `ctrl+s`."), "Open Format then Word Wrap. See and ctrl+s.")
        self.assertEqual(speakable("Code:\n```py\nprint(1)\n```\nDone"), "Code: Done")
        self.assertTrue(speakable("word " * 400).endswith("...")); self.assertLessEqual(len(speakable("word " * 400)), 604)

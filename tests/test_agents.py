import io, json, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from PIL import Image
from test_tools import Resp, reply, call, MODELS
from nebula import agents as A, integrations as I
from nebula.agent import Agent, system_prompt, SECTIONS, SYSTEM
from nebula.groq import usage, usage_scope
from nebula.reminders import Reminders


def png(w=64, h=40):
    out = io.BytesIO(); Image.new("RGB", (w, h), "white").save(out, "PNG"); return out.getvalue()

VMODELS = Resp({"data": [{"id": "openai/gpt-oss-20b"}, {"id": "qwen/qwen3.8-27b"}]})


class AskV2(unittest.TestCase):
    def test_sections_only_when_needed(self):
        self.assertEqual(system_prompt(), SYSTEM)
        self.assertIn(SECTIONS["guide"], system_prompt("guide", "nope"))

    def test_multi_screen_request_and_parse(self):
        final = json.dumps({"steps": [{"text": "It's on your other monitor", "x": 500, "y": 500, "screen": 2, "label": "Terminal",
                                       "draw": [{"shape": "circle", "x": 500, "y": 500}]}], "done": True})
        with mock.patch("nebula.agent.requests.get", return_value=VMODELS), \
             mock.patch("nebula.agent.requests.post", return_value=reply(final)) as post:
            plan, model, _ = Agent().ask("k", "where's my terminal?", [png(), png(80, 50)], (), False, False, None,
                                         dict(guide=dict(goal="find terminal", done_steps=[]), spoken=True, reply_style="brief"))
        sent = post.call_args.kwargs["json"]["messages"]
        self.assertEqual(sum(1 for c in sent[1]["content"] if c["type"] == "image_url"), 2)
        ctx = json.loads(sent[1]["content"][0]["text"])
        self.assertEqual([s["screen"] for s in ctx["screens"]], [1, 2]); self.assertTrue(ctx["screens"][0]["mouse_here"])
        self.assertIn("guide", ctx); self.assertIn("reply_style", ctx)
        for k in ("draw", "screens", "guide", "spoken"): self.assertIn(SECTIONS[k], sent[0]["content"])
        self.assertNotIn(SECTIONS["autopilot"], sent[0]["content"])
        s = plan.steps[0]; self.assertEqual((s.screen, s.label, len(s.draw)), (1, "Terminal", 1)); self.assertIs(plan.done, True)

    def test_single_image_fallback(self):
        final = json.dumps({"steps": [{"text": "ok", "x": 1, "y": 1}]})
        bad = Resp({"error": {"message": "only one image is supported"}}, 400)
        with mock.patch("nebula.agent.requests.get", return_value=VMODELS), \
             mock.patch("nebula.agent.requests.post", side_effect=[bad, reply(final)]) as post:
            plan, _, _ = Agent().ask("k", "what's on screen", [png(), png()], (), False)
        second = post.call_args_list[1].kwargs["json"]["messages"][1]["content"]
        self.assertEqual(sum(1 for c in second if c["type"] == "image_url"), 1)
        self.assertEqual(plan.steps[0].point, (.001, .001))

    def test_greeting_in_a_guide_still_asks(self):
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agent.requests.post", return_value=reply('{"steps":[{"text":"next"}],"done":false}')) as post:
            plan, model, _ = Agent().ask("k", "hi", None, (), False, extra=dict(guide=dict(goal="hi", done_steps=["x"])))
        post.assert_called_once(); self.assertIs(plan.done, False)

    def test_polish_guards_against_rewrites(self):
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agent.requests.post", return_value=reply("Hello Sam, see you at noon.")):
            self.assertEqual(Agent().polish("k", "hello sam see you at noon"), "Hello Sam, see you at noon.")
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agent.requests.post", return_value=reply("Sure! Here is a long essay " * 20)):
            self.assertEqual(Agent().polish("k", "hi there"), "hi there")

    def test_usage_scope_keeps_agent_requests_separate(self):
        usage.begin(); sink = {}
        with usage_scope(sink): usage.record(reply("x"))
        usage.record(reply("y"))
        self.assertEqual(sink["requests"], 1); self.assertEqual(usage.requests, 1)


class BackgroundAgents(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); base = Path(self.tmp.name)
        self.ws = base / "ws"; self.desk = base / "Desktop"; self.desk.mkdir()
        for n in ("Screenshot 1.png", "Screenshot 2.png"): (self.desk / n).write_text("x")
        patches = [mock.patch.object(I, "workspace", return_value=self.ws),
                   mock.patch.object(I, "user_folders", return_value={"desktop": self.desk.resolve()}),
                   mock.patch("nebula.agents.REMINDERS", Reminders(base / "r.json")),
                   mock.patch("nebula.agents.settings.get_key", return_value="")]
        for p in patches: p.start(); self.addCleanup(p.stop)
        self.events = []

    def manager(self):
        return A.Agents(lambda: "k", lambda: {"web": True, "calendar_app": "default", "email_app": "gmail"},
                        lambda job, ev: self.events.append(ev), path=Path(self.tmp.name) / "agents.json")

    def wait(self, m, job, statuses=("done", "failed", "waiting", "cancelled")):
        for _ in range(300):
            if m.get(job.id).status in statuses: return m.get(job.id)
            time.sleep(.01)
        self.fail("agent didn't finish")

    def test_research_write_and_finish(self):
        posts = [reply(None, [call("web_search", {"query": "best cameras 2026"}, "a")]),
                 reply(None, [call("write_file", {"name": "cameras.md", "content": "# Cameras\n- A"}, "b"),
                              call("draft_email", {"to": "sam@x.com", "subject": "Cameras", "body": "See attached"}, "c"),
                              call("add_calendar_event", {"title": "Buy camera", "start": "2026-12-20T10:00"}, "d")]),
                 reply(None, [call("finish", {"title": "Cameras under $1000", "summary": "The A is best."}, "e")])]
        m = self.manager()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agents.requests.post", side_effect=posts) as post, \
             mock.patch("nebula.tools.Toolbox.web_search", return_value="- Camera A\n  https://example.com/a\n  great"):
            job = self.wait(m, m.start("research cameras under $1000"))
        self.assertEqual(job.status, "done", job.error)
        self.assertEqual(job.title, "Cameras under $1000"); self.assertEqual(job.summary, "The A is best.")
        self.assertEqual(job.requests, 3)
        folder = Path(job.folder); self.assertTrue((folder / "cameras.md").exists())
        report = (folder / "report.md").read_text(); self.assertIn("https://example.com/a", report); self.assertIn("The A is best.", report)
        self.assertEqual([a["kind"] for a in job.artifacts], ["email", "event"])
        self.assertTrue(job.artifacts[0]["target"].startswith("https://mail.google.com/"))
        self.assertTrue((folder / "Buy camera.ics").exists())
        first = post.call_args_list[0].kwargs["json"]; self.assertEqual(first["model"], "openai/gpt-oss-120b")
        self.assertIn("started", self.events); self.assertIn("done", self.events)
        self.assertEqual(A.Agents(lambda: "k", dict, path=m.path).get(job.id).status, "done")   # persisted

    def test_runnable_files_are_neutralised(self):
        m = self.manager(); job = A.Job("j", "x", "T", created=time.time())
        self.assertEqual(m._write(job, "setup.bat", "echo hi"), "Saved setup.bat.txt.")
        self.assertEqual(m._write(job, "../../evil", "x"), "Saved evil.md.")
        self.assertTrue(all(Path(f).parent == Path(job.folder) for f in job.files))

    def test_moves_wait_for_approval_then_undo(self):
        posts = [reply(None, [call("list_folder", {"folder": "Desktop"}, "a")]),
                 reply(None, [call("propose_moves", {"moves": [{"from": "Desktop/Screenshot 1.png", "to": "Screenshots"},
                                                                {"from": "Desktop/Screenshot 2.png", "to": "Screenshots"}]}, "b")]),
                 reply("I grouped your screenshots.")]
        m = self.manager()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agents.requests.post", side_effect=posts):
            job = self.wait(m, m.start("organize my desktop screenshots"))
        self.assertEqual(job.status, "waiting"); self.assertEqual(len(job.moves), 2)
        self.assertTrue((self.desk / "Screenshot 1.png").exists())          # nothing moved yet
        self.assertEqual(m.approve_moves(job.id), "Moved 2 files.")
        self.assertTrue((self.desk / "Screenshots" / "Screenshot 1.png").exists()); self.assertEqual(m.get(job.id).status, "done")
        self.assertEqual(m.undo_moves(job.id), "Put 2 files back.")
        self.assertTrue((self.desk / "Screenshot 2.png").exists())

    def test_cancel_and_queue(self):
        gate = threading.Event()
        def slow(*a, **k): gate.wait(2); return reply("done")
        m = self.manager()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agents.requests.post", side_effect=slow):
            jobs = [m.start(f"task number {i}") for i in range(A.MAX_RUNNING + 1)]
            time.sleep(.05)
            self.assertEqual(m.running(), A.MAX_RUNNING); self.assertEqual(m.get(jobs[-1].id).status, "queued")
            self.assertTrue(m.cancel(jobs[0].id)); gate.set()
            for j in jobs[1:]: self.wait(m, j)
        self.assertEqual(m.get(jobs[0].id).status, "cancelled")
        self.assertTrue(all(m.get(j.id).status == "done" for j in jobs[1:]))

    def test_failure_is_reported(self):
        m = self.manager()
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), \
             mock.patch("nebula.agents.requests.post", return_value=Resp({}, 401)):
            job = self.wait(m, m.start("research something"))
        self.assertEqual(job.status, "failed"); self.assertIn("rejected your API key", job.error)

    def test_restart_marks_unfinished_jobs(self):
        p = Path(self.tmp.name) / "agents.json"
        p.write_text(json.dumps([A.Job("x", "task", "T", "running", 1.0).to_dict()]))
        self.assertEqual(A.Agents(lambda: "k", dict, path=p).get("x").status, "failed")


if __name__ == "__main__":
    unittest.main()

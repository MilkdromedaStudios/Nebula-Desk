"""Nebula knows who it is, what it can do, and changes its own settings when asked."""
import json, unittest
from unittest import mock
from nebula import __version__
from nebula.core import parse_plan, request_policy, Plan
from nebula.selfknow import about_self, self_command, about_reply, parse_self, describe, ABOUT, SETTINGS_PAGES
from nebula.settings import DEFAULT
from nebula.agent import Agent, SECTIONS, system_prompt
from tests.test_locate import Resp, reply, MODELS


class AboutItself(unittest.TestCase):
    def test_questions_about_nebula(self):
        for q in ("who are you?", "What can you do", "who made you", "what's your version", "how do I make you follow my cursor",
                  "can you stop following me", "turn off screen vision", "help", "What are your keyboard shortcuts?", "open your settings"):
            self.assertTrue(about_self(q), q)
        for q in ("what is this error", "circle the play button", "open the settings in Chrome", "click Save", "who is the president of France",
                  "what can I cook with eggs", "how do I use Excel's VLOOKUP"):
            self.assertFalse(about_self(q), q)

    def test_questions_about_nebula_need_no_screenshot_or_web(self):
        self.assertEqual(request_policy("what can you do?"), (False, False, False))
        self.assertEqual(request_policy("how do I make you follow my cursor?"), (False, False, False))
        self.assertTrue(request_policy("circle the play button")[0])

    def test_answers_about_itself_without_the_ai(self):
        self.assertEqual(self_command("Who are you?"), ("about", "intro"))
        self.assertEqual(self_command("hey nebula, what can you do"), ("about", "abilities"))
        self.assertEqual(self_command("what version are you"), ("about", "version"))
        self.assertEqual(self_command("who made you?"), ("about", "maker"))
        self.assertIn(__version__, about_reply("version")[0]); self.assertIn("Milkdromeda", about_reply("maker")[0])
        self.assertIn("Milkdromeda", about_reply("intro")[0])
        for topic in ("intro", "abilities", "help"):
            self.assertTrue(all(len(t) < 200 for t in about_reply(topic)))   # each fits one bubble

    def test_the_model_learns_about_nebula_only_when_asked(self):
        self.assertIn("Milkdromeda", system_prompt())                       # who it is: always
        self.assertNotIn("Settings has pages", system_prompt())             # the manual: only when relevant
        self.assertIn("Settings has pages", system_prompt("self"))
        for page in SETTINGS_PAGES: self.assertIn(page, ABOUT)
        self.assertIn(__version__, SECTIONS["self"])


class ChangesItself(unittest.TestCase):
    def test_plain_requests(self):
        cases = {"follow me": ("follow", True), "follow my cursor please": ("follow", True), "stop following me": ("follow", False),
                 "go back to the taskbar": ("follow", False), "turn off follow mode": ("follow", False), "turn on screen vision": ("vision", True),
                 "disable screen vision": ("vision", False), "turn off click and type": ("actions", False), "turn on drawing": ("draw", True),
                 "read your replies out loud": ("read_aloud", True), "turn off talk back": ("read_aloud", False), "be brief": ("style", "brief"),
                 "keep your answers short": ("style", "brief"), "be more detailed": ("style", "detailed"),
                 "open settings": ("open", ("settings", None)), "open your voice settings": ("open", ("settings", "Voice")),
                 "show me the AI provider settings": ("open", ("settings", "AI provider")), "open the hub": ("open", ("hub", "Agents")),
                 "take the tour": ("open", "tour"), "check for updates": ("open", "updates")}
        for q, want in cases.items(): self.assertEqual(self_command(q), want, q)
        for q in ("follow the instructions on screen", "open the settings in Chrome", "turn on the lights", "draw a cat",
                  "be careful with this file", "click the settings button", "stop", "open notepad"):
            self.assertIsNone(self_command(q), q)

    def test_confirmations(self):
        self.assertIn("follow", describe(("follow", True))); self.assertIn("search bar", describe(("follow", False)))
        self.assertIn("short", describe(("style", "brief")))

    def test_model_changes_are_validated(self):
        got = parse_self([{"set": "follow", "on": False}, {"set": "actions", "on": True}, {"set": "style", "value": "loud"},
                          {"open": "settings", "page": "voice"}, {"open": "hub", "page": "Reminders"}, {"open": "format c:"}])
        self.assertEqual(got, (dict(set="follow", on=False), dict(open="settings", page="Voice"), dict(open="hub", page="Reminders")))
        self.assertEqual(parse_self("follow"), ())
        plan = parse_plan(json.dumps({"steps": [{"text": "Done, I'll stay in the bar."}], "nebula": [{"set": "follow", "on": False}]}))
        self.assertEqual(plan.nebula, (dict(set="follow", on=False),))

    def test_ask_sends_the_manual_and_current_setup_for_questions_about_nebula(self):
        posts = []
        def post(url, **kw): posts.append(kw["json"]); return reply(json.dumps({"steps": [{"text": "I'm following you now."}], "nebula": [{"set": "follow", "on": True}]}))
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", side_effect=post):
            plan, _, _ = Agent().ask("gsk", "how do I make you follow my cursor?", None, (), False, False, None, dict(nebula=dict(follow_cursor=False)))
            Agent().ask("gsk", "what is a good name for a cat", None, (), False, False, None, dict(nebula=dict(follow_cursor=False)))
        first, second = posts
        self.assertIn("Settings has pages", first["messages"][0]["content"]); self.assertEqual(json.loads(first["messages"][1]["content"])["nebula_settings"], dict(follow_cursor=False))
        self.assertNotIn("Settings has pages", second["messages"][0]["content"]); self.assertNotIn("nebula_settings", json.loads(second["messages"][1]["content"]))
        self.assertEqual(plan.nebula, (dict(set="follow", on=True),))


class ControllerAppliesChanges(unittest.TestCase):
    def fake(self, **cfg):
        c = mock.Mock(); c.cfg = DEFAULT | cfg; c.busy = False; c.listening = False
        from nebula.ui import Controller
        for name in ("change_self", "set_option", "open_self", "apply_self", "when_idle"):
            setattr(c, name, getattr(Controller, name).__get__(c))
        return c

    def run_cmd(self, c, prompt):
        from nebula.ui import Controller
        with mock.patch("nebula.settings.save"): return Controller.local_command(c, prompt)

    def test_follow_and_switches_change_settings_and_say_so(self):
        c = self.fake(pet_home="cursor")
        self.assertTrue(self.run_cmd(c, "stop following me")); self.assertEqual(c.cfg["pet_home"], "bar")
        self.assertIn("search bar", c.reply_local.call_args[0][0])
        self.assertTrue(self.run_cmd(c, "follow me")); self.assertEqual(c.cfg["pet_home"], "cursor")
        self.assertTrue(self.run_cmd(c, "read your replies out loud")); self.assertEqual(c.cfg["talk"], "always")
        self.assertTrue(self.run_cmd(c, "be brief")); self.assertEqual(c.cfg["reply_style"], "brief")
        self.assertTrue(self.run_cmd(c, "turn off click and type")); self.assertFalse(c.cfg["actions"])
        c.sync_menu.assert_called()

    def test_turning_on_screen_vision_still_asks(self):
        c = self.fake(screen=False)
        self.assertTrue(self.run_cmd(c, "turn on screen vision")); c.toggle_vision.assert_called_once_with(True)
        self.assertIn("stays off", c.reply_local.call_args[0][0])   # the fake declined

    def test_open_windows(self):
        c = self.fake()
        self.assertTrue(self.run_cmd(c, "open your voice settings")); c.open_settings.assert_called_once_with("Voice")
        self.assertTrue(self.run_cmd(c, "take the tour")); c.tour.assert_called_once()
        self.assertFalse(self.run_cmd(c, "open notepad")); c.reply_local.assert_not_called()

    def test_model_changes_wait_for_the_reply_and_never_switch_vision_on_silently(self):
        c = self.fake(pet_home="bar", screen=False); c.busy = True
        with mock.patch("nebula.settings.save"), mock.patch("nebula.ui.QTimer.singleShot") as later:
            c.apply_self((dict(set="follow", on=True), dict(set="vision", on=True), dict(open="settings", page="Voice")))
        self.assertEqual(c.cfg["pet_home"], "cursor"); self.assertFalse(c.cfg["screen"])
        c.toggle_vision.assert_not_called(); c.open_settings.assert_not_called(); self.assertEqual(later.call_count, 2)
        c.busy = False
        for call in later.call_args_list: call[0][1]()
        c.toggle_vision.assert_called_once_with(True); c.open_settings.assert_called_once_with("Voice")


class AsksAboutScreenVisionOnce(unittest.TestCase):
    def fake(self, **cfg):
        c = mock.Mock(); c.cfg = DEFAULT | cfg; c.busy = False; c.listening = False; c.dialog = None; c.hidden = False
        from nebula.ui import Controller
        c.offer_vision = Controller.offer_vision.__get__(c); return c

    def test_asks_once_and_respects_the_answer(self):
        c = self.fake(screen=False)
        with mock.patch("nebula.settings.save"), mock.patch("nebula.ui.question", return_value=False) as ask:
            c.offer_vision(); c.offer_vision()
        ask.assert_called_once(); self.assertFalse(c.cfg["screen"]); self.assertTrue(c.cfg["vision_asked"])
        c = self.fake(screen=False)
        with mock.patch("nebula.settings.save"), mock.patch("nebula.ui.question", return_value=True):
            c.offer_vision()
        self.assertTrue(c.cfg["screen"])

    def test_waits_until_nebula_is_free_and_never_asks_when_already_on(self):
        c = self.fake(screen=False); c.busy = True
        with mock.patch("nebula.ui.question") as ask, mock.patch("nebula.ui.QTimer.singleShot") as later:
            c.offer_vision()
        ask.assert_not_called(); later.assert_called_once()
        c = self.fake(screen=True)
        with mock.patch("nebula.ui.question") as ask: c.offer_vision()
        ask.assert_not_called()


class Drawing(unittest.TestCase):
    def test_what_a_step_points_at_is_circled(self):
        raw = json.dumps({"steps": [{"text": "Here", "x": 500, "y": 500, "label": "Play"}, {"text": "And this", "element_id": "e2"},
                                    {"text": "Click it", "element_id": "e2", "action": "click"}, {"text": "No target"}]})
        plan = parse_plan(raw, (), True, {"2": (50, 60)}, {"2": (40, 50, 60, 70)}, ring=True)
        a, b, c, d = plan.steps
        self.assertEqual(a.draw[0].kind, "circle"); self.assertEqual(a.draw[0].label, "Play"); self.assertAlmostEqual(a.draw[0].rect[0], .475)
        self.assertEqual(b.draw[0].rect, (40, 50, 60, 70)); self.assertTrue(b.draw[0].physical)
        self.assertEqual(c.draw, ()); self.assertEqual(d.draw, ())
        self.assertEqual(parse_plan(raw, (), True, {"2": (50, 60)}, {"2": (40, 50, 60, 70)}).steps[0].draw, ())   # off unless asked
        own = json.dumps({"steps": [{"text": "Here", "x": 500, "y": 500, "draw": [{"shape": "box", "x": 500, "y": 500}]}]})
        self.assertEqual([s.kind for s in parse_plan(own, (), True, ring=True).steps[0].draw], ["box"])   # its own drawing wins


if __name__ == "__main__": unittest.main()

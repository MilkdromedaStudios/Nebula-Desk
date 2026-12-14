"""Drawing on screen, the listening waveform, follow-the-cursor, the hub, new
settings, and the controller's local commands, app gating and round logic."""
import datetime as dt, json, os, tempfile, time, unittest
from pathlib import Path
from unittest import mock
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, QPointF, QPoint
from PySide6.QtGui import QImage, QGuiApplication
from PySide6.QtWidgets import QApplication, QWidget
from nebula import settings, sketch, reminders as R, memory as M
from nebula.core import Shape, Plan, Step, parse_plan
from nebula.glass import install_theme
from nebula.settings import DEFAULT


def app():
    a = QApplication.instance() or QApplication([]); install_theme(a); return a


class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls): app()

    def test_every_shape_builds_a_path(self):
        for kind in sketch_kinds():
            m = sketch.Mark(kind, QRectF(100, 100, 120, 40), QPointF(20, 20) if kind == "arrow" else None, "Label")
            self.assertFalse(m.path.isEmpty(), kind)
            self.assertFalse(sketch._partial(m.path, .5).isEmpty())
        self.assertTrue(sketch._partial(m.path, 0).isEmpty())

    def test_arrow_stops_at_the_edge_of_a_control(self):
        m = sketch.Mark("arrow", QRectF(300, 300, 100, 40), QPointF(100, 100))
        tip = m.path.pointAtPercent(1.0)
        self.assertFalse(QRectF(300, 300, 100, 40).adjusted(4, 4, -4, -4).contains(tip))   # doesn't cover the target
        self.assertLess(abs(tip.x() - 350) + abs(tip.y() - 320), 90)                         # but lands right next to it

    def test_layer_shows_marks_paints_and_clears(self):
        cfg = DEFAULT | dict(reduce_motion=True); book = sketch.Sketchbook(cfg)
        g = QGuiApplication.primaryScreen().geometry()
        book.draw([("circle", QRectF(g.x() + 50, g.y() + 50, 80, 30), None, "Here"), ("arrow", QRectF(g.x() + 300, g.y() + 200, 0, 0), QPointF(g.x() + 200, g.y() + 100), "")])
        self.assertTrue(book.visible())
        layer = next(iter(book.layers.values())); self.assertEqual(len(layer.marks), 2)
        img = QImage(layer.size(), QImage.Format.Format_ARGB32_Premultiplied); img.fill(0); layer.render(img)
        self.assertTrue(any(img.pixelColor(x, y).alpha() for x in range(20, 200, 3) for y in range(30, 110, 3)))   # something was drawn
        book.clear(); self.assertFalse(book.visible())
        book.draw([("box", QRectF(g.x() + 10, g.y() + 10, 50, 20), None, "")]); book.hide_now(); self.assertFalse(book.visible())
        book.close()


def sketch_kinds():
    from nebula.core import SHAPES
    return SHAPES


class Companion(unittest.TestCase):
    @classmethod
    def setUpClass(cls): app()

    def test_listening_waveform_follows_the_level(self):
        from nebula.ui import Cursor
        c = Cursor(DEFAULT.copy()); c.place((200, 200)); c.show(); c.set_state("listening"); c.listen(1.5)
        self.assertEqual(c.level, 1.0)
        c.last = c.now() - .05; c.tick()
        self.assertTrue(any(v > 0 for v in c.levels))
        img = QImage(c.size(), QImage.Format.Format_ARGB32_Premultiplied); img.fill(0); QWidget.render(c, img)
        c.set_state("idle"); self.assertEqual(c.levels, [0.0] * 5)
        c.close()

    def test_follow_eases_toward_the_mouse_and_jumps_screens(self):
        from nebula.ui import Cursor
        c = Cursor(DEFAULT.copy()); c.home = False; c.place((0, 0)); c.show(); c.scale = 1.0
        c.set_follow(lambda: QPointF(100, 0))
        for _ in range(5): c.last = c.now() - .016; c.tick()
        self.assertGreater(c.tipf.x(), 10); self.assertLess(c.tipf.x(), 100)
        c.set_follow(lambda: QPointF(5000, 0)); c.last = c.now() - .016; c.tick()
        self.assertEqual(c.tipf.x(), 5000)           # another monitor: no long flight across the desk
        c.set_follow(None); c.close()


class NewSettings(unittest.TestCase):
    def test_defaults_and_bad_values_are_repaired(self):
        with tempfile.TemporaryDirectory() as d:
            cfgfile = Path(d) / "settings.json"
            cfgfile.write_text(json.dumps(dict(autopilot=99, screens="every", reply_style=3, pet_home="moon", guide="yes",
                                               email_app="aol", notion_parent=["x"], tour_seen=5)), encoding="utf-8")
            with mock.patch.object(settings, "CONFIG", cfgfile): c = settings.load()
        self.assertEqual(c["autopilot"], 6); self.assertEqual(c["screens"], "focus"); self.assertEqual(c["reply_style"], "balanced")
        self.assertEqual(c["pet_home"], "cursor"); self.assertFalse(c["guide"]); self.assertEqual(c["email_app"], "default")
        self.assertEqual(c["notion_parent"], ""); self.assertEqual(c["tour_seen"], "")
        self.assertTrue(DEFAULT["draw"] and DEFAULT["dictation"] and DEFAULT["memory"])
    def test_upgrade_turns_on_following_once(self):
        with tempfile.TemporaryDirectory() as d:
            cfgfile = Path(d) / "settings.json"
            with mock.patch.object(settings, "CONFIG", cfgfile), mock.patch.object(settings, "ROOT", Path(d)):
                cfgfile.write_text(json.dumps(dict(pet_home="bar", screen=False)), encoding="utf-8")   # saved by 0.12
                c = settings.load()
                self.assertEqual(c["pet_home"], "cursor"); self.assertEqual(c["defaults"], settings.DEFAULTS_VERSION)
                self.assertFalse(c["screen"]); self.assertFalse(c["vision_asked"])   # screen vision is asked about, never switched on silently
                c["pet_home"] = "bar"; settings.save(c)                               # chosen again after upgrading: kept
                self.assertEqual(settings.load()["pet_home"], "bar")


class Stores:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        self.memory = M.Memory(d / "m.json"); self.reminders = R.Reminders(d / "r.json"); self.routines = R.Routines(d / "o.json")
    def tearDown(self): self.tmp.cleanup()
    def fake(self, **cfg):
        c = mock.Mock(); c.cfg = DEFAULT | cfg; c.memory = self.memory; c.reminders = self.reminders; c.routines = self.routines
        c.api.return_value.ready.return_value = True; c.start_agent.return_value = ""
        return c


class LocalCommands(Stores, unittest.TestCase):
    def run_cmd(self, c, prompt):
        from nebula.ui import Controller
        return Controller.local_command(c, prompt)

    def test_memory_reminder_routine_and_agent_are_handled_without_the_provider(self):
        c = self.fake()
        self.assertTrue(self.run_cmd(c, "remember that I'm vegetarian"))
        self.assertEqual([m["text"] for m in self.memory.all()], ["I'm vegetarian"])
        self.assertTrue(self.run_cmd(c, "what do you remember about me")); self.assertIn("vegetarian", c.reply_local.call_args[0][0])
        self.assertTrue(self.run_cmd(c, "remind me to stretch in 20 minutes"))
        self.assertEqual(self.reminders.all()[0]["text"], "stretch"); self.assertIn("in 20 min", c.reply_local.call_args[0][0])
        self.assertTrue(self.run_cmd(c, "every weekday at 8am summarize tech news"))
        self.assertEqual(self.routines.all()[0]["schedule"]["kind"], "weekdays")
        self.assertTrue(self.run_cmd(c, "agent: compare three quiet dishwashers"))
        c.start_agent.assert_called_once_with("compare three quiet dishwashers")
        self.assertFalse(self.run_cmd(c, "how do I change my wallpaper?"))
        c.api.assert_called()   # only to check readiness

    def test_memory_off_and_secrets(self):
        c = self.fake(memory=False); self.assertTrue(self.run_cmd(c, "remember my wifi is fast"))
        self.assertEqual(self.memory.count(), 0); self.assertIn("off", c.reply_local.call_args[0][0])
        c = self.fake(); self.run_cmd(c, "remember my password is hunter2")
        self.assertEqual(self.memory.count(), 0); self.assertIn("passwords", c.reply_local.call_args[0][0])

    def test_agents_need_a_key(self):
        c = self.fake(); c.api.return_value.ready.return_value = False
        self.assertTrue(self.run_cmd(c, "agent: research cameras")); c.start_agent.assert_not_called(); c.open_settings.assert_called_once()


class Rounds(Stores, unittest.TestCase):
    def test_apps_only_run_when_the_user_asked_for_that_kind(self):
        from nebula.ui import Controller
        c = self.fake(); c.apps_allowed = ("note", "reminder")
        apps = ({"kind": "note", "text": "buy milk"}, {"kind": "email", "to": "x@y.z", "subject": "hi", "body": "b"},
                {"kind": "reminder", "text": "call", "when": (dt.datetime.now() + dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"), "repeat": ""})
        with mock.patch("nebula.integrations.add_note") as note, mock.patch("nebula.integrations.open_path") as opened:
            Controller.apply_apps(c, apps)
        note.assert_called_once_with("buy milk"); opened.assert_not_called()   # no email: they didn't ask for one
        self.assertEqual(self.reminders.all()[0]["text"], "call")

    def test_facts_are_learned_only_when_allowed(self):
        from nebula.ui import Controller
        Controller.learn_facts(self.fake(memory_auto=False), ("Works at Acme",)); self.assertEqual(self.memory.count(), 0)
        Controller.learn_facts(self.fake(), ("Works at Acme",)); self.assertEqual(self.memory.all()[0]["source"], "auto")

    def test_drawings_map_onto_the_right_screen(self):
        from nebula.ui import Controller
        c = self.fake(); c.capture_rects = [(0, 0, 1000, 500, 1.0), (1000, 0, 800, 600, 1.25)]
        c.shot_rect = lambda i: Controller.shot_rect(c, i); c.screens = Controller.screens
        plan = parse_plan('{"steps":[{"text":"t","draw":[{"shape":"box","x":500,"y":500,"w":100,"h":100,"screen":2},{"shape":"circle","x":100,"y":100,"screen":1}]}]}', vision=True, screens=2)
        marks = Controller.shape_marks(c, plan.steps[0].draw)
        (k1, r1, _, _), (k2, r2, _, _) = marks
        self.assertEqual(k1, "box"); self.assertAlmostEqual(r1.center().x(), 1400, delta=1); self.assertAlmostEqual(r1.center().y(), 300, delta=1)
        self.assertEqual(k2, "circle"); self.assertAlmostEqual(r2.center().x(), 100, delta=1)

    def test_autopilot_continues_only_while_acting_and_within_its_rounds(self):
        from nebula.ui import Controller
        c = self.fake(autopilot=2); c.auto = dict(goal="x", actions_done=[]); c.plan_done = False; c.round_acted = True; c.round_n = 1
        with mock.patch("nebula.ui.QTimer.singleShot") as later:
            self.assertTrue(Controller.continue_rounds(c)); later.assert_called_once()
        c.round_n = 3; self.assertTrue(Controller.continue_rounds(c)); c.say_and_leave.assert_called_once()
        c.round_n = 1; c.round_acted = False; self.assertFalse(Controller.continue_rounds(c))   # nothing ran: don't loop
        c.round_acted = True; c.plan_done = True; self.assertFalse(Controller.continue_rounds(c))

    def test_walkthrough_waits_for_a_click_outside_nebula(self):
        from nebula.ui import Controller
        c = self.fake(); c.busy = True; c.guide = dict(goal="g", done_steps=[])
        c.bar.geometry.return_value.contains.return_value = False; c.cursor.bubble.isVisible.return_value = False
        Controller.wait_for_user(c); c.guide_wait["since"] -= 2
        with mock.patch("nebula.windows.mouse_down", return_value=True), mock.patch("nebula.windows.key_down", return_value=False):
            Controller.watch_user(c)
        self.assertTrue(c.guide_wait["pressed"])
        with mock.patch("nebula.windows.mouse_down", return_value=False), mock.patch("nebula.windows.key_down", return_value=False), \
             mock.patch("nebula.ui.QTimer.singleShot") as later:
            Controller.watch_user(c)
        self.assertIsNone(c.guide_wait); later.assert_called_once()

    def test_next_round_records_the_finished_step(self):
        from nebula.ui import Controller
        c = self.fake(); c.busy = True; c.guide = dict(goal="g", done_steps=[]); c.auto = None; c.last_step = "Open Settings"; c.round_n = 1; c.round_id = 4
        c.round_cancel = mock.Mock(); c.round_screen = True; c.capture_targets.return_value = ["screen"]
        with mock.patch("nebula.windows.foreground", return_value=None): Controller.next_round(c)
        self.assertEqual(c.guide["done_steps"], ["Open Settings"]); self.assertEqual(c.round_n, 2); self.assertEqual(c.round_id, 5)
        c.route_ready.assert_called_once_with(True)


class HubWindow(Stores, unittest.TestCase):
    @classmethod
    def setUpClass(cls): app()

    def test_tabs_and_adding_items(self):
        from nebula.hub import Hub
        from nebula import agents as A
        a = self.fake(); a.agents = A.Agents(lambda: None, lambda: {}, path=Path(self.tmp.name) / "a.json"); a.notes_path = Path(self.tmp.name) / "n.md"
        h = Hub(a, "Memory"); self.addCleanup(h.close)
        h.mem_text.setText("Prefers metric units"); h.add_memory(); self.assertEqual(self.memory.all()[0]["text"], "Prefers metric units")
        self.assertEqual(h.memories.count(), 1)
        h.select("Reminders"); h.m_text.setText("Call mum"); h.add_reminder(); self.assertEqual(self.reminders.all()[0]["text"], "Call mum")
        h.select("Routines"); h.r_prompt.setText("check the weather and plan my run"); h.r_kind.setCurrentIndex(h.r_kind.findData("weekly")); h.add_routine()
        self.assertEqual(self.routines.all()[0]["schedule"]["kind"], "weekly"); self.assertEqual(h.routines.count(), 1)
        h.routines.setCurrentRow(0); h.run_routine(); a.start_agent.assert_called_once()
        h.select("Notes"); h.notes.setPlainText("hello"); h.save_notes(); self.assertEqual(a.notes_path.read_text(encoding="utf-8"), "hello")
        h.select("Agents"); h.task.setText("research dishwashers"); h.start_agent(); a.start_agent.assert_called_with("research dishwashers")


class SearchFlyout(unittest.TestCase):
    @classmethod
    def setUpClass(cls): app()

    def test_long_requests_offer_a_background_agent(self):
        from nebula.ui import SearchBar
        b = SearchBar(DEFAULT.copy()); self.addCleanup(b.close); self.addCleanup(b.popup.close)
        b.entry.setText("research the best budget mechanical keyboards"); b.refresh()
        kinds = [r.kind for r in b.popup.items]; self.assertEqual(kinds[:2], ["ask", "agent"])
        b.entry.setText("paint"); b.refresh(); self.assertNotIn("agent", [r.kind for r in b.popup.items])


if __name__ == "__main__": unittest.main()

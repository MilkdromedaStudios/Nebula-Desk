import ctypes, io, json, subprocess, sys, time, unittest
from unittest import mock
from PIL import Image
from nebula.core import request_policy, screen_hint, VISION
from nebula.locate import (locate_request, wants_locate, rank, clear_winner, pick_controls, clean_name, parse_bbox,
                           zoom_window, unzoom, found_plan, found_text, FIND_SYSTEM)
from nebula.agent import Agent
from nebula.tools import Toolbox
from nebula import tools as tools_mod


class Resp:
    def __init__(self, data=None, status=200):
        self._d = data; self.status_code = status; self.headers = {}; self.text = ""; self.ok = status < 400
    def json(self): return self._d

def reply(content):
    return Resp({"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})

def control(name, kind="Button", rect=(0, 0, 30, 30)):
    l, t, r, b = rect
    return dict(type=kind, name=name, state="", center=((l + r) // 2, (t + b) // 2), rect=rect)

YOUTUBE = [control("Search", "Edit", (500, 10, 900, 40)), control("Play (k)", rect=(20, 900, 60, 940)),
           control("Next (SHIFT+n)", rect=(70, 900, 110, 940)), control("Mute (m)", rect=(120, 900, 160, 940)),
           control("Play", rect=(800, 450, 900, 520)), control("Settings", rect=(1500, 900, 1540, 940)),
           control("Playlists", "Link", (0, 300, 200, 330)), control("Full screen (f)", rect=(1600, 900, 1640, 940))]


class Requests(unittest.TestCase):
    def test_find_and_draw_requests(self):
        for prompt, shape, verb, words in [
            ("circle the play button", "circle", "draw", ("play",)),
            ("Can you circle the play button?", "circle", "draw", ("play",)),
            ("nebula, circle the big play button in the middle", "circle", "draw", ("play",)),
            ("where is the settings icon", "circle", "where", ("settings",)),
            ("highlight the search bar", "highlight", "draw", ("search",)),
            ("draw an arrow to the subscribe button", "arrow", "draw", ("subscribe",)),
            ("point to the play button please", "circle", "find", ("play",)),
            ("show me the pause button", "circle", "find", ("pause",)),
            ("underline the title", "underline", "draw", ("title",)),
            ("click the play button", "circle", "act", ("play",))]:
            t = locate_request(prompt)
            self.assertIsNotNone(t, prompt)
            self.assertEqual((t.shape, t.verb, t.words), (shape, verb, words), prompt)

    def test_not_about_the_screen(self):
        for prompt in ("where's paris", "find me a good restaurant", "show me how to install python", "what is the capital of france",
                       "circle it", "mark this as read", "find the best laptop under $1000", "where is the eiffel tower"):
            self.assertIsNone(locate_request(prompt), prompt)

    def test_finding_always_looks_at_the_screen(self):
        # This used to answer without a screenshot: "circle" wasn't a screen word.
        self.assertEqual(request_policy("circle the play button"), (True, False, True))
        self.assertEqual(request_policy("where is the settings icon?"), (True, False, True))
        self.assertTrue(screen_hint("highlight the search box"))
        self.assertTrue(wants_locate("circle the play button")); self.assertFalse(wants_locate("click the play button"))
        self.assertEqual(request_policy("What is calculus?"), (False, False, False))


class Matching(unittest.TestCase):
    def test_keyboard_hints_are_ignored(self):
        self.assertEqual(clean_name("Play (k)"), "play"); self.assertEqual(clean_name("Back (Alt+Left arrow)"), "back")
        self.assertEqual(clean_name("Save - Ctrl+S"), "save"); self.assertEqual(clean_name("Full screen (f)"), "full screen")

    def test_play_button_found_and_the_bigger_one_wins(self):
        ranked = rank(locate_request("circle the play button"), YOUTUBE)
        self.assertEqual({clean_name(e["name"]) for _, e in ranked[:2]}, {"play"})
        self.assertNotIn("Playlists", [e["name"] for _, e in ranked])
        self.assertEqual(clear_winner(ranked)["rect"], (800, 450, 900, 520))

    def test_synonyms_find_icons_by_what_apps_call_them(self):
        best = clear_winner(rank(locate_request("where is the gear icon"), [control("Preferences"), control("Profile")]))
        self.assertEqual(best["name"], "Preferences")
        best = clear_winner(rank(locate_request("circle the close button"), [control("Minimize"), control("Close"), control("Close tab")]))
        self.assertEqual(best["name"], "Close")

    def test_long_names_rank_below_short_ones(self):
        ranked = rank(locate_request("circle the play button"), [control("Play Blinding Lights by The Weeknd"), control("Play")])
        self.assertEqual(ranked[0][1]["name"], "Play"); self.assertLess(ranked[1][0], .8)

    def test_unsure_means_no_winner(self):
        # Two differently named controls fit equally well: let the AI decide.
        self.assertIsNone(clear_winner(rank(locate_request("circle the volume button"), [control("Mute"), control("Unmute")])))
        self.assertIsNone(clear_winner(rank(locate_request("circle the play button"), [control("Playback settings")])))
        self.assertIsNone(clear_winner([]))

    def test_matches_are_listed_first_and_renumbered(self):
        ranked = rank(locate_request("circle the settings icon"), YOUTUBE)
        listed = pick_controls(ranked, YOUTUBE, limit=5)
        self.assertEqual(listed[0]["name"], "Settings"); self.assertEqual([e["id"] for e in listed], [1, 2, 3, 4, 5])


class Vision(unittest.TestCase):
    def test_bbox_replies(self):
        self.assertEqual(parse_bbox('{"found": true, "bbox_2d": [480, 420, 540, 500]}'), (.48, .42, .54, .5))
        self.assertEqual(parse_bbox('<think>looking {at it}</think>[{"bbox_2d": [100, 100, 200, 300], "label": "Play"}]'), (.1, .1, .2, .3))
        self.assertEqual(parse_bbox('{"point_2d": [500, 500]}'), (.485, .485, .515, .515))
        for bad in ('{"found": false}', "no idea", '{"bbox_2d": [1, 2, 3]}', '{"bbox_2d": [0, 0, 1000, 1000]}', '{"bbox_2d": ["a", 0, 1, 1]}'):
            self.assertIsNone(parse_bbox(bad), bad)

    def test_zoom_round_trip(self):
        size = (1920, 1080); box = (.48, .42, .54, .5)
        win = zoom_window(box, size)
        self.assertEqual(win[2] - win[0], win[3] - win[1]); self.assertTrue(0 <= win[0] and win[2] <= 1920 and 0 <= win[1] and win[3] <= 1080)
        back = unzoom(((box[0] * 1920 - win[0]) / (win[2] - win[0]), (box[1] * 1080 - win[1]) / (win[3] - win[1]),
                       (box[2] * 1920 - win[0]) / (win[2] - win[0]), (box[3] * 1080 - win[1]) / (win[3] - win[1])), win, size)
        for a, b in zip(back, box): self.assertAlmostEqual(a, b, places=6)
        self.assertEqual(zoom_window((0, 0, .01, .01), size)[:2], (0, 0))   # clamped to the screen

    def test_found_plan_points_and_draws(self):
        plan = found_plan(locate_request("circle the play button"), (800, 450, 900, 520), True, "Play (k)")
        s = plan.steps[0]
        self.assertEqual(s.physical, (850, 485)); self.assertEqual(s.label, "Play"); self.assertEqual(s.text, "Here's the play button.")
        self.assertEqual(s.draw[0].kind, "circle"); self.assertTrue(s.draw[0].physical)
        arrow = found_plan(locate_request("draw an arrow to the play button"), (.01, .01, .05, .05)).steps[0].draw[0]
        self.assertEqual(arrow.kind, "arrow"); self.assertTrue(all(0 <= v <= 1 for v in arrow.tail))
        self.assertEqual(found_text(locate_request("where's the settings icon?")), "The settings icon is right here.")


def png(w=400, h=300):
    out = io.BytesIO(); Image.new("RGB", (w, h), "white").save(out, "PNG"); return out.getvalue()

MODELS = Resp({"data": [{"id": "openai/gpt-oss-120b"}, {"id": VISION}]})
FINAL = json.dumps({"steps": [{"text": "I can't see a play button here."}]})


class AskFindsThings(unittest.TestCase):
    def ask(self, prompt, replies, controls=None, raw=None):
        posts = []
        def post(url, **kw): posts.append(kw["json"]); return replies.pop(0)
        with mock.patch.object(tools_mod.windows, "window_info", return_value=("chrome", "YouTube")):
            box = Toolbox("gsk", 1234, web=False, controls=True, learn=False) if controls is not None else None
        with mock.patch("nebula.agent.requests.get", return_value=MODELS), mock.patch("nebula.agent.requests.post", side_effect=post), \
             mock.patch.object(tools_mod.windows, "find_controls", return_value=controls or []):
            plan, model, _ = Agent().ask("gsk", prompt, raw, (), False, False, box)
        return plan, model, posts, box

    def test_a_clear_control_match_needs_no_ai_call(self):
        plan, model, posts, _ = self.ask("circle the play button", [], YOUTUBE, png())
        self.assertEqual(posts, []); self.assertEqual(model, "On-screen controls")
        s = plan.steps[0]; self.assertEqual(s.physical, (850, 485)); self.assertEqual(s.draw[0].kind, "circle")

    def test_icons_without_names_are_found_by_looking_then_zooming_in(self):
        replies = [reply('{"found": true, "bbox_2d": [480, 420, 540, 500], "label": "Play"}'),
                   reply('{"found": true, "bbox_2d": [400, 400, 600, 600]}')]
        plan, model, posts, _ = self.ask("circle the play button", replies, [], png(1920, 1080))
        self.assertEqual(len(posts), 2); self.assertEqual(model, VISION)
        self.assertEqual(posts[0]["messages"][0]["content"], FIND_SYSTEM)
        self.assertIn("zoomed-in", posts[1]["messages"][1]["content"][0]["text"])
        s = plan.steps[0]; x, y = s.point
        self.assertAlmostEqual(x, .51, places=2); self.assertAlmostEqual(y, .46, places=2)
        self.assertEqual(s.draw[0].kind, "circle"); self.assertFalse(s.draw[0].physical)

    def test_not_found_falls_back_to_a_normal_answer_with_the_controls_listed(self):
        controls = [control("Home", "Link"), control("Play all"), control("Play next")]   # two plays: unsure which
        plan, model, posts, box = self.ask("circle the play button", [reply('{"found": false}'), reply(FINAL)], controls, png())
        self.assertEqual(len(posts), 2)
        ctx = json.loads(posts[1]["messages"][1]["content"][0]["text"])
        self.assertIn('e1 Button "Play all"', ctx["app_controls"]); self.assertIn('e3 Link "Home"', ctx["app_controls"])
        self.assertEqual(ctx["likely_targets"], ["e1", "e2"])
        self.assertNotIn("inspect_app", [t["function"]["name"] for t in posts[1].get("tools", [])])
        self.assertEqual(box.inspect_app(), ctx["app_controls"])
        self.assertEqual(plan.steps[0].text, "I can't see a play button here.")

    def test_clicks_still_go_through_the_ai(self):
        final = json.dumps({"steps": [{"text": "Playing.", "element_id": "e1", "action": "click"}]})
        plan, model, posts, _ = self.ask("click the play button", [reply(final)], YOUTUBE, png())
        self.assertEqual(len(posts), 1); self.assertEqual(json.loads(posts[0]["messages"][1]["content"][0]["text"])["likely_targets"][:1], ["e1"])
        self.assertEqual(plan.steps[0].physical, (850, 485))


@unittest.skipUnless(sys.platform == "win32", "UI Automation is Windows-only")
class FindControlsOnWindows(unittest.TestCase):
    """The real UI Automation query, against Notepad."""
    def notepad(self, proc):
        u = ctypes.windll.user32; found = []
        proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def each(h, _):
            pid = ctypes.c_ulong(); u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
            if pid.value == proc.pid and u.IsWindowVisible(ctypes.c_void_p(h)): found.append(h)
            return True
        u.EnumWindows(proto(each), 0)
        return found[0] if found else u.FindWindowW("Notepad", None)

    def test_finds_notepads_menus(self):
        from nebula import windows
        proc = subprocess.Popen(["notepad.exe"])
        try:
            hwnd = 0
            for _ in range(50):
                hwnd = self.notepad(proc)
                if hwnd: break
                time.sleep(.2)
            if not hwnd: self.skipTest("This machine has no desktop to open Notepad on.")
            time.sleep(1)
            els = windows.find_controls(hwnd)
            names = [e["name"] for e in els]
            self.assertIn("File", names, names[:40])
            best = clear_winner(rank(locate_request("circle the file menu"), els))
            self.assertIsNotNone(best); self.assertEqual(best["name"], "File")
            l, t, r, b = best["rect"]; self.assertTrue(r > l and b > t)
        finally:
            if hwnd: ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)   # WM_CLOSE: only the window this test opened
            proc.kill(); proc.wait(10)


if __name__ == "__main__":
    unittest.main()

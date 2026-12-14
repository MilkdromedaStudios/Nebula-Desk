import datetime as dt, json, unittest
from nebula.core import *

NOW = dt.datetime(2026, 12, 13, 23, 40)   # a Sunday, late evening


class PlanV2(unittest.TestCase):
    def test_screen_label_and_drawings(self):
        raw = json.dumps({"steps": [{"text": "Export lives here", "x": 500, "y": 100, "screen": 2, "label": "Export button",
                                     "draw": [{"shape": "circle", "x": 500, "y": 100, "w": 80, "h": 40},
                                              {"shape": "rectangle", "x": 10, "y": 10},
                                              {"shape": "arrow", "x": 500, "y": 100, "from_x": 300, "from_y": 300},
                                              {"shape": "laser", "x": 1, "y": 1}, "junk"]}], "done": False})
        p = parse_plan(raw, vision=True, screens=2)
        s = p.steps[0]
        self.assertEqual((s.point, s.screen, s.label), ((.5, .1), 1, "Export button"))
        self.assertEqual([d.kind for d in s.draw], ["circle", "box", "arrow"])
        self.assertTrue(all(d.screen == 1 for d in s.draw))
        self.assertEqual(s.draw[0].rect, (.46, .08, .54, .12))
        self.assertEqual(s.draw[2].tail, (.3, .3))
        self.assertIs(p.done, False)

    def test_screen_number_out_of_range_falls_back(self):
        p = parse_plan('{"steps":[{"text":"x","x":1,"y":1,"screen":7}]}', vision=True, screens=2)
        self.assertEqual(p.steps[0].screen, 0)
        self.assertEqual(parse_plan('{"steps":[{"text":"x","x":1,"y":1,"screen":"screen2"}]}', vision=True, screens=2).steps[0].screen, 1)

    def test_drawings_need_vision_or_a_control(self):
        raw = '{"steps":[{"text":"x","draw":[{"shape":"circle","x":5,"y":5},{"shape":"box","element_id":"e3"}]}]}'
        s = parse_plan(raw, vision=False, rects={"3": (100, 100, 180, 130)}).steps[0]
        self.assertEqual(len(s.draw), 1); self.assertTrue(s.draw[0].physical); self.assertEqual(s.draw[0].rect, (100, 100, 180, 130))

    def test_top_level_draw_and_cap(self):
        many = [{"shape": "circle", "x": i, "y": i} for i in range(10)]
        p = parse_plan(json.dumps({"steps": [{"text": "a"}], "draw": many}), vision=True)
        self.assertEqual(len(p.steps[0].draw), MAX_SHAPES)
        self.assertIsNone(p.done)

    def test_allowed_actions_keeps_new_fields(self):
        p = parse_plan('{"steps":[{"text":"x","x":5,"y":5,"label":"Save","action":"click","draw":[{"shape":"circle","x":5,"y":5}]}]}', vision=True)
        q = allowed_actions(p, False)
        self.assertIsNone(q.steps[0].action); self.assertEqual(q.steps[0].label, "Save"); self.assertEqual(len(q.steps[0].draw), 1)


class Intents(unittest.TestCase):
    def test_guides(self):
        self.assertEqual(wants_guide("Walk me through exporting a PDF"), 2)
        self.assertEqual(wants_guide("show me how to add a column"), 2)
        self.assertEqual(wants_guide("how do I export this as a PDF?"), 1)
        for p in ("click save", "what is html", "hi", "x" * 400):
            self.assertEqual(wants_guide(p), 0, p)

    def test_agents(self):
        self.assertEqual(agent_request("agent: research cameras under $1000"), "research cameras under $1000")
        self.assertEqual(agent_request("Hey Nebula agent, draft an email to Sam"), "draft an email to Sam")
        self.assertEqual(agent_request("/agent compare note apps"), "compare note apps")
        self.assertEqual(agent_request("research the best laptops in the background"), "research the best laptops")
        for p in ("hello", "agent", "what's an agent?", "agent: ok"):
            self.assertIsNone(agent_request(p), p)

    def test_memory_commands(self):
        self.assertEqual(memory_command("Remember that my sister's name is Ana."), ("add", "my sister's name is Ana"))
        self.assertEqual(memory_command("forget my sister's name"), ("forget", "my sister's name"))
        self.assertEqual(memory_command("forget everything"), ("forget_all", ""))
        self.assertEqual(memory_command("What do you remember about me?"), ("list", ""))
        for p in ("remember to buy milk", "remember how to do this", "do you remember", "hello"):
            self.assertIsNone(memory_command(p), p)


class Times(unittest.TestCase):
    def when(self, p):
        r = parse_reminder(p, NOW); return r and (r["text"], r["when"].strftime("%a %d %H:%M"), r["repeat"])

    def test_reminders(self):
        cases = {
            "remind me to stretch in 20 minutes": ("stretch", "Mon 14 00:00", ""),
            "remind me at 5pm to call mom": ("call mom", "Mon 14 17:00", ""),
            "Remind me tomorrow to submit the report": ("submit the report", "Mon 14 09:00", ""),
            "set a timer for 10 minutes": ("Time's up!", "Sun 13 23:50", ""),
            "remind me every weekday at 9am to check email": ("check email", "Mon 14 09:00", "weekdays"),
            "remind me on friday at 3 to pay rent": ("pay rent", "Fri 18 15:00", ""),
            "remind me in half an hour to check the oven": ("check the oven", "Mon 14 00:10", ""),
            "remind me dec 24 at 8 pm to call grandma": ("call grandma", "Thu 24 20:00", ""),
            "remind me tonight to take out the trash": ("take out the trash", "Mon 14 20:00", ""),
            "remind me 2026-12-20 10:00 dentist": ("dentist", "Sun 20 10:00", ""),
            "remind me in 1 hour and 30 minutes to leave": ("leave", "Mon 14 01:10", ""),
        }
        for p, want in cases.items(): self.assertEqual(self.when(p), want, p)
        for p in ("remind me to drink water", "what time is it", "remind me on 2025-01-01 to x", "remind me in 900 days to x"):
            self.assertIsNone(parse_reminder(p, NOW), p)

    def test_next_run(self):
        sat = dt.datetime(2026, 12, 12, 10, 0)
        self.assertEqual(next_run(dict(kind="weekdays", time="09:00"), sat), dt.datetime(2026, 12, 14, 9, 0))
        self.assertEqual(next_run(dict(kind="daily", time="09:00"), sat), dt.datetime(2026, 12, 13, 9, 0))
        self.assertEqual(next_run(dict(kind="weekly", time="08:30", day=4), sat), dt.datetime(2026, 12, 18, 8, 30))
        self.assertEqual(next_run(dict(kind="hourly", time="00:15"), sat), dt.datetime(2026, 12, 12, 10, 15))
        self.assertEqual(describe_schedule(dict(kind="weekly", time="08:30", day=4)), "Every Friday at 8:30 AM")

    def test_routines(self):
        self.assertEqual(routine_request("every weekday at 8am summarize tech news", NOW),
                         (dict(kind="weekdays", time="08:00", day=0), "summarize tech news"))
        self.assertEqual(routine_request("every monday at 10 send me a recap of AI news", NOW)[1], "send me a recap of AI news")
        self.assertEqual(routine_request("agent: every morning give me a news summary", NOW)[0]["kind"], "daily")
        for p in ("open notepad", "remind me every day at 9 to stretch", "every day", "what happens every day at noon in Tokyo? " * 3):
            self.assertIsNone(routine_request(p, NOW), p)

    def test_fmt_when(self):
        self.assertEqual(fmt_when(NOW + dt.timedelta(minutes=20), NOW), "in 20 min")
        self.assertEqual(fmt_when(dt.datetime(2026, 12, 14, 9, 0), NOW), "tomorrow at 9:00 AM")


class Misc(unittest.TestCase):
    def test_dictation(self):
        self.assertEqual(clean_dictation("um so hi Sam, new line uh thanks for the notes. new paragraph best , Chris"),
                         "So hi Sam,\nThanks for the notes.\n\nBest, Chris")
        self.assertEqual(clean_dictation("Hello. New line. How are you?"), "Hello.\nHow are you?")
        self.assertEqual(clean_dictation("   "), "")
        self.assertEqual(clean_dictation("I like hummus"), "I like hummus")   # no filler inside words

    def test_spoken_punctuation(self):
        self.assertEqual(clean_dictation("hi comma how are you question mark new line thanks period"), "Hi, how are you?\nThanks.")
        self.assertEqual(clean_dictation("Hi, comma, how are you? Question mark."), "Hi, how are you?")   # Whisper's own punctuation too
        self.assertEqual(clean_dictation("wow exclamation point that is great full stop"), "Wow! That is great.")
        self.assertEqual(clean_dictation("list colon new line eggs"), "List:\nEggs")
        # "period" and "colon" stay words where they are words
        for text in ("It took a long period of time", "We met for a period. Then left", "It lasted a long period", "My colon"):
            self.assertEqual(clean_dictation(text), text)

    def test_low_usage(self):
        self.assertEqual(low_usage({"remaining-requests": 12, "limit-requests": 1000}), 12)
        self.assertEqual(low_usage({"remaining-requests": 90, "limit-requests": 1000}), 90)
        self.assertIsNone(low_usage({"remaining-requests": 500, "limit-requests": 1000}))
        self.assertIsNone(low_usage({}))

    def test_follow_target_flips_at_edges(self):
        area = (0, 0, 1920, 1080)
        self.assertEqual(follow_target((100, 100), area), (122, 122))
        x, y = follow_target((1910, 1075), area)
        self.assertLess(x, 1910); self.assertLess(y, 1075)

    def test_sketch_geometry(self):
        pts = sketch_ellipse((100, 100, 200, 140))
        self.assertGreater(len(pts), 40)
        xs = [p[0] for p in pts]; self.assertLess(min(xs), 100); self.assertGreater(max(xs), 200)
        a, b = arrow_head((100, 100), (0, 100))
        self.assertLess(a[0], 100); self.assertLess(b[0], 100); self.assertNotEqual(a[1], b[1])


if __name__ == "__main__":
    unittest.main()

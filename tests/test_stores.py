import datetime as dt, json, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from nebula import integrations as I
from nebula.memory import Memory, load_history, save_history
from nebula.reminders import Reminders, Routines


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.m = Memory(Path(self.tmp.name) / "memory.json")

    def test_add_dedupe_recall_forget(self):
        self.m.add("My sister's name is Ana", now=1)
        self.m.add("my sister's name is Ana.", now=2)          # same words: refreshed, not duplicated
        self.m.add("I edit videos in DaVinci Resolve", now=3)
        self.assertEqual(self.m.count(), 2)
        self.assertEqual(self.m.recall("how do I color grade in davinci resolve")[0], "I edit videos in DaVinci Resolve")
        self.assertEqual(self.m.forget("sister name"), ["my sister's name is Ana"])   # newest wording kept
        self.assertEqual([x["text"] for x in self.m.all()], ["I edit videos in DaVinci Resolve"])
        self.m.clear(); self.assertEqual(self.m.all(), [])

    def test_refuses_secrets_and_junk(self):
        for bad in ("my password is hunter2", "my credit card number is 4111", "", "x" * 400):
            with self.assertRaises(ValueError): self.m.add(bad)

    def test_cap_drops_auto_first(self):
        with mock.patch("nebula.memory.MAX", 3):
            self.m.add("user fact one", "user", 1); self.m.add("auto fact two", "auto", 2)
            self.m.add("user fact three", "user", 3); self.m.add("user fact four", "user", 4)
            self.assertEqual({x["text"] for x in self.m.all()}, {"user fact one", "user fact three", "user fact four"})

    def test_history_expires(self):
        p = Path(self.tmp.name) / "h.json"
        save_history([dict(user=f"q{i}", assistant="a") for i in range(9)], p, now=1000)
        self.assertEqual(len(load_history(p, now=1100)), 6)
        self.assertEqual(load_history(p, now=1000 + 13 * 3600), [])


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.r = Reminders(Path(self.tmp.name) / "r.json"); self.ro = Routines(Path(self.tmp.name) / "ro.json")

    def test_one_off_and_repeating(self):
        now = dt.datetime(2026, 12, 14, 8, 0).timestamp()
        self.r.add("stretch", now + 60, now=now)
        self.r.add("standup", dt.datetime(2026, 12, 14, 9, 0), "weekdays", now=now)
        self.assertEqual(self.r.pop_due(now + 30), [])
        self.assertEqual([d["text"] for d in self.r.pop_due(now + 61)], ["stretch"])
        due = self.r.pop_due(dt.datetime(2026, 12, 14, 9, 0, 5).timestamp())
        self.assertEqual([d["text"] for d in due], ["standup"])
        left = self.r.upcoming(); self.assertEqual(len(left), 1)
        self.assertEqual(dt.datetime.fromtimestamp(left[0]["due"]), dt.datetime(2026, 12, 15, 9, 0))
        # survives a restart
        self.assertEqual(len(Reminders(self.r.path).upcoming()), 1)

    def test_rejects_past_and_far(self):
        now = time.time()
        with self.assertRaises(ValueError): self.r.add("x", now - 3600, now=now)
        with self.assertRaises(ValueError): self.r.add("x", now + 500 * 86400, now=now)

    def test_routines_catch_up_once(self):
        mon8 = dt.datetime(2026, 12, 14, 7, 0).timestamp()
        item = self.ro.add("summarize tech news", dict(kind="weekdays", time="08:00"), now=mon8)
        self.assertEqual(dt.datetime.fromtimestamp(item["next"]), dt.datetime(2026, 12, 14, 8, 0))
        self.assertEqual(self.ro.pop_due(mon8), [])
        ran = self.ro.pop_due(dt.datetime(2026, 12, 14, 8, 0, 20).timestamp())
        self.assertEqual([d["prompt"] for d in ran], ["summarize tech news"])
        self.assertEqual(self.ro.pop_due(dt.datetime(2026, 12, 14, 8, 1).timestamp()), [])
        # PC off for days: skip stale runs, don't replay them
        self.assertEqual(self.ro.pop_due(dt.datetime(2026, 12, 18, 23, 0).timestamp()), [])
        self.assertTrue(self.ro.set_enabled(item["id"], False))
        self.assertEqual(self.ro.pop_due(dt.datetime(2026, 12, 21, 8, 0, 5).timestamp()), [])
        with self.assertRaises(ValueError): self.ro.add("x", dict(kind="daily"))
        with self.assertRaises(ValueError): self.ro.add("a real task", dict(kind="sometimes"))


class IntegrationTests(unittest.TestCase):
    def test_compose_urls(self):
        self.assertEqual(I.recipients("Sam <sam@x.com>, bad, ana@y.org; sam@x.com"), ["sam@x.com", "ana@y.org"])
        self.assertEqual(I.compose_url("default", "sam@x.com", "Hi there", "Line 1\nLine 2"),
                         "mailto:sam@x.com?subject=Hi%20there&body=Line%201%0D%0ALine%202")
        self.assertTrue(I.compose_url("gmail", "sam@x.com", "Hi", "b").startswith("https://mail.google.com/mail/?view=cm&fs=1&to=sam%40x.com"))
        self.assertIn("deeplink/compose", I.compose_url("outlook", "", "Hi", ""))

    def test_ics(self):
        start = dt.datetime(2026, 12, 18, 15, 0)
        ics = I.ics_event("Dentist, checkup; yearly", start, None, "Main St", "Bring card\nand ID " + "x" * 120, uid="u1",
                          stamp=dt.datetime(2026, 12, 13, tzinfo=dt.timezone.utc))
        self.assertIn("DTSTART:20261218T150000\r\nDTEND:20261218T160000", ics)
        self.assertIn("SUMMARY:Dentist\\, checkup\\; yearly", ics)
        self.assertIn("DESCRIPTION:Bring card\\nand ID", ics)
        self.assertTrue(all(len(l.encode()) <= 75 for l in ics.split("\r\n")))
        self.assertIn("dates=20261218T150000%2F20261218T160000", I.calendar_url("google", "Dentist", start))
        self.assertIsNone(I.calendar_url("default", "x", start))

    def test_parse_time(self):
        now = dt.datetime(2026, 12, 13, 12, 0)
        self.assertEqual(I.parse_time("2026-12-18T15:00", now), dt.datetime(2026, 12, 18, 15, 0))
        self.assertEqual(I.parse_time("friday at 3pm", now), dt.datetime(2026, 12, 18, 15, 0))
        with self.assertRaises(ValueError): I.parse_time("whenever", now)

    def test_notes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "notes.md"; I.add_note("buy milk", dt.datetime(2026, 12, 13, 9, 5), p)
            self.assertIn("## Sun 13 Dec 2026, 09:05\n\nbuy milk", I.read_notes(p))
            with self.assertRaises(ValueError): I.add_note("  ", path=p)

    def test_notion(self):
        self.assertEqual(I.notion_id("https://www.notion.so/My-Page-0123456789abcdef0123456789abcdef?pvs=4"), "01234567-89ab-cdef-0123-456789abcdef")
        self.assertEqual(I.notion_id("nope"), "")
        blocks = I.notion_blocks("# Title\n- one\n1. first\n- [x] done\nplain " + "y" * 2000)
        self.assertEqual([b["type"] for b in blocks], ["heading_1", "bulleted_list_item", "numbered_list_item", "to_do", "paragraph", "paragraph"])
        self.assertTrue(blocks[3]["to_do"]["checked"])
        class R:
            status_code = 200; ok = True
            def json(self): return {"url": "https://notion.so/new"}
        post = mock.Mock(return_value=R())
        url = I.notion_create_page("secret", "0123456789abcdef0123456789abcdef", "Report", "hello", post=post)
        self.assertEqual(url, "https://notion.so/new")
        body = json.loads(post.call_args.kwargs["data"]); self.assertEqual(body["parent"]["page_id"], "01234567-89ab-cdef-0123-456789abcdef")
        with self.assertRaises(RuntimeError): I.notion_create_page("", "x", "t", "c", post=post)

    def test_safe_name(self):
        self.assertEqual(I.safe_name('Q4: report / "final"?'), "Q4 report final")
        self.assertEqual(I.safe_name("CON"), "item"); self.assertEqual(I.safe_name("..."), "item")


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.roots = {n: (base / n.capitalize()) for n in ("desktop", "documents")}
        for p in self.roots.values(): p.mkdir()
        self.roots = {k: v.resolve() for k, v in self.roots.items()}
        for n in ("Screenshot 1.png", "Screenshot 2.png", "notes.txt"): (self.roots["desktop"] / n).write_text("x")
        (self.roots["desktop"] / ".secret").mkdir()

    def test_listing_and_boundaries(self):
        out = I.list_folder("Desktop", self.roots)
        self.assertIn("Screenshot 1.png", out); self.assertNotIn(".secret", out)
        for bad in ("C:/Windows", "/etc", "Desktop/.secret", "Desktop/../../"):
            with self.assertRaises(ValueError): I.resolve_folder(bad, self.roots)

    def test_moves_validate_apply_undo(self):
        d = self.roots["desktop"]
        pairs, problems = I.check_moves([{"from": "Desktop/Screenshot 1.png", "to": "Screenshots"},
                                         {"from": "Desktop/Screenshot 2.png", "to": "Desktop/Screenshots"},
                                         {"from": "Desktop/notes.txt", "to": "Documents"},          # would leave Desktop
                                         {"from": "Desktop/missing.png", "to": "Screenshots"}], self.roots)
        self.assertEqual(len(pairs), 2); self.assertEqual(len(problems), 2)
        done, errors = I.apply_moves(pairs)
        self.assertEqual(errors, []); self.assertTrue((d / "Screenshots" / "Screenshot 1.png").exists())
        back, errors = I.undo_moves(done)
        self.assertEqual(errors, []); self.assertTrue((d / "Screenshot 1.png").exists()); self.assertFalse((d / "Screenshots").exists())

    def test_never_overwrites(self):
        d = self.roots["desktop"]; (d / "Shots").mkdir(); (d / "Shots" / "notes.txt").write_text("keep")
        pairs, problems = I.check_moves([{"from": "Desktop/notes.txt", "to": "Shots"}], self.roots)
        self.assertEqual(pairs, []); self.assertIn("already exists", problems[0])


if __name__ == "__main__":
    unittest.main()

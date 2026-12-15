"""The 'Meet Nebula' window the tour opens: what Nebula can do, in bullet points."""
import unittest
from unittest import mock
from PySide6.QtCore import QRect, QRectF
from PySide6.QtWidgets import QApplication, QDialog, QLabel
from nebula.glass import install_theme
from nebula.welcome import Welcome, SECTIONS, EXAMPLES


class MeetNebula(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([]); install_theme(cls.app)

    def make(self, version="0.13.1"):
        d = Welcome(version); self.addCleanup(d.close); return d

    def shown(self):
        d = self.make(); d.place_on(self.app.primaryScreen()); d.show(); self.app.processEvents(); return d

    def test_eight_cards_with_their_bullets(self):
        d = self.make()
        self.assertEqual(list(d.cards), ["see", "guide", "act", "voice", "remember", "agents", "web", "you"])
        texts = " ".join(l.text() for l in d.findChildren(QLabel))
        for _, glyph, title, bullets in SECTIONS:
            self.assertIn(title, texts); self.assertTrue(3 <= len(bullets) <= 4)
            for b in bullets: self.assertIn(b, texts)
        self.assertIn("Milkdromeda Studios · v0.13.1", texts)
        self.assertNotIn(" · v", " ".join(l.text() for l in self.make("").findChildren(QLabel)))

    def test_rects_are_on_screen_inside_the_window(self):
        d = self.shown(); frame = QRectF(d.frameGeometry())
        for key in d.cards:
            r = d.card_rect(key)
            self.assertFalse(r.isEmpty(), key); self.assertTrue(frame.contains(r), (key, r, frame))
        self.assertTrue(d.card_rect("nope").isEmpty())
        ex = d.examples_rect(); self.assertFalse(ex.isEmpty()); self.assertTrue(frame.contains(ex))

    def test_example_chips_say_what_to_try(self):
        d = self.make(); got = []; d.tried.connect(got.append)
        self.assertEqual([b.text() for b in d.chip_buttons], list(EXAMPLES))
        for b in d.chip_buttons: self.assertTrue(b.accessibleName().startswith("Try: "))
        d.chip_buttons[1].click(); self.assertEqual(got, [EXAMPLES[1]])

    def test_tour_buttons(self):
        d = self.make(); fired = []
        d.skipped.connect(lambda: fired.append("skip")); d.advance.connect(lambda: fired.append("next")); d.replay.connect(lambda: fired.append("replay"))
        d.set_touring(True)
        self.assertTrue(d.skip_btn.isVisibleTo(d) and d.next_btn.isVisibleTo(d))
        self.assertFalse(d.replay_btn.isVisibleTo(d) or d.start_btn.isVisibleTo(d))
        d.skip_btn.click(); d.next_btn.click(); self.assertEqual(fired, ["skip", "next"])
        d.set_touring(False)
        self.assertTrue(d.replay_btn.isVisibleTo(d) and d.start_btn.isVisibleTo(d))
        self.assertFalse(d.skip_btn.isVisibleTo(d) or d.next_btn.isVisibleTo(d))
        d.replay_btn.click(); self.assertEqual(fired, ["skip", "next", "replay"])
        d.show(); d.start_btn.click()
        self.assertEqual(d.result(), QDialog.DialogCode.Accepted); self.assertFalse(d.isVisible())

    def test_closing_during_the_tour_ends_it(self):
        d = self.make(); fired = []; d.skipped.connect(lambda: fired.append("skip"))
        d.set_touring(True); d.show(); d.reject(); self.assertEqual(fired, ["skip"])
        d.show(); d.reject(); self.assertEqual(fired, ["skip"])   # not touring any more: just closes

    def test_one_card_lit_at_a_time(self):
        d = self.make()
        def lit(): return [k for k, c in d.cards.items() if c.property("lit")]
        d.highlight("agents"); self.assertEqual(lit(), ["agents"])
        d.highlight("voice"); self.assertEqual(lit(), ["voice"])
        d.highlight(None); self.assertEqual(lit(), [])

    def test_fits_a_small_laptop_screen(self):
        screen = mock.Mock(); screen.availableGeometry.return_value = QRect(0, 0, 1093, 614)   # 1366×768 at 125%
        d = self.make(); d.place_on(screen)
        self.assertLessEqual(d.height(), 614); self.assertGreaterEqual(d.y(), 0); self.assertLessEqual(d.y() + d.height(), 614)
        self.assertGreaterEqual(d.x(), 0); self.assertLessEqual(d.x() + d.width(), 1093)
        self.assertLess(d.x() + d.width() / 2, 1093 / 2)                      # left of centre, room for Nebula
        self.assertLess(d.scroll.height(), d.inner.minimumHeight())          # the cards scroll instead
        big = mock.Mock(); big.availableGeometry.return_value = QRect(0, 0, 1920, 1040)
        d.place_on(big); self.assertEqual(d.scroll.height(), d.inner.minimumHeight())   # roomy screen: no scrolling


if __name__ == "__main__": unittest.main()

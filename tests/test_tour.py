"""The tour: Next, Skip, Esc/Stop, closing the window and trying an example all end or move it cleanly."""
import unittest
from unittest import mock
from nebula.settings import DEFAULT


class TourControls(unittest.TestCase):
    def fake(self):
        from nebula.ui import Controller
        c = mock.Mock(); c.cfg = DEFAULT.copy(); c.busy = True; c.listening = False
        for name in ("tour_next", "end_tour", "try_example", "welcome_closed", "abort"):
            setattr(c, name, getattr(Controller, name).__get__(c))
        c.touring = dict(i=3, gen=7, run=mock.Mock())
        return c

    def test_next_moves_on_without_waiting_for_the_bubble(self):
        c = self.fake(); c.tour_next()
        c.cursor.clear.assert_called_once(); c.touring["run"].assert_called_once_with(4)

    def test_ending_puts_everything_back_and_offers_screen_vision(self):
        c = self.fake(); w = c.welcome
        with mock.patch("nebula.ui.QTimer.singleShot") as later:
            c.end_tour(skipped=True)
        self.assertIsNone(c.touring); c.sketch.clear.assert_called(); c.finish.assert_called_once(); c.retreat.assert_called_once()
        w.set_touring.assert_called_once_with(False); w.highlight.assert_called_with(None)
        self.assertIs(later.call_args[0][1], c.offer_vision)
        c.finish.reset_mock(); c.end_tour(); c.finish.assert_not_called()   # only once

    def test_stop_and_closing_the_window_end_the_tour(self):
        c = self.fake()
        with mock.patch("nebula.ui.QTimer.singleShot"): c.abort()
        self.assertIsNone(c.touring); c.say_and_leave.assert_not_called()
        c = self.fake()
        with mock.patch("nebula.ui.QTimer.singleShot"): c.welcome_closed(0)
        self.assertIsNone(c.touring); self.assertIsNone(c.welcome); c.finish.assert_called_once()

    def test_trying_an_example_ends_the_tour_closes_the_window_and_asks(self):
        c = self.fake(); w = c.welcome
        with mock.patch("nebula.ui.QTimer.singleShot") as later:
            c.try_example("Circle the Start button")
        self.assertIsNone(c.touring); w.accept.assert_called_once()
        later.call_args_list[-1][0][1](); c.submit.assert_called_once_with("Circle the Start button")


if __name__ == "__main__": unittest.main()

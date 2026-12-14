import os, unittest
from unittest import mock
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt,QRect,QSize,QPoint
from PySide6.QtWidgets import QApplication
from nebula.pet_ui import PetHome,popup_position
from nebula.pet import Companion
from nebula.settings import DEFAULT
from nebula.ui import SearchBar,Controller

class PresenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def test_popup_flags(self):
        class Fake:
            pet=Companion(); cfg=DEFAULT.copy()
        d=PetHome(Fake())
        self.assertEqual(d.windowType(),Qt.WindowType.Popup)
        self.assertTrue(d.windowFlags() & Qt.WindowType.FramelessWindowHint)
        d.close()
    def test_popup_position(self):
        area=QRect(0,0,1920,1040); size=QSize(326,240)
        for anchor in (QRect(1840,1045,30,30),QRect(1840,-35,30,30),QRect(-35,500,30,30),QRect(1925,500,30,30)):
            pt=popup_position(anchor,size,area)
            self.assertTrue(area.contains(QRect(pt,size)))
    def test_face_expires_even_while_hovered(self):
        b=SearchBar(DEFAULT.copy()); b.hover=True
        with mock.patch("nebula.ui.time.monotonic",return_value=100):
            b.flash_pet(); self.assertTrue(b.pet_face_visible())
        with mock.patch("nebula.ui.time.monotonic",return_value=105):
            self.assertFalse(b.pet_face_visible())
        b.pet_timer.stop(); b.popup.close(); b.close()
    def fake(self,**cfg):
        # These cover the companion waiting in the search bar; following the cursor is tested below.
        c=mock.Mock(); c.cfg=DEFAULT|dict(pet_home="bar")|cfg; c.busy=False; c.hidden=False; c.listening=False; c.capturing=False
        c.cursor.isVisible.return_value=True; c.cursor.home=False; c.cursor.bubble.isVisible.return_value=False
        return c
    def test_linger_timer(self):
        c=self.fake(pet_linger=8); Controller.retreat(c)
        c.pet_return_timer.start.assert_called_once_with(8000); c.return_pet_now.assert_not_called()
    def test_stay_out_and_manual_return(self):
        c=self.fake(pet_return=False); Controller.retreat(c)
        c.pet_return_timer.start.assert_not_called(); c.return_pet_now.assert_not_called()
        Controller.return_pet_now(c); c.cursor.go_home.assert_not_called()
        Controller.return_pet_now(c,force=True); c.cursor.go_home.assert_called_once()
    def test_following_by_default_goes_back_to_the_cursor(self):
        c=self.fake(pet_home=DEFAULT["pet_home"]); self.assertEqual(DEFAULT["pet_home"],"cursor")
        Controller.retreat(c); c.companion_follow.assert_called_once(); c.pet_return_timer.start.assert_not_called(); c.cursor.go_home.assert_not_called()
    def test_busy_guard(self):
        c=self.fake(); c.busy=True; Controller.return_pet_now(c); c.cursor.go_home.assert_not_called()
    def test_new_request_cancels_return(self):
        c=self.fake(); c.cursor.flight={"home":True}; callback=mock.Mock()
        Controller.out(c,callback); c.pet_return_timer.stop.assert_called_once(); c.cursor.reset_motion.assert_called_once(); callback.assert_called_once()

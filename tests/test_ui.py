import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from nebula.glass import GlassDialog,install_theme
from nebula.ui import SearchBar
from nebula.settings import DEFAULT

class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        install_theme(cls.app)
    def test_dialog_is_frameless_tool(self):
        d=GlassDialog("Test"); self.assertTrue(d.windowFlags() & Qt.WindowType.Tool)
        self.assertTrue(d.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(d.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)); d.close()
    def test_search_submits_ai_prompt(self):
        bar=SearchBar(DEFAULT.copy()); messages=[]; bar.sent.connect(messages.append)
        bar.entry.setText("Hello Nebula"); bar.submit()
        self.assertEqual(messages,["Hello Nebula"]); self.assertEqual(bar.entry.text(),"")
        self.assertFalse(bar.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        bar.popup.close(); bar.close()
    def test_compact_prompt(self):
        bar=SearchBar(DEFAULT.copy()); messages=[]; bar.sent.connect(messages.append)
        bar.set_compact(True); self.assertTrue(bar.entry.isHidden())
        bar.popup_entry.setText("Compact prompt"); bar.submit_popup()
        self.assertEqual(messages,["Compact prompt"])
        bar.set_compact(False); self.assertFalse(bar.entry.isHidden())
        bar.popup.close(); bar.close()
    def test_click_glyph_does_not_change_auto_mode(self):
        bar=SearchBar(DEFAULT.copy()); bar.show()
        QTest.mouseClick(bar.glyph,Qt.MouseButton.LeftButton)
        self.assertEqual(bar.cfg["mode"],"auto")
        bar.popup.close(); bar.close()

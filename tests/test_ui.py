import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtTest import QTest
from nebula.glass import GlassDialog,install_theme,Toggle
from nebula.ui import SearchBar,Cursor,Bubble
from nebula.settings import DEFAULT
from nebula import brand
from unittest import mock
from PySide6.QtGui import QGuiApplication

class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        install_theme(cls.app)
    def bar(self):
        b=SearchBar(DEFAULT.copy()); b.apps=[("Notepad","np"),("Paint","mspaint")]; return b
    def test_dialog_is_frameless_tool(self):
        d=GlassDialog("Test"); self.assertTrue(d.windowFlags() & Qt.WindowType.Tool)
        self.assertTrue(d.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(d.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)); d.close()
    def test_question_goes_to_ai(self):
        b=self.bar(); asked=[]; opened=[]; b.sent.connect(asked.append); b.chosen.connect(opened.append)
        b.entry.setText("What is on my screen?"); b.submit()
        self.assertEqual(asked,["What is on my screen?"]); self.assertEqual(opened,[]); self.assertEqual(b.entry.text(),"")
        self.assertFalse(b.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        b.popup.close(); b.close()
    def test_app_name_opens_app(self):
        b=self.bar(); asked=[]; opened=[]; b.sent.connect(asked.append); b.chosen.connect(opened.append)
        b.entry.setText("notep"); b.submit()
        self.assertEqual(asked,[]); self.assertEqual((opened[0].kind,opened[0].payload),("app","np"))
        b.popup.close(); b.close()
    def test_arrow_keys_pick_result(self):
        b=self.bar(); asked=[]; b.sent.connect(asked.append); b.show()
        b.entry.setText("notep"); QTest.keyClick(b.entry,Qt.Key.Key_Down); QTest.keyClick(b.entry,Qt.Key.Key_Return)
        self.assertEqual(asked,["notep"])   # second row is "Ask Nebula"
        b.popup.close(); b.close()
    def test_escape_clears(self):
        b=self.bar(); b.show(); b.entry.setText("paint"); QTest.keyClick(b.entry,Qt.Key.Key_Escape)
        self.assertEqual(b.entry.text(),""); self.assertFalse(b.popup.isVisible()); b.popup.close(); b.close()
    def test_compact_prompt(self):
        b=self.bar(); asked=[]; b.sent.connect(asked.append)
        b.set_compact(True); self.assertTrue(b.entry.isHidden())
        self.assertFalse(b.popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        b.popup_entry.setText("Compact prompt"); b.submit_popup()
        self.assertEqual(asked,["Compact prompt"])
        b.set_compact(False); self.assertFalse(b.entry.isHidden())
        self.assertTrue(b.popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        b.popup.close(); b.close()
    def test_inline_flyout_never_steals_focus(self):
        b=self.bar(); self.assertTrue(b.popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus); b.popup.close(); b.close()
    def test_click_does_not_change_auto_mode(self):
        b=self.bar(); b.show(); QTest.mouseClick(b,Qt.MouseButton.LeftButton)
        self.assertEqual(b.cfg["mode"],"auto"); b.popup.close(); b.close()
    def test_busy_locks_input(self):
        b=self.bar(); asked=[]; b.sent.connect(asked.append); b.busy(True)
        b.entry.setText("hello?"); b.submit(); self.assertEqual(asked,[]); b.busy(False); b.close()
    def test_click_message_copies_full_text(self):
        b=Bubble(); self.addCleanup(b.close)
        b.layout_for("Full message\nSecond line"); b.shown="Full"; b.show()
        self.app.clipboard().setText("old")
        QTest.mouseClick(b,Qt.MouseButton.LeftButton,pos=b.rect().center())
        self.assertEqual(self.app.clipboard().text(),"Full message\nSecond line")
        self.assertTrue(b.copied)
        b.layout_for("Next message"); self.assertFalse(b.copied)
        QTest.mouseClick(b,Qt.MouseButton.RightButton,pos=b.rect().center())
        self.assertEqual(self.app.clipboard().text(),"Full message\nSecond line")

    def test_click_message_does_not_skip_reply(self):
        c=Cursor(DEFAULT|{"reduce_motion":True}); self.addCleanup(c.close); self.addCleanup(c.bubble.close)
        done=[]; c.message("Copy me",lambda:done.append(True),hold=3000)
        QTest.mouseClick(c.bubble,Qt.MouseButton.LeftButton,pos=c.bubble.rect().center())
        self.assertEqual(self.app.clipboard().text(),"Copy me")
        self.assertEqual(done,[]); self.assertTrue(c.hold.isActive())
        c.clear()

    def test_cursor_is_click_through(self):
        c=Cursor(DEFAULT.copy())
        self.assertTrue(c.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertFalse(c.bubble.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        self.assertTrue(c.bubble.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
        c.place((300,200)); self.assertEqual((c.tip().x(),c.tip().y()),(300,200))
        c.message("Hello"); c.clear(); c.close(); c.bubble.close()
    def test_reduced_motion_preserves_cursor_callbacks(self):
        cursor = Cursor(DEFAULT | {"reduce_motion": True})
        self.addCleanup(cursor.close)
        self.addCleanup(cursor.bubble.close)
        finished = []
        cursor.spawn(QPoint(200, 200), lambda: finished.append("spawned"))
        cursor.go((300, 200), lambda: finished.append("arrived"))
        cursor.message("Reply", persistent=True)
        self.assertEqual(cursor.tip(), QPoint(300, 200))
        self.assertEqual(cursor.bubble.shown, "Reply")
        self.assertFalse(cursor.anim.isActive())
        cursor.go_home(QPoint(200, 200), lambda: finished.append("home"))
        self.assertEqual(finished, ["spawned", "arrived", "home"])
        self.assertFalse(cursor.isVisible())
        cursor.spawn(QPoint(200, 200))
        cursor.set_state("thinking")
        cursor.cfg["reduce_motion"] = False
        cursor.reload()
        self.assertTrue(cursor.anim.isActive())
    def test_follows_autohide_taskbar(self):
        g=QGuiApplication.primaryScreen().geometry(); W,H=g.width(),g.height()
        mon=(0,0,W,H); shown=(0,H-48,W,H); search=(100,H-44,350,H-4)
        b=self.bar(); b.search,b.search_bar=search,shown
        with mock.patch("nebula.ui.windows.monitor_for",return_value=mon), mock.patch("nebula.ui.windows.keep_above"):
            with mock.patch("nebula.ui.windows.taskbar",return_value=shown):
                b.reposition(); self.assertTrue(b.isVisible()); self.assertTrue(b.anchored)
                self.assertEqual((b.x(),b.y(),b.width(),b.height()),(100,H-44,250,40))
            with mock.patch("nebula.ui.windows.taskbar",return_value=(0,H-20,W,H+28)):   # sliding away
                b.reposition(); self.assertTrue(b.isVisible()); self.assertEqual(b.y(),H-16); self.assertFalse(b.mask().isEmpty())
            with mock.patch("nebula.ui.windows.taskbar",return_value=(0,H-2,W,H+46)):    # auto-hidden
                b.reposition(); self.assertFalse(b.isVisible()); self.assertTrue(b.hidden_by_taskbar)
            with mock.patch("nebula.ui.windows.taskbar",return_value=shown):             # back
                b.reposition(); self.assertTrue(b.isVisible()); self.assertEqual(b.y(),H-44); self.assertTrue(b.mask().isEmpty())
        b.popup.close(); b.close()
    def test_cursor_spawns_and_flies_home(self):
        b=self.bar(); b.setGeometry(100,500,280,36); b.show()
        c=Cursor(DEFAULT.copy()); done=[]
        c.spawn(b.home_point(),lambda: c.go((400,200),lambda: done.append("arrived")))
        self.assertTrue(c.isVisible()); self.assertFalse(c.home)
        QTest.qWait(2600); self.assertEqual(done,["arrived"]); self.assertEqual(c.tip(),QPoint(400,200))
        c.go_home(lambda: QPointF(b.home_point()),lambda: done.append("home"))
        QTest.qWait(2600); self.assertEqual(done,["arrived","home"]); self.assertTrue(c.home); self.assertFalse(c.isVisible())
        c.close(); c.bubble.close(); b.popup.close(); b.close()
    def test_trail_can_be_disabled(self):
        for on in (True,False):
            c=Cursor(DEFAULT|{"trail":on}); c.spawn(QPoint(100,500),lambda: c.go((400,200),None))
            seen=0
            for _ in range(40): QTest.qWait(40); seen=max(seen,len(c.trail))
            self.assertEqual(seen>0,on)
            c.close(); c.bubble.close()
    def test_rate_limit_countdown(self):
        b=self.bar(); b.cooldown(42)
        self.assertIn("Groq limit reached",b.entry.placeholderText()); self.assertIn("42s",b.entry.placeholderText())
        b.busy(True); self.assertIn("thinking",b.entry.placeholderText()); b.busy(False); b.close()
    def test_bar_is_slim_on_taskbar(self):
        b=self.bar(); b.anchored=True; b.setGeometry(100,1032,220,48)
        p=b.pill(); self.assertLessEqual(p.height(),34); self.assertGreaterEqual(p.top(),7); self.assertLessEqual(p.bottom(),41)
        b.close(); b.popup.close()
    def test_steps_aside_for_screenshot_overlay(self):
        from nebula.ui import Controller
        class C: pass
        c=C(); c.bar=self.bar(); c.bar.show(); c.bar.state=("x",)
        with mock.patch("nebula.ui.windows.capture_overlay",return_value=True), mock.patch("nebula.ui.windows.shell_search_active",return_value=False):
            self.assertTrue(Controller.check_shell(c))
        self.assertTrue(c.snipping); self.assertFalse(c.bar.isVisible()); self.assertIsNone(c.bar.state)
        with mock.patch("nebula.ui.windows.capture_overlay",return_value=False), mock.patch("nebula.ui.windows.shell_search_active",return_value=False):
            self.assertFalse(Controller.check_shell(c))
        c.bar.close(); c.bar.popup.close()
    def test_mic_in_bar(self):
        b=self.bar(); b.setGeometry(100,500,280,36); b.show()
        self.assertTrue(b.mic.isVisible()); self.assertGreater(b.mic.x(),200)
        b.set_listening("listening",.7); self.assertIn("Listening",b.entry.placeholderText()); self.assertEqual(b.mic.state,"listening")
        b.set_listening("transcribing"); self.assertIn("Transcribing",b.entry.placeholderText())
        b.set_listening(""); self.assertIn("Search or ask",b.entry.placeholderText())
        b.cfg["voice"]=False; b.place_mic(); self.assertFalse(b.mic.isVisible())
        b.popup.close(); b.close()
    def test_bubble_waits_for_speech(self):
        c=Cursor(DEFAULT.copy()); said=[]; talking=[True]; done=[]
        c.say=said.append; c.saying=lambda: talking[0]
        c.place(QPoint(300,300)); c.show(); c.message("Hello there",lambda: done.append(1),hold=100)
        QTest.qWait(900); self.assertEqual(said,["Hello there"]); self.assertEqual(done,[])   # still speaking
        talking[0]=False; QTest.qWait(700); self.assertEqual(done,[1])
        c.message("Thinking…",persistent=True); self.assertEqual(said,["Hello there"])        # status isn't spoken
        c.close(); c.bubble.close()
    def test_toggle(self):
        t=Toggle(False); QTest.mouseClick(t,Qt.MouseButton.LeftButton); self.assertTrue(t.isChecked())
    def test_icon_sizes(self):
        icon=brand.app_icon(); self.assertFalse(icon.isNull())
        self.assertGreaterEqual(len(icon.availableSizes()),8)
if __name__=="__main__": unittest.main()


class SettingsDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]); install_theme(cls.app)
    def make(self, keys):
        from nebula.ui import Preferences, Bridge
        from nebula import providers, voice
        class F: pass
        f=F(); f.cfg=DEFAULT.copy(); f.update=None; f.last_model=""; f.bridge=Bridge(); f.voice_downloading=False
        f.profiles=providers.load([]); f.key=keys.get("groq",""); f.download_voice=lambda: None
        classic=mock.Mock(); classic.voices.return_value=[]; f.speaker=voice.Voices(classic,None)
        with mock.patch("nebula.settings.get_key", side_effect=lambda pid="groq": keys.get(pid,"")), mock.patch("nebula.voice.installed", return_value=False):
            return f, Preferences(f)
    def test_switch_add_and_save_providers_and_cursor(self):
        keys={"groq":"gsk_a","openai":"sk-old"}; f,d=self.make(keys)
        with mock.patch("nebula.settings.get_key", side_effect=lambda pid="groq": keys.get(pid,"")):
            d.show_page("AI provider"); self.assertEqual(d.page(),"AI provider")   # rows show on their own category's page
            self.assertEqual(d.prov.currentData(),"groq"); self.assertFalse(d.base_row.isVisibleTo(d)); self.assertEqual(d.model.currentText(),"Automatic")
            d.prov.setCurrentIndex(d.prov.findData("openai")); self.assertEqual(d.key.text(),"sk-old"); d.key.setText("sk-new"); d.model.setCurrentText("gpt-5")
            d.prov.setCurrentIndex(d.prov.findData("ollama")); self.assertTrue(d.base_row.isVisibleTo(d)); self.assertFalse(d.key_row.isVisibleTo(d))
            d.add_custom(); d.name_edit.setText("Work"); d.base_edit.setText("https://llm.example.com/v1/"); d.model.setCurrentText("big-model")
            d.show_page("Companion"); d.cur_style.setCurrentIndex(d.cur_style.findData("custom")); self.assertTrue(d.colors_box.isVisibleTo(d)); d.colors["cursor_fill"]="#34d399"
            saved={}; writes=[]
            f.load_provider=lambda: None; f.cursor=mock.Mock(); f.sync_menu=lambda: None; f.layout=lambda: None; f.bar=mock.Mock()
            with mock.patch("nebula.settings.save", side_effect=saved.update), mock.patch("nebula.settings.startup"), \
                 mock.patch("nebula.settings.set_key", side_effect=lambda k,pid="groq": writes.append((pid,k))):
                d.apply()
        self.assertEqual(writes,[("openai","sk-new")])   # unchanged keys aren't rewritten
        self.assertEqual(saved["provider"],"custom-1")
        by={p["id"]:p for p in saved["providers"]}
        self.assertEqual(by["openai"]["model"],"gpt-5"); self.assertEqual(by["custom-1"],dict(id="custom-1",preset="custom",name="Work",base="https://llm.example.com/v1",model="big-model",vision=""))
        self.assertEqual((saved["cursor_style"],saved["cursor_fill"]),("custom","#34d399"))
    def test_categories_and_finding_a_setting(self):
        f,d=self.make({}); self.addCleanup(d.close)
        names=[d.nav.item(i).text() for i in range(d.nav.count())]
        self.assertEqual(names,[n for n,_ in d.PAGES]); self.assertEqual(d.stack.count(),len(names)); self.assertEqual(d.page(),"Assistant")
        d.finder.setText("dictation")
        shown=[d.nav.item(i).text() for i in range(d.nav.count()) if not d.nav.item(i).isHidden()]
        self.assertEqual(shown,["Voice"]); self.assertEqual(d.page(),"Voice")
        d.finder.setText(""); self.assertTrue(all(not d.nav.item(i).isHidden() for i in range(d.nav.count())))
        from nebula.ui import Preferences
        with mock.patch("nebula.settings.get_key", return_value=""), mock.patch("nebula.voice.installed", return_value=False):
            e=Preferences(f,"Search bar")
        self.addCleanup(e.close); self.assertEqual(e.page(),"Search bar")
    def test_insecure_custom_server_is_refused(self):
        f,d=self.make({}); d.add_custom(); d.base_edit.setText("http://api.example.com/v1")
        with mock.patch("nebula.ui.warning") as w, mock.patch("nebula.settings.save") as save:
            d.apply()
        self.assertIn("https", w.call_args[0][1]); save.assert_not_called()
    def test_cursor_preview_uses_configured_size_and_can_reset(self):
        _, dialog = self.make({})
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.cursor_size.value(), 30)
        self.assertAlmostEqual(dialog.cur_preview.pixmap().deviceIndependentSize().height(), 30, delta=0.5)
        dialog.cursor_size.setValue(70)
        self.assertAlmostEqual(dialog.cur_preview.pixmap().deviceIndependentSize().height(), 70, delta=0.5)
        reset = next(button for button in dialog.findChildren(QPushButton)
                     if button.accessibleName() == "Restore default cursor size")
        reset.click()
        self.assertEqual(dialog.cursor_size.value(), 30)
        pixmap, _ = brand.render_cursor(30, 2.0, DEFAULT)
        self.assertEqual(pixmap.height(), 60)
        self.assertEqual(pixmap.deviceIndependentSize().height(), 30)


class SpeechProvider(unittest.TestCase):
    def test_voice_input_falls_back_to_a_provider_that_can_transcribe(self):
        from nebula.ui import Controller
        from nebula import providers
        class C: pass
        c=C(); c.cfg={"provider":"deepseek"}; c.profiles=providers.load([]); c.key="ds"
        c.profile=lambda: Controller.profile(c); c.api=lambda: Controller.api(c)
        with mock.patch("nebula.settings.get_key", side_effect=lambda pid="groq": {"openai":"sk"}.get(pid,"")):
            api=Controller.stt_api(c)
        self.assertEqual((api.profile.id,api.key),("openai","sk"))
        with mock.patch("nebula.settings.get_key", return_value=""): self.assertIsNone(Controller.stt_api(c))
        c.cfg["provider"]="groq"; c.key="gsk"; self.assertEqual(Controller.stt_api(c).profile.id,"groq")

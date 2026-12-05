import math, os, sys, threading
from PySide6.QtCore import Qt,QObject,Signal,QTimer,QPoint,QRect,QRectF,QPropertyAnimation,QEasingCurve,QBuffer,QIODevice,QAbstractNativeEventFilter
from PySide6.QtGui import QIcon,QCursor,QGuiApplication,QColor,QPainter,QPen
from PySide6.QtWidgets import QApplication,QWidget,QLabel,QLineEdit,QPushButton,QHBoxLayout,QVBoxLayout,QSystemTrayIcon,QMenu,QDialog,QFormLayout,QCheckBox,QSpinBox,QFileDialog,QComboBox,QPlainTextEdit,QMessageBox,QGraphicsOpacityEffect
from . import settings,windows
from .core import duration,screen_point,valid_search
from .agent import Agent
from .skins import read_skin,default_pixmap
from .glass import STYLE,GlassDialog,draw_glass,question,warning
from .core import logical_cover,search_mode
F=Qt.WindowType
TOOL=F.Tool|F.FramelessWindowHint|F.WindowStaysOnTopHint
PASSIVE=TOOL|F.WindowTransparentForInput|F.WindowDoesNotAcceptFocus
class Bridge(QObject):
    result=Signal(object,str,str)
    failed=Signal(str)
    discovered=Signal(object)

class Cursor(QWidget):
    def __init__(self,cfg):
        super().__init__(None,PASSIVE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.cfg=cfg; self.sprite=QLabel(self); self.sprite.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft)
        self.bubble=QLabel(None,PASSIVE)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.bubble.setTextFormat(Qt.TextFormat.PlainText); self.bubble.setWordWrap(True)
        self.bubble.setStyleSheet("QLabel {background:rgba(23,26,38,232);color:#f2f1fa;border:1px solid rgba(149,145,180,155);border-radius:17px;padding:14px;font-family:Segoe UI;font-size:13px;}")
        self.bubble.setFixedWidth(310)
        self.opacity=QGraphicsOpacityEffect(self.bubble); self.bubble.setGraphicsEffect(self.opacity)
        self.fade=QPropertyAnimation(self.opacity,b"opacity",self); self.fade.setDuration(180); self.fade.finished.connect(self.faded)
        self.motion=QPropertyAnimation(self,b"pos",self); self.motion.setEasingCurve(QEasingCurve.Type.InOutCubic); self.motion.finished.connect(self.arrived)
        self.typing=QTimer(self); self.typing.setInterval(18); self.typing.timeout.connect(self.type_next)
        self.hold=QTimer(self); self.hold.setSingleShot(True); self.hold.timeout.connect(self.dismiss)
        self.frame_timer=QTimer(self); self.frame_timer.setSingleShot(True); self.frame_timer.timeout.connect(self.next_frame)
        self.callback=None; self.after=None; self.out=False; self.frames=[]; self.index=0
        self.reload()
    def reload(self):
        self.frame_timer.stop(); self.frames=read_skin(self.cfg["cursor_path"],self.cfg["size"]); self.index=0
        self.resize(self.cfg["size"],self.cfg["size"]); self.sprite.resize(self.size()); self.next_frame()
    def next_frame(self):
        pm,delay=self.frames[self.index]; self.sprite.setPixmap(pm); self.index=(self.index+1)%len(self.frames)
        if len(self.frames)>1: self.frame_timer.start(delay)
    def go(self,point,callback):
        self.motion.stop(); self.callback=callback
        if point is None: self.arrived(); return
        end=QPoint(*point); start=self.pos()
        self.motion.setStartValue(start); self.motion.setEndValue(end); self.motion.setDuration(duration(math.hypot(end.x()-start.x(),end.y()-start.y()),self.cfg["speed"])); self.motion.start()
    def arrived(self):
        cb,self.callback=self.callback,None
        if cb: cb()
    def place_bubble(self):
        s=QGuiApplication.screenAt(self.pos()) or QGuiApplication.primaryScreen(); g=s.availableGeometry()
        x=max(g.left(),min(self.x()+8,g.right()-self.bubble.width()+1))
        y=self.y()+self.height()+8
        if y+self.bubble.height()>g.bottom(): y=self.y()-self.bubble.height()-8
        self.bubble.move(x,max(g.top(),y))
    def moveEvent(self,event):
        super().moveEvent(event)
        if hasattr(self,"bubble") and self.bubble.isVisible(): self.place_bubble()
    def message(self,text,after=None,persistent=False):
        self.typing.stop(); self.hold.stop(); self.fade.stop()
        self.after=after; self.out=False; self.full=text; self.shown=0; self.persistent=persistent
        self.bubble.setText(text); self.bubble.setFixedHeight(max(55,min(490,self.bubble.heightForWidth(310)+10)))
        self.bubble.setText(""); self.place_bubble(); self.opacity.setOpacity(0); self.bubble.show()
        self.fade.setStartValue(0.); self.fade.setEndValue(1.); self.fade.start(); self.typing.start()
    def type_next(self):
        self.shown=min(len(self.full),self.shown+max(1,math.ceil(len(self.full)/200)))
        self.bubble.setText(self.full[:self.shown])
        if self.shown>=len(self.full):
            self.typing.stop()
            if not self.persistent: self.hold.start(3000)
    def dismiss(self):
        self.typing.stop(); self.hold.stop(); self.fade.stop(); self.out=True
        self.fade.setStartValue(self.opacity.opacity()); self.fade.setEndValue(0.); self.fade.start()
    def faded(self):
        if self.out:
            self.bubble.hide(); self.out=False; cb,self.after=self.after,None
            if cb: cb()
    def clear(self):
        self.motion.stop(); self.typing.stop(); self.hold.stop(); self.fade.stop()
        self.callback=None; self.after=None; self.out=False; self.bubble.hide()

class SearchBar(QWidget):
    sent=Signal(str)
    def __init__(self,cfg):
        super().__init__(None,TOOL)
        self.cfg=cfg; self.search=None; self.search_bar=None; self.drag=None; self.drag_moved=False; self.compact=False; self.anchored=False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet("QLineEdit {background:transparent;border:0;color:#f6f3ff;font-size:13px;padding:2px;} QPushButton {background:transparent;border:0;color:#c4b5fd;font-size:17px;padding:0;} QPushButton:hover {color:white;} QLabel {color:#c4b5fd;font-size:17px;}")
        row=QHBoxLayout(self); row.setContentsMargins(9,2,8,2); row.setSpacing(4)
        self.glyph=QLabel("✦"); self.glyph.setAlignment(Qt.AlignmentFlag.AlignCenter); self.glyph.setToolTip("Ask Nebula · drag only in manual placement"); self.glyph.setCursor(Qt.CursorShape.PointingHandCursor); row.addWidget(self.glyph)
        self.glyph.mousePressEvent=self.drag_start; self.glyph.mouseMoveEvent=self.drag_move; self.glyph.mouseReleaseEvent=self.drag_end
        self.entry=QLineEdit(); self.entry.setMaxLength(8000); self.entry.setPlaceholderText("Ask Nebula…"); self.entry.returnPressed.connect(self.submit); row.addWidget(self.entry,1)
        self.send=QPushButton("↗"); self.send.setAccessibleName("Send to Nebula"); self.send.setFixedWidth(25); self.send.clicked.connect(self.submit); row.addWidget(self.send)
        self.entry.setAccessibleName("Ask Nebula"); self.entry.setClearButtonEnabled(True)
        self.popup=GlassDialog("Ask Nebula","Your AI cursor is listening."); self.popup.setMinimumWidth(365)
        self.popup_entry=QLineEdit(); self.popup_entry.setPlaceholderText("Ask Nebula…"); self.popup_entry.setMaxLength(8000); self.popup_entry.returnPressed.connect(self.submit_popup); self.popup.body.addWidget(self.popup_entry)
        go=QPushButton("Send"); go.setObjectName("primary"); go.clicked.connect(self.submit_popup); self.popup.body.addWidget(go); self.popup_send=go
        self.resize(cfg["width"],40)
    def paintEvent(self,event):
        # The covered native Search must not show through or receive clicks.
        # Keep ALL pixels non-transparent, including the visual rounded corners.
        p=QPainter(self)
        p.fillRect(self.rect(),QColor(17,19,28,255 if self.anchored else 12))
        draw_glass(p,self.rect(),min(16,self.height()/2),opaque=self.anchored)
        if self.entry.hasFocus() and not self.compact:
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor("#b4a6f7"),1))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),min(15,self.height()/2),min(15,self.height()/2))
        p.end()
    def mousePressEvent(self,event):
        self.focus_input(); event.accept()
    def focus_input(self):
        self.show(); self.raise_()
        if self.compact:
            self.popup.adjustSize()
            g=(QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()).availableGeometry()
            x=max(g.left(),min(self.x(),g.right()-self.popup.width()+1))
            y=max(g.top(),min(self.y()-self.popup.height()-8,g.bottom()-self.popup.height()+1))
            self.popup.move(x,y); self.popup.show(); self.popup.raise_(); self.popup.activateWindow()
            self.popup_entry.setFocus(Qt.FocusReason.MouseFocusReason)
        else:
            self.activateWindow(); self.entry.setFocus(Qt.FocusReason.MouseFocusReason)
        self.update()
    def submit_popup(self):
        t=self.popup_entry.text().strip()
        if t and self.popup_entry.isEnabled():
            self.popup_entry.clear(); self.popup.hide(); self.sent.emit(t)
    def set_compact(self,value):
        if self.compact==value: return
        self.compact=value
        self.entry.setVisible(not value); self.send.setVisible(not value)
        self.layout().setContentsMargins(2,1,2,1) if value else self.layout().setContentsMargins(10,2,8,2)
        self.glyph.setToolTip("Ask Nebula" if value else "Ask Nebula · drag only in manual placement")
        self.update()
    def submit(self):
        t=self.entry.text().strip()
        if t and self.entry.isEnabled(): self.entry.clear(); self.sent.emit(t)
    def busy(self,yes):
        self.entry.setEnabled(not yes); self.send.setEnabled(not yes); self.entry.setPlaceholderText("Thinking…" if yes else "Ask Nebula…")
        self.popup_entry.setEnabled(not yes); self.popup_send.setEnabled(not yes); self.popup_entry.setPlaceholderText("Thinking…" if yes else "Ask Nebula…")
    def drag_start(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.cfg["mode"]=="manual":
            self.drag=e.globalPosition().toPoint()-self.pos(); self.drag_moved=False
        e.accept()
    def drag_move(self,e):
        if self.drag is not None:
            dest=e.globalPosition().toPoint()-self.drag
            if self.drag_moved or (dest-self.pos()).manhattanLength()>6:
                self.drag_moved=True; self.move(dest)
        e.accept()
    def drag_end(self,e):
        moved=self.drag is not None and self.drag_moved
        self.drag=None
        if moved:
            g=QGuiApplication.primaryScreen().geometry()
            self.cfg.update(offset=self.x()-g.x()); settings.save(self.cfg); self.reposition()
        else: self.focus_input()
        e.accept()
    def reposition(self):
        if self.drag is not None: return
        screen=QGuiApplication.primaryScreen()
        if not screen: return
        g=screen.geometry(); avail=screen.availableGeometry(); dpr=screen.devicePixelRatio()
        rect=windows.taskbar(); mode=self.cfg["mode"]
        def local(r):
            return QRect(*logical_cover(r,(g.x(),g.y()),dpr))
        bar=local(rect) if rect else None
        if bar and ((bar.width()>bar.height() and bar.height()<8) or (bar.height()>bar.width() and bar.width()<8)):
            self.hide(); return
        if mode=="auto" and self.search_bar==rect and valid_search(self.search,rect):
            sr=local(self.search)
            self.anchored=True; self.set_compact(search_mode(sr.width())=="compact")
            if self.geometry()!=sr: self.setGeometry(sr)
            if not self.isVisible(): self.show()
            windows.keep_above(int(self.winId()))
            return
        self.anchored=False; self.set_compact(False)
        w=min(self.cfg["width"],avail.width()); h=40
        x=g.x()+(self.cfg["offset"] if self.cfg["offset"] is not None else (g.width()-w)//2)
        x=max(g.left(),min(x,g.right()-w+1))
        y=avail.bottom()-h-6
        if bar and bar.width()>bar.height():
            top=bar.center().y()<g.center().y()
            if mode=="manual" and bar.height()>=28: y=bar.y()+(bar.height()-h)//2
            elif top: y=avail.top()+6
        elif bar and bar.height()>bar.width():
            x=avail.left()+6 if bar.center().x()<g.center().x() else avail.right()-w-5
        r=QRect(x,y,w,h)
        if self.geometry()!=r: self.setGeometry(r)
        if not self.isVisible(): self.show()
        self.update()

class Hotkey(QAbstractNativeEventFilter):
    def __init__(self,callback): super().__init__(); self.callback=callback
    def nativeEventFilter(self,eventType,message):
        if sys.platform=="win32":
            from ctypes import wintypes
            m=wintypes.MSG.from_address(int(message))
            if m.message==0x0312 and m.wParam==0x4E42:
                QTimer.singleShot(0,self.callback); return True,0
        return False,0

class Preferences(GlassDialog):
    def __init__(self,app):
        super().__init__("Settings","Your desktop, with a little more intelligence.")
        self.app=app; c=app.cfg; self.setMinimumWidth(530)
        root=self.body
        form=QFormLayout(); form.setVerticalSpacing(10); form.setHorizontalSpacing(16); root.addLayout(form)
        self.key=QLineEdit(app.key); self.key.setEchoMode(QLineEdit.EchoMode.Password); self.key.setPlaceholderText("gsk_…"); form.addRow("Groq API key",self.key)
        link=QLabel('<a style="color:#c4b5fd" href="https://console.groq.com/keys">Get a free-plan API key ↗</a>'); link.setOpenExternalLinks(True); form.addRow("",link)
        self.screen=QCheckBox("Share a screenshot on each submitted prompt"); self.screen.setChecked(c["screen"]); form.addRow("Screen vision",self.screen)
        self.ocr=QCheckBox("Local text detection (OCR)"); self.ocr.setChecked(c["ocr"]); form.addRow("",self.ocr)
        note=QLabel("With vision enabled, the current monitor and detected text are sent to Groq. No continuous recording."); note.setWordWrap(True); form.addRow("",note)
        self.skin=QLineEdit(c["cursor_path"]); self.skin.setReadOnly(True)
        pick=QPushButton("Browse"); pick.clicked.connect(self.pick); reset=QPushButton("Reset"); reset.clicked.connect(self.skin.clear)
        r=QHBoxLayout(); r.addWidget(self.skin,1); r.addWidget(pick); r.addWidget(reset); form.addRow("Cursor image",r)
        self.size=QSpinBox(); self.size.setRange(20,100); self.size.setValue(c["size"]); form.addRow("Cursor size",self.size)
        self.speed=QSpinBox(); self.speed.setRange(150,2500); self.speed.setValue(c["speed"]); form.addRow("Speed (px/s)",self.speed)
        self.width=QSpinBox(); self.width.setRange(150,500); self.width.setValue(c["width"]); form.addRow("Bar width",self.width)
        self.mode=QComboBox(); self.mode.addItems(["Auto · native Search bounds","Manual · drag to taskbar","Floating · above taskbar"]); self.mode.setCurrentIndex(["auto","manual","floating"].index(c["mode"])); form.addRow("Placement",self.mode)
        self.start=QCheckBox("Launch with Windows"); self.start.setChecked(c["startup"]); form.addRow("",self.start)
        hint=QLabel("Win → type still finds apps. Ctrl+Alt+Space focuses Nebula. If automatic placement fails, hide Search in Windows taskbar settings and choose manual or floating placement."); hint.setWordWrap(True); root.addWidget(hint)
        buttons=QHBoxLayout(); root.addLayout(buttons); buttons.addStretch()
        cancel=QPushButton("Cancel"); cancel.clicked.connect(self.reject); buttons.addWidget(cancel)
        save=QPushButton("Save changes"); save.setObjectName("primary"); save.clicked.connect(self.apply); buttons.addWidget(save)
    def pick(self):
        p,_=QFileDialog.getOpenFileName(self,"Choose cursor","","Cursor graphics (*.png *.jpg *.jpeg *.webp *.gif *.ico *.cur *.ani *.bmp);;All files (*)",options=QFileDialog.Option.DontUseNativeDialog)
        if p: self.skin.setText(p)
    def apply(self):
        c=self.app.cfg.copy()
        try:
            read_skin(self.skin.text(),self.size.value())
            c.update(screen=self.screen.isChecked(),ocr=self.ocr.isChecked(),cursor_path=self.skin.text(),size=self.size.value(),speed=self.speed.value(),width=self.width.value(),mode=["auto","manual","floating"][self.mode.currentIndex()],startup=self.start.isChecked())
            settings.set_key(self.key.text().strip()); settings.startup(c["startup"]); settings.save(c)
        except Exception as e: warning("Settings not saved",str(e)); return
        self.app.cfg.update(c); self.app.key=self.key.text().strip(); self.app.cursor.reload(); self.app.layout(); self.accept()

class Controller(QObject):
    def __init__(self,qt):
        super().__init__(); self.qt=qt; self.cfg=settings.load(); self.key=settings.get_key(); self.agent=Agent(); self.bridge=Bridge()
        self.busy=False; self.hidden=False; self.capturing=False; self.discover_busy=False; self.dialog=None; self.reply_dialog=None; self.steps=[]; self.history=[]; self.last_reply=""; self.last_code=""; self.capture_rect=None
        try: self.cursor=Cursor(self.cfg)
        except Exception: self.cfg["cursor_path"]=""; self.cursor=Cursor(self.cfg)
        self.bar=SearchBar(self.cfg); self.bar.sent.connect(self.submit)
        g=qt.primaryScreen().availableGeometry(); self.cursor.move(g.right()-110,g.bottom()-140); self.cursor.show(); self.bar.reposition()
        self.tray=QSystemTrayIcon(QIcon(default_pixmap(48)),self); self.tray.setToolTip("Nebula Desk")
        self.menu=QMenu(); self.menu.setWindowFlag(F.FramelessWindowHint,True); self.menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.menu.setStyleSheet(STYLE)
        self.menu.addAction("Ask Nebula",self.focus_input); self.menu.addAction("Settings",self.open_settings)
        self.vision=self.menu.addAction("Screen vision"); self.vision.setCheckable(True); self.vision.setChecked(self.cfg["screen"]); self.vision.triggered.connect(self.toggle_vision)
        self.menu.addAction("Last reply / code",self.show_code); self.menu.addAction("Demo cursor",self.demo)
        self.menu.addAction("Show / hide overlays",self.toggle)
        self.menu.addAction("Configure Windows taskbar…",lambda:os.startfile("ms-settings:taskbar"))
        self.placement=self.menu.addAction("Placement: detecting Search…"); self.placement.setEnabled(False)
        self.fallback_notified=False
        self.menu.addSeparator(); self.menu.addAction("Quit",self.quit); self.tray.setContextMenu(self.menu); self.tray.activated.connect(self.activated); self.tray.show()
        self.bridge.result.connect(self.receive); self.bridge.failed.connect(self.error); self.bridge.discovered.connect(self.found)
        self.timer=QTimer(self); self.timer.timeout.connect(self.layout); self.timer.start(200)
        self.discovery=QTimer(self); self.discovery.timeout.connect(self.discover); self.discovery.start(1800); self.discover()
        self.hotkey=Hotkey(self.focus_input); qt.installNativeEventFilter(self.hotkey); self.hotkey_ok=windows.register(self.bar.winId())
        if not self.key: QTimer.singleShot(400,lambda:self.tray.showMessage("Welcome to Nebula Desk","Open Settings from the tray to enter your Groq API key."))
    def activated(self,reason):
        if reason==QSystemTrayIcon.ActivationReason.Trigger: self.focus_input()
    def layout(self):
        if self.hidden or self.capturing: return
        # Never compete with Start/Search when the user presses Windows.
        if windows.shell_search_active(): self.bar.hide(); self.bar.popup.hide(); return
        self.bar.reposition()
        if hasattr(self,"placement"):
            self.placement.setText("Placement: native Search replaced" if self.bar.anchored else "Placement: "+("manual" if self.cfg["mode"]=="manual" else "floating"))
    def discover(self):
        if self.discover_busy: return
        self.discover_busy=True
        def work():
            try:
                before=windows.taskbar(); result=windows.search_rect(); after=windows.taskbar()
                self.bridge.discovered.emit((result if before==after else None,after))
            except Exception: self.bridge.discovered.emit((None,None))
        threading.Thread(target=work,daemon=True).start()
    def found(self,r):
        self.discover_busy=False; self.bar.search,self.bar.search_bar=r; self.layout()
        if self.cfg["mode"]=="auto" and not self.bar.search and not self.fallback_notified:
            self.fallback_notified=True
            self.tray.showMessage("Nebula Desk","Native Search not detected. Use Windows taskbar settings to hide Search, then choose Manual placement in Nebula.")
    def focus_input(self):
        if self.capturing: return
        self.hidden=False; self.cursor.show(); self.bar.reposition(); self.bar.focus_input()
    def open_settings(self):
        if self.busy: return
        if self.dialog: self.dialog.raise_(); self.dialog.activateWindow(); return
        self.dialog=Preferences(self); self.dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); self.dialog.finished.connect(self.prefs_closed); self.dialog.show(); self.dialog.raise_(); self.dialog.activateWindow()
    def prefs_closed(self,_):
        self.dialog=None; self.vision.setChecked(self.cfg["screen"])
    def toggle_vision(self,yes):
        if self.busy: self.vision.setChecked(self.cfg["screen"]); return
        if yes:
            yes=question("Enable screen vision?","Submitted prompts will send the current monitor image and detected text to Groq.")
        self.cfg["screen"]=yes; self.vision.setChecked(yes); settings.save(self.cfg)
    def toggle(self):
        if self.busy: return
        self.hidden=not self.hidden
        if self.hidden: self.cursor.clear(); self.cursor.hide(); self.bar.hide(); self.bar.popup.hide()
        else: self.cursor.show(); self.layout()
    def submit(self,prompt):
        if self.busy: return
        if not self.key: self.bar.entry.setText(prompt); self.bar.popup_entry.setText(prompt); self.open_settings(); return
        self.busy=True; self.bar.busy(True); self.cursor.clear(); self.capture_rect=None
        if self.cfg["screen"]:
            self.capturing=True; self.capture_screen=QGuiApplication.screenAt(QCursor.pos()) or self.qt.primaryScreen(); self.cursor.hide()
            QTimer.singleShot(180,lambda:self.capture(prompt))
        else: self.request(prompt,None)
    def capture(self,prompt):
        try:
            s=self.capture_screen; g=s.geometry(); self.capture_rect=(g.x(),g.y(),g.width(),g.height())
            pix=s.grabWindow(0)
            if pix.isNull(): raise RuntimeError("Screen capture unavailable")
            buf=QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if not pix.save(buf,"PNG"): raise RuntimeError("Screenshot encoding failed")
            raw=bytes(buf.data()); buf.close()
        except Exception as e:
            self.capturing=False; self.cursor.show(); self.layout(); self.error(str(e)); return
        self.capturing=False; self.cursor.show(); self.layout(); self.request(prompt,raw)
    def request(self,prompt,raw):
        self.pending=prompt; self.cursor.message("Analyzing your screen…" if raw else "Thinking…",persistent=True)
        key=self.key; hist=tuple(self.history); ocr=self.cfg["ocr"]
        def work():
            try:
                plan,model,note=self.agent.ask(key,prompt,raw,hist,ocr); self.bridge.result.emit(plan,model,note)
            except Exception as e: self.bridge.failed.emit(str(e)[:400])
        threading.Thread(target=work,daemon=True).start()
    def receive(self,plan,model,note):
        self.cursor.clear(); self.last_reply="\n\n".join(s.text for s in plan.steps); self.last_code=plan.code; self.steps=list(plan.steps)
        self.history=(self.history+[dict(user=self.pending,assistant=self.last_reply[:1200])])[-4:]
        self.tray.setToolTip("Nebula Desk · "+model)
        if note: self.tray.showMessage("Nebula Desk",note)
        if self.last_code: self.tray.showMessage("Code ready","Open Last reply / code in the tray to review and copy.")
        self.play()
    def play(self):
        if not self.steps: self.finish(); return
        s=self.steps.pop(0); point=screen_point(s.point,self.capture_rect) if s.point and self.capture_rect else None
        self.cursor.go(point,lambda:self.cursor.message(s.text,self.play))
    def finish(self): self.busy=False; self.bar.busy(False)
    def error(self,msg): self.cursor.clear(); self.cursor.show(); self.cursor.message(msg); self.finish()
    def demo(self):
        if self.busy: return
        self.busy=True; self.hidden=False; self.bar.busy(True); self.cursor.clear(); self.cursor.show(); self.layout()
        g=self.qt.primaryScreen().availableGeometry()
        self.cursor.go((g.center().x(),g.center().y()),lambda:self.cursor.message("Hi! I'm Nebula. Your real mouse stays yours.",lambda:self.cursor.go((g.right()-140,g.bottom()-140),lambda:self.cursor.message("I can point, explain and write code.",self.finish))))
    def show_code(self):
        if self.reply_dialog: self.reply_dialog.raise_(); self.reply_dialog.activateWindow(); return
        d=GlassDialog("Last reply","Review and copy the response or generated code."); self.reply_dialog=d; d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); d.resize(650,460)
        layout=d.body; edit=QPlainTextEdit(); edit.setReadOnly(True); edit.setPlainText((self.last_reply or "No reply yet.")+("\n\n"+self.last_code if self.last_code else "")); layout.addWidget(edit)
        copy=QPushButton("Copy code" if self.last_code else "Copy reply"); copy.setObjectName("primary"); copy.clicked.connect(lambda:self.qt.clipboard().setText(self.last_code or self.last_reply)); layout.addWidget(copy)
        d.finished.connect(self.reply_closed); d.show()
    def reply_closed(self,_): self.reply_dialog=None
    def quit(self):
        self.timer.stop(); self.discovery.stop()
        if self.hotkey_ok: windows.unregister(self.bar.winId())
        self.cursor.clear(); self.cursor.bubble.close(); self.cursor.close(); self.bar.popup.close(); self.bar.close(); self.tray.hide(); self.qt.quit()

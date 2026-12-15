import datetime, math, os, random, sys, threading, time
from pathlib import Path
from urllib.parse import quote_plus
from PySide6.QtCore import (Qt, QObject, Signal, QTimer, QPoint, QPointF, QRect, QRectF, QPropertyAnimation,
                            QEasingCurve, QElapsedTimer, QBuffer, QIODevice, QAbstractNativeEventFilter, QEvent, QUrl, QFileInfo, QSize)
from PySide6.QtGui import (QCursor, QGuiApplication, QColor, QPainter, QPen, QRegion, QFont, QFontMetrics,
                           QDesktopServices, QFontDatabase, QPainterPath, QLinearGradient, QRadialGradient,
                           QTextLayout, QTextOption)
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QLineEdit, QPushButton, QHBoxLayout, QVBoxLayout,
                               QSystemTrayIcon, QMenu, QFileDialog, QComboBox, QPlainTextEdit, QSpinBox,
                               QFileIconProvider, QScrollArea, QFrame, QAbstractButton, QListWidget, QListWidgetItem,
                               QStackedWidget)
from . import settings, windows, brand, updater, skills, voice, providers, groq, __version__
from .tools import Toolbox
from .core import (duration, screen_point, physical_point, valid_search, logical_cover, search_mode, shift_rect,
                   visible_fraction, intersect, search_results, classify, parse_keys, wants_action, Result,
                   POINTER_ACTIONS, pill_height, logical_point, speakable, smalltalk_reply, request_policy, Plan, Step, ease_in_out, ease_out_back, ease_in, arc_control, bezier, fmt_wait,
                   wants_guide, agent_request, memory_command, parse_reminder, routine_request, describe_schedule, fmt_when, clean_dictation, low_usage,
                   follow_target, app_intents)
from .agent import Agent, RateLimited
from .selfknow import self_command, about_self, about_reply, describe as describe_change
from .agents import Agents
from .reminders import REMINDERS, ROUTINES
from .memory import STORE as MEMORY, load_history, save_history, clear_history
from . import integrations
from .sketch import Sketchbook
from .hub import Hub
from .groq import usage, retry_scope, RequestCancelled
from .skins import read_skin
from .pet import Companion
from .pet_ui import PetHome, paint_pet, paint_status
from .glass import (STYLE, GlassDialog, draw_panel, draw_shadow, question, warning, Toggle, card, setting_row,
                    divider, buttons, ACCENT, MUTED, SUBTLE, TEXT, SHADOW)
F = Qt.WindowType
TOOL = F.Tool | F.FramelessWindowHint | F.WindowStaysOnTopHint
PASSIVE = TOOL | F.WindowTransparentForInput | F.WindowDoesNotAcceptFocus
AA = QPainter.RenderHint.Antialiasing


class Bridge(QObject):
    result = Signal(object, str, str)
    failed = Signal(str)
    discovered = Signal(object)
    apps = Signal(object)
    acted = Signal(str)
    limited = Signal(object)
    update_found = Signal(object)
    update_progress = Signal(int)
    update_ready = Signal(str)
    progress = Signal(str)
    voice_level = Signal(float)
    voice_state = Signal(str)
    voice_text = Signal(str)
    voice_failed = Signal(str)
    voice_dl_progress = Signal(int)
    voice_dl_done = Signal(str)
    models_loaded = Signal(str, object)
    round_event = Signal(object)
    agent_event = Signal(str, str)
    dictated = Signal(str, str)
    notice = Signal(str, str)


def overlay(w):
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


# ================================================================ cursor ===

class Bubble(QWidget):
    """Clickable speech card; the pet cursor itself remains click-through."""
    W = 300
    def __init__(self):
        super().__init__(None, TOOL | F.WindowDoesNotAcceptFocus); overlay(self)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to copy message")
        self.setAccessibleName("Nebula message — click to copy")
        self.text = ""; self.shown = ""; self.badge = ""; self.step = ""
        self.copied = False; self.copy_pressed = False
        self.copy_timer = QTimer(self); self.copy_timer.setSingleShot(True); self.copy_timer.timeout.connect(self.reset_copy)
        self.font_body = QFont(QApplication.font()); self.font_body.setPixelSize(13)
        self.font_head = QFont(QApplication.font()); self.font_head.setPixelSize(11); self.font_head.setWeight(QFont.Weight.DemiBold)
        self.wrap = QTextOption()
        self.wrap.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.fitted_size = None

    def body_layout(self, text, width):
        # QTextLayout handles soft wrapping; line separators preserve explicit breaks.
        layout = QTextLayout(text.replace("\r\n", "\n").replace("\n", "\u2028"), self.font_body)
        layout.setTextOption(self.wrap)
        layout.beginLayout()
        y = 0.0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(max(1, width))
            line.setPosition(QPointF(0, y))
            y += line.height()
        layout.endLayout()
        return layout

    def layout_for(self, text):
        self.text = text; self.copy_pressed = False; self.reset_copy()
        self.fitted_size = None
        self.fit_to()

    def reset_copy(self):
        self.copy_timer.stop(); self.copied = False; self.update()

    def panel_rect(self):
        return QRectF(self.rect()).adjusted(SHADOW, SHADOW - 4, -SHADOW, -SHADOW - 4)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.panel_rect().contains(event.position()):
            self.copy_pressed = True; event.accept()
        else: super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed = self.copy_pressed; self.copy_pressed = False
        if pressed and event.button() == Qt.MouseButton.LeftButton and self.panel_rect().contains(event.position()) and self.text:
            # Use the full message, not the partially animated visible text.
            QApplication.clipboard().setText(self.text)
            self.copied = True; self.copy_timer.start(1400); self.update(); event.accept()
        else: super().mouseReleaseEvent(event)

    def hideEvent(self, event):
        self.copy_pressed = False; self.reset_copy(); super().hideEvent(event)

    def fit_to(self, area=None):
        max_width = min(self.W, area.width() - 2 * SHADOW) if area else self.W
        max_height = min(420, area.height() - 2 * SHADOW) if area else 420
        if self.fitted_size == (max_width, max_height):
            return
        self.fitted_size = (max_width, max_height)

        head = QFontMetrics(self.font_head)
        header_width = 58 + head.horizontalAdvance("Nebula") + head.horizontalAdvance("Copied")
        header_width += sum(head.horizontalAdvance(txt) + 20 for txt in (self.step, self.badge) if txt)
        text_width = self.W if "\n" in self.text else QFontMetrics(self.font_body).horizontalAdvance(self.text) + 30
        width = max(1, min(max_width, max(150, header_width, text_width)))
        height = math.ceil(self.body_layout(self.text, width - 28).boundingRect().height()) + 46
        self.resize(width + 2 * SHADOW, max(1, min(height, max_height)) + 2 * SHADOW)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA)
        r = self.panel_rect()
        draw_panel(p, r, 12)
        # accent edge
        g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor(brand.CYAN))
        p.setPen(QPen(g, 2)); p.drawLine(QPointF(r.left() + 12, r.top() + 1), QPointF(r.right() - 12, r.top() + 1))
        brand.mark(p, QRectF(r.left() + 12, r.top() + 10, 11, 11))
        p.setFont(self.font_head); p.setPen(QColor(brand.LILAC))
        p.drawText(QRectF(r.left() + 28, r.top() + 7, 120, 17), Qt.AlignmentFlag.AlignVCenter, "Nebula")
        fm = QFontMetrics(self.font_head)
        left = r.left() + 36 + fm.horizontalAdvance("Nebula")
        right = r.right() - 12
        # Reserve room for a compact copy affordance and inline confirmation.
        copy_label = "Copied" if self.copied else ""
        if copy_label:
            w = fm.horizontalAdvance(copy_label) + 8
            p.setPen(QColor("#86efac"))
            p.drawText(QRectF(right-w,r.top()+7,w,17),Qt.AlignmentFlag.AlignCenter,copy_label)
            right -= w+5
        else:
            p.setPen(QPen(QColor(MUTED),1.1)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(right-10,r.top()+10,8,9),1.5,1.5)
            p.drawRoundedRect(QRectF(right-7,r.top()+13,8,9),1.5,1.5)
            right -= 18
        for txt, col in ((self.step, MUTED), (self.badge, brand.CYAN)):
            if not txt or right - left <= 14: continue
            txt = fm.elidedText(txt, Qt.TextElideMode.ElideRight, int(right - left - 14))
            if not txt: continue
            w = fm.horizontalAdvance(txt) + 14
            box = QRectF(right - w, r.top() + 8, w, 16)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 18)); p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(col)); p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt); right -= w + 6
        body = r.adjusted(14, 30, -14, -10)
        p.setPen(QColor(TEXT))
        p.setClipRect(body)
        self.body_layout(self.shown, body.width()).draw(p, body.topLeft())
        p.end()


class Cursor(QWidget):
    """Nebula's own animated pointer. It lives in the search bar: it pops out
    for a task, flies on curved paths with a comet trail, and spirals back
    into the bar when done. It never needs the user's real mouse."""
    SIZE = 300
    def __init__(self, cfg):
        super().__init__(None, PASSIVE); overlay(self)
        self.cfg = cfg; self.frames = []; self.index = 0; self.pointer = None; self.dpr = 0
        self.state = "idle"; self.phase = 0.0; self.ripple = None; self.tag = False
        self.pet_mood = ""; self.pet_palette = None
        self.bubble = Bubble()
        self.fade = QPropertyAnimation(self.bubble, b"windowOpacity", self); self.fade.setDuration(160); self.fade.finished.connect(self.faded)
        self.typing = QTimer(self); self.typing.setInterval(16); self.typing.timeout.connect(self.type_next)
        self.hold = QTimer(self); self.hold.setSingleShot(True); self.hold.timeout.connect(self.hold_done)
        self.say = None; self.saying = None   # set by the controller when Nebula talks back
        self.frame_timer = QTimer(self); self.frame_timer.setSingleShot(True); self.frame_timer.timeout.connect(self.next_frame)
        self.anim = QTimer(self); self.anim.setTimerType(Qt.TimerType.PreciseTimer); self.anim.setInterval(16); self.anim.timeout.connect(self.tick)
        self.clock = QElapsedTimer(); self.clock.start(); self.last = 0.0
        self.after = None; self.out = False; self.persistent = False; self.full = ""; self.count = 0
        # motion state (global, logical coordinates)
        self.tipf = QPointF(0, 0); self.flight = None; self.scale = 1.0; self.grow = None; self.spin = 0.0
        self.tilt = 0.0; self.stretch = 1.0; self.land = None; self.trail = []; self.sparks = []; self.home = False
        self.level = 0.0; self.levels = [0.0] * 5   # microphone level while listening
        self.follow = None                          # callable -> QPointF: tag along next to the mouse
        self.resize(self.SIZE, self.SIZE); self.hot = QPoint(self.SIZE // 2, self.SIZE // 2)
        self.reload()

    # ---------------------------------------------------------- basics ---
    def reload(self, frames=None):
        self.frame_timer.stop()
        if frames is None:
            try:
                frames = read_skin(self.cfg["cursor_path"], self.cfg["size"])
            except Exception:
                # A saved image may have been moved or become unreadable.
                frames = []
        self.frames = frames
        self.index = 0
        self.length = max(12, round(self.cfg["size"] * .66))
        self.pointer = None
        _, _, self.accents = brand.cursor_colors(self.cfg)
        self.schedule_frame()
        self.wake()
        self.update()
    def now(self): return self.clock.elapsed() / 1000.0
    def tip(self): return self.tipf.toPoint()
    def place(self, point):
        self.tipf = QPointF(*point) if not isinstance(point, (QPoint, QPointF)) else QPointF(point)
        self.move(self.tipf.toPoint() - self.hot)
    def render(self):
        dpr = self.devicePixelRatioF() or 1.0
        if self.pointer is None or dpr != self.dpr:
            self.dpr = dpr
            self.pointer = brand.render_cursor(self.cfg["size"], dpr, self.cfg)

    def schedule_frame(self):
        if self.isVisible() and len(self.frames) > 1 and not self.cfg.get("reduce_motion"):
            self.frame_timer.start(self.frames[self.index][1])

    def next_frame(self):
        if len(self.frames) > 1 and self.isVisible() and not self.cfg.get("reduce_motion"):
            self.index = (self.index + 1) % len(self.frames)
            self.update()
            self.schedule_frame()

    def set_state(self, state):
        self.state = state; self.tag = state in ("thinking", "acting")
        if state != "listening": self.level = 0.0; self.levels = [0.0] * 5
        self.wake(); self.update()
    def listen(self, level):
        """Feed the microphone level (0..1) to the listening waveform."""
        self.level = max(0.0, min(1.0, float(level))); self.wake()
        if self.cfg.get("reduce_motion"): self.levels = [self.level] * 5; self.update()
    def set_follow(self, target):
        """target: callable returning where to sit (QPointF), or None to stop following."""
        self.follow = target
        if target: self.anim.setInterval(16); self.wake()
    def wake(self):
        if self.isVisible() and not self.anim.isActive() and not self.cfg.get("reduce_motion"):
            self.last = self.now()
            self.anim.start()
    def showEvent(self, event):
        super().showEvent(event)
        self.schedule_frame()
        self.wake()
    def hideEvent(self, event):
        super().hideEvent(event)
        self.anim.stop()
        self.frame_timer.stop()

    # ------------------------------------------------------ animations ---
    def reset_motion(self):
        self.anim.stop()
        self.flight = self.grow = self.ripple = self.land = None
        self.trail.clear(); self.sparks.clear()
        self.tilt = self.spin = 0.0; self.stretch = 1.0

    def burst(self, at, n=14, speed=260, colors=(brand.LILAC, brand.CYAN, brand.PINK, "#ffffff")):
        for i in range(n):
            a = random.uniform(0, math.tau); v = random.uniform(.35, 1) * speed
            self.sparks.append([at.x(), at.y(), math.cos(a) * v, math.sin(a) * v, random.uniform(.45, .8), 0.0,
                                random.choice(colors), random.uniform(1.6, 3.4)])
        self.wake()
    def pulse(self):
        """Click feedback: ripple + sparkle burst + press squash."""
        if self.cfg.get("reduce_motion"):
            return
        self.ripple = 0.0; self.land = (self.now(), .22); self.burst(self.tipf, 10, 180); self.wake()
    def spawn(self, at, then=None):
        """Pop out of the search bar with an overshoot."""
        reduced = self.cfg.get("reduce_motion")
        if reduced:
            self.reset_motion()
        else:
            self.flight = None; self.trail.clear()
        self.home = False
        self.spin = 0.0 if reduced else -160.0
        self.scale = 1.0 if reduced else 0.0
        self.place(at); self.setWindowOpacity(1.0); self.show(); self.raise_()
        if windows.WIN: windows.keep_above(int(self.winId()))
        if reduced:
            self.update()
            if then: then()
            return
        self.burst(QPointF(at), 18, 300)
        self.grow = (self.now(), .46, 0.0, 1.0, ease_out_back, -160.0, 0.0, then); self.wake()
    def go(self, point, callback, home=False):
        """Curved flight to point (a QPoint/tuple or a callable for moving targets)."""
        if point is None:
            if callback: callback()
            return
        target = point if callable(point) else (lambda p=QPointF(*point) if not isinstance(point, (QPoint, QPointF)) else QPointF(point): p)
        if self.cfg.get("reduce_motion"):
            self.flight = None
            self.place(target())
            if callback: callback()
            return
        start = QPointF(self.tipf); end = QPointF(target())
        d = math.hypot(end.x() - start.x(), end.y() - start.y())
        dur = duration(d, self.cfg["speed"]) / 1000.0 * (1.0 if not home else .9)
        self.flight = dict(start=start, target=target, t0=self.now(), dur=max(.32, dur), then=callback, home=home,
                           bend=.2 if d > 60 else 0.0, prev=QPointF(start))
        self.wake()
    def go_home(self, target, then=None):
        """Fly back to the search bar and vanish into it."""
        self.fade.stop(); self.typing.stop(); self.hold.stop(); self.bubble.hide(); self.after = None
        self.set_state("idle")
        def arrived():
            self.home = True; self.scale = 0.0
            if self.cfg.get("reduce_motion"):
                self.hide()
            else:
                self.burst(self.tipf, 12, 200)
                QTimer.singleShot(420, lambda: self.home and self.hide())
            if then: then()
        if not self.isVisible(): self.home = True; then and then(); return
        self.go(target, arrived, home=True)
    def tick(self):
        if self.cfg.get("reduce_motion"):
            # Settings can change while a toast is moving or fading. Finish
            # that transition without losing its completion callback.
            flight, grow = self.flight, self.grow
            self.reset_motion()
            self.scale = 0.0 if self.home else 1.0
            if self.home: self.hide()
            self.update()
            if flight:
                self.place(flight["target"]())
                if flight["then"]: flight["then"]()
            if grow and grow[-1]: grow[-1]()
            if self.fade.state() == QPropertyAnimation.State.Running:
                self.fade.stop()
                self.bubble.setWindowOpacity(1.0)
                self.faded()
            return
        now = self.now(); dt = min(.05, max(.001, now - self.last)); self.last = now
        self.phase = (self.phase + dt) % 1000
        moving = False
        if self.flight:
            f = self.flight; t = min(1.0, (now - f["t0"]) / f["dur"]); e = ease_in_out(t)
            s = (f["start"].x(), f["start"].y()); g = f["target"](); g = (g.x(), g.y())
            c = arc_control(s, g, f["bend"]); x, y = bezier(s, c, g, e)
            pos = QPointF(x, y); v = (pos - f["prev"]) / dt; f["prev"] = pos; moving = True
            speed = math.hypot(v.x(), v.y())
            self.tilt += (max(-28.0, min(28.0, v.x() / 45.0)) - self.tilt) * min(1.0, dt * 14)
            self.stretch += (1 + min(.28, speed / 5200) - self.stretch) * min(1.0, dt * 16)
            if f["home"]:
                k = max(0.0, (t - .62) / .38); self.scale = 1 - ease_in(k); self.spin = 540 * ease_in(k)
            self.tipf = pos; self.move(pos.toPoint() - self.hot)
            if self.cfg.get("trail", True):
                self.trail.append((pos.x(), pos.y(), now))
                if random.random() < dt * 40: self.burst(pos, 1, 40)
            if t >= 1.0:
                self.flight = None
                if not f["home"]: self.land = (now, .32)
                if f["then"]: f["then"]()
        calm = True
        if self.follow and not self.flight and not self.grow and not self.home:
            goal = self.follow()
            if goal is not None:
                d = goal - self.tipf; dist = math.hypot(d.x(), d.y())
                if dist > 2000: self.tipf = QPointF(goal)        # jumped to another monitor
                elif dist > .4:
                    k = min(1.0, dt * 14.0); step = d * k; self.tipf += step; moving = dist > 3; calm = False
                    self.tilt += (max(-18.0, min(18.0, step.x() / max(dt, .001) / 60.0)) - self.tilt) * min(1.0, dt * 10)
                self.move(self.tipf.toPoint() - self.hot)
        if not moving:
            self.tilt -= self.tilt * min(1.0, dt * 10); self.stretch += (1 - self.stretch) * min(1.0, dt * 12)
        if self.state == "listening":
            for i in range(5):
                wobble = .55 + .45 * math.sin(now * (7 + i * 1.7) + i * 1.3)
                goal = self.level * wobble if self.level > .02 else .06 + .04 * math.sin(now * 3 + i)
                self.levels[i] += (goal - self.levels[i]) * min(1.0, dt * 18)
        if self.grow:
            t0, d, a, b, ease, s0, s1, then = self.grow; k = min(1.0, (now - t0) / d); e = ease(k)
            self.scale = a + (b - a) * e; self.spin = s0 + (s1 - s0) * min(1.0, e)
            if k >= 1.0:
                self.grow = None; self.spin = 0.0
                if then: then()
        self.trail = [p for p in self.trail if now - p[2] < .3]
        for sp in self.sparks:
            sp[0] += sp[2] * dt; sp[1] += sp[3] * dt; sp[2] *= .9; sp[3] = sp[3] * .9 + 30 * dt; sp[5] += dt
        self.sparks = [sp for sp in self.sparks if sp[5] < sp[4]]
        if self.ripple is not None:
            self.ripple += dt / .5
            if self.ripple >= 1: self.ripple = None
        if self.land and now - self.land[0] > .45: self.land = None
        self.update()
        busy = (self.flight or self.grow or self.sparks or self.trail or self.ripple is not None or self.land
                or self.state in ("thinking", "listening") or self.bubble.isVisible() or self.tag)
        if self.follow and not self.home:
            # Keep tracking the mouse, at half rate while nothing else moves.
            self.anim.setInterval(16 if busy or not calm else 33)
            return
        if not busy or self.home and not self.sparks: self.anim.stop()

    # ---------------------------------------------------------- paint ---
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA); o = QPointF(self.pos())
        now = self.now(); reduced = self.cfg.get("reduce_motion")
        # comet trail
        if len(self.trail) > 1:
            for (x0, y0, t0), (x1, y1, t1) in zip(self.trail, self.trail[1:]):
                k = max(0.0, 1 - (now - t1) / .3)
                col = QColor(self.accents[0]).toRgb(); col2 = QColor(self.accents[1])
                col.setRed(int(col.red() * k + col2.red() * (1 - k))); col.setGreen(int(col.green() * k + col2.green() * (1 - k)))
                col.setBlue(int(col.blue() * k + col2.blue() * (1 - k))); col.setAlpha(int(170 * k * self.scale))
                p.setPen(QPen(col, max(.6, self.length * .28 * k * self.scale), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x0, y0) - o, QPointF(x1, y1) - o)
        # sparks
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, _, _, life, age, color, size in self.sparks:
            c = QColor(color); c.setAlpha(int(255 * max(0.0, 1 - age / life))); r = size * (1 - age / life * .5)
            p.fillPath(brand.sparkle_path(x - o.x(), y - o.y(), r * 1.6), c)
        h = QPointF(self.hot)
        if self.ripple is not None:
            t = self.ripple; rad = 4 + ease_out_back(t, .8) * self.length * 1.1
            a1 = QColor(self.accents[0]); a1.setAlpha(int(230 * (1 - t))); a2 = QColor(self.accents[1]); a2.setAlpha(int(55 * (1 - t)))
            p.setPen(QPen(a1, 2.4)); p.setBrush(a2)
            p.drawEllipse(h, rad, rad)
            p.setPen(QPen(QColor(255, 255, 255, int(160 * (1 - t))), 1.2)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(h, rad * .55, rad * .55)
        if self.scale > .01:
            bob = 0.0 if reduced or self.flight or self.state == "acting" else math.sin(now * 2.6) * 2.2
            sq = 0.0
            if self.land:
                k = (now - self.land[0]) / self.land[1]
                if k < 1: sq = .2 * math.exp(-4 * k) * math.cos(k * 9)
            p.save(); p.translate(h + QPointF(0, bob)); p.rotate(self.tilt + self.spin)
            p.scale(self.scale * (self.stretch + sq), self.scale * (1 / self.stretch - sq))
            if self.frames:
                p.drawPixmap(QPointF(0, 0), self.frames[self.index][0])
            elif self.cfg.get("pet_mode", True) and self.cfg.get("cursor_style","nebula") == "nebula":
                size = self.cfg["size"]
                mood = self.pet_mood or ("thinking" if self.state=="thinking" else "curious" if self.flight or self.state in ("acting", "listening") else "happy" if self.bubble.isVisible() else "curious")
                paint_pet(p, QRectF(-.5,-.5,size-2,size-2), mood, blink=not reduced and now % 4.2 < .13, palette=self.pet_palette)
            else:
                self.render(); pm, off = self.pointer
                p.drawPixmap(QPointF(-off.x(), -off.y()), pm)
            p.restore()
        if self.state == "thinking" and self.scale > .5 and not reduced:
            c = h + QPointF(self.length * .42, self.length * .42); r = self.length * .7
            for i in range(3):
                a = self.phase * 5.2 + i * 2.094
                pt = c + QPointF(math.cos(a) * r, math.sin(a) * r * .55)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor((brand.LILAC, brand.CYAN, brand.PINK)[i]))
                p.drawEllipse(pt, 2.6 + math.sin(a) * .8, 2.6 + math.sin(a) * .8)
        if self.state == "listening" and self.scale > .5:
            # Voice waveform beside the pet while Nebula is listening.
            base = h + QPointF(self.length * .7, self.length * .95); bw = 3.2; gap = 2.6
            pill = QRectF(base.x() - 6, base.y() - 13, 5 * bw + 4 * gap + 12, 26)
            p.setPen(QPen(QColor(255, 255, 255, 60), 1)); p.setBrush(QColor(13, 11, 31, 210)); p.drawRoundedRect(pill, 13, 13)
            for i, lv in enumerate(self.levels):
                hgt = 3 + 15 * max(0.0, min(1.0, lv))
                x = base.x() + i * (bw + gap)
                g = QLinearGradient(QPointF(x, base.y() - hgt / 2), QPointF(x, base.y() + hgt / 2))
                g.setColorAt(0, QColor(brand.CYAN)); g.setColorAt(1, QColor(brand.VIOLET))
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(x, base.y() - hgt / 2, bw, hgt), bw / 2, bw / 2)
        if self.tag and not self.bubble.isVisible() and self.scale > .9 and not self.flight:
            f = QFont(QApplication.font()); f.setPixelSize(11); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            label = "Nebula"; w = QFontMetrics(f).horizontalAdvance(label) + 16
            box = QRectF(h.x() + self.length * .62, h.y() + self.length * .78, w, 19)
            g = QLinearGradient(box.topLeft(), box.topRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor("#6366f1"))
            p.setPen(QPen(QColor(255, 255, 255, 200), 1)); p.setBrush(g); p.drawRoundedRect(box, 9.5, 9.5)
            p.setPen(QColor("white")); p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        p.end()

    # ---------------------------------------------------------- speech ---
    def place_bubble(self):
        tip = self.tip()
        screen = QGuiApplication.screenAt(tip) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        bubble = self.bubble
        bubble.fit_to(area.size())
        max_x = area.x() + area.width() - bubble.width()
        max_y = area.y() + area.height() - bubble.height()
        x = tip.x() + self.length + 4 - SHADOW
        y = tip.y() + self.length + 6 - SHADOW
        if x > max_x:
            x = tip.x() - bubble.width() + SHADOW - 6
        if y > max_y:
            y = tip.y() - bubble.height() + SHADOW - 6
        bubble.move(max(area.left(), min(x, max_x)), max(area.top(), min(y, max_y)))
    def moveEvent(self, event):
        super().moveEvent(event)
        if self.bubble.isVisible(): self.place_bubble()
    def message(self, text, after=None, persistent=False, hold=3000, badge="", step="", speak=None):
        self.typing.stop(); self.hold.stop(); self.fade.stop()
        self.after = after; self.out = False; self.full = text; self.count = 0; self.persistent = persistent; self.hold_ms = hold
        b = self.bubble; b.badge = badge; b.step = step; b.layout_for(text); b.shown = ""
        self.place_bubble()
        if self.cfg.get("reduce_motion"):
            self.type_next()
            b.setWindowOpacity(1.0)
            b.show()
        else:
            if not b.isVisible():
                b.setWindowOpacity(0.0); b.show(); self.fade.setStartValue(0.0); self.fade.setEndValue(1.0); self.fade.start()
            else: b.setWindowOpacity(1.0)
            self.typing.start()
        b.update(); self.update(); self.wake()
        if self.say and (not persistent if speak is None else speak): self.say(text)
    def hold_done(self):
        """Keep the bubble up until Nebula has finished saying it."""
        if self.saying and self.saying(): self.hold.start(120)
        else: self.dismiss()
    def type_next(self):
        total = len(self.full)
        self.count = total if self.cfg.get("reduce_motion") else min(total, self.count + max(1, math.ceil(total / 90)))
        self.bubble.shown = self.full[:self.count]; self.bubble.update()
        if self.count >= len(self.full):
            self.typing.stop()
            if not self.persistent: self.hold.start(self.hold_ms)
    def dismiss(self):
        self.typing.stop(); self.hold.stop(); self.fade.stop(); self.out = True
        if self.cfg.get("reduce_motion"):
            self.faded()
            return
        self.fade.setStartValue(self.bubble.windowOpacity()); self.fade.setEndValue(0.0); self.fade.start()
    def faded(self):
        if self.out:
            self.bubble.hide(); self.update(); self.out = False; cb, self.after = self.after, None
            if cb: cb()
    def clear(self):
        """Stop speech and pending callbacks; keeps the pointer where it is."""
        self.typing.stop(); self.hold.stop(); self.fade.stop()
        if self.flight: self.flight["then"] = None
        if self.grow: self.grow = self.grow[:7] + (None,)
        self.after = None; self.out = False; self.bubble.hide(); self.set_state("idle")


# =========================================================== smart search ===

def icon_font():
    fams = set(QFontDatabase.families())
    for name in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if name in fams: return name
    return None
GLYPHS = dict(setting="", web="", windows="", calc="", app="", suggest="")
LETTERS = dict(setting="⚙", web="⌕", windows="⌕", calc="=", app="▢", suggest="›", agent="✦")
GLYPHS["agent"] = "\uE99A"   # Segoe Fluent "Robot"


class Results(QWidget):
    """Start-style flyout with ranked, keyboard-navigable results."""
    chosen = Signal(object)
    ROW = 40
    def __init__(self):
        super().__init__(None, TOOL); overlay(self)
        self.items = []; self.sel = 0; self.hover = -1; self.icons = {}; self.links = {}
        self.provider = QFileIconProvider(); self.glyph_font = icon_font()
        self.setMouseTracking(True)
        lay = QVBoxLayout(self); lay.setContentsMargins(SHADOW + 10, SHADOW + 6, SHADOW + 10, SHADOW + 8); lay.setSpacing(0)
        self.entry = QLineEdit(); self.entry.setPlaceholderText("Search apps & settings, or ask Nebula")
        self.entry.setMaxLength(8000); self.entry.setMinimumHeight(30); lay.addWidget(self.entry); lay.addStretch()
        self.entry.hide(); self.compact = False; self.setFixedWidth(460 + SHADOW * 2)
    def set_compact(self, compact):
        """In icon mode the flyout owns the text field and must take focus."""
        if self.isVisible(): self.hide()
        self.compact = compact; self.entry.setVisible(compact)
        self.setWindowFlag(F.WindowDoesNotAcceptFocus, not compact)
    def set_items(self, items):
        self.items = list(items); self.sel = 0 if self.items else -1; self.hover = -1
        top = 40 if self.compact else 0
        rows = len(self.items); heads = (1 if rows else 0) + (1 if rows > 1 else 0)
        body = rows * self.ROW + heads * 24 + (26 if rows else 0)
        self.setFixedHeight(SHADOW * 2 + 14 + top + max(body, 0 if self.compact else 60))
        self.update()
    def top_offset(self): return SHADOW + 6 + (40 if self.compact else 0)
    def row_rects(self):
        y = self.top_offset(); out = []
        for i in range(len(self.items)):
            if i in (0, 1): y += 24
            out.append(QRectF(SHADOW + 6, y, self.width() - SHADOW * 2 - 12, self.ROW - 2)); y += self.ROW
        return out
    def move_sel(self, d):
        if self.items: self.sel = (self.sel + d) % len(self.items); self.update()
    def current(self): return self.items[self.sel] if 0 <= self.sel < len(self.items) else None
    def icon_for(self, r):
        if r.kind != "app": return None
        if r.title not in self.icons:
            icon = None; link = self.links.get(r.title.lower())
            path = link[1] if link else (r.payload if isinstance(r.payload, str) and os.path.isabs(r.payload) else None)
            if path:
                ic = self.provider.icon(QFileInfo(path))
                if not ic.isNull(): icon = ic.pixmap(QSize(24, 24))
            self.icons[r.title] = icon
        return self.icons[r.title]
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA)
        draw_panel(p, QRectF(self.rect()).adjusted(SHADOW, SHADOW - 2, -SHADOW, -SHADOW - 2), 10)
        small = QFont(QApplication.font()); small.setPixelSize(11); small.setWeight(QFont.Weight.DemiBold)
        title = QFont(QApplication.font()); title.setPixelSize(13)
        sub = QFont(QApplication.font()); sub.setPixelSize(11)
        rects = self.row_rects()
        if not self.items and not self.compact:
            p.setFont(title); p.setPen(QColor(MUTED)); p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, "Type to search or ask")
        for i, (r, rect) in enumerate(zip(self.items, rects)):
            if i in (0, 1):
                p.setFont(small); p.setPen(QColor(MUTED))
                p.drawText(QRectF(rect.left() + 6, rect.top() - 22, 200, 20), Qt.AlignmentFlag.AlignVCenter, "Best match" if i == 0 else "More")
            if i == self.sel or i == self.hover:
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 22 if i == self.sel else 12)); p.drawRoundedRect(rect, 6, 6)
                if i == self.sel:
                    p.setBrush(QColor(ACCENT)); p.drawRoundedRect(QRectF(rect.left(), rect.center().y() - 8, 3, 16), 1.5, 1.5)
            tile = QRectF(rect.left() + 10, rect.center().y() - 12, 24, 24)
            self.paint_icon(p, r, tile)
            p.setFont(title); p.setPen(QColor(TEXT))
            text_w = rect.width() - 110
            label = r.title if r.kind not in ("ask", "web", "windows") else f"“{r.title}”"
            p.drawText(QRectF(tile.right() + 12, rect.top() + 3, text_w, 19), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(title).elidedText(label, Qt.TextElideMode.ElideRight, int(text_w)))
            p.setFont(sub); p.setPen(QColor(MUTED))
            p.drawText(QRectF(tile.right() + 12, rect.top() + 20, text_w, 16), Qt.AlignmentFlag.AlignVCenter, r.subtitle)
            if i == self.sel:
                hint = {"ask": "Ask ↵", "app": "Open ↵", "setting": "Open ↵", "calc": "Copy ↵", "web": "Search ↵",
                        "windows": "Search ↵", "suggest": "Ask ↵"}.get(r.kind, "↵")
                p.setFont(sub); w = QFontMetrics(sub).horizontalAdvance(hint) + 14
                box = QRectF(rect.right() - w - 8, rect.center().y() - 10, w, 20)
                p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.setBrush(QColor(255, 255, 255, 10)); p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor(TEXT)); p.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)
        if self.items:
            p.setFont(sub); p.setPen(QColor(SUBTLE))
            p.drawText(QRectF(SHADOW + 14, self.height() - SHADOW - 26, self.width() - SHADOW * 2, 20), Qt.AlignmentFlag.AlignVCenter,
                       "↑ ↓ choose   ·   Enter run   ·   Esc close")
        p.end()
    def paint_icon(self, p, r, tile):
        if r.kind in ("ask", "suggest"):
            g = QLinearGradient(tile.topLeft(), tile.bottomRight()); g.setColorAt(0, QColor("#4c1d95")); g.setColorAt(1, QColor("#1e3a8a"))
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawRoundedRect(tile, 6, 6)
            brand.mark(p, tile.adjusted(6, 6, -6, -6), "#ffffff"); return
        pm = self.icon_for(r)
        if pm: p.drawPixmap(tile.topLeft().toPoint(), pm); return
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 20)); p.drawRoundedRect(tile, 6, 6)
        f = QFont(self.glyph_font) if self.glyph_font else QFont(QApplication.font())
        if r.kind == "app" and r.title:
            f = QFont(QApplication.font()); f.setWeight(QFont.Weight.DemiBold); f.setPixelSize(12); ch = r.title[0].upper()
        else:
            f.setPixelSize(14 if self.glyph_font else 13); ch = (GLYPHS if self.glyph_font else LETTERS).get(r.kind, "•")
        p.setFont(f); p.setPen(QColor(brand.LILAC)); p.drawText(tile, Qt.AlignmentFlag.AlignCenter, ch)
    def mouseMoveEvent(self, e):
        h = next((i for i, r in enumerate(self.row_rects()) if r.contains(e.position())), -1)
        if h != self.hover: self.hover = h; self.update()
    def leaveEvent(self, e): self.hover = -1; self.update()
    def mousePressEvent(self, e):
        for i, r in enumerate(self.row_rects()):
            if r.contains(e.position()): self.sel = i; self.chosen.emit(self.items[i]); return
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.compact and not self.isActiveWindow():
            QTimer.singleShot(80, lambda: (not self.isActiveWindow()) and self.hide())
        super().changeEvent(e)


LANGUAGES = (("", "Auto-detect"), ("en", "English"), ("es", "Español"), ("fr", "Français"), ("de", "Deutsch"), ("it", "Italiano"),
             ("pt", "Português"), ("nl", "Nederlands"), ("ru", "Русский"), ("zh", "中文"), ("ja", "日本語"), ("ko", "한국어"),
             ("hi", "हिन्दी"), ("ar", "العربية"), ("tr", "Türkçe"), ("pl", "Polski"), ("vi", "Tiếng Việt"), ("id", "Bahasa Indonesia"))


class MicButton(QAbstractButton):
    """Microphone in the search bar: idle glyph, live level halo while
    listening, spinner while transcribing."""
    def __init__(self, parent):
        super().__init__(parent); self.state = "idle"; self.level = 0.0; self.dark = True; self.phase = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor); self.setToolTip("Talk to Nebula (Ctrl+Alt+V)"); self.setAccessibleName("Talk to Nebula")
        self.spin = QTimer(self); self.spin.setInterval(16); self.spin.timeout.connect(self.step)
    def set_state(self, state, level=None):
        self.state = state
        if level is not None: self.level = self.level * .5 + level * .5
        if state == "idle": self.level = 0.0; self.spin.stop()
        elif not self.spin.isActive(): self.spin.start()
        self.update()
    def step(self): self.phase = (self.phase + .016) % 1.0; self.level *= .94; self.update()
    def enterEvent(self, e): self.update()
    def leaveEvent(self, e): self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA); r = QRectF(self.rect()); c = r.center(); rad = min(r.width(), r.height()) / 2 - 1
        fg = QColor("#e8e8ee") if self.dark else QColor("#3b3b45")
        if self.state == "listening":
            halo = QColor(139, 92, 246, int(70 + 120 * self.level)); p.setPen(Qt.PenStyle.NoPen); p.setBrush(halo)
            p.drawEllipse(c, rad * (.78 + .22 * self.level), rad * (.78 + .22 * self.level))
            g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor(brand.CYAN))
            p.setBrush(g); p.drawEllipse(c, rad * .72, rad * .72); fg = QColor("#ffffff")
        elif self.underMouse():
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 26) if self.dark else QColor(0, 0, 0, 18)); p.drawEllipse(c, rad, rad)
        if self.state == "transcribing":
            pen = QPen(QColor(brand.LILAC), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(c.x() - rad * .8, c.y() - rad * .8, rad * 1.6, rad * 1.6), int(-self.phase * 5760), 90 * 16)
        s = rad * .62   # mic glyph: capsule, cradle, stem
        p.setPen(QPen(fg, max(1.3, s * .17), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(c.x() - s * .32, c.y() - s * .78, s * .64, s * 1.05), s * .32, s * .32)
        p.drawArc(QRectF(c.x() - s * .58, c.y() - s * .55, s * 1.16, s * 1.05), 180 * 16, 180 * 16)
        p.drawLine(QPointF(c.x(), c.y() + s * .5), QPointF(c.x(), c.y() + s * .8))
        p.end()


class SearchBar(QWidget):
    """Nebula adopts the native taskbar Search box in place: it tracks its exact
    bounds (including auto-hide slides), matches the taskbar theme and turns it
    into a smart search: apps, settings, maths, web, Windows search or AI."""
    sent = Signal(str)
    chosen = Signal(object)
    def __init__(self, cfg):
        super().__init__(None, TOOL); overlay(self)
        self.cfg = cfg; self.search = None; self.search_bar = None; self.drag = None; self.drag_moved = False
        self.compact = False; self.anchored = False; self.dark = windows.system_dark(); self.apps = []; self.hover = False
        self.win11 = windows.windows11() or not windows.WIN; self.state = None; self.hidden_by_taskbar = False
        row = QHBoxLayout(self); row.setContentsMargins(34, 0, 10, 0); row.setSpacing(6)
        self.entry = QLineEdit(); self.entry.setMaxLength(8000); self.entry.setFrame(False)
        self.entry.setPlaceholderText("Search or ask Nebula"); self.entry.setAccessibleName("Search or ask Nebula")
        row.addWidget(self.entry, 1)
        self.glyph = self  # backwards-compatible handle for tests/automation
        self.popup = Results(); self.popup.chosen.connect(self.choose)
        self.popup_entry = self.popup.entry
        for ent in (self.entry, self.popup_entry):
            ent.installEventFilter(self); ent.textChanged.connect(self.refresh)
        self.setMouseTracking(True); self.setCursor(Qt.CursorShape.IBeamCursor)
        self.popup.set_compact(False); self.chip = ""
        self.glow = 0.0; self.glow_timer = QTimer(self); self.glow_timer.setInterval(16); self.glow_timer.timeout.connect(self.glow_step)
        self.pet_palette = None; self.pet_awake = False; self.pet_until = 0.0
        self.companion_status = "sleeping"; self.companion_out=False; self.retrying=False
        self.pet_timer = QTimer(self); self.pet_timer.setSingleShot(True); self.pet_timer.timeout.connect(lambda:(self.refresh_status(),self.update()))
        self.cool_until = 0.0; self.cool_timer = QTimer(self); self.cool_timer.setInterval(1000); self.cool_timer.timeout.connect(self.cool_step)
        self.is_busy = False; self.listening = ""
        self.mic = MicButton(self); self.mic.setVisible(bool(cfg.get("voice", True)))
        self.apply_theme(); self.resize(cfg["width"], 32)

    # ---------------------------------------------------------- look ---
    def apply_theme(self):
        fg, ph = ("#ffffff", "#c5c5cf") if self.dark else ("#1b1b1f", "#5f5f6b")
        self.entry.setStyleSheet(f"QLineEdit {{background:transparent;border:none;color:{fg};font-size:12px;padding:0;"
                                 f"selection-background-color:{ACCENT};}} QLineEdit:focus{{border:none;background:transparent;}}")
        pal = self.entry.palette(); pal.setColor(pal.ColorRole.PlaceholderText, QColor(ph)); self.entry.setPalette(pal)
        self.update()
    def set_theme(self, dark):
        if dark != self.dark: self.dark = dark; self.apply_theme()
        self.mic.dark = self.dark
    def mic_space(self):
        return self.mic.width() + 8 if not self.mic.isHidden() else 0
    def resizeEvent(self, e):
        super().resizeEvent(e); self.place_mic()
    def place_mic(self):
        show = bool(self.cfg.get("voice", True)) and not self.compact and self.width() >= 160
        pill = self.pill(); size = int(max(18, min(28, pill.height() - 6)))
        self.mic.setGeometry(int(pill.right() - size - 5), int(pill.center().y() - size / 2), size, size); self.mic.setVisible(show)
        self.update_chip()
    def set_listening(self, state, level=None):
        """'' | 'listening' | 'transcribing' — shown on the mic and in the placeholder."""
        self.listening = state; self.mic.set_state(state or "idle", level); self.set_placeholder(); self.refresh_status(); self.update()
    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(AA); r = QRectF(self.rect())
        # Alpha-1 base: invisible, but every pixel still catches clicks so the
        # covered native Search never receives them.
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        focus = self.entry.hasFocus() or (self.popup.isVisible() and self.compact)
        if self.compact:
            if self.hover or focus:
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 22) if self.dark else QColor(0, 0, 0, 14))
                p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 5, 5)
            s = min(r.width(), r.height()) * .42
            self.paint_glow(p, r.center(), s)
            self.paint_home_pet(p, r.center(), s); p.end(); return
        body = self.pill().adjusted(.5, .5, -.5, -.5)
        rad = body.height() / 2 if (self.win11 or not self.anchored) else 2
        if self.dark:
            fill = QColor(52, 52, 58) if (self.hover or focus) else QColor(43, 43, 48)
            edge = QColor(255, 255, 255, 26); top = QColor(255, 255, 255, 16)
        else:
            fill = QColor(255, 255, 255) if (self.hover or focus) else QColor(249, 249, 251)
            edge = QColor(0, 0, 0, 30); top = QColor(255, 255, 255, 200)
        if not self.anchored: fill = QColor(32, 32, 40) if self.dark else fill
        p.setPen(QPen(edge, 1)); p.setBrush(fill); p.drawRoundedRect(body, rad, rad)
        if focus:
            clip = QPainterPath(); clip.addRoundedRect(body, rad, rad); p.setClipPath(clip)
            g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor(brand.CYAN))
            p.fillRect(QRectF(body.left(), body.bottom() - 2, body.width(), 2), g); p.setClipping(False)
        s = min(14.0, body.height() * .46)
        self.paint_glow(p, QPointF(14 + s / 2, r.center().y()), s)
        self.paint_home_pet(p, QPointF(14 + s/2,r.center().y()), s)
        if self.chip:
            f = QFont(QApplication.font()); f.setPixelSize(11); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            w = QFontMetrics(f).horizontalAdvance(self.chip) + 14
            box = QRectF(r.right() - w - 8 - self.mic_space(), r.center().y() - 8, w, 16)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(139, 92, 246, 60 if self.dark else 40)); p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(brand.LILAC if self.dark else "#5b21b6")); p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.chip)
        p.end()
    def flash_pet(self,seconds=4):
        self.pet_until=time.monotonic()+seconds
        self.pet_timer.start(max(1,round(seconds*1000))); self.refresh_status(); self.update()
    def pet_face_visible(self):
        return self.cfg.get("pet_mode",True) and time.monotonic()<self.pet_until
    def status_name(self):
        if self.retrying or self.cool_until>time.monotonic(): return "waiting"
        if self.listening: return "listening" if self.listening=="listening" else "thinking"
        if self.is_busy: return "thinking"
        if self.companion_out or self.pet_face_visible() or self.hover: return "awake"
        return "sleeping"
    def refresh_status(self):
        status=self.status_name()
        if status!=self.companion_status:
            self.companion_status=status; self.setToolTip("Nebula · "+status.capitalize()); self.update()
    def paint_home_pet(self,p,c,s):
        if not self.cfg.get("pet_mode",True):
            brand.mark(p,QRectF(c.x()-s/2,c.y()-s/2,s,s)); return
        size=min(self.height()-4, max(16,s*1.12))
        paint_status(p,QRectF(c.x()-size/2,c.y()-size/2,size,size),self.status_name(),self.pet_face_visible(),self.pet_palette)
    def pill(self):
        """The visible pill: slim and centred in the taskbar slot. The window
        itself still covers the whole native Search button to catch clicks."""
        r = QRectF(self.rect()); h = pill_height(round(r.height())) if self.anchored else r.height()
        return QRectF(r.left() + (2 if self.anchored else 0), r.center().y() - h / 2, r.width() - (4 if self.anchored else 0), h)
    # ------------------------------------------------- Nebula's home ---
    def mark_local(self):
        r = self.rect()
        if self.compact: return QPointF(r.center())
        s = min(15.0, r.height() * .46); return QPointF(14 + s / 2, r.center().y())
    def home_point(self):
        """Where the cursor lives: the sparkle in the bar. If the bar is tucked
        away with an auto-hidden taskbar, the taskbar's screen edge."""
        scr = QGuiApplication.primaryScreen(); g = scr.geometry() if scr else QRect(0, 0, 1920, 1080)
        if self.isVisible() and not self.hidden_by_taskbar:
            return self.mapToGlobal(self.mark_local()).toPoint()
        geo = self.geometry() if self.width() > 1 else QRect(g.center().x() - 140, g.bottom() - 40, 280, 36)
        x = geo.left() + int(self.mark_local().x())
        return QPoint(x, g.bottom() + 24 if geo.center().y() > g.center().y() else g.top() - 24)
    def absorb(self):
        """Flash when Nebula flies home (or leaves)."""
        self.glow = 1.0; self.glow_timer.start(); self.flash_pet()
    def glow_step(self):
        self.glow = max(0.0, self.glow - 0.016 / .6); self.update()
        if self.glow <= 0: self.glow_timer.stop()
    def paint_glow(self, p, c, s):
        if self.glow <= 0: return
        k = self.glow; rad = s * (1.2 + (1 - k) * 1.6)
        g = QRadialGradient(c, rad); col = QColor(brand.VIOLET); col.setAlpha(int(200 * k)); g.setColorAt(0, col)
        c2 = QColor(brand.CYAN); c2.setAlpha(int(90 * k)); g.setColorAt(.55, c2); c3 = QColor(brand.CYAN); c3.setAlpha(0); g.setColorAt(1, c3)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(g); p.drawEllipse(c, rad, rad)
    def cooldown(self, seconds):
        """Groq limit: show a countdown until it resets."""
        self.cool_until = time.monotonic() + (seconds or 60); self.cool_step(); self.cool_timer.start()
    def cool_step(self):
        left = self.cool_until - time.monotonic()
        if left <= 0: self.cool_timer.stop(); self.cool_until = 0.0
        self.set_placeholder(); self.refresh_status(); self.update()
    def set_placeholder(self):
        left = self.cool_until - time.monotonic()
        text = (f"Resuming in {fmt_wait(left)} · Esc cancels" if self.retrying and left>0 else
                "Resuming…" if self.retrying else
                "Listening… pause or click to finish" if self.listening == "listening" else
                "Transcribing…" if self.listening == "transcribing" else
                "Nebula is thinking…" if self.is_busy else
                f"{groq.active['name']} limit reached · resets in {fmt_wait(left)}" if left > 0 else "Search or ask Nebula")
        for ent in (self.entry, self.popup_entry): ent.setPlaceholderText(text)
    def update_chip(self):
        """Right-hand chip says what Enter will do (Ask / Open / = …)."""
        q = self.entry.text().strip(); top = self.popup.current()
        self.chip = ({"ask": "Ask", "app": "Open", "setting": "Settings", "calc": "=", "web": "Web", "windows": "Search"}
                     .get(top.kind if top else classify(q), "Ask")) if q and self.width() > 200 and not self.compact else ""
        w = QFontMetrics(QApplication.font()).horizontalAdvance(self.chip) + 30 if self.chip else 10
        self.layout().setContentsMargins(34, 0, w + self.mic_space(), 0); self.update()
    def enterEvent(self, e): self.hover = True; self.flash_pet()
    def leaveEvent(self, e): self.hover = False; self.refresh_status(); self.update()

    # ---------------------------------------------------------- input ---
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.cfg["mode"] == "manual":
            self.drag = e.globalPosition().toPoint() - self.pos(); self.drag_moved = False
        e.accept()
    def mouseMoveEvent(self, e):
        if self.drag is not None:
            dest = e.globalPosition().toPoint() - self.drag
            if self.drag_moved or (dest - self.pos()).manhattanLength() > 6:
                self.drag_moved = True; self.move(dest)
        e.accept()
    def mouseReleaseEvent(self, e):
        moved = self.drag is not None and self.drag_moved; self.drag = None
        if moved:
            g = QGuiApplication.primaryScreen().geometry()
            self.cfg.update(offset=self.x() - g.x()); settings.save(self.cfg); self.reposition()
        else: self.focus_input()
        e.accept()
    def active_entry(self): return self.popup_entry if self.compact else self.entry
    def focus_input(self):
        self.show(); self.raise_()
        if self.compact:
            self.refresh(); self.place_popup(); self.popup.show(); self.popup.raise_(); self.popup.activateWindow()
            self.popup_entry.setFocus(Qt.FocusReason.MouseFocusReason)
        else:
            self.activateWindow(); self.entry.setFocus(Qt.FocusReason.MouseFocusReason); self.refresh()
        self.update()
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.KeyPress:
            k = e.key()
            if k in (Qt.Key.Key_Down, Qt.Key.Key_Up) and self.popup.items:
                self.popup.move_sel(1 if k == Qt.Key.Key_Down else -1); self.update(); return True
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if obj is self.popup_entry: self.submit_popup()
                else: self.submit()
                return True
            if k == Qt.Key.Key_Escape:
                self.release(); return True
        elif e.type() == QEvent.Type.FocusOut and obj is self.entry:
            QTimer.singleShot(120, self.focus_lost)
        elif e.type() == QEvent.Type.FocusIn and obj is self.entry:
            self.update()
        return False
    def focus_lost(self):
        if not self.entry.hasFocus() and not self.compact and not self.popup.underMouse(): self.popup.hide()
        self.update()
    def release(self):
        """Esc: clear, close and hand focus back."""
        for ent in (self.entry, self.popup_entry): ent.clear()
        self.popup.hide(); self.entry.clearFocus(); self.update()
        fg = getattr(self, "return_to", None)
        if fg: windows.activate(fg)
    def refresh(self, *_):
        q = self.active_entry().text().strip()
        if not q:
            items = [] if not self.compact else [Result("suggest", t, "Try asking", t) for t in
                                                 ("What can you do?", "Explain what's on my screen", "Help me write a quick reply")]
            self.popup.set_items(items)
            if not self.compact: self.popup.hide()
        else:
            items = search_results(q, self.apps)
            ask = next((i for i, r in enumerate(items) if r.kind == "ask"), None)
            if ask is not None and len(q) >= 12:   # longer requests can also run as a background agent
                items.insert(ask + 1, Result("agent", q, "Run as a background agent · keeps working while you do", q))
            self.popup.set_items(items[:7])
            if self.isVisible() and (self.entry.hasFocus() or self.compact):
                self.place_popup()
                if not self.popup.isVisible(): self.popup.show(); self.popup.raise_()
        self.update_chip()
    def place_popup(self):
        g = self.geometry(); scr = QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry(); full = scr.geometry(); pw, ph = self.popup.width(), self.popup.height()
        x = max(a.left() - SHADOW, min(g.left() - SHADOW, a.right() - pw + SHADOW))
        above = g.center().y() > full.center().y()
        y = g.top() - ph + SHADOW - 6 if above else g.bottom() - SHADOW + 8
        self.popup.move(x, max(full.top() - SHADOW, y))
    def choose(self, r):
        if not r: return
        for ent in (self.entry, self.popup_entry): ent.clear()
        self.popup.hide(); self.update()
        if r.kind in ("ask", "suggest"): self.sent.emit(r.payload)
        else: self.chosen.emit(r)
    def submit(self):
        t = self.entry.text().strip()
        if not t or not self.entry.isEnabled(): return
        self.choose(self.popup.current() if self.popup.items else Result("ask", t, "", t))
    def submit_popup(self):
        t = self.popup_entry.text().strip()
        if not self.popup_entry.isEnabled(): return
        if t: self.choose(self.popup.current() if self.popup.items else Result("ask", t, "", t))
        elif self.popup.current(): self.choose(self.popup.current())
    def set_compact(self, value):
        if self.compact == value: return
        self.compact = value; self.entry.setVisible(not value); self.popup.set_compact(value); self.place_mic()
        self.setCursor(Qt.CursorShape.PointingHandCursor if value else Qt.CursorShape.IBeamCursor)
        self.setToolTip("Ask Nebula" if value else ""); self.update()
    def busy(self, yes):
        self.is_busy = yes
        for ent in (self.entry, self.popup_entry): ent.setEnabled(not yes)
        self.set_placeholder()
        if yes: self.popup.hide()
        self.refresh_status(); self.update()
    def pinned(self):
        return self.entry.hasFocus() or self.popup.isVisible() or self.drag is not None

    # ----------------------------------------------------- placement ---
    def track(self):
        """Cheap per-frame check; full layout only when something changed."""
        tb = windows.taskbar()
        key = (tb, self.search, self.search_bar, self.cfg["mode"], self.cfg["width"], self.cfg["offset"], self.pinned())
        if key != self.state: self.state = key; self.reposition()
    def reposition(self):
        if self.drag is not None: return
        screen = QGuiApplication.primaryScreen()
        if not screen: return
        g = screen.geometry(); avail = screen.availableGeometry(); dpr = screen.devicePixelRatio()
        tb = windows.taskbar(); mon = windows.monitor_for(tb); mode = self.cfg["mode"]
        def local(r): return QRect(*logical_cover(r, (g.x(), g.y()), dpr))
        tb_vis = visible_fraction(tb, mon) if tb else 1.0
        if mode == "auto" and self.search and self.search_bar and tb and \
                (tb[2] - tb[0], tb[3] - tb[1]) == (self.search_bar[2] - self.search_bar[0], self.search_bar[3] - self.search_bar[1]) \
                and valid_search(self.search, self.search_bar):
            sr = shift_rect(self.search, self.search_bar[:2], tb[:2])
            frac = visible_fraction(sr, mon)
            if frac < .04:
                self.hidden_by_taskbar = True
                if not self.pinned(): self.hide(); self.popup.hide()
                return
            self.hidden_by_taskbar = False
            geo = local(sr); self.anchored = True; self.set_compact(search_mode(geo.width()) == "compact")
            if self.geometry() != geo: self.setGeometry(geo)
            vis = intersect(sr, mon) if mon else None
            if vis and frac < .999:
                v = local(vis); self.setMask(QRegion(v.translated(-geo.topLeft())))
            else: self.clearMask()
            if not self.isVisible(): self.show()
            windows.keep_above(int(self.winId()))
            if self.popup.isVisible(): self.place_popup()
            return
        self.anchored = False; self.set_compact(False); self.clearMask()
        bar = local(tb) if tb else None
        horizontal = bar is not None and bar.width() > bar.height()
        if bar and tb_vis < .04 and windows.autohide():
            # auto-hidden taskbar: manual bars hide with it, floating ones drop down
            if mode == "manual" and not self.pinned(): self.hide(); self.popup.hide(); return
            bar = None
        w = min(self.cfg["width"], avail.width()); h = 32
        x = g.x() + (self.cfg["offset"] if self.cfg["offset"] is not None else (g.width() - w) // 2)
        x = max(g.left(), min(x, g.right() - w + 1))
        y = avail.bottom() - h - 8
        if bar and horizontal:
            top = bar.center().y() < g.center().y()
            if mode == "manual" and bar.height() >= 28: y = bar.y() + (bar.height() - h) // 2
            elif top: y = max(avail.top(), bar.bottom()) + 8
            else: y = min(avail.bottom(), bar.top()) - h - 8
        elif bar:
            x = max(avail.left(), bar.right()) + 8 if bar.center().x() < g.center().x() else min(avail.right(), bar.left()) - w - 8
        r = QRect(x, y, w, h)
        if self.geometry() != r: self.setGeometry(r)
        if not self.isVisible(): self.show()
        if self.popup.isVisible(): self.place_popup()
        self.update()


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, callbacks): super().__init__(); self.callbacks = callbacks   # {hotkey id: callable}
    def nativeEventFilter(self, eventType, message):
        if sys.platform == "win32":
            from ctypes import wintypes
            m = wintypes.MSG.from_address(int(message))
            if m.message == 0x0312 and m.wParam in self.callbacks:
                QTimer.singleShot(0, self.callbacks[m.wParam]); return True, 0
        return False, 0


# ============================================================= settings ===

class Preferences(GlassDialog):
    # Categories in the sidebar, in order: (name, one-line description).
    PAGES = (("Assistant", "What Nebula does for you, and how much it says."),
             ("AI provider", "Who answers your questions, and with which model."),
             ("Companion", "Where Nebula waits, how it moves and how it looks."),
             ("Voice", "Talking to Nebula, dictation, and Nebula talking back."),
             ("Tools and apps", "The web, the app you're using, email, calendar and Notion."),
             ("Memory and agents", "What Nebula remembers, and work it does in the background."),
             ("Search bar", "Where the search bar sits on your taskbar."),
             ("Privacy and updates", "Your data on this PC, and keeping Nebula current."))
    def __init__(self, app, page=None):
        super().__init__("Nebula settings"); self.app = app; c = app.cfg; self.setFixedWidth(760 + SHADOW * 2)
        # A sidebar of categories; each category is its own page, which scrolls
        # inside the dialog so it fits any screen and scaling.
        top = QHBoxLayout(); top.setSpacing(16); self.body.addLayout(top, 1)
        side = QVBoxLayout(); side.setSpacing(8); side.setContentsMargins(0, 0, 0, 0)
        self.finder = QLineEdit(); self.finder.setPlaceholderText("Find a setting"); self.finder.setClearButtonEnabled(True); self.finder.setFixedWidth(184)
        self.finder.setAccessibleName("Find a setting")
        self.nav = QListWidget(); self.nav.setObjectName("nav"); self.nav.setFixedWidth(184); self.nav.setAccessibleName("Settings categories")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side.addWidget(self.finder); side.addWidget(self.nav, 1); top.addLayout(side)
        self.stack = QStackedWidget(); top.addWidget(self.stack, 1)
        self.pages = {}; self.page_text = {}
        for name, note in self.PAGES:
            scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
            inner = QWidget(); v = QVBoxLayout(inner); v.setContentsMargins(0, 0, 8, 0); v.setSpacing(10)
            t = QLabel(name); t.setObjectName("pagetitle"); v.addWidget(t)
            n = QLabel(note); n.setObjectName("muted"); n.setWordWrap(True); v.addWidget(n); v.addSpacing(2)
            scroll.setWidget(inner); self.stack.addWidget(scroll); self.pages[name] = v
            QListWidgetItem(name, self.nav).setSizeHint(QSize(184, 32))
        self.nav.currentRowChanged.connect(lambda i: i >= 0 and self.stack.setCurrentIndex(i))
        def section(page, name=None):
            lay = self.pages[page]
            if name: l = QLabel(name.upper()); l.setObjectName("section"); lay.addWidget(l)
            f, inner = card(); lay.addWidget(f); return inner
        s = section("AI provider")
        self.profiles = [providers.Profile(**p.to_dict()) for p in (getattr(app, "profiles", None) or providers.defaults())]
        self.cur = c.get("provider", "groq") if any(p.id == c.get("provider") for p in self.profiles) else "groq"
        self.keys = {self.cur: getattr(app, "key", "")}; self.listed = {}; self.saved_keys = {}
        def part(w, first=False):
            box = QWidget(); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
            if not first: v.addWidget(divider())
            v.addWidget(w); s.addWidget(box); return box
        def note_of(row):
            n = row.findChild(QLabel, "muted"); n.setOpenExternalLinks(True); n.setTextFormat(Qt.TextFormat.RichText); return n
        self.prov = QComboBox(); self.prov.setFixedWidth(200)
        for p in self.profiles: self.prov.addItem(p.label, p.id)
        add = QPushButton("＋"); add.setObjectName("ghost"); add.setToolTip("Add a custom OpenAI-compatible API"); add.setFixedWidth(34); add.clicked.connect(self.add_custom)
        part(setting_row("Provider", "Each keeps its own key and model. Switch any time from the tray menu.", [self.prov, add]), first=True)
        self.name_edit = QLineEdit(); self.name_edit.setFixedWidth(160); self.name_edit.setPlaceholderText("My server")
        self.remove_btn = QPushButton("Remove"); self.remove_btn.setObjectName("ghost"); self.remove_btn.clicked.connect(self.remove_custom)
        self.name_row = part(setting_row("Name", "Shown in the tray menu.", [self.name_edit, self.remove_btn]))
        self.base_edit = QLineEdit(); self.base_edit.setFixedWidth(250); self.base_edit.setPlaceholderText("https://api.example.com/v1")
        row = setting_row("Server", " ", self.base_edit); self.base_note = note_of(row); self.base_row = part(row)
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.EchoMode.Password); self.key.setFixedWidth(220)
        row = setting_row("API key", " ", self.key); self.key_note = note_of(row); self.key_row = part(row)
        self.model = QComboBox(); self.model.setEditable(True); self.model.setFixedWidth(220)
        load = QPushButton("Load"); load.setObjectName("ghost"); load.setToolTip("List the models this provider offers"); load.clicked.connect(self.load_models)
        row = setting_row("Model", " ", [self.model, load]); self.model_note = note_of(row); part(row)
        self.vision_model = QComboBox(); self.vision_model.setEditable(True); self.vision_model.setFixedWidth(220)
        part(setting_row("Screen model", "Used when Nebula looks at your screen. Pick “None” for text-only models: Nebula then reads the screen with on-device text detection.", self.vision_model))
        left = usage.left(getattr(app, "last_model", ""))
        part(setting_row("Usage", (left + ". " if left else "Shown after your next request, when the provider reports it. ") +
            "Tray → Last reply shows what each answer used.", QLabel("")))
        self.prov.setCurrentIndex(max(0, self.prov.findData(self.cur))); self.show_profile(self.cur)
        self.prov.currentIndexChanged.connect(self.provider_changed)
        bridge = getattr(app, "bridge", None)
        if bridge: bridge.models_loaded.connect(self.models_loaded)
        s = section("Assistant")
        self.vision_toggle = Toggle(c["screen"]); s.addWidget(setting_row("Screen vision", "Lets Nebula see your screen to point at things. A small model checks each request first, so it only looks when needed.", self.vision_toggle))
        s.addWidget(divider())
        self.ocr = Toggle(c["ocr"]); s.addWidget(setting_row("Local text detection", "On-device OCR for more precise pointing.", self.ocr))
        s.addWidget(divider())
        self.actions = Toggle(c["actions"]); s.addWidget(setting_row("Click and type when I ask",
            "Only when a prompt asks (“click Save”, “type hi”). Esc stops it.", self.actions))
        s.addWidget(divider())
        self.autopilot = QSpinBox(); self.autopilot.setRange(0, 6); self.autopilot.setValue(c.get("autopilot", 3)); self.autopilot.setFixedWidth(70)
        self.autopilot.setAccessibleName("Autopilot rounds"); self.autopilot.setEnabled(self.actions.isChecked()); self.actions.toggled.connect(self.autopilot.setEnabled)
        s.addWidget(setting_row("Keep going until it's done", "After acting, Nebula looks again and continues for up to this many more rounds. 0 = one round only. Esc stops it.", self.autopilot))
        s.addWidget(divider())
        self.guide = Toggle(c.get("guide", True)); s.addWidget(setting_row("Walk me through it",
            "For “how do I…” questions Nebula shows one step at a time on your screen, waits for you to do it, then shows the next.", self.guide))
        s.addWidget(divider())
        self.draw = Toggle(c.get("draw", True)); s.addWidget(setting_row("Draw on my screen",
            "Circle, underline and point at things while explaining. Drawings are see-through to clicks and fade away.", self.draw))
        s.addWidget(divider())
        self.screens_mode = QComboBox(); self.screens_mode.setFixedWidth(190)
        for code, name in (("focus", "Screen under my mouse"), ("all", "All my screens")): self.screens_mode.addItem(name, code)
        self.screens_mode.setCurrentIndex(max(0, self.screens_mode.findData(c.get("screens", "focus"))))
        s.addWidget(setting_row("Look at", "With several monitors, Nebula can see them all and point across screens (more data per request).", self.screens_mode))
        s.addWidget(divider())
        self.reply_style = QComboBox(); self.reply_style.setFixedWidth(150)
        for code, name in (("brief", "Brief"), ("balanced", "Balanced"), ("detailed", "Detailed")): self.reply_style.addItem(name, code)
        self.reply_style.setCurrentIndex(max(0, self.reply_style.findData(c.get("reply_style", "balanced"))))
        s.addWidget(setting_row("Reply style", "How much Nebula says in each bubble.", self.reply_style))
        s = section("Tools and apps", "On your PC and the web")
        self.web = Toggle(c["web"]); s.addWidget(setting_row("Search the web", "Look things up and read pages when Nebula isn't sure or needs current info.", self.web))
        s.addWidget(divider())
        self.controls = Toggle(c["controls"]); s.addWidget(setting_row("Read app controls",
            "See the buttons, menus and fields of the app you're using, so Nebula can find and operate them. Labels only, never field contents.", self.controls))
        s.addWidget(divider())
        self.learn = Toggle(c["learn"]); s.addWidget(setting_row("Learn from what works",
            "Save short how-tos once Nebula figures something out, and reuse them next time. Kept only on this PC.", self.learn))
        s.addWidget(divider())
        self.forget_btn = QPushButton("Forget all"); self.forget_btn.setObjectName("ghost"); self.forget_btn.clicked.connect(self.forget_skills)
        self.skill_row = setting_row("Learned skills", self.skills_note(), self.forget_btn); s.addWidget(self.skill_row)
        self.forget_btn.setEnabled(skills.count() > 0)
        s = section("Voice")
        self.voice = Toggle(c["voice"]); s.addWidget(setting_row("Talk to Nebula",
            "Hold Ctrl+Alt+V while you speak and let go to send, or tap it (or the mic) and Nebula stops when you pause. It listens only then.", self.voice))
        s.addWidget(divider())
        self.voice_send = Toggle(c["voice_send"]); s.addWidget(setting_row("Send when I stop talking", "Off: your words wait in the search bar so you can edit them first.", self.voice_send))
        s.addWidget(divider())
        self.voice_lang = QComboBox(); self.voice_lang.setFixedWidth(160)
        for code, name in LANGUAGES: self.voice_lang.addItem(name, code)
        self.voice_lang.setCurrentIndex(max(0, self.voice_lang.findData(c["voice_lang"])))
        s.addWidget(setting_row("Language", "Auto-detect works for most people; picking yours is a little faster and more accurate.", self.voice_lang))
        s.addWidget(divider())
        self.dictation = Toggle(c.get("dictation", True)); s.addWidget(setting_row("Dictation",
            "Hold Ctrl+Alt+D and speak to type into any app. Removes ums and understands “comma”, “question mark”, “new line” and a final “period”.", self.dictation))
        s.addWidget(divider())
        self.dictate_polish = Toggle(c.get("dictate_polish", False)); self.dictate_polish.setEnabled(self.dictation.isChecked()); self.dictation.toggled.connect(self.dictate_polish.setEnabled)
        s.addWidget(setting_row("Polish my dictation", "Fix grammar and punctuation with your AI provider before typing. One small request each time.", self.dictate_polish))
        s.addWidget(divider())
        self.talk = QComboBox(); self.talk.setFixedWidth(190)
        for code, name in (("voice", "When I talk to it"), ("always", "Always"), ("off", "Off")): self.talk.addItem(name, code)
        self.talk.setCurrentIndex(max(0, self.talk.findData(c["talk"])))
        s.addWidget(setting_row("Talk back", "Nebula reads its replies aloud on this PC: free, offline, no API usage. Esc stops it.", self.talk))
        s.addWidget(divider())
        speaker = getattr(app, "speaker", None); self.speaker = speaker
        self.get_voice = QPushButton(); self.get_voice.clicked.connect(self.download_voice)
        self.voice_status = setting_row("Natural voice", " ", self.get_voice); s.addWidget(self.voice_status)
        self.voice_note = self.voice_status.findChild(QLabel, "muted"); self.refresh_voice()
        bridge = getattr(app, "bridge", None)
        if bridge: bridge.voice_dl_progress.connect(self.voice_progress); bridge.voice_dl_done.connect(self.voice_done)
        s.addWidget(divider())
        self.tts_voice = QComboBox(); self.tts_voice.setFixedWidth(190); self.fill_voices(c["tts_voice"])
        self.tts_rate = QSpinBox(); self.tts_rate.setRange(-5, 5); self.tts_rate.setValue(c["tts_rate"]); self.tts_rate.setFixedWidth(70)
        test = QPushButton("Test"); test.setObjectName("ghost")
        test.clicked.connect(lambda: speaker and speaker.speak("Hi, I'm Nebula. This is how I'll sound when I answer you.", self.tts_voice.currentData() or "", self.tts_rate.value(), self.voice_lang.currentData() or "en"))
        s.addWidget(setting_row("Voice", "Natural voices sound human; Windows voices are the classic ones.", self.tts_voice))
        s.addWidget(divider())
        s.addWidget(setting_row("Speaking speed", "−5 slowest, 0 normal, 5 fastest.", [self.tts_rate, test]))
        s = section("Companion", "Where it waits")
        self.pet_home = QComboBox(); self.pet_home.setFixedWidth(190)
        for code, name in (("cursor", "Follow my cursor"), ("bar", "In the search bar")): self.pet_home.addItem(name, code)
        self.pet_home.setCurrentIndex(max(0, self.pet_home.findData(c.get("pet_home", "cursor"))))
        s.addWidget(setting_row("Where Nebula waits", "Following your cursor, Nebula tags along as you move and is right there when you ask. In the search bar, it pops out only when needed.", self.pet_home))
        s.addWidget(divider())
        self.pet_return = Toggle(c.get("pet_return",True)); self.pet_return.setAccessibleName("Return companion to taskbar")
        s.addWidget(setting_row("Return to taskbar", "When off, Nebula stays on your desktop after a task.",self.pet_return))
        s.addWidget(divider())
        self.pet_linger = QSpinBox(); self.pet_linger.setRange(0,120); self.pet_linger.setSuffix(" s"); self.pet_linger.setValue(c.get("pet_linger",8)); self.pet_linger.setFixedWidth(85); self.pet_linger.setAccessibleName("Time to stay before returning")
        def waits_in_bar(*_):   # returning and lingering only apply when Nebula waits in the search bar
            bar = self.pet_home.currentData() == "bar"
            self.pet_return.setEnabled(bar); self.pet_linger.setEnabled(bar and self.pet_return.isChecked())
        self.pet_return.toggled.connect(waits_in_bar); self.pet_home.currentIndexChanged.connect(waits_in_bar); waits_in_bar()
        s.addWidget(setting_row("Stay out for", "Extra time after the reply disappears.",self.pet_linger))
        s = section("Companion", "Look and motion")
        self.cur_style = QComboBox(); self.cur_style.setFixedWidth(150)
        self.cur_style.setAccessibleName("Cursor style")
        for code, name in (("nebula", "Nebula"), ("white", "Classic white"), ("black", "Classic black"), ("custom", "Custom colors")): self.cur_style.addItem(name, code)
        self.cur_style.setCurrentIndex(max(0, self.cur_style.findData(c.get("cursor_style", "nebula"))))
        self.cur_preview = QLabel()
        self.cur_preview.setFixedSize(108, 108)
        self.cur_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cur_preview.setAccessibleName("Cursor preview")
        self.cur_preview.setStyleSheet("background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.12); border-radius: 10px;")
        s.addWidget(setting_row("Style", "Custom colors also tint the flight trail.", [self.cur_preview, self.cur_style]))
        self.colors = {"cursor_fill": c.get("cursor_fill", "#8b5cf6"), "cursor_outline": c.get("cursor_outline", "#ffffff")}
        self.fill_btn = QPushButton(); self.outline_btn = QPushButton()
        for btn, k, title in ((self.fill_btn, "cursor_fill", "Fill color"), (self.outline_btn, "cursor_outline", "Outline color")):
            btn.setFixedSize(64, 28); btn.setToolTip(title); btn.clicked.connect(lambda _=False, k=k, title=title: self.pick_color(k, title))
        self.colors_box = QWidget(); cv = QVBoxLayout(self.colors_box); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        cv.addWidget(divider()); cv.addWidget(setting_row("Colors", "Fill, then outline. Pick a dark outline for a light fill, or the other way round.", [self.fill_btn, self.outline_btn]))
        s.addWidget(self.colors_box)
        s.addWidget(divider())
        self.skin = QLineEdit(c["cursor_path"]); self.skin.setReadOnly(True); self.skin.setPlaceholderText("Built-in cursor")
        self.skin.setAccessibleName("Cursor image path")
        pick = QPushButton("Browse"); pick.clicked.connect(self.pick); reset = QPushButton("Use built-in"); reset.setObjectName("ghost"); reset.clicked.connect(self.skin.clear)
        row = QWidget(); rl = QHBoxLayout(row); rl.setContentsMargins(0, 8, 0, 8); rl.setSpacing(6)
        lbl = QLabel("Image"); lbl.setFixedWidth(60); rl.addWidget(lbl); rl.addWidget(self.skin, 1); rl.addWidget(pick); rl.addWidget(reset); s.addWidget(row)
        self.skin_note = QLabel("Image unavailable. The preview shows the built-in cursor.")
        self.skin_note.setObjectName("muted")
        self.skin_note.setWordWrap(True)
        s.addWidget(self.skin_note)
        s.addWidget(divider())
        self.cursor_size = QSpinBox(); self.cursor_size.setRange(20, 100); self.cursor_size.setValue(c["size"]); self.cursor_size.setSuffix(" px"); self.cursor_size.setFixedWidth(90)
        self.cursor_size.setAccessibleName("Cursor size")
        self.cursor_size.setKeyboardTracking(False)
        default_size = QPushButton("Default"); default_size.setObjectName("ghost"); default_size.setAccessibleName("Restore default cursor size")
        default_size.clicked.connect(lambda: self.cursor_size.setValue(settings.CURSOR_SIZE))
        s.addWidget(setting_row("Size", "Measured in logical pixels, including the built-in arrow's shadow.", [self.cursor_size, default_size]))
        s.addWidget(divider())
        self.speed = QSpinBox(); self.speed.setRange(150, 2500); self.speed.setSingleStep(50); self.speed.setValue(c["speed"]); self.speed.setSuffix(" px/s"); self.speed.setFixedWidth(100)
        self.speed.setAccessibleName("Cursor flight speed")
        s.addWidget(setting_row("Flight speed", None, self.speed))
        self.cur_style.currentIndexChanged.connect(self.cursor_preview)
        self.cursor_size.valueChanged.connect(self.cursor_preview)
        self.skin.textChanged.connect(self.cursor_preview)
        self.cursor_preview()
        s.addWidget(divider())
        self.trail = Toggle(c.get("trail", True)); self.trail.setAccessibleName("Flight trail")
        s.addWidget(setting_row("Flight trail", "The comet streak and sparkles Nebula leaves while it flies.", self.trail))
        s.addWidget(divider())
        self.reduce_motion = Toggle(c.get("reduce_motion", False))
        self.reduce_motion.setAccessibleName("Reduce motion")
        s.addWidget(setting_row("Reduce motion", "Move instantly and show replies all at once.", self.reduce_motion))
        for control in (self.speed, self.trail):
            control.setDisabled(self.reduce_motion.isChecked())
            self.reduce_motion.toggled.connect(control.setDisabled)
        s = section("Memory and agents")
        self.memory_toggle = Toggle(c.get("memory", True)); s.addWidget(setting_row("Remember things about me",
            "Say “remember …” and Nebula keeps it, on this PC only. Never passwords or card numbers. Manage it in the hub.", self.memory_toggle))
        s.addWidget(divider())
        self.memory_auto = Toggle(c.get("memory_auto", True)); self.memory_auto.setEnabled(self.memory_toggle.isChecked()); self.memory_toggle.toggled.connect(self.memory_auto.setEnabled)
        s.addWidget(setting_row("Pick things up as we talk", "Lets Nebula save a useful fact you mention, like your team's name or preferred units.", self.memory_auto))
        s.addWidget(divider())
        self.agent_notify = Toggle(c.get("agent_notify", True)); s.addWidget(setting_row("Tell me when agents finish",
            "Nebula pops out with a short summary when a background agent or routine is done.", self.agent_notify))
        s.addWidget(divider())
        ws = QPushButton("Open"); ws.setObjectName("ghost"); ws.clicked.connect(self.open_workspace)
        s.addWidget(setting_row("Agent workspace", "Reports, drafts and calendar files agents make go to Documents\\Nebula Agents.", ws))
        s.addWidget(divider())
        self.usage_warn = Toggle(c.get("usage_warn", True)); s.addWidget(setting_row("Usage heads-up",
            "Warn me once a day when my provider's daily request limit is nearly used up.", self.usage_warn))
        s = section("Tools and apps", "Apps Nebula prepares things in")
        from . import integrations
        self.email_app = QComboBox(); self.email_app.setFixedWidth(190)
        for code, name in integrations.EMAIL_APPS: self.email_app.addItem(name, code)
        self.email_app.setCurrentIndex(max(0, self.email_app.findData(c.get("email_app", "default"))))
        s.addWidget(setting_row("Email drafts open in", "Nebula writes the draft; you review and press Send yourself.", self.email_app))
        s.addWidget(divider())
        self.calendar_app = QComboBox(); self.calendar_app.setFixedWidth(190)
        for code, name in integrations.CAL_APPS: self.calendar_app.addItem(name, code)
        self.calendar_app.setCurrentIndex(max(0, self.calendar_app.findData(c.get("calendar_app", "default"))))
        s.addWidget(setting_row("Events open in", "The default app opens an .ics file (Outlook, Calendar). Web calendars open a filled-in event to save.", self.calendar_app))
        s.addWidget(divider())
        self.notion_token = QLineEdit(); self.notion_token.setEchoMode(QLineEdit.EchoMode.Password); self.notion_token.setFixedWidth(220)
        self.notion_token.setPlaceholderText("secret_… or ntn_…"); self.notion_saved = settings.get_key("notion"); self.notion_token.setText(self.notion_saved)
        row = setting_row("Notion", "Optional. Create an internal integration at notion.so/my-integrations, share a page with it, and paste its token. Saved securely on this PC.", self.notion_token)
        s.addWidget(row); s.addWidget(divider())
        self.notion_parent = QLineEdit(c.get("notion_parent", "")); self.notion_parent.setFixedWidth(220); self.notion_parent.setPlaceholderText("Link to the shared page")
        s.addWidget(setting_row("Notion page", "New pages from Nebula and its agents go inside this one.", self.notion_parent))
        s = section("Privacy and updates", "Your data")
        data = QPushButton("Open"); data.setObjectName("ghost"); data.clicked.connect(lambda: self.open_folder(settings.ROOT))
        s.addWidget(setting_row("Your data", "Settings, memory, reminders, routines, notes and recent conversation are kept on this PC in one folder.", data))
        s.addWidget(divider())
        erase = QPushButton("Erase…"); erase.clicked.connect(self.erase)
        s.addWidget(setting_row("Erase my data", "Forget memories, recent conversation, reminders, routines, notes, the agent list and learned skills. Files agents saved in Documents stay.", erase))
        s = section("Search bar")
        self.mode = QComboBox(); self.mode.addItems(["Adopt Windows Search", "Manual on taskbar", "Floating"]); self.mode.setFixedWidth(190)
        self.mode.setCurrentIndex(["auto", "manual", "floating"].index(c["mode"]))
        s.addWidget(setting_row("Placement", "Adopt sits exactly on the native Search box and follows the taskbar, including auto-hide.", self.mode))
        s.addWidget(divider())
        self.bar_width = QSpinBox(); self.bar_width.setRange(150, 500); self.bar_width.setValue(c["width"]); self.bar_width.setSuffix(" px"); self.bar_width.setFixedWidth(90)
        s.addWidget(setting_row("Width", "For manual and floating placement.", self.bar_width))
        if windows.WIN:
            s.addWidget(divider())
            self.native = QPushButton("Use search box"); self.native.clicked.connect(self.full_box)
            mode = windows.searchbox_mode(); names = {0: "Hidden", 1: "Icon only", 2: "Search box", 3: "Icon and label"}
            s.addWidget(setting_row("Windows Search style", f"Currently: {names.get(mode, 'Unknown')}. A full box gives Nebula the most room.", self.native))
            self.native.setEnabled(mode != 2)
        s.addWidget(divider())
        self.start = Toggle(c["startup"]); s.addWidget(setting_row("Launch with Windows", None, self.start))
        s = section("Privacy and updates", "Updates")
        self.updates = Toggle(c.get("updates", True)); s.addWidget(setting_row("Check for updates automatically", "Looks at GitHub Releases every few hours. Updates are checksum-verified.", self.updates))
        s.addWidget(divider())
        self.check_btn = QPushButton("Check now"); self.check_btn.clicked.connect(lambda: app.check_updates(manual=True))
        self.version_row = setting_row(f"Nebula Desk v{__version__}", "Settings and your API key are kept when updating.", self.check_btn); s.addWidget(self.version_row)
        if app.update: self.show_update(app.update)
        s.addWidget(divider())
        tour = QPushButton("Take the tour"); tour.setObjectName("ghost"); tour.clicked.connect(lambda: (self.reject(), QTimer.singleShot(300, app.tour)) if hasattr(app, "tour") else None)
        s.addWidget(setting_row("About Nebula", "Nebula Desk by Milkdromeda Studios: an AI buddy that sees your screen, points the way and can do things for you.", tour))
        for name, lay in self.pages.items():
            lay.addStretch(1)
            box = lay.parentWidget()
            self.page_text[name] = " ".join(w.text().lower() for kind in (QLabel, QPushButton) for w in box.findChildren(kind))
        self.finder.textChanged.connect(self.filter_pages)
        self.show_page(page if page in self.pages else "Assistant")
        b = self.body; self.fit_height()
        hint = QLabel("Ctrl+Alt+Space ask · hold Ctrl+Alt+V talk · hold Ctrl+Alt+D dictate · Esc stops · Win key search works as usual"); hint.setObjectName("muted"); b.addWidget(hint)
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        save = QPushButton("Save"); save.setObjectName("primary"); save.setDefault(True); save.clicked.connect(self.apply)
        b.addLayout(buttons(cancel, save))
    def fit_height(self):
        """Tall enough for most pages; the rest scroll within the screen."""
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        room = (scr.availableGeometry().height() if scr else 900) - 170 - SHADOW * 2
        self.stack.setFixedHeight(max(300, min(560, room)))
    def show_page(self, name):
        """Open a category by name (the sidebar follows)."""
        names = [n for n, _ in self.PAGES]
        if name in names: self.nav.setCurrentRow(names.index(name)); self.stack.setCurrentIndex(names.index(name))
    def page(self): return self.PAGES[self.stack.currentIndex()][0]
    def filter_pages(self, text):
        """Show only the categories that have a setting matching what's typed."""
        q = " ".join(text.lower().split()); first = None
        for i, (name, note) in enumerate(self.PAGES):
            hit = not q or q in name.lower() or q in note.lower() or q in self.page_text.get(name, "")
            self.nav.item(i).setHidden(not hit)
            if hit and first is None: first = i
        if first is not None and self.nav.item(self.nav.currentRow()).isHidden(): self.nav.setCurrentRow(first)
    @staticmethod
    def skills_note():
        n = skills.count(); return f"{n} saved" if n else "None yet"
    def forget_skills(self):
        if not question("Forget learned skills?", "Nebula will forget every how-to it has saved on this PC.", "Forget all"): return
        skills.forget(); self.skill_row.findChildren(QLabel)[1].setText(self.skills_note()); self.forget_btn.setEnabled(False)
    def show_update(self, u):
        self.check_btn.setText(f"Update to v{u.version}"); self.check_btn.setObjectName("primary"); self.check_btn.setStyleSheet(STYLE)
        try: self.check_btn.clicked.disconnect()
        except Exception: pass
        self.check_btn.clicked.connect(self.app.install_update)
    def full_box(self):
        try:
            cur = windows.searchbox_mode()
            if self.app.cfg.get("prev_searchbox") is None and cur is not None: self.app.cfg["prev_searchbox"] = int(cur)
            windows.set_searchbox_mode(2); settings.save(self.app.cfg); self.native.setEnabled(False); self.native.setText("Applied")
            self.app.tray.showMessage("Nebula Desk", "Windows Search now shows a search box. If it doesn't update, sign out or restart Explorer.")
        except Exception as e: warning("Couldn't change Windows Search", str(e))
    def pet_arrived(self):
        self.bar.companion_out=False; self.bar.absorb(); self.bar.refresh_status()
    def open_folder(self, path):
        from . import integrations
        try: Path(path).mkdir(parents=True, exist_ok=True); integrations.open_path(path)
        except Exception as e: warning("Couldn't open the folder", str(e))
    def open_workspace(self):
        from . import integrations
        self.open_folder(integrations.workspace())
    def erase(self):
        if not question("Erase your Nebula data?", "This forgets memories, recent conversation, reminders, routines, notes, the agent list and learned skills. "
                        "Settings, API keys and files agents saved in Documents stay. This can't be undone.", "Erase"): return
        try: self.app.erase_data()
        except Exception as e: warning("Couldn't erase everything", str(e)); return
        self.skill_row.findChildren(QLabel)[1].setText(self.skills_note()); self.forget_btn.setEnabled(False)
        warning("Erased", "Nebula has forgotten your data on this PC.")
    # -------------------------------------------------------- providers ---
    def find(self, pid): return next(p for p in self.profiles if p.id == pid)
    def key_for(self, pid):
        if pid not in self.keys: self.keys[pid] = settings.get_key(pid)
        self.saved_keys.setdefault(pid, self.keys[pid]); return self.keys[pid]
    AUTO = "Automatic"; SAME = "Same model"; NONE = "None (text only)"
    def show_profile(self, pid):
        p = self.find(pid); k = p.kind; self.cur = pid
        self.name_row.setVisible(k.custom); self.name_edit.setText(p.name)
        self.base_row.setVisible(k.custom or k.local); self.base_edit.setText(p.base or k.base)
        self.base_note.setText("Its OpenAI-compatible address, usually ending in /v1." + (f" {k.note}" if k.local else ""))
        key = self.key_for(pid); self.key.setText(key)
        self.key_row.setVisible(k.needs_key or k.custom); self.key.setPlaceholderText(k.hint or ("Optional" if not k.needs_key else ""))
        link = f'<a style="color:#c4b5fd;text-decoration:none" href="{k.keys}">Get a key ↗</a>' if k.keys else ""
        self.key_note.setText(("✓ Saved securely on this PC" if self.saved_keys.get(pid) else "Saved securely on this PC") + (" · " + link if link else ""))
        auto = bool(k.suggest) or pid == "groq"
        self.model.clear(); self.model.addItem(self.AUTO if auto else "", "")
        for m in self.listed.get(pid, []): self.model.addItem(m, m)
        if p.model: self.model.setCurrentText(p.model)
        else: self.model.setCurrentIndex(0)
        self.model.lineEdit().setPlaceholderText("Type a model, or press Load")
        self.model_note.setText((k.note + " " if k.note and not k.local else "") + ("“Automatic” picks a good model from your account." if auto else "Press Load to list the server's models."))
        self.vision_model.clear(); self.vision_model.addItem(self.SAME, ""); self.vision_model.addItem(self.NONE, "none")
        for m in self.listed.get(pid, []): self.vision_model.addItem(m, m)
        default_none = pid in ("deepseek",) and not p.vision
        if p.vision == "none" or default_none: self.vision_model.setCurrentIndex(1)
        elif p.vision: self.vision_model.setCurrentText(p.vision)
        else: self.vision_model.setCurrentIndex(0)
    def stash(self):
        p = self.find(self.cur); k = p.kind
        if k.custom: p.name = self.name_edit.text().strip()[:60] or "Custom"
        base = self.base_edit.text().strip().rstrip("/")
        p.base = base if k.custom or (k.local and base != k.base) else ""
        m = self.model.currentText().strip(); p.model = "" if m in (self.AUTO, "") else m
        v = self.vision_model.currentText().strip(); p.vision = "" if v in (self.SAME, "") else "none" if v == self.NONE else v
        self.keys[self.cur] = self.key.text().strip()
    def provider_changed(self, _):
        pid = self.prov.currentData()
        if not pid or pid == self.cur: return
        self.stash(); self.show_profile(pid)
    def add_custom(self):
        self.stash(); pid = providers.new_custom_id(self.profiles)
        p = providers.Profile(pid, "custom", f"Custom {pid.split('-')[-1]}"); self.profiles.append(p); self.keys[pid] = ""
        self.prov.blockSignals(True); self.prov.addItem(p.label, pid); self.prov.setCurrentIndex(self.prov.count() - 1); self.prov.blockSignals(False)
        self.show_profile(pid); self.base_edit.setFocus()
    def remove_custom(self):
        p = self.find(self.cur)
        if not p.kind.custom: return
        self.profiles.remove(p); self.keys[p.id] = ""; self.saved_keys.setdefault(p.id, settings.get_key(p.id))
        self.prov.blockSignals(True); self.prov.removeItem(self.prov.findData(p.id)); self.prov.setCurrentIndex(0); self.prov.blockSignals(False)
        self.show_profile(self.prov.currentData())
    def load_models(self):
        self.stash(); p = self.find(self.cur); bridge = getattr(self.app, "bridge", None)
        try: base = providers.check_base(p.url)
        except ValueError as e: self.model_note.setText(str(e)); return
        api = providers.Api(providers.Profile(**(p.to_dict() | dict(base=base))), self.keys.get(p.id, ""))
        self.model_note.setText("Loading models…"); pid = p.id
        def work():
            try: ids = providers.chat_models(Agent().models(api))
            except Exception as e: ids = str(e)[:200] or "Couldn't reach the server."
            if bridge: bridge.models_loaded.emit(pid, ids)
        threading.Thread(target=work, daemon=True).start()
    def models_loaded(self, pid, ids):
        if isinstance(ids, str):
            if pid == self.cur: self.model_note.setText(ids)
            return
        self.listed[pid] = ids
        if pid == self.cur:
            self.stash(); self.show_profile(pid)
            self.model_note.setText(f"{len(ids)} models available. " + ("Keep “Automatic” or pick one." if self.model.itemText(0) == self.AUTO else "Pick one."))
    # ----------------------------------------------------------- cursor ---
    def cursor_cfg(self):
        return {"cursor_style": self.cur_style.currentData() or "nebula", **self.colors}
    def cursor_preview(self, *_):
        cfg = self.cursor_cfg(); self.colors_box.setVisible(cfg["cursor_style"] == "custom")
        for b, k in ((self.fill_btn, "cursor_fill"), (self.outline_btn, "cursor_outline")):
            b.setStyleSheet(f"QPushButton {{ background: {self.colors[k]}; border: 1px solid rgba(255,255,255,.35); border-radius: 8px; }}")
        size = self.cursor_size.value()
        path = self.skin.text()
        try:
            frames = read_skin(path, size, first_frame_only=True)
        except Exception:
            frames = []
        self.skin_note.setVisible(bool(path and not frames))
        if frames:
            pm = frames[0][0]
        else:
            pm, _ = brand.render_cursor(size, self.devicePixelRatioF() or 1.0, cfg)
        self.cur_preview.setPixmap(pm)

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "skin_note"):
            self.cursor_preview()
        return handled
    def pick_color(self, key, title):
        from PySide6.QtWidgets import QColorDialog
        col = QColorDialog.getColor(QColor(self.colors[key]), self, title)
        if col.isValid(): self.colors[key] = col.name(); self.cursor_preview()
    def fill_voices(self, current):
        self.tts_voice.clear()
        for name, value in (self.speaker.choices() if self.speaker else [("Best available", "")]): self.tts_voice.addItem(name, value)
        self.tts_voice.setCurrentIndex(max(0, self.tts_voice.findData(current)))
    def refresh_voice(self, pct=0, error=""):
        if voice.installed():
            note, label, enabled = "Installed. It runs on this PC: free, offline, and no API usage.", "Installed", False
        elif getattr(self.app, "voice_downloading", False):
            note, label, enabled = f"Downloading… {pct}% of {voice.SIZE_MB} MB. You can close Settings meanwhile.", "Downloading…", False
        else:
            note, label, enabled = error or f"A human-sounding voice that runs on this PC. One-time {voice.SIZE_MB} MB download from Hugging Face.", "Download", True
        self.voice_note.setText(note); self.get_voice.setText(label); self.get_voice.setEnabled(enabled)
    def download_voice(self):
        self.app.download_voice(); self.refresh_voice()
    def voice_progress(self, pct): self.refresh_voice(pct)
    def voice_done(self, error):
        self.refresh_voice(error=error); self.fill_voices("" if not error else (self.tts_voice.currentData() or ""))
    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose cursor", "", "Cursor graphics (*.png *.jpg *.jpeg *.webp *.gif *.ico *.cur *.ani *.bmp);;All files (*)",
                                           options=QFileDialog.Option.DontUseNativeDialog)
        if p: self.skin.setText(p)
    def apply(self):
        c = self.app.cfg.copy(); self.stash()
        try:
            for p in self.profiles:
                if p.kind.custom or (p.kind.local and p.base):
                    try: p.base = providers.check_base(p.url)
                    except ValueError as e:
                        if p.kind.custom and not p.base and p.id != self.cur: continue
                        raise ValueError(f"{p.label}: {e}")
            c.update(providers=[p.to_dict() for p in self.profiles if not (p.kind.custom and not p.base)], provider=self.cur)
            skin_path = self.skin.text()
            try:
                frames = read_skin(skin_path, self.cursor_size.value())
            except Exception:
                if skin_path != self.app.cfg["cursor_path"]:
                    raise
                frames = []
            c.update(screen=self.vision_toggle.isChecked(), ocr=self.ocr.isChecked(), actions=self.actions.isChecked(), cursor_path=skin_path, trail=self.trail.isChecked(), **self.cursor_cfg(),
                     size=self.cursor_size.value(), speed=self.speed.value(), reduce_motion=self.reduce_motion.isChecked(), width=self.bar_width.value(),
                     pet_return=self.pet_return.isChecked(), pet_linger=self.pet_linger.value(),
                     mode=["auto", "manual", "floating"][self.mode.currentIndex()], startup=self.start.isChecked(), updates=self.updates.isChecked(),
                     web=self.web.isChecked(), controls=self.controls.isChecked(), learn=self.learn.isChecked(),
                     voice=self.voice.isChecked(), voice_send=self.voice_send.isChecked(), voice_lang=self.voice_lang.currentData() or "",
                     talk=self.talk.currentData() or "voice", tts_voice=self.tts_voice.currentData() or "", tts_rate=self.tts_rate.value(),
                     autopilot=self.autopilot.value(), guide=self.guide.isChecked(), draw=self.draw.isChecked(), screens=self.screens_mode.currentData() or "focus",
                     reply_style=self.reply_style.currentData() or "balanced", dictation=self.dictation.isChecked(), dictate_polish=self.dictate_polish.isChecked(),
                     pet_home=self.pet_home.currentData() or "bar", memory=self.memory_toggle.isChecked(), memory_auto=self.memory_auto.isChecked(),
                     agent_notify=self.agent_notify.isChecked(), usage_warn=self.usage_warn.isChecked(), email_app=self.email_app.currentData() or "default",
                     calendar_app=self.calendar_app.currentData() or "default")
            from . import integrations
            parent = self.notion_parent.text().strip()
            if parent and not integrations.notion_id(parent): raise ValueError("Notion page: paste the link to a Notion page (or its 32-character ID).")
            c["notion_parent"] = parent[:300]
            token = self.notion_token.text().strip()
            if token != self.notion_saved: settings.set_key(token, "notion")
            for pid, k in self.keys.items():
                if k != self.saved_keys.get(pid, settings.get_key(pid)): settings.set_key(k, pid)
            settings.startup(c["startup"]); settings.save(c)
        except Exception as e: warning("Settings not saved", str(e)); return
        self.app.cfg.update(c); self.app.load_provider(); self.app.cursor.reload(frames); self.app.sync_menu(); self.app.layout(); self.app.bar.place_mic()
        if hasattr(self.app,"apply_pet_presence"): self.app.apply_pet_presence()
        self.accept()


# ============================================================ controller ===

class Controller(QObject):
    def __init__(self, qt):
        super().__init__(); self.qt = qt; self.cfg = settings.load(); self.load_provider(); self.agent = Agent(); self.bridge = Bridge()
        self.busy = False; self.hidden = False; self.capturing = False; self.discover_busy = False; self.dialog = None; self.reply_dialog = None
        self.steps = []; self.total = 0; self.history = []; self.last_reply = ""; self.last_code = ""; self.capture_rect = None; self.capture_dpr = 1.0
        self.prev_fg = None; self.acting = False; self.clicked = False; self.apps = []; self.ticks = 0; self.shell_open = False; self.snipping = False; self.last_fg = 0
        self.status = ""; self.hovering = False; self.box = None
        self.pet_file = settings.ROOT / "companion.json"; self.pet = Companion.load(self.pet_file); self.pet_dialog = None
        self.pet_return_timer=QTimer(self); self.pet_return_timer.setSingleShot(True); self.pet_return_timer.timeout.connect(self.return_pet_now)
        self.round_id=0; self.round_cancel=threading.Event(); self.round_retried=False; self.round_policy=(False,False,False); self.round_active=False
        self.voice_stop = threading.Event(); self.voice_cancel = False; self.listening = False
        natural = voice.NaturalSpeaker(windows.WavePlayer) if windows.WIN else None
        self.speaker = voice.Voices(windows.Speaker(), natural); self.via_voice = False; self.voice_downloading = False; self.voice_tipped = False; self.talking = False; self.last_model = ""
        self.update = None; self.updating = False; self.notified_version = ""; self.settings_page = None
        # Walkthroughs, autopilot, drawing, memory, reminders and background agents.
        self.capture_rects = []; self.capture_screens = []; self.guide = None; self.guide_wait = None; self.auto = None; self.plan_done = None
        self.guide_wish = 0; self.round_acted = False; self.acted_step = None; self.round_screen = False; self.pending = ""; self.target_fg = None; self.allow = False
        self.apps_allowed = (); self.round_n = 0; self.last_step = ""; self.hub = None; self.usage_warned = {}; self.welcome = None; self.touring = None
        self.voice_mode = "ask"; self.voice_hold = threading.Event(); self.hold_vk = None; self.hold_since = 0.0; self.dictate_target = None
        self.memory = MEMORY; self.reminders = REMINDERS; self.routines = ROUTINES; self.notes_path = integrations.NOTES
        self.history = load_history()
        self.agents = Agents(self.api, lambda: self.cfg, lambda job, event: self.bridge.agent_event.emit(job.id, event))
        self.sketch = Sketchbook(self.cfg)
        self.cursor = Cursor(self.cfg)
        self.cursor.home = True   # Nebula starts tucked into the search bar
        self.bar = SearchBar(self.cfg); self.bar.sent.connect(self.submit); self.bar.chosen.connect(self.run_result); self.bar.mic.clicked.connect(lambda: self.voice())
        self.bar.reposition(); self.bar.flash_pet()
        self.refresh_pet()
        self.tray = QSystemTrayIcon(brand.app_icon(), self); self.tray.setToolTip(f"Nebula Desk {__version__}")
        def menu(parent=None, title=""):
            """A themed menu or submenu (frameless and see-through, so the rounded panel shows)."""
            sub = parent.addMenu(title) if parent else QMenu()
            sub.setWindowFlag(F.FramelessWindowHint, True); sub.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); sub.setStyleSheet(STYLE)
            return sub
        m = self.menu = menu()
        head = m.addAction(f"Nebula Desk {__version__}"); head.setEnabled(False)
        m.addAction("Ask Nebula\tCtrl+Alt+Space", self.focus_input)
        m.addAction("Talk to Nebula\tHold Ctrl+Alt+V", lambda: self.voice())
        m.addAction("Dictate into any app\tHold Ctrl+Alt+D", lambda: self.dictate())
        self.stop_action = m.addAction("Stop\tEsc", self.abort); self.stop_action.setEnabled(False)
        m.addSeparator()
        sub = self.assistant_menu = menu(m, "Assistant")
        self.vision = sub.addAction("Screen vision"); self.vision.setCheckable(True); self.vision.triggered.connect(self.toggle_vision)
        self.act_toggle = sub.addAction("Click and type when I ask"); self.act_toggle.setCheckable(True); self.act_toggle.triggered.connect(self.toggle_actions)
        self.draw_toggle = sub.addAction("Draw on my screen"); self.draw_toggle.setCheckable(True); self.draw_toggle.triggered.connect(lambda yes: self.set_option("draw", yes))
        self.talk_toggle = sub.addAction("Read replies aloud"); self.talk_toggle.setCheckable(True); self.talk_toggle.triggered.connect(lambda yes: self.set_option("talk", "always" if yes else "voice"))
        sub.addSeparator()
        self.provider_menu = menu(sub, "AI provider")
        self.provider_menu.aboutToShow.connect(self.fill_provider_menu)
        sub = self.companion_menu = menu(m, "Companion")
        self.follow_action = sub.addAction("Follow my cursor"); self.follow_action.setCheckable(True); self.follow_action.triggered.connect(self.set_follow_mode)
        self.pet_toggle = sub.addAction("Pet appearance"); self.pet_toggle.setCheckable(True); self.pet_toggle.setChecked(self.cfg.get("pet_mode",True)); self.pet_toggle.triggered.connect(self.set_pet_mode)
        sub.addAction("♥ Companion home…", self.open_pet)
        sub.addSeparator()
        sub.addAction("Show / hide Nebula", self.toggle)
        sub = self.hub_menu = menu(m, "Hub")
        self.hub_action = sub.addAction("Agents and routines…", lambda: self.open_hub("Agents"))
        sub.addAction("Reminders…", lambda: self.open_hub("Reminders"))
        sub.addAction("Notes…", lambda: self.open_hub("Notes"))
        sub.addAction("Memory…", lambda: self.open_hub("Memory"))
        sub = self.help_menu = menu(m, "Help")
        sub.addAction("Take the tour", self.tour)
        sub.addAction("What can Nebula do?", lambda: self.open_welcome())
        sub.addAction("Last reply / code", self.show_code)
        sub.addSeparator()
        self.update_action = sub.addAction("Check for updates", lambda: self.check_updates(manual=True))
        m.addSeparator()
        m.addAction("Settings…", self.open_settings)
        self.placement = m.addAction("Search: detecting…"); self.placement.setEnabled(False)
        m.addAction("Quit Nebula", self.quit)
        self.tray.setContextMenu(m); self.tray.activated.connect(self.activated); self.tray.messageClicked.connect(self.message_clicked)
        self.tray.show(); self.sync_menu()
        self.fallback_notified = False
        b = self.bridge
        b.result.connect(self.receive); b.progress.connect(self.progress); b.voice_level.connect(self.voice_level); b.voice_state.connect(self.voice_state); b.voice_text.connect(self.voice_text); b.voice_failed.connect(self.voice_failed); b.failed.connect(self.error); b.limited.connect(self.limited); b.discovered.connect(self.found)
        b.apps.connect(self.got_apps); b.acted.connect(self.action_done); b.round_event.connect(self.round_event)
        b.update_found.connect(self.update_found); b.update_progress.connect(self.update_progress); b.update_ready.connect(self.update_ready)
        b.voice_dl_progress.connect(self.voice_dl_progress); b.voice_dl_done.connect(self.voice_downloaded)
        b.agent_event.connect(self.agent_event); b.dictated.connect(self.dictated); b.notice.connect(self.notice)
        self.fast = QTimer(self); self.fast.timeout.connect(self.frame); self.fast.start(16)
        self.schedule_timer = QTimer(self); self.schedule_timer.timeout.connect(self.check_schedules); self.schedule_timer.start(10000)
        QTimer.singleShot(4000, self.check_schedules)
        self.timer = QTimer(self); self.timer.timeout.connect(self.layout); self.timer.start(250)
        self.discovery = QTimer(self); self.discovery.timeout.connect(self.discover); self.discovery.start(2500); self.discover()
        self.index_timer = QTimer(self); self.index_timer.timeout.connect(self.index_apps); self.index_timer.start(15 * 60 * 1000); self.index_apps()
        self.update_timer = QTimer(self); self.update_timer.timeout.connect(self.check_updates); self.update_timer.start(6 * 3600 * 1000)
        QTimer.singleShot(20000, self.check_updates)
        self.hotkey = Hotkey({windows.HOTKEY_ASK: self.focus_input, windows.HOTKEY_VOICE: lambda: self.voice(hold=windows.VK_V),
                              windows.HOTKEY_DICTATE: lambda: self.dictate(hold=windows.VK_D)}); qt.installNativeEventFilter(self.hotkey)
        self.hotkey_ok = windows.register(self.bar.winId()) if windows.WIN else False
        self.voice_key_ok = windows.register(self.bar.winId(), windows.HOTKEY_VOICE, windows.VK_V) if windows.WIN else False
        self.dictate_key_ok = windows.register(self.bar.winId(), windows.HOTKEY_DICTATE, windows.VK_D) if windows.WIN else False
        QTimer.singleShot(1500, self.first_run)
        if not self.api().ready(): QTimer.singleShot(400, lambda: self.tray.showMessage("Welcome to Nebula Desk", "Right-click the tray icon → Settings to add an API key (Groq's is free). It's saved securely on this PC.", brand.app_icon()))
    def sync_menu(self):
        self.vision.setChecked(self.cfg["screen"]); self.act_toggle.setChecked(self.cfg["actions"])
        self.follow_action.setChecked(self.cfg.get("pet_home") == "cursor")
        self.draw_toggle.setChecked(self.cfg.get("draw", True)); self.talk_toggle.setChecked(self.cfg.get("talk", "voice") == "always")
        self.pet_toggle.setChecked(self.cfg.get("pet_mode", True))
    def set_option(self, key, value):
        """Change one simple setting from the menu or by asking Nebula."""
        self.cfg[key] = value
        try: settings.save(self.cfg)
        except OSError: pass
        self.sync_menu()
    def self_snapshot(self):
        """How Nebula is set up right now, for questions about itself."""
        c = self.cfg
        return dict(version=__version__, follow_cursor=c.get("pet_home") == "cursor", screen_vision=bool(c["screen"]), click_and_type=bool(c["actions"]),
                    draw=bool(c.get("draw", True)), read_aloud=c.get("talk", "voice") == "always", talk_to_nebula=bool(c.get("voice", True)),
                    reply_style=c.get("reply_style", "balanced"), memory=bool(c.get("memory", True)), pet=bool(c.get("pet_mode", True)),
                    walkthroughs=bool(c.get("guide", True)), web_search=bool(c.get("web", True)), provider=self.api().name)
    def change_self(self, kind, value):
        """One change to Nebula's own settings. The companion settles into its
        new place once the current reply is done."""
        if kind == "follow": self.set_option("pet_home", "cursor" if value else "bar")
        elif kind == "vision": self.set_option("screen", bool(value))
        elif kind == "actions": self.set_option("actions", bool(value))
        elif kind == "draw": self.set_option("draw", bool(value))
        elif kind == "read_aloud": self.set_option("talk", "always" if value else "voice")
        elif kind == "style" and value in ("brief", "balanced", "detailed"): self.set_option("reply_style", value)
    def open_self(self, what):
        where, page = what if isinstance(what, tuple) else (what, None)
        if where == "settings": self.open_settings(page)
        elif where == "hub": self.open_hub(page or "Agents")
        elif where == "tour": self.tour()
        elif where == "companion": self.open_pet()
        elif where == "updates": self.check_updates(manual=True)
    def apply_self(self, changes):
        """Changes the model made because the user asked it to. Turning screen
        vision on still asks the user; windows open once the reply is done."""
        for ch in changes:
            if "set" in ch:
                if ch["set"] == "vision" and ch.get("on"): self.when_idle(lambda: self.cfg["screen"] or self.toggle_vision(True))
                else: self.change_self(ch["set"], ch.get("on", ch.get("value")))
            else:
                target = (ch["open"], ch.get("page")) if ch["open"] in ("settings", "hub") else ch["open"]
                self.when_idle(lambda target=target: self.open_self(target))
    def when_idle(self, fn, tries=0):
        if self.busy or self.listening:
            if tries < 60: QTimer.singleShot(500, lambda: self.when_idle(fn, tries + 1))
            return
        fn()
    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger: self.open_pet()

    # ------------------------------------------------------------ pet ---
    def refresh_pet(self):
        self.cursor.pet_palette = self.pet.palette; self.bar.pet_palette = self.pet.palette
        self.cursor.update(); self.bar.update()
        if self.pet_dialog: self.pet_dialog.refresh()
    def save_pet(self):
        try: self.pet.save(self.pet_file)
        except OSError as e:
            if hasattr(self,"tray"): self.tray.showMessage("Companion progress",f"Could not save progress: {e}")
        self.refresh_pet()
    def set_pet_mode(self,enabled):
        self.cfg["pet_mode"]=bool(enabled)
        try: settings.save(self.cfg)
        except OSError as e: self.tray.showMessage("Companion settings",str(e))
        if hasattr(self,"pet_toggle"): self.pet_toggle.setChecked(bool(enabled))
        if enabled: self.bar.flash_pet()
        self.refresh_pet(); self.apply_pet_presence()
    def open_pet(self):
        if self.pet_dialog and self.pet_dialog.isVisible():
            self.pet_dialog.hide(); return
        if not self.pet_dialog: self.pet_dialog=PetHome(self)
        self.pet_dialog.refresh(); self.bar.flash_pet(); self.pet_dialog.open_at(self.tray.geometry())
    def toggle_pet_presence(self):
        if self.busy or self.listening or self.capturing or self.hidden: return
        self.pet_return_timer.stop()
        if self.cursor.isVisible() and not self.cursor.home:
            self.return_pet_now(force=True); return
        self.out(lambda:self.cursor.go(self.hover_point(),self.retreat))
    def apply_pet_presence(self):
        if self.busy or self.hidden or self.listening or self.capturing: return
        self.pet_return_timer.stop()
        if self.cfg.get("pet_home") == "cursor": self.companion_follow(); return
        self.cursor.set_follow(None)
        if self.cursor.isVisible() and not self.cursor.home and not self.cursor.bubble.isVisible(): self.retreat()
    def following(self): return self.cfg.get("pet_home") == "cursor"
    def set_follow_mode(self, yes):
        self.cfg["pet_home"] = "cursor" if yes else "bar"
        try: settings.save(self.cfg)
        except OSError: pass
        self.sync_menu(); self.apply_pet_presence()
        if not yes and not self.busy and self.cursor.isVisible() and not self.cursor.home: self.return_pet_now(force=True)
    def cancel_homecoming(self):
        """Stop a flight back into the bar, so the companion doesn't vanish on landing."""
        c = self.cursor
        if c.flight and c.flight.get("home"):
            c.reset_motion(); c.scale = 1.0; c.spin = 0.0; c.home = False; c.wake(); c.update()
    def cursor_spot(self):
        """Where Nebula sits next to the mouse: below-right, flipping near screen edges."""
        pos = QCursor.pos(); scr = QGuiApplication.screenAt(pos) or self.qt.primaryScreen(); g = scr.availableGeometry()
        x, y = follow_target((pos.x(), pos.y()), (g.x(), g.y(), g.width(), g.height()), (24, 26), (60, 50))
        return QPointF(x, y)
    def companion_follow(self):
        """'Next to my cursor' mode: Nebula tags along with the mouse while idle."""
        if not self.cfg.get("pet_home") == "cursor" or self.busy or self.hidden or self.capturing or self.shell_open: return False
        c = self.cursor; self.pet_return_timer.stop(); c.pet_mood = ""; self.cancel_homecoming()
        if c.home or not c.isVisible():
            self.bar.companion_out = True; self.bar.refresh_status(); c.spawn(self.cursor_spot())
        c.set_follow(self.cursor_spot); return True
    def pet_care(self,kind):
        if self.busy or self.hidden or self.listening or self.capturing: return "Let me finish what I am doing first."
        if not self.cfg.get("pet_mode",True): self.set_pet_mode(True)
        self.pet_return_timer.stop()
        message=self.pet.care(kind); self.save_pet(); self.cursor.clear(); self.cursor.pet_mood={"pet":"happy","feed":"feed","play":"play"}[kind]
        self.bar.pet_awake=True; self.bar.flash_pet(); self.talk_mode(False)
        def done():
            self.cursor.pet_mood=""; self.bar.pet_awake=False; self.bar.update(); self.finish(); self.retreat()
        def cheer():
            if not self.cfg.get("reduce_motion"): self.cursor.burst(self.cursor.tipf,18,125,colors=("#f9a8d4","#c4b5fd","#fde68a"))
            self.cursor.message(message,done,hold=3000,badge="Companion")
        self.busy=True; self.bar.busy(True); self.stop_action.setEnabled(True)
        def arrive():
            if kind=="play":
                point=self.hover_point(); scr=QGuiApplication.screenAt(point) or self.qt.primaryScreen(); g=scr.availableGeometry()
                x=max(g.left()+35,min(g.right()-40,point.x()+110)); y=max(g.top()+35,min(g.bottom()-40,point.y()-70))
                self.cursor.go((x,y),lambda:self.cursor.go(point,cheer))
            else: cheer()
        self.out(lambda:self.cursor.go(self.hover_point(),arrive)); return message

    # ------------------------------------------------------------ loops ---
    def frame(self):
        """16 ms: follow taskbar slides; Esc stops actions, walkthroughs and autopilot;
        watch hold-to-talk keys and the user's clicks during a walkthrough."""
        if self.touring and windows.escape_down(): self.end_tour(skipped=True)
        if self.busy and (self.acting or self.bar.retrying or self.guide or self.auto) and windows.escape_down():
            self.abort("Okay, I stopped the walkthrough." if self.guide else "Stopped. You pressed Esc.")
        if self.listening and windows.escape_down(): self.voice_cancel = True; self.voice_stop.set()
        if self.listening and self.hold_vk and not windows.key_down(self.hold_vk):
            # Let go of the hotkey: a quick tap keeps listening until a pause; a hold sends now.
            if time.monotonic() - self.hold_since >= .35: self.voice_stop.set()
            self.hold_vk = None; self.voice_hold.clear()
        if self.guide_wait: self.watch_user()
        c = self.cursor
        if c.follow and self.cfg.get("reduce_motion") and c.isVisible() and not c.home and not c.flight:
            spot = c.follow()
            if spot is not None and spot.toPoint() != c.tip(): c.place(spot)
        if self.talking and not self.busy and self.speaker.speaking() and windows.escape_down(): self.speaker.stop()
        fg = windows.foreground_raw()
        if fg != self.last_fg: self.last_fg = fg; self.check_shell()   # react to Start or a snip within a frame
        if self.hidden or self.capturing or self.shell_open: return
        self.bar.track()
    def check_shell(self):
        """Step aside for Start/Search and for screenshot overlays: hide the bar
        and stop re-raising Nebula's windows, so the dimmed snip overlay sits on
        top and the frozen image underneath is what gets captured."""
        self.snipping = windows.capture_overlay()
        self.shell_open = self.snipping or windows.shell_search_active()
        if self.shell_open: self.bar.hide(); self.bar.popup.hide(); self.bar.state = None
        return self.shell_open
    def layout(self):
        fg = windows.foreground()
        if fg: self.prev_fg = fg; self.bar.return_to = fg
        if self.hidden or self.capturing: return
        self.ticks += 1
        if self.ticks % 8 == 0: self.bar.set_theme(windows.system_dark())
        # Never compete with Start/Search or a screenshot overlay.
        if self.check_shell(): return
        if self.cursor.isVisible() and windows.WIN: windows.keep_above(int(self.cursor.winId()))
        self.bar.reposition()
        text = ("Search: adopted Windows Search" if self.bar.anchored else "Search: " + {"manual": "manual", "floating": "floating", "auto": "floating (Search not found)"}[self.cfg["mode"]])
        if self.bar.hidden_by_taskbar: text += " · taskbar hidden"
        self.placement.setText(text)
    def discover(self):
        if self.discover_busy or self.capturing: return
        self.discover_busy = True
        def work():
            try:
                before = windows.taskbar(); result = windows.search_rect(); after = windows.taskbar()
                settled = before == after and visible_fraction(after, windows.monitor_for(after)) > .999
                self.bridge.discovered.emit((result if before == after else None, after, settled))
            except Exception: self.bridge.discovered.emit((None, None, False))
        threading.Thread(target=work, daemon=True).start()
    def found(self, r):
        self.discover_busy = False
        rect, bar, settled = r
        # Mid-slide or auto-hidden reads are unreliable: keep the last good
        # bounds unless the taskbar is fully shown and Search is truly gone.
        if rect or settled: self.bar.search, self.bar.search_bar = rect, bar
        self.layout()
        if self.cfg["mode"] == "auto" and not self.bar.search and not self.fallback_notified:
            self.fallback_notified = True
            self.tray.showMessage("Nebula Desk", "Windows Search isn't on the taskbar, so Nebula is floating above it. Settings → Windows Search style → Use search box to adopt it.")
    def index_apps(self):
        if not windows.WIN: return
        def work():
            try: self.bridge.apps.emit((windows.start_apps(), windows.start_menu_links()))
            except Exception: pass
        threading.Thread(target=work, daemon=True).start()
    def got_apps(self, data):
        apps, links = data; self.apps = apps; self.bar.apps = apps; self.bar.popup.links = links; self.bar.popup.icons.clear()

    # ------------------------------------------------ Nebula comes & goes ---
    def home(self): return QPointF(self.bar.home_point())
    def hover_point(self):
        """Just above (or below) the bar, where Nebula waits while thinking
        (or beside the mouse, when it lives next to the cursor)."""
        if self.cfg.get("pet_home") == "cursor" or self.voice_mode == "dictate" and self.listening:
            p = self.cursor_spot(); return QPoint(int(p.x()), int(p.y()))
        h = self.bar.home_point(); scr = QGuiApplication.screenAt(h) or self.qt.primaryScreen(); g = scr.availableGeometry()
        below = h.y() < g.center().y()
        x = max(g.left() + 40, min(g.right() - 340, h.x() + 30)); y = h.y() + (96 if below else -116)
        return QPoint(x, max(g.top() + 40, min(g.bottom() - 60, y)))
    def out(self, then):
        """Wake the companion and cancel an old scheduled or in-flight return."""
        self.pet_return_timer.stop()
        c = self.cursor
        self.bar.companion_out=True; self.bar.refresh_status()
        if c.flight and c.flight.get("home"):
            c.reset_motion(); c.scale=1.0; c.spin=0.0; c.home=False; c.wake(); c.update()
        c.set_follow(None)
        if c.home or not c.isVisible():
            if self.cfg.get("pet_home") == "cursor": c.spawn(self.cursor_spot(), then)
            else: self.bar.absorb(); c.spawn(self.bar.home_point(), then)
        else: then()
    def retreat(self):
        """Leave the pet on screen after the speech card has gone."""
        if self.busy or self.hidden: return
        self.talk_mode(False)
        self.pet_return_timer.stop()
        if self.cfg.get("pet_home") == "cursor": self.companion_follow(); return
        if not self.cursor.isVisible() or self.cursor.home: return
        if self.cfg.get("pet_mode",True):
            self.cursor.pet_mood="happy"; self.cursor.update()
            if not self.cfg.get("pet_return",True): return
            delay=max(0,min(120,int(self.cfg.get("pet_linger",8))))
            if delay: self.pet_return_timer.start(delay*1000); return
        self.return_pet_now(force=True)
    def return_pet_now(self,force=False):
        if self.busy or self.hidden or self.capturing or self.listening or self.cursor.bubble.isVisible():
            if not force and self.listening and self.cfg.get("pet_return",True): self.pet_return_timer.start(1000)
            return
        if not force and not self.cfg.get("pet_return",True): return
        self.pet_return_timer.stop()
        if self.cfg.get("pet_home") == "cursor" and not force: self.companion_follow(); return
        self.cursor.set_follow(None); self.cursor.pet_mood=""; self.cursor.go_home(self.home,self.pet_arrived)
    # -------------------------------------------------------- providers ---
    def load_provider(self):
        """Profiles from settings and the active one's key."""
        self.profiles = providers.load(self.cfg.get("providers"))
        if not any(p.id == self.cfg.get("provider") for p in self.profiles): self.cfg["provider"] = "groq"
        self.key = settings.get_key(self.cfg["provider"]); groq.active["name"] = self.profile().label
    def profile(self):
        return next((p for p in self.profiles if p.id == self.cfg.get("provider")), self.profiles[0])
    def api(self):
        return providers.Api(self.profile(), self.key)
    def stt_api(self):
        """Who transcribes speech: the active provider if it can, else a saved Groq or OpenAI key."""
        api = self.api()
        if api.profile.kind.stt and api.ready(): return api
        for pid in ("groq", "openai"):
            k = settings.get_key(pid)
            if k: return providers.Api(next(p for p in self.profiles if p.id == pid), k)
        return None
    def fill_provider_menu(self):
        m = self.provider_menu; m.clear(); current = self.cfg.get("provider")
        for p in self.profiles:
            set_up = settings.get_key(p.id) if p.kind.needs_key else (p.model or p.base) if p.kind.local else p.url
            if p.id != current and not set_up: continue   # only providers the user has set up
            a = m.addAction(p.label); a.setCheckable(True); a.setChecked(p.id == current); a.triggered.connect(lambda _=False, pid=p.id: self.switch_provider(pid))
        m.addSeparator(); m.addAction("Set up providers…", self.open_settings)
    def switch_provider(self, pid):
        if self.busy or pid == self.cfg.get("provider"): return
        self.cfg["provider"] = pid
        try: settings.save(self.cfg)
        except OSError: pass
        self.load_provider(); self.history.clear(); self.bar.cool_until = 0; self.bar.set_placeholder()   # another provider has its own limit
        self.toast(f"Now using {self.api().name}" + (f" · {self.profile().model}" if self.profile().model else ""))
    def talk_mode(self, via_voice):
        """Talk back when the user spoke to Nebula (or always, if chosen)."""
        mode = self.cfg.get("talk", "voice")
        self.talking = mode == "always" or (mode == "voice" and via_voice)
        c = self.cfg
        lang = c.get("voice_lang") or "en"
        self.cursor.say = (lambda t: self.speaker.speak(speakable(t), c.get("tts_voice", ""), c.get("tts_rate", 0), lang)) if self.talking else None
        self.cursor.saying = self.speaker.speaking if self.talking else None
        if self.talking and windows.WIN and not self.voice_tipped and not voice.installed() and getattr(self, "tray", None):
            self.voice_tipped = True
            self.tray.showMessage("Nebula Desk", "Want Nebula to sound more human? Settings → Voice → Natural voice → Download (free, runs on this PC).")

    # --------------------------------------------------------- commands ---
    def focus_input(self):
        if self.capturing: return
        if self.hidden: self.hidden = False; self.bar.state = None
        self.bar.reposition(); self.bar.focus_input()
    # ------------------------------------------------------------ voice ---
    def voice(self, hold=None):
        """Talk to Nebula. Hold Ctrl+Alt+V while speaking and let go to send, or
        tap it (or click the mic) and Nebula stops when you pause; tap again or
        Esc to finish. Audio is recorded only while listening."""
        self.listen("ask", hold)
    def dictate(self, hold=None):
        """Hold Ctrl+Alt+D and speak: Nebula types what you said into the app
        you're in. Nothing goes to the assistant; text is only transcribed."""
        if self.listening: self.voice_stop.set(); return
        if not self.cfg.get("dictation", True): self.toast("Dictation is off. Turn it on in Settings → Voice."); return
        target = windows.foreground() if windows.WIN else None
        if windows.WIN and not target:
            self.toast("Click into the app you want to type in, then hold Ctrl+Alt+D and speak."); return
        self.dictate_target = target; self.listen("dictate", hold)
    def listen(self, mode, hold=None):
        if self.listening: self.voice_stop.set(); return   # second press: finish now
        self.speaker.stop()                                 # never record Nebula's own voice
        if self.busy or self.capturing: return
        if mode == "ask": usage.begin()
        if not self.cfg.get("voice", True) and mode == "ask": self.toast("Voice input is off. Turn it on in Settings → Voice."); return
        stt = self.stt_api()
        if not stt: self.toast(f"Voice input needs a Groq or OpenAI key ({self.api().name} can't transcribe speech). Add one in Settings → AI provider."); return
        if mode == "ask" and self.cfg.get("talk", "voice") != "off": self.speaker.warm()   # load the voice while the user talks
        if self.hidden: self.hidden = False; self.bar.state = None; self.layout()
        self.voice_mode = mode; self.hold_vk = hold; self.hold_since = time.monotonic()
        if hold: self.voice_hold.set()
        else: self.voice_hold.clear()
        self.listening = True; self.voice_cancel = False; self.voice_stop.clear(); self.pet_return_timer.stop()
        if mode == "ask": self.bar.set_listening("listening"); self.bar.flash_pet()
        # The companion comes to the mouse and shows a live waveform while it listens.
        c = self.cursor; c.clear(); c.set_state("listening"); self.cancel_homecoming()
        if c.home or not c.isVisible():
            self.bar.companion_out = True; self.bar.refresh_status(); c.spawn(self.cursor_spot())
        c.set_follow(self.cursor_spot)
        lang = self.cfg.get("voice_lang") or None; b = self.bridge; stop = self.voice_stop; held = self.voice_hold
        polish = bool(mode == "dictate" and self.cfg.get("dictate_polish")); api = self.api(); target = self.dictate_target
        def work():
            from .core import VoiceGate, pcm_rms, wav_bytes
            gate = VoiceGate(end=2.2, limit=120.0) if mode == "dictate" else VoiceGate()
            mic = None; pcm = bytearray(); secs = 0.0; deliver = b.voice_text.emit if mode == "ask" else (lambda t: b.dictated.emit(t, ""))
            fail = b.voice_failed.emit if mode == "ask" else (lambda m: b.dictated.emit("", m))
            try:
                mic = windows.Microphone(); mic.start()
                state = "waiting"
                # While the hotkey is held, keep recording through pauses (up to two minutes).
                while not stop.is_set() and (held.is_set() and secs < 120 or state not in ("done", "silent")):
                    for chunk in mic.read():
                        pcm += chunk; secs += len(chunk) / 32000; rms = pcm_rms(chunk); state = gate.feed(rms, len(chunk) / 32000)
                        b.voice_level.emit(gate.level(rms))
                    time.sleep(.03)
                mic.stop(); mic = None
                if self.voice_cancel: deliver(""); return
                if not gate.spoke and (state == "silent" or hold):
                    fail("I didn't hear anything. Check your microphone, or Settings → Privacy & security → Microphone."); return
                if len(pcm) < 16000: deliver(""); return   # under half a second: treat as cancelled
                b.voice_state.emit("transcribing")
                text = self.agent.transcribe(stt, wav_bytes(bytes(pcm)), lang)
                if mode == "ask": deliver(text); return
                text = clean_dictation(text)
                if text and polish:
                    try: text = self.agent.polish(api, text)
                    except Exception: pass   # type what was said rather than nothing
                if not text: deliver(""); return
                if not windows.WIN: deliver(text); return
                windows.wait_keys_up()   # Ctrl/Alt still held would turn letters into shortcuts
                try:
                    windows.type_text(text, stop=windows.escape_down, target=target)
                    b.dictated.emit(text, "")
                except Exception as e: b.dictated.emit(text, "!" + (str(e)[:200] or "Typing failed."))
            except RateLimited as e: fail(f"{stt.name}'s limit is used up. Try again in {fmt_wait(e.wait)}.")
            except Exception as e: fail(str(e)[:300] or "Voice input failed.")
            finally:
                if mic: mic.stop()
        threading.Thread(target=work, daemon=True).start()
    def voice_level(self, level):
        if not self.listening: return
        if self.bar.listening == "listening": self.bar.mic.set_state("listening", level)
        self.cursor.listen(level)
    def voice_state(self, state):
        if self.voice_mode == "ask": self.bar.set_listening(state)
        if state == "transcribing": self.cursor.set_state("thinking")
    def stop_listening_ui(self):
        self.listening = False; self.hold_vk = None; self.voice_hold.clear(); self.bar.set_listening("")
        self.cursor.set_follow(None); self.cursor.set_state("idle")
    def dictated(self, text, err):
        """Dictation finished: typed, or (if the window changed) left on the clipboard."""
        self.stop_listening_ui(); self.dictate_target = None
        if err.startswith("!"):
            self.qt.clipboard().setText(text); self.toast(err[1:] + " Your words are on the clipboard: press Ctrl+V to paste them.", hold=3800); return
        if err: self.toast(err, hold=3400); return
        if text and not windows.WIN: self.qt.clipboard().setText(text); self.toast("Copied what you said.")
        if not self.busy and self.cursor.isVisible() and not self.cursor.home:
            if text and not self.cfg.get("reduce_motion"): self.cursor.burst(self.cursor.tipf, 8, 120)
            self.retreat()
    def voice_text(self, text):
        self.stop_listening_ui()
        if not text:
            if not self.busy and self.cursor.isVisible() and not self.cursor.home: self.retreat()
            return
        self.via_voice = True; self.bar.reposition(); self.bar.focus_input(); self.bar.entry.setText(text)
        if self.cfg.get("voice_send", True): QTimer.singleShot(150, self.bar.submit)   # same routing as typing + Enter
        elif not self.busy and self.cursor.isVisible() and not self.cursor.home: self.retreat()
    def voice_failed(self, msg):
        self.stop_listening_ui(); self.talk_mode(True); self.toast(msg, hold=3600)
    def run_result(self, r):
        self.talk_mode(self.via_voice); self.via_voice = False
        try:
            if r.kind == "app": windows.launch(r.payload); self.toast(f"Opening {r.title}")
            elif r.kind == "setting": windows.open_uri(r.payload); self.toast(f"Opening {r.title} settings")
            elif r.kind == "calc": self.qt.clipboard().setText(str(r.payload).replace(",", "")); self.toast(f"{r.subtitle} = {r.payload}  ·  copied")
            elif r.kind == "web": QDesktopServices.openUrl(QUrl("https://www.bing.com/search?q=" + quote_plus(r.payload)))
            elif r.kind == "agent":
                err = self.start_agent(r.payload)
                self.toast(err or "On it in the background. I'll tell you when it's done.", hold=2400 if not err else 3200)
            elif r.kind == "windows":
                self.bar.entry.clearFocus(); self.bar.popup.hide()
                threading.Thread(target=windows.open_native_search, args=(r.payload,), daemon=True).start()
        except Exception as e: self.toast(f"Couldn't open that: {e}")
    def toast(self, text, hold=1500):
        if self.busy or self.hidden: return
        self.cursor.clear()
        self.out(lambda: self.cursor.go(self.hover_point(), lambda: self.cursor.message(text, self.retreat, hold=hold)))
    def open_settings(self, page=None):
        if self.busy: return
        if not page and not self.api().ready(): page = "AI provider"   # nothing works until there's a key
        if self.dialog:
            if page: self.dialog.show_page(page)
            self.dialog.raise_(); self.dialog.activateWindow(); return
        self.dialog = Preferences(self, page or self.settings_page); self.dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); self.dialog.finished.connect(self.prefs_closed)
        self.dialog.show(); self.dialog.raise_(); self.dialog.activateWindow()
    def prefs_closed(self, _):
        if self.dialog: self.settings_page = self.dialog.page()
        self.dialog = None; self.sync_menu()
    def toggle_vision(self, yes):
        if self.busy: self.sync_menu(); return
        if yes: yes = question("Turn on screen vision?", "Each prompt you send will include a screenshot of the current monitor and detected text, sent to your AI provider. Nothing is captured while idle.", "Turn on")
        self.cfg["screen"] = yes; self.sync_menu(); settings.save(self.cfg)
    def toggle_actions(self, yes):
        self.cfg["actions"] = yes; self.sync_menu(); settings.save(self.cfg)
    def toggle(self):
        if self.busy: return
        self.hidden = not self.hidden
        if self.hidden:
            self.pet_return_timer.stop(); self.cursor.clear(); self.cursor.set_follow(None); self.cursor.reset_motion(); self.cursor.hide(); self.cursor.home = True; self.bar.companion_out=False; self.bar.refresh_status(); self.bar.hide(); self.bar.popup.hide()
            self.sketch.hide_now()
            if self.pet_dialog: self.pet_dialog.hide()
        else: self.bar.state = None; self.layout(); self.companion_follow()

    # -------------------------------------------------------- AI round ---
    def submit(self, prompt):
        if self.busy or self.listening: return
        self.pet_return_timer.stop()
        if self.local_command(prompt): return
        cmd=self_command(prompt)
        local=about_reply(cmd[1]) if cmd and cmd[0]=="about" else (smalltalk_reply(prompt),) if smalltalk_reply(prompt) else None
        if not local and not self.api().ready(): self.bar.entry.setText(prompt); self.open_settings(); return
        if not self.via_voice: usage.begin()
        self.speaker.stop(); self.talk_mode(self.via_voice); self.via_voice = False
        if self.talking: self.speaker.warm()
        self.round_cancel.set(); self.round_cancel=threading.Event(); self.round_id+=1; self.round_active=True; self.round_retried=False
        self.pending=prompt; self.steps=[]; self.box=None; self.busy=True; self.bar.busy(True); self.cursor.clear(); self.capture_rect=None; self.stop_action.setEnabled(True)
        self.sketch.clear(); self.capture_rects=[]; self.round_n=1; self.plan_done=None; self.guide=None; self.guide_wait=None; self.auto=None
        self.round_policy=request_policy(prompt,self.history)
        self.allow=bool(self.cfg["actions"] and wants_action(prompt)); self.target_fg=self.prev_fg
        if self.allow and self.cfg.get("autopilot",3)>0: self.auto=dict(goal=prompt,actions_done=[])
        self.guide_wish=wants_guide(prompt) if self.cfg.get("guide",True) and self.cfg["screen"] and not self.allow else 0
        self.apps_allowed=app_intents(prompt)
        self.capture_screens=self.capture_targets(); self.capture_screen=self.capture_screens[0]
        if local:
            self.allow=False; self.auto=None; self.guide_wish=0
            self.receive(Plan(tuple(Step(t) for t in local)), "Local companion", ""); return
        self.status="Thinking…"; self.hovering=False
        screen,_,_=self.round_policy
        if self.guide_wish==2: screen=True   # "walk me through…" always needs to see the screen
        if screen is None and (self.cfg["screen"] or self.cfg["controls"]):
            token=self.round_id; cancel=self.round_cancel; api=self.api(); hist=tuple(self.history)
            self.show_thinking()
            def route():
                try:
                    with retry_scope(cancel,lambda wait,n:self.emit_round(token,"retry",(wait,n))):
                        needed=self.agent.needs_screen(api,prompt,hist)
                    self.emit_round(token,"route",needed)
                except RequestCancelled: pass
                except RateLimited as e: self.emit_round(token,"limit",e.wait)
                except Exception: self.emit_round(token,"route",False)
            threading.Thread(target=route,daemon=True).start()
        else: self.route_ready(bool(screen))
    def emit_round(self,token,kind,payload):
        self.bridge.round_event.emit((token,kind,payload))
    def round_event(self,event):
        token,kind,payload=event
        if token!=self.round_id or self.round_cancel.is_set() or not self.round_active or not self.busy: return
        if kind=="route": self.route_ready(payload)
        elif kind=="retry": self.retry_state(*payload)
        elif kind=="progress": self.progress(payload)
        elif kind=="result":
            plan,model,note,box=payload; self.box=box
            # Do not execute stale clicks or keystrokes after a long reset if the
            # foreground app changed. Answer normally, but ask for a fresh action.
            if self.round_retried and self.allow and self.target_fg and windows.foreground()!=self.target_fg:
                from .core import allowed_actions
                plan=allowed_actions(plan,False); note="The active window changed while waiting. Ask again before I perform actions."
            self.receive(plan,model,note)
        elif kind=="limit": self.limited(payload)
        elif kind=="error": self.error(payload)
    def retry_state(self,wait,attempt):
        if wait:
            self.round_retried=True; self.bar.retrying=True; self.bar.cooldown(wait); self.bar.refresh_status()
            self.cursor.pet_mood="waiting"; self.cursor.update()
            self.progress(f"Resting for {fmt_wait(wait)}. I'll resume automatically. Esc cancels.")
        else:
            self.bar.retrying=False; self.bar.cool_until=0.0; self.bar.cool_timer.stop(); self.bar.set_placeholder(); self.bar.refresh_status(); self.bar.update()
            self.cursor.pet_mood=""; self.cursor.update(); self.progress("Awake again — continuing…")
    def show_thinking(self):
        def thinking():
            if not self.busy or self.steps: return
            self.hovering=True; self.cursor.set_state("thinking"); self.cursor.message(self.status,persistent=True)
        self.out(lambda:(self.cursor.set_state("thinking"),self.cursor.go(self.hover_point(),thinking)))
    def capture_targets(self):
        """Screens to look at: the one under the mouse first, then (if chosen) the others."""
        first=QGuiApplication.screenAt(QCursor.pos()) or self.qt.primaryScreen()
        if self.cfg.get("screens")!="all": return [first]
        return [first]+[sc for sc in QGuiApplication.screens() if sc is not first][:3]
    def route_ready(self,screen):
        if not self.busy or self.round_cancel.is_set(): return
        self.round_screen=bool(screen)
        if self.guide_wish and screen and self.cfg["screen"] and not self.guide:
            self.guide=dict(goal=self.pending,done_steps=[])   # a how-to about the screen becomes a walkthrough
        if screen and self.cfg["screen"]:
            self.capturing=True
            self.cursor.clear(); self.cursor.set_follow(None); self.cursor.reset_motion(); self.cursor.hide(); self.cursor.home=True; self.cursor.bubble.hide(); self.bar.popup.hide()
            self.sketch.hide_now()   # never photograph Nebula's own drawings
            token=self.round_id
            QTimer.singleShot(180,lambda:self.capture(self.pending) if token==self.round_id and self.busy and not self.round_cancel.is_set() else None)
        else: self.request(self.pending,None)
    def capture(self,prompt):
        try:
            shots=[]; rects=[]
            for i,sc in enumerate(self.capture_screens or [self.capture_screen]):
                g=sc.geometry(); pix=sc.grabWindow(0)
                if pix.isNull():
                    if i==0: raise RuntimeError("Screen capture unavailable")
                    continue
                buf=QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly)
                # The mouse's screen stays lossless for text detection; the others are only looked at.
                if not (pix.save(buf,"PNG") if i==0 else pix.save(buf,"JPG",90)):
                    if i==0: raise RuntimeError("Screenshot encoding failed")
                    continue
                shots.append(bytes(buf.data())); buf.close(); rects.append((g.x(),g.y(),g.width(),g.height(),sc.devicePixelRatio()))
            self.capture_rects=rects; self.capture_rect=rects[0][:4]; self.capture_dpr=rects[0][4]
            raw=shots if len(shots)>1 else shots[0]
        except Exception as e:
            self.capturing=False; self.layout(); self.error(str(e)); return
        self.capturing=False; self.layout(); self.request(prompt,raw)
    def round_extra(self,prompt):
        """More context for this request: memories, walkthrough or autopilot progress, apps, reply style."""
        c=self.cfg; extra=dict(reply_style=c.get("reply_style","balanced"),spoken=self.talking,memory_on=bool(c.get("memory",True) and c.get("memory_auto",True)))
        if c.get("memory",True):
            try: extra["memories"]=self.memory.recall(prompt)
            except Exception: pass
        if self.guide: extra["guide"]=dict(goal=self.guide["goal"],done_steps=self.guide["done_steps"][-10:],step_number=len(self.guide["done_steps"])+1)
        if self.auto: extra["autopilot"]=dict(goal=self.auto["goal"],round=self.round_n,max_rounds=1+c.get("autopilot",3),actions_done=self.auto["actions_done"][-20:])
        if self.apps_allowed: extra["apps_allowed"]=list(self.apps_allowed)
        if about_self(prompt): extra["nebula"]=self.self_snapshot()
        return extra
    def request(self,prompt,raw):
        self.pending=prompt; self.status=("Checking your screen…" if self.round_n>1 else "Looking at your screen…") if raw else "Thinking…"; self.hovering=False
        self.show_thinking()
        api=self.api(); hist=tuple(self.history); ocr=self.cfg["ocr"]; allow=self.allow; extra=self.round_extra(prompt)
        _,web,controls=self.round_policy
        app_context=bool(self.round_screen and controls)
        use_web=bool(web and self.cfg["web"]); use_controls=bool(app_context and self.cfg["controls"]); learn=bool(app_context and self.cfg["learn"])
        fg=self.target_fg if app_context else None
        token=self.round_id; cancel=self.round_cancel
        def notify(wait,n): self.emit_round(token,"retry",(wait,n))
        def progress(text): self.emit_round(token,"progress",text)
        def work():
            try:
                with retry_scope(cancel,notify):
                    box=Toolbox(api,fg,web=use_web,controls=use_controls,learn=learn,progress=progress) if use_web or use_controls or learn else None
                    plan,model,note=self.agent.ask(api,prompt,raw,hist,ocr,allow,box,extra)
                if not cancel.is_set(): self.emit_round(token,"result",(plan,model,note,box))
            except RequestCancelled: pass
            except RateLimited as e: self.emit_round(token,"limit",e.wait)
            except Exception as e: self.emit_round(token,"error",str(e)[:400])
        threading.Thread(target=work,daemon=True).start()
    def progress(self, text):
        """Tool activity while Nebula researches: shown in its thinking bubble."""
        if not self.busy or self.steps: return
        self.status = text
        if self.hovering: self.cursor.message(text, persistent=True)
    def receive(self, plan, model, note):
        if not self.busy: return   # stopped while waiting
        self.round_active=False; self.plan_done=plan.done
        if self.guide and plan.done is None: self.plan_done = False   # a walkthrough goes on until the model says it's done
        steps = list(plan.steps)
        if self.guide and plan.done is not True: steps = steps[:1]   # a walkthrough shows one step at a time
        self.cursor.clear(); self.last_reply = "\n\n".join(s.text for s in steps); self.last_code = plan.code; self.steps = steps
        if plan.sources: self.last_reply += "\n\nSources:\n" + "\n".join("• " + u for u in plan.sources)
        self.total = len(self.steps); self.clicked = False; self.round_acted = False
        turn = dict(user=self.pending, assistant=self.last_reply[:1200])
        if self.round_n > 1 and self.history: self.history[-1] = turn          # later rounds of one walkthrough/autopilot
        else: self.history = (self.history + [turn])[-6:]
        save_history(self.history)
        self.apply_apps(plan.apps); self.learn_facts(plan.memory)
        if plan.nebula and about_self(self.pending): self.apply_self(plan.nebula)   # only when the user's own words were about Nebula
        cost = usage.summary(); self.last_model = model; self.usage_heads_up(model)
        if cost: self.last_reply += "\n\n" + cost
        left = usage.left(model)
        self.tray.setToolTip("Nebula Desk · " + model + (f"\n{left}" if left else ""))
        if note: self.tray.showMessage("Nebula Desk", note)
        if self.last_code: self.tray.showMessage("Code ready", "Open Last reply / code from the tray to review and copy.")
        self.out(self.play)
    def play(self):
        if not self.busy: return
        if not self.steps:
            if self.continue_rounds(): return
            if self.box: self.box.commit(); self.box = None   # it worked: keep what Nebula learned
            if hasattr(self,"pet") and self.cfg.get("pet_mode",True) and self.last_model!="Local companion":
                old=self.pet.level; self.pet.complete(); self.save_pet()
                if self.pet.level>old: self.tray.showMessage("Companion leveled up!",f"{self.pet.name} is now level {self.pet.level} · {self.pet.stage}")
            self.finish(); self.retreat(); return
        s = self.steps.pop(0); n = self.total - len(self.steps)
        rect = self.shot_rect(s.screen)
        point = screen_point(s.point, rect[:4]) if s.point and rect else None
        if s.physical: point = logical_point(s.physical, self.screens())
        if point is None and not self.cursor.flight and n == 1: point = self.hover_point()
        a = s.action
        badge = {"click": "Click", "double_click": "Double-click", "right_click": "Right-click", "scroll": "Scroll", "type": "Type",
                 "key": "Keys", "launch": "Open", "wait": "Wait"}.get(a.kind, "") if a else s.label
        step = f"{n}/{self.total}" if self.total > 1 else ""
        if self.auto and self.round_n > 1: step = f"Round {self.round_n}" + (f" · {step}" if step else "")
        marks = self.shape_marks(s.draw) if self.cfg.get("draw", True) else []
        waiting = bool(self.guide and self.plan_done is False and not self.steps and not a)
        if self.guide: step = f"Step {len(self.guide['done_steps']) + 1}"
        self.last_step = s.text
        then = (lambda: self.perform(s)) if a else self.play
        self.cursor.set_state("acting" if a else "idle")
        def arrive():
            if marks: self.sketch.draw(marks)
            else: self.sketch.clear()
            if waiting:   # walkthrough: stay put until the user has done this step
                self.cursor.message(s.text, persistent=True, badge="Your turn", step=step, speak=True); self.wait_for_user()
            else: self.cursor.message(s.text, then, hold=650 if a else (4200 if marks else 3000), badge=badge, step=step)
        self.cursor.go(point, arrive)
    def shot_rect(self, index):
        """(x, y, w, h, dpr) of the screenshot a step's point refers to."""
        if self.capture_rects: return self.capture_rects[index] if 0 <= index < len(self.capture_rects) else self.capture_rects[0]
        return (*self.capture_rect, self.capture_dpr) if self.capture_rect else None
    def shape_marks(self, shapes):
        """The model's drawings as global logical rectangles for the sketch layers."""
        out = []; scr = self.screens()
        for sh in shapes:
            try:
                if sh.physical:
                    l, t, r, b = sh.rect
                    a = QPointF(*logical_point((l, t), scr)); z = QPointF(*logical_point((r, b), scr))
                    rect = QRectF(a, z).normalized(); tail = QPointF(*logical_point(sh.tail, scr)) if sh.tail else None
                else:
                    cap = self.shot_rect(sh.screen)
                    if not cap: continue
                    x, y, w, h = cap[:4]; l, t, r, b = sh.rect
                    rect = QRectF(x + l * w, y + t * h, max(0.0, (r - l) * w), max(0.0, (b - t) * h))
                    tail = QPointF(x + sh.tail[0] * w, y + sh.tail[1] * h) if sh.tail else None
                out.append((sh.kind, rect, tail, sh.label))
            except (TypeError, ValueError): continue
        return out
    @staticmethod
    def screens():
        return [(g.x(), g.y(), g.width(), g.height(), sc.devicePixelRatio()) for sc in QGuiApplication.screens() for g in (sc.geometry(),)]
    def perform(self, s):
        """Run one explicitly requested action off the UI thread. Clicks go
        through UI Automation first, so the user can keep moving their mouse."""
        if not self.busy: return
        a = s.action; self.acted_step = s
        if windows.escape_down(): self.abort("Stopped. You pressed Esc."); return
        self.acting = True
        if a.kind in POINTER_ACTIONS: self.cursor.pulse()
        rect = self.shot_rect(s.screen)
        target = s.physical or (physical_point(s.point, rect[:4], rect[4]) if s.point and rect else None)
        fg = self.target_fg; first_keys = not self.clicked
        if a.kind in POINTER_ACTIONS or a.kind == "launch": self.clicked = True
        def work():
            try:
                if a.kind in ("click", "double_click", "right_click"): windows.click(*target, a.kind)
                elif a.kind == "scroll": windows.scroll(*(target or windows.cursor_pos()), a.value)
                elif a.kind in ("type", "key"):
                    if first_keys: windows.activate(fg)
                    if a.kind == "type": windows.type_text(a.value, stop=windows.escape_down)
                    else: windows.press(parse_keys(a.value))
                elif a.kind == "launch":
                    hits = [r for r in search_results(a.value, self.apps) if r.kind == "app" and r.score >= 60]
                    if not hits: raise RuntimeError(f"Couldn't find an app called {a.value}.")
                    windows.launch(hits[0].payload); time.sleep(1.2)
                elif a.kind == "wait": time.sleep(a.value / 1000)
                time.sleep(.35)   # pace actions so they're visible, never rapid-fire
                self.bridge.acted.emit("")
            except Exception as e: self.bridge.acted.emit(str(e)[:300] or "Action failed")
        threading.Thread(target=work, daemon=True).start()
    def action_done(self, err):
        self.acting = False
        if not self.busy: return
        if err: self.steps = []; self.cursor.set_state("idle"); self.finish(); self.cursor.message(err, self.retreat); return
        self.round_acted = True
        if self.auto and self.acted_step:
            a = self.acted_step.action
            self.auto["actions_done"].append(f"{a.kind}" + (f" {str(a.value)[:60]!r}" if a.value not in (None, "") else "") + f": {self.acted_step.text[:100]}")
        self.play()
    def say_and_leave(self, text, badge=""):
        self.cursor.clear(); self.finish()
        self.out(lambda: self.cursor.message(text, self.retreat, hold=2600, badge=badge))
    def abort(self, text="Stopped."):
        self.speaker.stop()
        if self.touring: self.end_tour(skipped=True); return
        if not self.busy: return
        self.round_cancel.set(); self.round_active=False; self.capturing=False
        self.steps = []; self.acting = False; self.say_and_leave(text)
    def finish(self):
        self.round_active=False; self.bar.retrying=False; self.busy = False; self.acting = False; self.bar.busy(False); self.cursor.set_state("idle"); self.stop_action.setEnabled(False)
        self.cursor.pet_mood=""; self.bar.pet_awake=False; self.bar.update()
        self.guide = None; self.guide_wait = None; self.auto = None; self.guide_wish = 0; self.sketch.clear()
    def error(self, msg):
        if not self.busy: return
        self.say_and_leave(msg)
    def limited(self, wait):
        """Retry budget exhausted (or provider reset is too far away)."""
        if not self.busy: return
        self.bar.cooldown(wait or 60)
        self.say_and_leave(f"{self.api().name} is still rate limited after automatic recovery. Try again in {fmt_wait(wait)}.", badge="Limit")

    # ------------------------------------------------- walkthrough / autopilot ---
    def continue_rounds(self):
        """After a round's steps: keep a walkthrough or autopilot going, if it isn't done."""
        if self.auto and self.plan_done is False and self.round_acted:
            if self.round_n >= 1 + self.cfg.get("autopilot", 3):
                self.say_and_leave("I've gone as far as I'm allowed in one go. Ask me to continue if you want more.", badge="Autopilot"); return True
            self.cursor.set_state("thinking"); self.status = f"Round {self.round_n + 1} · checking the result…"
            QTimer.singleShot(800, self.next_round); return True
        return False
    def wait_for_user(self):
        """Walkthrough: watch for the user's click (or Enter) before the next step."""
        if not self.busy or not self.guide: return
        self.cursor.set_state("idle"); self.stop_action.setEnabled(True)
        self.guide_wait = dict(since=time.monotonic(), pressed=False, enter=windows.key_down(windows.VK_RETURN), entered=False)
    def watch_user(self):
        w = self.guide_wait; now = time.monotonic()
        if not self.busy or not self.guide: self.guide_wait = None; return
        if now - w["since"] > 180:
            self.guide_wait = None; self.say_and_leave("I'll stop the walkthrough here. Ask again whenever you're ready.", badge="Walkthrough"); return
        if now - w["since"] < .45: return   # the click or Enter that sent the question
        down = windows.mouse_down()
        if down and not w["pressed"]:
            pos = QCursor.pos(); ours = [self.bar.geometry()] + ([self.cursor.bubble.geometry()] if self.cursor.bubble.isVisible() else [])
            if not any(r.contains(pos) for r in ours): w["pressed"] = True
        enter = windows.key_down(windows.VK_RETURN)
        if enter and not w["enter"]: w["entered"] = True
        w["enter"] = enter
        if (w["pressed"] and not down) or (w["entered"] and not enter):
            self.guide_wait = None; self.cursor.bubble.hide(); self.cursor.set_state("thinking")
            QTimer.singleShot(900, self.next_round)   # let the app react before looking again
    def next_round(self):
        if not self.busy or not (self.guide or self.auto): return
        if self.guide:
            self.guide["done_steps"].append(self.last_step[:200])
            if len(self.guide["done_steps"]) >= 15:
                self.say_and_leave("That's a long one! Ask me again from here and I'll keep guiding you.", badge="Walkthrough"); return
        self.round_n += 1
        self.round_cancel.set(); self.round_cancel = threading.Event(); self.round_id += 1; self.round_active = True; self.round_retried = False
        self.steps = []; self.box = None; self.cursor.clear(); self.sketch.hide_now(); self.capture_rect = None; self.capture_rects = []
        self.target_fg = windows.foreground() or self.target_fg
        self.capture_screens = self.capture_targets(); self.capture_screen = self.capture_screens[0]
        self.route_ready(self.round_screen)

    # ------------------------------------------------------- local commands ---
    def reply_local(self, text, badge=""):
        """Answer without the AI provider (memory, reminders, agents)."""
        self.talk_mode(self.via_voice); self.via_voice = False
        self.last_reply = text; self.last_code = ""
        self.cursor.clear()
        self.out(lambda: self.cursor.go(self.hover_point(), lambda: self.cursor.message(text, self.retreat, hold=3200, badge=badge)))
    def local_command(self, prompt):
        """Memory, reminders, routines and background agents are handled here,
        before (and without) any request to the AI provider."""
        now = datetime.datetime.now()
        cmd = self_command(prompt)
        if cmd and cmd[0] != "about" and cmd[1] is not None:
            kind, value = cmd
            if kind == "open": self.open_self(value); return True
            if kind == "vision" and value:
                if not self.cfg["screen"]: self.toggle_vision(True)
                self.reply_local(describe_change(cmd) if self.cfg["screen"] else "Okay, screen vision stays off. Turn it on any time from tray → Assistant.", "Settings"); return True
            self.change_self(kind, value); self.reply_local(describe_change(cmd), "Settings"); return True
        cmd = memory_command(prompt)
        if cmd:
            kind, text = cmd
            if not self.cfg.get("memory", True): self.reply_local("Memory is off. Turn it on in Settings → Memory and agents.", "Memory"); return True
            if kind == "add":
                try: self.memory.add(text, "user"); msg = "Got it. I'll remember that."
                except ValueError as e: msg = str(e)
            elif kind == "forget":
                gone = self.memory.forget(text)
                msg = (f"Forgotten: {gone[0]}" if len(gone) == 1 else f"Forgot {len(gone)} things." if gone else "I don't have anything like that saved.")
            elif kind == "forget_all":
                n = self.memory.count()
                if n and question("Forget everything?", f"Nebula will forget all {n} things it remembers about you.", "Forget all"):
                    self.memory.clear(); msg = "Done. I've forgotten everything I knew about you."
                else: msg = "Nothing to forget." if not n else "Okay, I'll keep what I know."
            else:
                items = self.memory.all()
                msg = ("Here's what I remember: " + "; ".join(m["text"] for m in items[:6]) + (f"; and {len(items) - 6} more in the hub." if len(items) > 6 else ".")) if items \
                      else "Nothing yet. Say “remember …” and I'll keep it."
            self.reply_local(msg, "Memory"); return True
        rem = parse_reminder(prompt, now)
        if rem:
            try:
                item = self.reminders.add(rem["text"], rem["when"], rem["repeat"])
                when = fmt_when(rem["when"], now); rep = {"daily": ", then every day", "weekdays": ", then on weekdays", "weekly": ", then every week", "hourly": ", then every hour"}.get(rem["repeat"], "")
                text = item["text"] if item["text"].endswith((".", "!", "?")) else item["text"] + "."
                self.reply_local(f"Okay! I'll remind you {when}{rep}: {text}", "Reminder")
            except ValueError as e: self.reply_local(str(e), "Reminder")
            self.refresh_hub(); return True
        routine = routine_request(prompt, now)
        if routine:
            sched, task = routine
            if not self.api().ready(): self.bar.entry.setText(prompt); self.open_settings(); return True
            try:
                self.routines.add(task, sched)
                when = describe_schedule(sched); when = when[0].lower() + when[1:]
                self.reply_local(f"Routine set for {when}: I'll {task[0].lower() + task[1:]}" + ("" if task.endswith((".", "!", "?")) else ".")
                                 + " It runs as a background agent; manage it in the hub.", "Routine")
            except ValueError as e: self.reply_local(str(e), "Routine")
            self.refresh_hub(); return True
        task = agent_request(prompt)
        if task:
            if not self.api().ready(): self.bar.entry.setText(prompt); self.open_settings(); return True
            err = self.start_agent(task)
            self.reply_local(err or "On it! I'll work on that in the background and tell you when it's done.", "Agent"); return True
        return False

    # ----------------------------------------------------------------- apps ---
    def apply_apps(self, apps):
        """Prepare what the model drafted (reminders, emails, events, notes, Notion
        pages), but only kinds the user's own words asked for. Nothing is sent."""
        problems = []
        for a in apps:
            kind = a.get("kind")
            if kind not in self.apps_allowed: continue
            try:
                if kind == "reminder":
                    self.reminders.add(a.get("text"), integrations.parse_time(a.get("when")), a.get("repeat", "")); self.refresh_hub()
                elif kind == "email":
                    integrations.open_path(integrations.compose_url(self.cfg.get("email_app", "default"), a.get("to"), a.get("subject"), a.get("body")))
                elif kind == "event":
                    start = integrations.parse_time(a.get("start")); end = integrations.parse_time(a.get("end"), start) if a.get("end") else None
                    title = a.get("title") or "Event"
                    url = integrations.calendar_url(self.cfg.get("calendar_app", "default"), title, start, end, a.get("location", ""), a.get("details", ""))
                    if not url:
                        folder = integrations.workspace() / "Events"; folder.mkdir(parents=True, exist_ok=True)
                        url = folder / (integrations.safe_name(title, "event", 50) + f" {start:%Y-%m-%d %H%M}.ics")
                        url.write_text(integrations.ics_event(title, start, end, a.get("location", ""), a.get("details", "")), encoding="utf-8")
                    integrations.open_path(url)
                elif kind == "note":
                    integrations.add_note(a.get("text"))
                elif kind == "notion":
                    token = settings.get_key("notion"); parent = self.cfg.get("notion_parent", ""); title = a.get("title") or "Nebula note"; content = a.get("content", "")
                    def work():
                        try:
                            url = integrations.notion_create_page(token, parent, title, content)
                            self.bridge.notice.emit("Saved to Notion", f"“{title[:60]}” is now in Notion.")
                        except Exception as e: self.bridge.notice.emit("Notion", str(e)[:200])
                    threading.Thread(target=work, daemon=True).start()
            except Exception as e: problems.append(f"{kind}: {str(e)[:120]}")
        if problems: self.tray.showMessage("Nebula Desk", "Couldn't prepare everything. " + "; ".join(problems[:2]))
    def learn_facts(self, facts):
        if not facts or not (self.cfg.get("memory", True) and self.cfg.get("memory_auto", True)): return
        for f in facts:
            try: self.memory.add(f, "auto")
            except ValueError: pass
    def notice(self, title, text):
        self.tray.showMessage(title, text, brand.app_icon())
    def usage_heads_up(self, model):
        """Once a day per model: say so before the provider's daily limit runs out."""
        if not self.cfg.get("usage_warn", True): return
        left = low_usage(usage.models.get(model)); today = datetime.date.today().isoformat()
        if left is None or self.usage_warned.get(model) == today: return
        self.usage_warned[model] = today
        self.tray.showMessage("Running low on requests", f"{left} request{'s' if left != 1 else ''} left today on {self.api().name} ({model}). "
                              "It resets daily; switch provider from the tray menu meanwhile.", brand.app_icon())

    # ------------------------------------------------- reminders & routines ---
    def check_schedules(self):
        """Every 10 s: deliver due reminders and start due routines."""
        try: due = self.reminders.pop_due()
        except Exception: due = []
        for r in due: self.deliver_reminder(r)
        try: runs = self.routines.pop_due() if self.api().ready() else []
        except Exception: runs = []
        for r in runs:
            err = self.start_agent(r["prompt"], routine=r["id"])
            if err: self.tray.showMessage("Routine didn't start", err)
        if due or runs: self.refresh_hub()
    def reminders_changed(self): self.check_schedules()
    def deliver_reminder(self, r):
        text = r.get("text") or "Here's your reminder."
        self.tray.showMessage("⏰ Reminder", text, brand.app_icon(), 15000)
        if self.busy or self.hidden or self.capturing: return
        self.talk_mode(self.cfg.get("talk", "voice") != "off")   # reminders are worth saying out loud
        self.cursor.clear()
        def show():
            if not self.cfg.get("reduce_motion"): self.cursor.burst(self.cursor.tipf, 16, 200, colors=("#fde68a", "#c4b5fd", "#ffffff"))
            self.cursor.message(text, self.retreat, hold=7000, badge="Reminder")
        self.out(lambda: self.cursor.go(self.hover_point(), show))

    # ------------------------------------------------------------- agents ---
    def start_agent(self, task, routine=""):
        """Start a background agent. Returns an error message, or "" when it started."""
        if not self.api().ready(): return "Add an API key in Settings first, then I can run agents."
        try: self.agents.start(task, routine)
        except ValueError as e: return str(e)
        self.hub_action.setText(f"Agents and routines… ({self.agents.active()} working)")
        self.refresh_hub(); return ""
    def agent_event(self, job_id, event):
        job = self.agents.get(job_id); active = self.agents.active()
        self.hub_action.setText(f"Agents and routines… ({active} working)" if active else "Agents and routines…")
        if self.hub and self.hub.isVisible(): self.hub.job_updated(job_id)
        if not job or event not in ("done", "failed", "waiting") or not self.cfg.get("agent_notify", True): return
        title = job.title or "Your task"
        if event == "done": head, text = "Agent finished", (job.summary.split("\n")[0][:180] or "Done.")
        elif event == "waiting": head, text = "Agent needs your OK", f"{len(job.moves)} file move{'s' if len(job.moves) != 1 else ''} to review in the hub."
        else: head, text = "Agent couldn't finish", job.error[:180] or "Something went wrong."
        self.tray.showMessage(f"{head}: {title[:50]}", text, brand.app_icon())
        if self.busy or self.hidden or self.capturing or self.listening: return
        self.talk_mode(False); self.cursor.clear()
        def show(): self.cursor.message(f"{title}: {text}", self.retreat, hold=5200, badge="Agent")
        self.out(lambda: self.cursor.go(self.hover_point(), show))
    def open_hub(self, tab="Agents"):
        if self.hub and self.hub.isVisible():
            self.hub.select(tab); self.hub.raise_(); self.hub.activateWindow(); return
        self.hub = Hub(self, tab); self.hub.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.hub.finished.connect(lambda _: setattr(self, "hub", None)); self.hub.show(); self.hub.raise_(); self.hub.activateWindow()
    def refresh_hub(self):
        if not self.hub or not self.hub.isVisible(): return
        i = self.hub.stack.currentIndex()
        if i == 0: self.hub.refresh_agents()
        elif i == 1: self.hub.refresh_routines()
        elif i == 2: self.hub.refresh_reminders()

    # ------------------------------------------------------- onboarding ---
    WHATS_NEW = ("New in Nebula: I follow your cursor now (tray → Companion to change it), the menus and settings are sorted into "
                 "categories, and you can ask me about myself or tell me to change my settings, like “stop following me”.")
    def first_run(self):
        seen = self.cfg.get("tour_seen", "")
        if seen != __version__:
            upgrading = bool(seen) or self.api().ready()   # people coming from an older version already have a key
            self.cfg["tour_seen"] = __version__
            try: settings.save(self.cfg)
            except OSError: pass
            if not upgrading: QTimer.singleShot(600, self.tour)
            else: self.tray.showMessage(f"Nebula Desk {__version__}", self.WHATS_NEW, brand.app_icon())
            if upgrading: QTimer.singleShot(6000, self.offer_vision)   # new installs are asked at the end of the tour
        self.companion_follow()
    def offer_vision(self, tries=0):
        """Ask once: Nebula can only find, circle and point at things it can see."""
        if self.cfg.get("screen") or self.cfg.get("vision_asked"): return
        if self.busy or self.listening or self.dialog or self.hidden:
            if tries < 20: QTimer.singleShot(15000, lambda: self.offer_vision(tries + 1))
            return
        self.cfg["vision_asked"] = True
        yes = question("Let Nebula see your screen?",
                       "Then Nebula can find, circle and point at what you ask about, and walk you through things step by step. "
                       "A small model checks each request first, and a screenshot goes to your AI provider only when that request needs one. "
                       "Nothing is captured while idle. Change it any time: tray → Assistant → Screen vision.", "Turn on", "Not now")
        self.cfg["screen"] = bool(yes)
        try: settings.save(self.cfg)
        except OSError: pass
        self.sync_menu()
    # A tour of who Nebula is and what it can do: Nebula flies around the
    # screen and around its "Meet Nebula" window, circling each thing it
    # talks about. Next › / Skip on the window, Esc or Stop end it early.
    TOUR_SECTIONS = dict(
        see="I can see your screen when you let me. Name anything, like “circle the play button”, and I'll find it and draw around it, just like this.",
        guide="Say “walk me through…” and I'll show you one step at a time, then wait while you do it before showing the next one.",
        act="Ask me to click, type or open apps and I'll do it for you, round after round until it's done. Press Esc any time to stop me.",
        voice="Hold Ctrl+Alt+V to talk to me instead of typing. Hold Ctrl+Alt+D to dictate into any app. I can read my answers aloud, too.",
        remember="Tell me “remember…” and I'll keep it. I set reminders, take notes, and draft emails, events and Notion pages for you to check.",
        agents="Got something bigger? Say “agent:” and a task. A background agent works on it while you carry on, then tells you what it found. Routines run them on a schedule.",
        web="I search the web when an answer may have changed, list my sources, and read your apps' buttons and menus to find my way around.",
        you="And I'm yours to shape. Tell me “stop following me”, “be brief” or “open voice settings” and I'll change myself.",
    )
    def tour(self):
        """A guided introduction: who Nebula is, then everything it can do."""
        if self.busy or self.listening: return
        self.busy = True; self.hidden = False; self.bar.busy(True); self.cursor.clear(); self.layout(); self.stop_action.setEnabled(True)
        scr = self.qt.primaryScreen(); g = scr.availableGeometry(); c = QPointF(g.center())
        def bar_rect():
            r = QRectF(self.bar.geometry()); return r if r.width() > 0 else QRectF(self.bar.home_point().x() - 60, self.bar.home_point().y() - 16, 120, 32)
        def tray_rect():
            r = QRectF(self.tray.geometry()) if self.tray else QRectF()
            full = scr.geometry()   # unknown: the notification area's usual spot, bottom right on the taskbar
            return r if r.width() > 0 and QGuiApplication.screenAt(r.center().toPoint()) else QRectF(full.right() - 190, full.bottom() - 40, 34, 34)
        def beside(r, dx=26):
            """Just right of a rectangle (left of it near the screen's right edge)."""
            x = r.right() + dx if r.right() + dx + 300 < g.right() else r.left() - dx
            return QPointF(x, max(g.top() + 30, min(g.bottom() - 40, r.center().y())))
        def above(r, dy=70): return QPointF(min(max(r.center().x(), g.left() + 40), g.right() - 340), r.top() - dy if r.top() - dy > g.top() + 30 else r.bottom() + dy)
        def header(key):
            """The badge and title at the top of one card: what gets circled."""
            r = self.welcome.card_rect(key) if self.welcome else QRectF()
            return QRectF(r.left() + 4, r.top() + 4, min(r.width() * .62, 250), 40) if r.width() > 0 else QRectF()
        def by_card(key):
            """Outside the window, level with a card, so the bubble never covers the cards."""
            r = self.welcome.card_rect(key) if self.welcome else QRectF()
            if r.width() <= 0: return c
            w = QRectF(self.welcome.frameGeometry()); return beside(QRectF(w.left(), r.top(), w.width(), r.height()), 6)
        def ring(r, label=""): return [("circle", r, None, label)] if r.width() > 0 else []
        def mouse(): p = QCursor.pos(); return QRectF(p.x() - 18, p.y() - 18, 36, 36)
        steps = [
            dict(at=lambda: c, badge="Hello", hold=4200,
                 text="Hi! I'm Nebula, your desktop buddy from Milkdromeda Studios. Let me show you around. It takes about a minute and a half; Next speeds it up and Esc skips it."),
            dict(at=lambda: self.cursor_spot(), badge="Hello", marks=lambda: ring(mouse(), "you"),
                 text="I live right next to your cursor and tag along as you move, so I'm always close when you need me. I never get in the way of your clicks."),
            dict(at=lambda: above(bar_rect()), badge="Ask", marks=lambda: ring(bar_rect(), "ask here"),
                 text="This is my search bar. Click it, or press Ctrl+Alt+Space from anywhere, and ask me anything. It finds apps and settings too."),
            dict(before=lambda: self.open_welcome(touring=True), at=lambda: beside(QRectF(self.welcome.frameGeometry()) if self.welcome else QRectF(c, c), 8), badge="Meet me",
                 text="Here's everything I can do, all in one place. I'll walk you through it. Press Next to go faster."),
        ]
        from .welcome import SECTIONS
        for key, _glyph, title, _bullets in SECTIONS:
            steps.append(dict(before=lambda key=key: self.welcome and self.welcome.highlight(key), at=lambda key=key: by_card(key),
                              marks=lambda key=key, title=title: ring(header(key), title), badge=title, hold=4600, text=self.TOUR_SECTIONS.get(key, title)))
        steps += [
            dict(before=lambda: self.welcome and self.welcome.highlight(None), at=lambda: above(self.welcome.examples_rect() if self.welcome else QRectF(c, c), 60), badge="Try it",
                 marks=lambda: ([("box", self.welcome.examples_rect().adjusted(-6, -6, 6, 6), None, "")] if self.welcome else []),
                 text="Want to try? Click one of these and I'll do it right away. You can also just type or say anything."),
            dict(at=lambda: above(tray_rect(), 90), badge="Menu", marks=lambda: ring(tray_rect(), "my menu"),
                 text="Everything else lives in my tray icon: Assistant, Companion, Hub, Help and Settings. Right-click it any time."),
            dict(at=lambda: c, badge="Ready", hold=4200,
                 text="That's me! Close the window when you're ready. Help → Take the tour shows this again, and you can always ask “what can you do?”."),
        ]
        n = len(steps); tour = self.touring = dict(i=0, gen=0)
        def run(i):
            if self.touring is not tour or not self.busy: return
            if i >= n: self.end_tour(); return
            tour["i"] = i; tour["gen"] += 1; gen = tour["gen"]; st = steps[i]
            self.sketch.clear()
            if st.get("before"): st["before"]()
            def say():
                if self.touring is not tour or tour["gen"] != gen: return
                marks = st["marks"]() if st.get("marks") and self.cfg.get("draw", True) else []
                if marks: self.sketch.draw(marks)
                self.cursor.message(st["text"], lambda: run(i + 1), hold=st.get("hold", 3800), badge=st.get("badge", ""), step=f"{i + 1}/{n}")
            # Windows need a moment to lay out before their parts can be found.
            QTimer.singleShot(260 if st.get("before") else 0, lambda: tour["gen"] == gen and self.touring is tour and self.cursor.go(st["at"](), say))
        tour["run"] = run
        self.out(lambda: run(0))
    def tour_next(self):
        """Next › on the window: skip to the next part of the tour."""
        t = self.touring
        if not t: return
        self.cursor.clear(); t["run"](t["i"] + 1)
    def end_tour(self, skipped=False):
        if not self.touring: return
        self.touring = None; self.cursor.clear(); self.sketch.clear()
        if self.welcome: self.welcome.set_touring(False); self.welcome.highlight(None)
        self.finish(); self.retreat()
        QTimer.singleShot(1500, self.offer_vision)
    def open_welcome(self, touring=False):
        """“Meet Nebula”: everything Nebula can do, in bullet points by category."""
        from .welcome import Welcome
        w = self.welcome
        if not w or not w.isVisible():
            w = self.welcome = Welcome(__version__); w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            w.tried.connect(self.try_example); w.replay.connect(self.tour); w.advance.connect(self.tour_next)
            w.skipped.connect(lambda: self.end_tour(skipped=True)); w.finished.connect(self.welcome_closed)
            w.place_on(QGuiApplication.screenAt(QCursor.pos()) or self.qt.primaryScreen())
        w.set_touring(touring); w.highlight(None); w.show(); w.raise_(); w.activateWindow()
        return w
    def welcome_closed(self, _=None):
        self.welcome = None
        if self.touring: self.end_tour(skipped=True)
    def try_example(self, text):
        """An example clicked in the window: close it and ask Nebula."""
        if self.touring: self.end_tour(skipped=True)
        if self.welcome: self.welcome.accept()
        QTimer.singleShot(300, lambda: self.submit(text))
    def demo(self): self.tour()

    # --------------------------------------------------------------- data ---
    def erase_data(self):
        """Settings → Privacy and data → Erase: forget everything Nebula keeps
        about the user (not settings, keys, or files agents saved in Documents)."""
        self.memory.clear(); clear_history(); self.history = []
        self.reminders.clear(); self.routines.clear(); self.agents.clear_all()
        integrations.write_notes(""); skills.forget()
        self.refresh_hub()

    # ----------------------------------------------------------- updates ---
    def download_voice(self):
        """Fetch the natural voice in the background (Settings → Voice)."""
        if self.voice_downloading or voice.installed(): return
        self.voice_downloading = True; b = self.bridge; last = [-1]
        def progress(done, total):
            pct = int(done * 100 / total) if total else 0
            if pct != last[0]: last[0] = pct; b.voice_dl_progress.emit(pct)
        def work():
            try: voice.download(progress); b.voice_dl_done.emit("")
            except Exception as e: b.voice_dl_done.emit("Download failed: " + (str(e)[:160] or "network error") + " Press Download to try again.")
        threading.Thread(target=work, daemon=True).start()
    def voice_dl_progress(self, pct): self.tray.setToolTip(f"Nebula Desk · downloading natural voice {pct}%")
    def voice_downloaded(self, error):
        self.voice_downloading = False; self.tray.setToolTip(f"Nebula Desk {__version__}")
        if error: self.tray.showMessage("Nebula Desk", error); return
        if self.speaker.natural: self.speaker.natural.error = ""
        self.speaker.warm()
        self.tray.showMessage("Nebula Desk", "Nebula's natural voice is ready. Pick a different one in Settings → Voice.")
    def check_updates(self, manual=False):
        if self.updating or (not manual and not self.cfg.get("updates", True)): return
        skipped = "" if manual else self.cfg.get("skipped_version", "")
        def work():
            try: self.bridge.update_found.emit((updater.check(skipped), manual, ""))
            except Exception as e: self.bridge.update_found.emit((None, manual, str(e)[:200]))
        threading.Thread(target=work, daemon=True).start()
    def update_found(self, data):
        u, manual, err = data
        if err:
            if manual: self.tray.showMessage("Nebula Desk", f"Couldn't check for updates: {err}")
            return
        if not u:
            self.update = None; self.update_action.setText("Check for updates")
            if manual: self.tray.showMessage("Nebula Desk", f"You're up to date (v{__version__}).", brand.app_icon())
            return
        self.update = u; self.update_action.setText(f"Update to v{u.version}…")
        if manual or self.notified_version != u.version:
            self.notified_version = u.version
            self.tray.showMessage(f"Nebula Desk v{u.version} is available", "Click here to update. Your settings and API key are kept.", brand.app_icon())
        if self.dialog: self.dialog.show_update(u)
        if manual: self.install_update()
    def message_clicked(self):
        if self.update and not self.updating: self.install_update()
    def install_update(self):
        u = self.update
        if not u or self.updating: return self.check_updates(manual=True) if not u else None
        if not updater.frozen():
            QDesktopServices.openUrl(QUrl(u.page)); return   # running from source: show the release
        if not question(f"Update to v{u.version}?", "Nebula will download the new installer, check its checksum, then close, update and reopen. Your settings and API key are kept.", "Update now"):
            if self.cfg.get("skipped_version") != u.version and not question("Skip this version?", f"Don't remind me about v{u.version} again.", "Skip it"): return
            self.cfg["skipped_version"] = u.version; settings.save(self.cfg); return
        self.updating = True; self.update_action.setText("Downloading update… 0%"); self.update_action.setEnabled(False)
        def work():
            try:
                last = [-1]
                def prog(done, total):
                    pct = int(done * 100 / total) if total else 0
                    if pct != last[0]: last[0] = pct; self.bridge.update_progress.emit(pct)
                self.bridge.update_ready.emit(updater.download(u, prog))
            except Exception as e: self.bridge.update_ready.emit("!" + str(e)[:200])
        threading.Thread(target=work, daemon=True).start()
    def update_progress(self, pct): self.update_action.setText(f"Downloading update… {pct}%")
    def update_ready(self, path):
        self.updating = False; self.update_action.setEnabled(True)
        if path.startswith("!"):
            self.update_action.setText("Update failed · try again"); self.tray.showMessage("Update failed", path[1:]); return
        self.update_action.setText("Installing update…")
        try: updater.install(path)
        except Exception as e: self.tray.showMessage("Update failed", str(e)[:200]); return
        QTimer.singleShot(300, self.quit)

    def show_code(self):
        if self.reply_dialog: self.reply_dialog.raise_(); self.reply_dialog.activateWindow(); return
        d = GlassDialog("Last reply", "Review and copy the response or generated code. Nebula never runs code."); self.reply_dialog = d
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); d.resize(640, 460)
        edit = QPlainTextEdit(); edit.setReadOnly(True); edit.setPlainText((self.last_reply or "No reply yet.") + ("\n\n" + self.last_code if self.last_code else ""))
        d.body.addWidget(edit)
        copy = QPushButton("Copy code" if self.last_code else "Copy reply"); copy.setObjectName("primary")
        copy.clicked.connect(lambda: self.qt.clipboard().setText(self.last_code or self.last_reply))
        d.body.addLayout(buttons(copy)); d.finished.connect(self.reply_closed); d.show()
    def reply_closed(self, _): self.reply_dialog = None
    def quit(self):
        self.fast.stop(); self.timer.stop(); self.discovery.stop(); self.index_timer.stop(); self.update_timer.stop(); self.schedule_timer.stop()
        self.voice_stop.set(); self.pet_return_timer.stop(); self.round_cancel.set()
        if self.pet_dialog: self.pet_dialog.close()
        if self.hub: self.hub.close()
        self.sketch.close()
        if self.hotkey_ok: windows.unregister(self.bar.winId())
        if self.voice_key_ok: windows.unregister(self.bar.winId(), windows.HOTKEY_VOICE)
        if self.dictate_key_ok: windows.unregister(self.bar.winId(), windows.HOTKEY_DICTATE)
        self.cursor.clear(); self.cursor.bubble.close(); self.cursor.close(); self.bar.popup.close(); self.bar.close(); self.tray.hide(); self.qt.quit()

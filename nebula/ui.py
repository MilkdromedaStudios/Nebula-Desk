import math, os, sys, threading, time
from urllib.parse import quote_plus
from PySide6.QtCore import (Qt, QObject, Signal, QTimer, QPoint, QPointF, QRect, QRectF, QPropertyAnimation,
                            QEasingCurve, QBuffer, QIODevice, QAbstractNativeEventFilter, QEvent, QUrl, QFileInfo, QSize)
from PySide6.QtGui import (QCursor, QGuiApplication, QColor, QPainter, QPen, QRegion, QFont, QFontMetrics,
                           QDesktopServices, QFontDatabase, QPainterPath, QLinearGradient)
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QLineEdit, QPushButton, QHBoxLayout, QVBoxLayout,
                               QSystemTrayIcon, QMenu, QFileDialog, QComboBox, QPlainTextEdit, QSpinBox,
                               QFileIconProvider)
from . import settings, windows, brand
from .core import (duration, screen_point, physical_point, valid_search, logical_cover, search_mode, shift_rect,
                   visible_fraction, intersect, search_results, classify, parse_keys, wants_action, Result,
                   POINTER_ACTIONS)
from .agent import Agent
from .skins import read_skin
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


def overlay(w):
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


# ================================================================ cursor ===

class Bubble(QWidget):
    """Speech card that follows Nebula's pointer."""
    W = 300
    def __init__(self):
        super().__init__(None, PASSIVE); overlay(self)
        self.text = ""; self.shown = ""; self.badge = ""; self.step = ""
        self.font_body = QFont(QApplication.font()); self.font_body.setPixelSize(13)
        self.font_head = QFont(QApplication.font()); self.font_head.setPixelSize(11); self.font_head.setWeight(QFont.Weight.DemiBold)
    def layout_for(self, text):
        fm = QFontMetrics(self.font_body)
        r = fm.boundingRect(QRect(0, 0, self.W - 28, 2000), Qt.TextFlag.TextWordWrap, text)
        w = min(self.W, max(150, r.width() + 28 + 2)) if "\n" not in text and r.height() <= fm.lineSpacing() + 2 else self.W
        r = fm.boundingRect(QRect(0, 0, w - 28, 2000), Qt.TextFlag.TextWordWrap, text)
        self.resize(w + SHADOW * 2, min(420, r.height() + 46) + SHADOW * 2)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA)
        r = QRectF(self.rect()).adjusted(SHADOW, SHADOW - 4, -SHADOW, -SHADOW - 4)
        draw_panel(p, r, 12)
        # accent edge
        g = QLinearGradient(r.topLeft(), r.topRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor(brand.CYAN))
        p.setPen(QPen(g, 2)); p.drawLine(QPointF(r.left() + 12, r.top() + 1), QPointF(r.right() - 12, r.top() + 1))
        brand.mark(p, QRectF(r.left() + 12, r.top() + 10, 11, 11))
        p.setFont(self.font_head); p.setPen(QColor(brand.LILAC))
        p.drawText(QRectF(r.left() + 28, r.top() + 7, 120, 17), Qt.AlignmentFlag.AlignVCenter, "Nebula")
        right = r.right() - 12
        for txt, col in ((self.step, MUTED), (self.badge, brand.CYAN)):
            if not txt: continue
            fm = QFontMetrics(self.font_head); w = fm.horizontalAdvance(txt) + 14
            box = QRectF(right - w, r.top() + 8, w, 16)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 18)); p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(col)); p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt); right -= w + 6
        p.setFont(self.font_body); p.setPen(QColor(TEXT))
        p.drawText(r.adjusted(14, 30, -14, -10), Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop, self.shown)
        p.end()


class Cursor(QWidget):
    """Nebula's own pointer. Never moves the real mouse by itself."""
    def __init__(self, cfg):
        super().__init__(None, PASSIVE); overlay(self)
        self.cfg = cfg; self.frames = []; self.index = 0; self.pointer = None; self.dpr = 0
        self.state = "idle"; self.phase = 0.0; self.ripple = None; self.tag = False
        self.bubble = Bubble()
        self.fade = QPropertyAnimation(self.bubble, b"windowOpacity", self); self.fade.setDuration(160); self.fade.finished.connect(self.faded)
        self.motion = QPropertyAnimation(self, b"pos", self); self.motion.setEasingCurve(QEasingCurve.Type.InOutCubic); self.motion.finished.connect(self.arrived)
        self.typing = QTimer(self); self.typing.setInterval(16); self.typing.timeout.connect(self.type_next)
        self.hold = QTimer(self); self.hold.setSingleShot(True); self.hold.timeout.connect(self.dismiss)
        self.frame_timer = QTimer(self); self.frame_timer.setSingleShot(True); self.frame_timer.timeout.connect(self.next_frame)
        self.anim = QTimer(self); self.anim.setInterval(16); self.anim.timeout.connect(self.tick)
        self.callback = None; self.after = None; self.out = False; self.persistent = False; self.full = ""; self.count = 0
        self.reload()

    # geometry: the widget is bigger than the pointer so glow, ripple and the
    # name tag fit; `hot` is where the pointer tip sits inside the widget.
    def reload(self):
        self.frame_timer.stop(); self.frames = read_skin(self.cfg["cursor_path"], self.cfg["size"]); self.index = len(self.frames) - 1
        self.length = max(12, round(self.cfg["size"] * .62)); m = round(self.length * 1.1)
        self.hot = QPoint(m, m); self.resize(m + self.length + 96, m + self.length + 16)
        self.pointer = None; self.next_frame() if self.frames else self.update()
    def tip(self): return self.pos() + self.hot
    def place(self, point): self.move(QPoint(*point) - self.hot)
    def render(self):
        dpr = self.devicePixelRatioF() or 1.0
        if self.pointer is None or dpr != self.dpr:
            self.dpr = dpr; self.pointer = brand.render_pointer(self.length, dpr, glow=True)
    def next_frame(self):
        if not self.frames: return
        self.index = (self.index + 1) % len(self.frames); self.update()
        if len(self.frames) > 1: self.frame_timer.start(self.frames[self.index][1])
    def set_state(self, state):
        self.state = state; self.tag = state in ("thinking", "acting", "idle-busy")
        self.ensure_anim(); self.update()
    def ensure_anim(self):
        on = self.state in ("thinking", "acting") or self.ripple is not None
        if on and not self.anim.isActive(): self.anim.start()
        elif not on: self.anim.stop()
    def tick(self):
        self.phase = (self.phase + 0.016) % 1000
        if self.ripple is not None:
            self.ripple += 0.016 / .45
            if self.ripple >= 1: self.ripple = None
        self.ensure_anim(); self.update()
    def pulse(self): self.ripple = 0.0; self.ensure_anim()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(AA); h = QPointF(self.hot)
        if self.ripple is not None:
            t = self.ripple; rad = 4 + t * self.length * .9
            p.setPen(QPen(QColor(139, 92, 246, int(220 * (1 - t))), 2.2)); p.setBrush(QColor(56, 189, 248, int(60 * (1 - t))))
            p.drawEllipse(h, rad, rad)
        if self.frames:
            p.drawPixmap(self.hot, self.frames[self.index][0])
        else:
            self.render(); pm, off = self.pointer
            p.drawPixmap(QPointF(h.x() - off.x(), h.y() - off.y()), pm)
        if self.state == "thinking":
            c = h + QPointF(self.length * .42, self.length * .42); r = self.length * .62
            for i in range(3):
                a = self.phase * 5.2 + i * 2.094
                pt = c + QPointF(math.cos(a) * r, math.sin(a) * r * .55)
                p.setPen(Qt.PenStyle.NoPen); col = QColor((brand.LILAC, brand.CYAN, brand.PINK)[i])
                p.setBrush(col); p.drawEllipse(pt, 2.4, 2.4)
        if self.tag and not self.bubble.isVisible():
            f = QFont(QApplication.font()); f.setPixelSize(11); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            label = "Nebula"
            w = QFontMetrics(f).horizontalAdvance(label) + 16
            box = QRectF(h.x() + self.length * .62, h.y() + self.length * .78, w, 19)
            g = QLinearGradient(box.topLeft(), box.topRight()); g.setColorAt(0, QColor(brand.VIOLET)); g.setColorAt(1, QColor("#6366f1"))
            p.setPen(QPen(QColor(255, 255, 255, 200), 1)); p.setBrush(g); p.drawRoundedRect(box, 9.5, 9.5)
            p.setPen(QColor("white")); p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        p.end()
    def go(self, point, callback):
        self.motion.stop(); self.callback = callback
        if point is None: self.arrived(); return
        end = QPoint(*point) - self.hot; start = self.pos()
        self.motion.setStartValue(start); self.motion.setEndValue(end)
        self.motion.setDuration(duration(math.hypot(end.x() - start.x(), end.y() - start.y()), self.cfg["speed"])); self.motion.start()
    def arrived(self):
        cb, self.callback = self.callback, None
        if cb: cb()
    def place_bubble(self):
        t = self.tip(); s = QGuiApplication.screenAt(t) or QGuiApplication.primaryScreen(); g = s.availableGeometry()
        b = self.bubble; x = t.x() + self.length - SHADOW + 4; y = t.y() + self.length + 6 - SHADOW
        if x + b.width() - SHADOW > g.right(): x = t.x() - b.width() + SHADOW - 6
        if y + b.height() - SHADOW > g.bottom(): y = t.y() - b.height() + SHADOW - 6
        b.move(max(g.left() - SHADOW, x), max(g.top() - SHADOW, y))
    def moveEvent(self, event):
        super().moveEvent(event)
        if self.bubble.isVisible(): self.place_bubble()
    def message(self, text, after=None, persistent=False, hold=3000, badge="", step=""):
        self.typing.stop(); self.hold.stop(); self.fade.stop()
        self.after = after; self.out = False; self.full = text; self.count = 0; self.persistent = persistent; self.hold_ms = hold
        b = self.bubble; b.badge = badge; b.step = step; b.layout_for(text); b.shown = ""
        self.place_bubble()
        if not b.isVisible(): b.setWindowOpacity(0.0); b.show(); self.fade.setStartValue(0.0); self.fade.setEndValue(1.0); self.fade.start()
        else: b.setWindowOpacity(1.0)
        b.update(); self.update(); self.typing.start()
    def type_next(self):
        self.count = min(len(self.full), self.count + max(1, math.ceil(len(self.full) / 90)))
        self.bubble.shown = self.full[:self.count]; self.bubble.update()
        if self.count >= len(self.full):
            self.typing.stop()
            if not self.persistent: self.hold.start(self.hold_ms)
    def dismiss(self):
        self.typing.stop(); self.hold.stop(); self.fade.stop(); self.out = True
        self.fade.setStartValue(self.bubble.windowOpacity()); self.fade.setEndValue(0.0); self.fade.start()
    def faded(self):
        if self.out:
            self.bubble.hide(); self.update(); self.out = False; cb, self.after = self.after, None
            if cb: cb()
    def clear(self):
        self.motion.stop(); self.typing.stop(); self.hold.stop(); self.fade.stop()
        self.callback = None; self.after = None; self.out = False; self.bubble.hide(); self.set_state("idle")


# =========================================================== smart search ===

def icon_font():
    fams = set(QFontDatabase.families())
    for name in ("Segoe Fluent Icons", "Segoe MDL2 Assets"):
        if name in fams: return name
    return None
GLYPHS = dict(setting="", web="", windows="", calc="", app="", suggest="")
LETTERS = dict(setting="⚙", web="⌕", windows="⌕", calc="=", app="▢", suggest="›")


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
        self.apply_theme(); self.resize(cfg["width"], 36)

    # ---------------------------------------------------------- look ---
    def apply_theme(self):
        fg, ph = ("#ffffff", "#c5c5cf") if self.dark else ("#1b1b1f", "#5f5f6b")
        self.entry.setStyleSheet(f"QLineEdit {{background:transparent;border:none;color:{fg};font-size:13px;padding:0;"
                                 f"selection-background-color:{ACCENT};}} QLineEdit:focus{{border:none;background:transparent;}}")
        pal = self.entry.palette(); pal.setColor(pal.ColorRole.PlaceholderText, QColor(ph)); self.entry.setPalette(pal)
        self.update()
    def set_theme(self, dark):
        if dark != self.dark: self.dark = dark; self.apply_theme()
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
            brand.mark(p, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s)); p.end(); return
        rad = r.height() / 2 if self.win11 else 2
        if not self.anchored:
            rad = r.height() / 2
        body = r.adjusted(.5, .5, -.5, -.5)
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
            p.fillRect(QRectF(r.left(), r.bottom() - 2, r.width(), 2), g); p.setClipping(False)
        s = min(15.0, r.height() * .46)
        brand.mark(p, QRectF(14, r.center().y() - s / 2, s, s))
        if self.chip:
            f = QFont(QApplication.font()); f.setPixelSize(11); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            w = QFontMetrics(f).horizontalAdvance(self.chip) + 14
            box = QRectF(r.right() - w - 8, r.center().y() - 9, w, 18)
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(139, 92, 246, 60 if self.dark else 40)); p.drawRoundedRect(box, 9, 9)
            p.setPen(QColor(brand.LILAC if self.dark else "#5b21b6")); p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.chip)
        p.end()
    def update_chip(self):
        """Right-hand chip says what Enter will do (Ask / Open / = …)."""
        q = self.entry.text().strip(); top = self.popup.current()
        self.chip = ({"ask": "Ask", "app": "Open", "setting": "Settings", "calc": "=", "web": "Web", "windows": "Search"}
                     .get(top.kind if top else classify(q), "Ask")) if q and self.width() > 200 and not self.compact else ""
        w = QFontMetrics(QApplication.font()).horizontalAdvance(self.chip) + 30 if self.chip else 10
        self.layout().setContentsMargins(34, 0, w, 0); self.update()
    def enterEvent(self, e): self.hover = True; self.update()
    def leaveEvent(self, e): self.hover = False; self.update()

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
            self.popup.set_items(search_results(q, self.apps))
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
        self.compact = value; self.entry.setVisible(not value); self.popup.set_compact(value)
        self.setCursor(Qt.CursorShape.PointingHandCursor if value else Qt.CursorShape.IBeamCursor)
        self.setToolTip("Ask Nebula" if value else ""); self.update()
    def busy(self, yes):
        for ent in (self.entry, self.popup_entry):
            ent.setEnabled(not yes); ent.setPlaceholderText("Nebula is thinking…" if yes else "Search or ask Nebula")
        if yes: self.popup.hide()
        self.update()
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
        w = min(self.cfg["width"], avail.width()); h = 36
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
    def __init__(self, callback): super().__init__(); self.callback = callback
    def nativeEventFilter(self, eventType, message):
        if sys.platform == "win32":
            from ctypes import wintypes
            m = wintypes.MSG.from_address(int(message))
            if m.message == 0x0312 and m.wParam == 0x4E42:
                QTimer.singleShot(0, self.callback); return True, 0
        return False, 0


# ============================================================= settings ===

class Preferences(GlassDialog):
    def __init__(self, app):
        super().__init__("Nebula settings"); self.app = app; c = app.cfg; self.setFixedWidth(520 + SHADOW * 2)
        b = self.body
        def section(name):
            l = QLabel(name.upper()); l.setObjectName("section"); b.addWidget(l)
            f, lay = card(); b.addWidget(f); return lay
        s = section("Assistant")
        self.key = QLineEdit(app.key); self.key.setEchoMode(QLineEdit.EchoMode.Password); self.key.setPlaceholderText("gsk_…"); self.key.setFixedWidth(220)
        s.addWidget(setting_row("Groq API key", '<a style="color:#c4b5fd;text-decoration:none" href="https://console.groq.com/keys">Get a free key ↗</a>', self.key))
        s.itemAt(s.count() - 1).widget().findChildren(QLabel)[1].setOpenExternalLinks(True)
        s.addWidget(divider())
        self.vision_toggle = Toggle(c["screen"]); s.addWidget(setting_row("Screen vision", "Send a screenshot with each prompt so Nebula can point at things.", self.vision_toggle))
        s.addWidget(divider())
        self.ocr = Toggle(c["ocr"]); s.addWidget(setting_row("Local text detection", "On-device OCR for more precise pointing.", self.ocr))
        s.addWidget(divider())
        self.actions = Toggle(c["actions"]); s.addWidget(setting_row("Click and type when I ask",
            "Only when a prompt asks (“click Save”, “type hi”). Esc stops it.", self.actions))
        s = section("Cursor")
        self.skin = QLineEdit(c["cursor_path"]); self.skin.setReadOnly(True); self.skin.setPlaceholderText("Nebula pointer (default)")
        pick = QPushButton("Browse"); pick.clicked.connect(self.pick); reset = QPushButton("Reset"); reset.setObjectName("ghost"); reset.clicked.connect(self.skin.clear)
        row = QWidget(); rl = QHBoxLayout(row); rl.setContentsMargins(0, 8, 0, 8); rl.setSpacing(6)
        lbl = QLabel("Image"); lbl.setFixedWidth(60); rl.addWidget(lbl); rl.addWidget(self.skin, 1); rl.addWidget(pick); rl.addWidget(reset); s.addWidget(row)
        s.addWidget(divider())
        self.cursor_size = QSpinBox(); self.cursor_size.setRange(20, 100); self.cursor_size.setValue(c["size"]); self.cursor_size.setSuffix(" px"); self.cursor_size.setFixedWidth(90)
        self.speed = QSpinBox(); self.speed.setRange(150, 2500); self.speed.setSingleStep(50); self.speed.setValue(c["speed"]); self.speed.setSuffix(" px/s"); self.speed.setFixedWidth(100)
        s.addWidget(setting_row("Size and speed", "PNG, GIF, WebP, ICO, CUR and ANI supported.", [self.cursor_size, self.speed]))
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
        hint = QLabel("Win key search still works as usual · Ctrl+Alt+Space focuses Nebula"); hint.setObjectName("muted"); b.addWidget(hint)
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        save = QPushButton("Save"); save.setObjectName("primary"); save.setDefault(True); save.clicked.connect(self.apply)
        b.addLayout(buttons(cancel, save))
    def full_box(self):
        try:
            cur = windows.searchbox_mode()
            if self.app.cfg.get("prev_searchbox") is None and cur is not None: self.app.cfg["prev_searchbox"] = int(cur)
            windows.set_searchbox_mode(2); settings.save(self.app.cfg); self.native.setEnabled(False); self.native.setText("Applied")
            self.app.tray.showMessage("Nebula Desk", "Windows Search now shows a search box. If it doesn't update, sign out or restart Explorer.")
        except Exception as e: warning("Couldn't change Windows Search", str(e))
    def pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose cursor", "", "Cursor graphics (*.png *.jpg *.jpeg *.webp *.gif *.ico *.cur *.ani *.bmp);;All files (*)",
                                           options=QFileDialog.Option.DontUseNativeDialog)
        if p: self.skin.setText(p)
    def apply(self):
        c = self.app.cfg.copy()
        try:
            read_skin(self.skin.text(), self.cursor_size.value())
            c.update(screen=self.vision_toggle.isChecked(), ocr=self.ocr.isChecked(), actions=self.actions.isChecked(), cursor_path=self.skin.text(),
                     size=self.cursor_size.value(), speed=self.speed.value(), width=self.bar_width.value(),
                     mode=["auto", "manual", "floating"][self.mode.currentIndex()], startup=self.start.isChecked())
            settings.set_key(self.key.text().strip()); settings.startup(c["startup"]); settings.save(c)
        except Exception as e: warning("Settings not saved", str(e)); return
        self.app.cfg.update(c); self.app.key = self.key.text().strip(); self.app.cursor.reload(); self.app.sync_menu(); self.app.layout(); self.accept()


# ============================================================ controller ===

class Controller(QObject):
    def __init__(self, qt):
        super().__init__(); self.qt = qt; self.cfg = settings.load(); self.key = settings.get_key(); self.agent = Agent(); self.bridge = Bridge()
        self.busy = False; self.hidden = False; self.capturing = False; self.discover_busy = False; self.dialog = None; self.reply_dialog = None
        self.steps = []; self.total = 0; self.history = []; self.last_reply = ""; self.last_code = ""; self.capture_rect = None; self.capture_dpr = 1.0
        self.prev_fg = None; self.acting = False; self.clicked = False; self.mouse_mark = None; self.apps = []; self.ticks = 0; self.shell_open = False
        try: self.cursor = Cursor(self.cfg)
        except Exception: self.cfg["cursor_path"] = ""; self.cursor = Cursor(self.cfg)
        self.bar = SearchBar(self.cfg); self.bar.sent.connect(self.submit); self.bar.chosen.connect(self.run_result)
        g = qt.primaryScreen().availableGeometry(); self.cursor.place((g.right() - 90, g.bottom() - 120)); self.cursor.show(); self.bar.reposition()
        self.tray = QSystemTrayIcon(brand.app_icon(), self); self.tray.setToolTip("Nebula Desk")
        m = self.menu = QMenu(); m.setWindowFlag(F.FramelessWindowHint, True); m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); m.setStyleSheet(STYLE)
        m.addAction("Ask Nebula\tCtrl+Alt+Space", self.focus_input)
        self.stop_action = m.addAction("Stop", self.abort); self.stop_action.setEnabled(False)
        m.addSeparator()
        self.vision = m.addAction("Screen vision"); self.vision.setCheckable(True); self.vision.triggered.connect(self.toggle_vision)
        self.act_toggle = m.addAction("Click and type when asked"); self.act_toggle.setCheckable(True); self.act_toggle.triggered.connect(self.toggle_actions)
        m.addSeparator()
        m.addAction("Last reply / code", self.show_code); m.addAction("Show demo", self.demo)
        m.addAction("Show / hide overlays", self.toggle); m.addAction("Settings…", self.open_settings)
        m.addSeparator()
        self.placement = m.addAction("Search: detecting…"); self.placement.setEnabled(False)
        m.addAction("Quit Nebula", self.quit)
        self.tray.setContextMenu(m); self.tray.activated.connect(self.activated); self.tray.show(); self.sync_menu()
        self.fallback_notified = False
        b = self.bridge
        b.result.connect(self.receive); b.failed.connect(self.error); b.discovered.connect(self.found); b.apps.connect(self.got_apps); b.acted.connect(self.action_done)
        self.fast = QTimer(self); self.fast.timeout.connect(self.frame); self.fast.start(16)
        self.timer = QTimer(self); self.timer.timeout.connect(self.layout); self.timer.start(250)
        self.discovery = QTimer(self); self.discovery.timeout.connect(self.discover); self.discovery.start(2500); self.discover()
        self.index_timer = QTimer(self); self.index_timer.timeout.connect(self.index_apps); self.index_timer.start(15 * 60 * 1000); self.index_apps()
        self.hotkey = Hotkey(self.focus_input); qt.installNativeEventFilter(self.hotkey); self.hotkey_ok = windows.register(self.bar.winId()) if windows.WIN else False
        if not self.key: QTimer.singleShot(400, lambda: self.tray.showMessage("Welcome to Nebula Desk", "Right-click the tray icon → Settings to add your Groq API key.", brand.app_icon()))
    def sync_menu(self):
        self.vision.setChecked(self.cfg["screen"]); self.act_toggle.setChecked(self.cfg["actions"])
    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger: self.focus_input()

    # ------------------------------------------------------------ loops ---
    def frame(self):
        """16 ms: follow taskbar slides; watch for Esc while acting."""
        if self.acting and windows.escape_down(): self.abort("Stopped. You pressed Esc.")
        if self.hidden or self.capturing or self.shell_open: return
        self.bar.track()
    def layout(self):
        fg = windows.foreground()
        if fg: self.prev_fg = fg; self.bar.return_to = fg
        if self.hidden or self.capturing: return
        self.ticks += 1
        if self.ticks % 8 == 0: self.bar.set_theme(windows.system_dark())
        # Never compete with Start/Search when the user presses Windows.
        self.shell_open = windows.shell_search_active()
        if self.shell_open: self.bar.hide(); self.bar.popup.hide(); self.bar.state = None; return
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

    # --------------------------------------------------------- commands ---
    def focus_input(self):
        if self.capturing: return
        self.hidden = False; self.cursor.show(); self.bar.reposition(); self.bar.focus_input()
    def run_result(self, r):
        try:
            if r.kind == "app": windows.launch(r.payload); self.toast(f"Opening {r.title}")
            elif r.kind == "setting": windows.open_uri(r.payload); self.toast(f"Opening {r.title} settings")
            elif r.kind == "calc": self.qt.clipboard().setText(str(r.payload).replace(",", "")); self.toast(f"{r.subtitle} = {r.payload}  ·  copied")
            elif r.kind == "web": QDesktopServices.openUrl(QUrl("https://www.bing.com/search?q=" + quote_plus(r.payload)))
            elif r.kind == "windows":
                self.bar.entry.clearFocus(); self.bar.popup.hide()
                threading.Thread(target=windows.open_native_search, args=(r.payload,), daemon=True).start()
        except Exception as e: self.toast(f"Couldn't open that: {e}")
    def toast(self, text):
        if self.busy: return
        self.cursor.show(); self.cursor.message(text, hold=1600)
    def open_settings(self):
        if self.busy: return
        if self.dialog: self.dialog.raise_(); self.dialog.activateWindow(); return
        self.dialog = Preferences(self); self.dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); self.dialog.finished.connect(self.prefs_closed)
        self.dialog.show(); self.dialog.raise_(); self.dialog.activateWindow()
    def prefs_closed(self, _): self.dialog = None; self.sync_menu()
    def toggle_vision(self, yes):
        if self.busy: self.sync_menu(); return
        if yes: yes = question("Turn on screen vision?", "Each prompt you send will include a screenshot of the current monitor and detected text, sent to Groq. Nothing is captured while idle.", "Turn on")
        self.cfg["screen"] = yes; self.sync_menu(); settings.save(self.cfg)
    def toggle_actions(self, yes):
        self.cfg["actions"] = yes; self.sync_menu(); settings.save(self.cfg)
    def toggle(self):
        if self.busy: return
        self.hidden = not self.hidden
        if self.hidden: self.cursor.clear(); self.cursor.hide(); self.bar.hide(); self.bar.popup.hide()
        else: self.cursor.show(); self.bar.state = None; self.layout()

    # -------------------------------------------------------- AI round ---
    def submit(self, prompt):
        if self.busy: return
        if not self.key: self.bar.entry.setText(prompt); self.open_settings(); return
        self.busy = True; self.bar.busy(True); self.cursor.clear(); self.capture_rect = None; self.stop_action.setEnabled(True)
        self.allow = bool(self.cfg["actions"] and wants_action(prompt))
        self.target_fg = self.prev_fg
        if self.cfg["screen"]:
            self.capturing = True; self.capture_screen = QGuiApplication.screenAt(QCursor.pos()) or self.qt.primaryScreen()
            self.cursor.hide(); self.cursor.bubble.hide(); self.bar.popup.hide()
            QTimer.singleShot(180, lambda: self.capture(prompt))
        else: self.request(prompt, None)
    def capture(self, prompt):
        try:
            s = self.capture_screen; g = s.geometry(); self.capture_rect = (g.x(), g.y(), g.width(), g.height()); self.capture_dpr = s.devicePixelRatio()
            pix = s.grabWindow(0)
            if pix.isNull(): raise RuntimeError("Screen capture unavailable")
            buf = QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if not pix.save(buf, "PNG"): raise RuntimeError("Screenshot encoding failed")
            raw = bytes(buf.data()); buf.close()
        except Exception as e:
            self.capturing = False; self.cursor.show(); self.layout(); self.error(str(e)); return
        self.capturing = False; self.cursor.show(); self.layout(); self.request(prompt, raw)
    def request(self, prompt, raw):
        self.pending = prompt; self.cursor.set_state("thinking")
        self.cursor.message("Looking at your screen…" if raw else "Thinking…", persistent=True)
        key = self.key; hist = tuple(self.history); ocr = self.cfg["ocr"]; allow = self.allow
        def work():
            try:
                plan, model, note = self.agent.ask(key, prompt, raw, hist, ocr, allow); self.bridge.result.emit(plan, model, note)
            except Exception as e: self.bridge.failed.emit(str(e)[:400])
        threading.Thread(target=work, daemon=True).start()
    def receive(self, plan, model, note):
        if not self.busy: return   # stopped while waiting
        self.cursor.clear(); self.last_reply = "\n\n".join(s.text for s in plan.steps); self.last_code = plan.code; self.steps = list(plan.steps)
        self.total = len(self.steps); self.clicked = False
        self.history = (self.history + [dict(user=self.pending, assistant=self.last_reply[:1200])])[-4:]
        self.tray.setToolTip("Nebula Desk · " + model)
        if note: self.tray.showMessage("Nebula Desk", note)
        if self.last_code: self.tray.showMessage("Code ready", "Open Last reply / code from the tray to review and copy.")
        self.mouse_mark = windows.cursor_pos()
        self.play()
    def play(self):
        if not self.busy: return
        if not self.steps: self.finish(); return
        s = self.steps.pop(0); n = self.total - len(self.steps)
        point = screen_point(s.point, self.capture_rect) if s.point and self.capture_rect else None
        a = s.action
        badge = {"click": "Click", "double_click": "Double-click", "right_click": "Right-click", "scroll": "Scroll", "type": "Type",
                 "key": "Keys", "launch": "Open", "wait": "Wait"}.get(a.kind, "") if a else ""
        step = f"{n}/{self.total}" if self.total > 1 else ""
        then = (lambda: self.perform(s)) if a else self.play
        self.cursor.set_state("acting" if a else "idle")
        self.cursor.go(point, lambda: self.cursor.message(s.text, then, hold=650 if a else 3000, badge=badge, step=step))
    def perform(self, s):
        """Run one explicitly requested action, off the UI thread."""
        if not self.busy: return
        a = s.action
        moved = self.mouse_mark and math.dist(self.mouse_mark, windows.cursor_pos()) > 60
        if moved or windows.escape_down(): self.abort("Stopped. You took over the mouse."); return
        self.acting = True
        if a.kind in POINTER_ACTIONS: self.cursor.pulse()
        target = physical_point(s.point, self.capture_rect, self.capture_dpr) if s.point and self.capture_rect else None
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
        self.acting = False; self.mouse_mark = windows.cursor_pos()
        if not self.busy: return
        if err: self.steps = []; self.cursor.set_state("idle"); self.cursor.message(err, self.finish); return
        self.play()
    def abort(self, text="Stopped."):
        if not self.busy: return
        self.steps = []; self.acting = False; self.cursor.clear(); self.cursor.message(text); self.finish()
    def finish(self):
        self.busy = False; self.acting = False; self.bar.busy(False); self.cursor.set_state("idle"); self.stop_action.setEnabled(False)
    def error(self, msg):
        if not self.busy: return
        self.cursor.clear(); self.cursor.show(); self.cursor.message(msg); self.finish()
    def demo(self):
        if self.busy: return
        self.busy = True; self.hidden = False; self.bar.busy(True); self.cursor.clear(); self.cursor.show(); self.layout()
        g = self.qt.primaryScreen().availableGeometry(); c = (g.center().x(), g.center().y())
        def last(): self.cursor.go((g.right() - 90, g.bottom() - 120), lambda: (self.cursor.set_state("idle"), self.cursor.message("I only click or type when you ask me to.", self.finish)))
        def ripple(): self.cursor.pulse(); self.cursor.message("Ask me to click or type and I'll do it, then hand the mouse back.", last, hold=2200, badge="Click")
        self.cursor.set_state("thinking")
        self.cursor.go(c, lambda: (self.cursor.set_state("idle"), self.cursor.message("Hi, I'm Nebula. I point things out on your screen with my own cursor.", ripple, hold=2200, step="1/2")))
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
        self.fast.stop(); self.timer.stop(); self.discovery.stop(); self.index_timer.stop()
        if self.hotkey_ok: windows.unregister(self.bar.winId())
        self.cursor.clear(); self.cursor.bubble.close(); self.cursor.close(); self.bar.popup.close(); self.bar.close(); self.tray.hide(); self.qt.quit()

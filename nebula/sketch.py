"""Nebula draws on your screen to point the way: loops around buttons, arrows,
boxes, underlines and marker highlights, sketched in with a pen-like stroke.
One click-through, transparent layer per monitor, shown only while there is
something drawn on it. Never captured in Nebula's own screenshots."""
import math
from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient, QFont, QFontMetrics, QGuiApplication
from PySide6.QtWidgets import QWidget, QApplication
from . import brand
from .core import sketch_ellipse, arrow_head

F = Qt.WindowType
PASSIVE = F.Tool | F.FramelessWindowHint | F.WindowStaysOnTopHint | F.WindowTransparentForInput | F.WindowDoesNotAcceptFocus
DRAW = .5          # seconds to sketch one mark
STAGGER = .28      # delay between marks


def _partial(path, k, n=72):
    """The first k (0..1) of a path, as a polyline: how a pen would have drawn it so far."""
    out = QPainterPath()
    if k <= 0: return out
    steps = max(2, int(n * min(1.0, k)))
    out.moveTo(path.pointAtPercent(0))
    for i in range(1, steps + 1): out.lineTo(path.pointAtPercent(min(1.0, k) * i / steps))
    return out


class Mark:
    """One drawing in the layer's own (local, logical) coordinates."""
    def __init__(self, kind, rect, tail=None, label="", start=0.0):
        self.kind = kind; self.rect = QRectF(rect); self.tail = QPointF(tail) if tail is not None else None
        self.label = label; self.start = start; self.path = self.build()

    def build(self):
        r = self.rect; p = QPainterPath()
        if self.kind == "circle":
            pts = sketch_ellipse((r.left(), r.top(), r.right(), r.bottom()), seed=r.left() + r.top())
            p.moveTo(*pts[0])
            for x, y in pts[1:]: p.lineTo(x, y)
        elif self.kind == "box":
            p.addRoundedRect(r.adjusted(-6, -5, 6, 5), 8, 8)
        elif self.kind == "underline":
            y = r.bottom() + 4; w = max(24.0, r.width()); p.moveTo(r.left() - 4, y)
            for i in range(1, 13):
                x = r.left() - 4 + (w + 8) * i / 12; p.lineTo(x, y + math.sin(i * 1.3) * 1.6)
        elif self.kind == "highlight":
            p.addRoundedRect(r.adjusted(-4, -3, 4, 3), 4, 4)
        elif self.kind == "arrow":
            tip = r.center(); tail = self.tail or (tip + QPointF(-80, -80))
            if r.width() > 4 and r.height() > 4:   # around a control: stop at its edge
                v = tip - tail; k = min((r.width() / 2 + 4) / abs(v.x()) if v.x() else 1e9, (r.height() / 2 + 4) / abs(v.y()) if v.y() else 1e9, .9)
                tip = tip - v * k
            v = tip - tail; d = math.hypot(v.x(), v.y()) or 1.0
            n = QPointF(-v.y() / d, v.x() / d) * min(40.0, d * .18)
            # stop just short of the target so the head doesn't cover it
            end = tip - v / d * 6
            p.moveTo(tail); p.quadTo((tail + end) / 2 + n, end)
        return p

    def bounds(self):
        b = self.path.boundingRect().adjusted(-20, -20, 20, 20)
        return b.united(QRectF(self.rect.topRight() + QPointF(0, -34), self.rect.topRight() + QPointF(220, 0))) if self.label else b


class SketchLayer(QWidget):
    """Full-monitor, click-through canvas."""
    def __init__(self, screen, cfg):
        super().__init__(None, PASSIVE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.cfg = cfg; self.screen_ref = screen; self.marks = []; self.fade = 1.0; self.fading = False
        self.clock = QElapsedTimer(); self.clock.start()
        self.timer = QTimer(self); self.timer.setInterval(16); self.timer.timeout.connect(self.tick)
        self.setGeometry(screen.geometry())

    def now(self): return self.clock.elapsed() / 1000.0

    def show_marks(self, marks):
        """marks: [(kind, QRectF global, QPointF|None global tail, label)]."""
        self.setGeometry(self.screen_ref.geometry()); o = QPointF(self.geometry().topLeft())
        t0 = self.now()
        self.marks = [Mark(k, QRectF(r).translated(-o), (QPointF(t) - o) if t is not None else None, lab, t0 + i * STAGGER)
                      for i, (k, r, t, lab) in enumerate(marks)]
        self.fade = 1.0; self.fading = False
        if not self.marks: self.hide(); return
        self.show(); self.raise_()
        try:
            from . import windows
            if windows.WIN: windows.keep_above(int(self.winId()))
        except Exception: pass
        if self.cfg.get("reduce_motion"):
            for m in self.marks: m.start = t0 - 10
            self.update()
        else: self.timer.start()

    def clear(self):
        if not self.marks: self.hide(); return
        if self.cfg.get("reduce_motion") or not self.isVisible():
            self.marks = []; self.hide(); return
        self.fading = True; self.timer.start()

    def tick(self):
        now = self.now()
        if self.fading:
            self.fade -= .016 / .25
            if self.fade <= 0: self.timer.stop(); self.marks = []; self.fading = False; self.fade = 1.0; self.hide(); return
        elif self.marks and all(now - m.start > DRAW + .4 for m in self.marks):
            self.timer.stop()
        self.update()

    def paintEvent(self, e):
        if not self.marks: return
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); now = self.now()
        for m in self.marks:
            k = max(0.0, min(1.0, (now - m.start) / DRAW)); k = 1 - (1 - k) ** 3
            if k <= 0: continue
            self.paint_mark(p, m, k)
        p.end()

    def pens(self, m, width):
        g = QLinearGradient(m.rect.topLeft(), m.rect.bottomRight() + QPointF(1, 1))
        a = QColor(brand.VIOLET); b = QColor(brand.CYAN)
        for c in (a, b): c.setAlphaF(self.fade)
        g.setColorAt(0, a); g.setColorAt(1, b)
        glow = QColor(brand.VIOLET); glow.setAlphaF(.22 * self.fade)
        cap = Qt.PenCapStyle.RoundCap; join = Qt.PenJoinStyle.RoundJoin
        return QPen(glow, width * 3.2, Qt.PenStyle.SolidLine, cap, join), QPen(g, width, Qt.PenStyle.SolidLine, cap, join)

    def paint_mark(self, p, m, k):
        if m.kind == "highlight":
            r = m.path.boundingRect(); w = r.width() * k
            c = QColor("#fde047"); c.setAlphaF(.32 * self.fade); p.setPen(Qt.PenStyle.NoPen); p.setBrush(c)
            p.drawRoundedRect(QRectF(r.left(), r.top(), w, r.height()), 4, 4)
        else:
            glow, pen = self.pens(m, 3.4 if m.kind != "arrow" else 3.8)
            part = _partial(m.path, k); p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(glow); p.drawPath(part); p.setPen(pen); p.drawPath(part)
            if m.kind == "arrow" and k > .82:
                tip = m.path.pointAtPercent(1.0); before = m.path.pointAtPercent(.9)
                a, b = arrow_head((tip.x(), tip.y()), (before.x(), before.y()), 16 * min(1.0, (k - .82) / .18))
                head = QPainterPath(); head.moveTo(QPointF(*a)); head.lineTo(tip); head.lineTo(QPointF(*b))
                p.setPen(glow); p.drawPath(head); p.setPen(pen); p.drawPath(head)
        if m.label and k >= 1:
            f = QFont(QApplication.font()); f.setPixelSize(12); f.setWeight(QFont.Weight.DemiBold); p.setFont(f)
            text = QFontMetrics(f).elidedText(m.label, Qt.TextElideMode.ElideRight, 200); w = QFontMetrics(f).horizontalAdvance(text) + 18
            if m.kind == "arrow":   # label the arrow at its tail, away from what it points at
                start = m.path.pointAtPercent(0); tip = m.path.pointAtPercent(1)
                box = QRectF(start.x() - w / 2, start.y() + (-30 if start.y() <= tip.y() else 8), w, 22)
            else:
                anchor = m.rect.topRight(); box = QRectF(anchor.x() + 10, anchor.y() - 30, w, 22)
            box.moveLeft(max(8.0, min(box.left(), self.width() - w - 8)))
            if box.right() > self.width() - 8: box.moveRight(anchor.x() - 10)
            if box.top() < 8: box.moveTop(anchor.y() + 12)
            g = QLinearGradient(box.topLeft(), box.topRight()); c1 = QColor(brand.VIOLET); c2 = QColor("#6366f1")
            for c in (c1, c2): c.setAlphaF(.95 * self.fade)
            g.setColorAt(0, c1); g.setColorAt(1, c2)
            p.setPen(QPen(QColor(255, 255, 255, int(200 * self.fade)), 1)); p.setBrush(g); p.drawRoundedRect(box, 11, 11)
            p.setPen(QColor(255, 255, 255, int(255 * self.fade))); p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class Sketchbook:
    """The layers for every monitor, created on first use."""
    def __init__(self, cfg): self.cfg = cfg; self.layers = {}
    def layer(self, screen):
        key = screen.name() or str(id(screen))
        if key not in self.layers: self.layers[key] = SketchLayer(screen, self.cfg)
        layer = self.layers[key]; layer.screen_ref = screen; return layer
    def draw(self, marks):
        """marks: [(kind, QRectF global logical, QPointF|None tail, label)] on any monitors."""
        groups = {}
        for mk in marks:
            scr = QGuiApplication.screenAt(mk[1].center().toPoint()) or QGuiApplication.primaryScreen()
            if scr: groups.setdefault(scr, []).append(mk)
        for key, layer in self.layers.items():
            if layer.screen_ref not in groups: layer.clear()
        for scr, items in groups.items(): self.layer(scr).show_marks(items)
    def clear(self):
        for layer in self.layers.values(): layer.clear()
    def hide_now(self):
        for layer in self.layers.values(): layer.timer.stop(); layer.marks = []; layer.hide()
    def visible(self): return any(l.isVisible() for l in self.layers.values())
    def close(self):
        for layer in self.layers.values(): layer.close()
        self.layers = {}

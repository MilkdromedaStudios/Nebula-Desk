"""Compact Fluent-style dark surfaces. Painted with Qt; no private compositor APIs."""
from PySide6.QtCore import Qt, QRectF, QPointF, QPropertyAnimation, QEasingCurve, Property, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QPalette, QFont, QPainterPath
from PySide6.QtWidgets import (QDialog, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QCheckBox,
                               QFrame, QSizePolicy)
from . import brand

ACCENT = brand.VIOLET
TEXT = "#f2f2f7"; MUTED = "#a1a1b4"; SUBTLE = "#6f6f84"
PANEL = QColor(30, 30, 40, 248); STROKE = QColor(255, 255, 255, 26)
SHADOW = 14  # transparent margin around painted panels

STYLE = f"""
QWidget {{ color:{TEXT}; font-family:'Segoe UI Variable Text','Segoe UI'; font-size:12px; }}
QLabel {{ background:transparent; }}
QLabel#muted {{ color:{MUTED}; font-size:11px; }}
QLabel#section {{ color:{MUTED}; font-size:11px; font-weight:600; letter-spacing:.4px; padding:2px 2px 0 2px; }}
QLabel#title {{ font-size:13px; font-weight:600; }}
QLabel#pagetitle {{ font-size:18px; font-weight:600; padding:0 2px; }}
QListWidget#nav {{ background:transparent; border:none; outline:none; }}
QListWidget#nav::item {{ padding:0 10px; border-radius:6px; margin:1px 0; color:{MUTED}; }}
QListWidget#nav::item:hover {{ background:rgba(255,255,255,12); color:{TEXT}; }}
QListWidget#nav::item:selected {{ background:rgba(139,92,246,70); color:white; }}
QFrame#card {{ background:rgba(255,255,255,9); border:1px solid rgba(255,255,255,16); border-radius:8px; }}
QFrame#divider {{ background:rgba(255,255,255,24); max-height:1px; min-height:1px; border:none; }}
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox {{
 background:rgba(255,255,255,12); border:1px solid rgba(255,255,255,22); border-bottom:1px solid rgba(255,255,255,60);
 border-radius:6px; padding:4px 8px; min-height:20px; selection-background-color:{ACCENT};
}}
QLineEdit:hover,QSpinBox:hover,QComboBox:hover {{ background:rgba(255,255,255,18); }}
QLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus,QComboBox:focus {{ background:rgba(10,10,18,200); border-bottom:2px solid {ACCENT}; }}
QPlainTextEdit {{ font-family:'Cascadia Mono','Consolas'; font-size:12px; padding:8px; }}
QSpinBox::up-button,QSpinBox::down-button {{ width:0; border:none; }}
QComboBox::drop-down {{ border:none; width:22px; }}
QComboBox QAbstractItemView {{ background:#26262f; color:{TEXT}; border:1px solid rgba(255,255,255,30); border-radius:6px; padding:4px; outline:none; selection-background-color:rgba(255,255,255,22); }}
QPushButton {{ background:rgba(255,255,255,15); border:1px solid rgba(255,255,255,20); border-bottom-color:rgba(255,255,255,10);
 border-radius:6px; padding:5px 14px; min-height:18px; }}
QPushButton:hover {{ background:rgba(255,255,255,24); }}
QPushButton:pressed {{ background:rgba(255,255,255,10); color:{MUTED}; }}
QPushButton:disabled {{ color:{SUBTLE}; }}
QPushButton#primary {{ background:{ACCENT}; color:white; border:1px solid rgba(255,255,255,40); font-weight:600; }}
QPushButton#primary:hover {{ background:#9b74fa; }}
QPushButton#primary:pressed {{ background:#7c4ddb; }}
QPushButton#ghost {{ background:transparent; border:none; color:{MUTED}; padding:2px 6px; }}
QPushButton#ghost:hover {{ background:rgba(255,255,255,16); color:white; }}
QPushButton#close {{ background:transparent; border:none; border-radius:6px; padding:0; min-height:0; font-size:12px; color:{MUTED}; }}
QPushButton#close:hover {{ background:#c42b1c; color:white; }}
QMenu {{ background:rgba(34,34,44,250); border:1px solid rgba(255,255,255,26); padding:4px; border-radius:8px; }}
QMenu::item {{ padding:6px 22px 6px 10px; border-radius:5px; }}
QMenu::item:selected {{ background:rgba(255,255,255,20); }}
QMenu::item:disabled {{ color:{SUBTLE}; }}
QMenu::indicator {{ width:12px; height:12px; left:4px; }}
QMenu::separator {{ height:1px; background:rgba(255,255,255,20); margin:4px 6px; }}
QToolTip {{ background:#2b2b35; color:{TEXT}; border:1px solid rgba(255,255,255,30); padding:4px 6px; border-radius:4px; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:rgba(255,255,255,50); border-radius:3px; min-height:24px; }}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{ background:transparent; }}
"""


def install_theme(app):
    app.setStyle("Fusion")
    f = QFont("Segoe UI Variable Text"); f.setPixelSize(12); app.setFont(f)
    p = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: "#1e1e28", QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: "#17171f", QPalette.ColorRole.AlternateBase: "#24242e",
        QPalette.ColorRole.Text: TEXT, QPalette.ColorRole.Button: "#2c2c37",
        QPalette.ColorRole.ButtonText: TEXT, QPalette.ColorRole.Highlight: ACCENT,
        QPalette.ColorRole.HighlightedText: "#ffffff", QPalette.ColorRole.PlaceholderText: SUBTLE,
        QPalette.ColorRole.ToolTipBase: "#2b2b35", QPalette.ColorRole.ToolTipText: TEXT,
    }.items(): p.setColor(role, QColor(color))
    app.setPalette(p); app.setStyleSheet(STYLE); app.setWindowIcon(brand.app_icon())


def draw_shadow(p, rect, radius, depth=SHADOW, strength=70):
    """Soft layered shadow around rect (inside a transparent margin)."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(depth, 0, -1):
        a = int(strength * (1 - i / depth) ** 2 / depth * 2.2)
        p.setPen(QPen(QColor(0, 0, 0, a), 1))
        p.drawRoundedRect(QRectF(rect).adjusted(-i + .5, -i + 2.5, i - .5, i - .5), radius + i, radius + i)


def draw_panel(p, rect, radius=10, shadow=True, fill=None, opaque=False):
    r = QRectF(rect).adjusted(.5, .5, -.5, -.5)
    if shadow: draw_shadow(p, r, radius)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(fill or PANEL)
    if opaque: c.setAlpha(255)
    p.setPen(QPen(STROKE, 1)); p.setBrush(c); p.drawRoundedRect(r, radius, radius)
    # 1px top highlight like Fluent's elevation edge
    p.setPen(QPen(QColor(255, 255, 255, 18), 1)); p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius - 1, radius - 1)


# compatibility name used by older code paths
def draw_glass(p, rect, radius=10, opaque=False):
    draw_panel(p, rect, radius, shadow=False, opaque=opaque)


class Toggle(QCheckBox):
    """Fluent toggle switch."""
    def __init__(self, checked=False, parent=None):
        super().__init__(parent); self.setChecked(checked); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self.anim = QPropertyAnimation(self, b"knob", self); self.anim.setDuration(140)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(lambda v: (self.anim.stop(), self.anim.setStartValue(self._pos),
                                        self.anim.setEndValue(1.0 if v else 0.0), self.anim.start()))
        self.setFixedSize(40, 20)
    def sizeHint(self): return QSize(40, 20)
    def hitButton(self, pos): return self.rect().contains(pos)
    def get_knob(self): return self._pos
    def set_knob(self, v): self._pos = v; self.update()
    knob = Property(float, get_knob, set_knob)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1); on = self._pos
        track = QColor(ACCENT) if on > .5 else QColor(255, 255, 255, 0)
        p.setPen(Qt.PenStyle.NoPen if on > .5 else QPen(QColor(255, 255, 255, 150), 1))
        p.setBrush(track); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = 12 if not self.underMouse() else 14
        x = r.left() + 4 + (r.width() - 8 - d) * on; y = r.center().y() - d / 2
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("white") if on > .5 else QColor(255, 255, 255, 200))
        p.drawEllipse(QRectF(x, y, d, d)); p.end()
    def enterEvent(self, e): self.update(); super().enterEvent(e)
    def leaveEvent(self, e): self.update(); super().leaveEvent(e)


def card():
    f = QFrame(); f.setObjectName("card"); lay = QVBoxLayout(f); lay.setContentsMargins(12, 4, 12, 4); lay.setSpacing(0)
    return f, lay


def setting_row(title, note, control):
    w = QWidget(); row = QHBoxLayout(w); row.setContentsMargins(0, 7, 0, 7); row.setSpacing(12)
    text = QVBoxLayout(); text.setSpacing(1)
    t = QLabel(title); text.addWidget(t)
    if note:
        n = QLabel(note); n.setObjectName("muted"); n.setWordWrap(True); text.addWidget(n)
    row.addLayout(text, 1)
    if isinstance(control, (list, tuple)):
        for c in control: row.addWidget(c)
    elif control is not None: row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    return w


def divider():
    d = QFrame(); d.setObjectName("divider"); d.setFixedHeight(1); d.setAutoFillBackground(False)
    d.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); return d


class TitleBar(QWidget):
    def __init__(self, title, dialog):
        super().__init__(); self.dialog = dialog
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(8)
        icon = QLabel(); icon.setPixmap(brand.app_icon().pixmap(18, 18)); row.addWidget(icon)
        t = QLabel(title); t.setObjectName("title"); row.addWidget(t, 1)
        close = QPushButton("✕"); close.setObjectName("close"); close.setFixedSize(30, 26)
        close.setAccessibleName("Close"); close.clicked.connect(dialog.reject); row.addWidget(close)
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove(); e.accept()


class GlassDialog(QDialog):
    def __init__(self, title, subtitle=""):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Nebula Desk · " + title)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        outer = QVBoxLayout(self); outer.setContentsMargins(SHADOW, SHADOW - 4, SHADOW, SHADOW + 2)
        self.frame = QWidget(); outer.addWidget(self.frame)
        self.body = QVBoxLayout(self.frame); self.body.setContentsMargins(14, 10, 10, 14); self.body.setSpacing(10)
        self.body.addWidget(TitleBar(title, self))
        if subtitle:
            sub = QLabel(subtitle); sub.setObjectName("muted"); sub.setWordWrap(True)
            sub.setContentsMargins(0, 0, 4, 0); self.body.addWidget(sub)
    def paintEvent(self, event):
        p = QPainter(self)
        draw_panel(p, QRectF(self.rect()).adjusted(SHADOW, SHADOW - 4, -SHADOW, -SHADOW - 2), 10)
        p.end()


def buttons(*items):
    row = QHBoxLayout(); row.setSpacing(8); row.addStretch()
    for b in items: row.addWidget(b)
    return row


def question(title, message, ok="Enable", no="Cancel"):
    d = GlassDialog(title, message); d.setMinimumWidth(380)
    cancel = QPushButton(no); cancel.clicked.connect(d.reject)
    yes = QPushButton(ok); yes.setObjectName("primary"); yes.clicked.connect(d.accept); yes.setDefault(True)
    d.body.addLayout(buttons(cancel, yes))
    return d.exec() == QDialog.DialogCode.Accepted


def warning(title, message):
    d = GlassDialog(title, message); d.setMinimumWidth(380)
    ok = QPushButton("OK"); ok.setObjectName("primary"); ok.clicked.connect(d.accept)
    d.body.addLayout(buttons(ok)); d.exec()

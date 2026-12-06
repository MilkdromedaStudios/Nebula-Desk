"""A vector pet cursor with a precise top-left pointing tip and a glass home."""
import math
from PySide6.QtCore import Qt, QPoint, QPointF, QRect, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient, QCursor, QGuiApplication
from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QVBoxLayout, QLineEdit, QPushButton, QProgressBar
from .glass import STYLE, SHADOW, draw_panel
from . import brand

def paint_pet(p, rect, mood="happy", blink=False, palette=None, pointing=True):
    """Draw the entire character in the supplied box; no external assets."""
    if rect.width()<=0 or rect.height()<=0: return
    p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.left(),rect.top()); p.scale(rect.width()/30,rect.height()/30)
    top,bottom=palette or ("#b9a7ff","#7963e8")
    if pointing:
        # First vertex is the pointer tip. Rounded cheeks and a tiny tail make
        # the character visually distinct from an ordinary Windows arrow.
        body=QPainterPath(); body.moveTo(1,1); body.quadTo(0,0,4,1)
        body.lineTo(23,8); body.quadTo(29,11,27,17)
        body.quadTo(25,22,20,22); body.lineTo(15,22)
        body.lineTo(11,27); body.quadTo(8,30,7,25); body.lineTo(1,1)
    else:
        body=QPainterPath(); body.addRoundedRect(QRectF(2,4,26,23),10,10)
    g=QLinearGradient(1,1,28,27); g.setColorAt(0,QColor(top)); g.setColorAt(1,QColor(bottom))
    p.save(); p.translate(0,1.2); p.fillPath(body,QColor(0,0,0,100)); p.restore()
    p.setBrush(g); p.setPen(QPen(QColor("#f4efff"),1.25,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)); p.drawPath(body)
    # Face: expressive even at 20–30 px. Blink/sleep, curious, focus, joy.
    ink=QColor("#221b42"); p.setPen(QPen(ink,1.45,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap)); p.setBrush(ink)
    ex=(10.5,18.5) if pointing else (10.5,19.5); ey=13.1 if pointing else 14
    if blink or mood in ("sleep","happy"):
        for x in ex:
            path=QPainterPath(); path.moveTo(x-2,ey+.1); path.quadTo(x,ey+2 if mood=="sleep" else ey-2.6,x+2,ey+.1); p.drawPath(path)
    else:
        for x in ex: p.drawEllipse(QPointF(x,ey),1.55,2.1 if mood=="curious" else 1.65)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if mood=="thinking":
        p.drawEllipse(QPointF(15,ey+4.8),1.25,1.25)
    elif mood=="sleep":
        p.drawLine(QPointF(13,ey+4.8),QPointF(16,ey+4.8))
    else:
        smile=QPainterPath(); smile.moveTo(12.4,ey+4); smile.quadTo(15,ey+7,17.6,ey+4); p.drawPath(smile)
    if mood in ("happy","play","feed"):
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255,154,204,185))
        for x in (7.8,21.4): p.drawEllipse(QPointF(x,ey+3),1.7,.9)
    p.restore()

class Avatar(QWidget):
    def __init__(self,companion,parent=None):
        super().__init__(parent); self.companion=companion; self.mood="happy"; self.setFixedSize(88,88)
    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(139,92,246,36)); p.drawEllipse(QRectF(self.rect()).adjusted(2,2,-2,-2))
        paint_pet(p,QRectF(self.rect()).adjusted(9,9,-9,-9),self.mood,palette=self.companion.palette)
        p.end()

def popup_position(anchor, size, area):
    """Choose the side facing into the work area (also for top/side trays)."""
    if anchor.isEmpty(): anchor=QRect(area.center(),area.center())
    c=anchor.center(); w,h=size.width(),size.height()
    candidates=[QPoint(c.x()-w//2,anchor.top()-h-5),QPoint(c.x()-w//2,anchor.bottom()+6),
                QPoint(anchor.left()-w-5,c.y()-h//2),QPoint(anchor.right()+6,c.y()-h//2)]
    # Prefer the direction away from the nearest work-area edge.
    distances=[abs(c.y()-area.bottom()),abs(c.y()-area.top()),abs(c.x()-area.right()),abs(c.x()-area.left())]
    for i in sorted(range(4),key=lambda i:distances[i]):
        pos=candidates[i]
        if area.contains(QRect(pos,size)): return pos
    pos=candidates[min(range(4),key=lambda i:distances[i])]
    return QPoint(max(area.left(),min(pos.x(),area.right()-w+1)),max(area.top(),min(pos.y(),area.bottom()-h+1)))

class PetHome(QWidget):
    """Native Qt popup, not a dialog: closes on outside click or Escape."""
    def __init__(self,app):
        super().__init__(None,Qt.WindowType.Popup|Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE); self.app=app; self.setFixedWidth(326)
        self.setAccessibleName("Nebula companion menu")
        self.body=QVBoxLayout(self); self.body.setContentsMargins(SHADOW+12,SHADOW+9,SHADOW+12,SHADOW+10); self.body.setSpacing(9)
        row=QHBoxLayout(); self.avatar=Avatar(app.pet); self.avatar.setFixedSize(64,64); row.addWidget(self.avatar)

        info=QVBoxLayout(); self.name=QLineEdit(app.pet.name); self.name.setMaxLength(24); self.name.setAccessibleName("Companion name")
        self.name.editingFinished.connect(self.rename); info.addWidget(self.name)
        self.rank=QLabel(); self.rank.setStyleSheet("font-size:15px;font-weight:600;color:#d5c6ff;"); info.addWidget(self.rank)
        self.dust=QLabel(); info.addWidget(self.dust); row.addLayout(info,1); self.body.addLayout(row)
        self.xp=QProgressBar(); self.xp.setRange(0,50); self.xp.setTextVisible(False); self.xp.setFixedHeight(8)
        self.xp.setStyleSheet("QProgressBar{background:#353344;border:none;border-radius:4px;}QProgressBar::chunk{background:#b4a0fa;border-radius:4px;}")
        self.body.addWidget(self.xp); self.detail=QLabel(); self.detail.setObjectName("muted"); self.body.addWidget(self.detail)
        self.message=QLabel("Happy to see you!"); self.message.setWordWrap(True); self.body.addWidget(self.message)
        row=QHBoxLayout()
        for key,label in (("pet","♥  Pet"),("feed","✦  Feed"),("play","▷  Play")):
            b=QPushButton(label); b.clicked.connect(lambda checked=False,k=key:self.interact(k)); row.addWidget(b)
        self.body.addLayout(row)
        self.toggle=QPushButton(); self.toggle.clicked.connect(self.toggle_mode); self.body.addWidget(self.toggle)
        row=QHBoxLayout()
        ask=QPushButton("Ask Nebula"); ask.clicked.connect(lambda:self.command("focus_input")); row.addWidget(ask)
        self.recall=QPushButton("Come out"); self.recall.clicked.connect(lambda:self.command("toggle_pet_presence")); row.addWidget(self.recall)
        self.body.addLayout(row)
        settings=QPushButton("Settings"); settings.setObjectName("ghost"); settings.clicked.connect(lambda:self.command("open_settings")); self.body.addWidget(settings)
        self.refresh()
    def paintEvent(self,event):
        p=QPainter(self); draw_panel(p,QRectF(self.rect()).adjusted(SHADOW,SHADOW,-SHADOW,-SHADOW),14,fill=QColor(26,25,38,245)); p.end()
    def open_at(self,anchor):
        if anchor.isEmpty(): anchor=QRect(QCursor.pos(),QCursor.pos())
        scr=QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        self.adjustSize(); self.move(popup_position(anchor,self.size(),scr.availableGeometry()))
        self.show(); self.raise_(); self.setFocus(Qt.FocusReason.PopupFocusReason)
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape: self.hide(); event.accept()
        else: super().keyPressEvent(event)
    def command(self,name):
        self.hide(); getattr(self.app,name)()
    def rename(self):
        self.app.pet.name=self.name.text().strip()[:24] or "Nebula"; self.name.setText(self.app.pet.name); self.app.save_pet()
    def refresh(self):
        p=self.app.pet; self.rank.setText(f"Level {p.level} · {p.stage}"); self.dust.setText(f"✦ {p.dust} Stardust")
        self.xp.setValue(p.progress); self.detail.setText(f"{p.progress}/50 XP · {p.tasks} tasks · {p.pats} pats · {p.games} games")
        self.avatar.update(); self.toggle.setText("Turn pet appearance off" if self.app.cfg.get("pet_mode",True) else "Turn pet appearance on")
        c=getattr(self.app,"cursor",None)
        self.recall.setText("Send home" if c and c.isVisible() and not c.home else "Come out")
    def interact(self,kind):
        if not getattr(self.app,"busy",False): self.hide()
        self.message.setText(self.app.pet_care(kind)); self.avatar.mood={"pet":"happy","feed":"feed","play":"play"}[kind]; self.refresh()
    def toggle_mode(self):
        self.app.set_pet_mode(not self.app.cfg.get("pet_mode",True)); self.refresh()

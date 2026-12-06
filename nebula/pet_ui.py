"""A vector pet cursor with a precise top-left pointing tip and a glass home."""
import math
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient
from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QLineEdit, QPushButton, QProgressBar
from .glass import GlassDialog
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
        p.setBrush(QColor(139,92,246,36)); p.drawEllipse(QRectF(2,2,84,84))
        paint_pet(p,QRectF(12,12,64,64),self.mood,palette=self.companion.palette)
        p.end()

class PetHome(GlassDialog):
    def __init__(self,app):
        super().__init__("Companion","A little friend for your desktop. Your AI works the same at every level.")
        self.app=app; self.setMinimumWidth(400)
        row=QHBoxLayout(); self.avatar=Avatar(app.pet); row.addWidget(self.avatar)
        from PySide6.QtWidgets import QVBoxLayout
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
        hint=QLabel("Completed AI tasks earn 10 XP and 3 Stardust. New colors unlock at levels 5, 15 and 30. Snacks are always available. No decay, no chores, no API calls for care.")
        hint.setWordWrap(True); hint.setObjectName("muted"); self.body.addWidget(hint)
        self.toggle=QPushButton(); self.toggle.clicked.connect(self.toggle_mode); self.body.addWidget(self.toggle)
        self.refresh()
    def rename(self):
        self.app.pet.name=self.name.text().strip()[:24] or "Nebula"; self.name.setText(self.app.pet.name); self.app.save_pet()
    def refresh(self):
        p=self.app.pet; self.rank.setText(f"Level {p.level} · {p.stage}"); self.dust.setText(f"✦ {p.dust} Stardust")
        self.xp.setValue(p.progress); self.detail.setText(f"{p.progress}/50 XP · {p.tasks} tasks · {p.pats} pats · {p.games} games")
        self.avatar.update(); self.toggle.setText("Turn pet appearance off" if self.app.cfg.get("pet_mode",True) else "Turn pet appearance on")
    def interact(self,kind):
        self.message.setText(self.app.pet_care(kind)); self.avatar.mood={"pet":"happy","feed":"feed","play":"play"}[kind]; self.refresh()
    def toggle_mode(self):
        self.app.set_pet_mode(not self.app.cfg.get("pet_mode",True)); self.refresh()

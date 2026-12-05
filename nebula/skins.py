import io
from pathlib import Path
from PIL import Image, ImageSequence
from PySide6.QtCore import Qt,QPointF
from PySide6.QtGui import QColor,QPainter,QPen,QPixmap,QPolygonF
from .core import ani_frames
def default_pixmap(size):
    p=QPixmap(size,size); p.fill(Qt.GlobalColor.transparent)
    q=QPainter(p); q.setRenderHint(QPainter.RenderHint.Antialiasing)
    q.scale(size/40,size/40); q.setPen(QPen(QColor("#eef0ff"),1.5)); q.setBrush(QColor("#a78bfa"))
    q.drawPolygon(QPolygonF([QPointF(3,2),QPointF(34,24),QPointF(20,26),QPointF(13,37)])); q.end()
    return p
def read_skin(path,size):
    if not path: return [(default_pixmap(size),100)]
    p=Path(path)
    if p.stat().st_size>20*1024*1024: raise ValueError("Cursor files must be under 20 MB")
    out=[]
    def add(im,ms):
        im=im.convert("RGBA"); im.thumbnail((size,size),Image.Resampling.LANCZOS)
        buf=io.BytesIO(); im.save(buf,"PNG"); pm=QPixmap()
        if not pm.loadFromData(buf.getvalue(),"PNG"): raise ValueError("Invalid image")
        out.append((pm,max(16,min(10000,int(ms or 100)))))
    if p.suffix.lower()==".ani":
        for frame,ms in ani_frames(p.read_bytes()):
            with Image.open(io.BytesIO(frame)) as im: add(im,ms)
    else:
        with Image.open(p) as im:
            for i,frame in enumerate(ImageSequence.Iterator(im)):
                if i>=512: break
                add(frame,frame.info.get("duration",100))
    if not out: raise ValueError("No cursor frames")
    return out

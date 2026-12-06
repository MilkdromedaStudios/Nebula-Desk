"""Custom cursor graphics. The built-in pointer is vector-drawn in brand.py."""
import io
from pathlib import Path
from PIL import Image, ImageSequence
from PySide6.QtGui import QPixmap
from .core import ani_frames
from . import brand
def default_pixmap(size,cfg=None):
    fill,outline,_=brand.cursor_colors(cfg or {})
    return brand.render_pointer(round(size*.66),1.0,fill=fill,outline=outline)[0]
def read_skin(path,size):
    """[] means: use the built-in Nebula pointer."""
    if not path: return []
    p=Path(path)
    if p.stat().st_size>20*1024*1024: raise ValueError("Cursor files must be under 20 MB")
    out=[]
    def add(im,ms):
        im=im.convert("RGBA"); im.thumbnail((size*2,size*2),Image.Resampling.LANCZOS)
        buf=io.BytesIO(); im.save(buf,"PNG"); pm=QPixmap()
        if not pm.loadFromData(buf.getvalue(),"PNG"): raise ValueError("Invalid image")
        pm.setDevicePixelRatio(max(1.0,max(pm.width(),pm.height())/size))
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

"""Export the vector app icon to assets/nebula.ico (+ PNG) for the EXE and installer.
Usage: python tools/make_icon.py"""
import io, os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication
app = QGuiApplication([])
from nebula.brand import icon_image, SIZES

def pil(size):
    buf = QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly); icon_image(size).save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")

out = ROOT / "assets"; out.mkdir(exist_ok=True)
images = {s: pil(s) for s in SIZES}
images[256].save(out / "nebula.ico", sizes=[(s, s) for s in SIZES],
                 append_images=[images[s] for s in SIZES if s != 256])
images[256].save(out / "nebula.png")
print("Wrote", out / "nebula.ico")

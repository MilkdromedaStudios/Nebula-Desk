"""Custom cursor graphics. The built-in pointer is vector-drawn in brand.py."""
import io
import struct
from itertools import islice
from pathlib import Path
from PIL import Image, ImageSequence
from PySide6.QtGui import QPixmap
from .core import ani_frames
from . import brand
def default_pixmap(size, cfg=None):
    return brand.render_cursor(size, 1.0, cfg or {})[0]


CUR_MAGIC = b"\0\0\2\0"


def _cursor_stream(data):
    """Select the largest CUR image and extract it from its directory."""
    if not data.startswith(CUR_MAGIC):
        return io.BytesIO(data)

    if len(data) < 6:
        raise ValueError("Truncated CUR file")
    count = struct.unpack_from("<H", data, 4)[0]
    directory_end = 6 + count * 16
    if not count or directory_end > len(data):
        raise ValueError("Invalid CUR image directory")
    entries = range(6, directory_end, 16)
    entry = max(entries, key=lambda i: (data[i] or 256) * (data[i + 1] or 256))
    length, offset = struct.unpack_from("<II", data, entry + 8)
    if not length or offset < directory_end or offset + length > len(data):
        raise ValueError("Invalid CUR image offset")
    image = data[offset:offset + length]
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return io.BytesIO(image)

    # Pillow handles DIB-backed CUR images. Give it just the chosen entry so
    # it does not discard rectangular or 256 px variants during selection.
    single = CUR_MAGIC + b"\x01\x00" + data[entry:entry + 12] + struct.pack("<I", 22)
    return io.BytesIO(single + image)


def read_skin(path, size, *, first_frame_only=False):
    """[] means: use the built-in Nebula pointer."""
    if not path:
        return []
    p = Path(path)
    if p.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Cursor files must be under 20 MB")

    out = []

    def add(im, ms):
        im = im.convert("RGBA")
        longest = max(im.size)
        if longest < size:
            dimensions = tuple(max(1, round(n * size / longest)) for n in im.size)
            im = im.resize(dimensions, Image.Resampling.LANCZOS)
        else:
            im.thumbnail((size * 2, size * 2), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        pm = QPixmap()
        if not pm.loadFromData(buf.getvalue(), "PNG"):
            raise ValueError("Invalid image")
        pm.setDevicePixelRatio(max(pm.width(), pm.height()) / size)
        out.append((pm, max(16, min(10000, int(ms or 100)))))

    if p.suffix.lower() == ".ani":
        frames = ani_frames(p.read_bytes())
        for frame, ms in frames[:1] if first_frame_only else frames:
            with Image.open(_cursor_stream(frame)) as im:
                add(im, ms)
    else:
        with p.open("rb") as stream:
            magic = stream.read(4)
            stream.seek(0)
            source = _cursor_stream(stream.read()) if magic == CUR_MAGIC else stream
            with Image.open(source) as im:
                limit = 1 if first_frame_only else 512
                for frame in islice(ImageSequence.Iterator(im), limit):
                    add(frame, frame.info.get("duration", 100))
    if not out:
        raise ValueError("No cursor frames")
    return out

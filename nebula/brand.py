"""Nebula's visual identity: app icon, pointer and sparkle, drawn as vectors so
they stay crisp at every size and DPI."""
import math
from PIL import Image, ImageFilter
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)

VIOLET = "#8b5cf6"; LILAC = "#c4b5fd"; CYAN = "#38bdf8"; PINK = "#f472b6"; INK = "#0d0b1f"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def rounded_poly(points, radii):
    """Closed polygon with a corner radius per vertex."""
    path = QPainterPath(); n = len(points)
    def cut(a, b, r):
        dx, dy = b.x() - a.x(), b.y() - a.y(); d = math.hypot(dx, dy) or 1
        r = min(r, d / 2.2); return QPointF(a.x() + dx / d * r, a.y() + dy / d * r)
    for i in range(n):
        prev, cur, nxt = points[i - 1], points[i], points[(i + 1) % n]
        a, b = cut(cur, prev, radii[i]), cut(cur, nxt, radii[i])
        path.moveTo(a) if i == 0 else path.lineTo(a)
        path.quadTo(cur, b)
    path.closeSubpath(); return path


def arrow_path(length, x=0.0, y=0.0):
    """Symmetric navigation-style pointer, tip at (x, y) pointing up-left."""
    s = length / 20.0
    pts = [QPointF(x + px * s, y + py * s) for px, py in ((0, 0), (20, 8.2), (10.4, 10.4), (8.2, 20))]
    return rounded_poly(pts, (1.3 * s, 2.0 * s, 2.6 * s, 2.0 * s))


def classic_arrow_path(length, x=0.0, y=0.0):
    """The familiar desktop arrow with its little tail, tip at (x, y). `length`
    is the tip-to-tail height."""
    s = length / 20.0
    pts = ((0, 0), (0, 16.4), (4.12, 12.37), (7.26, 20.0), (9.48, 18.87), (6.08, 11.65), (11.96, 11.18))
    return rounded_poly([QPointF(x + px * s, y + py * s) for px, py in pts], (.5 * s, .7 * s, .5 * s, .6 * s, .6 * s, .5 * s, .7 * s))


CURSOR_STYLES = {   # name: (fill, outline); fill None = Nebula gradient
    "nebula": (None, "#ffffff"), "white": ("#ffffff", "#111111"), "black": ("#111111", "#ffffff")}


def cursor_colors(cfg):
    """(fill or None, outline, trail colours) for the cursor settings."""
    style = cfg.get("cursor_style", "nebula")
    if style == "custom":
        fill = QColor(cfg.get("cursor_fill", VIOLET)); outline = cfg.get("cursor_outline", "#ffffff")
        return fill.name(), outline, (fill.name(), fill.lighter(150).name())
    fill, outline = CURSOR_STYLES.get(style, CURSOR_STYLES["nebula"])
    return fill, outline, (VIOLET, CYAN)


def sparkle_path(cx, cy, r, waist=0.22):
    """Four-point star."""
    path = QPainterPath(); w = r * waist
    path.moveTo(cx, cy - r)
    path.quadTo(cx + w * .35, cy - w * .35, cx + r, cy)
    path.quadTo(cx + w * .35, cy + w * .35, cx, cy + r)
    path.quadTo(cx - w * .35, cy + w * .35, cx - r, cy)
    path.quadTo(cx - w * .35, cy - w * .35, cx, cy - r)
    path.closeSubpath(); return path


def nebula_gradient(a, b):
    g = QLinearGradient(a, b)
    g.setColorAt(0, QColor("#e9d5ff")); g.setColorAt(.45, QColor(VIOLET)); g.setColorAt(1, QColor(CYAN))
    return g


def _blur(img, radius):
    """Gaussian blur of a premultiplied QImage via Pillow."""
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    pil = Image.frombytes("RGBA", (img.width(), img.height()), bytes(img.constBits())[:img.sizeInBytes()],
                          "raw", "RGBA", img.bytesPerLine())
    pil = pil.filter(ImageFilter.GaussianBlur(radius))
    data = pil.tobytes("raw", "RGBA")
    out = QImage(data, pil.width, pil.height, pil.width * 4, QImage.Format.Format_RGBA8888)
    return out.copy()


def _canvas(w, h, dpr):
    img = QImage(max(1, round(w * dpr)), max(1, round(h * dpr)), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent); return img


def render_pointer(length, dpr=1.0, glow=False, pad=None, fill=None, outline="#ffffff", classic=True):
    """Pointer with soft shadow (and optional accent glow). `fill` None is the
    Nebula gradient. Returns (QPixmap, tip offset in logical px)."""
    pad = pad if pad is not None else max(6, round(length * .45))
    size = length + pad * 2
    path = classic_arrow_path(length, pad, pad) if classic else arrow_path(length, pad, pad)
    def layer(color, offset=(0, 0)):
        img = _canvas(size, size, dpr); p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(dpr, dpr); p.translate(*offset); p.fillPath(path, QColor(color)); p.end(); return img
    out = _canvas(size, size, dpr); p = QPainter(out); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if glow:
        tint = QColor(fill) if fill else QColor(139, 92, 246); tint.setAlpha(150 if fill else 200)
        g = _blur(layer(tint), length * (.22 if classic else .28) * dpr); p.drawImage(0, 0, g)
    sh = _blur(layer(QColor(5, 3, 20, 150), (length * .03, length * .06)), length * .07 * dpr); p.drawImage(0, 0, sh)
    p.scale(dpr, dpr)
    if fill: p.fillPath(path, QColor(fill))
    else:
        p.fillPath(path, nebula_gradient(QPointF(pad, pad), QPointF(pad + length * .75, pad + length * .75)))
        sheen = QLinearGradient(QPointF(pad, pad), QPointF(pad + length * .5, pad + length * .5))   # top-left sheen
        sheen.setColorAt(0, QColor(255, 255, 255, 120)); sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, sheen)
    pen = QColor(outline); pen.setAlpha(245)
    p.setPen(QPen(pen, max(1.3, length * (.075 if classic else 1 / 15)), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path); p.end()
    pm = QPixmap.fromImage(out); pm.setDevicePixelRatio(dpr)
    return pm, QPointF(pad, pad)


def render_cursor(size, dpr, cfg):
    """Render the built-in cursor, including its shadow, in a size-pixel box."""
    pad = size * .23
    fill, outline, _ = cursor_colors(cfg)
    return render_pointer(size - 2 * pad, dpr, pad=pad, fill=fill, outline=outline,
                          glow=cfg.get("cursor_style", "nebula") in ("nebula", "custom"))


def paint_icon(p, size):
    """App icon: deep-space squircle, nebula glow, pointer and sparkle."""
    p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(size / 256, size / 256)
    small = size <= 24
    inset = 6 if small else 12
    body = QPainterPath(); body.addRoundedRect(QRectF(inset, inset, 256 - 2 * inset, 256 - 2 * inset), 58, 58)
    base = QLinearGradient(0, 0, 256, 256)
    base.setColorAt(0, QColor("#2a1f6e")); base.setColorAt(.55, QColor("#16123a")); base.setColorAt(1, QColor("#0a0a1f"))
    p.fillPath(body, base)
    p.setClipPath(body)
    for (cx, cy, r, c, a) in ((70, 60, 190, VIOLET, 190), (215, 215, 150, CYAN, 150), (210, 55, 90, PINK, 90)):
        g = QRadialGradient(cx, cy, r); col = QColor(c); col.setAlpha(a); g.setColorAt(0, col)
        col2 = QColor(c); col2.setAlpha(0); g.setColorAt(1, col2); p.fillRect(QRectF(0, 0, 256, 256), g)
    if size >= 48:
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, r, a in ((48, 196, 3, 170), (92, 214, 2, 130), (204, 140, 2.5, 150), (150, 40, 2, 120), (222, 100, 1.8, 120)):
            p.setBrush(QColor(255, 255, 255, a)); p.drawEllipse(QPointF(x, y), r, r)
    p.setClipping(False)
    if size >= 32:
        p.setPen(QPen(QColor(255, 255, 255, 46), 3)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(inset + 1.5, inset + 1.5, 256 - 2 * inset - 3, 256 - 2 * inset - 3), 56, 56)
    # pointer
    length = 150 if small else 132
    tip = (52, 50) if small else (62, 64)
    arrow = arrow_path(length, *tip)
    p.save(); p.translate(0, 8); p.fillPath(arrow, QColor(0, 0, 0, 90)); p.restore()
    fill = QLinearGradient(QPointF(*tip), QPointF(tip[0] + length * .8, tip[1] + length * .8))
    fill.setColorAt(0, QColor("#ffffff")); fill.setColorAt(1, QColor("#ddd6fe"))
    p.fillPath(arrow, fill)
    if not small:
        p.setPen(QPen(QColor(255, 255, 255, 255), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(arrow)
    # sparkle
    if size >= 20:
        cx, cy, r = (186, 74, 34) if not small else (190, 66, 40)
        if size >= 32:
            g = QRadialGradient(cx, cy, r * 1.6); g.setColorAt(0, QColor(255, 255, 255, 150)); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(cx - r * 2, cy - r * 2, r * 4, r * 4), g)
        p.fillPath(sparkle_path(cx, cy, r), QColor("#ffffff"))
        if size >= 48: p.fillPath(sparkle_path(214, 120, 13), QColor(255, 255, 255, 210))
    p.restore()


def icon_image(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied); img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img); paint_icon(p, size); p.end(); return img


def app_icon():
    icon = QIcon()
    for s in SIZES: icon.addPixmap(QPixmap.fromImage(icon_image(s)))
    return icon


def mark(p, rect, color=None):
    """Small inline Nebula glyph (sparkle) for bars and headers."""
    c = rect.center(); r = min(rect.width(), rect.height()) / 2
    p.save(); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if color: p.fillPath(sparkle_path(c.x(), c.y(), r), QColor(color))
    else:
        p.fillPath(sparkle_path(c.x(), c.y(), r), nebula_gradient(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.bottom())))
        p.fillPath(sparkle_path(c.x() + r * .78, c.y() - r * .7, r * .32), QColor(CYAN))
    p.restore()

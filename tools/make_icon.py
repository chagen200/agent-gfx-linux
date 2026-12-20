#!/usr/bin/env python3
"""Generate Agent GFx branding assets (icon.png) deterministically.

Why PIL and not the SVG: cairosvg is a Linux-only runtime dep here, so the icon
must be reproducible without it. This draws a stylised GPU/performance gauge in
the project brand palette and writes:

    assets/icon.png                 (256x256, used by the AppImage/packaging)
    agentgfx/static/icon.png        (favicon served by the dashboard)

Run:  python tools/make_icon.py
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent

# Brand palette (matches assets/banner.svg).
BG_TOP = (10, 14, 23)
BG_BOT = (18, 27, 48)
ACCENT = (34, 211, 238)
ACCENT_2 = (0, 229, 192)
TRACK = (29, 42, 68)
SIZE = 512


def _rounded_gradient(size: int, radius: int, top, bot) -> Image.Image:
    grad = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(1, size - 1)
        grad.putpixel((0, y), tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    grad = grad.resize((size, size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out


def _blend(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def build(size: int = SIZE) -> Image.Image:
    img = _rounded_gradient(size, int(size * 0.22), BG_TOP, BG_BOT)
    d = ImageDraw.Draw(img)

    cx, cy = size / 2, size * 0.56
    r = size * 0.34
    w = max(6, int(size * 0.055))

    # Gauge track: 210° arc from lower-left to lower-right.
    start, end = 150, 390
    d.arc([cx - r, cy - r, cx + r, cy + r], start=start, end=end, fill=TRACK, width=w)

    # Value arc (~72% of the sweep) with an accent->accent2 gradient, drawn in
    # short segment strokes so it reads as a live gauge.
    sweep = end - start
    frac = 0.72
    steps = 90
    for i in range(steps):
        t0 = start + sweep * frac * (i / steps)
        t1 = start + sweep * frac * ((i + 1) / steps) + 0.6
        col = _blend(ACCENT, ACCENT_2, i / steps)
        d.arc([cx - r, cy - r, cx + r, cy + r], start=t0, end=t1, fill=col, width=w)

    # Tick marks around the dial.
    for k in range(11):
        ang = math.radians(start + sweep * (k / 10))
        r0, r1 = r - w * 0.95, r - w * 1.7
        col = (138, 160, 191) if k % 5 else (230, 237, 243)
        tw = max(2, int(size * 0.012)) if k % 5 else max(3, int(size * 0.018))
        d.line([cx + math.cos(ang) * r0, cy + math.sin(ang) * r0,
                cx + math.cos(ang) * r1, cy + math.sin(ang) * r1], fill=col, width=tw)

    # Needle pointing at the value.
    ang = math.radians(start + sweep * frac)
    tipx, tipy = cx + math.cos(ang) * (r - w * 1.9), cy + math.sin(ang) * (r - w * 1.9)
    tailx, taily = cx - math.cos(ang) * (r * 0.22), cy - math.sin(ang) * (r * 0.22)
    d.line([tailx, taily, tipx, tipy], fill=(230, 237, 243), width=max(4, int(size * 0.022)))
    hub = size * 0.045
    d.ellipse([cx - hub, cy - hub, cx + hub, cy + hub], fill=ACCENT, outline=(4, 18, 26), width=max(2, int(size * 0.008)))

    # Lightning bolt (performance) below the hub.
    bx, by, h = cx, size * 0.83, size * 0.16
    bw = h * 0.5
    bolt = [(bx - bw * 0.2, by - h / 2), (bx + bw * 0.6, by - h / 2),
            (bx + bw * 0.05, by - h * 0.05), (bx + bw * 0.5, by - h * 0.05),
            (bx - bw * 0.55, by + h / 2), (bx - bw * 0.02, by + h * 0.02),
            (bx - bw * 0.45, by + h * 0.02)]
    d.polygon(bolt, fill=ACCENT_2, outline=(4, 18, 26))

    return img


def main() -> None:
    icon = build(SIZE)
    targets = [ROOT / "assets" / "icon.png", ROOT / "agentgfx" / "static" / "icon.png"]
    for t in targets:
        t.parent.mkdir(parents=True, exist_ok=True)
        icon.resize((256, 256), Image.LANCZOS).save(t, "PNG", optimize=True)
        print(f"wrote {t.relative_to(ROOT)} ({t.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

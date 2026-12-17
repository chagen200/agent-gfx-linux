"""Linux tray icons - generated programmatically (no external assets needed)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
from io import BytesIO
import base64

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = ImageDraw = ImageFont = None

NAMES = ["bottle", "capsule", "bolt", "tile"]

# SVG templates for each icon (24x24 base)
SVG_TEMPLATES = {
    "bottle": '''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="#00d4aa" d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/>
</svg>''',
    "capsule": '''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="#00d4aa" d="M4 8v8a4 4 0 0 0 8 0V8a4 4 0 0 0-8 0zm16 0v8a4 4 0 0 1-8 0V8a4 4 0 0 1 8 0z"/>
</svg>''',
    "bolt": '''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="#ffaa00" d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
</svg>''',
    "tile": '''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="#00d4aa" d="M4 4h7v7H4V4zm9 0h7v7h-7V4zm0 9h7v7h-7v-7zM4 13h7v7H4v-7z"/>
</svg>''',
}

# Cache for rendered icons
_icon_cache: dict[str, bytes] = {}


def _svg_to_png(svg: str, size: int) -> bytes:
    """Convert SVG to PNG using cairosvg if available, else PIL fallback."""
    try:
        import cairosvg
        return cairosvg.svg2png(bytestring=svg.encode(), output_width=size, output_height=size)
    except ImportError:
        pass

    # Fallback: create a simple colored square with PIL
    if Image is None:
        # Last resort: return empty PNG
        return b""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Draw a simple geometric shape based on icon name
    margin = size // 8
    color = (0, 212, 170, 255)  # teal
    if "bolt" in svg:
        color = (255, 170, 0, 255)  # amber
    draw.rounded_rectangle([margin, margin, size - margin, size - margin],
                           radius=size // 6, fill=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_icon(name: str, size: int = 64) -> "Image.Image":
    """Create an icon image for the tray."""
    if Image is None:
        # Return a minimal 1x1 transparent image
        return Image.new("RGBA", (size, size), (0, 0, 0, 0)) if False else None

    cache_key = f"{name}:{size}"
    if cache_key not in _icon_cache:
        svg = SVG_TEMPLATES.get(name, SVG_TEMPLATES["bottle"])
        png_data = _svg_to_png(svg, size)
        if png_data:
            img = Image.open(BytesIO(png_data))
        else:
            img = Image.new("RGBA", (size, size), (0, 212, 170, 255))
        _icon_cache[cache_key] = img
    return _icon_cache[cache_key]


def make_icon_png(name: str, size: int = 96) -> bytes:
    """Return icon as PNG bytes for HTTP serving."""
    if Image is None:
        return b""
    img = make_icon(name, size)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
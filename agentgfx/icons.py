"""Linux tray icons - generated programmatically (no external assets needed).

Vendor colors:
  - NVIDIA: Green (#00d4aa)
  - AMD:    Red   (#ed1c24) / Radeon red
  - Intel:  Blue  (#0071c5) / Intel blue
"""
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

# Vendor color schemes
VENDOR_COLORS = {
    "nvidia": {
        "primary": "#00d4aa",      # NVIDIA green
        "primary_dark": "#00aa88",
        "secondary": "#76b900",    # RTX green
        "secondary_dark": "#5e9400",
        "accent": "#00d4aa",
    },
    "amd": {
        "primary": "#ed1c24",      # AMD/Radeon red
        "primary_dark": "#be161d",
        "secondary": "#ff6600",    # Radeon orange
        "secondary_dark": "#cc5200",
        "accent": "#ed1c24",
    },
    "intel": {
        "primary": "#0071c5",      # Intel blue
        "primary_dark": "#005a9d",
        "secondary": "#0099ff",    # Intel light blue
        "secondary_dark": "#007acc",
        "accent": "#0071c5",
    },
    "unknown": {
        "primary": "#76b900",
        "primary_dark": "#5e9400",
        "secondary": "#e99e33",
        "secondary_dark": "#c47818",
        "accent": "#76b900",
    },
}

CREAM = "#f3f6fa"
SLATE = "#121820"
SLATE2 = "#1e2834"


def _get_colors(vendor: str = "unknown"):
    """Get color scheme for vendor (case-insensitive)."""
    return VENDOR_COLORS.get(vendor.lower(), VENDOR_COLORS["unknown"])


def _get_svg_template(name: str, vendor: str = "unknown") -> str:
    """Get SVG template with vendor colors substituted."""
    colors = _get_colors(vendor)
    primary = colors["primary"]
    secondary = colors["secondary"]
    accent = colors["accent"]
    
    templates = {
        "bottle": f'''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="{primary}" d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"/>
<path fill="{CREAM}" d="M8 6h8v2H8V6zm0 3h8v2H8V9zm0 3h8v2H8v-2z"/>
<circle cx="12" cy="16" r="1.5" fill="{secondary}"/>
</svg>''',
        "capsule": f'''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="{primary}" d="M4 8v8a4 4 0 0 0 8 0V8a4 4 0 0 0-8 0zm16 0v8a4 4 0 0 1-8 0V8a4 4 0 0 1 8 0z"/>
<path fill="{secondary}" d="M6 10h8v4H6v-4z"/>
</svg>''',
        "bolt": f'''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<path fill="{accent}" d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
</svg>''',
        "tile": f'''<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
<rect x="4" y="4" width="7" height="7" rx="1" fill="{primary}"/>
<rect x="13" y="4" width="7" height="7" rx="1" fill="{secondary}"/>
<rect x="4" y="13" width="7" height="7" rx="1" fill="{secondary}"/>
<rect x="13" y="13" width="7" height="7" rx="1" fill="{primary}"/>
</svg>''',
    }
    return templates.get(name, templates["bottle"])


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
    draw.rounded_rectangle([margin, margin, size - margin, size - margin],
                           radius=size // 6, fill=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_icon(name: str, size: int = 64, vendor: str = "unknown") -> "Image.Image":
    """Create an icon image for the tray with vendor colors."""
    if Image is None:
        return None

    cache_key = f"{name}:{size}:{vendor}"
    if cache_key not in _icon_cache:
        svg = _get_svg_template(name, vendor)
        png_data = _svg_to_png(svg, size)
        if png_data:
            img = Image.open(BytesIO(png_data))
        else:
            img = Image.new("RGBA", (size, size), (0, 212, 170, 255))
        _icon_cache[cache_key] = img
    return _icon_cache[cache_key]


def make_icon_png(name: str, size: int = 96, vendor: str = "unknown") -> bytes:
    """Return icon as PNG bytes for HTTP serving."""
    if Image is None:
        return b""
    img = make_icon(name, size, vendor)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
"""Shared look for every screen, styled after the Santa Clara County Parks site.

The site pairs a navy navigation band with Lora serif headings, Open Sans body
text, blue links and green accents. The Inky Impression Spectra can only show
six inks (black, white, yellow, red, blue, green), so each colour here is the
exact ink the Inky driver expects at ``INKY_SATURATION``. ``finalize`` snaps
anti-aliased edges to those inks without dithering, so the panel shows solid
colour instead of speckle.

Set ``COLOR_MODE=mono`` to get the original 1-bit output (e.g. for TRMNL).
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Iterable, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

COLOR_MODE = os.getenv("COLOR_MODE", "spectra").strip().lower()
INKY_SATURATION = float(os.getenv("INKY_SATURATION", "0.7"))

# Inky Spectra 6 driver palettes (inky_e673): pure inks and how they look on glass.
_PURE = [(0, 0, 0), (255, 255, 255), (255, 255, 0), (255, 0, 0), (0, 0, 255), (0, 255, 0)]
_ON_GLASS = [(0, 0, 0), (161, 164, 165), (208, 190, 71), (156, 72, 75), (61, 59, 94), (58, 91, 70)]


def _ink(index: int) -> Tuple[int, int, int]:
    if index == 1:
        return (255, 255, 255)  # pure white is always safe: nothing is brighter
    s = max(0.0, min(1.0, INKY_SATURATION))
    return tuple(int(g * s + p * (1 - s)) for g, p in zip(_ON_GLASS[index], _PURE[index]))


BLACK = _ink(0)
WHITE = _ink(1)
YELLOW = _ink(2)
RED = _ink(3)
BLUE = _ink(4)    # stands in for the site's navy (#112F4E) and link blue (#005EA2)
GREEN = _ink(5)   # the site's green chevron accent
PALETTE: Sequence[Tuple[int, int, int]] = (BLACK, WHITE, YELLOW, RED, BLUE, GREEN)

HEADER_H = int(os.getenv("HEADER_H", "50"))
SHOW_LOGO = os.getenv("SHOW_LOGO", "1").strip().lower() not in {"0", "false", "no", "off"}
ACCENT_H = 3

_HERE = os.path.dirname(os.path.abspath(__file__))
_FONT_DIR = os.path.join(_HERE, "fonts")
_LOGO_PATH = os.path.join(_HERE, "assets", "parks_badge.png")
_FALLBACK = {
    "regular": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial.ttf"),
    "bold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/Library/Fonts/Arial Bold.ttf"),
    "serif": ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/Library/Fonts/Georgia Bold.ttf"),
}
_BUNDLED = {
    "regular": "OpenSans-Regular.ttf",
    "semibold": "OpenSans-SemiBold.ttf",
    "bold": "OpenSans-Bold.ttf",
    "serif": "Lora-Bold.ttf",
}


@lru_cache(maxsize=None)
def font(size: int, style: str = "regular") -> ImageFont.ImageFont:
    """Open Sans (regular/semibold/bold) or Lora (serif), with system fallbacks."""
    paths = [os.path.join(_FONT_DIR, _BUNDLED.get(style, _BUNDLED["regular"]))]
    paths += _FALLBACK.get("bold" if style == "semibold" else style, _FALLBACK["regular"])
    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def new_canvas(width: int, height: int) -> Image.Image:
    return Image.new("RGB", (width, height), WHITE)


def drawer(img: Image.Image) -> ImageDraw.ImageDraw:
    """ImageDraw with crisp (non-smoothed) text: e-ink has no greys, and smoothed
    edges would otherwise snap to whichever ink is nearest (often green)."""
    draw = ImageDraw.Draw(img)
    draw.fontmode = "1"
    return draw


@lru_cache(maxsize=4)
def _logo(height: int) -> Optional[Image.Image]:
    """The County Parks badge (assets/parks_badge.png), scaled to ``height``."""
    try:
        badge = Image.open(_LOGO_PATH).convert("RGBA")
    except OSError:
        return None
    width = max(1, round(badge.width * height / badge.height))
    badge = badge.resize((width, height), Image.LANCZOS)
    # Snap the artwork to the inks on its own (over white) with a hard edge, so
    # the rim doesn't blend with the navy band into stray red pixels.
    flat = Image.new("RGB", badge.size, WHITE)
    flat.paste(badge, (0, 0), badge)
    flat = flat.quantize(palette=_palette_image(), dither=Image.Dither.NONE).convert("RGBA")
    flat.putalpha(badge.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    return flat


def fit_text(draw: ImageDraw.ImageDraw, face, text: str, max_w: float) -> str:
    text = (text or "").strip()
    if max_w <= 0 or not text:
        return ""
    if draw.textlength(text, font=face) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=face) > max_w:
        text = text[:-1].rstrip()
    return (text + "…") if text else ""


def _text_middle(draw, xy, text, face, fill, *, anchor="lm"):
    draw.text(xy, text, font=face, fill=fill, anchor=anchor)


def draw_header(draw: ImageDraw.ImageDraw, width: int, title: str, *,
                detail: str = "", safe_left: int = 24, safe_right: int = 24,
                title_size: int = 27) -> int:
    """Full-width navy band with a white serif title, like the Parks site nav.

    ``detail`` (e.g. "6/23 reserved") sits right-aligned in the band.
    Returns the y coordinate where content can start.
    """
    draw.rectangle([0, 0, width, HEADER_H - 1], fill=BLUE)
    draw.rectangle([0, HEADER_H, width, HEADER_H + ACCENT_H - 1], fill=GREEN)
    mid = HEADER_H // 2 + 1
    badge = _logo(HEADER_H - 6) if SHOW_LOGO else None
    canvas = getattr(draw, "_image", None)  # the image this ImageDraw paints on
    if badge is not None and canvas is not None:
        canvas.paste(badge, (safe_left, 3), badge)
        safe_left += badge.width + 10
    detail_face = font(19, "semibold")
    detail_w = 0
    if detail:
        detail_w = draw.textlength(detail, font=detail_face)
        _text_middle(draw, (width - safe_right, mid), detail, detail_face, WHITE, anchor="rm")
    title_face = font(title_size, "serif")
    room = width - safe_left - safe_right - (detail_w + 20 if detail else 0)
    _text_middle(draw, (safe_left, mid), fit_text(draw, title_face, title, room), title_face, WHITE)
    return HEADER_H + ACCENT_H + 10


def section_header(draw: ImageDraw.ImageDraw, xy, text: str, *, size: int = 21,
                   count: Optional[int] = None, center_w: Optional[int] = None) -> None:
    """Blue Lora heading, as on the Parks site; an optional count follows in black."""
    x, y = xy
    face = font(size, "serif")
    count_text = f" ({count})" if count is not None else ""
    if center_w is not None:
        total = draw.textlength(text + count_text, font=face)
        x += max(0, (center_w - total) // 2)
    draw.text((x, y), text, font=face, fill=BLUE)
    if count_text:
        draw.text((x + draw.textlength(text, font=face), y), count_text, font=face, fill=BLACK)


def status_color(status: str) -> Tuple[int, int, int]:
    s = (status or "").strip().lower().replace("_", " ")
    if s in {"vacant", "available", "open"}:
        return GREEN
    if s in {"closed", "error"}:
        return RED
    return BLACK


def rule(draw: ImageDraw.ImageDraw, x0: int, x1: int, y: int, *, color=BLUE, width: int = 1) -> None:
    draw.line([(x0, y), (x1, y)], fill=color, width=width)


def draw_footer(draw: ImageDraw.ImageDraw, *, width: int, height: int, left_text: str,
                advisories: Iterable[str], advisory_error: bool = False,
                safe_left: int = 24, safe_right: int = 24, safe_bottom: int = 5,
                footer_h: int = 30) -> None:
    """Timestamp on the left; NWS status on the right, in a red badge when active."""
    advisories = [a for a in (advisories or []) if a]
    y0 = height - safe_bottom - footer_h
    y1 = height - safe_bottom
    draw.rectangle([safe_left, y0, width - safe_right, y1], fill=WHITE)
    rule(draw, safe_left, width - safe_right, y0)

    face = font(16)
    mid = (y0 + y1) // 2 + 1
    safe_w = width - safe_left - safe_right

    if advisories:
        badge_text, badge_fill, badge_ink = "NWS: " + " | ".join(advisories), RED, WHITE
        badge_face = font(16, "bold")
    elif advisory_error:
        badge_text, badge_fill, badge_ink = "NWS Advisories: Unavailable", YELLOW, BLACK
        badge_face = font(16, "semibold")
    else:
        badge_text, badge_fill, badge_ink = "NWS Advisories: None", None, BLACK
        badge_face = face

    left = fit_text(draw, face, left_text, safe_w)
    left_w = draw.textlength(left, font=face) if left else 0
    pad = 10 if badge_fill else 0
    room = max(0, safe_w - left_w - 16 - 2 * pad)
    badge_text = fit_text(draw, badge_face, badge_text, room)

    if left:
        _text_middle(draw, (safe_left, mid), left, face, BLACK)
    if badge_text:
        tw = draw.textlength(badge_text, font=badge_face)
        right = width - safe_right
        if badge_fill:
            draw.rounded_rectangle([right - tw - 2 * pad, y0 + 4, right, y1 - 1],
                                   radius=6, fill=badge_fill)
            _text_middle(draw, (right - pad, mid), badge_text, badge_face, badge_ink, anchor="rm")
        else:
            _text_middle(draw, (right, mid), badge_text, badge_face, badge_ink, anchor="rm")


@lru_cache(maxsize=1)
def _palette_image() -> Image.Image:
    pal = Image.new("P", (1, 1))
    flat: List[int] = [c for rgb in PALETTE for c in rgb]
    pal.putpalette(flat + flat[:3] * (256 - len(PALETTE)))
    return pal


def finalize(img: Image.Image, size: Tuple[int, int] = (800, 480)) -> Image.Image:
    """Snap to the six inks (no dither) in colour mode, or to 1-bit in mono mode."""
    if img.size != size:
        img = img.resize(size)
    if COLOR_MODE == "mono":
        dither = Image.Dither.FLOYDSTEINBERG if int(os.getenv("DITHER", "0")) else Image.Dither.NONE
        return img.convert("L").convert("1", dither=dither)
    snapped = img.convert("RGB").quantize(palette=_palette_image(), dither=Image.Dither.NONE)
    return snapped.convert("RGB")


def to_panel(img: Image.Image) -> Optional[Image.Image]:
    """Return a 6-colour palette image for the Inky driver, or None if ``img``
    uses colours outside the theme.

    The driver skips dithering for palette images with exactly six colours and
    maps them to its pure inks, so themed screens reach the glass unchanged.
    """
    rgb = img.convert("RGB")
    used = rgb.getcolors(maxcolors=len(PALETTE))
    if not used or any(colour not in PALETTE for _, colour in used):
        return None
    indexed = rgb.quantize(palette=_palette_image(), dither=Image.Dither.NONE)
    out = Image.new("P", rgb.size)
    out.putpalette([c for rgb_ in _PURE for c in rgb_])
    out.frombytes(indexed.tobytes())
    return out

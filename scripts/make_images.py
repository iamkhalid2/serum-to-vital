#!/usr/bin/env python3
"""Render the social card (og.png) and PNG icons into site/static/.

Needs Pillow (`pip install pillow`); only run when the artwork changes.
Uses a system sans-serif font if one is found, else Pillow's default.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

STATIC = Path(__file__).resolve().parent.parent / "site" / "static"
ACCENT = (91, 61, 245)
ACCENT_LIGHT = (201, 191, 255)
BG = (17, 17, 19)
TEXT = (236, 235, 232)
MUTED = (163, 161, 155)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def font(size: int, bold: bool = True) -> ImageFont.ImageFont:
    names = FONT_CANDIDATES if bold else [FONT_CANDIDATES[1]] + FONT_CANDIDATES
    for name in names:
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def icon(size: int, radius_ratio: float = 14 / 64) -> Image.Image:
    """The favicon mark: a wave, an arrow and a bar on the accent square."""
    scale = 8
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * radius_ratio), fill=ACCENT)
    u = s / 64
    w = max(1, int(4.5 * u))
    # sine-ish wave from x=8 to x=32
    pts = [(8 * u + t * 24 * u, 34 * u - math.sin(t * 2 * math.pi) * 9 * u) for t in [i / 80 for i in range(81)]]
    d.line(pts, fill="white", width=w, joint="curve")
    d.line([(36 * u, 32 * u), (46 * u, 32 * u)], fill="white", width=w)
    d.line([(42 * u, 25 * u), (49 * u, 32 * u), (42 * u, 39 * u)], fill="white", width=w, joint="curve")
    d.line([(52 * u, 22 * u), (52 * u, 42 * u)], fill=ACCENT_LIGHT, width=w)
    for x, y in ((8 * u, 34 * u), (32 * u, 34 * u), (36 * u, 32 * u), (46 * u, 32 * u), (52 * u, 22 * u), (52 * u, 42 * u)):
        r = w / 2
        d.ellipse((x - r, y - r, x + r, y + r), fill="white" if x < 50 * u else ACCENT_LIGHT)
    return img.resize((size, size), Image.LANCZOS)


def og_card() -> Image.Image:
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # waterfall of wavetable frames on the right
    for k in range(9):
        shift = k / 8
        x0, y0 = 730 + shift * 80, 300 - shift * 90
        pts = []
        for i in range(201):
            t = i / 200
            harm = 1 + k * 0.6
            v = math.sin(2 * math.pi * t) * (1 - shift * 0.4) + 0.35 * shift * math.sin(2 * math.pi * harm * 2 * t)
            pts.append((x0 + t * 360, y0 + 90 - v * 70))
        alpha = int(70 + 185 * shift)
        color = tuple(int(BG[c] + (ACCENT_LIGHT[c] - BG[c]) * alpha / 255) for c in range(3))
        d.line(pts, fill=color, width=4, joint="curve")
    mark = icon(112)
    img.paste(mark, (80, 84), mark)
    d.text((80, 240), "Serum to Vital", font=font(88), fill=TEXT)
    d.text((80, 345), "Converter", font=font(88), fill=ACCENT_LIGHT)
    d.text((80, 470), "Free online · .fxp & .SerumPreset → .vital", font=font(34, bold=False), fill=MUTED)
    d.text((80, 520), "Wavetables, envelopes, LFOs, FX and mod matrix included", font=font(30, bold=False), fill=MUTED)
    return img


def main() -> None:
    STATIC.mkdir(parents=True, exist_ok=True)
    og_card().save(STATIC / "og.png", optimize=True)
    icon(512).save(STATIC / "icon-512.png", optimize=True)
    icon(192).save(STATIC / "icon-192.png", optimize=True)
    icon(32).save(STATIC / "favicon-32.png", optimize=True)
    # iOS masks its own corners; give it a full-bleed square.
    icon(180, radius_ratio=0).convert("RGB").save(STATIC / "apple-touch-icon.png", optimize=True)
    print("wrote og.png, icon-512.png, icon-192.png, favicon-32.png, apple-touch-icon.png")


if __name__ == "__main__":
    main()

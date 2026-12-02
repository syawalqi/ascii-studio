#!/usr/bin/env python3
"""Render ultra-dense pure-ASCII wallpapers to PNG with JetBrainsMono & multi-pass bloom.

Run with the local Pillow venv:
    .venv/bin/python export_wallpaper.py --out wallpapers/aurora-1080p.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from aurora import generate_aurora_grid


DEFAULT_FONT = "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf"


def render_aurora_png(
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    font_size: int = 10,
    time_val: float = 1.65,
    font_path: str = DEFAULT_FONT,
) -> Path:
    """Render a crisp, multi-pass bloomed pure-ASCII Aurora wallpaper PNG."""
    font = ImageFont.truetype(font_path, font_size)
    # Tight monospace cell spacing so characters knit into dense luminous curtains.
    bbox = font.getbbox("M")
    cell_w = max(5, int(round((bbox[2] - bbox[0]) * 1.04)))
    cell_h = max(8, int(round(font_size * 1.02)))

    cols = width // cell_w
    rows = height // cell_h
    pad_x = (width - cols * cell_w) // 2
    pad_y = (height - rows * cell_h) // 2

    # 1. Deep arctic twilight sky-to-lake background gradient.
    bg = Image.new("RGB", (width, height), (4, 7, 16))
    bg_draw = ImageDraw.Draw(bg)
    for y in range(height):
        frac = y / max(1, height - 1)
        if frac < 0.72:
            # Midnight indigo -> subtle twilight teal-navy near horizon
            u = frac / 0.72
            r = int(4 + 6 * u)
            g = int(7 + 14 * u)
            b = int(17 + 18 * u)
        else:
            # Deep dark alpine lake water
            u = (frac - 0.72) / 0.28
            r = int(5 + 3 * (1.0 - u))
            g = int(11 + 8 * (1.0 - u))
            b = int(20 + 10 * (1.0 - u))
        bg_draw.line([(0, y), (width, y)], fill=(r, g, b))

    # 2. Generate dense 24-bit RGB pure-ASCII grid.
    grid_ch, grid_col, grid_lum = generate_aurora_grid(cols, rows, time_val)

    # Draw crisp main glyph layer + emissive bloom source layer (only bright aurora/stars/reflections).
    text_layer = Image.new("RGB", (width, height), (0, 0, 0))
    glow_src = Image.new("RGB", (width, height), (0, 0, 0))
    t_draw = ImageDraw.Draw(text_layer)
    g_draw = ImageDraw.Draw(glow_src)

    for r in range(rows):
        py = pad_y + r * cell_h
        row_off = r * cols
        for c in range(cols):
            idx = row_off + c
            ch = grid_ch[idx]
            if ch == " ":
                continue
            px = pad_x + c * cell_w
            rgb = grid_col[idx]
            t_draw.text((px, py), ch, font=font, fill=rgb)
            if grid_lum[idx] > 0.22:
                g_draw.text((px, py), ch, font=font, fill=rgb)

    # 3. Multi-pass Gaussian bloom (tight core glow + wide atmospheric aurora halo).
    tight_bloom = glow_src.filter(ImageFilter.GaussianBlur(radius=4.5))
    tight_bloom = ImageEnhance.Brightness(tight_bloom).enhance(1.15)

    wide_bloom = glow_src.filter(ImageFilter.GaussianBlur(radius=22.0))
    wide_bloom = ImageEnhance.Brightness(wide_bloom).enhance(0.95)

    # Screen-blend background + wide atmospheric halo + tight glow + crisp ASCII glyphs.
    composed = ImageChops.screen(bg, wide_bloom)
    composed = ImageChops.screen(composed, tight_bloom)
    composed = ImageChops.lighter(composed, text_layer)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.save(out_path, format="PNG", optimize=True)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export high-res pure-ASCII Aurora wallpaper PNG")
    parser.add_argument("--out", type=Path, default=Path("wallpapers/aurora-1080p.png"), help="Output PNG path")
    parser.add_argument("--width", type=int, default=1920, help="Image width in pixels")
    parser.add_argument("--height", type=int, default=1080, help="Image height in pixels")
    parser.add_argument("--font-size", type=int, default=10, help="Monospace font size in px")
    parser.add_argument("--time", type=float, default=1.65, help="Aurora animation phase snapshot")
    args = parser.parse_args()

    saved = render_aurora_png(
        out_path=args.out,
        width=args.width,
        height=args.height,
        font_size=args.font_size,
        time_val=args.time,
    )
    print(f"Saved {saved.resolve()} ({args.width}x{args.height})")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render ultra-dense pure-ASCII wallpapers to PNG with JetBrainsMono & multi-pass bloom.

Run with the local Pillow venv:
    .venv/bin/python export_wallpaper.py --scene aurora --out wallpapers/aurora-1080p.png
    .venv/bin/python export_wallpaper.py --scene cyberpunk --out wallpapers/cyberpunk-1080p.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from aurora import generate_aurora_grid
from blackhole import generate_blackhole_grid
from cyberpunk import generate_cyberpunk_grid
from desert import generate_desert_grid
from forest_lake import generate_forest_lake_grid
from jellyfish import generate_jellyfish_grid


DEFAULT_FONT = "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf"


def _make_bg(scene: str, width: int, height: int) -> Image.Image:
    bg = Image.new("RGB", (width, height), (4, 7, 16))
    draw = ImageDraw.Draw(bg)
    for y in range(height):
        frac = y / max(1, height - 1)
        if scene == "jellyfish":
            # Deep abyssal midnight ocean gradient (subtle teal-indigo depth)
            r = int(2 + 2 * (1.0 - frac))
            g = int(5 + 8 * (1.0 - frac))
            b = int(12 + 16 * (1.0 - frac))
        elif scene == "blackhole":
            # Deep cosmic void with ultra-subtle sapphire space depth
            r = 2
            g = int(4 + 3 * (1.0 - abs(frac - 0.5) * 2.0))
            b = int(9 + 8 * (1.0 - abs(frac - 0.5) * 2.0))
        elif scene == "lake":
            if frac < 0.34:
                u = frac / 0.34
                # Dappled bright morning sky peeking through the forest canopy
                r = int(202 + 34 * u)
                g = int(230 + 12 * u)
                b = int(236 - 8 * u)
            else:
                u = (frac - 0.34) / 0.66
                # Seamless sunlit turquoise pond -> rich tranquil emerald-teal foreground shore
                r = int(236 - 148 * (u ** 0.85))
                g = int(242 - 96 * (u ** 0.85))
                b = int(228 - 76 * (u ** 0.85))
        elif scene == "desert":
            if frac < 0.48:
                u = frac / 0.48
                # Light airy morning desert sky: pale sky blue -> warm sunlit peach-gold horizon
                r = int(204 + 46 * u)
                g = int(228 + 2 * u)
                b = int(242 - 42 * u)
            else:
                u = (frac - 0.48) / 0.52
                # Warm sunlit golden parchment -> rich apricot desert sand
                r = int(248 - 16 * u)
                g = int(224 - 44 * u)
                b = int(192 - 64 * u)
        elif scene == "cyberpunk":
            if frac < 0.76:
                u = frac / 0.76
                # Deep rainy midnight indigo warming into faint neon purple/magenta city haze near horizon
                r = int(5 + 22 * (u ** 1.8))
                g = int(6 + 10 * u)
                b = int(18 + 26 * u)
            else:
                u = (frac - 0.76) / 0.24
                r = int(8 + 6 * (1.0 - u))
                g = int(8 + 6 * (1.0 - u))
                b = int(20 + 12 * (1.0 - u))
        else:
            if frac < 0.72:
                u = frac / 0.72
                r = int(4 + 6 * u)
                g = int(7 + 14 * u)
                b = int(17 + 18 * u)
            else:
                u = (frac - 0.72) / 0.28
                r = int(5 + 3 * (1.0 - u))
                g = int(11 + 8 * (1.0 - u))
                b = int(20 + 10 * (1.0 - u))
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    return bg


def render_wallpaper_png(
    scene: str,
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    font_size: int = 10,
    time_val: float = 1.65,
    font_path: str = DEFAULT_FONT,
) -> Path:
    """Render a crisp, multi-pass bloomed pure-ASCII wallpaper PNG."""
    font = ImageFont.truetype(font_path, font_size)
    bbox = font.getbbox("M")
    cell_w = max(5, int(round((bbox[2] - bbox[0]) * 1.04)))
    cell_h = max(8, int(round(font_size * 1.02)))

    cols = width // cell_w
    rows = height // cell_h
    pad_x = (width - cols * cell_w) // 2
    pad_y = (height - rows * cell_h) // 2

    bg = _make_bg(scene, width, height)

    if scene in ("desert", "lake"):
        grid_ch, grid_col, grid_lum = (
            generate_forest_lake_grid(cols, rows, time_val)
            if scene == "lake"
            else generate_desert_grid(cols, rows, time_val)
        )
        # Light-mode composition: warm golden sun & water-glint bloom + crisp ASCII drawn directly onto sunlit canvas!
        sun_halo = Image.new("RGB", (width, height), (0, 0, 0))
        h_draw = ImageDraw.Draw(sun_halo)
        for r in range(rows):
            py = pad_y + r * cell_h
            row_off = r * cols
            for c in range(cols):
                idx = row_off + c
                if grid_lum[idx] > 0.70 and grid_ch[idx] != " ":
                    h_draw.text((pad_x + c * cell_w, py), grid_ch[idx], font=font, fill=grid_col[idx])
        tight_glint = sun_halo.filter(ImageFilter.GaussianBlur(radius=6.0))
        wide_halo = sun_halo.filter(ImageFilter.GaussianBlur(radius=28.0))
        wide_halo = ImageEnhance.Brightness(wide_halo).enhance(0.85)
        composed = ImageChops.screen(bg, wide_halo)
        if scene == "jellyfish":
            # Deep abyssal midnight ocean gradient (subtle teal-indigo depth)
            r = int(2 + 2 * (1.0 - frac))
            g = int(5 + 8 * (1.0 - frac))
            b = int(12 + 16 * (1.0 - frac))
        elif scene == "blackhole":
            # Deep cosmic void with ultra-subtle sapphire space depth
            r = 2
            g = int(4 + 3 * (1.0 - abs(frac - 0.5) * 2.0))
            b = int(9 + 8 * (1.0 - abs(frac - 0.5) * 2.0))
        elif scene == "lake":
            composed = ImageChops.screen(composed, ImageEnhance.Brightness(tight_glint).enhance(0.75))
        c_draw = ImageDraw.Draw(composed)
        for r in range(rows):
            py = pad_y + r * cell_h
            row_off = r * cols
            for c in range(cols):
                idx = row_off + c
                ch = grid_ch[idx]
                if ch != " ":
                    c_draw.text((pad_x + c * cell_w, py), ch, font=font, fill=grid_col[idx])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        composed.save(out_path, format="PNG", optimize=True)
        return out_path

    if scene == "jellyfish":
        grid_ch, grid_col, grid_lum = generate_jellyfish_grid(cols, rows, time_val)
        glow_thresh = 0.25
    elif scene == "blackhole":
        grid_ch, grid_col, grid_lum = generate_blackhole_grid(cols, rows, time_val)
        glow_thresh = 0.24
    elif scene == "cyberpunk":
        grid_ch, grid_col, grid_lum = generate_cyberpunk_grid(cols, rows, time_val)
        glow_thresh = 0.28
    else:
        grid_ch, grid_col, grid_lum = generate_aurora_grid(cols, rows, time_val)
        glow_thresh = 0.22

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
            if grid_lum[idx] > glow_thresh:
                g_draw.text((px, py), ch, font=font, fill=rgb)

    tight_bloom = glow_src.filter(ImageFilter.GaussianBlur(radius=4.5))
    tight_bloom = ImageEnhance.Brightness(tight_bloom).enhance(1.18)

    wide_bloom = glow_src.filter(ImageFilter.GaussianBlur(radius=22.0))
    wide_bloom = ImageEnhance.Brightness(wide_bloom).enhance(0.92)

    composed = ImageChops.screen(bg, wide_bloom)
    composed = ImageChops.screen(composed, tight_bloom)
    composed = ImageChops.lighter(composed, text_layer)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.save(out_path, format="PNG", optimize=True)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export high-res pure-ASCII wallpaper PNG")
    parser.add_argument("--scene", choices=["aurora", "cyberpunk", "desert", "lake", "blackhole", "jellyfish"], default="aurora", help="Scene to render")
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path")
    parser.add_argument("--width", type=int, default=1920, help="Image width in pixels")
    parser.add_argument("--height", type=int, default=1080, help="Image height in pixels")
    parser.add_argument("--font-size", type=int, default=10, help="Monospace font size in px")
    parser.add_argument("--time", type=float, default=1.65, help="Animation phase snapshot")
    args = parser.parse_args()

    out_path = args.out or Path(f"wallpapers/{args.scene}-1080p.png")
    saved = render_wallpaper_png(
        scene=args.scene,
        out_path=out_path,
        width=args.width,
        height=args.height,
        font_size=args.font_size,
        time_val=args.time,
    )
    print(f"Saved {saved.resolve()} ({args.width}x{args.height})")


if __name__ == "__main__":
    main()

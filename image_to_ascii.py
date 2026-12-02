#!/usr/bin/env python3
"""Convert any artwork/image into an ultra-dense, bloomed pure-ASCII wallpaper PNG.

Uses JetBrainsMono Nerd Font, local-gradient edge glyphs (/ | \\ -), luminance-mapped
pure 7-bit ASCII characters, color saturation boost, and multi-pass Gaussian bloom so
light sources (moon, fireflies, water glints, lotus petals) genuinely glow.

Usage:
    .venv/bin/python image_to_ascii.py "input.png" --out wallpapers/output.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont


DEFAULT_FONT = "/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf"

# Rich pure 7-bit ASCII luminance ramp (darkest -> brightest)
ASCII_RAMP = " .'`^,:;~-+*!?il|tfjrxnuvczXYUJCLQ0OZmwqpdbkhao#MW&8%B@$"


def convert_image_to_ascii_wallpaper(
    src_path: Path,
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    font_size: int = 10,
    bg_darkness: float = 0.22,
    bloom_strength: float = 1.05,
    light_mode: bool = False,
    font_path: str = DEFAULT_FONT,
) -> Path:
    """Render an image as a razor-sharp 1920x1080 pure-ASCII wallpaper with bloom."""
    font = ImageFont.truetype(font_path, font_size)
    bbox = font.getbbox("M")
    cell_w = max(5, int(round((bbox[2] - bbox[0]) * 1.02)))
    cell_h = max(8, int(round(font_size * 1.00)))

    cols = width // cell_w
    rows = height // cell_h
    pad_x = (width - cols * cell_w) // 2
    pad_y = (height - rows * cell_h) // 2

    # 1. Load & aspect-crop source image to exact target aspect ratio.
    src = Image.open(src_path).convert("RGB")
    src_w, src_h = src.size
    target_ratio = width / height
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        src = src.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        src = src.crop((0, top, src_w, top + new_h))

    # Boost contrast & color slightly so ASCII glyphs stay vivid.
    vivid = ImageEnhance.Color(src).enhance(1.22)
    vivid = ImageEnhance.Contrast(vivid).enhance(1.14)

    small = vivid.resize((cols, rows), Image.Resampling.LANCZOS)
    pix = small.load()

    ramp_max = len(ASCII_RAMP) - 1
    luma_grid = [[0.0] * cols for _ in range(rows)]
    for r in range(rows):
        row_l = luma_grid[r]
        for c in range(cols):
            rr, gg, bb = pix[c, r]
            row_l[c] = (0.2126 * rr + 0.7152 * gg + 0.0722 * bb) / 255.0

    if light_mode:
        # Bright sunlit parchment/tinted backdrop + inverted luminance (dark ink on bright sky!).
        soft_src = vivid.resize((width, height), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=16.0))
        parchment = Image.new("RGB", (width, height), (248, 242, 232))
        bg = Image.blend(parchment, soft_src, 0.34)
        bg = ImageEnhance.Brightness(bg).enhance(1.04)

        glow_src = Image.new("RGB", (width, height), (0, 0, 0))
        g_draw = ImageDraw.Draw(glow_src)
        composed = bg.copy()
        c_draw = ImageDraw.Draw(composed)

        for r in range(rows):
            py = pad_y + r * cell_h
            for c in range(cols):
                rr, gg, bb = pix[c, r]
                lum = luma_grid[r][c]
                px = pad_x + c * cell_w

                if lum > 0.90:
                    # Bright sun & water sparkle highlights
                    ch = "*" if lum > 0.96 else "."
                    c_draw.text((px, py), ch, font=font, fill=(255, 250, 228))
                    g_draw.text((px, py), "@", font=font, fill=(255, 240, 185))
                    continue

                # Darker regions get denser ASCII ink; bright sky gets airy sparse dots.
                darkness = max(0.0, min(0.999, (1.0 - lum) ** 0.85))
                if darkness < 0.07:
                    continue
                ch = ASCII_RAMP[max(1, int(darkness * ramp_max))]

                if 1 <= c < cols - 1 and 1 <= r < rows - 1:
                    gx = luma_grid[r][c + 1] - luma_grid[r][c - 1]
                    gy = luma_grid[r + 1][c] - luma_grid[r - 1][c]
                    if abs(gx) + abs(gy) > 0.40 and darkness > 0.16:
                        if abs(gx) > abs(gy) * 1.8:
                            ch = "|"
                        elif abs(gy) > abs(gx) * 1.8:
                            ch = "-" if darkness < 0.45 else "="
                        elif (gx > 0) == (gy > 0):
                            ch = "/"
                        else:
                            ch = "\\"

                # Deepen ink slightly so ASCII characters read crisply on the bright sunlit backdrop.
                ink_mul = 0.78 if lum > 0.55 else 0.88
                c_draw.text((px, py), ch, font=font, fill=(int(rr * ink_mul), int(gg * ink_mul), int(bb * ink_mul)))

        sun_bloom = glow_src.filter(ImageFilter.GaussianBlur(radius=24.0))
        sun_bloom = ImageEnhance.Brightness(sun_bloom).enhance(0.75 * bloom_strength)
        composed = ImageChops.screen(composed, sun_bloom)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        composed.save(out_path, format="PNG", optimize=True)
        return out_path

    # Dark-mode composition (default): dark backdrop + luminous glowing ASCII + multi-pass bloom.
    bg = vivid.resize((width, height), Image.Resampling.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=14.0))
    bg = ImageEnhance.Brightness(bg).enhance(bg_darkness)

    text_layer = Image.new("RGB", (width, height), (0, 0, 0))
    glow_src = Image.new("RGB", (width, height), (0, 0, 0))
    t_draw = ImageDraw.Draw(text_layer)
    g_draw = ImageDraw.Draw(glow_src)

    for r in range(rows):
        py = pad_y + r * cell_h
        for c in range(cols):
            rr, gg, bb = pix[c, r]
            lum = luma_grid[r][c]
            if lum < 0.035:
                continue

            # Slight gamma lift so dark moonlit foliage still shows rich ASCII texture.
            mapped = min(0.999, (lum ** 0.82))
            idx = max(1, int(mapped * ramp_max))
            ch = ASCII_RAMP[idx]

            # Highlight bright fireflies & moon glints with crisp star glyphs!
            warm_firefly = (rr > 190 and gg > 130 and bb < 120 and lum > 0.55)
            if warm_firefly:
                ch = "*" if lum > 0.72 else "+"
            elif lum > 0.90:
                ch = "@" if (c + r) % 2 == 0 else "#"
            elif 1 <= c < cols - 1 and 1 <= r < rows - 1:
                # Subtle edge-aware strokes on strong silhouettes (tree trunks, ripples, horizon)
                gx = luma_grid[r][c + 1] - luma_grid[r][c - 1]
                gy = luma_grid[r + 1][c] - luma_grid[r - 1][c]
                grad = abs(gx) + abs(gy)
                if grad > 0.42 and lum > 0.14:
                    if abs(gx) > abs(gy) * 1.8:
                        ch = "|"
                    elif abs(gy) > abs(gx) * 1.8:
                        ch = "-" if lum < 0.45 else "="
                    elif (gx > 0) == (gy > 0):
                        ch = "/"
                    else:
                        ch = "\\"

            # Lift glyph brightness slightly so ASCII reads crisply over the dark backdrop.
            lift = 1.18 if lum < 0.55 else 1.08
            gr = min(255, int(rr * lift))
            gg2 = min(255, int(gg * lift))
            gb = min(255, int(bb * lift))

            px = pad_x + c * cell_w
            t_draw.text((px, py), ch, font=font, fill=(gr, gg2, gb))

            # Feed bright highlights (moon, moonbeam, fireflies, lotus blossoms) into bloom!
            if lum > 0.50 or warm_firefly:
                g_draw.text((px, py), ch, font=font, fill=(gr, gg2, gb))

    # Multi-pass Gaussian bloom (tight crisp glow + wide atmospheric moonlight halo).
    tight = glow_src.filter(ImageFilter.GaussianBlur(radius=4.0))
    tight = ImageEnhance.Brightness(tight).enhance(1.15 * bloom_strength)

    wide = glow_src.filter(ImageFilter.GaussianBlur(radius=22.0))
    wide = ImageEnhance.Brightness(wide).enhance(0.85 * bloom_strength)

    composed = ImageChops.screen(bg, wide)
    composed = ImageChops.screen(composed, tight)
    composed = ImageChops.lighter(composed, text_layer)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    composed.save(out_path, format="PNG", optimize=True)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert an image into a 1080p pure-ASCII bloom wallpaper")
    parser.add_argument("input", type=Path, help="Input image path")
    parser.add_argument("--out", type=Path, required=True, help="Output PNG path")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--font-size", type=int, default=10)
    parser.add_argument("--bg-darkness", type=float, default=0.20)
    parser.add_argument("--bloom", type=float, default=1.05)
    parser.add_argument("--light", action="store_true", help="Light-mode inverted luminance (dark ASCII ink on bright sky)")
    args = parser.parse_args()

    saved = convert_image_to_ascii_wallpaper(
        src_path=args.input,
        out_path=args.out,
        width=args.width,
        height=args.height,
        font_size=args.font_size,
        bg_darkness=args.bg_darkness,
        bloom_strength=args.bloom,
        light_mode=args.light,
    )
    print(f"Saved {saved.resolve()} ({args.width}x{args.height})")


if __name__ == "__main__":
    main()

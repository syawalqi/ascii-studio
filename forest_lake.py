"""Intimate POV Secret Forest Pond pure-ASCII scene matching Galih's lakeside view sketch.

Composition:
- Two massive ancient tree trunks framing left & right with flared roots at the bottom
- Full overarching leafy forest canopy meeting across the entire top like a natural arch
- Wide, shimmering oval sunlit pond seen through the tree-frame window, dotted with
  bright sparkling diamond/starlight water glints
- Lush foreground grass & swaying lakeside reeds across the bottom edge between the roots
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


# Sunlit Ghibli-forest & sparkling water palette
WATER_BRIGHT: RGB = (138, 212, 224)
WATER_MID: RGB = (76, 168, 186)
WATER_DEEP: RGB = (44, 126, 146)
WATER_EDGE: RGB = (36, 98, 108)
GLINT_CORE: RGB = (255, 254, 236)
GLINT_GOLD: RGB = (255, 236, 152)

CANOPY_DEEP: RGB = (18, 52, 36)
CANOPY_DARK: RGB = (30, 78, 48)
CANOPY_MID: RGB = (52, 118, 66)
CANOPY_LIT: RGB = (114, 174, 82)
CANOPY_SUN: RGB = (186, 212, 104)

BARK_DEEP: RGB = (48, 30, 22)
BARK_MID: RGB = (78, 52, 36)
BARK_LIT: RGB = (122, 86, 56)
MOSS_RGB: RGB = (74, 124, 62)

GRASS_DEEP: RGB = (24, 66, 40)
GRASS_MID: RGB = (46, 108, 56)
GRASS_LIT: RGB = (102, 162, 74)
GRASS_TIP: RGB = (158, 194, 88)

# Precomputed sparkling water glints across the oval pond: (u_x, u_y, size, phase)
_GLINTS: list[tuple[float, float, int, float]] = [
    (-0.42, -0.34, 1, 0.3),
    (-0.24, -0.44, 2, 1.1),
    (-0.08, -0.48, 3, 2.2),
    (0.08, -0.36, 1, 3.0),
    (0.22, -0.42, 2, 0.8),
    (0.40, -0.30, 1, 4.1),
    (-0.36, -0.05, 1, 1.7),
    (-0.18, -0.12, 2, 2.9),
    (0.02, -0.08, 3, 0.5),
    (0.26, -0.14, 2, 3.6),
    (0.44, -0.04, 1, 2.1),
    (-0.30, 0.24, 2, 4.4),
    (-0.10, 0.28, 1, 1.4),
    (0.14, 0.22, 2, 2.6),
    (0.32, 0.26, 1, 0.9),
    (-0.46, 0.14, 1, 3.3),
    (0.04, 0.44, 1, 1.9),
    (-0.20, 0.42, 1, 4.7),
]


def _hash(a: int, b: int) -> int:
    n = (a * 374761393 + b * 668265263) ^ (a * 1274126177)
    return ((n ^ (n >> 13)) * 1274126177 >> 16) & 0xFFFF


def _draw_sparkle(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: int,
    cy: int,
    size: int,
    pulse: float,
) -> None:
    """Draw a crisp sparkling diamond/starlight glint on the shiny pond water."""
    if pulse < 0.20:
        return
    col_hi = GLINT_CORE if pulse > 0.55 else GLINT_GOLD
    col_lo = GLINT_GOLD

    if size == 1:
        if 0 <= cy < rows and 0 <= cx < cols:
            idx = cy * cols + cx
            grid_ch[idx] = "*" if pulse > 0.6 else "^"
            grid_col[idx] = col_hi
            grid_lum[idx] = 0.92
    elif size == 2:
        pts = (
            (0, -1, "^", col_lo, 0.85),
            (-1, 0, "/", col_lo, 0.85),
            (0, 0, "*", col_hi, 1.0),
            (1, 0, "\\", col_lo, 0.85),
            (0, 1, "~", col_lo, 0.72),
        )
        for dx, dy, ch, col, lum in pts:
            r, c = cy + dy, cx + dx
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum
    else:
        pts = (
            (0, -2, "^", col_lo, 0.82),
            (-1, -1, "/", col_lo, 0.88),
            (0, -1, "|", col_hi, 0.96),
            (1, -1, "\\", col_lo, 0.88),
            (-2, 0, "-", col_lo, 0.78),
            (-1, 0, "*", col_hi, 0.96),
            (0, 0, "@", col_hi, 1.0),
            (1, 0, "*", col_hi, 0.96),
            (2, 0, "-", col_lo, 0.78),
            (-1, 1, "~", col_lo, 0.72),
            (0, 1, "+", col_hi, 0.86),
            (1, 1, "~", col_lo, 0.72),
        )
        for dx, dy, ch, col, lum in pts:
            r, c = cy + dy, cx + dx
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum


def _draw_massive_trunk(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    side: int,  # -1 = left framing tree, +1 = right framing tree
) -> None:
    """Draw a massive ancient framing tree trunk with flared roots gripping the bottom shore."""
    top_r = int(rows * 0.30)
    base_center_x = cols * (0.145 if side < 0 else 0.855)
    base_half_w = max(4.0, cols * 0.056)

    for r in range(top_r, rows):
        v = (r - top_r) / max(1, rows - top_r - 1)  # 0 at canopy -> 1 at roots
        # Gentle organic trunk curve + dramatic flared roots at the bottom!
        sway = math.sin(v * 3.1 + (0.0 if side < 0 else 1.4)) * (cols * 0.009)
        root_flare = (max(0.0, (v - 0.76) / 0.24) ** 1.8) * (cols * 0.075)
        upper_flare = (max(0.0, (0.18 - v) / 0.18) ** 1.6) * (cols * 0.032)

        cx = base_center_x + sway
        left_w = base_half_w + upper_flare + root_flare * (1.05 if side < 0 else 1.25)
        right_w = base_half_w + upper_flare + root_flare * (1.25 if side < 0 else 1.05)

        c0 = max(0, int(cx - left_w))
        c1 = min(cols - 1, int(cx + right_w))
        row_off = r * cols

        for c in range(c0, c1 + 1):
            u = (c - c0) / max(1, c1 - c0)  # 0 = left edge -> 1 = right edge
            idx = row_off + c
            h = _hash(c, r) % 100

            # Inner side (facing the bright lake in the center) catches warm sunlit bark highlights!
            lit_u = u if side < 0 else (1.0 - u)
            is_edge = (c == c0) or (c == c1)
            is_root_top = (v > 0.80) and (abs(c - cx) > base_half_w * 1.1) and (v < 0.86)

            if is_edge:
                ch = "(" if c == c0 else ")"
                col = BARK_LIT if lit_u > 0.6 else BARK_DEEP
            elif is_root_top and h < 55:
                ch = "~" if h < 30 else "_"
                col = MOSS_RGB
            else:
                # Vertical furrowed bark grain
                groove = ((c + int(math.sin(r * 0.22 + c * 0.3) * 1.4)) % 4) == 0
                if lit_u > 0.76:
                    ch = ":" if groove else ("|" if h < 55 else ";")
                    col = BARK_LIT
                elif lit_u > 0.32:
                    ch = "|" if groove else ("#" if h < 50 else ":")
                    col = BARK_MID if h < 78 else MOSS_RGB
                else:
                    ch = "#" if groove else ("@" if h < 35 else "|")
                    col = BARK_DEEP
            grid_ch[idx] = ch
            grid_col[idx] = col
            grid_lum[idx] = 0.16


def _draw_canopy_arch(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
) -> None:
    """Draw the full overarching leafy canopy meeting across the entire top of the frame."""
    # Overlapping scalloped leaf-cloud puffs forming a rich cathedral arch across the top & sides!
    puffs = [
        # Left giant tree crown
        (0.05, 0.10, 0.16, 0.17, 1),
        (0.18, 0.08, 0.17, 0.16, 2),
        (0.32, 0.09, 0.16, 0.15, 3),
        (0.44, 0.08, 0.13, 0.13, 4),
        (0.11, 0.25, 0.14, 0.13, 5),
        (0.24, 0.24, 0.13, 0.12, 6),
        (0.35, 0.21, 0.10, 0.09, 7),
        # Right giant tree crown (meets left canopy at top center!)
        (0.57, 0.08, 0.15, 0.13, 8),
        (0.71, 0.09, 0.17, 0.15, 9),
        (0.86, 0.10, 0.18, 0.17, 10),
        (0.96, 0.18, 0.14, 0.18, 11),
        (0.67, 0.21, 0.12, 0.10, 12),
        (0.81, 0.26, 0.15, 0.14, 13),
        (0.91, 0.35, 0.13, 0.13, 14),
        (0.04, 0.32, 0.10, 0.12, 15),
    ]

    for cx_n, cy_n, rx_n, ry_n, seed in puffs:
        cx = cx_n * cols
        cy = cy_n * rows
        rx = max(6.0, rx_n * cols)
        ry = max(4.0, ry_n * rows)
        r0 = max(0, int(cy - ry - 1))
        r1 = min(rows, int(cy + ry + 2))
        c0 = max(0, int(cx - rx - 1))
        c1 = min(cols, int(cx + rx + 2))

        for r in range(r0, r1):
            ny = (r - cy) / ry
            ny_sq = ny * ny
            row_off = r * cols
            for c in range(c0, c1):
                nx = (c - cx) / rx
                h = (_hash(c + seed * 19, r + seed * 37) % 100) / 100.0
                dist = nx * nx + ny_sq + (h - 0.5) * 0.30
                if dist >= 1.0:
                    continue

                idx = row_off + c
                # Lower edge of the overarching canopy catches bright reflected lake sunlight!
                lower_rim = (ny > 0.32) and (dist > 0.55)
                sun_dapple = (dist > 0.45) and (h > 0.86)

                if lower_rim:
                    ch = "*" if h > 0.62 else ("&" if h > 0.30 else "^")
                    col = CANOPY_SUN if h > 0.55 else CANOPY_LIT
                    lum = 0.62
                elif sun_dapple:
                    ch = "*" if h > 0.93 else "+"
                    col = CANOPY_SUN
                    lum = 0.72
                elif dist < 0.48:
                    ch = "@" if h > 0.65 else ("#" if h > 0.25 else "%")
                    col = CANOPY_DEEP if ny < 0.0 else CANOPY_DARK
                    lum = 0.14
                elif dist < 0.80:
                    ch = "%" if h > 0.50 else ("&" if h > 0.20 else "#")
                    col = CANOPY_MID if (ny > -0.1 or h > 0.55) else CANOPY_DARK
                    lum = 0.22
                else:
                    ch = "^" if h > 0.55 else ("~" if h > 0.25 else "&")
                    col = CANOPY_LIT if ny > 0.0 else CANOPY_MID
                    lum = 0.30

                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum


def _draw_foreground_grass(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    t: float,
) -> None:
    """Draw lush mossy foreground shore & swaying tall grass/reeds between the two tree roots."""
    # Soft mossy ground strip along the very bottom
    shore_start = int(rows * 0.88)
    for r in range(shore_start, rows):
        v = (r - shore_start) / max(1, rows - shore_start - 1)
        row_off = r * cols
        for c in range(cols):
            # Mound gently higher near left & right tree roots, lower in the center
            u = c / max(1, cols - 1)
            edge_h = (abs(u - 0.5) * 2.0) ** 1.6
            if v + edge_h * 0.45 < 0.38:
                continue
            idx = row_off + c
            h = _hash(c, r) % 10
            grid_ch[idx] = "," if h < 4 else ("." if h < 7 else "^")
            grid_col[idx] = GRASS_DEEP if v > 0.55 else GRASS_MID
            grid_lum[idx] = 0.16

    # Tall curved grass blades & lakeside reeds arching upward across the bottom center!
    blade_count = max(48, cols // 4)
    for i in range(blade_count):
        u = 0.16 + (i / max(1, blade_count - 1)) * 0.68
        base_c = int(u * cols)
        h_rand = (_hash(i, 41) % 100) / 100.0
        # Taller grass tufts spaced naturally across the foreground
        blade_h = max(5, int(rows * (0.10 + 0.16 * h_rand)))
        lean = ((_hash(i, 73) % 100) / 100.0 - 0.42) * 0.95
        sway = math.sin(t * 1.4 + i * 0.7) * 0.45

        for step in range(blade_h):
            r = rows - 1 - step
            frac = step / max(1, blade_h - 1)
            c = int(round(base_c + lean * (frac ** 1.55) * blade_h * 0.72 + sway * (frac ** 1.6)))
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                if step == blade_h - 1:
                    ch = "'" if abs(lean) < 0.25 else ("/" if lean > 0 else "\\")
                    col = GRASS_TIP
                    lum = 0.35
                else:
                    ch = "/" if lean > 0.18 else ("\\" if lean < -0.18 else "|")
                    col = GRASS_LIT if frac > 0.55 else (GRASS_MID if frac > 0.25 else GRASS_DEEP)
                    lum = 0.22
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum


def generate_forest_lake_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate the POV lakeside forest portal scene matching Galih's sketch."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    # 1. Wide Luminous Oval Forest Pond centered behind the two giant framing trees!
    pond_cx = cols * 0.50
    pond_cy = rows * 0.59
    pond_rx = cols * 0.46
    pond_ry = rows * 0.25

    for r in range(rows):
        ny = (r - pond_cy) / max(1.0, pond_ry)
        ny_sq = ny * ny
        row_off = r * cols
        for c in range(cols):
            nx = (c - pond_cx) / max(1.0, pond_rx)
            d_sq = nx * nx + ny_sq
            idx = row_off + c

            if d_sq <= 1.0:
                d = math.sqrt(d_sq)
                # Shimmering sunlit ripples across the whole oval pond!
                ripple = (
                    math.sin(r * 1.45 - t * 2.2 + math.sin(c * 0.16) * 1.5) * 0.55
                    + math.sin(c * 0.28 + r * 0.75 - t * 1.7) * 0.45
                )
                # Center of the pond glows brightest with reflected sky & sunlight;
                # outer perimeter darkens softly into emerald-teal tree reflections.
                center_glow = max(0.0, 1.0 - d * 0.92)
                base_col = _lerp_rgb(WATER_EDGE, WATER_BRIGHT, center_glow)

                if ripple > 0.62 and d < 0.85:
                    ch = "~" if (c + r) % 2 == 0 else "="
                    col = _lerp_rgb(base_col, GLINT_CORE, 0.62 * center_glow + 0.18)
                    lum = 0.78 * center_glow + 0.25
                elif ripple > 0.12:
                    ch = "-" if (c % 2 == 0) else "~"
                    col = _lerp_rgb(base_col, WATER_MID, 0.35)
                    lum = 0.36
                else:
                    ch = "." if d < 0.82 else ":"
                    col = _lerp_rgb(WATER_DEEP, base_col, 0.55)
                    lum = 0.22

                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum
            elif r > pond_cy - pond_ry * 0.8 and r < pond_cy + pond_ry * 1.3:
                # Soft mossy meadow & distant forest floor surrounding the oval pond edge
                h = _hash(c, r) % 10
                grid_ch[idx] = "." if h < 6 else ","
                grid_col[idx] = CANOPY_MID if h < 4 else CANOPY_DARK
                grid_lum[idx] = 0.16

    # 2. Scattered sparkling diamond/starlight glints across the shiny oval water!
    for ux, uy, size, phase in _GLINTS:
        gx = int(pond_cx + ux * pond_rx * 0.86)
        gy = int(pond_cy + uy * pond_ry * 0.86)
        pulse = 0.55 + 0.45 * math.sin(t * 2.4 + phase)
        _draw_sparkle(grid_ch, grid_col, grid_lum, cols, rows, gx, gy, size, pulse)

    # 3. Two Massive Ancient Framing Tree Trunks (Left & Right with flared roots!).
    _draw_massive_trunk(grid_ch, grid_col, grid_lum, cols, rows, side=-1)
    _draw_massive_trunk(grid_ch, grid_col, grid_lum, cols, rows, side=+1)

    # 4. Full Overarching Forest Canopy meeting across the entire top!
    _draw_canopy_arch(grid_ch, grid_col, grid_lum, cols, rows)

    # 5. Foreground Swaying Lakeside Grass & Reeds across the bottom between the roots!
    _draw_foreground_grass(grid_ch, grid_col, grid_lum, cols, rows, t)

    return (grid_ch, grid_col, grid_lum)


def render_forest_lake(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live POV Secret Forest Pond into AsciiCanvas."""
    t = params.time if params.auto_spin else 1.2
    grid_ch, grid_col, grid_lum = generate_forest_lake_grid(canvas.width, canvas.height, t)
    w = canvas.width
    for y in range(canvas.height):
        base = y * w
        for x in range(w):
            idx = base + x
            ch = grid_ch[idx]
            if ch == " ":
                continue
            r, g, b = grid_col[idx]
            canvas.put(x, y, ch, grid_lum[idx], _rgb_to_ansi256(r, g, b))

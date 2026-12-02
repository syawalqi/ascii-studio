"""Cinematic sunlit POV Forest Lake pure-ASCII scene (Studio Ghibli atmosphere).

Uses Galih's framing-trees + overarching-canopy + sparkling-lake + foreground-grass
composition, elevated into 5 rich depth planes:
1. Soft sunlit sky + diagonal volumetric golden sunbeams (god-rays)
2. Distant misty blue-green mountains & opposite wooded shore
3. Shimmering mirror lake with deep forest edge reflections, bright sky center,
   cascading diamond water glints, and floating lily pads with lotus blossoms
4. Organic gnarled foreground trees with forking limbs arching over the water,
   hanging ivy/willow vines, and multi-tone sunlit canopy with dappled sky gaps
5. Asymmetric mossy shore, weathered boulders, ferns, reeds, and drifting sunlit motes
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


# Rich sunlit forest & shimmering water palette
SKY_SUN: RGB = (255, 252, 224)
GOD_RAY: RGB = (255, 244, 186)

DIST_MTN_TOP: RGB = (146, 184, 188)
DIST_MTN_BASE: RGB = (114, 158, 154)
FAR_SHORE: RGB = (64, 114, 96)

WATER_SKY: RGB = (144, 206, 222)
WATER_MID: RGB = (74, 158, 178)
WATER_DEEP: RGB = (38, 108, 128)
WATER_SHADE: RGB = (24, 72, 74)
GLINT_WHITE: RGB = (255, 255, 240)
GLINT_GOLD: RGB = (255, 232, 138)

LILY_PAD: RGB = (48, 124, 68)
LILY_FLOWER: RGB = (244, 168, 186)

CANOPY_VOID: RGB = (14, 42, 30)
CANOPY_DARK: RGB = (26, 72, 46)
CANOPY_MID: RGB = (48, 114, 64)
CANOPY_LIT: RGB = (106, 168, 78)
CANOPY_GOLD: RGB = (196, 218, 98)

BARK_DARK: RGB = (44, 28, 20)
BARK_MID: RGB = (76, 50, 34)
BARK_LIT: RGB = (128, 90, 56)
MOSS_LIT: RGB = (88, 144, 68)
ROCK_DARK: RGB = (68, 74, 68)
ROCK_LIT: RGB = (114, 120, 108)

GRASS_DARK: RGB = (22, 62, 38)
GRASS_MID: RGB = (44, 106, 56)
GRASS_LIT: RGB = (104, 164, 74)
GRASS_TIP: RGB = (172, 204, 92)


def _hash(a: int, b: int) -> int:
    n = (a * 374761393 + b * 668265263) ^ (a * 1274126177)
    return ((n ^ (n >> 13)) * 1274126177 >> 16) & 0xFFFF


def _draw_thick_branch(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    w0: float,
    w1: float,
    arch: float,
) -> None:
    """Draw a curved organic tree limb tapering from thickness w0 to w1."""
    steps = max(12, int(math.hypot(x1 - x0, (y1 - y0) * 2.0) * 1.4))
    for i in range(steps + 1):
        u = i / steps
        px = x0 + (x1 - x0) * u
        py = y0 + (y1 - y0) * u - math.sin(u * math.pi) * arch
        rad = max(0.5, w0 + (w1 - w0) * u)
        r_int = int(round(py))
        for dr in range(-max(1, int(rad * 0.5)), max(1, int(rad * 0.5)) + 1):
            r = r_int + dr
            if not (0 <= r < rows):
                continue
            c_min = max(0, int(px - rad))
            c_max = min(cols - 1, int(px + rad))
            for c in range(c_min, c_max + 1):
                idx = r * cols + c
                is_top = dr < 0
                grid_ch[idx] = "=" if is_top else ("#" if (c + r) % 2 == 0 else "/")
                grid_col[idx] = BARK_LIT if is_top else (BARK_MID if dr == 0 else BARK_DARK)
                grid_lum[idx] = 0.18


def _draw_gnarled_tree(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    side: int,  # -1 left, +1 right
) -> None:
    """Draw a massive, organic gnarled foreground tree with curved trunk, roots, and limbs."""
    top_r = int(rows * 0.24)
    base_x = cols * (0.095 if side < 0 else 0.905)
    base_half_w = max(4.5, cols * 0.044)

    # 1. Curved gnarled trunk with wide organic roots gripping the mossy shore
    for r in range(top_r, rows):
        v = (r - top_r) / max(1, rows - top_r - 1)
        # Lean gracefully inward toward the lake, then flare roots outward at the bottom
        curve = (-side) * math.sin(v * math.pi * 0.9) * (cols * 0.022)
        root_flare = (max(0.0, (v - 0.72) / 0.28) ** 1.9) * (cols * 0.085)
        upper_flare = (max(0.0, (0.20 - v) / 0.20) ** 1.5) * (cols * 0.030)

        cx = base_x + curve
        inward_w = base_half_w + upper_flare + root_flare * 1.25
        outward_w = base_half_w + upper_flare + root_flare * 0.95
        c0 = max(0, int(cx - (outward_w if side < 0 else inward_w)))
        c1 = min(cols - 1, int(cx + (inward_w if side < 0 else outward_w)))
        row_off = r * cols

        for c in range(c0, c1 + 1):
            u = (c - c0) / max(1, c1 - c0)
            lit_u = u if side < 0 else (1.0 - u)
            idx = row_off + c
            h = _hash(c, r) % 100
            is_edge = (c == c0) or (c == c1)
            knot = (abs(v - 0.56) < 0.045) and (abs(lit_u - 0.55) < 0.14)

            if is_edge:
                ch = "(" if c == c0 else ")"
                col = BARK_LIT if lit_u > 0.6 else BARK_DARK
            elif knot:
                ch = "@" if h < 45 else "O"
                col = BARK_DARK
            elif v > 0.78 and lit_u > 0.55 and h < 42:
                ch = "~" if h < 22 else "*"
                col = MOSS_LIT
            else:
                groove = ((c + int(math.sin(r * 0.25 + c * 0.2) * 1.6)) % 4) == 0
                if lit_u > 0.74:
                    ch = ":" if groove else ("|" if h < 60 else ";")
                    col = BARK_LIT
                elif lit_u > 0.30:
                    ch = "|" if groove else ("#" if h < 48 else ":")
                    col = BARK_MID if h < 82 else MOSS_LIT
                else:
                    ch = "#" if groove else ("@" if h < 35 else "|")
                    col = BARK_DARK
            grid_ch[idx] = ch
            grid_col[idx] = col
            grid_lum[idx] = 0.16

    # 2. Thick forking limbs reaching diagonally out over the lake!
    trunk_top_x = base_x + (-side) * (cols * 0.015)
    if side < 0:
        _draw_thick_branch(grid_ch, grid_col, grid_lum, cols, rows, trunk_top_x + 2, rows * 0.34, cols * 0.36, rows * 0.16, 3.2, 0.8, rows * 0.05)
        _draw_thick_branch(grid_ch, grid_col, grid_lum, cols, rows, trunk_top_x + 3, rows * 0.42, cols * 0.26, rows * 0.31, 2.2, 0.6, rows * 0.03)
    else:
        _draw_thick_branch(grid_ch, grid_col, grid_lum, cols, rows, trunk_top_x - 2, rows * 0.33, cols * 0.62, rows * 0.15, 3.4, 0.8, rows * 0.05)
        _draw_thick_branch(grid_ch, grid_col, grid_lum, cols, rows, trunk_top_x - 3, rows * 0.43, cols * 0.72, rows * 0.30, 2.2, 0.6, rows * 0.03)


def _draw_canopy_and_vines(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    t: float,
) -> None:
    """Draw multi-layered sunlit forest canopy arching overhead + hanging swaying willow vines."""
    # Hanging delicate willow/ivy vines swaying gently from the overhead branches
    vines = [
        (0.18, 0.25, 0.24, 0.4),
        (0.24, 0.22, 0.21, 1.3),
        (0.31, 0.18, 0.17, 2.1),
        (0.38, 0.14, 0.12, 0.9),
        (0.62, 0.15, 0.14, 1.8),
        (0.69, 0.19, 0.19, 2.7),
        (0.76, 0.23, 0.23, 0.5),
        (0.82, 0.26, 0.22, 1.5),
    ]
    for vx_n, vy0_n, vlen_n, ph in vines:
        vx0 = vx_n * cols
        r0 = int(vy0_n * rows)
        v_steps = max(5, int(vlen_n * rows))
        for s in range(v_steps):
            r = r0 + s
            frac = s / max(1, v_steps - 1)
            sway = math.sin(t * 1.2 + ph + frac * 1.4) * (1.2 * frac)
            c = int(round(vx0 + sway))
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ":" if (s % 3 == 0) else ("|" if s % 2 == 0 else "'")
                grid_col[idx] = CANOPY_GOLD if frac > 0.65 else CANOPY_LIT
                grid_lum[idx] = 0.45 if frac > 0.65 else 0.28

    # Layered organic canopy clusters (leaving subtle bright sunlit sky peeks at top-center!)
    puffs = [
        # Deep outer frame canopy
        (0.04, 0.08, 0.15, 0.16, 1),
        (0.16, 0.06, 0.17, 0.15, 2),
        (0.30, 0.06, 0.15, 0.13, 3),
        (0.42, 0.04, 0.12, 0.10, 4),
        (0.58, 0.04, 0.13, 0.10, 5),
        (0.71, 0.06, 0.16, 0.13, 6),
        (0.85, 0.07, 0.17, 0.16, 7),
        (0.96, 0.14, 0.14, 0.17, 8),
        # Lower overhanging boughs framing the sunlit lake window
        (0.08, 0.22, 0.14, 0.12, 9),
        (0.21, 0.21, 0.13, 0.11, 10),
        (0.34, 0.16, 0.10, 0.08, 11),
        (0.67, 0.16, 0.11, 0.08, 12),
        (0.80, 0.22, 0.14, 0.12, 13),
        (0.92, 0.29, 0.12, 0.12, 14),
        (0.03, 0.30, 0.10, 0.11, 15),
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
                dist = nx * nx + ny_sq + (h - 0.5) * 0.34
                if dist >= 1.0:
                    continue
                # Occasional tiny sunlit sky peepholes inside outer canopy edges!
                if dist > 0.72 and h > 0.89:
                    continue

                idx = row_off + c
                # Lower inner rim facing the sunlit lake glows golden-green!
                lower_rim = (ny > 0.28) and (dist > 0.48)
                inner_sun = (abs(c / max(1, cols) - 0.5) < 0.24) and (dist > 0.40)

                if lower_rim or (inner_sun and h > 0.55):
                    ch = "*" if h > 0.65 else ("&" if h > 0.30 else "^")
                    col = CANOPY_GOLD if (h > 0.52 or inner_sun) else CANOPY_LIT
                    lum = 0.68
                elif dist < 0.46:
                    ch = "@" if h > 0.62 else ("#" if h > 0.25 else "%")
                    col = CANOPY_VOID if ny < -0.1 else CANOPY_DARK
                    lum = 0.14
                elif dist < 0.78:
                    ch = "%" if h > 0.48 else ("&" if h > 0.20 else "#")
                    col = CANOPY_MID if (ny > -0.12 or h > 0.50) else CANOPY_DARK
                    lum = 0.24
                else:
                    ch = "^" if h > 0.55 else ("~" if h > 0.25 else "&")
                    col = CANOPY_LIT if ny > 0.0 else CANOPY_MID
                    lum = 0.34

                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum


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
    """Draw a crisp 4-point starlight diamond glint on the sunlit water."""
    if pulse < 0.22:
        return
    hi = GLINT_WHITE if pulse > 0.5 else GLINT_GOLD
    lo = GLINT_GOLD
    if size == 1:
        if 0 <= cy < rows and 0 <= cx < cols:
            idx = cy * cols + cx
            grid_ch[idx] = "*" if pulse > 0.55 else "+"
            grid_col[idx] = hi
            grid_lum[idx] = 0.94
    elif size == 2:
        for dx, dy, ch, col, lum in (
            (0, -1, "|", lo, 0.84),
            (-1, 0, "-", lo, 0.84),
            (0, 0, "*", hi, 1.0),
            (1, 0, "-", lo, 0.84),
            (0, 1, "|", lo, 0.82),
        ):
            r, c = cy + dy, cx + dx
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum
    else:
        for dx, dy, ch, col, lum in (
            (0, -2, ".", lo, 0.72),
            (0, -1, "|", hi, 0.94),
            (-2, 0, "-", lo, 0.78),
            (-1, 0, "=", hi, 0.94),
            (0, 0, "@", hi, 1.0),
            (1, 0, "=", hi, 0.94),
            (2, 0, "-", lo, 0.78),
            (0, 1, "|", hi, 0.92),
            (0, 2, ".", lo, 0.70),
        ):
            r, c = cy + dy, cx + dx
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = lum


def _draw_lily_pad(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: int,
    cy: int,
    has_flower: bool,
) -> None:
    """Draw a floating lily pad (and optional lotus blossom) near the calm shore."""
    art = [
        " .===. ",
        "(==== )",
        " '===' ",
    ]
    for r_i, line in enumerate(art):
        r = cy - 1 + r_i
        if not (0 <= r < rows):
            continue
        for c_i, ch in enumerate(line):
            if ch == " ":
                continue
            c = cx - 3 + c_i
            if 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = LILY_PAD
                grid_lum[idx] = 0.25
    if has_flower and 0 <= cy - 1 < rows and 0 <= cx < cols:
        for dx, ch in ((-1, "("), (0, "*"), (1, ")")):
            if 0 <= cx + dx < cols:
                idx = (cy - 1) * cols + (cx + dx)
                grid_ch[idx] = ch
                grid_col[idx] = LILY_FLOWER if dx != 0 else GLINT_WHITE
                grid_lum[idx] = 0.85


def _draw_foreground_shore(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    t: float,
) -> None:
    """Draw mossy foreground shore, weathered boulders, ferns, and tall swaying lakeside grass."""
    # 1. Undulating mossy bank along the bottom
    for r in range(int(rows * 0.84), rows):
        v = (r - rows * 0.84) / max(1.0, rows * 0.16)
        row_off = r * cols
        for c in range(cols):
            u = c / max(1, cols - 1)
            bank_curve = 0.36 * ((abs(u - 0.5) * 2.0) ** 1.5) + math.sin(u * 9.0) * 0.06
            if v + bank_curve < 0.48:
                continue
            idx = row_off + c
            h = _hash(c, r) % 10
            grid_ch[idx] = "," if h < 4 else ("." if h < 7 else "^")
            grid_col[idx] = GRASS_DARK if v > 0.62 else GRASS_MID
            grid_lum[idx] = 0.16

    # 2. Weathered mossy boulders nestled near the left & right roots
    boulders = [(0.23, 0.91, 5.5, 2.3), (0.76, 0.92, 6.0, 2.5), (0.29, 0.95, 3.8, 1.7)]
    for bx_n, by_n, rx, ry in boulders:
        bx, by = bx_n * cols, by_n * rows
        for r in range(max(0, int(by - ry - 1)), min(rows, int(by + ry + 2))):
            for c in range(max(0, int(bx - rx - 1)), min(cols, int(bx + rx + 2))):
                nx = (c - bx) / rx
                ny = (r - by) / ry
                if nx * nx + ny * ny <= 1.0:
                    idx = r * cols + c
                    grid_ch[idx] = "~" if ny < -0.35 else ("#" if ny > 0.2 else "=")
                    grid_col[idx] = MOSS_LIT if ny < -0.35 else (ROCK_LIT if nx < 0.1 else ROCK_DARK)
                    grid_lum[idx] = 0.22

    # 3. Tall graceful swaying lakeside grass blades & cattail reeds across the bottom!
    blade_count = max(56, cols // 4)
    for i in range(blade_count):
        u = 0.12 + (i / max(1, blade_count - 1)) * 0.76
        base_c = int(u * cols)
        h_rand = (_hash(i, 41) % 100) / 100.0
        # Frame taller reeds on left/right, slightly lower open view in the very middle!
        center_dip = 0.55 + 0.45 * abs(u - 0.5) * 2.0
        blade_h = max(4, int(rows * (0.07 + 0.14 * h_rand * center_dip)))
        lean = ((_hash(i, 73) % 100) / 100.0 - 0.46) * 0.95
        sway = math.sin(t * 1.3 + i * 0.75) * 0.45

        for step in range(blade_h):
            r = rows - 1 - step
            frac = step / max(1, blade_h - 1)
            c = int(round(base_c + lean * (frac ** 1.55) * blade_h * 0.75 + sway * (frac ** 1.6)))
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                if step == blade_h - 1 and (i % 7 == 0) and blade_h > 9:
                    grid_ch[idx] = "#"
                    grid_col[idx] = BARK_LIT  # Cattail head
                    grid_lum[idx] = 0.25
                elif step == blade_h - 1:
                    grid_ch[idx] = "'" if abs(lean) < 0.25 else ("/" if lean > 0 else "\\")
                    grid_col[idx] = GRASS_TIP
                    grid_lum[idx] = 0.38
                else:
                    grid_ch[idx] = "/" if lean > 0.18 else ("\\" if lean < -0.18 else "|")
                    grid_col[idx] = GRASS_LIT if frac > 0.55 else (GRASS_MID if frac > 0.25 else GRASS_DARK)
                    grid_lum[idx] = 0.22


def generate_forest_lake_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate a 5-plane cinematic sunlit POV forest lake scene."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    horizon_r = int(rows * 0.45)
    sun_cx = cols * 0.50
    sun_cy = rows * 0.26

    # 1. Soft diagonal golden sunbeams (god-rays) streaming through the canopy onto the water!
    rays = (
        (0.42, 0.28, 0.055),
        (0.50, 0.22, 0.070),
        (0.58, 0.18, 0.050),
    )
    for r in range(int(rows * 0.10), int(rows * 0.85)):
        row_off = r * cols
        ny = r / max(1, rows)
        for c in range(cols):
            nx = c / max(1, cols)
            for rx0, slope, width_r in rays:
                beam_x = rx0 + (ny - 0.15) * slope
                dist = abs(nx - beam_x)
                if dist < width_r and ((c + r) % 3 == 0):
                    fade = (1.0 - dist / width_r) * (1.0 - ny * 0.65)
                    if fade > 0.25:
                        idx = row_off + c
                        grid_ch[idx] = "\\" if slope > 0 else "/"
                        grid_col[idx] = GOD_RAY
                        grid_lum[idx] = 0.76 * fade

    # 2. Distant misty blue-green mountains & forested far shore (gives epic horizon depth!).
    for c in range(cols):
        nx = c / max(1, cols - 1)
        mtn = (
            math.sin(nx * 5.8 + 0.3) * 0.052
            + math.cos(nx * 12.2 - 1.1) * 0.022
            + math.exp(-((nx - 0.48) / 0.18) ** 2) * 0.045
        )
        peak_r = max(4, int((0.43 - mtn) * rows))
        for r in range(peak_r, horizon_r):
            idx = r * cols + c
            d_top = r - peak_r
            if d_top == 0:
                grid_ch[idx] = "^" if (c % 2 == 0) else "~"
                grid_col[idx] = _lerp_rgb(DIST_MTN_TOP, SKY_SUN, 0.32 if abs(nx - 0.50) < 0.22 else 0.05)
            else:
                grid_ch[idx] = ":" if ((c + r) % 3 == 0) else "."
                grid_col[idx] = DIST_MTN_BASE if d_top > 3 else DIST_MTN_TOP
            grid_lum[idx] = 0.22

    # Soft distant evergreen shoreline along the far edge of the lake
    for c in range(cols):
        nx = c / max(1, cols - 1)
        fh = 2 + int(abs(math.sin(nx * 36.0 + 0.7)) * 3.5)
        for s in range(fh):
            r = horizon_r - 1 - s
            if 0 <= r < rows:
                idx = r * cols + c
                grid_ch[idx] = "^" if s == fh - 1 else (":" if (c + s) % 2 == 0 else "#")
                grid_col[idx] = FAR_SHORE
                grid_lum[idx] = 0.18

    # 3. Shimmering Mirror Lake with deep emerald canopy reflections + dazzling golden glitter!
    for r in range(horizon_r, rows):
        w_frac = (r - horizon_r) / max(1, rows - horizon_r - 1)
        row_off = r * cols
        # Sunlit glitter path widens organically in perspective across the lake!
        glitter_w = cols * (0.12 + 0.22 * (w_frac ** 0.9))

        for c in range(cols):
            idx = row_off + c
            nx = c / max(1, cols - 1)
            dx_c = abs(c - sun_cx)

            ripple = (
                math.sin(r * 1.45 - t * 2.2 + math.sin(c * 0.17) * 1.5) * 0.55
                + math.sin(c * 0.30 + r * 0.80 - t * 1.7) * 0.45
            )
            # Edges of the lake hold rich dark-emerald reflections of the giant framing trees!
            edge_shade = max(0.0, min(1.0, (abs(nx - 0.50) - 0.18) / 0.26))
            water_base = _lerp_rgb(WATER_SKY, WATER_DEEP, w_frac * 0.65)
            water_col = _lerp_rgb(water_base, WATER_SHADE, edge_shade * 0.82)

            if dx_c < glitter_w:
                sun_s = (1.0 - (dx_c / glitter_w) ** 1.35) * (0.52 + 0.48 * ripple)
                if sun_s > 0.64:
                    grid_ch[idx] = "*" if ripple > 0.35 else "="
                    grid_col[idx] = GLINT_WHITE
                    grid_lum[idx] = 0.96
                    continue
                if sun_s > 0.32:
                    grid_ch[idx] = "~" if (c + r) % 2 == 0 else "-"
                    grid_col[idx] = _lerp_rgb(water_col, GLINT_GOLD, sun_s * 1.15)
                    grid_lum[idx] = 0.78
                    continue

            if ripple > 0.52:
                grid_ch[idx] = "~"
                grid_col[idx] = _lerp_rgb(water_col, GLINT_WHITE, 0.32 * (1.0 - edge_shade))
                grid_lum[idx] = 0.44 * (1.0 - edge_shade * 0.5)
            elif ripple > 0.08:
                grid_ch[idx] = "-" if (c % 2 == 0) else "="
                grid_col[idx] = _lerp_rgb(water_col, WATER_MID, 0.35)
                grid_lum[idx] = 0.25
            else:
                grid_ch[idx] = "." if edge_shade < 0.6 else ":"
                grid_col[idx] = water_col
                grid_lum[idx] = 0.16

    # 4. Crisp 4-point starlight diamond sparkles dancing across the sunlit water!
    sparkles = [
        (0.41, 0.51, 2, 0.4),
        (0.48, 0.50, 3, 1.2),
        (0.56, 0.52, 2, 2.1),
        (0.35, 0.58, 1, 3.0),
        (0.45, 0.59, 2, 0.8),
        (0.53, 0.61, 3, 2.5),
        (0.62, 0.58, 2, 1.7),
        (0.39, 0.68, 2, 3.4),
        (0.50, 0.70, 3, 0.2),
        (0.60, 0.69, 2, 2.8),
        (0.46, 0.77, 2, 1.5),
        (0.55, 0.78, 1, 3.9),
        (0.33, 0.74, 1, 2.2),
        (0.67, 0.73, 1, 0.9),
    ]
    for sx_n, sy_n, sz, ph in sparkles:
        pulse = 0.55 + 0.45 * math.sin(t * 2.5 + ph)
        _draw_sparkle(grid_ch, grid_col, grid_lum, cols, rows, int(sx_n * cols), int(sy_n * rows), sz, pulse)

    # 5. Floating lily pads & lotus blossoms near the calm water edges!
    _draw_lily_pad(grid_ch, grid_col, grid_lum, cols, rows, int(cols * 0.28), int(rows * 0.79), True)
    _draw_lily_pad(grid_ch, grid_col, grid_lum, cols, rows, int(cols * 0.33), int(rows * 0.82), False)
    _draw_lily_pad(grid_ch, grid_col, grid_lum, cols, rows, int(cols * 0.71), int(rows * 0.80), True)

    # 6. Massive Organic Gnarled Framing Trees (with curved trunks, roots & overhanging limbs!).
    _draw_gnarled_tree(grid_ch, grid_col, grid_lum, cols, rows, side=-1)
    _draw_gnarled_tree(grid_ch, grid_col, grid_lum, cols, rows, side=+1)

    # 7. Overarching Multi-Tone Sunlit Forest Canopy + Swaying Willow Vines!
    _draw_canopy_and_vines(grid_ch, grid_col, grid_lum, cols, rows, t)

    # 8. Mossy Foreground Shore, Boulders & Swaying Lakeside Reeds/Cattails!
    _draw_foreground_shore(grid_ch, grid_col, grid_lum, cols, rows, t)

    # 9. Tiny golden sunlit pollen/firefly motes floating lazily in the forest air!
    for i in range(18):
        mx = int((((i * 89 + 17) % 100) / 100.0 * 0.64 + 0.18 + math.sin(t * 0.7 + i) * 0.015) * cols)
        my = int((((i * 67 + 23) % 100) / 100.0 * 0.52 + 0.18 + math.cos(t * 0.9 + i * 1.3) * 0.015) * rows)
        if 0 <= my < rows and 0 <= mx < cols:
            idx = my * cols + mx
            if grid_lum[idx] < 0.7:
                grid_ch[idx] = "*" if (i % 3 == 0) else "."
                grid_col[idx] = GLINT_WHITE if (i % 3 == 0) else GLINT_GOLD
                grid_lum[idx] = 0.90

    return (grid_ch, grid_col, grid_lum)


def render_forest_lake(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live cinematic POV Forest Lake into AsciiCanvas."""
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

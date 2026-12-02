"""Sunlit Arabian Desert pure-ASCII scene (light-mode golden-hour palette).

Provides both:
- `generate_desert_grid(cols, rows, t)` -> 24-bit RGB pure-ASCII grid designed for a
  warm light-mode sunlit sky & sand background (used by `export_wallpaper.py`).
- `render_desert(canvas, params)` -> live animated terminal scene in ASCII Studio.
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


# Warm desert ink palette (designed to pop cleanly on bright sunlit parchment/sand)
INK_SUN_CORE: RGB = (255, 250, 220)
INK_SUN_MID: RGB = (255, 206, 108)
INK_SUN_EDGE: RGB = (242, 154, 76)
INK_CLOUD: RGB = (255, 245, 232)
INK_CLOUD_SHADE: RGB = (224, 188, 158)
INK_BIRD: RGB = (108, 66, 48)
INK_MIRAGE: RGB = (176, 126, 98)

INK_OASIS_DEEP: RGB = (24, 118, 128)
INK_OASIS_MID: RGB = (48, 162, 166)
INK_OASIS_SPARK: RGB = (245, 248, 235)
INK_PALM_TRUNK: RGB = (102, 64, 38)
INK_PALM_LEAF: RGB = (42, 92, 54)
INK_PALM_LIGHT: RGB = (76, 128, 72)
INK_CARAVAN: RGB = (74, 40, 26)

# 5 overlapping dune layers: (base_y, amp1, freq1, phase1, amp2, freq2, sunlit_rgb, shadow_rgb, crest_rgb)
_DUNE_LAYERS: list[tuple[float, float, float, float, float, float, RGB, RGB, RGB]] = [
    # 0: Far hazy desert ridge
    (0.49, 0.048, 4.2, 0.4, 0.018, 8.5, (216, 162, 112), (168, 104, 66), (248, 214, 168)),
    # 1: Mid-far sweeping dunes (caravan walks here!)
    (0.57, 0.064, 3.4, 2.1, 0.022, 7.1, (198, 134, 76), (132, 66, 36), (246, 202, 140)),
    # 2: Midground valley dunes (oasis nestles below!)
    (0.66, 0.066, 3.9, 4.3, 0.020, 8.2, (182, 112, 54), (112, 50, 26), (240, 186, 118)),
    # 3: Near dramatic wind-sculpted dune
    (0.77, 0.074, 3.1, 1.1, 0.024, 6.4, (166, 92, 38), (92, 38, 18), (232, 168, 96)),
    # 4: Foreground sweeping corner dune
    (0.89, 0.070, 2.7, 3.6, 0.018, 5.8, (148, 76, 30), (72, 28, 14), (218, 148, 80)),
]


def _dune_y(nx: float, layer_idx: int) -> tuple[float, float]:
    """Return (ridge_y, slope_dy_dx) at normalized x for a dune layer."""
    base_y, a1, f1, p1, a2, f2, _, _, _ = _DUNE_LAYERS[layer_idx]
    y = base_y + math.sin(nx * f1 + p1) * a1 + math.cos(nx * f2 + p1 * 1.4) * a2
    dy_dx = math.cos(nx * f1 + p1) * a1 * f1 - math.sin(nx * f2 + p1 * 1.4) * a2 * f2
    return (y, dy_dx)


def _draw_palm(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    base_c: int,
    base_r: int,
    height: int,
    lean: float,
    t: float,
) -> None:
    """Draw a curved desert date palm with feathery arched ASCII fronds."""
    if height < 4:
        return
    sway = math.sin(t * 1.3 + base_c * 0.2) * 0.45
    top_c = base_c
    top_r = base_r - height

    # Curved trunk
    for i in range(height):
        frac = i / max(1, height - 1)
        r = base_r - i
        c = int(round(base_c + (lean * (frac ** 1.4) * height * 0.35) + sway * (frac ** 1.8)))
        if i == height - 1:
            top_c = c
            top_r = r
        if 0 <= r < rows and 0 <= c < cols:
            idx = r * cols + c
            grid_ch[idx] = "/" if lean > 0.15 else ("\\" if lean < -0.15 else "|")
            grid_col[idx] = INK_PALM_TRUNK
            grid_lum[idx] = 0.2
            if height >= 8 and i < height // 3 and 0 <= c + 1 < cols:
                grid_ch[idx + 1] = "|"
                grid_col[idx + 1] = INK_PALM_TRUNK
                grid_lum[idx + 1] = 0.2

    # Arched feathery palm fronds radiating from crown
    frond_len = max(3, int(height * 0.65))
    fronds = (
        (-1.0, -0.35, 0.55),
        (-0.85, -0.75, 0.45),
        (-0.35, -0.95, 0.35),
        (0.35, -0.95, 0.35),
        (0.85, -0.75, 0.45),
        (1.0, -0.35, 0.55),
    )
    for dx_dir, dy_dir, droop in fronds:
        for step in range(1, frond_len + 1):
            u = step / frond_len
            fc = int(round(top_c + dx_dir * step * 1.35 + sway * u))
            fr = int(round(top_r + dy_dir * step * 0.55 + droop * (u * u) * frond_len * 0.65))
            if 0 <= fr < rows and 0 <= fc < cols:
                idx = fr * cols + fc
                if u > 0.72:
                    ch = "\\" if dx_dir > 0 else "/"
                elif abs(dy_dir) > 0.7:
                    ch = "^" if u < 0.5 else "~"
                else:
                    ch = "-" if u < 0.5 else ("\\" if dx_dir > 0 else "/")
                grid_ch[idx] = ch
                grid_col[idx] = INK_PALM_LIGHT if dx_dir > 0 else INK_PALM_LEAF
                grid_lum[idx] = 0.25

    if 0 <= top_r < rows and 0 <= top_c < cols:
        idx = top_r * cols + top_c
        grid_ch[idx] = "*"
        grid_col[idx] = INK_PALM_LEAF
        grid_lum[idx] = 0.25


def _draw_mirage_city(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: int,
    base_r: int,
) -> None:
    """Draw a grand Arabian sandstone palace with towering minarets, domes, and arched colonnades."""
    art = [
        "                                    ^                                     ",
        "                                    |                                     ",
        "                 ^                .-^-.                ^                  ",
        "                 |              .':::::'.              |                  ",
        "                /^\\           .':::::::::'.           /^\\                 ",
        "               /::: \\        /:::::::::::::\\        / :::\\                ",
        "              [=====]       |:::::::::::::::|       [=====]               ",
        "      ^        |:::|    ^    \\:::::::::::::/    ^    |:::|        ^       ",
        "      |        |:::|    |   ._':::::::::::'_.   |    |:::|        |       ",
        "     /^\\       |:::|   /^\\ /:::::::.:::.:::::\\ /^\\   |:::|       /^\\      ",
        "    [===]    .-|:::|-.|:::|::::::.':::::'.::::|:::|.-|:::|-.    [===]     ",
        "     |:|   .'::|:::|::|:::|:::::/:::::::::\\:::|:::|::|:::|::'.   |:|      ",
        "     |:|  /::::|:::|::|:::|::::|:::::::::::|::|:::|::|:::|::::\\  |:|      ",
        "     |:|_|:::::|:::|::|:::|::::|:::.___:::|:::|:::|::|:::|:::::|_|:|      ",
        "    _|:::|:::::|:::|::|:::|::::|::/     \\::|::|:::|::|:::|:::::|:::|_     ",
        "   |:::::|::___|:|:|::|___|:___|:|  ___  |:|__|___|:|:|__|___::|:::::|    ",
        "   |::/\\:|:/   \\:|:|:/   \\:/   \\:| /   \\ |:/   \\:/   \\:|:| / \\:|:/\\::|    ",
        "   |::||:| |   | |:| |   | |   | | |   | | |   | |   | |:| | |:| ||::|    ",
        "___|::||:|_|___|_|_|_|___|_|___|_|_|___|_|_|___|_|___|_|_|_|_|:|_||::|___ ",
    ]
    h = len(art)
    w = max(len(line) for line in art)
    x0 = cx - w // 2
    y0 = base_r - h
    sunlit_stone: RGB = (196, 134, 90)
    mid_stone: RGB = (164, 102, 68)
    shadow_stone: RGB = (128, 74, 48)
    dome_gold: RGB = (212, 148, 86)

    for r_i, line in enumerate(art):
        r = y0 + r_i
        if not (0 <= r < rows):
            continue
        for c_i, ch in enumerate(line):
            if ch == " ":
                continue
            c = x0 + c_i
            if 0 <= c < cols:
                idx = r * cols + c
                # Right-facing edges catch golden sunlight; left-facing edges hold warm sandstone shadow.
                side_u = c_i / max(1, w - 1)
                if r_i <= 8 and ch in (":", ".", "'", "^", "|"):
                    col = _lerp_rgb(mid_stone, dome_gold, 0.35 + 0.55 * side_u)
                elif ch in ("[", "]", "=", "_", "|", "/", "\\"):
                    col = _lerp_rgb(shadow_stone, sunlit_stone, side_u)
                else:
                    col = _lerp_rgb(shadow_stone, mid_stone, 0.25 + 0.75 * side_u)
                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = 0.28


def _draw_camel(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: int,
    base_r: int,
    with_rider: bool = True,
) -> None:
    """Draw a graceful, unmistakable Arabian dromedary camel silhouette striding left."""
    if with_rider:
        art = [
            "             o           ",
            "   ,,       /|\\          ",
            "  <##=     /#@#\\         ",
            "   \\#\\   _/#####\\        ",
            "    \\#\\_/########\\,      ",
            "     \\############|\\     ",
            "      \\###/''\\###/  '    ",
            "       | |    | |        ",
            "      /  |    |  \\       ",
        ]
    else:
        art = [
            "                         ",
            "   ,,      .--.          ",
            "  <##=   _/####\\_        ",
            "   \\#\\  /########\\       ",
            "    \\#\\/##########\\,     ",
            "     \\############|\\     ",
            "      \\###/''\\###/  '    ",
            "       | |    | |        ",
            "      /  |    |  \\       ",
        ]
    h = len(art)
    w = max(len(s) for s in art)
    x0 = cx - w // 2
    y0 = base_r - h
    rider_rgb: RGB = (148, 48, 30)
    pack_rgb: RGB = (118, 56, 32)
    shadow_rgb: RGB = (134, 78, 44)

    for r_i, line in enumerate(art):
        r = y0 + r_i
        if not (0 <= r < rows):
            continue
        for c_i, ch in enumerate(line):
            if ch == " ":
                continue
            c = x0 + c_i
            if 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                if with_rider and r_i <= 2 and c_i >= 10:
                    grid_col[idx] = rider_rgb
                elif ch == "@":
                    grid_col[idx] = pack_rgb
                else:
                    grid_col[idx] = INK_CARAVAN
                grid_lum[idx] = 0.15

    # Soft elongated sand shadow beneath the camel.
    if 0 <= base_r < rows:
        for dx in range(-6, 7):
            sc = cx + dx
            if 0 <= sc < cols:
                idx = base_r * cols + sc
                grid_ch[idx] = "_" if abs(dx) < 4 else "."
                grid_col[idx] = shadow_rgb
                grid_lum[idx] = 0.15


def _draw_guide(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: int,
    base_r: int,
) -> None:
    """Draw a robed Bedouin guide on foot leading the camel caravan with a staff."""
    art = [
        "  o  /",
        " /|\\/",
        " /#\\ ",
        " /#\\ ",
        " / \\ ",
    ]
    h = len(art)
    y0 = base_r - h
    for r_i, line in enumerate(art):
        r = y0 + r_i
        if not (0 <= r < rows):
            continue
        for c_i, ch in enumerate(line):
            if ch == " ":
                continue
            c = cx - 2 + c_i
            if 0 <= c < cols:
                idx = r * cols + c
                grid_ch[idx] = ch
                grid_col[idx] = INK_CARAVAN
                grid_lum[idx] = 0.15


def generate_desert_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate a full-resolution 24-bit RGB pure-ASCII sunlit Arabian Desert."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    # 1. Glowing Golden Desert Sun (upper-right sky, leaving top-left clear for sticky notes!).
    sun_cx = cols * 0.77
    sun_cy = rows * 0.21
    sun_r = max(4.0, min(rows * 0.11, cols * 0.055))

    for r in range(int(rows * 0.56)):
        row_off = r * cols
        for c in range(cols):
            dx = (c - sun_cx) * 0.50
            dy = r - sun_cy
            d = math.hypot(dx, dy)
            idx = row_off + c
            if d <= sun_r:
                edge = 1.0 - (d / sun_r) ** 2.4
                grid_ch[idx] = "@" if edge > 0.75 else ("#" if edge > 0.45 else "*")
                grid_col[idx] = _lerp_rgb(INK_SUN_MID, INK_SUN_CORE, edge)
                grid_lum[idx] = 0.95
            elif d <= sun_r * 1.85:
                ang = math.atan2(dy, dx)
                ray = 0.5 + 0.5 * math.sin(ang * 12.0 + t * 0.35)
                fade = (1.0 - (d - sun_r) / (sun_r * 0.85)) * (0.4 + 0.6 * ray)
                if fade > 0.22 and ((c + r) % 2 == 0):
                    grid_ch[idx] = ":" if fade > 0.55 else "."
                    grid_col[idx] = _lerp_rgb(INK_SUN_EDGE, INK_SUN_MID, fade)
                    grid_lum[idx] = 0.75 * fade

    # 2. Delicate wispy sunlit clouds drifting across the sky.
    clouds = [
        (0.18, 0.16, 0.13, 0.025),
        (0.46, 0.12, 0.16, 0.028),
        (0.62, 0.27, 0.11, 0.020),
        (0.88, 0.14, 0.10, 0.020),
    ]
    for cx_n, cy_n, rx_n, ry_n in clouds:
        ccx = ((cx_n + t * 0.006) % 1.15 - 0.075) * cols
        ccy = cy_n * rows
        crx = max(5.0, rx_n * cols)
        cry = max(1.5, ry_n * rows)
        for r in range(max(0, int(ccy - cry - 1)), min(rows, int(ccy + cry + 2))):
            for c in range(max(0, int(ccx - crx - 1)), min(cols, int(ccx + crx + 2))):
                nx_c = (c - ccx) / crx
                ny_c = (r - ccy) / cry
                dist = nx_c * nx_c + ny_c * ny_c
                if dist < 1.0:
                    idx = r * cols + c
                    if grid_lum[idx] > 0.6:
                        continue
                    grid_ch[idx] = "~" if dist < 0.45 else ("-" if ny_c > 0.2 else ".")
                    grid_col[idx] = INK_CLOUD if ny_c < 0.1 else INK_CLOUD_SHADE
                    grid_lum[idx] = 0.35

    # Distant soaring desert birds
    birds = [(0.34, 0.25), (0.37, 0.23), (0.40, 0.26), (0.55, 0.20), (0.58, 0.22)]
    for bx_n, by_n in birds:
        bc = int(((bx_n + t * 0.012) % 1.0) * cols)
        br = int(by_n * rows)
        if 0 <= br < rows and 1 <= bc < cols - 1:
            flap = math.sin(t * 4.0 + bx_n * 20.0) > 0
            grid_ch[br * cols + bc] = "v" if flap else "^"
            grid_col[br * cols + bc] = INK_BIRD
            grid_lum[br * cols + bc] = 0.15

    # 3. Distant Arabian domes & minarets mirage on the left-center horizon.
    mirage_x = int(cols * 0.27)
    mirage_y = int(_dune_y(0.27, 0)[0] * rows) + 1
    _draw_mirage_city(grid_ch, grid_col, grid_lum, cols, rows, mirage_x, mirage_y)

    # 4. Five Overlapping 3D Sculpted Sand Dunes (sun on right -> right slopes lit, left shadowed!).
    for layer_idx, (_, _, _, _, _, _, sun_rgb, shad_rgb, crest_rgb) in enumerate(_DUNE_LAYERS):
        for c in range(cols):
            nx = c / max(1, cols - 1)
            ry_norm, slope = _dune_y(nx, layer_idx)
            ridge_r = max(2, int(ry_norm * rows))

            # Sun is to the upper-right: slopes tilting toward the right (slope > 0) are shadowed,
            # slopes tilting up toward the right (slope < 0) catch direct warm golden sunlight!
            for r in range(ridge_r, rows):
                d_top = r - ridge_r
                idx = r * cols + c

                if d_top == 0:
                    grid_ch[idx] = "~" if abs(slope) < 0.12 else ("/" if slope < 0 else "\\")
                    grid_col[idx] = crest_rgb
                    grid_lum[idx] = 0.55
                    continue

                # Subtle wind-swept shadow line curving down from peaks
                # (smoothly blends sunlit vs shadowed sand face!)
                lit_factor = max(0.0, min(1.0, 0.5 - slope * 1.9 + math.sin(nx * 9.0 + d_top * 0.08) * 0.15))
                ripple = math.sin(c * 0.28 + r * 0.85 + layer_idx * 1.7)

                if lit_factor > 0.52:
                    # Sunlit warm golden sand slope
                    if ripple > 0.65:
                        ch = "~"
                    elif (c + r * 3) % 5 == 0:
                        ch = ","
                    else:
                        ch = "."
                    col = _lerp_rgb(sun_rgb, crest_rgb, (lit_factor - 0.52) * 0.9)
                else:
                    # Shaded rich terracotta / sienna leeward slope
                    shadow_depth = 1.0 - lit_factor / 0.52
                    if shadow_depth > 0.65 and ripple > 0.1:
                        ch = "#" if layer_idx >= 3 else "="
                    elif shadow_depth > 0.35:
                        ch = ":" if (c + r) % 2 == 0 else "/"
                    else:
                        ch = ";" if ripple > 0 else "."
                    col = _lerp_rgb(sun_rgb, shad_rgb, 0.35 + 0.65 * shadow_depth)

                grid_ch[idx] = ch
                grid_col[idx] = col
                grid_lum[idx] = 0.20

        # Place the Bedouin guide + camel caravan walking along dune layer 1!
        if layer_idx == 1:
            guide_u = (0.50 - t * 0.004) % 0.88 + 0.04
            gc = int(guide_u * cols)
            gr = int(_dune_y(guide_u, 1)[0] * rows) + 1
            _draw_guide(grid_ch, grid_col, grid_lum, cols, rows, gc, gr)
            for k in range(3):
                u = (0.57 + k * 0.105 - t * 0.004) % 0.90 + 0.05
                cc = int(u * cols)
                cr = int(_dune_y(u, 1)[0] * rows) + 1
                _draw_camel(grid_ch, grid_col, grid_lum, cols, rows, cc, cr, with_rider=(k != 1))

        # Place the tranquil turquoise desert oasis & date palms in the valley of dune layer 2!
        if layer_idx == 2:
            oasis_cx = cols * 0.32
            oasis_cy = rows * 0.72
            oasis_rx = max(10.0, cols * 0.115)
            oasis_ry = max(2.2, rows * 0.036)
            for r in range(max(0, int(oasis_cy - oasis_ry - 1)), min(rows, int(oasis_cy + oasis_ry + 2))):
                for c in range(max(0, int(oasis_cx - oasis_rx - 1)), min(cols, int(oasis_cx + oasis_rx + 2))):
                    dx_o = (c - oasis_cx) / oasis_rx
                    dy_o = (r - oasis_cy) / oasis_ry
                    d_o = dx_o * dx_o + dy_o * dy_o
                    if d_o < 1.0:
                        idx = r * cols + c
                        shimmer = math.sin(c * 0.55 - t * 2.5 + r * 1.4)
                        if shimmer > 0.78 and abs(dx_o - 0.15) < 0.45:
                            grid_ch[idx] = "*"
                            grid_col[idx] = INK_OASIS_SPARK
                            grid_lum[idx] = 0.85
                        else:
                            grid_ch[idx] = "~" if (c + r) % 2 == 0 else "="
                            grid_col[idx] = INK_OASIS_MID if d_o < 0.55 else INK_OASIS_DEEP
                            grid_lum[idx] = 0.45

            # Date palm cluster framing the oasis shoreline
            palms = [
                (0.21, 0.72, 0.13, -0.45),
                (0.24, 0.71, 0.16, 0.30),
                (0.40, 0.71, 0.15, -0.25),
                (0.43, 0.73, 0.12, 0.50),
            ]
            for px_n, py_n, ph_n, lean in palms:
                _draw_palm(
                    grid_ch, grid_col, grid_lum, cols, rows,
                    base_c=int(cols * px_n),
                    base_r=int(rows * py_n),
                    height=max(5, int(rows * ph_n)),
                    lean=lean,
                    t=t,
                )

    return (grid_ch, grid_col, grid_lum)


def render_desert(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live sunlit Arabian Desert into AsciiCanvas (warm golden palette)."""
    t = params.time if params.auto_spin else 1.0
    grid_ch, grid_col, grid_lum = generate_desert_grid(canvas.width, canvas.height, t)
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

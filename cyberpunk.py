"""Neon Rain Cyberpunk Skyline over a wet waterfront in pure 7-bit ASCII.

Provides both:
- `generate_cyberpunk_grid(cols, rows, t)` -> 24-bit RGB pure-ASCII grid (used by the
  high-res Pillow multi-pass bloom wallpaper exporter).
- `render_cyberpunk(canvas, params)` -> live animated terminal scene in ASCII Studio.
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


WATER_RAMP = " .,-~:=+*#"

# Deterministic rain streaks: (x_norm, y_norm, speed, depth 0=far..1=near)
_RAIN: list[tuple[float, float, float, int]] = [
    (
        ((i * 137 + 19) % 1000) / 1000.0,
        ((i * 251 + 7) % 1000) / 1000.0,
        0.38 + ((i * 43) % 100) / 220.0,
        0 if i < 90 else 1,
    )
    for i in range(170)
]

# Flying traffic lanes between midground towers: (y_norm, speed, direction, phase, rgb)
_TRAFFIC: list[tuple[float, float, int, float, RGB]] = [
    (0.46, 0.14, 1, 0.12, (110, 245, 255)),
    (0.48, 0.11, -1, 0.65, (255, 72, 130)),
    (0.55, 0.17, 1, 0.38, (255, 220, 110)),
    (0.57, 0.13, -1, 0.84, (255, 65, 165)),
    (0.63, 0.19, 1, 0.21, (80, 240, 220)),
    (0.65, 0.15, -1, 0.52, (255, 90, 95)),
    (0.52, 0.12, 1, 0.77, (170, 245, 255)),
    (0.60, 0.16, -1, 0.05, (255, 110, 220)),
]

# Neon color palette
NEON_CYAN: RGB = (42, 238, 255)
NEON_MAGENTA: RGB = (255, 58, 196)
NEON_MINT: RGB = (42, 245, 168)
NEON_AMBER: RGB = (255, 188, 66)
NEON_RED: RGB = (255, 58, 86)
NEON_VIOLET: RGB = (168, 92, 255)

_SIGN_PALETTE: list[RGB] = [NEON_CYAN, NEON_MAGENTA, NEON_MINT, NEON_AMBER, NEON_VIOLET]
_SIGN_LABELS: list[str] = ["NEO", "CYB", "SYN", "2099", "ARC", "LUX", "HEX", "ZEN"]


def _hash(a: int, b: int) -> int:
    n = (a * 374761393 + b * 668265263) ^ (a * 1274126177)
    return ((n ^ (n >> 13)) * 1274126177 >> 16) & 0xFFFF


def _draw_building(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    x0: int,
    bw: int,
    top_r: int,
    base_r: int,
    layer: int,
    b_idx: int,
    t: float,
) -> None:
    """Draw a detailed skyscraper with spire, lit windows, neon trim, and vertical billboards."""
    if bw < 3 or top_r >= base_r:
        return

    # Building silhouette colors darken cleanly with depth.
    if layer == 0:
        wall_rgb: RGB = (15, 20, 38)
        edge_rgb: RGB = (28, 38, 66)
        win_scale = 0.52
    elif layer == 1:
        wall_rgb = (12, 16, 30)
        edge_rgb = (36, 52, 82)
        win_scale = 0.85
    else:
        wall_rgb = (8, 11, 22)
        edge_rgb = (44, 68, 96)
        win_scale = 1.0

    # Accent neon color for this building's roof trim & vertical sign.
    accent = _SIGN_PALETTE[(b_idx * 3 + layer) % len(_SIGN_PALETTE)]
    has_neon_roof = (_hash(b_idx, layer + 11) % 3) != 0
    has_spire = (_hash(b_idx, layer + 23) % 2) == 0 and bw >= 6
    has_billboard = layer >= 1 and bw >= 9 and (base_r - top_r) >= 12 and (_hash(b_idx, 91) % 2 == 0)

    # 1. Rooftop spire antenna with blinking red/cyan aviation beacon.
    if has_spire:
        spire_x = x0 + bw // 2
        spire_h = max(2, min(8, (base_r - top_r) // 4))
        for s in range(1, spire_h + 1):
            sr = top_r - s
            if 0 <= sr < rows and 0 <= spire_x < cols:
                idx = sr * cols + spire_x
                if s == spire_h:
                    blink = 0.5 + 0.5 * math.sin(t * 3.4 + b_idx * 1.7)
                    if blink > 0.35:
                        grid_ch[idx] = "*" if blink > 0.72 else "+"
                        grid_col[idx] = NEON_RED if (b_idx % 3 != 0) else NEON_CYAN
                        grid_lum[idx] = 0.95
                    else:
                        grid_ch[idx] = "."
                        grid_col[idx] = (90, 28, 40)
                        grid_lum[idx] = 0.25
                else:
                    grid_ch[idx] = "|"
                    grid_col[idx] = edge_rgb
                    grid_lum[idx] = 0.15

    # 2. Main skyscraper body + lit window grids + glowing rooftop neon trim.
    win_style = _hash(b_idx, 5) % 3  # 0=grid, 1=horizontal bands, 2=tall vertical glass
    x1 = min(cols, x0 + bw)
    cx0 = max(0, x0)

    for r in range(max(0, top_r), min(rows, base_r)):
        lr = r - top_r
        row_off = r * cols
        for x in range(cx0, x1):
            lx = x - x0
            idx = row_off + x

            # Rooftop neon trim bar
            if lr == 0:
                if has_neon_roof and 1 <= lx <= bw - 2:
                    grid_ch[idx] = "="
                    grid_col[idx] = accent if layer >= 1 else _lerp_rgb(edge_rgb, accent, 0.55)
                    grid_lum[idx] = 0.78 if layer >= 1 else 0.38
                else:
                    grid_ch[idx] = "_"
                    grid_col[idx] = edge_rgb
                    grid_lum[idx] = 0.15
                continue

            # Left & right vertical edges (subtle neon rim on one side!)
            if lx == 0 or lx == bw - 1:
                grid_ch[idx] = "|"
                if has_neon_roof and lx == (0 if b_idx % 2 == 0 else bw - 1) and lr < (base_r - top_r) * 0.65:
                    grid_col[idx] = _lerp_rgb(edge_rgb, accent, 0.65 if layer >= 1 else 0.35)
                    grid_lum[idx] = 0.45 if layer >= 1 else 0.20
                else:
                    grid_col[idx] = edge_rgb
                    grid_lum[idx] = 0.12
                continue

            # Lit office windows
            is_win = False
            if win_style == 0:
                is_win = (lr % 2 == 1) and (lx % 2 == 1)
            elif win_style == 1:
                is_win = (lr % 3 == 1) and (lx % 3 != 0)
            else:
                is_win = (lr % 2 == 0) and (lx % 3 == 1)

            if is_win:
                h_val = _hash(b_idx * 97 + lx, lr * 31 + layer)
                lit_chance = 38 if layer == 0 else (46 if layer == 1 else 52)
                if (h_val % 100) < lit_chance:
                    # Pick warm amber, cool cyan, soft white, or occasional neon magenta window.
                    c_roll = h_val % 20
                    if c_roll < 9:
                        w_rgb: RGB = (255, 206, 112)   # Warm gold office light
                    elif c_roll < 15:
                        w_rgb = (105, 232, 255)        # Cool cyan monitor glow
                    elif c_roll < 18:
                        w_rgb = (232, 242, 255)        # Crisp white
                    else:
                        w_rgb = (255, 92, 198)         # Neon magenta accent
                    grid_ch[idx] = "#" if (layer == 2 and h_val % 3 == 0) else ("=" if layer >= 1 else ":")
                    grid_col[idx] = (
                        int(w_rgb[0] * win_scale),
                        int(w_rgb[1] * win_scale),
                        int(w_rgb[2] * win_scale),
                    )
                    grid_lum[idx] = 0.65 * win_scale
                    continue

            # Dark shadowed concrete/glass facade
            grid_ch[idx] = ":" if ((lx + lr) % 4 == 0) else "."
            grid_col[idx] = wall_rgb
            grid_lum[idx] = 0.05

    # 3. Vertical glowing neon billboard mounted on midground/foreground towers!
    if has_billboard:
        label = _SIGN_LABELS[b_idx % len(_SIGN_LABELS)]
        sign_h = len(label) + 2
        sign_r0 = top_r + max(2, (base_r - top_r) // 5)
        sign_x = x0 + (2 if (b_idx % 2 == 0) else max(2, bw - 5))
        sign_col = _SIGN_PALETTE[(b_idx * 5 + 2) % len(_SIGN_PALETTE)]
        pulse = 0.85 + 0.15 * math.sin(t * 4.5 + b_idx * 2.1)
        bright_col: RGB = (
            min(255, int(sign_col[0] * pulse + 35)),
            min(255, int(sign_col[1] * pulse + 35)),
            min(255, int(sign_col[2] * pulse + 35)),
        )

        for sr_i in range(sign_h):
            r = sign_r0 + sr_i
            if r < 0 or r >= min(rows, base_r - 1):
                continue
            for dx in range(3):
                sx = sign_x + dx
                if not (0 <= sx < cols):
                    continue
                idx = r * cols + sx
                if sr_i in (0, sign_h - 1):
                    grid_ch[idx] = "+" if dx in (0, 2) else "-"
                    grid_col[idx] = sign_col
                    grid_lum[idx] = 0.85
                elif dx in (0, 2):
                    grid_ch[idx] = "|"
                    grid_col[idx] = sign_col
                    grid_lum[idx] = 0.85
                else:
                    grid_ch[idx] = label[sr_i - 1]
                    grid_col[idx] = bright_col
                    grid_lum[idx] = 1.0


def generate_cyberpunk_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate a full-resolution 24-bit RGB pure-ASCII Cyberpunk Skyline over wet harbor."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    water_row = int(rows * 0.76)
    water_ramp_max = len(WATER_RAMP) - 1

    # 1. Atmospheric cyberpunk night sky: giant hazy neon moon + sweeping rooftop searchlights.
    moon_cx = cols * 0.76
    moon_cy = rows * 0.20
    moon_r = max(4.0, min(rows * 0.13, cols * 0.065))

    # Sweeping searchlight angles
    beam1_ang = -0.35 + 0.25 * math.sin(t * 0.55)
    beam2_ang = 0.30 + 0.22 * math.cos(t * 0.42 + 1.2)
    b1_x = cols * 0.28
    b2_x = cols * 0.64

    for r in range(water_row):
        row_off = r * cols
        ny = r / max(1, water_row)
        for c in range(cols):
            idx = row_off + c
            # Subtle sweeping cyan/magenta searchlight beams in the rainy mist.
            dy1 = max(1.0, water_row - r)
            dist1 = abs((c - b1_x) - dy1 * beam1_ang) / (1.0 + dy1 * 0.08)
            dist2 = abs((c - b2_x) - dy1 * beam2_ang) / (1.0 + dy1 * 0.08)
            if dist1 < 1.2 and ny > 0.05:
                fade = (1.0 - dist1 / 1.2) * (0.25 + 0.45 * ny)
                grid_ch[idx] = "/" if beam1_ang < 0 else "\\"
                grid_col[idx] = (int(35 * fade + 12), int(155 * fade + 25), int(215 * fade + 35))
                grid_lum[idx] = 0.35 * fade
            elif dist2 < 1.2 and ny > 0.05:
                fade = (1.0 - dist2 / 1.2) * (0.25 + 0.45 * ny)
                grid_ch[idx] = "\\" if beam2_ang > 0 else "/"
                grid_col[idx] = (int(195 * fade + 25), int(45 * fade + 12), int(165 * fade + 30))
                grid_lum[idx] = 0.35 * fade

            # Giant atmospheric synthwave moon with horizontal scanline stripes!
            dx_m = (c - moon_cx) * 0.50
            dy_m = r - moon_cy
            dm = math.hypot(dx_m, dy_m)
            if dm <= moon_r:
                # Subtle retro horizontal slices across lower half of the moon.
                if dy_m > moon_r * 0.15 and (r % 2 == 0):
                    continue
                m_frac = (dy_m + moon_r) / (2.0 * moon_r)
                m_rgb = _lerp_rgb((255, 226, 155), (255, 76, 168), m_frac)
                edge_f = 1.0 - (dm / moon_r) ** 3
                grid_ch[idx] = "@" if edge_f > 0.72 else ("#" if edge_f > 0.42 else ":")
                grid_col[idx] = m_rgb
                grid_lum[idx] = 0.82 * (0.55 + 0.45 * edge_f)
            elif dm <= moon_r * 1.45 and ((c + r) % 3 == 0):
                # Soft moon halo
                h_fade = 1.0 - (dm - moon_r) / (moon_r * 0.45)
                if h_fade > 0.25 and grid_lum[idx] < 0.2:
                    grid_ch[idx] = "."
                    grid_col[idx] = (int(130 * h_fade), int(55 * h_fade), int(125 * h_fade))
                    grid_lum[idx] = 0.22 * h_fade

    # 2. Three depth layers of Megacity Skyscrapers (far -> mid -> foreground framing).
    # Layer 0: Dense far background skyline
    x = 0
    b_idx = 0
    while x < cols:
        bw = max(5, int(cols * (0.032 + (_hash(b_idx, 1) % 35) / 1000.0)))
        u = (x + bw * 0.5) / max(1, cols)
        # Dramatic tall center-left & center-right clusters, slight valley near center.
        cluster = 0.14 * math.exp(-((u - 0.30) / 0.22) ** 2) + 0.16 * math.exp(-((u - 0.68) / 0.24) ** 2)
        h_frac = 0.24 + cluster + (_hash(b_idx, 2) % 100) / 550.0
        top_r = max(4, water_row - int(rows * h_frac))
        _draw_building(grid_ch, grid_col, grid_lum, cols, rows, x, bw, top_r, water_row, 0, b_idx, t)
        x += bw - 1
        b_idx += 1

    # Layer 1: Midground neon skyscrapers with glowing billboards
    x = 2
    b_idx = 100
    while x < cols - 2:
        bw = max(7, int(cols * (0.044 + (_hash(b_idx, 3) % 36) / 1000.0)))
        gap = max(1, int(cols * (0.010 + (_hash(b_idx, 4) % 24) / 1000.0)))
        u = (x + bw * 0.5) / max(1, cols)
        h_frac = 0.18 + 0.14 * math.sin(u * math.pi) + (_hash(b_idx, 5) % 100) / 520.0
        top_r = max(7, water_row - int(rows * h_frac))
        _draw_building(grid_ch, grid_col, grid_lum, cols, rows, x, bw, top_r, water_row, 1, b_idx, t)
        x += bw + gap
        b_idx += 1

    # Layer 2: Tall foreground framing towers on left & right edges + low waterfront structures
    fg_towers = [
        (0.00, 0.085, 0.52, 201),
        (0.08, 0.065, 0.38, 202),
        (0.84, 0.070, 0.42, 203),
        (0.91, 0.095, 0.54, 204),
    ]
    for x_n, w_n, h_n, idx_id in fg_towers:
        bx = int(cols * x_n)
        bw = max(9, int(cols * w_n))
        top_r = max(5, water_row - int(rows * h_n))
        _draw_building(grid_ch, grid_col, grid_lum, cols, rows, bx, bw, top_r, water_row, 2, idx_id, t)

    # 3. Flying hover-traffic light trails weaving between skyscrapers.
    for y_n, spd, direction, phase, rgb in _TRAFFIC:
        r = int(rows * y_n)
        if not (2 <= r < water_row - 2):
            continue
        head_x = int(((phase + t * spd * direction) % 1.0) * cols)
        tail_len = max(4, cols // 28)
        for step in range(tail_len):
            cx = (head_x - step * direction) % cols
            idx = r * cols + cx
            fade = 1.0 - step / tail_len
            if step == 0:
                grid_ch[idx] = ">" if direction > 0 else "<"
                grid_col[idx] = (255, 255, 255)
                grid_lum[idx] = 1.0
            else:
                grid_ch[idx] = "=" if fade > 0.55 else ("-" if fade > 0.25 else ".")
                grid_col[idx] = (int(rgb[0] * fade), int(rgb[1] * fade), int(rgb[2] * fade))
                grid_lum[idx] = 0.85 * fade

    # 4. Neon Harbor / Rain-Slicked Waterfront Reflection!
    for r in range(water_row, rows):
        w_frac = (r - water_row) / max(1, rows - water_row - 1)
        # Mirror row upward into the glowing city skyline!
        mirror_r = water_row - 1 - int((r - water_row) * 1.55)
        ripple = math.sin(r * 1.65 - t * 3.1) * (0.9 + w_frac * 2.6)

        for c in range(cols):
            idx = r * cols + c
            if r == water_row:
                # Glowing waterfront seawall edge
                grid_ch[idx] = "=" if (c % 2 == 0) else "-"
                grid_col[idx] = (46, 92, 118)
                grid_lum[idx] = 0.28
                continue

            src_c = min(cols - 1, max(0, int(c + ripple + math.sin(c * 0.28 + r * 0.9 + t * 2.2))))
            shimmer = 0.55 + 0.45 * math.sin(c * 0.35 - t * 2.8 + r * 1.2)

            if 0 <= mirror_r < water_row:
                s_idx = mirror_r * cols + src_c
                s_lum = grid_lum[s_idx]
                s_rgb = grid_col[s_idx]
                if s_lum > 0.22:
                    ref_lum = s_lum * (0.78 - w_frac * 0.24) * shimmer
                    ch = WATER_RAMP[min(water_ramp_max, max(1, int(ref_lum * water_ramp_max)))]
                    grid_ch[idx] = ch
                    grid_col[idx] = (
                        int(min(255, s_rgb[0] * 0.82)),
                        int(min(255, s_rgb[1] * 0.82)),
                        int(min(255, s_rgb[2] * 0.88 + 10)),
                    )
                    grid_lum[idx] = ref_lum
                    continue

            # Dark rain-rippled harbor water
            pat = (c * 7 + r * 17 + int(t * 4)) & 7
            if pat == 0:
                grid_ch[idx] = "~"
                grid_col[idx] = (20, 32, 54)
            elif pat < 3:
                grid_ch[idx] = "-"
                grid_col[idx] = (14, 22, 40)
            else:
                grid_ch[idx] = "."
                grid_col[idx] = (10, 16, 30)
            grid_lum[idx] = 0.08

    # 5. Diagonal Neon Rain streaks catching city light!
    for rx_n, ry_n, spd, depth in _RAIN:
        y_f = (ry_n + t * spd) % 1.0
        x_f = (rx_n - t * spd * 0.16) % 1.0
        c = int(x_f * cols)
        r = int(y_f * rows)
        if not (0 <= c < cols and 0 <= r < rows):
            continue
        idx = r * cols + c
        # Don't overwrite super-bright billboard text.
        if grid_lum[idx] > 0.82:
            continue
        ch = "/" if depth == 1 else "'"
        # Pick up a subtle cyan or magenta neon glint!
        glint = NEON_CYAN if (c % 2 == 0) else NEON_MAGENTA
        r_col = _lerp_rgb((80, 125, 165), glint, 0.45 if depth == 1 else 0.25)
        grid_ch[idx] = ch
        grid_col[idx] = r_col
        grid_lum[idx] = 0.42 if depth == 1 else 0.22

    return (grid_ch, grid_col, grid_lum)


def render_cyberpunk(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live animated Cyberpunk Skyline into AsciiCanvas."""
    t = params.time if params.auto_spin else 1.2
    grid_ch, grid_col, grid_lum = generate_cyberpunk_grid(canvas.width, canvas.height, t)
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

"""Aurora Borealis over Pine Mountains & Mirror Lake in pure 7-bit ASCII.

Provides both:
- `generate_aurora_grid(cols, rows, t)` -> full 24-bit RGB pure-ASCII grid (used by the
  high-res Pillow wallpaper exporter with multi-pass bloom).
- `render_aurora(canvas, params)` -> live animated terminal scene in ASCII Studio.
"""

from __future__ import annotations

import math

from canvas import AsciiCanvas, RenderParams

RGB = tuple[int, int, int]

# Vertical-stroke pure-ASCII ramp that mimics shimmering aurora curtains.
AURORA_RAMP = " .,:;!il|I#$@"
WATER_RAMP = " .,-~:=+*#"

# Deterministic starfield: (x_norm, y_norm, phase, rgb)
_STARS: list[tuple[float, float, float, RGB]] = [
    (
        ((i * 131 + 17) % 997) / 997.0,
        ((i * 73 + 29) % 521) / 997.0,
        ((i * 19) % 100) / 14.0,
        (240, 248, 255) if i % 5 == 0 else (
            (180, 215, 255) if i % 3 == 0 else (
                (255, 238, 195) if i % 7 == 0 else (150, 170, 205)
            )
        ),
    )
    for i in range(180)
]


def _lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def _lerp_rgb(c1: RGB, c2: RGB, u: float) -> RGB:
    u = 0.0 if u < 0.0 else (1.0 if u > 1.0 else u)
    return (
        int(c1[0] + (c2[0] - c1[0]) * u),
        int(c1[1] + (c2[1] - c1[1]) * u),
        int(c1[2] + (c2[2] - c1[2]) * u),
    )


def _rgb_to_ansi256(r: int, g: int, b: int) -> int:
    """Fast mapping from 24-bit RGB to nearest ANSI 256-color cube index."""
    if r == g == b:
        if r < 8:
            return 16
        if r > 248:
            return 231
        return 232 + int((r - 8) / 247.0 * 23)
    ri = int(round(r / 255.0 * 5))
    gi = int(round(g / 255.0 * 5))
    bi = int(round(b / 255.0 * 5))
    return 16 + 36 * ri + 6 * gi + bi


def _aurora_sample(nx: float, ny: float, t: float) -> tuple[float, RGB]:
    """Evaluate 3 sweeping, undulating aurora curtains at normalized sky coords (nx, ny)."""
    total_lum = 0.0
    acc_r = 0.0
    acc_g = 0.0
    acc_b = 0.0

    # Three sweeping, continuous, tall undulating curtains with rich vertical rays.
    curtains = (
        # (base_y, amp1, freq1, speed1, height, phase, tint_shift)
        (0.49, 0.085, 3.8, 0.50, 0.34, 0.3, 0.0),
        (0.42, 0.070, 5.2, -0.38, 0.30, 2.2, 0.25),
        (0.35, 0.055, 2.9, 0.32, 0.26, 4.4, 0.50),
    )

    for base_y, amp, freq, spd, c_height, phase, tint_shift in curtains:
        # Sweeping graceful diagonal arc across the sky.
        diag = (nx - 0.5) * -0.18
        fold = (
            math.sin(nx * freq + t * spd + phase) * amp
            + math.sin(nx * (freq * 1.8) - t * (spd * 1.2) + phase * 1.6) * (amp * 0.28)
        )
        bottom_y = base_y + diag + fold

        # Curtain rises UPWARD from bottom_y (ny <= bottom_y).
        dist_up = bottom_y - ny
        if dist_up < -0.020 or dist_up > c_height:
            continue

        if dist_up < 0.0:
            vert = max(0.0, 1.0 + dist_up / 0.020) * 0.60
            h_frac = 0.0
        else:
            h_frac = dist_up / c_height
            # Crisp glowing lower ionization ribbon fading smoothly upward into tall plumes.
            vert = math.sin(min(1.0, h_frac * 6.0) * (math.pi * 0.5)) * ((1.0 - h_frac) ** 1.25)

        # Continuous shimmering vertical curtain streaks (never breaks into isolated blobs).
        rays = (
            0.66
            + 0.20 * math.sin(nx * 58.0 + fold * 10.0 + t * 1.1 + phase)
            + 0.14 * math.sin(nx * 116.0 - t * 1.5 + phase * 2.1)
        )
        edge = math.sin(max(0.0, min(1.0, nx)) * math.pi) ** 0.35
        lum = vert * rays * edge * (1.08 - tint_shift * 0.22)

        if lum <= 0.02:
            continue

        # Vivid Aurora Borealis vertical color gradient:
        # Bright emerald-mint bottom -> electric cyan/teal -> rich violet/magenta upper plume
        c_pos = min(1.0, h_frac * 1.25 + tint_shift * 0.22)
        if c_pos < 0.28:
            col = _lerp_rgb((105, 255, 175), (20, 238, 178), c_pos / 0.28)
        elif c_pos < 0.56:
            col = _lerp_rgb((20, 238, 178), (68, 152, 250), (c_pos - 0.28) / 0.28)
        else:
            col = _lerp_rgb((68, 152, 250), (208, 86, 255), (c_pos - 0.56) / 0.44)

        acc_r += col[0] * lum
        acc_g += col[1] * lum
        acc_b += col[2] * lum
        total_lum += lum

    if total_lum <= 0.01:
        return (0.0, (0, 0, 0))

    scale = min(1.0, total_lum) / total_lum
    # Boost core whiteness at intense hotspots.
    clamped = min(1.0, total_lum)
    white_boost = max(0.0, (clamped - 0.72) / 0.28) * 85.0
    rgb = (
        min(255, int(acc_r * scale + white_boost)),
        min(255, int(acc_g * scale + white_boost)),
        min(255, int(acc_b * scale + white_boost)),
    )
    return (clamped, rgb)


def _mountain_height(nx: float, layer: int) -> float:
    """Return normalized ridge Y (smaller = higher peak) for mountain layer 0 (far) or 1 (mid)."""
    if layer == 0:
        # Dramatic jagged alpine range peaking on left-center and right-center, valley in middle.
        p1 = math.exp(-((nx - 0.23) / 0.16) ** 2) * 0.21
        p2 = math.exp(-((nx - 0.76) / 0.18) ** 2) * 0.23
        p3 = math.exp(-((nx - 0.52) / 0.11) ** 2) * 0.11
        jagged = (
            abs(math.sin(nx * 19.0 + 0.5)) * 0.028
            + abs(math.cos(nx * 37.0 - 0.9)) * 0.014
        )
        return 0.68 - p1 - p2 - p3 - jagged
    # Midground closer ridge framing left & right shores.
    p1 = math.exp(-((nx - 0.12) / 0.15) ** 2) * 0.16
    p2 = math.exp(-((nx - 0.87) / 0.16) ** 2) * 0.17
    p3 = math.exp(-((nx - 0.36) / 0.10) ** 2) * 0.07
    jagged = abs(math.sin(nx * 25.0 + 1.4)) * 0.022
    return 0.73 - p1 - p2 - p3 - jagged


def _draw_pine_silhouette(
    grid_ch: list[str],
    grid_col: list[RGB],
    cols: int,
    rows: int,
    base_col: int,
    base_row: int,
    tree_h: int,
    aurora_tint: RGB,
    depth_dark: float,
) -> None:
    """Stamp a crisp jagged pine silhouette into the 2D ASCII grid with subtle aurora rim-light."""
    if tree_h < 3:
        return
    top_r = base_row - tree_h
    tiers = 5 if tree_h >= 12 else 4
    base_rgb = (
        int(10 + 14 * depth_dark),
        int(24 + 26 * depth_dark),
        int(28 + 24 * depth_dark),
    )
    rim_rgb = _lerp_rgb(base_rgb, aurora_tint, 0.42)

    for i in range(tree_h):
        r = top_r + i
        if r < 0 or r >= rows:
            continue
        frac = i / max(1, tree_h - 1)
        tier_f = (frac * tiers) % 1.0
        half_w = max(0, int((0.12 + 0.88 * frac) * (0.64 + 0.36 * tier_f) * tree_h * 0.46))
        for dx in range(-half_w, half_w + 1):
            c = base_col + dx
            if c < 0 or c >= cols:
                continue
            idx = r * cols + c
            is_edge = abs(dx) == half_w
            if i == 0:
                grid_ch[idx] = "^"
                grid_col[idx] = rim_rgb
            elif is_edge:
                grid_ch[idx] = "/" if dx < 0 else "\\"
                grid_col[idx] = rim_rgb
            else:
                pat = (i * 7 + dx * 13) & 7
                grid_ch[idx] = "^" if pat == 0 else ("#" if pat < 5 else "|")
                grid_col[idx] = base_rgb


def generate_aurora_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate a full-resolution 24-bit RGB pure-ASCII Aurora over Pine Mountains & Lake."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    shore_row = int(rows * 0.74)
    aurora_ramp_max = len(AURORA_RAMP) - 1
    water_ramp_max = len(WATER_RAMP) - 1

    # 1. Twinkling arctic starfield in upper sky.
    for sx_n, sy_n, phase, s_rgb in _STARS:
        c = int(sx_n * cols)
        r = int(sy_n * rows)
        if 0 <= c < cols and 0 <= r < shore_row:
            tw = 0.5 + 0.5 * math.sin(t * 1.8 + phase)
            if tw < 0.25:
                continue
            idx = r * cols + c
            grid_ch[idx] = "*" if tw > 0.88 else ("+" if tw > 0.62 else ".")
            bright = 0.45 + 0.55 * tw
            grid_col[idx] = (int(s_rgb[0] * bright), int(s_rgb[1] * bright), int(s_rgb[2] * bright))
            grid_lum[idx] = 0.4 * bright

    # 2. Sweeping Aurora Borealis curtains above the mountains.
    # Cache per-column average aurora color so mountain ridges & pines catch real rim-light!
    col_aurora_rgb: list[RGB] = [(40, 210, 155)] * cols
    for c in range(cols):
        nx = c / max(1, cols - 1)
        best_l = 0.0
        best_rgb: RGB = (40, 210, 155)
        for r in range(shore_row):
            ny = r / max(1, rows - 1)
            lum, rgb = _aurora_sample(nx, ny, t)
            if lum > best_l:
                best_l = lum
                best_rgb = rgb
            if lum > 0.055:
                idx = r * cols + c
                ch = AURORA_RAMP[min(aurora_ramp_max, max(1, int(lum * aurora_ramp_max)))]
                grid_ch[idx] = ch
                grid_col[idx] = rgb
                grid_lum[idx] = lum
        col_aurora_rgb[c] = best_rgb

    # 3. Layered Alpine Mountains (far peaks + midground ridges with aurora rim-light).
    for layer in (0, 1):
        for c in range(cols):
            nx = c / max(1, cols - 1)
            ridge_y = _mountain_height(nx, layer)
            ridge_r = max(2, int(ridge_y * rows))
            aurora_rim = col_aurora_rgb[c]
            for r in range(ridge_r, shore_row):
                d_top = r - ridge_r
                idx = r * cols + c
                if d_top == 0:
                    grid_ch[idx] = "^"
                    base = (72, 118, 148) if layer == 0 else (48, 86, 114)
                    grid_col[idx] = _lerp_rgb(base, aurora_rim, 0.45)
                    grid_lum[idx] = 0.35
                elif d_top <= 2:
                    # Snow-dusted upper slopes catching emerald-teal sky glow.
                    grid_ch[idx] = "/" if ((c + r) % 2 == 0) else "\\"
                    base = (48, 76, 108) if layer == 0 else (32, 54, 82)
                    grid_col[idx] = _lerp_rgb(base, aurora_rim, 0.26)
                    grid_lum[idx] = 0.22
                else:
                    # Deep shadowed alpine rock faces.
                    pat = (c * 11 + r * 23) & 7
                    grid_ch[idx] = ":" if pat < 3 else ("." if pat < 6 else ";")
                    if layer == 0:
                        grid_col[idx] = (24, 38, 62) if d_top < 7 else (16, 26, 46)
                    else:
                        grid_col[idx] = (18, 30, 50) if d_top < 6 else (12, 20, 36)
                    grid_lum[idx] = 0.12

    # 4. Dense Pine Forest Shoreline framing the alpine lake.
    num_pines = max(26, cols // 4)
    for i in range(num_pines):
        u = i / max(1, num_pines - 1)
        # Taller framing pines toward left & right edges, lower valley dip near center lake.
        edge_boost = abs(u - 0.5) * 2.0
        jitter = ((i * 53 + 11) % 100) / 100.0
        base_c = int(u * (cols - 1))
        # Leave a slight natural clearing right at center shoreline so mountain reflection shines.
        height_frac = 0.055 + 0.145 * (edge_boost ** 1.35) + jitter * 0.045
        tree_h = max(3, int(rows * height_frac))
        base_r = shore_row + int(edge_boost * 2)
        _draw_pine_silhouette(
            grid_ch, grid_col, cols, rows,
            base_col=base_c, base_row=base_r, tree_h=tree_h,
            aurora_tint=col_aurora_rgb[min(cols - 1, max(0, base_c))],
            depth_dark=0.3 + 0.5 * jitter,
        )

    # 5. Still Alpine Mirror Lake (vivid rippled upside-down reflection of the glowing aurora!).
    for r in range(shore_row, rows):
        water_frac = (r - shore_row) / max(1, rows - shore_row - 1)
        # Map lake row back into the glowing aurora sky band (y in 0.50 -> 0.14).
        ref_sky_y = 0.52 - water_frac * 0.38
        ripple_wave = math.sin(r * 1.45 - t * 2.6) * (0.008 + water_frac * 0.018)

        for c in range(cols):
            idx = r * cols + c
            if r == shore_row:
                grid_ch[idx] = "~" if (c % 2 == 0) else "-"
                grid_col[idx] = (40, 82, 92)
                grid_lum[idx] = 0.22
                continue

            nx = c / max(1, cols - 1)
            rippled_nx = max(0.0, min(1.0, nx + ripple_wave + math.sin(c * 0.22 + r * 0.8 + t * 1.8) * 0.006))
            shimmer = 0.58 + 0.42 * math.sin(c * 0.32 - t * 2.4 + r * 1.15)
            a_lum, a_rgb = _aurora_sample(rippled_nx, ref_sky_y, t)

            if a_lum > 0.08:
                ref_lum = a_lum * (0.72 - water_frac * 0.20) * shimmer
                ch = WATER_RAMP[min(water_ramp_max, max(1, int(ref_lum * water_ramp_max)))]
                grid_ch[idx] = ch
                grid_col[idx] = (
                    int(a_rgb[0] * 0.68),
                    int(a_rgb[1] * 0.78),
                    int(min(255, a_rgb[2] * 0.84 + 12)),
                )
                grid_lum[idx] = ref_lum
                continue

            w_pat = (c * 7 + r * 19 + int(t * 3)) & 7
            if w_pat == 0:
                grid_ch[idx] = "~"
                grid_col[idx] = (22, 40, 62)
            elif w_pat < 3:
                grid_ch[idx] = "-"
                grid_col[idx] = (15, 26, 46)
            else:
                grid_ch[idx] = "."
                grid_col[idx] = (10, 18, 34)
            grid_lum[idx] = 0.08

    return (grid_ch, grid_col, grid_lum)


def render_aurora(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live animated Aurora over Pine Mountains & Lake into AsciiCanvas."""
    t = params.time if params.auto_spin else 1.5
    grid_ch, grid_col, grid_lum = generate_aurora_grid(canvas.width, canvas.height, t)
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

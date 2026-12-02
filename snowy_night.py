"""Widescreen 16:9 pure-ASCII snowy Christmas night wallpaper scene.

Cohesive, colorful, densely shaded pure-ASCII scene with:
- Deep midnight-blue gradient sky, glowing moon halo, twinkling stars & shooting star
- Distant snow-capped alpine peaks
- Towering, lush snow-laden pine trees with smooth sub-column wind sway
- Huge decorated Christmas pine tree with warm yellow/gold twinkling lights & star
- Big 3D rustic log cabin with snow roof, icicles, porch fairy lights, glowing golden
  windows, stone chimney, and curling smoke
- Draped catenary string of warm fairy lights between the streetlamp and cabin
- 3D snowfield with winding path and rich warm golden-amber light pools
- Multi-depth falling snowflakes catching warm light near windows and lanterns
"""

from __future__ import annotations

import math

from canvas import AsciiCanvas, RenderParams


# Deterministic stars across the upper sky: (x_norm, y_norm, phase, brightness)
_STARS = [
    (
        ((i * 131 + 17) % 997) / 997.0,
        ((i * 73 + 29) % 419) / 997.0,
        (i * 19) % 100 / 14.0,
        ((i * 47) % 100) / 100.0,
    )
    for i in range(90)
]

# Multi-depth falling snowflakes: (x_norm, y_norm, depth_layer 0=far..2=near, speed, phase)
_SNOWFLAKES = [
    (
        ((i * 97 + 13) % 1000) / 1000.0,
        ((i * 193 + 7) % 1000) / 1000.0,
        0 if i < 50 else (1 if i < 105 else 2),
        0.045 + ((i * 31) % 100) / 1800.0,
        ((i * 71) % 628) / 100.0,
    )
    for i in range(145)
]

_MOON_ART = [
    "    _..._    ",
    "  .' .-'``   ",
    " /  /        ",
    "|  |         ",
    "|  |         ",
    " \\  \\        ",
    "  '. '-._    ",
    "    `\"\"\"`    ",
]


def _draw_swaying_pine(
    canvas: AsciiCanvas,
    base_x: int,
    base_y: int,
    tree_h: int,
    depth: float,
    t: float,
    sway_phase: float,
    decorated: bool = False,
    warm_side: int = 0,
    sway_amp: float = 1.0,
) -> None:
    """Draw a lush, densely shaded pine tree whose upper boughs glide smoothly in the breeze."""
    if tree_h < 4:
        return

    inv_z = 1.0 / depth

    # Depth-based foreground + background colors so needles knit together cleanly!
    if depth <= 3.5:
        c_bright, c_mid, c_dark, bg_leaf = 40, 34, 28, 22
        c_snow, bg_snow = 255, 24
        c_trunk, bg_trunk = 130, 52
    elif depth <= 6.5:
        c_bright, c_mid, c_dark, bg_leaf = 34, 29, 23, 22
        c_snow, bg_snow = 195, 23
        c_trunk, bg_trunk = 94, 52
    else:
        c_bright, c_mid, c_dark, bg_leaf = 29, 23, 18, 17
        c_snow, bg_snow = 153, 18
        c_trunk, bg_trunk = 58, 17

    trunk_h = max(2, tree_h // 6)
    foliage_h = max(3, tree_h - trunk_h)
    trunk_w = max(2, tree_h // 8)

    # Planted trunk (anchored in the snow).
    for ty in range(trunk_h):
        y = base_y - ty
        for dx in range(-trunk_w // 2, trunk_w // 2 + 1):
            ch = "|" if abs(dx) == trunk_w // 2 else "#"
            canvas.plot_z(base_x + dx, y, inv_z - 0.001, ch, 0.4, c_trunk, bg_trunk)

    top_y = base_y - tree_h
    tiers = 6 if tree_h >= 18 else (5 if tree_h >= 13 else 4)

    tip_wind = math.sin(t * 1.45 + sway_phase) + 0.30 * math.sin(t * 2.7 + sway_phase * 1.6)
    tip_sway_f = tip_wind * sway_amp * max(0.9, tree_h * 0.075)

    for row in range(foliage_h):
        y = top_y + row
        frac_from_top = row / max(1, foliage_h - 1)
        height_factor = 1.0 - frac_from_top

        # Traveling breeze wave ripples smoothly up the pine boughs.
        local_wind = (
            math.sin(t * 1.45 + sway_phase - frac_from_top * 2.1)
            + 0.30 * math.sin(t * 2.7 + sway_phase * 1.6 - frac_from_top * 3.4)
        )
        sway_f = local_wind * sway_amp * (height_factor ** 1.45) * max(0.9, tree_h * 0.075)
        sway_i = math.floor(sway_f)
        sub = sway_f - sway_i

        tier_frac = (frac_from_top * tiers) % 1.0
        envelope = 0.10 + 0.90 * frac_from_top
        bough_flare = 0.64 + 0.36 * tier_frac
        half_w = max(0, int(envelope * bough_flare * tree_h * 0.60))
        cx = base_x + sway_i

        # Sub-column anti-aliased fringe on leading & trailing edges.
        if row > 0 and half_w >= 1:
            if sub > 0.22:
                lead_ch = "." if sub < 0.48 else ("," if sub < 0.75 else "\\")
                lead_col = 229 if warm_side > 0 else c_snow
                canvas.plot_z(cx + half_w + 1, y, inv_z - 0.0002, lead_ch, 0.5, lead_col, -1)
            if sub < 0.78:
                trail_s = 1.0 - sub
                trail_ch = "." if trail_s < 0.48 else ("'" if trail_s < 0.75 else "/")
                trail_col = 229 if warm_side < 0 else c_snow
                canvas.plot_z(cx - half_w - 1, y, inv_z - 0.0002, trail_ch, 0.5, trail_col, -1)

        for dx in range(-half_w, half_w + 1):
            x = cx + dx
            is_edge = abs(dx) == half_w
            near_edge = abs(dx) >= half_w - 2
            bg = bg_leaf

            if row == 0:
                ch = "/" if sub < 0.33 else ("^" if sub < 0.67 else "\\")
                col, bg = c_snow, bg_snow
            elif is_edge:
                if dx < 0:
                    ch = "/" if sub < 0.55 else "("
                elif dx > 0:
                    ch = "\\" if sub > 0.45 else ")"
                else:
                    ch = "^"
                if warm_side != 0 and ((dx > 0 and warm_side > 0) or (dx < 0 and warm_side < 0)):
                    col, bg = 229, 58
                else:
                    col, bg = c_snow, bg_snow
            elif tier_frac > 0.78 and (dx + row) % 2 == 0:
                ch = "~" if (dx % 3 == 0) else "*"
                col, bg = c_snow, bg_snow
            else:
                shimmer = math.sin(t * 2.2 + row * 0.7 + dx * 0.5 - sway_f * 1.4)
                h_pat = (row * 7 + dx * 13) & 7
                if h_pat == 0:
                    ch = "^" if shimmer > 0.0 else "~"
                elif h_pat in (1, 2):
                    ch = "/" if dx < 0 else "\\"
                elif h_pat == 3:
                    ch = "%" if depth < 6.5 else ";"
                else:
                    ch = "#" if (depth < 6.5 and shimmer > -0.35) else ("=" if depth < 6.5 else ":")

                if warm_side != 0 and near_edge and ((dx > 0 and warm_side > 0) or (dx < 0 and warm_side < 0)):
                    col, bg = 222, 58
                elif dx < 0:
                    col = c_dark if h_pat < 4 else c_mid
                else:
                    col = c_bright if h_pat < 4 else c_mid

            # Lush warm-yellow twinkling fairy lights + glowing garlands on the hero Christmas tree!
            if decorated and row >= 2 and not is_edge:
                garland = (row + dx // 2) % 3 == 0 and (dx + row * 3) % 3 == 0
                if garland:
                    tw = 0.5 + 0.5 * math.sin(t * 2.6 + row * 1.5 + dx * 0.8)
                    is_ruby = (row * 5 + dx) % 9 == 0
                    is_cyan = (row * 3 + dx) % 13 == 0
                    if tw > 0.78:
                        ch = "*"
                        col = 203 if is_ruby else (123 if is_cyan else 229)
                        bg = 88 if is_ruby else (30 if is_cyan else 136)
                    elif tw > 0.48:
                        ch = "o"
                        col = 196 if is_ruby else (87 if is_cyan else 220)
                        bg = 52 if is_ruby else (23 if is_cyan else 94)
                    elif tw > 0.22:
                        ch = "+"
                        col = 131 if is_ruby else 178
                        bg = 58
                    else:
                        ch, col, bg = ".", 136, bg_leaf

            canvas.plot_z(x, y, inv_z, ch, 0.75, col, bg)

    # Radiant golden star atop the Christmas tree with warm halo!
    if decorated:
        sx = base_x + int(round(tip_sway_f))
        sy = top_y - 1
        pulse = 0.5 + 0.5 * math.sin(t * 3.4)
        canvas.plot_z(sx, sy, inv_z + 0.02, "*" if pulse > 0.2 else "+", 1.0, 231 if pulse > 0.6 else 228, 178 if pulse > 0.5 else 136)
        if pulse > 0.20:
            ray_ch = "-" if pulse > 0.50 else "."
            canvas.plot_z(sx - 1, sy, inv_z + 0.015, ray_ch, 0.8, 229, 94 if pulse > 0.55 else 58)
            canvas.plot_z(sx + 1, sy, inv_z + 0.015, ray_ch, 0.8, 229, 94 if pulse > 0.55 else 58)
            canvas.plot_z(sx, sy - 1, inv_z + 0.015, "|" if pulse > 0.50 else ":", 0.8, 229, 94 if pulse > 0.55 else 58)
            if pulse > 0.65:
                canvas.plot_z(sx - 2, sy, inv_z + 0.012, ".", 0.5, 222, 17)
                canvas.plot_z(sx + 2, sy, inv_z + 0.012, ".", 0.5, 222, 17)


def _draw_big_cabin(
    canvas: AsciiCanvas,
    center_x: int,
    base_y: int,
    w: int,
    h: int,
    t: float,
) -> tuple[int, int]:
    """Draw a big, cozy 3D log cabin with rich timber shading, snow roof, and glowing windows."""
    inv_z = 1.0 / 3.8
    front_w = max(24, int(w * 0.24))
    side_w = max(8, int(w * 0.08))
    wall_h = max(8, int(h * 0.25))
    roof_h = max(6, int(h * 0.20))

    left_x = center_x - front_w // 2
    front_right = left_x + front_w
    side_right = front_right + side_w
    eave_y = base_y - wall_h

    flicker = 0.5 + 0.5 * math.sin(t * 5.2) * math.cos(t * 2.1)
    win_fg = 231 if flicker > 0.55 else 229
    win_bg_hi = 220 if flicker > 0.45 else 214
    win_bg_mid = 178 if flicker > 0.35 else 172
    win_frame = 94

    door_w = max(4, front_w // 6)
    door_h = max(4, int(wall_h * 0.72))
    door_x0 = left_x + front_w // 2 - door_w // 2

    win_w = max(5, (front_w - door_w - 8) // 2)
    win_h = max(3, int(wall_h * 0.54))
    win_y0 = eave_y + max(1, (wall_h - win_h) // 2)
    lwin_x0 = left_x + 3
    rwin_x0 = front_right - 3 - win_w

    # 1. Front log wall (dense warm cedar background + bright glowing golden windows).
    for row in range(wall_h):
        y = eave_y + row
        for x in range(left_x, front_right):
            lx = x - left_x
            if lx in (0, front_w - 1):
                canvas.plot_z(x, y, inv_z, "|", 0.5, 130, 52)
            elif door_x0 <= x < door_x0 + door_w and row >= wall_h - door_h:
                d_row = row - (wall_h - door_h)
                dlx = x - door_x0
                if dlx in (0, door_w - 1) or d_row == 0:
                    canvas.plot_z(x, y, inv_z + 0.001, "|" if dlx in (0, door_w - 1) else "_", 0.5, 137, 52)
                elif d_row == 1 and 1 <= dlx < door_w - 1:
                    canvas.plot_z(x, y, inv_z + 0.002, "#", 0.95, win_fg, win_bg_mid)
                elif d_row == door_h // 2 and dlx == door_w - 2:
                    canvas.plot_z(x, y, inv_z + 0.002, "o", 0.9, 226, 52)
                else:
                    canvas.plot_z(x, y, inv_z + 0.001, "#" if d_row % 2 == 0 else "|", 0.4, 94, 52)
            elif win_y0 <= y < win_y0 + win_h and (
                (lwin_x0 <= x < lwin_x0 + win_w) or (rwin_x0 <= x < rwin_x0 + win_w)
            ):
                wx0 = lwin_x0 if x < door_x0 else rwin_x0
                wlx = x - wx0
                wly = y - win_y0
                is_border = wlx in (0, win_w - 1) or wly in (0, win_h - 1)
                is_cross = (wlx == win_w // 2) or (wly == win_h // 2)
                if is_border:
                    ch = "+" if (wlx in (0, win_w - 1) and wly in (0, win_h - 1)) else ("|" if wlx in (0, win_w - 1) else "-")
                    canvas.plot_z(x, y, inv_z + 0.003, ch, 0.7, win_frame, 136)
                elif is_cross:
                    canvas.plot_z(x, y, inv_z + 0.003, "+", 0.7, win_frame, win_bg_mid)
                else:
                    ch = "#" if ((wlx + wly) % 2 == 0 and flicker > 0.45) else "="
                    bg_c = win_bg_hi if (wlx + wly) % 2 == 0 else win_bg_mid
                    canvas.plot_z(x, y, inv_z + 0.003, ch, 1.0, win_fg, bg_c)
            else:
                ch = "=" if row % 2 == 0 else "-"
                col = 130 if row % 2 == 0 else 94
                canvas.plot_z(x, y, inv_z, ch, 0.45, col, 52)

    # Cozy porch lantern beside the door.
    pl_x = door_x0 + door_w + 1
    pl_y = eave_y + max(2, wall_h - door_h)
    canvas.plot_z(pl_x, pl_y, inv_z + 0.004, "*", 1.0, 231, 220 if flicker > 0.4 else 178)

    # 2. Shaded 3D receding right side wall with warm glowing side window.
    for dx in range(side_w):
        x = front_right + dx
        lift = dx // 3
        for row in range(wall_h):
            y = eave_y + row - lift
            if dx == side_w - 1:
                canvas.plot_z(x, y, inv_z - 0.002, "|", 0.35, 94, 52)
            elif (wall_h // 3 <= row < wall_h // 3 + max(2, win_h - 1)) and (2 <= dx <= side_w - 3):
                ch = "+" if dx == side_w // 2 else "="
                col = win_frame if dx == side_w // 2 else win_fg
                canvas.plot_z(x, y, inv_z - 0.001, ch, 0.9, col, win_bg_mid)
            else:
                canvas.plot_z(x, y, inv_z - 0.002, ":" if row % 2 == 0 else ".", 0.3, 94, 52)

    # 3. Steep snow-draped A-frame gable roof + loft window + fairy lights + 3D side roof slope.
    loft_y = eave_y - max(2, roof_h // 3)
    for r in range(roof_h):
        y = eave_y - r
        inset = int((r / max(1, roof_h - 1)) * (front_w * 0.47))
        rx0 = left_x - 2 + inset
        rx1 = front_right + 2 - inset
        for x in range(rx0, rx1):
            if x == rx0:
                canvas.plot_z(x, y, inv_z + 0.003, "/", 0.95, 255, 24)
            elif x == rx1 - 1:
                canvas.plot_z(x, y, inv_z + 0.003, "\\", 0.95, 255, 24)
            elif r == 0:
                if (x - left_x) % 3 == 0:
                    tw = 0.5 + 0.5 * math.sin(t * 3.4 + x * 0.9)
                    ch = "*" if tw > 0.65 else "o"
                    col = 231 if tw > 0.7 else 226
                    bg = 178 if tw > 0.6 else 94
                    canvas.plot_z(x, y, inv_z + 0.005, ch, 1.0, col, bg)
                else:
                    canvas.plot_z(x, y, inv_z + 0.004, "_", 0.85, 255, 24)
            elif r <= 2 and abs(x - center_x) <= 2 and y == loft_y:
                ch = "+" if x == center_x else "="
                col = win_frame if x == center_x else win_fg
                canvas.plot_z(x, y, inv_z + 0.004, ch, 1.0, col, win_bg_hi)
            else:
                if r >= roof_h - 2 or abs(x - rx0) <= 2 or abs(x - (rx1 - 1)) <= 2:
                    ch = "~" if r == roof_h - 1 else ("*" if (x + r) % 3 == 0 else ".")
                    col = 255 if r >= roof_h - 2 else 195
                    canvas.plot_z(x, y, inv_z + 0.002, ch, 0.85, col, 24)
                else:
                    ch = "=" if r % 2 == 0 else "-"
                    col = 130 if r % 2 == 0 else 94
                    canvas.plot_z(x, y, inv_z + 0.002, ch, 0.7, col, 52)

        slope_end = min(side_right + 2, rx1 + side_w - (r // 2))
        for x in range(rx1, slope_end):
            sy = y - (x - rx1) // 3
            ch = "\\" if x == slope_end - 1 else ("~" if r == roof_h - 1 else ("." if (x + r) % 2 == 0 else "*"))
            col = 255 if r >= roof_h - 2 else (195 if r > 0 else 153)
            canvas.plot_z(x, sy, inv_z + 0.001, ch, 0.8, col, 24 if r > 0 else 18)

    # Icicles along the front eave.
    for x in range(left_x - 1, front_right + 1, 5):
        canvas.plot_z(x, eave_y + 1, inv_z + 0.004, "'", 0.7, 195, 52)

    # 4. Tall stone chimney + curling smoke puffs.
    chim_x = front_right - max(3, front_w // 5)
    chim_top = eave_y - roof_h - 1
    for cy_off in range(3):
        canvas.plot_z(chim_x, chim_top + cy_off, inv_z + 0.004, "[", 0.5, 248, 236)
        canvas.plot_z(chim_x + 1, chim_top + cy_off, inv_z + 0.004, "#", 0.5, 244, 236)
        canvas.plot_z(chim_x + 2, chim_top + cy_off, inv_z + 0.004, "]", 0.5, 240, 236)

    for puff in range(9):
        age = (t * 0.55 + puff * 0.22) % 1.98
        py = int(chim_top - 1 - age * 4.5)
        px = int(chim_x + 1 + math.sin(t * 1.1 + puff * 1.2) * (0.9 + age * 1.3) + age * 1.6)
        if age < 0.45:
            ch, col = "(", 252
        elif age < 0.95:
            ch, col = "~", 247
        elif age < 1.45:
            ch, col = ")", 242
        else:
            ch, col = ".", 239
        canvas.plot_z(px, py, inv_z - 0.005, ch, 0.4, col, 17)

    return (left_x - 1, eave_y)


def _draw_lantern(canvas: AsciiCanvas, sx: int, base_y: int, post_h: int, depth: float, t: float) -> tuple[int, int]:
    """Draw a vintage snowy lamp post with a warm golden glowing lantern."""
    inv_z = 1.0 / depth
    post_h = max(4, post_h)
    for row in range(post_h):
        canvas.plot_z(sx, base_y - row, inv_z, "|", 0.4, 244, 235)
    canvas.plot_z(sx - 1, base_y, inv_z, "_", 0.4, 244, 235)
    canvas.plot_z(sx + 1, base_y, inv_z, "_", 0.4, 244, 235)
    top_y = base_y - post_h
    pulse = 0.5 + 0.5 * math.sin(t * 3.8 + sx)
    canvas.plot_z(sx, top_y - 1, inv_z + 0.004, "^", 0.8, 255, 24)
    canvas.plot_z(sx, top_y, inv_z + 0.006, "O" if pulse > 0.35 else "*", 1.0, 231, 220 if pulse > 0.45 else 178)
    canvas.plot_z(sx - 1, top_y, inv_z + 0.005, "(", 0.9, 228, 136 if pulse > 0.4 else 94)
    canvas.plot_z(sx + 1, top_y, inv_z + 0.005, ")", 0.9, 228, 136 if pulse > 0.4 else 94)
    if pulse > 0.20:
        canvas.plot_z(sx - 2, top_y, inv_z + 0.002, ".", 0.6, 222, 58)
        canvas.plot_z(sx + 2, top_y, inv_z + 0.002, ".", 0.6, 222, 58)
        canvas.plot_z(sx, top_y + 1, inv_z + 0.003, ":", 0.7, 226, 94)
    return (sx, top_y)


def _draw_fairy_string(
    canvas: AsciiCanvas,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    sag: float,
    inv_z: float,
    t: float,
) -> None:
    """Draw a warm glowing catenary string of Christmas fairy lights between two points."""
    steps = max(8, abs(x1 - x0))
    for i in range(1, steps):
        u = i / steps
        x = int(round(x0 + (x1 - x0) * u))
        # Parabolic catenary droop with subtle breeze sway.
        breeze = math.sin(t * 1.6 + u * 3.0) * 0.25
        y = int(round(y0 + (y1 - y0) * u + math.sin(u * math.pi) * sag + breeze))
        if i % 3 == 0:
            tw = 0.5 + 0.5 * math.sin(t * 3.2 + i * 1.1)
            ch = "*" if tw > 0.68 else ("o" if tw > 0.32 else "+")
            fg = 231 if tw > 0.72 else (226 if tw > 0.35 else 178)
            bg = 136 if tw > 0.65 else 58
            canvas.plot_z(x, y, inv_z, ch, 0.95, fg, bg)
        else:
            canvas.plot_z(x, y, inv_z - 0.001, "~" if i % 2 == 0 else "-", 0.4, 179, -1)


def render_snowy_night(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render a colorful, densely shaded 16:9 pure-ASCII snowy Christmas night wallpaper."""
    w, h = canvas.width, canvas.height
    t = params.time if params.auto_spin else 0.4
    horizon_y = int(h * 0.48)

    moon_x = max(3, int(w * 0.12))
    moon_y = max(1, int(h * 0.05))
    moon_cx = moon_x + 5
    moon_cy = moon_y + 3

    # 1. Deep midnight-blue gradient sky + soft moonlit halo.
    for y in range(horizon_y):
        sky_frac = y / max(1, horizon_y)
        base_bg = 17 if sky_frac < 0.68 else 18
        for x in range(w):
            # Subtle warm-silver glow around the crescent moon.
            md = math.hypot((x - moon_cx) * 0.55, y - moon_cy)
            if md < 5.5:
                bg = 24
            elif md < 9.5:
                bg = 18
            else:
                bg = base_bg
            canvas.plot_z(x, y, 0.0, " ", 0.1, 17, bg)

    # Twinkling stars across the midnight sky.
    for sx_n, sy_n, phase, bright in _STARS:
        sx = int(sx_n * w)
        sy = int(sy_n * h)
        if sy >= horizon_y:
            continue
        tw = 0.5 + 0.5 * math.sin(t * 2.1 + phase)
        bg = 17 if sy < horizon_y * 0.68 else 18
        if tw > 0.85 and bright > 0.45:
            ch, col = "*", 231
        elif tw > 0.56:
            ch, col = "+", 195
        else:
            ch, col = ".", 110
        canvas.plot_z(sx, sy, 0.001, ch, 0.5 + 0.5 * tw, col, bg)

    # Large glowing crescent moon in upper-left sky.
    for r, line in enumerate(_MOON_ART):
        for c, ch in enumerate(line):
            if ch != " ":
                canvas.plot_z(moon_x + c, moon_y + r, 0.002, ch, 1.0, 230 if r < 5 else 222, 24)

    # Occasional quiet shooting star every ~14 seconds.
    shoot_cycle = t % 14.0
    if shoot_cycle < 0.70:
        p = shoot_cycle / 0.70
        ssx = int(w * (0.40 + p * 0.28))
        ssy = int(h * (0.06 + p * 0.12))
        canvas.plot_z(ssx, ssy, 0.003, "*", 1.0, 231, 17)
        canvas.plot_z(ssx - 1, ssy, 0.003, "-", 0.7, 195, 17)
        canvas.plot_z(ssx - 2, ssy - 1, 0.003, ".", 0.4, 153, 17)

    # 2. Distant snow-capped alpine mountains with twilight shading.
    for x in range(w):
        wx = x * 0.065
        ridge = (
            math.sin(wx) * 3.0
            + math.sin(wx * 2.2 + 1.1) * 2.0
            + math.cos(wx * 0.45 - 0.7) * 1.6
        )
        peak_h = max(2, int(ridge + h * 0.17))
        peak_y = max(2, horizon_y - peak_h)
        for y in range(peak_y, horizon_y):
            d_top = y - peak_y
            if d_top == 0:
                ch, col, bg = "^", 255, 24
            elif d_top <= 2:
                ch = "/" if ((x + y) % 2 == 0) else "\\"
                col, bg = (195, 24) if d_top == 1 else (153, 24)
            else:
                ch = ":" if ((x + y * 3) % 5 == 0) else "."
                col, bg = (103, 18) if d_top < 6 else (60, 17)
            canvas.plot_z(x, y, 0.015, ch, 0.45, col, bg)

    # Hero anchor coordinates (bigger trees & prominent cozy cabin!).
    cabin_x = int(w * 0.69)
    cabin_base_y = int(h * 0.75)
    hero_tree_x = int(w * 0.27)
    hero_tree_y = int(h * 0.83)
    hero_tree_h = max(16, int(h * 0.66))
    lantern_x = int(w * 0.46)
    lantern_y = int(h * 0.81)
    lantern_h = max(6, int(h * 0.22))

    # Rich warm golden light pools spilling onto the snowfield.
    flicker = 0.08 * math.sin(t * 5.0)
    light_pools = [
        (cabin_x, cabin_base_y + 1, w * 0.21, h * 0.20, 1.30 + flicker),
        (hero_tree_x, hero_tree_y + 1, w * 0.17, h * 0.17, 1.15 + 0.08 * math.sin(t * 3.2)),
        (lantern_x, lantern_y + 1, w * 0.13, h * 0.15, 1.20 + 0.06 * math.sin(t * 4.2)),
    ]

    # 3. Cohesive 3D snowfield with winding footpath & warm golden-amber light pools!
    for y in range(horizon_y, h):
        depth_frac = (y - horizon_y) / max(1, h - horizon_y - 1)
        path_cx = w * (0.45 + 0.19 * (1.0 - depth_frac)) + math.sin(depth_frac * 3.2) * (w * 0.04)
        path_half = 1.6 + depth_frac * (w * 0.055)

        for x in range(w):
            on_path = abs(x - path_cx) < path_half

            warmth = 0.0
            for lx, ly, rx, ry, strength in light_pools:
                dx_n = (x - lx) / max(1.0, rx)
                dy_n = (y - ly) / max(1.0, ry)
                d_sq = dx_n * dx_n + dy_n * dy_n
                if d_sq < 1.0:
                    falloff = 1.0 - math.sqrt(d_sq)
                    warmth += (falloff * falloff) * strength

            pat = ((x * 17 + y * 31) & 31)
            if warmth > 0.65:
                ch = "*" if pat < 3 else ("+" if on_path else ":")
                col, bg = (231, 136) if warmth > 0.95 else (228, 94)
            elif warmth > 0.30:
                ch = ":" if on_path else ("+" if pat < 6 else ".")
                col, bg = 221, 58
            elif warmth > 0.14:
                ch = "." if pat < 22 else ","
                col, bg = 179, 236
            elif on_path:
                ch = "-" if pat % 6 == 0 else "."
                col, bg = (153, 236) if depth_frac > 0.45 else (103, 235)
            else:
                if depth_frac > 0.58:
                    ch = "*" if pat == 0 else ("," if pat < 12 else ".")
                    col, bg = (255 if pat == 0 else 195), 237
                elif depth_frac > 0.24:
                    ch = "." if pat < 22 else ","
                    col, bg = (189 if pat > 22 else 146), 236
                else:
                    ch, col, bg = ".", 103, 235

            canvas.plot_z(x, y, 0.03 + depth_frac * 0.05, ch, 0.5, col, bg)

    # 4. Distant misty pine ridge (larger & fuller!).
    bg_pines = [
        (0.05, 0.58, 0.30, 8.5, 0.2),
        (0.14, 0.57, 0.28, 9.0, 1.1),
        (0.22, 0.56, 0.26, 9.5, 2.0),
        (0.39, 0.57, 0.29, 8.8, 0.7),
        (0.47, 0.56, 0.25, 9.5, 2.6),
        (0.55, 0.57, 0.27, 9.0, 1.5),
        (0.85, 0.58, 0.30, 8.5, 0.4),
        (0.94, 0.59, 0.32, 8.2, 1.9),
    ]
    for xn, yn, hn, depth, ph in bg_pines:
        _draw_swaying_pine(
            canvas, int(w * xn), int(h * yn), max(7, int(h * hn)),
            depth=depth, t=t, sway_phase=ph, sway_amp=0.55,
        )

    # 5. Tall midground snow-laden pines framing the clearing.
    mid_pines = [
        (0.11, 0.74, 0.48, 5.0, 0.5, 1),
        (0.40, 0.70, 0.40, 5.6, 1.8, -1),
        (0.90, 0.75, 0.50, 4.8, 2.4, -1),
    ]
    for xn, yn, hn, depth, ph, wside in mid_pines:
        _draw_swaying_pine(
            canvas, int(w * xn), int(h * yn), max(10, int(h * hn)),
            depth=depth, t=t, sway_phase=ph, warm_side=wside, sway_amp=0.95,
        )

    # 6. Big Rustic 3D Log Cabin.
    eave_lx, eave_ly = _draw_big_cabin(canvas, cabin_x, cabin_base_y, w, h, t)

    # 7. Towering Decorated Christmas Pine Tree!
    _draw_swaying_pine(
        canvas, hero_tree_x, hero_tree_y, hero_tree_h,
        depth=3.1, t=t, sway_phase=0.9, decorated=True, warm_side=1, sway_amp=0.85,
    )

    # 8. Vintage glowing path lantern + draped warm fairy-light string to the cabin eave!
    lamp_x, lamp_y = _draw_lantern(canvas, lantern_x, lantern_y, lantern_h, depth=3.0, t=t)
    _draw_fairy_string(canvas, lamp_x + 2, lamp_y, eave_lx, eave_ly, sag=max(1.5, h * 0.06), inv_z=0.35, t=t)

    # 9. Massive foreground framing pines on left & right edges.
    _draw_swaying_pine(
        canvas, int(w * 0.03), int(h * 0.98), max(16, int(h * 0.78)),
        depth=2.1, t=t, sway_phase=0.0, warm_side=1, sway_amp=1.20,
    )
    _draw_swaying_pine(
        canvas, int(w * 0.97), int(h * 0.97), max(16, int(h * 0.76)),
        depth=2.1, t=t, sway_phase=1.6, warm_side=-1, sway_amp=1.20,
    )

    # 10. Multi-depth falling snowflakes drifting in the winter breeze & catching golden light.
    for xn, yn, layer, spd, phase in _SNOWFLAKES:
        speed_mul = 0.55 if layer == 0 else (1.0 if layer == 1 else 1.55)
        y_f = (yn + t * spd * speed_mul) % 1.0
        drift = math.sin(t * 0.85 + phase) * (0.012 + layer * 0.008) + t * 0.012 * speed_mul
        x_f = (xn + drift) % 1.0
        sx = int(x_f * w)
        sy = int(y_f * h)
        if not (0 <= sx < w and 0 <= sy < h):
            continue

        warm_flake = False
        for lx, ly, rx, ry, _ in light_pools:
            dx_n = (sx - lx) / max(1.0, rx * 1.15)
            dy_n = (sy - (ly - h * 0.14)) / max(1.0, ry * 1.6)
            if dx_n * dx_n + dy_n * dy_n < 1.0:
                warm_flake = True
                break

        # Preserve existing background cell tint so snowflakes float seamlessly over sky/trees/snow!
        cur_bg = canvas.bg_colors[sy * w + sx]
        if layer == 2:
            ch = "*"
            col = 229 if warm_flake else 231
            z_inv = 0.95
        elif layer == 1:
            ch = "+" if (int(phase * 10) % 2 == 0) else ","
            col = 222 if warm_flake else 195
            z_inv = 0.24
        else:
            ch = "."
            col = 186 if warm_flake else 153
            z_inv = 0.09

        canvas.plot_z(sx, sy, z_inv, ch, 0.9, col, cur_bg)

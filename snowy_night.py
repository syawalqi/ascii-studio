"""Widescreen 16:9 pure-ASCII snowy Christmas night wallpaper scene.

Rock-steady camera with 3D depth layers:
- Starry midnight sky, large crescent moon, and occasional shooting star
- Distant snow-capped alpine peaks
- Towering snow-laden pine forest with gentle wind sway (roots stay planted)
- Large decorated Christmas pine tree with warm yellow twinkling lights & star
- Big, detailed 3D rustic log cabin with snow roof, icicles, porch fairy lights,
  big glowing yellow windows, stone chimney, and curling smoke
- 3D perspective snowfield with winding path and warm golden light pools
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
    for i in range(85)
]

# Multi-depth falling snowflakes: (x_norm, y_norm, depth_layer 0=far..2=near, speed, phase)
_SNOWFLAKES = [
    (
        ((i * 97 + 13) % 1000) / 1000.0,
        ((i * 193 + 7) % 1000) / 1000.0,
        0 if i < 45 else (1 if i < 95 else 2),
        0.045 + ((i * 31) % 100) / 1800.0,
        ((i * 71) % 628) / 100.0,
    )
    for i in range(130)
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
    warm_side: int = 0,  # -1 = warm light on left, +1 = warm light on right, 0 = none
    sway_amp: float = 1.0,
) -> None:
    """Draw a lush layered pine tree whose upper boughs sway gently while the trunk stays fixed."""
    if tree_h < 4:
        return

    inv_z = 1.0 / depth

    # Depth-based color palette (closer = rich evergreen & crisp snow; far = misty twilight blue).
    if depth <= 3.5:
        c_bright, c_mid, c_dark = 34, 28, 22
        c_snow, c_trunk = 255, 94
    elif depth <= 6.5:
        c_bright, c_mid, c_dark = 29, 23, 22
        c_snow, c_trunk = 195, 58
    else:
        c_bright, c_mid, c_dark = 23, 23, 17
        c_snow, c_trunk = 153, 236

    trunk_h = max(1, tree_h // 6)
    foliage_h = max(3, tree_h - trunk_h)
    trunk_w = max(1, tree_h // 9)

    # Planted trunk (does not sway).
    for ty in range(trunk_h):
        y = base_y - ty
        for dx in range(-trunk_w // 2, trunk_w // 2 + 1):
            ch = "|" if dx == 0 else "#"
            canvas.plot_z(base_x + dx, y, inv_z - 0.001, ch, 0.4, c_trunk)

    top_y = base_y - tree_h
    tiers = 5 if tree_h >= 14 else (4 if tree_h >= 9 else 3)

    # Tip sway for the star (matches row 0's traveling wind wave).
    tip_wind = math.sin(t * 1.45 + sway_phase) + 0.30 * math.sin(t * 2.7 + sway_phase * 1.6)
    tip_sway_f = tip_wind * sway_amp * max(0.9, tree_h * 0.085)

    for row in range(foliage_h):
        y = top_y + row
        frac_from_top = row / max(1, foliage_h - 1)
        height_factor = 1.0 - frac_from_top  # 1.0 at tip, 0.0 at base of foliage

        # Traveling breeze wave ripples smoothly up the pine boughs (no rigid-block snapping).
        local_wind = (
            math.sin(t * 1.45 + sway_phase - frac_from_top * 2.1)
            + 0.30 * math.sin(t * 2.7 + sway_phase * 1.6 - frac_from_top * 3.4)
        )
        sway_f = local_wind * sway_amp * (height_factor ** 1.45) * max(0.9, tree_h * 0.085)
        sway_i = math.floor(sway_f)
        sub = sway_f - sway_i  # Fractional [0..1) sub-column offset for smooth edge anti-aliasing

        tier_frac = (frac_from_top * tiers) % 1.0
        envelope = 0.12 + 0.88 * frac_from_top
        bough_flare = 0.66 + 0.34 * tier_frac
        half_w = max(0, int(envelope * bough_flare * tree_h * 0.54))
        cx = base_x + sway_i

        # Sub-column anti-aliased fringe on the leading (right) & trailing (left) edges
        # so the tree glides smoothly between character columns instead of snapping by 1 cell.
        if row > 0 and half_w >= 1:
            if sub > 0.22:
                lead_ch = "." if sub < 0.48 else ("," if sub < 0.75 else "\\")
                lead_col = 229 if warm_side > 0 else c_snow
                canvas.plot_z(cx + half_w + 1, y, inv_z - 0.0002, lead_ch, 0.45 + sub * 0.4, lead_col)
            if sub < 0.78:
                trail_strength = 1.0 - sub
                trail_ch = "." if trail_strength < 0.48 else ("'" if trail_strength < 0.75 else "/")
                trail_col = 229 if warm_side < 0 else c_snow
                canvas.plot_z(cx - half_w - 1, y, inv_z - 0.0002, trail_ch, 0.45 + trail_strength * 0.4, trail_col)

        for dx in range(-half_w, half_w + 1):
            x = cx + dx
            is_edge = abs(dx) == half_w
            near_edge = abs(dx) >= half_w - 1

            if row == 0:
                ch = "/" if sub < 0.33 else ("^" if sub < 0.67 else "\\")
                col = c_snow
            elif is_edge:
                if dx < 0:
                    ch = "/" if sub < 0.55 else "("
                elif dx > 0:
                    ch = "\\" if sub > 0.45 else ")"
                else:
                    ch = "^"
                if warm_side != 0 and ((dx > 0 and warm_side > 0) or (dx < 0 and warm_side < 0)):
                    col = 229
                else:
                    col = c_snow
            elif tier_frac > 0.80 and (dx + row) % 2 == 0:
                ch = "_" if (dx % 3 == 0) else "."
                col = c_snow
            else:
                # Subtle wind-shimmer in interior needles so branches visibly breathe.
                shimmer = math.sin(t * 2.2 + row * 0.7 + dx * 0.5 - sway_f * 1.4)
                h_pat = (row * 7 + dx * 13) & 7
                if h_pat == 0:
                    ch = "^" if shimmer > 0.0 else "~"
                elif h_pat in (1, 2):
                    ch = "/" if dx < 0 else "\\"
                elif h_pat == 3:
                    ch = ":" if shimmer < 0.25 else ";"
                else:
                    ch = "#" if (depth < 6.5 and shimmer > -0.35) else ("=" if depth < 6.5 else ";")

                if warm_side != 0 and near_edge and ((dx > 0 and warm_side > 0) or (dx < 0 and warm_side < 0)):
                    col = 222
                elif dx < 0:
                    col = c_dark if h_pat < 4 else c_mid
                else:
                    col = c_bright if h_pat < 4 else c_mid

            # Smooth 4-stage breathing warm-yellow fairy lights on the Christmas tree.
            if decorated and row >= 2 and not is_edge:
                garland = (row + dx // 2) % 4 == 0 and (dx + row * 3) % 3 == 0
                if garland:
                    tw = 0.5 + 0.5 * math.sin(t * 2.6 + row * 1.5 + dx * 0.8)
                    is_ruby = (row * 5 + dx) % 11 == 0
                    if tw > 0.82:
                        ch, col = "*", (203 if is_ruby else 228)
                    elif tw > 0.52:
                        ch, col = "o", (167 if is_ruby else 220)
                    elif tw > 0.25:
                        ch, col = "+", (131 if is_ruby else 178)
                    else:
                        ch, col = ".", 136

            canvas.plot_z(x, y, inv_z, ch, 0.75, col)

    # Radiant golden star on top of the Christmas tree (glides smoothly with the tip!).
    if decorated:
        sx = base_x + int(round(tip_sway_f))
        sy = top_y - 1
        pulse = 0.5 + 0.5 * math.sin(t * 3.4)
        canvas.plot_z(sx, sy, inv_z + 0.02, "*" if pulse > 0.2 else "+", 1.0, 228 if pulse > 0.5 else 220)
        if pulse > 0.25:
            ray_ch = "-" if pulse > 0.55 else "."
            canvas.plot_z(sx - 1, sy, inv_z + 0.015, ray_ch, 0.8, 229 if pulse > 0.55 else 222)
            canvas.plot_z(sx + 1, sy, inv_z + 0.015, ray_ch, 0.8, 229 if pulse > 0.55 else 222)
            canvas.plot_z(sx, sy - 1, inv_z + 0.015, "|" if pulse > 0.55 else ":", 0.8, 229)
            if pulse > 0.72:
                canvas.plot_z(sx - 2, sy, inv_z + 0.012, ".", 0.5, 222)
                canvas.plot_z(sx + 2, sy, inv_z + 0.012, ".", 0.5, 222)


def _draw_big_cabin(
    canvas: AsciiCanvas,
    center_x: int,
    base_y: int,
    w: int,
    h: int,
    t: float,
) -> tuple[int, int]:
    """Draw a large, detailed 3D rustic log cabin with snow roof, porch lights, and chimney smoke.

    Returns (cabin_light_x, cabin_light_y) for ground glow alignment.
    """
    inv_z = 1.0 / 3.8
    front_w = max(24, int(w * 0.24))
    side_w = max(8, int(w * 0.08))
    wall_h = max(8, int(h * 0.24))
    roof_h = max(6, int(h * 0.20))

    left_x = center_x - front_w // 2
    front_right = left_x + front_w
    side_right = front_right + side_w
    eave_y = base_y - wall_h

    # Warm fireplace flicker inside.
    flicker = 0.5 + 0.5 * math.sin(t * 5.2) * math.cos(t * 2.1)
    win_bright = 228 if flicker > 0.45 else 221
    win_mid = 220 if flicker > 0.35 else 214
    win_frame = 178

    # 1. Front log wall with large multi-pane glowing windows & cozy door.
    door_w = max(4, front_w // 6)
    door_h = max(4, int(wall_h * 0.72))
    door_x0 = left_x + front_w // 2 - door_w // 2

    # Two big ground-floor glowing windows flanking the door.
    win_w = max(5, (front_w - door_w - 8) // 2)
    win_h = max(3, int(wall_h * 0.52))
    win_y0 = eave_y + max(1, (wall_h - win_h) // 2)
    lwin_x0 = left_x + 3
    rwin_x0 = front_right - 3 - win_w

    for row in range(wall_h):
        y = eave_y + row
        for x in range(left_x, front_right):
            lx = x - left_x
            if lx in (0, front_w - 1):
                canvas.plot_z(x, y, inv_z, "|", 0.5, 94)
            elif door_x0 <= x < door_x0 + door_w and row >= wall_h - door_h:
                d_row = row - (wall_h - door_h)
                dlx = x - door_x0
                if dlx in (0, door_w - 1) or d_row == 0:
                    canvas.plot_z(x, y, inv_z + 0.001, "|" if dlx in (0, door_w - 1) else "_", 0.5, 130)
                elif d_row == 1 and 1 <= dlx < door_w - 1:
                    # Small warm frosted glass pane in the upper door
                    canvas.plot_z(x, y, inv_z + 0.002, "=", 0.9, win_mid)
                elif d_row == door_h // 2 and dlx == door_w - 2:
                    canvas.plot_z(x, y, inv_z + 0.002, "o", 0.8, 220)  # Brass doorknob
                else:
                    canvas.plot_z(x, y, inv_z + 0.001, "#" if d_row % 2 == 0 else "|", 0.4, 58)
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
                    canvas.plot_z(x, y, inv_z + 0.003, ch, 0.7, win_frame)
                elif is_cross:
                    canvas.plot_z(x, y, inv_z + 0.003, "+", 0.7, win_frame)
                else:
                    ch = "#" if ((wlx + wly) % 2 == 0 and flicker > 0.45) else "="
                    col = win_bright if (wlx + wly) % 2 == 0 else win_mid
                    canvas.plot_z(x, y, inv_z + 0.003, ch, 1.0, col)
            else:
                # Rustic horizontal timber logs with subtle bevel shading.
                ch = "=" if row % 2 == 0 else "-"
                col = 94 if row % 2 == 0 else 58
                canvas.plot_z(x, y, inv_z, ch, 0.45, col)

    # Cozy porch lantern right beside the door.
    pl_x = door_x0 + door_w + 1
    pl_y = eave_y + max(2, wall_h - door_h)
    canvas.plot_z(pl_x, pl_y, inv_z + 0.004, "*", 1.0, 228 if flicker > 0.4 else 220)

    # 2. Shaded 3D receding right side wall (for genuine 3D cabin volume).
    for dx in range(side_w):
        x = front_right + dx
        lift = dx // 3
        for row in range(wall_h):
            y = eave_y + row - lift
            if dx == side_w - 1:
                canvas.plot_z(x, y, inv_z - 0.002, "|", 0.35, 58)
            elif (wall_h // 3 <= row < wall_h // 3 + max(2, win_h - 1)) and (2 <= dx <= side_w - 3):
                # Glowing side window
                ch = "+" if dx == side_w // 2 else "="
                col = win_frame if dx == side_w // 2 else win_mid
                canvas.plot_z(x, y, inv_z - 0.001, ch, 0.85, col)
            else:
                canvas.plot_z(x, y, inv_z - 0.002, ":" if row % 2 == 0 else ".", 0.3, 58)

    # 3. Steep snow-draped A-frame gable roof + loft attic window + 3D side roof slope.
    loft_y = eave_y - max(2, roof_h // 3)
    for r in range(roof_h):
        y = eave_y - r
        inset = int((r / max(1, roof_h - 1)) * (front_w * 0.47))
        rx0 = left_x - 2 + inset
        rx1 = front_right + 2 - inset
        for x in range(rx0, rx1):
            if x == rx0:
                canvas.plot_z(x, y, inv_z + 0.003, "/", 0.95, 255)
            elif x == rx1 - 1:
                canvas.plot_z(x, y, inv_z + 0.003, "\\", 0.95, 255)
            elif r == 0:
                # Snow-covered overhang eave with warm twinkling Christmas fairy lights!
                if (x - left_x) % 3 == 0:
                    tw = math.sin(t * 3.6 + x * 0.9)
                    ch = "o" if tw > 0.2 else "*"
                    col = 228 if tw > 0.5 else (220 if tw > -0.2 else 178)
                    canvas.plot_z(x, y, inv_z + 0.005, ch, 1.0, col)
                else:
                    canvas.plot_z(x, y, inv_z + 0.004, "_", 0.85, 255)
            elif r <= 2 and abs(x - center_x) <= 2 and y == loft_y:
                # Warm glowing attic loft window in the gable!
                ch = "+" if x == center_x else "="
                col = win_frame if x == center_x else win_bright
                canvas.plot_z(x, y, inv_z + 0.004, ch, 1.0, col)
            else:
                # Thick snow-covered gable planks / snow cap.
                if r >= roof_h - 2 or abs(x - rx0) <= 2 or abs(x - (rx1 - 1)) <= 2:
                    ch = "~" if r == roof_h - 1 else ("*" if (x + r) % 3 == 0 else ".")
                    col = 255 if r >= roof_h - 2 else 195
                else:
                    ch = "=" if r % 2 == 0 else "-"
                    col = 94 if r % 2 == 0 else 58
                canvas.plot_z(x, y, inv_z + 0.002, ch, 0.7, col)

        # 3D side roof slope blanketed in snow.
        slope_end = min(side_right + 2, rx1 + side_w - (r // 2))
        for x in range(rx1, slope_end):
            sy = y - (x - rx1) // 3
            ch = "\\" if x == slope_end - 1 else ("~" if r == roof_h - 1 else ("." if (x + r) % 2 == 0 else "*"))
            col = 255 if r >= roof_h - 2 else (195 if r > 0 else 153)
            canvas.plot_z(x, sy, inv_z + 0.001, ch, 0.8, col)

    # Subtle icicles hanging below the front eave.
    for x in range(left_x - 1, front_right + 1, 5):
        canvas.plot_z(x, eave_y + 1, inv_z + 0.004, "'", 0.7, 195)

    # 4. Tall stone chimney + lazy curling smoke drifting into the winter sky!
    chim_x = front_right - max(3, front_w // 5)
    chim_top = eave_y - roof_h - 1
    for cy_off in range(3):
        canvas.plot_z(chim_x, chim_top + cy_off, inv_z + 0.004, "[", 0.5, 244)
        canvas.plot_z(chim_x + 1, chim_top + cy_off, inv_z + 0.004, "#", 0.5, 240)
        canvas.plot_z(chim_x + 2, chim_top + cy_off, inv_z + 0.004, "]", 0.5, 238)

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
            ch, col = ".", 238
        canvas.plot_z(px, py, inv_z - 0.005, ch, 0.4, col)

    return (center_x, base_y)


def _draw_lantern(canvas: AsciiCanvas, sx: int, base_y: int, post_h: int, depth: float, t: float) -> None:
    """Draw a vintage snowy streetlamp with a warm glowing yellow lantern."""
    inv_z = 1.0 / depth
    post_h = max(4, post_h)
    for row in range(post_h):
        canvas.plot_z(sx, base_y - row, inv_z, "|", 0.4, 240)
    canvas.plot_z(sx - 1, base_y, inv_z, "_", 0.4, 240)
    canvas.plot_z(sx + 1, base_y, inv_z, "_", 0.4, 240)
    top_y = base_y - post_h
    pulse = 0.5 + 0.5 * math.sin(t * 4.2 + sx)
    canvas.plot_z(sx, top_y - 1, inv_z + 0.004, "^", 0.8, 255)
    canvas.plot_z(sx, top_y, inv_z + 0.005, "O" if pulse > 0.35 else "*", 1.0, 228 if pulse > 0.5 else 220)
    canvas.plot_z(sx - 1, top_y, inv_z + 0.004, "(", 0.85, 221)
    canvas.plot_z(sx + 1, top_y, inv_z + 0.004, ")", 0.85, 221)
    if pulse > 0.25:
        canvas.plot_z(sx - 2, top_y, inv_z + 0.002, ".", 0.5, 179)
        canvas.plot_z(sx + 2, top_y, inv_z + 0.002, ".", 0.5, 179)
        canvas.plot_z(sx, top_y + 1, inv_z + 0.003, ":", 0.6, 221)


def render_snowy_night(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render a full-screen 16:9 snowy Christmas night wallpaper with swaying pines & warm lights."""
    w, h = canvas.width, canvas.height
    t = params.time if params.auto_spin else 0.4
    horizon_y = int(h * 0.48)

    # 1. Midnight sky: twinkling stars, large crescent moon (upper-left), occasional shooting star.
    for sx_n, sy_n, phase, bright in _STARS:
        sx = int(sx_n * w)
        sy = int(sy_n * h)
        if sy >= horizon_y:
            continue
        tw = 0.5 + 0.5 * math.sin(t * 2.1 + phase)
        if tw > 0.86 and bright > 0.45:
            ch, col = "*", 231
        elif tw > 0.58:
            ch, col = "+", 189
        else:
            ch, col = ".", 103
        canvas.plot_z(sx, sy, 0.001, ch, 0.4 + 0.5 * tw, col)

    # Large glowing crescent moon in upper-left sky (balances cabin on the right).
    moon_x = max(3, int(w * 0.13))
    moon_y = max(1, int(h * 0.06))
    for r, line in enumerate(_MOON_ART):
        for c, ch in enumerate(line):
            if ch != " ":
                canvas.plot_z(moon_x + c, moon_y + r, 0.002, ch, 0.95, 229 if r < 5 else 222)

    # Occasional quiet shooting star every ~14 seconds.
    shoot_cycle = t % 14.0
    if shoot_cycle < 0.70:
        p = shoot_cycle / 0.70
        ssx = int(w * (0.42 + p * 0.28))
        ssy = int(h * (0.06 + p * 0.12))
        canvas.plot_z(ssx, ssy, 0.003, "*", 1.0, 231)
        canvas.plot_z(ssx - 1, ssy, 0.003, "-", 0.7, 195)
        canvas.plot_z(ssx - 2, ssy - 1, 0.003, ".", 0.4, 153)

    # 2. Distant snow-capped alpine mountains along the horizon.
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
                ch, col = "^", 252
            elif d_top <= 2:
                ch = "/" if ((x + y) % 2 == 0) else "\\"
                col = 189 if d_top == 1 else 153
            else:
                ch = ":" if ((x + y * 3) % 5 == 0) else "."
                col = 60 if d_top < 6 else 24
            canvas.plot_z(x, y, 0.015, ch, 0.45, col)

    # Key hero anchor coordinates (scaled proportionally to fill any widescreen terminal!).
    cabin_x = int(w * 0.68)
    cabin_base_y = int(h * 0.74)
    hero_tree_x = int(w * 0.29)
    hero_tree_y = int(h * 0.79)
    hero_tree_h = max(12, int(h * 0.54))
    lantern_x = int(w * 0.47)
    lantern_y = int(h * 0.80)
    lantern_h = max(5, int(h * 0.20))

    # Screen-space warm light pools on the snowfield: (lx, ly, rad_x, rad_y, strength)
    flicker = 0.08 * math.sin(t * 5.0)
    light_pools = [
        (cabin_x, cabin_base_y + 1, w * 0.18, h * 0.17, 1.15 + flicker),
        (hero_tree_x, hero_tree_y + 1, w * 0.14, h * 0.14, 0.95 + 0.08 * math.sin(t * 3.2)),
        (lantern_x, lantern_y + 1, w * 0.11, h * 0.12, 1.05 + 0.06 * math.sin(t * 4.2)),
    ]

    # 3. 3D perspective snowfield with winding footpath & warm golden light pools!
    for y in range(horizon_y, h):
        depth_frac = (y - horizon_y) / max(1, h - horizon_y - 1)  # 0 at horizon, 1 at bottom
        # Winding snow path from foreground bottom-center toward cabin door.
        path_cx = w * (0.46 + 0.18 * (1.0 - depth_frac)) + math.sin(depth_frac * 3.2) * (w * 0.04)
        path_half = 1.5 + depth_frac * (w * 0.055)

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
            if warmth > 0.45:
                ch = "*" if pat < 2 else ("+" if on_path else ":")
                col = 228 if warmth > 0.78 else 221
            elif warmth > 0.18:
                ch = ":" if on_path else ("." if pat < 22 else ",")
                col = 179 if warmth > 0.30 else 137
            elif on_path:
                ch = "-" if pat % 6 == 0 else "."
                col = 146 if depth_frac > 0.45 else 103
            else:
                if depth_frac > 0.60:
                    ch = "*" if pat == 0 else ("," if pat < 10 else ".")
                    col = 255 if pat == 0 else 189
                elif depth_frac > 0.25:
                    ch = "." if pat < 24 else ","
                    col = 153 if pat > 23 else 103
                else:
                    ch = "."
                    col = 60

            canvas.plot_z(x, y, 0.03 + depth_frac * 0.05, ch, 0.5, col)

    # 4. Distant misty background pine ridge (subtle sway).
    bg_pines = [
        (0.05, 0.56, 0.24, 8.5, 0.2),
        (0.14, 0.55, 0.22, 9.0, 1.1),
        (0.22, 0.54, 0.20, 9.5, 2.0),
        (0.39, 0.55, 0.23, 8.8, 0.7),
        (0.47, 0.54, 0.19, 9.5, 2.6),
        (0.55, 0.55, 0.21, 9.0, 1.5),
        (0.84, 0.56, 0.24, 8.5, 0.4),
        (0.93, 0.57, 0.25, 8.2, 1.9),
    ]
    for xn, yn, hn, depth, ph in bg_pines:
        _draw_swaying_pine(
            canvas, int(w * xn), int(h * yn), max(5, int(h * hn)),
            depth=depth, t=t, sway_phase=ph, sway_amp=0.55,
        )

    # 5. Midground snow-laden pines framing the clearing.
    mid_pines = [
        (0.11, 0.70, 0.36, 5.2, 0.5, 1),
        (0.41, 0.67, 0.30, 5.8, 1.8, -1),
        (0.89, 0.71, 0.38, 5.0, 2.4, -1),
    ]
    for xn, yn, hn, depth, ph, wside in mid_pines:
        _draw_swaying_pine(
            canvas, int(w * xn), int(h * yn), max(8, int(h * hn)),
            depth=depth, t=t, sway_phase=ph, warm_side=wside, sway_amp=0.95,
        )

    # 6. Big Rustic 3D Log Cabin (right-of-center focal point!).
    _draw_big_cabin(canvas, cabin_x, cabin_base_y, w, h, t)

    # 7. Towering Decorated Christmas Pine Tree (left-of-center hero!).
    _draw_swaying_pine(
        canvas, hero_tree_x, hero_tree_y, hero_tree_h,
        depth=3.2, t=t, sway_phase=0.9, decorated=True, warm_side=1, sway_amp=0.85,
    )

    # 8. Vintage glowing path lantern.
    _draw_lantern(canvas, lantern_x, lantern_y, lantern_h, depth=3.0, t=t)

    # 9. Tall foreground framing pines on far left & right edges (strong depth & gentle wind sway).
    _draw_swaying_pine(
        canvas, int(w * 0.03), int(h * 0.95), max(12, int(h * 0.64)),
        depth=2.2, t=t, sway_phase=0.0, warm_side=1, sway_amp=1.25,
    )
    _draw_swaying_pine(
        canvas, int(w * 0.97), int(h * 0.94), max(12, int(h * 0.62)),
        depth=2.2, t=t, sway_phase=1.6, warm_side=-1, sway_amp=1.25,
    )

    # 10. Multi-depth falling snowflakes drifting in the winter breeze.
    for xn, yn, layer, spd, phase in _SNOWFLAKES:
        speed_mul = 0.55 if layer == 0 else (1.0 if layer == 1 else 1.55)
        y_f = (yn + t * spd * speed_mul) % 1.0
        drift = math.sin(t * 0.85 + phase) * (0.012 + layer * 0.008) + t * 0.012 * speed_mul
        x_f = (xn + drift) % 1.0
        sx = int(x_f * w)
        sy = int(y_f * h)

        # Check if flake floats through warm yellow glow near cabin, tree, or lantern!
        warm_flake = False
        for lx, ly, rx, ry, _ in light_pools:
            dx_n = (sx - lx) / max(1.0, rx * 1.15)
            dy_n = (sy - (ly - h * 0.14)) / max(1.0, ry * 1.6)
            if dx_n * dx_n + dy_n * dy_n < 1.0:
                warm_flake = True
                break

        if layer == 2:
            ch = "*"
            col = 229 if warm_flake else 231
            z_inv = 0.95  # Foreground snow floats in front of everything!
        elif layer == 1:
            ch = "+" if (int(phase * 10) % 2 == 0) else ","
            col = 222 if warm_flake else 195
            z_inv = 0.24  # Midground snow drifts between foreground & background trees!
        else:
            ch = "."
            col = 186 if warm_flake else 153
            z_inv = 0.09  # Far snow drifts behind the midground pines!

        canvas.plot_z(sx, sy, z_inv, ch, 0.9, col)

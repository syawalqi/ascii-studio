"""3D parallax snowy Christmas night pure-ASCII scene with warm yellow lights."""

from __future__ import annotations

import math

from canvas import AsciiCanvas, RenderParams


# Precomputed deterministic stars: (x_norm, y_norm, phase, brightness)
_STARS = [
    (
        ((i * 131 + 17) % 997) / 997.0,
        ((i * 73 + 29) % 421) / 997.0,  # Upper ~42% of sky
        (i * 19) % 100 / 15.0,
        ((i * 47) % 100) / 100.0,
    )
    for i in range(68)
]

# Precomputed 3D pine forest: (wx, wz, height_scale, has_lights)
_FOREST: list[tuple[float, float, float, bool]] = [
    # Far horizon pines
    (-11.5, 13.5, 1.05, False),
    (-8.8, 12.8, 1.25, False),
    (-6.0, 14.0, 1.10, False),
    (-3.2, 13.2, 1.20, False),
    (0.2, 14.5, 1.00, False),
    (4.5, 13.4, 1.25, False),
    (7.6, 12.5, 1.15, False),
    (10.8, 13.8, 1.10, False),
    # Midground pines
    (-7.8, 8.8, 1.15, False),
    (-5.4, 9.6, 1.05, False),
    (-3.6, 8.4, 0.95, False),
    (6.2, 9.2, 1.15, False),
    (8.6, 8.5, 1.25, False),
    (5.2, 7.2, 0.90, False),
    # Foreground framing pines (left & right edges for strong 3D parallax!)
    (-6.0, 4.7, 1.05, False),
    (6.2, 4.8, 1.05, False),
    (-4.8, 6.2, 0.90, False),
    (5.2, 6.3, 0.90, False),
]

# Hero Christmas tree, cozy cabin, and glowing path lanterns in 3D world space.
HERO_TREE = (-1.85, 6.1, 1.12)   # (wx, wz, height_scale)
CABIN_POS = (2.15, 6.4)          # (wx, wz)
LANTERNS = [
    (0.55, 4.85),
    (-3.65, 7.60),
]

# 3D snowflakes: (base_x, base_y, z, speed, sway_phase)
_SNOWFLAKES = [
    (
        (((i * 97 + 13) % 1000) / 1000.0 - 0.5) * 18.0,
        ((i * 193 + 7) % 1000) / 1000.0 * 9.0,
        2.2 + ((i * 53 + 11) % 1000) / 1000.0 * 11.5,
        0.55 + ((i * 31) % 100) / 120.0,
        ((i * 71) % 628) / 100.0,
    )
    for i in range(115)
]

_MOON_ART = [
    "  _.._  ",
    ".' .-'` ",
    "|  |    ",
    "|  |    ",
    "'. '-._ ",
    "  `\"\"`  ",
]


def _draw_pine_3d(
    canvas: AsciiCanvas,
    sx_center: int,
    sy_base: int,
    tree_h: int,
    inv_z: float,
    z: float,
    decorated: bool,
    t: float,
    near_light: float,
) -> None:
    """Draw a layered 3D-scaled pine tree with snow tips and optional warm fairy lights."""
    if tree_h < 3:
        return

    # Depth-based evergreen color (closer = richer green, farther = cool twilight teal).
    if z < 5.5:
        col_leaf_bright = 34
        col_leaf_mid = 28
        col_leaf_dark = 22
        col_snow = 255
        col_trunk = 94
    elif z < 9.5:
        col_leaf_bright = 29
        col_leaf_mid = 23
        col_leaf_dark = 22
        col_snow = 195
        col_trunk = 58
    else:
        col_leaf_bright = 23
        col_leaf_mid = 23
        col_leaf_dark = 17
        col_snow = 153
        col_trunk = 236

    trunk_h = max(1, tree_h // 6)
    foliage_h = max(2, tree_h - trunk_h)
    trunk_w = max(1, tree_h // 10)

    # Trunk
    for ty in range(trunk_h):
        y = sy_base - ty
        for dx in range(-trunk_w // 2, trunk_w // 2 + 1):
            ch = "|" if dx == 0 else "#"
            canvas.plot_z(sx_center + dx, y, inv_z - 0.0005, ch, 0.4, col_trunk)

    # Tiered foliage (pine boughs widen in overlapping tiers).
    top_y = sy_base - tree_h
    tiers = 4 if tree_h >= 10 else 3
    for row in range(foliage_h):
        y = top_y + row
        frac = row / max(1, foliage_h - 1)
        # Sawtooth tier profile so the pine has distinct evergreen boughs.
        tier_frac = (frac * tiers) % 1.0
        envelope = 0.14 + 0.86 * frac
        bough_flare = 0.68 + 0.32 * tier_frac
        half_w = max(0, int(envelope * bough_flare * tree_h * 0.62))

        for dx in range(-half_w, half_w + 1):
            x = sx_center + dx
            edge = abs(dx) == half_w
            inner_edge = abs(dx) == half_w - 1

            if row == 0:
                ch = "^"
                col = col_snow
            elif edge:
                ch = "/" if dx < 0 else ("\\" if dx > 0 else "^")
                # Snow rests on outer bough tips; warm rim glint near lanterns.
                col = 229 if (near_light > 0.45 and dx > 0) else col_snow
            elif tier_frac > 0.82 and abs(dx) % 2 == 0:
                # Snow-dusted bough overhang
                ch = "_" if (dx % 3 == 0) else "."
                col = col_snow
            else:
                # Shaded pine needles (right side slightly warmer if near light).
                pattern = (row * 7 + dx * 13) & 7
                if pattern == 0:
                    ch = "^"
                elif pattern in (1, 2):
                    ch = "/" if dx < 0 else "\\"
                elif pattern == 3:
                    ch = "*" if decorated else ":"
                else:
                    ch = "#" if z < 7.0 else ";"

                if near_light > 0.35 and inner_edge:
                    col = 222
                elif dx < 0:
                    col = col_leaf_dark if pattern < 4 else col_leaf_mid
                else:
                    col = col_leaf_bright if pattern < 4 else col_leaf_mid

            # Twinkling warm-yellow Christmas fairy lights on hero tree!
            if decorated and row >= 2 and not edge:
                # Diagonal garland bands
                garland = (row + dx // 2) % 4 == 0 and (dx + row * 3) % 3 == 0
                if garland:
                    twinkle = math.sin(t * 3.4 + row * 1.7 + dx * 0.9)
                    if twinkle > 0.15:
                        ch = "*" if twinkle > 0.72 else "o"
                        # Predominantly warm yellow/gold lights with rare festive amber/red.
                        if (row * 5 + dx) % 9 == 0:
                            col = 203  # Soft festive red
                        elif twinkle > 0.65:
                            col = 228  # Bright warm yellow
                        else:
                            col = 220  # Rich gold
                    else:
                        ch = "+"
                        col = 178  # Dim warm gold

            canvas.plot_z(x, y, inv_z, ch, 0.75, col)

    # Radiant golden star atop the hero Christmas tree!
    if decorated:
        pulse = 0.5 + 0.5 * math.sin(t * 4.2)
        star_y = top_y - 1
        canvas.plot_z(sx_center, star_y, inv_z + 0.01, "*", 1.0, 226 if pulse > 0.4 else 220)
        if pulse > 0.35:
            canvas.plot_z(sx_center - 1, star_y, inv_z + 0.008, "-", 0.8, 229)
            canvas.plot_z(sx_center + 1, star_y, inv_z + 0.008, "-", 0.8, 229)
            canvas.plot_z(sx_center, star_y - 1, inv_z + 0.008, "|", 0.8, 229)


def _draw_cabin_3d(
    canvas: AsciiCanvas,
    sx: int,
    sy_base: int,
    scale: float,
    inv_z: float,
    t: float,
) -> None:
    """Draw a cozy 3D-angled wooden cabin with snow roof, glowing yellow windows, and smoke."""
    front_w = max(10, int(15 * scale))
    side_w = max(4, int(6 * scale))
    wall_h = max(4, int(5.2 * scale))
    roof_h = max(3, int(3.8 * scale))

    left_x = sx - front_w // 2
    front_right = left_x + front_w
    side_right = front_right + side_w
    eave_y = sy_base - wall_h

    # Subtle warm fireplace flicker inside the windows.
    flicker = 0.5 + 0.5 * math.sin(t * 6.5) * math.cos(t * 2.7)
    win_col_bright = 228 if flicker > 0.45 else 221
    win_col_mid = 220 if flicker > 0.35 else 214

    # 1. Front wall (warm shadowed timber) + glowing windows + door.
    door_w = max(2, front_w // 5)
    door_x0 = left_x + front_w // 2 - door_w // 2
    win_y0 = eave_y + 1
    win_y1 = min(sy_base - 1, eave_y + max(2, wall_h // 2 + 1))

    for row in range(wall_h):
        y = eave_y + row
        for x in range(left_x, front_right):
            lx = x - left_x
            if lx in (0, front_w - 1):
                canvas.plot_z(x, y, inv_z, "|", 0.5, 94)
            elif door_x0 <= x < door_x0 + door_w and row >= wall_h - max(2, wall_h - 1):
                ch = "|" if x == door_x0 else ("." if row == wall_h - 2 else "#")
                canvas.plot_z(x, y, inv_z, ch, 0.5, 130 if row == wall_h - 2 else 58)
            elif win_y0 <= y < win_y1 and (2 <= lx <= max(3, front_w // 3 - 1) or front_w - max(4, front_w // 3) <= lx <= front_w - 3):
                # Warm glowing yellow window panes!
                is_mullion = (y == win_y0 + (win_y1 - win_y0) // 2) or (lx in (3, front_w - 4))
                ch = "+" if is_mullion else ("#" if flicker > 0.5 else "=")
                col = 178 if is_mullion else (win_col_bright if (lx + row) % 2 == 0 else win_col_mid)
                canvas.plot_z(x, y, inv_z + 0.002, ch, 0.95, col)
            else:
                ch = "=" if row % 2 == 0 else "-"
                canvas.plot_z(x, y, inv_z, ch, 0.45, 94 if row % 2 == 0 else 58)

    # 2. Shaded 3D side wall (receding slightly upward for perspective depth).
    for dx in range(side_w):
        x = front_right + dx
        lift = dx // 3
        for row in range(wall_h):
            y = eave_y + row - lift
            if dx == side_w - 1:
                canvas.plot_z(x, y, inv_z - 0.001, "|", 0.35, 58)
            elif row == 1 and 1 <= dx <= side_w - 2:
                # Small glowing side window
                canvas.plot_z(x, y, inv_z - 0.001, "=", 0.85, win_col_mid)
            else:
                canvas.plot_z(x, y, inv_z - 0.001, ":" if row % 2 == 0 else ".", 0.3, 58)

    # 3. Snow-piled pitched roof (front gable + 3D receding roof slope).
    for r in range(roof_h):
        y = eave_y - r
        inset = int((r / max(1, roof_h - 1)) * (front_w * 0.46))
        rx0 = left_x - 1 + inset
        rx1 = front_right + 1 - inset
        for x in range(rx0, rx1):
            if x == rx0:
                canvas.plot_z(x, y, inv_z + 0.001, "/", 0.9, 255)
            elif x == rx1 - 1:
                canvas.plot_z(x, y, inv_z + 0.001, "\\", 0.9, 255)
            else:
                ch = "~" if r == roof_h - 1 else ("." if (x + r) % 2 == 0 else "*")
                canvas.plot_z(x, y, inv_z + 0.001, ch, 0.85, 255 if r >= roof_h - 2 else 195)
        # 3D roof slope extending over the side wall.
        slope_end = min(side_right + 1, rx1 + side_w - (r // 2))
        for x in range(rx1, slope_end):
            ch = "\\" if x == slope_end - 1 else ("_" if r == 0 else ".")
            canvas.plot_z(x, y - (x - rx1) // 3, inv_z, ch, 0.75, 195 if r > 0 else 153)

    # 4. Chimney + curling animated smoke puffs rising into the night sky.
    chim_x = front_right - max(2, front_w // 4)
    chim_y = eave_y - roof_h
    for cy_off in range(2):
        canvas.plot_z(chim_x, chim_y + cy_off, inv_z + 0.002, "|", 0.5, 95)
        canvas.plot_z(chim_x + 1, chim_y + cy_off, inv_z + 0.002, "|", 0.5, 59)

    for puff in range(7):
        age = (t * 0.65 + puff * 0.24) % 1.68
        py = int(chim_y - 1 - age * 4.2)
        px = int(chim_x + math.sin(t * 1.4 + puff * 1.3) * (0.8 + age * 1.2) + age * 1.1)
        if age < 0.45:
            ch, col = "(", 250
        elif age < 0.95:
            ch, col = "~", 245
        elif age < 1.35:
            ch, col = ")", 240
        else:
            ch, col = ".", 237
        canvas.plot_z(px, py, inv_z - 0.002, ch, 0.4, col)


def _draw_lantern_3d(
    canvas: AsciiCanvas,
    sx: int,
    sy_base: int,
    post_h: int,
    inv_z: float,
    t: float,
) -> None:
    """Draw a vintage snowy lamp post with a warm glowing yellow lantern."""
    post_h = max(3, post_h)
    for row in range(post_h):
        canvas.plot_z(sx, sy_base - row, inv_z, "|", 0.4, 240)
    top_y = sy_base - post_h
    pulse = 0.5 + 0.5 * math.sin(t * 4.8 + sx)
    canvas.plot_z(sx, top_y - 1, inv_z + 0.003, "^", 0.7, 255)
    canvas.plot_z(sx, top_y, inv_z + 0.004, "O" if pulse > 0.4 else "*", 1.0, 228 if pulse > 0.5 else 220)
    canvas.plot_z(sx - 1, top_y, inv_z + 0.003, "(", 0.8, 221)
    canvas.plot_z(sx + 1, top_y, inv_z + 0.003, ")", 0.8, 221)
    # Soft warm glow halo around the lantern.
    if pulse > 0.25:
        canvas.plot_z(sx - 2, top_y, inv_z + 0.001, ".", 0.5, 179)
        canvas.plot_z(sx + 2, top_y, inv_z + 0.001, ".", 0.5, 179)
        canvas.plot_z(sx, top_y + 1, inv_z + 0.002, ":", 0.6, 221)


def render_snowy_night(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render a 3D parallax snowy Christmas night with pine trees, cabin, warm lights, and snow."""
    w, h = canvas.width, canvas.height
    t = params.time
    cx = w * 0.5

    # Gentle 3D camera sway (plus manual WASD tilt).
    cam_x = (math.sin(t * 0.26) * 0.95 if params.auto_spin else 0.0) + params.rot_y * 2.2
    cam_y = 1.65 - params.rot_x * 0.7
    horizon_y = int(max(4, min(h - 6, h * 0.44 + params.rot_x * 3.5)))
    focal_x = w * 0.58
    focal_y = h * 0.78

    # 1. Night sky: twinkling stars, crescent moon, occasional shooting star.
    star_parallax = int(-cam_x * 1.4)
    for sx_n, sy_n, phase, bright in _STARS:
        sx = (int(sx_n * w) + star_parallax) % w
        sy = int(sy_n * h)
        if sy >= horizon_y:
            continue
        tw = 0.5 + 0.5 * math.sin(t * 2.3 + phase)
        if tw > 0.86 and bright > 0.5:
            ch, col = "*", 231
        elif tw > 0.58:
            ch, col = "+", 189
        else:
            ch, col = ".", 103
        canvas.plot_z(sx, sy, 0.001, ch, 0.4 + 0.5 * tw, col)

    # Crescent moon in upper-right sky with soft pale halo.
    moon_x = int(w * 0.78 - cam_x * 1.8)
    moon_y = max(1, int(h * 0.07))
    for r, line in enumerate(_MOON_ART):
        for c, ch in enumerate(line):
            if ch != " ":
                canvas.plot_z(moon_x + c, moon_y + r, 0.002, ch, 0.95, 229 if r < 4 else 222)

    # Occasional quiet shooting star every ~13 seconds.
    shoot_cycle = t % 13.0
    if shoot_cycle < 0.75:
        p = shoot_cycle / 0.75
        ssx = int(w * (0.18 + p * 0.34))
        ssy = int(h * (0.08 + p * 0.14))
        canvas.plot_z(ssx, ssy, 0.003, "*", 1.0, 231)
        canvas.plot_z(ssx - 1, ssy - 1 if p > 0.2 else ssy, 0.003, "-", 0.7, 195)
        canvas.plot_z(ssx - 2, ssy - 1, 0.003, ".", 0.4, 153)

    # 2. Distant snow-capped mountains (slow parallax for deep horizon).
    mtn_shift = cam_x * 3.0
    for x in range(w):
        wx = (x + mtn_shift) * 0.085
        ridge = (
            math.sin(wx) * 2.6
            + math.sin(wx * 2.1 + 1.3) * 1.7
            + math.cos(wx * 0.55 - 0.8) * 1.4
        )
        peak_h = max(1, int(ridge + h * 0.14))
        peak_y = max(2, horizon_y - peak_h)
        for y in range(peak_y, horizon_y):
            depth_from_top = y - peak_y
            if depth_from_top == 0:
                ch, col = "^", 252
            elif depth_from_top <= 2:
                ch = "/" if ((x + y) % 2 == 0) else "\\"
                col = 189 if depth_from_top == 1 else 153
            else:
                ch = ":" if ((x + y * 3) % 5 == 0) else "."
                col = 60 if depth_from_top < 5 else 24
            canvas.plot_z(x, y, 0.015, ch, 0.45, col)

    # Warm light sources on the 3D snowfield: (wx, wz, radius, intensity)
    lights = [
        (HERO_TREE[0], HERO_TREE[1], 3.3, 1.0 + 0.12 * math.sin(t * 3.5)),
        (CABIN_POS[0] - 0.3, CABIN_POS[1] - 0.4, 3.2, 0.95 + 0.10 * math.sin(t * 6.0)),
        (LANTERNS[0][0], LANTERNS[0][1], 2.7, 1.05 + 0.08 * math.sin(t * 4.8)),
        (LANTERNS[1][0], LANTERNS[1][1], 2.4, 0.85 + 0.08 * math.sin(t * 4.2 + 1.0)),
    ]

    # 3. True 3D perspective snowfield with winding path + warm yellow light pools!
    for y in range(horizon_y, h):
        dy = max(0.6, y - horizon_y + 0.5)
        wz = (cam_y * focal_y) / dy
        if wz > 24.0:
            continue
        inv_z = 1.0 / wz
        for x in range(w):
            wx = cam_x + ((x - cx) * wz) / focal_x

            # Winding snow footpath leading from foreground toward the cabin/tree clearing.
            path_center = math.sin(wz * 0.36 - 0.5) * 1.15 + 0.15
            on_path = abs(wx - path_center) < (0.55 + wz * 0.03)

            # Accumulate warm yellow light from nearby lamps, cabin, and Christmas tree.
            warmth = 0.0
            for lx, lz, lrad, lint in lights:
                d_sq = (wx - lx) ** 2 + (wz - lz) ** 2
                if d_sq < lrad * lrad:
                    falloff = 1.0 - math.sqrt(d_sq) / lrad
                    warmth += (falloff * falloff) * lint

            # Subtle snowdrift sparkle texture.
            sparkle = ((int(wx * 4.0) * 17 + int(wz * 4.0) * 31) & 31)
            if warmth > 0.55:
                ch = "*" if sparkle < 2 else ("+" if on_path else ":")
                col = 228 if warmth > 0.85 else 221
            elif warmth > 0.22:
                ch = ":" if on_path else ("." if sparkle < 22 else ",")
                col = 179 if warmth > 0.36 else 137
            elif on_path:
                ch = "-" if sparkle % 6 == 0 else "."
                col = 103 if wz > 7.0 else 146
            else:
                if wz < 4.8:
                    ch = "*" if sparkle == 0 else ("," if sparkle < 11 else ".")
                    col = 255 if sparkle == 0 else 189
                elif wz < 9.5:
                    ch = "." if sparkle < 24 else ","
                    col = 153 if sparkle > 24 else 103
                else:
                    ch = "."
                    col = 60

            canvas.plot_z(x, y, inv_z * 0.5, ch, 0.5, col)

    # Helper to project a 3D ground position (wx, wz) onto screen (sx, sy_base, inv_z).
    def project_ground(wx: float, wz: float) -> tuple[int, int, float]:
        inv_z = 1.0 / wz
        sx = int(cx + ((wx - cam_x) * focal_x) * inv_z)
        sy = int(horizon_y + (cam_y * focal_y) * inv_z)
        return (sx, sy, inv_z)

    # 4. Layered 3D Pine Forest.
    for tx, tz, h_scale, _ in _FOREST:
        sx, sy, inv_z = project_ground(tx, tz)
        if sx < -18 or sx > w + 18:
            continue
        tree_h = int((2.7 * h_scale * focal_y) * inv_z)
        # Check if tree catches warm light from a nearby lantern/tree.
        near_l = max(
            (max(0.0, 1.0 - math.hypot(tx - lx, tz - lz) / (lrad * 1.25)) for lx, lz, lrad, _ in lights),
            default=0.0,
        )
        _draw_pine_3d(canvas, sx, sy, tree_h, inv_z, tz, False, t, near_l)

    # 5. Hero Decorated 3D Christmas Tree.
    htx, htz, hts = HERO_TREE
    sx, sy, inv_z = project_ground(htx, htz)
    hero_h = int((3.1 * hts * focal_y) * inv_z)
    _draw_pine_3d(canvas, sx, sy, hero_h, inv_z, htz, True, t, 0.8)

    # 6. Cozy 3D Cabin with glowing yellow windows and chimney smoke.
    cbx, cbz = CABIN_POS
    sx, sy, inv_z = project_ground(cbx, cbz)
    cabin_scale = (focal_y * inv_z) / 9.5
    _draw_cabin_3d(canvas, sx, sy, cabin_scale, inv_z, t)

    # 7. Vintage Path Lanterns.
    for lx, lz in LANTERNS:
        sx, sy, inv_z = project_ground(lx, lz)
        post_h = int((1.55 * focal_y) * inv_z)
        _draw_lantern_3d(canvas, sx, sy, post_h, inv_z, t)

    # 8. True 3D Falling Snowflakes with breeze & warm lantern catch-light!
    for bx, by, sz, spd, phase in _SNOWFLAKES:
        # Wrap vertically from sky down to ground.
        wy = ((by + t * spd) % 8.5) - 4.2
        wx = bx + math.sin(t * 0.9 + phase) * 0.65 - t * 0.18
        # Wrap horizontally around camera.
        rel_x = ((wx - cam_x + 9.0) % 18.0) - 9.0
        inv_z = 1.0 / sz
        sx = int(cx + (rel_x * focal_x) * inv_z)
        sy = int(horizon_y + ((wy + cam_y) * focal_y) * inv_z)
        if not (0 <= sx < w and 0 <= sy < h):
            continue

        # Check if flake passes through a warm golden light zone!
        world_x = cam_x + rel_x
        warm_flake = any(
            (world_x - lx) ** 2 + (sz - lz) ** 2 < (lrad * 0.85) ** 2
            for lx, lz, lrad, _ in lights
        )

        if sz < 4.2:
            ch = "*"
            col = 229 if warm_flake else 231
        elif sz < 8.5:
            ch = "+" if (int(phase * 10) % 2 == 0) else ","
            col = 222 if warm_flake else 195
        else:
            ch = "."
            col = 186 if warm_flake else 153

        canvas.plot_z(sx, sy, inv_z + 0.005, ch, 0.9, col)

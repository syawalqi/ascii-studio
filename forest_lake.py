"""Sunlit POV Forest Lake pure-ASCII scene (light-mode golden-morning palette).

First-person lakeside perspective:
- Standing on the mossy shore looking out across glittering, sunlit water
- Towering leafy forest trees & overhanging canopies framing left & right
- Low golden sun casting a shimmering glitter path down the lake toward the viewer
- Inverted tree & sky reflections rippling across the water, plus foreground reeds
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


# Sunlit forest & shimmering water palette (designed for crisp contrast on bright morning sky)
SUN_CORE: RGB = (255, 253, 232)
SUN_WARM: RGB = (255, 224, 132)
SUN_RAY: RGB = (255, 238, 178)

MIST_HILL: RGB = (132, 168, 166)
FAR_TREE: RGB = (78, 122, 108)
MID_LEAF_DARK: RGB = (36, 84, 58)
MID_LEAF_MID: RGB = (56, 118, 74)
MID_LEAF_LIT: RGB = (118, 168, 86)

FG_LEAF_DARK: RGB = (22, 58, 42)
FG_LEAF_MID: RGB = (40, 92, 58)
FG_LEAF_LIT: RGB = (96, 152, 74)
FG_LEAF_GOLD: RGB = (176, 198, 92)

BARK_DARK: RGB = (64, 42, 30)
BARK_LIT: RGB = (104, 72, 48)
REED_DARK: RGB = (34, 76, 48)
REED_LIT: RGB = (76, 128, 68)
ROCK_RGB: RGB = (88, 94, 86)

WATER_SKY: RGB = (112, 178, 198)
WATER_DEEP: RGB = (42, 114, 134)
WATER_MID: RGB = (68, 146, 164)
WATER_GLINT: RGB = (255, 250, 218)
WATER_GOLD: RGB = (250, 216, 124)


def _hash(a: int, b: int) -> int:
    n = (a * 374761393 + b * 668265263) ^ (a * 1274126177)
    return ((n ^ (n >> 13)) * 1274126177 >> 16) & 0xFFFF


def _draw_leaf_cluster(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    dark_rgb: RGB,
    mid_rgb: RGB,
    lit_rgb: RGB,
    gold_rgb: RGB,
    sun_x: float,
    seed: int,
) -> None:
    """Draw a lush organic cluster of sunlit ASCII foliage."""
    r0 = max(0, int(cy - ry - 1))
    r1 = min(rows, int(cy + ry + 2))
    c0 = max(0, int(cx - rx - 1))
    c1 = min(cols, int(cx + rx + 2))

    for r in range(r0, r1):
        ny = (r - cy) / max(1.0, ry)
        ny_sq = ny * ny
        row_off = r * cols
        for c in range(c0, c1):
            nx = (c - cx) / max(1.0, rx)
            # Organic ruffled leaf perimeter
            h = (_hash(c + seed * 17, r + seed * 31) % 100) / 100.0
            dist = nx * nx + ny_sq + (h - 0.5) * 0.34
            if dist >= 1.0:
                continue

            idx = row_off + c
            # Side facing the center sun catches golden-green sunlit rim highlights!
            toward_sun = (1.0 if (sun_x > cx and nx > 0) or (sun_x < cx and nx < 0) else 0.0)
            sun_lit = toward_sun * max(0.0, 1.0 - abs(ny + 0.25)) * (0.45 + 0.55 * abs(nx))

            if sun_lit > 0.55 and dist > 0.45:
                ch = "*" if h > 0.5 else "&"
                col = gold_rgb if sun_lit > 0.72 else lit_rgb
                lum = 0.55
            elif dist < 0.45:
                ch = "@" if h > 0.65 else ("#" if h > 0.25 else "%")
                col = dark_rgb if ny > 0.1 else mid_rgb
                lum = 0.18
            elif dist < 0.78:
                ch = "%" if h > 0.5 else ("&" if h > 0.2 else "#")
                col = lit_rgb if (ny < -0.15 or toward_sun > 0.5) else mid_rgb
                lum = 0.25
            else:
                ch = "^" if h > 0.6 else ("~" if h > 0.3 else "*")
                col = lit_rgb if toward_sun > 0.5 else mid_rgb
                lum = 0.28

            grid_ch[idx] = ch
            grid_col[idx] = col
            grid_lum[idx] = lum


def _draw_forest_tree(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    base_c: int,
    base_r: int,
    tree_h: int,
    trunk_w: int,
    lean: float,
    sun_x: float,
    is_fg: bool,
    seed: int,
) -> None:
    """Draw a tall leafy deciduous/forest tree with bark trunk, branches, and lush canopy."""
    top_r = base_r - tree_h
    dark_c = FG_LEAF_DARK if is_fg else MID_LEAF_DARK
    mid_c = FG_LEAF_MID if is_fg else MID_LEAF_MID
    lit_c = FG_LEAF_LIT if is_fg else MID_LEAF_LIT
    gold_c = FG_LEAF_GOLD if is_fg else MID_LEAF_LIT

    # 1. Textured bark trunk rising from the shore
    for i in range(tree_h):
        r = base_r - i
        if r < 0 or r >= rows:
            continue
        frac = i / max(1, tree_h - 1)
        cx = int(round(base_c + lean * (frac ** 1.3) * tree_h * 0.25))
        half_w = max(0, int(round((trunk_w * 0.5) * (1.0 - frac * 0.55))))
        for dx in range(-half_w, half_w + 1):
            c = cx + dx
            if not (0 <= c < cols):
                continue
            idx = r * cols + c
            lit_edge = (sun_x > cx and dx == half_w) or (sun_x < cx and dx == -half_w)
            grid_ch[idx] = "|" if abs(dx) == half_w else ("#" if (i + dx) % 2 == 0 else ":")
            grid_col[idx] = BARK_LIT if lit_edge else BARK_DARK
            grid_lum[idx] = 0.15

    # 2. Layered overhanging leaf canopy puffs
    crown_x = base_c + lean * tree_h * 0.25
    canopy_r_x = max(5.0, tree_h * 0.52)
    canopy_r_y = max(3.5, tree_h * 0.24)
    puffs = (
        (0.0, 0.05, 1.0, 0.95),
        (-0.55, 0.18, 0.78, 0.72),
        (0.55, 0.16, 0.78, 0.72),
        (-0.28, -0.18, 0.72, 0.68),
        (0.32, -0.16, 0.70, 0.65),
    )
    for pi, (ox, oy, sx, sy) in enumerate(puffs):
        _draw_leaf_cluster(
            grid_ch, grid_col, grid_lum, cols, rows,
            cx=crown_x + ox * canopy_r_x,
            cy=top_r + oy * tree_h,
            rx=canopy_r_x * sx,
            ry=canopy_r_y * sy,
            dark_rgb=dark_c, mid_rgb=mid_c, lit_rgb=lit_c, gold_rgb=gold_c,
            sun_x=sun_x, seed=seed + pi * 13,
        )


def _draw_shore_reeds(
    grid_ch: list[str],
    grid_col: list[RGB],
    grid_lum: list[float],
    cols: int,
    rows: int,
    side: int,  # -1 left, +1 right
    t: float,
) -> None:
    """Draw foreground lakeside reeds & grasses curving gently over the water corners."""
    count = max(14, cols // 14)
    for i in range(count):
        u = i / max(1, count - 1)
        if side < 0:
            base_c = int(u * cols * 0.22)
        else:
            base_c = int(cols - 1 - u * cols * 0.22)
        reed_h = max(4, int(rows * (0.07 + 0.11 * (1.0 - u) + ((i * 37) % 10) / 180.0)))
        lean = (-side) * (0.25 + ((i * 23) % 10) / 25.0)
        sway = math.sin(t * 1.5 + i * 0.8) * 0.4
        for step in range(reed_h):
            r = rows - 1 - step
            frac = step / max(1, reed_h - 1)
            c = int(round(base_c + lean * (frac ** 1.5) * reed_h * 0.6 + sway * frac))
            if 0 <= r < rows and 0 <= c < cols:
                idx = r * cols + c
                if step == reed_h - 1 and i % 3 == 0:
                    grid_ch[idx] = "*"
                    grid_col[idx] = BARK_LIT
                else:
                    grid_ch[idx] = "/" if lean > 0.1 else ("\\" if lean < -0.1 else "|")
                    grid_col[idx] = REED_LIT if (step > reed_h // 2) else REED_DARK
                grid_lum[idx] = 0.20


def generate_forest_lake_grid(cols: int, rows: int, t: float) -> tuple[list[str], list[RGB], list[float]]:
    """Generate a full-resolution 24-bit RGB pure-ASCII sunlit POV forest lake."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    horizon_r = int(rows * 0.48)
    sun_cx = cols * 0.52
    sun_cy = rows * 0.34
    sun_r = max(3.5, min(rows * 0.085, cols * 0.042))

    # 1. Glowing morning sun + soft diagonal sunbeams filtering into the forest clearing.
    for r in range(horizon_r + 2):
        row_off = r * cols
        for c in range(cols):
            dx = (c - sun_cx) * 0.50
            dy = r - sun_cy
            d = math.hypot(dx, dy)
            idx = row_off + c
            if d <= sun_r:
                edge = 1.0 - (d / sun_r) ** 2.2
                grid_ch[idx] = "@" if edge > 0.72 else ("#" if edge > 0.42 else "*")
                grid_col[idx] = _lerp_rgb(SUN_WARM, SUN_CORE, edge)
                grid_lum[idx] = 0.98
            elif d <= sun_r * 2.4:
                ang = math.atan2(dy, dx)
                ray = 0.5 + 0.5 * math.sin(ang * 10.0 + t * 0.3)
                fade = (1.0 - (d - sun_r) / (sun_r * 1.4)) * (0.45 + 0.55 * ray)
                if fade > 0.25 and ((c + r) % 2 == 0):
                    grid_ch[idx] = ":" if fade > 0.55 else "."
                    grid_col[idx] = _lerp_rgb(SUN_RAY, SUN_WARM, fade)
                    grid_lum[idx] = 0.75 * fade

    # 2. Distant misty blue-green forest hills on the far side of the lake.
    for c in range(cols):
        nx = c / max(1, cols - 1)
        hill = (
            math.sin(nx * 5.2 + 0.4) * 0.045
            + math.cos(nx * 11.5 - 0.8) * 0.018
            + abs(nx - 0.52) * 0.08
        )
        peak_r = max(4, int((0.46 - hill) * rows))
        for r in range(peak_r, horizon_r):
            idx = r * cols + c
            if grid_lum[idx] > 0.85:
                continue
            d_top = r - peak_r
            if d_top == 0:
                grid_ch[idx] = "^" if (c % 2 == 0) else "~"
                grid_col[idx] = _lerp_rgb(MIST_HILL, SUN_RAY, 0.35 if abs(nx - 0.52) < 0.22 else 0.1)
            else:
                grid_ch[idx] = ":" if ((c + r) % 3 == 0) else "."
                grid_col[idx] = FAR_TREE if d_top > 3 else MIST_HILL
            grid_lum[idx] = 0.20

    # Far shoreline soft misty conifer silhouette along the distant cove edge
    for c in range(cols):
        nx = c / max(1, cols - 1)
        h_pine = 2 + int(abs(math.sin(nx * 29.0 + 0.5)) * 3.5) + int(abs(nx - 0.52) * 5.0)
        for s in range(h_pine):
            r = horizon_r - 1 - s
            if 0 <= r < rows:
                idx = r * cols + c
                grid_ch[idx] = "^" if s == h_pine - 1 else (":" if (c + s) % 2 == 0 else "#")
                grid_col[idx] = FAR_TREE if s > 0 else MID_LEAF_DARK
                grid_lum[idx] = 0.18

    # 3. Shimmering Perspective Mirror Lake (with widening golden sun-glitter path!).
    for r in range(horizon_r, rows):
        w_frac = (r - horizon_r) / max(1, rows - horizon_r - 1)  # 0 at far shore -> 1 at viewer's feet
        row_off = r * cols
        # Sun glitter cone widens gracefully in perspective as it approaches the viewer!
        glitter_half_w = cols * (0.045 + 0.175 * (w_frac ** 1.15))

        for c in range(cols):
            idx = row_off + c
            nx = c / max(1, cols - 1)
            # Distance from the shimmering golden sun reflection path down the lake center
            dx_sun = abs(c - sun_cx)
            ripple = (
                math.sin(r * 1.45 - t * 2.5 + math.sin(c * 0.18) * 1.4) * 0.55
                + math.sin(c * 0.32 + r * 0.85 - t * 1.9) * 0.45
            )

            # Near left & right banks, water reflects the dark lush green overhanging forest canopy!
            bank_edge = 0.22 + 0.14 * w_frac
            in_tree_reflection = (nx < bank_edge) or (nx > 1.0 - bank_edge)

            if dx_sun < glitter_half_w:
                sun_strength = (1.0 - (dx_sun / glitter_half_w) ** 1.4) * (0.55 + 0.45 * ripple)
                if sun_strength > 0.62:
                    grid_ch[idx] = "*" if ripple > 0.35 else "="
                    grid_col[idx] = WATER_GLINT
                    grid_lum[idx] = 0.96
                    continue
                if sun_strength > 0.30:
                    grid_ch[idx] = "~" if (c + r) % 2 == 0 else "-"
                    grid_col[idx] = _lerp_rgb(WATER_MID, WATER_GOLD, sun_strength * 1.2)
                    grid_lum[idx] = 0.78
                    continue

            if in_tree_reflection:
                # Rippled emerald-teal reflection of the forest trees lining both banks!
                dist_bank = min(nx, 1.0 - nx) / max(0.01, bank_edge)
                refl_col = _lerp_rgb(FG_LEAF_DARK, WATER_DEEP, dist_bank * 0.75)
                if ripple > 0.45:
                    grid_ch[idx] = "~"
                    grid_col[idx] = _lerp_rgb(refl_col, WATER_MID, 0.45)
                elif (c + r * 3) % 4 == 0:
                    grid_ch[idx] = "-"
                    grid_col[idx] = refl_col
                else:
                    grid_ch[idx] = ":" if dist_bank < 0.45 else "."
                    grid_col[idx] = refl_col
                grid_lum[idx] = 0.22
            else:
                # Calm sunlit turquoise-sky water with gentle horizontal ripples
                base_w = _lerp_rgb(WATER_SKY, WATER_DEEP, w_frac * 0.72)
                if ripple > 0.58:
                    grid_ch[idx] = "~"
                    grid_col[idx] = _lerp_rgb(base_w, WATER_GLINT, 0.45)
                    grid_lum[idx] = 0.52
                elif ripple > 0.10:
                    grid_ch[idx] = "-" if (c % 2 == 0) else "="
                    grid_col[idx] = _lerp_rgb(base_w, WATER_MID, 0.5)
                    grid_lum[idx] = 0.30
                else:
                    grid_ch[idx] = "."
                    grid_col[idx] = base_w
                    grid_lum[idx] = 0.18

    # 3b. Curved mossy left & right shoreline banks (creating a natural forest cove so
    #     every tree trunk is firmly rooted on lush land instead of floating in water!).
    for r in range(horizon_r, rows):
        w_frac = (r - horizon_r) / max(1, rows - horizon_r - 1)
        row_off = r * cols
        # Cove banks curve smoothly inward from far shore (25% width) to foreground corners (14% width)
        # with organic shoreline undulation.
        left_bank = int(cols * (0.24 * (1.0 - w_frac * 0.48) + math.sin(w_frac * 4.5 + 0.6) * 0.022))
        right_bank = int(cols * (1.0 - (0.24 * (1.0 - w_frac * 0.48) + math.cos(w_frac * 4.2 + 0.3) * 0.022)))

        for c in range(0, min(cols, left_bank + 2)):
            idx = row_off + c
            dist_edge = left_bank - c
            if dist_edge < 0:
                grid_ch[idx] = "~"
                grid_col[idx] = WATER_GLINT if (c + r) % 3 == 0 else WATER_MID
                grid_lum[idx] = 0.45
            elif dist_edge <= 1:
                grid_ch[idx] = "=" if (c + r) % 2 == 0 else "_"
                grid_col[idx] = ROCK_RGB
                grid_lum[idx] = 0.20
            else:
                h = _hash(c, r) % 10
                grid_ch[idx] = "," if h < 4 else ("." if h < 7 else ("~" if h == 7 else "^"))
                grid_col[idx] = MID_LEAF_LIT if (h > 6 and dist_edge < 8) else (FG_LEAF_MID if h < 5 else FG_LEAF_DARK)
                grid_lum[idx] = 0.18

        for c in range(max(0, right_bank - 1), cols):
            idx = row_off + c
            dist_edge = c - right_bank
            if dist_edge < 0:
                grid_ch[idx] = "~"
                grid_col[idx] = WATER_GLINT if (c + r) % 3 == 0 else WATER_MID
                grid_lum[idx] = 0.45
            elif dist_edge <= 1:
                grid_ch[idx] = "=" if (c + r) % 2 == 0 else "_"
                grid_col[idx] = ROCK_RGB
                grid_lum[idx] = 0.20
            else:
                h = _hash(c, r) % 10
                grid_ch[idx] = "," if h < 4 else ("." if h < 7 else ("~" if h == 7 else "^"))
                grid_col[idx] = MID_LEAF_LIT if (h > 6 and dist_edge < 8) else (FG_LEAF_MID if h < 5 else FG_LEAF_DARK)
                grid_lum[idx] = 0.18

    # 4. Midground Shoreline Forest Trees (rooted firmly on the mossy cove banks!).
    mid_trees = [
        (0.11, 0.63, 0.36, 3, 0.26, 11),
        (0.18, 0.56, 0.28, 2, 0.16, 12),
        (0.89, 0.63, 0.37, 3, -0.26, 13),
        (0.82, 0.56, 0.28, 2, -0.16, 14),
    ]
    for xn, yn, hn, tw, lean, sd in mid_trees:
        _draw_forest_tree(
            grid_ch, grid_col, grid_lum, cols, rows,
            base_c=int(cols * xn), base_r=int(rows * yn),
            tree_h=max(8, int(rows * hn)), trunk_w=tw,
            lean=lean, sun_x=sun_cx, is_fg=False, seed=sd,
        )

    # 5. Towering Foreground POV Framing Forest Trees (arching across top-left & top-right!).
    fg_trees = [
        (0.03, 0.88, 0.74, 6, 0.34, 21),
        (0.09, 0.78, 0.56, 4, 0.22, 22),
        (0.97, 0.88, 0.76, 6, -0.34, 23),
        (0.91, 0.77, 0.56, 4, -0.22, 24),
    ]
    for xn, yn, hn, tw, lean, sd in fg_trees:
        _draw_forest_tree(
            grid_ch, grid_col, grid_lum, cols, rows,
            base_c=int(cols * xn), base_r=int(rows * yn),
            tree_h=max(14, int(rows * hn)), trunk_w=tw,
            lean=lean, sun_x=sun_cx, is_fg=True, seed=sd,
        )

    # 6. Mossy foreground rocks & lakeside reeds at bottom-left & bottom-right corners!
    for side in (-1, 1):
        _draw_shore_reeds(grid_ch, grid_col, grid_lum, cols, rows, side, t)

    return (grid_ch, grid_col, grid_lum)


def render_forest_lake(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live sunlit POV Forest Lake into AsciiCanvas."""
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

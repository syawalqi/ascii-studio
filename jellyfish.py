"""Bioluminescent Deep-Sea Jellyfish centerpiece in pure 7-bit ASCII.

Single glowing hero object floating in clean abyssal dark space:
- Translucent 3D umbrella bell with Fresnel rim glow, scalloped edge, radial ribs,
  and a warm violet-magenta glowing inner core
- 4 undulating frilly oral arms trailing beneath the bell
- 14 delicate flowing tentacles dotted with glowing bioluminescent beads
- Sparse drifting deep-sea plankton motes in dark negative space
"""

from __future__ import annotations

import math

from aurora import RGB, _lerp_rgb, _rgb_to_ansi256
from canvas import AsciiCanvas, RenderParams


ORGANIC_RAMP = " .,:;!iltrfvxcnuoae8B$#@"

# Bioluminescent cyan-to-ice-white rim palette
_CYAN_STOPS: list[RGB] = [
    (12, 32, 68),
    (18, 72, 132),
    (24, 138, 198),
    (52, 204, 242),
    (138, 240, 255),
    (234, 252, 255),
]

# Glowing orchid-violet-to-magenta core & oral arm palette
_VIOLET_STOPS: list[RGB] = [
    (36, 16, 68),
    (82, 28, 138),
    (148, 46, 206),
    (216, 76, 240),
    (255, 138, 246),
    (255, 224, 252),
]


def _sample_stops(stops: list[RGB], u: float) -> RGB:
    u = max(0.0, min(0.9999, u))
    s = u * (len(stops) - 1)
    idx = int(s)
    return _lerp_rgb(stops[idx], stops[idx + 1], s - idx)


def generate_jellyfish_grid(
    cols: int,
    rows: int,
    t: float = 1.6,
    tilt_deg: float = -13.0,
) -> tuple[list[str], list[RGB], list[float]]:
    """Generate an ultra-dense 24-bit RGB pure-ASCII Bioluminescent Jellyfish."""
    total = cols * rows
    grid_ch = [" "] * total
    grid_col: list[RGB] = [(0, 0, 0)] * total
    grid_lum = [0.0] * total

    # Center slightly upper-middle so flowing tentacles cascade gracefully downward!
    cx = cols * 0.50
    cy = rows * 0.38
    aspect = 1.65
    bell_r = min(rows * 0.23, (cols / aspect) * 0.145)
    inv_r = 1.0 / max(1.0, bell_r)

    tilt_rad = math.radians(tilt_deg)
    cos_t = math.cos(tilt_rad)
    sin_t = math.sin(tilt_rad)
    ramp_max = len(ORGANIC_RAMP) - 1

    # Subtle swimming pulse (expands/contracts bell slightly over time t)
    pulse = 1.0 + 0.045 * math.sin(t * 2.2)
    bell_rx = pulse
    bell_ry = 0.78 / pulse

    # 1. Sparse deep-sea bioluminescent plankton motes & tiny bubbles in the abyss.
    for i in range(95):
        px = int((((i * 137 + 19) % 997) / 997.0) * cols)
        py = int((((i * 83 + 31) % 991) / 991.0) * rows)
        if not (0 <= px < cols and 0 <= py < rows):
            continue
        tw = 0.5 + 0.5 * math.sin(t * 1.8 + i * 0.9)
        if tw < 0.35:
            continue
        idx = py * cols + px
        grid_ch[idx] = "*" if tw > 0.90 else ("o" if i % 11 == 0 else ("+" if tw > 0.68 else "."))
        base = (90, 225, 255) if i % 3 != 0 else (215, 115, 255)
        b = 0.25 + 0.55 * tw
        grid_col[idx] = (int(base[0] * b), int(base[1] * b), int(base[2] * b))
        grid_lum[idx] = 0.45 * b

    # Helper to plot into grid only if brighter than existing pixel (clean translucent blending!).
    def plot_max(c: int, r: int, ch: str, rgb: RGB, lum: float) -> None:
        if 0 <= c < cols and 0 <= r < rows:
            idx = r * cols + c
            if lum > grid_lum[idx]:
                grid_ch[idx] = ch
                grid_col[idx] = rgb
                grid_lum[idx] = lum

    # 2. Delicate Flowing Trailing Tentacles (14 thin glowing whips drifting behind the bell!).
    num_tentacles = 14
    for ti in range(num_tentacles):
        u_t = (ti / (num_tentacles - 1)) * 2.0 - 1.0  # -1..+1 across bell rim
        anchor_x = u_t * bell_rx * 0.92
        # Outer tentacles slightly shorter, inner ones trail gracefully lower
        length = (2.25 - 0.55 * abs(u_t)) + 0.25 * math.sin(ti * 2.3)
        freq = 1.9 + (ti % 4) * 0.35
        phase = ti * 0.85
        amp = 0.16 + 0.12 * abs(u_t)

        steps = max(45, int(length * bell_r * 2.4))
        for s in range(steps):
            frac = s / max(1, steps - 1)
            # Local jellyfish coords (y increases downward below bell rim at y ≈ 0.08)
            ly = 0.06 + frac * length
            wave = (
                math.sin(frac * freq * math.pi - t * 2.2 + phase) * amp * (0.25 + 0.95 * frac)
                + math.sin(frac * 5.2 - t * 3.1 + phase * 1.4) * 0.04 * frac
            )
            lx = anchor_x * (1.0 - 0.14 * frac) + wave

            # Rotate by tilt_deg back to screen space
            sx = cx + (lx * cos_t - ly * sin_t) * bell_r * aspect
            sy = cy + (lx * sin_t + ly * cos_t) * bell_r
            sc, sr = int(round(sx)), int(round(sy))

            fade = (1.0 - frac) ** 1.15
            # Glowing bioluminescent beads spaced along each tentacle!
            is_bead = (s % 11 == 3) and frac > 0.08 and frac < 0.92
            if is_bead:
                lum = min(1.0, 0.55 + 0.45 * fade)
                col = _sample_stops(_VIOLET_STOPS if ti % 3 == 0 else _CYAN_STOPS, min(1.0, lum + 0.15))
                plot_max(sc, sr, "*" if lum > 0.72 else "o", col, lum)
            else:
                lum = (0.22 + 0.50 * fade) * (0.75 + 0.25 * math.sin(frac * 12.0 - t * 3.0 + ti))
                if lum < 0.08:
                    continue
                slope = math.cos(frac * freq * math.pi - t * 2.2 + phase)
                ch = "/" if slope < -0.35 else ("\\" if slope > 0.35 else ("|" if lum > 0.40 else ":"))
                col = _sample_stops(_CYAN_STOPS if (ti % 2 == 0) else _VIOLET_STOPS, lum)
                plot_max(sc, sr, ch, col, lum)

    # 3. Four Lush Undulating Frilly Oral Arms (thick ribbon curtains in the center!).
    arm_anchors = (-0.34, -0.11, 0.12, 0.35)
    for ai, ax in enumerate(arm_anchors):
        arm_len = 1.95 if abs(ax) < 0.2 else 1.65
        steps = max(55, int(arm_len * bell_r * 2.6))
        for s in range(steps):
            frac = s / max(1, steps - 1)
            ly = 0.02 + frac * arm_len
            sway = math.sin(frac * 4.8 - t * 2.1 + ai * 1.35) * (0.14 + 0.20 * frac)
            lx_center = ax * (1.0 - 0.18 * frac) + sway
            # Frilly ribbon width narrows gracefully toward the trailing tip
            half_w = (0.13 + 0.05 * math.sin(frac * 14.0 - t * 3.0 + ai)) * (1.0 - frac * 0.72)
            px_span = max(1, int(round(half_w * bell_r * aspect)))

            for dx_i in range(-px_span, px_span + 1):
                u_w = dx_i / max(1, px_span)  # -1..+1 across ribbon width
                lx = lx_center + (dx_i / max(1.0, bell_r * aspect))
                sx = cx + (lx * cos_t - ly * sin_t) * bell_r * aspect
                sy = cy + (lx * sin_t + ly * cos_t) * bell_r
                sc, sr = int(round(sx)), int(round(sy))

                # Bright ruffled edges + glowing violet-magenta core!
                edge_boost = 0.65 + 0.35 * abs(u_w)
                fade = (1.0 - frac * 0.78) ** 1.05
                lum = min(1.0, (0.35 + 0.60 * fade) * edge_boost)
                if lum < 0.10:
                    continue
                ch = ORGANIC_RAMP[min(ramp_max, max(1, int(lum * ramp_max)))]
                # Blend violet-magenta near top/core into electric cyan near tips
                c_vio = _sample_stops(_VIOLET_STOPS, lum)
                c_cya = _sample_stops(_CYAN_STOPS, lum)
                col = _lerp_rgb(c_vio, c_cya, min(1.0, frac * 0.85 + abs(u_w) * 0.25))
                plot_max(sc, sr, ch, col, lum)

    # 4. Translucent 3D Bioluminescent Umbrella Bell (Fresnel rim + radial ribs + glowing core!).
    for row in range(rows):
        dy = (row + 0.5) - cy
        row_off = row * cols
        for col in range(cols):
            dx = ((col + 0.5) - cx) / aspect
            # Transform into jellyfish local coordinates
            lx = (dx * cos_t + dy * sin_t) * inv_r
            ly = (-dx * sin_t + dy * cos_t) * inv_r

            # Bell occupies upper dome: ly in [-bell_ry, +0.20]
            if ly < -bell_ry * 1.06 or ly > 0.28 or abs(lx) > bell_rx * 1.08:
                continue

            # Scalloped ruffled bottom rim curve!
            rim_y = 0.08 + 0.065 * math.cos(lx * 9.5) * max(0.0, 1.0 - (lx / bell_rx) ** 2)
            if ly > rim_y:
                continue

            # Upper dome silhouette: smooth slightly flattened jellyfish umbrella
            nx = lx / bell_rx
            ny = ly / bell_ry
            dome_d = math.sqrt(nx * nx + (ny * ny if ny < 0 else 0.0))
            if dome_d > 1.0:
                continue

            # 3D surface depth z on the hemisphere for Fresnel rim glow!
            z_sq = max(0.0, 1.0 - dome_d * dome_d)
            z_surf = math.sqrt(z_sq)
            fresnel = (1.0 - z_surf) ** 1.45  # Brightest along the translucent outer curve!

            # Glowing scalloped bottom rim band
            rim_dist = abs(ly - rim_y)
            rim_glow = math.exp(-((rim_dist * 14.0) ** 2)) * 0.92

            # Radiating internal bioluminescent ribs / radial canals curving down from apex
            rib_ang = math.atan2(nx, max(0.08, -ny + 0.35))
            ribs = (0.5 + 0.5 * math.cos(rib_ang * 14.0)) ** 3.0 * (0.28 + 0.45 * (1.0 - dome_d))

            # Glowing warm violet-magenta inner core / nucleus inside the translucent bell!
            core_d = math.hypot(nx * 1.45, (ny + 0.22) * 1.8)
            core_glow = math.exp(-(core_d * core_d) * 2.8) * 0.82

            lum = min(1.0, max(fresnel * 0.95, rim_glow, ribs + 0.18, core_glow))
            if lum < 0.12:
                continue

            # Directional contour strokes along the outer dome rim, organic texture inside
            if dome_d > 0.90 and ny < 0.05:
                tang = math.atan2(dx, -dy)
                a_norm = ((tang % math.pi) + math.pi) % math.pi
                if a_norm < 0.39 or a_norm >= 2.75:
                    ch = "-"
                elif a_norm < 1.18:
                    ch = "\\"
                elif a_norm < 1.96:
                    ch = "|"
                else:
                    ch = "/"
            elif rim_glow > 0.65:
                ch = "~" if (col % 2 == 0) else "="
            else:
                jitter = (col * 13 + row * 29) & 1
                ch = ORGANIC_RAMP[max(1, min(ramp_max, int(lum * ramp_max) - jitter))]

            # Color blend: electric cyan-white Fresnel rim & ribs + luminous violet-magenta core!
            c_cyan = _sample_stops(_CYAN_STOPS, lum)
            c_vio = _sample_stops(_VIOLET_STOPS, min(1.0, lum + 0.1))
            vio_mix = max(0.0, min(1.0, core_glow * 1.15 - fresnel * 0.45))
            col_rgb = _lerp_rgb(c_cyan, c_vio, vio_mix)

            idx = row_off + col
            grid_ch[idx] = ch
            grid_col[idx] = col_rgb
            grid_lum[idx] = lum

    return (grid_ch, grid_col, grid_lum)


def render_jellyfish(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render live swimming Bioluminescent Jellyfish into AsciiCanvas."""
    t = params.time if params.auto_spin else 1.6
    grid_ch, grid_col, grid_lum = generate_jellyfish_grid(canvas.width, canvas.height, t)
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

"""Cinematic Gargantua-style relativistic black hole in pure foreground 7-bit ASCII.

Pure foreground ASCII characters (no chunky background blocks) with:
- Wide, sweeping 3D elliptical accretion disk with Keplerian logarithmic spiral filaments
- Graceful gravitationally lensed upper & lower arches hugging the event horizon
- Pitch-black event horizon shadow & thin blazing photon ring
- Relativistic Doppler beaming (approaching side burns white-gold, receding dims to warm amber)
- Full-screen twinkling deep-space starfield with Einstein-ring deflection
"""

from __future__ import annotations

import math

from canvas import AsciiCanvas, RenderParams


# Sleek pure-ASCII luminance ramp (dim outer dust -> blazing white-hot plasma).
PLASMA_RAMP = " .'`^,:;~-=+*#$@"

# Pure foreground 256-color palettes (no background blocks!).
_GARGANTUA_FG: list[int] = [58, 94, 130, 166, 172, 208, 214, 220, 226, 229, 230, 231]
_FIRE_FG: list[int] = [52, 88, 124, 160, 196, 202, 208, 214, 220, 226, 229, 231]
_QUASAR_FG: list[int] = [17, 18, 24, 31, 38, 45, 51, 87, 123, 159, 195, 231]
_CRT_FG: list[int] = [22, 22, 28, 28, 34, 40, 46, 82, 118, 154, 193, 231]
_MONO_FG: list[int] = [236, 238, 240, 242, 244, 246, 248, 250, 252, 254, 255, 231]

_THEME_PALETTES: dict[str, list[int]] = {
    "amber": _GARGANTUA_FG,
    "fire": _FIRE_FG,
    "cyber": _QUASAR_FG,
    "crt": _CRT_FG,
    "mono": _MONO_FG,
}

# Full-screen deep-space starfield: (x_norm, y_norm, phase, color)
_STARS = [
    (
        ((i * 131 + 17) % 997) / 997.0,
        ((i * 73 + 29) % 991) / 991.0,
        ((i * 19) % 100) / 14.0,
        231 if i % 6 == 0 else (195 if i % 3 == 0 else (229 if i % 5 == 0 else 244)),
    )
    for i in range(160)
]


def _disk_plasma(radius: float, angle: float, t: float, doppler_x: float, max_r: float = 4.2) -> float:
    """Compute smooth relativistic plasma intensity in [0..1] on the accretion disk."""
    if radius < 1.03 or radius > max_r:
        return 0.0

    # Smooth radial profile: sharp rise outside photon sphere, long silky outer tail.
    inner_fade = min(1.0, (radius - 1.03) / 0.14)
    outer_fade = max(0.0, 1.0 - (radius - 1.12) / (max_r - 1.12))
    radial = inner_fade * (outer_fade ** 1.55)

    # Keplerian differential rotation: inner plasma orbits much faster than outer gas.
    omega = 2.8 / (radius ** 1.15)
    swirl_ang = angle + t * omega

    # Smooth overlapping logarithmic spiral filaments.
    s1 = 0.5 + 0.5 * math.sin(swirl_ang * 2.0 - math.log(radius) * 8.5)
    s2 = 0.5 + 0.5 * math.sin(swirl_ang * 4.0 - radius * 3.8 + t * 0.8)
    s3 = 0.5 + 0.5 * math.cos(swirl_ang * 3.0 + radius * 2.2 - t * 1.2)
    filaments = 0.34 + 0.38 * s1 + 0.18 * s2 + 0.10 * s3

    # Relativistic Doppler beaming: approaching left side burns brighter than receding right.
    doppler = 0.78 - 0.32 * max(-1.0, min(1.0, doppler_x / 2.6))

    # Bright inner stable orbit (ISCO) glow.
    isco = 0.32 * math.exp(-((radius - 1.16) * 4.8) ** 2)

    return min(1.0, (radial * filaments + isco) * doppler)


def render_blackhole(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render a sleek, wide Gargantua-style pure-ASCII black hole (foreground ASCII only)."""
    w, h = canvas.width, canvas.height
    cx = w * 0.5
    cy = h * 0.5
    t = params.time if params.auto_spin else 1.8

    # Iconic Gargantua edge-on inclination (W/S tilts live!).
    tilt = max(0.12, min(0.85, 0.20 + params.rot_x * 0.25))
    inv_tilt = 1.0 / tilt
    rot_off = params.rot_y

    # Proportions: event horizon ~24% of height, wide accretion disk ~80% of screen width!
    scale_y = min(h * 0.24, w * 0.105)
    scale_x = scale_y * 2.05
    inv_sx = 1.0 / max(1.0, scale_x)
    inv_sy = 1.0 / max(1.0, scale_y)

    palette = _THEME_PALETTES.get(params.theme, _GARGANTUA_FG)
    pal_max = len(palette) - 1
    ramp_max = len(PLASMA_RAMP) - 1

    # 1. Full-screen twinkling starfield with gravitational lensing deflection around the shadow.
    for sx_n, sy_n, phase, s_col in _STARS:
        ux = (sx_n - 0.5) * w * inv_sx
        uy = (sy_n - 0.5) * h * inv_sy
        r_star = math.hypot(ux, uy)
        if r_star < 0.85:
            continue
        deflect = 0.45 / (r_star * r_star + 0.22)
        sx = int(cx + ux * (1.0 + deflect) * scale_x)
        sy = int(cy + uy * (1.0 + deflect) * scale_y)
        if 0 <= sx < w and 0 <= sy < h:
            tw = 0.5 + 0.5 * math.sin(t * 2.2 + phase)
            ch = "*" if tw > 0.90 else ("+" if tw > 0.65 else ".")
            canvas.put(sx, sy, ch, 0.3 + 0.6 * tw, s_col)

    # 2. Continuous per-cell pure-ASCII Gargantua field.
    ring_pulse = 0.05 * math.sin(t * 2.9)

    for y in range(h):
        ny = (y - cy) * inv_sy
        ny_sq = ny * ny
        yd = ny * inv_tilt
        yd_sq = yd * yd

        for x in range(w):
            nx = (x - cx) * inv_sx
            r = math.sqrt(nx * nx + ny_sq)
            r_disk = math.sqrt(nx * nx + yd_sq)
            ang_disk = math.atan2(yd, nx) + rot_off

            # A. Full 3D elliptical accretion disk (NO flat horizontal cutoff outside the shadow!).
            #    Inside r < 1.0, only the FRONT half (yd > 0) passes in front of the black hole.
            disk_lum = _disk_plasma(r_disk, ang_disk, t, nx, max_r=4.2)
            if r < 1.0:
                if yd <= 0.0:
                    front_lum = 0.0
                else:
                    # Smoothly cross in front of the lower half of the event horizon.
                    front_lum = disk_lum * min(1.0, yd / 0.25)
            else:
                front_lum = disk_lum

            # B. Graceful gravitationally lensed upper & lower arches (far side of disk bent
            #    tightly over the top and under the bottom of the event horizon, r in 0.98..1.72).
            lensed_lum = 0.0
            if 0.96 <= r <= 1.78:
                arch_r = 1.06 + (r - 0.98) * 3.1
                arch_ang = math.atan2(-abs(ny) - 0.12, nx) + rot_off
                # Top lensed arch is brighter; bottom secondary arch is subtler.
                arch_weight = 0.95 if ny < 0 else 0.62
                # Smoothly taper arch into the equatorial plane so there's zero seam.
                arch_env = math.sin(min(1.0, abs(ny) / max(0.15, r)) * (math.pi * 0.5)) ** 0.7
                lensed_lum = _disk_plasma(arch_r, arch_ang, t, nx, max_r=3.6) * arch_weight * arch_env

            # C. Crisp thin blazing photon ring hugging r = 1.00.
            photon_ring = 0.0
            if 0.90 <= r <= 1.18:
                ring_dist = abs(r - 1.00)
                ang_ring = math.atan2(ny, nx)
                hotspot = 0.86 + 0.14 * math.sin(ang_ring * 3.0 - t * 4.2)
                doppler_ring = 0.94 - 0.14 * (nx / max(0.2, r))
                photon_ring = math.exp(-((ring_dist * 15.0) ** 2)) * (0.95 + ring_pulse) * hotspot * doppler_ring

            # D. Event horizon void vs combined luminous plasma.
            if r < 0.97:
                lum = front_lum
                if lum < 0.05:
                    canvas.put(x, y, " ", 0.0)
                    continue
            else:
                lum = max(front_lum, lensed_lum, photon_ring)
                if front_lum > 0.22 and photon_ring > 0.22:
                    lum = min(1.0, lum + 0.22)

            if lum > 0.05:
                ch = PLASMA_RAMP[min(ramp_max, max(1, int(lum * ramp_max)))]
                fg = palette[min(pal_max, max(0, int(lum * pal_max)))]
                canvas.put(x, y, ch, lum, fg)

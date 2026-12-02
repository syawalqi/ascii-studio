"""Cinematic Gargantua-style relativistic black hole in pure 7-bit ASCII.

Evaluates every screen cell continuously (no sparse dot gaps!) with:
- Pitch-black event horizon shadow & blazing photon ring
- Swirling Keplerian accretion disk with logarithmic plasma filaments
- Gravitational lensing bending the far side of the disk over & under the shadow
- Relativistic Doppler beaming (approaching side burns white-gold, receding redshifts)
- Deep twinkling starfield with gravitational lensing deflection near the Einstein ring
- Theme-aware coloring (Gargantua Fire/Gold default, plus Mono, CRT, Cyber, Amber)
"""

from __future__ import annotations

import math

from canvas import AsciiCanvas, DONUT_RAMP, RenderParams


# Rich 16-level pure-ASCII plasma density ramp (space -> blinding core).
PLASMA_RAMP = " .'`^,:;~-=+*#$@"

# Color ramps (fg_256, bg_256) from dim outer ember -> blazing white-hot core.
_GARGANTUA_PALETTE: list[tuple[int, int]] = [
    (52, 16),    # Faintest red dust
    (88, 16),    # Deep crimson
    (124, 52),   # Red-orange edge
    (160, 52),   # Fiery red
    (166, 52),   # Burnt orange
    (202, 52),   # Bright orange
    (208, 94),   # Glowing amber-orange
    (214, 94),   # Warm gold
    (220, 136),  # Bright gold
    (226, 136),  # Hot yellow
    (229, 178),  # White-gold
    (231, 220),  # Blinding core
]

_QUASAR_PALETTE: list[tuple[int, int]] = [
    (17, 16),
    (18, 16),
    (24, 17),
    (31, 17),
    (38, 24),
    (45, 24),
    (51, 31),
    (87, 38),
    (123, 45),
    (159, 51),
    (195, 87),
    (231, 159),
]

_CRT_PALETTE: list[tuple[int, int]] = [
    (22, 16),
    (22, 16),
    (28, 16),
    (28, 22),
    (34, 22),
    (40, 22),
    (46, 28),
    (82, 28),
    (118, 34),
    (154, 40),
    (193, 46),
    (231, 82),
]

_MONO_PALETTE: list[tuple[int, int]] = [
    (236, 16),
    (238, 16),
    (240, 16),
    (242, 234),
    (244, 234),
    (246, 235),
    (248, 236),
    (250, 237),
    (252, 238),
    (254, 240),
    (255, 244),
    (231, 250),
]

_THEME_PALETTES: dict[str, list[tuple[int, int]]] = {
    "amber": _GARGANTUA_PALETTE,
    "fire": _GARGANTUA_PALETTE,
    "cyber": _QUASAR_PALETTE,
    "crt": _CRT_PALETTE,
    "mono": _MONO_PALETTE,
}

# Precomputed background stars: (ux, uy, phase, tint_col)
_STARS = [
    (
        (((i * 131 + 17) % 1000) / 1000.0 - 0.5) * 3.8,
        (((i * 73 + 29) % 1000) / 1000.0 - 0.5) * 2.2,
        ((i * 19) % 100) / 14.0,
        231 if i % 5 == 0 else (195 if i % 3 == 0 else (229 if i % 7 == 0 else 146)),
    )
    for i in range(120)
]


def _disk_plasma(radius: float, angle: float, t: float, doppler_x: float) -> float:
    """Compute continuous relativistic plasma brightness in [0..1] for a disk point."""
    # Inner edge at r=1.05, outer fade by r=3.35.
    if radius < 1.02 or radius > 3.45:
        return 0.0

    # Smooth radial envelope (brightest near the ISCO inner stable orbit).
    inner_fade = min(1.0, (radius - 1.02) / 0.16)
    outer_fade = max(0.0, 1.0 - (radius - 1.15) / 2.25)
    radial = inner_fade * (outer_fade ** 1.35)

    # Keplerian differential rotation: inner rings whip around much faster than outer rings.
    omega = 2.6 / (radius ** 1.15)
    swirl_ang = angle + t * omega

    # Layered logarithmic spiral filaments for silky, organic plasma flow.
    s1 = 0.5 + 0.5 * math.sin(swirl_ang * 2.0 - math.log(radius) * 7.5)
    s2 = 0.5 + 0.5 * math.sin(swirl_ang * 5.0 - radius * 4.2 + t * 0.9)
    s3 = 0.5 + 0.5 * math.cos(swirl_ang * 3.0 + radius * 2.6 - t * 1.4)
    filaments = 0.36 + 0.36 * s1 + 0.18 * s2 + 0.10 * s3

    # Relativistic Doppler beaming: left side (approaching) is significantly brighter.
    doppler = 0.72 - 0.34 * max(-1.0, min(1.0, doppler_x / 2.2))

    # Hot inner ring boost right outside the event horizon.
    inner_boost = 0.35 * math.exp(-((radius - 1.16) * 4.2) ** 2)

    return min(1.0, (radial * filaments + inner_boost) * doppler)


def render_blackhole(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Render a full-screen continuous Gargantua-style pure-ASCII black hole."""
    w, h = canvas.width, canvas.height
    cx = w * 0.5
    cy = h * 0.5
    t = params.time if params.auto_spin else 1.8

    # Camera inclination tilt (default iconic Gargantua edge-on tilt; W/S tilts live!).
    tilt = max(0.14, min(0.88, 0.24 + params.rot_x * 0.25))
    inv_tilt = 1.0 / tilt
    # Gentle horizontal swirl offset from A/D keys.
    rot_off = params.rot_y

    # Scale so the full accretion disk fills ~85% of the screen cleanly.
    scale_y = min(h * 0.24, w * 0.115)
    scale_x = scale_y * 2.05  # Compensate for ~1:2 terminal character aspect ratio
    inv_sx = 1.0 / max(1.0, scale_x)
    inv_sy = 1.0 / max(1.0, scale_y)

    palette = _THEME_PALETTES.get(params.theme, _GARGANTUA_PALETTE)
    pal_max = len(palette) - 1
    ramp_len = len(PLASMA_RAMP) - 1

    # 1. Fill deep space background & gravitationally lensed twinkling starfield.
    for y in range(h):
        for x in range(w):
            canvas.put(x, y, " ", 0.0, 16, 16)

    for ux, uy, phase, s_col in _STARS:
        # Gravitational deflection: stars near the Einstein ring bend outward around the shadow!
        r_star = math.hypot(ux, uy)
        if r_star < 0.35:
            continue
        deflect = 0.52 / (r_star * r_star + 0.18)
        lx = ux * (1.0 + deflect)
        ly = uy * (1.0 + deflect)
        sx = int(cx + lx * scale_x)
        sy = int(cy + ly * scale_y)
        if 0 <= sx < w and 0 <= sy < h:
            tw = 0.5 + 0.5 * math.sin(t * 2.4 + phase)
            ch = "*" if tw > 0.88 else ("+" if tw > 0.62 else ".")
            canvas.put(sx, sy, ch, 0.35 + 0.55 * tw, s_col, 16)

    # 2. Continuous per-cell Gargantua ray-bent field (zero gaps, silky motion!).
    # Subtle breathing pulse on the photon ring.
    ring_pulse = 0.06 * math.sin(t * 3.1)

    for y in range(h):
        ny = (y - cy) * inv_sy
        ny_sq = ny * ny
        for x in range(w):
            nx = (x - cx) * inv_sx
            r = math.sqrt(nx * nx + ny_sq)

            # A. Front equatorial accretion disk (passes IN FRONT of the black hole shadow).
            # Deproject tilted disk coordinates: y_disk = ny / tilt.
            yd = ny * inv_tilt
            r_disk = math.sqrt(nx * nx + yd * yd)
            ang_disk = math.atan2(yd, nx) + rot_off

            front_lum = 0.0
            if yd >= -0.18:
                front_lum = _disk_plasma(r_disk, ang_disk, t, nx)
                # Softly feather the transition where the disk crosses behind the horizon.
                if yd < 0.12:
                    front_lum *= max(0.0, (yd + 0.18) / 0.30)

            # B. Gravitationally lensed halo (light from the FAR side of the disk bent
            #    over the top AND under the bottom of the event horizon!).
            lensed_lum = 0.0
            if 0.94 <= r <= 2.35:
                # Bend coordinates smoothly around the photon sphere.
                # Far-side disk maps into a warped circular arch hugging r ≈ 1.05..2.0.
                arch_r = 1.05 + (r - 0.96) * 1.45
                # Azimuth around the hole; top arch is slightly brighter than bottom secondary arch.
                arch_ang = math.atan2(-abs(ny) - 0.15, nx) + rot_off
                arch_weight = 0.96 if ny < 0 else 0.68
                # Fade cleanly where the equatorial front disk meets the arch.
                vertical_bias = min(1.0, abs(ny) / max(0.18, r * 0.42))
                lensed_lum = _disk_plasma(arch_r, arch_ang, t, nx) * arch_weight * (0.35 + 0.65 * vertical_bias)

            # C. Blazing thin photon ring right at the edge of the event horizon (r ≈ 1.0).
            photon_ring = 0.0
            if 0.88 <= r <= 1.24:
                ring_dist = abs(r - 1.00)
                ang_ring = math.atan2(ny, nx)
                hotspot = 0.85 + 0.15 * math.sin(ang_ring * 3.0 - t * 4.5)
                doppler_ring = 0.92 - 0.16 * (nx / max(0.2, r))
                photon_ring = math.exp(-((ring_dist * 12.5) ** 2)) * (0.95 + ring_pulse) * hotspot * doppler_ring

            # D. Pitch-black event horizon shadow (occludes background & lensed back,
            #    while the FRONT equatorial disk still shines right across its middle!).
            if r < 0.96:
                lum = front_lum
                if lum < 0.06:
                    # Pure pitch-black void inside the event horizon!
                    canvas.put(x, y, " ", 0.0, 16, 16)
                    continue
            else:
                # Combine front disk, lensed arches, and blazing photon ring.
                lum = max(front_lum, lensed_lum, photon_ring)
                # Additive hot overlap where front disk crosses the photon ring!
                if front_lum > 0.25 and photon_ring > 0.25:
                    lum = min(1.0, lum + 0.25)

            if lum > 0.055:
                ch = PLASMA_RAMP[min(ramp_len, max(1, int(lum * ramp_len)))]
                fg, bg = palette[min(pal_max, max(0, int(lum * pal_max)))]
                canvas.put(x, y, ch, lum, fg, bg)

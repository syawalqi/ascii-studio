"""Six pure-ASCII 3D and procedural animations."""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Callable

from canvas import AsciiCanvas, DONUT_RAMP, RenderParams
from snowy_night import render_snowy_night


def _light_dir(light_angle: float) -> tuple[float, float, float]:
    """Normalized 3D light vector (orbits horizontally as light_angle changes)."""
    lx = math.sin(light_angle) * 0.7
    ly = 0.65
    lz = -math.cos(light_angle) * 0.7 - 0.35
    inv_len = 1.0 / math.sqrt(lx * lx + ly * ly + lz * lz)
    return (lx * inv_len, ly * inv_len, lz * inv_len)


def _rotate_xyz(
    x: float,
    y: float,
    z: float,
    cos_a: float,
    sin_a: float,
    cos_b: float,
    sin_b: float,
    cos_c: float,
    sin_c: float,
) -> tuple[float, float, float]:
    """Rotate a 3D point or normal around X (A), Y (B), and Z (C)."""
    # Rotate around X
    y1 = y * cos_a - z * sin_a
    z1 = y * sin_a + z * cos_a
    x1 = x
    # Rotate around Y
    x2 = x1 * cos_b + z1 * sin_b
    z2 = -x1 * sin_b + z1 * cos_b
    y2 = y1
    # Rotate around Z
    x3 = x2 * cos_c - y2 * sin_c
    y3 = x2 * sin_c + y2 * cos_c
    return (x3, y3, z2)


def _ramp_char(lum: float, ramp: str = DONUT_RAMP) -> tuple[str, float]:
    val = max(0.0, min(0.999, lum))
    return (ramp[int(val * len(ramp))], val)


# =====================================================================
# 1. CLASSIC SPINNING 3D DONUT (TORUS)
# =====================================================================

def render_donut(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Classic donut.c 3D spinning torus with surface-normal lighting."""
    w, h = canvas.width, canvas.height
    cx, cy = w * 0.5, h * 0.5
    scale = min(w * 0.52, h * 1.05)

    r1 = 1.0   # Tube radius
    r2 = 2.15  # Ring radius
    k2 = 5.4   # Distance from viewer

    ax = params.rot_x + (params.time * 1.15 if params.auto_spin else 0.0)
    ay = params.rot_y + (params.time * 0.55 if params.auto_spin else 0.0)
    az = params.rot_z + (params.time * 0.72 if params.auto_spin else 0.0)
    ca, sa = math.cos(ax), math.sin(ax)
    cb, sb = math.cos(ay), math.sin(ay)
    cc, sc = math.cos(az), math.sin(az)
    lx, ly, lz = _light_dir(params.light_angle)

    theta_steps = 80
    phi_steps = 160
    two_pi = 2.0 * math.pi

    for i in range(theta_steps):
        theta = i * two_pi / theta_steps
        ct, st = math.cos(theta), math.sin(theta)
        circle_x = r2 + r1 * ct
        circle_y = r1 * st

        for j in range(phi_steps):
            phi = j * two_pi / phi_steps
            cp, sp = math.cos(phi), math.sin(phi)

            # 3D position on torus
            x0 = circle_x * cp
            y0 = circle_y
            z0 = circle_x * sp

            # Outward surface normal
            nx0 = ct * cp
            ny0 = st
            nz0 = ct * sp

            x, y, z = _rotate_xyz(x0, y0, z0, ca, sa, cb, sb, cc, sc)
            nx, ny, nz = _rotate_xyz(nx0, ny0, nz0, ca, sa, cb, sb, cc, sc)

            z_cam = z + k2
            if z_cam <= 0.2:
                continue
            inv_z = 1.0 / z_cam
            # Multiply X by 2.0 to compensate for terminal character aspect ratio (~1:2).
            sx = int(cx + scale * 2.0 * x * inv_z)
            sy = int(cy - scale * y * inv_z)

            lum = nx * lx + ny * ly + nz * lz
            ch, intens = _ramp_char(lum * 0.85 + 0.15)
            canvas.plot_z(sx, sy, inv_z, ch, intens)


# =====================================================================
# 2. SOLID SHADED SPINNING 3D CUBE
# =====================================================================

def render_cube(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Solid 3D cube with per-face surface normals and highlighted edges."""
    w, h = canvas.width, canvas.height
    cx, cy = w * 0.5, h * 0.5
    scale = min(w * 0.48, h * 0.96)
    k2 = 4.6

    ax = params.rot_x + (params.time * 0.85 if params.auto_spin else 0.0)
    ay = params.rot_y + (params.time * 1.15 if params.auto_spin else 0.0)
    az = params.rot_z + (params.time * 0.45 if params.auto_spin else 0.0)
    ca, sa = math.cos(ax), math.sin(ax)
    cb, sb = math.cos(ay), math.sin(ay)
    cc, sc = math.cos(az), math.sin(az)
    lx, ly, lz = _light_dir(params.light_angle)

    faces = [
        # (u_axis, v_axis, normal, face_char_hint)
        ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        ((1, 0, 0), (0, 1, 0), (0, 0, -1)),
        ((0, 0, 1), (0, 1, 0), (1, 0, 0)),
        ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
        ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
        ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    ]

    half = 1.25
    steps = 30
    step_val = (2.0 * half) / (steps - 1)

    for u_ax, v_ax, n_ax in faces:
        nx, ny, nz = _rotate_xyz(n_ax[0], n_ax[1], n_ax[2], ca, sa, cb, sb, cc, sc)
        base_lum = nx * lx + ny * ly + nz * lz
        face_ch, face_int = _ramp_char(base_lum * 0.85 + 0.18)

        for iu in range(steps):
            u = -half + iu * step_val
            on_u_edge = iu in (0, steps - 1)
            for iv in range(steps):
                v = -half + iv * step_val
                on_v_edge = iv in (0, steps - 1)

                x0 = n_ax[0] * half + u_ax[0] * u + v_ax[0] * v
                y0 = n_ax[1] * half + u_ax[1] * u + v_ax[1] * v
                z0 = n_ax[2] * half + u_ax[2] * u + v_ax[2] * v

                x, y, z = _rotate_xyz(x0, y0, z0, ca, sa, cb, sb, cc, sc)
                z_cam = z + k2
                if z_cam <= 0.2:
                    continue
                inv_z = 1.0 / z_cam
                sx = int(cx + scale * 2.0 * x * inv_z)
                sy = int(cy - scale * y * inv_z)

                if on_u_edge and on_v_edge:
                    canvas.plot_z(sx, sy, inv_z + 0.002, "+", min(1.0, face_int + 0.3))
                elif on_u_edge or on_v_edge:
                    canvas.plot_z(sx, sy, inv_z + 0.001, "#", min(1.0, face_int + 0.18))
                else:
                    canvas.plot_z(sx, sy, inv_z, face_ch, face_int)


# =====================================================================
# 3. 3D TREFOIL KNOT (SWEPT MATHEMATICAL TUBE)
# =====================================================================

def _trefoil_point(t: float) -> tuple[float, float, float]:
    x = math.sin(t) + 2.0 * math.sin(2.0 * t)
    y = math.cos(t) - 2.0 * math.cos(2.0 * t)
    z = -math.sin(3.0 * t)
    return (x * 0.58, y * 0.58, z * 0.68)


def _precompute_trefoil(u_steps: int = 120, v_steps: int = 18, tube_r: float = 0.34) -> list[tuple[float, float, float, float, float, float]]:
    """Precompute (x, y, z, nx, ny, nz) vertices on a 3D trefoil knot tube."""
    verts: list[tuple[float, float, float, float, float, float]] = []
    two_pi = 2.0 * math.pi
    eps = 0.002

    for i in range(u_steps):
        t = i * two_pi / u_steps
        px, py, pz = _trefoil_point(t)
        p2x, p2y, p2z = _trefoil_point(t + eps)
        # Tangent vector
        tx, ty, tz = p2x - px, p2y - py, p2z - pz
        t_len = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
        tx, ty, tz = tx / t_len, ty / t_len, tz / t_len

        # Stable perpendicular frame (N, B)
        upx, upy, upz = (0.0, 0.0, 1.0) if abs(tz) < 0.9 else (1.0, 0.0, 0.0)
        bx = ty * upz - tz * upy
        by = tz * upx - tx * upz
        bz = tx * upy - ty * upx
        b_len = math.sqrt(bx * bx + by * by + bz * bz) or 1.0
        bx, by, bz = bx / b_len, by / b_len, bz / b_len

        nx_f = by * tz - bz * ty
        ny_f = bz * tx - bx * tz
        nz_f = bx * ty - by * tx

        for j in range(v_steps):
            a = j * two_pi / v_steps
            ca, sa = math.cos(a), math.sin(a)
            nx = nx_f * ca + bx * sa
            ny = ny_f * ca + by * sa
            nz = nz_f * ca + bz * sa
            verts.append((px + nx * tube_r, py + ny * tube_r, pz + nz * tube_r, nx, ny, nz))

    return verts


_TREFOIL_VERTS = _precompute_trefoil()


def render_knot(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Spinning 3D trefoil knot tube with smooth ASCII shading."""
    w, h = canvas.width, canvas.height
    cx, cy = w * 0.5, h * 0.5
    scale = min(w * 0.50, h * 1.02)
    k2 = 5.2

    ax = params.rot_x + (params.time * 0.75 if params.auto_spin else 0.0)
    ay = params.rot_y + (params.time * 1.05 if params.auto_spin else 0.0)
    az = params.rot_z + (params.time * 0.35 if params.auto_spin else 0.0)
    ca, sa = math.cos(ax), math.sin(ax)
    cb, sb = math.cos(ay), math.sin(ay)
    cc, sc = math.cos(az), math.sin(az)
    lx, ly, lz = _light_dir(params.light_angle)

    for x0, y0, z0, nx0, ny0, nz0 in _TREFOIL_VERTS:
        x, y, z = _rotate_xyz(x0, y0, z0, ca, sa, cb, sb, cc, sc)
        nx, ny, nz = _rotate_xyz(nx0, ny0, nz0, ca, sa, cb, sb, cc, sc)
        z_cam = z + k2
        if z_cam <= 0.2:
            continue
        inv_z = 1.0 / z_cam
        sx = int(cx + scale * 2.0 * x * inv_z)
        sy = int(cy - scale * y * inv_z)
        lum = nx * lx + ny * ly + nz * lz
        ch, intens = _ramp_char(lum * 0.85 + 0.16)
        canvas.plot_z(sx, sy, inv_z, ch, intens)


# =====================================================================
# 4. SWIRLING BLACK HOLE & ACCRETION DISK
# =====================================================================

_STARS = [
    ((i * 73 % 997) / 997.0, (i * 199 % 991) / 991.0, (i * 37 % 100) / 100.0)
    for i in range(75)
]


def render_blackhole(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Swirling relativistic accretion disk, lensed photon ring, and starfield."""
    w, h = canvas.width, canvas.height
    cx, cy = w * 0.5, h * 0.5
    t = params.time
    tilt = 0.32 + 0.18 * math.sin(params.rot_x)
    disk_scale = min(w * 0.42, h * 0.86)
    horizon_r = disk_scale * 0.24

    # 1. Background twinkling starfield.
    for sx_n, sy_n, phase in _STARS:
        sx = int(sx_n * w)
        sy = int(sy_n * h)
        twinkle = 0.5 + 0.5 * math.sin(t * 2.6 + phase * 20.0)
        ch = "*" if twinkle > 0.88 else ("+" if twinkle > 0.65 else ".")
        canvas.plot_z(sx, sy, 0.01, ch, 0.25 + 0.55 * twinkle)

    # 2. Event horizon shadow sphere (occludes stars & back of disk).
    hr_x = int(horizon_r * 2.0)
    hr_y = int(horizon_r)
    for dy in range(-hr_y - 1, hr_y + 2):
        for dx in range(-hr_x - 1, hr_x + 2):
            nx = dx / max(1.0, horizon_r * 2.0)
            ny = dy / max(1.0, horizon_r)
            d = math.hypot(nx, ny)
            if d < 0.94:
                canvas.plot_z(int(cx + dx), int(cy + dy), 0.20, " ", 0.0)
            elif d <= 1.10:
                # Bright photon ring right around the event horizon.
                shimmer = 0.75 + 0.25 * math.sin(math.atan2(ny, nx) * 5.0 - t * 4.0)
                ch = "@" if shimmer > 0.85 else ("#" if shimmer > 0.6 else "*")
                canvas.plot_z(int(cx + dx), int(cy + dy), 0.21, ch, shimmer)

    # 3. Swirling 3D accretion disk + gravitational-lensing upper/lower arcs.
    rings = 26
    ang_steps = 110
    two_pi = 2.0 * math.pi
    for r_i in range(rings):
        frac = r_i / (rings - 1)
        radius = horizon_r * (1.22 + frac * 2.4)
        # Inner orbits spin faster (Keplerian velocity).
        spin_speed = (1.8 / (0.35 + frac)) * (1.0 if params.auto_spin else 0.0)
        for a_i in range(ang_steps):
            ang = a_i * two_pi / ang_steps + t * spin_speed + params.rot_y
            ca, sa = math.cos(ang), math.sin(ang)

            # Spiral plasma density streaks.
            spiral = 0.5 + 0.5 * math.sin(ang * 3.0 - frac * 11.0 + t * 2.0)
            # Doppler beaming: left side moving toward viewer is brighter.
            doppler = 0.65 - 0.35 * ca
            lum = max(0.05, min(0.99, (1.0 - frac * 0.65) * (0.45 + 0.55 * spiral) * (0.7 + 0.55 * doppler)))
            ch, intens = _ramp_char(lum)

            # Main tilted equatorial disk.
            sx = int(cx + ca * radius * 2.0)
            sy = int(cy + sa * radius * tilt)
            depth = 0.25 + sa * 0.12  # Front (sa > 0) draws over horizon; back hides behind.
            canvas.plot_z(sx, sy, depth, ch, intens)

            # Gravitationally lensed image of the back of the disk bending over & under the hole.
            if sa < -0.05 and frac < 0.72:
                bend = (-sa) * (1.0 - frac * 0.55)
                arc_r = horizon_r * (1.08 + frac * 0.75)
                lx_s = int(cx + ca * arc_r * 2.0)
                ly_top = int(cy - bend * arc_r * 1.15)
                ly_bot = int(cy + bend * arc_r * 0.92)
                canvas.plot_z(lx_s, ly_top, 0.22, ch, intens * 0.9)
                canvas.plot_z(lx_s, ly_bot, 0.22, ch, intens * 0.68)


# =====================================================================
# 5. 3D PERSPECTIVE OCEAN WAVES
# =====================================================================

def render_ocean(canvas: AsciiCanvas, params: RenderParams) -> None:
    """3D perspective rolling interference wave surface."""
    w, h = canvas.width, canvas.height
    t = params.time * (1.5 if params.auto_spin else 0.0)
    cx = w * 0.5
    horizon = h * 0.26 + params.rot_x * 4.0

    # Faint horizon glow.
    hy = int(max(1, min(h - 2, horizon)))
    for x in range(w):
        canvas.put(x, hy, "-" if x % 2 == 0 else ".", 0.25)

    # Sample 3D wave grid from back to front.
    z_steps = 44
    x_steps = 92
    for iz in range(z_steps):
        z = 1.6 + (z_steps - 1 - iz) * 0.24
        inv_z = 1.0 / z
        for ix in range(x_steps):
            wx = ((ix / (x_steps - 1)) - 0.5) * 14.0 + params.rot_y * 2.0
            wz = z - t * 1.35
            # Overlapping circular + directional wave ripples.
            r_dist = math.hypot(wx * 0.7, wz * 0.7)
            wave = (
                0.55 * math.sin(wx * 0.85 + t * 1.6) * math.cos(wz * 0.75)
                + 0.45 * math.sin(r_dist * 1.4 - t * 2.4)
            )
            sx = int(cx + (wx * inv_z) * w * 0.62)
            sy = int(horizon + ((2.2 - wave) * inv_z) * h * 1.05)

            crest = (wave + 1.0) * 0.5
            depth_fade = max(0.12, min(1.0, 2.2 / z))
            lum = crest * depth_fade
            ch, intens = _ramp_char(lum, " .~-=+*#%@")
            canvas.plot_z(sx, sy, inv_z, ch, intens)


# =====================================================================
# 6. CELLULAR-AUTOMATA ASCII FIRE
# =====================================================================

class _FireSim:
    def __init__(self) -> None:
        self.w = 0
        self.h = 0
        self.heat: list[float] = []
        self.rng = random.Random(1337)

    def ensure_size(self, w: int, h: int) -> None:
        if self.w != w or self.h != h:
            self.w = w
            self.h = h
            self.heat = [0.0] * (w * h)

    def step(self, canvas: AsciiCanvas, params: RenderParams) -> None:
        w, h = canvas.width, canvas.height
        self.ensure_size(w, h)
        heat = self.heat
        rng = self.rng
        wind = int(round(max(-1.0, min(1.0, math.sin(params.rot_y)))))

        # Seed glowing ember bed along the bottom row.
        base = (h - 1) * w
        for x in range(w):
            wave = 0.65 + 0.35 * math.sin(x * 0.18 + params.time * 4.0)
            heat[base + x] = min(1.0, max(0.0, wave * rng.uniform(0.72, 1.15)))

        # Propagate heat upward with random cooling and slight horizontal flicker.
        for y in range(h - 1):
            row_off = y * w
            below_off = (y + 1) * w
            below2_off = min(h - 1, y + 2) * w
            for x in range(w):
                src_x = (x + wind + rng.randint(-1, 1)) % w
                avg = (
                    heat[below_off + src_x] * 0.55
                    + heat[below_off + x] * 0.25
                    + heat[below2_off + src_x] * 0.20
                )
                cool = rng.uniform(0.015, 0.065) * (1.25 - 0.35 * (y / max(1, h)))
                val = avg - cool
                heat[row_off + x] = 0.0 if val < 0.0 else (1.0 if val > 1.0 else val)

        ramp = " .:-=+*#%@"
        r_len = len(ramp)
        for y in range(h):
            row_off = y * w
            for x in range(w):
                v = heat[row_off + x]
                if v > 0.06:
                    ch = ramp[min(r_len - 1, int(v * r_len))]
                    canvas.put(x, y, ch, v)


_FIRE_SIM = _FireSim()


def render_fire(canvas: AsciiCanvas, params: RenderParams) -> None:
    """Rising cellular-automata ASCII campfire."""
    _FIRE_SIM.step(canvas, params)


@dataclass(frozen=True)
class SceneSpec:
    id: str
    title: str
    default_theme: str
    render: Callable[[AsciiCanvas, RenderParams], None]


SCENES: list[SceneSpec] = [
    SceneSpec("snowy", "SNOWY NIGHT", "amber", render_snowy_night),
    SceneSpec("donut", "3D DONUT", "crt", render_donut),
    SceneSpec("cube", "3D CUBE", "amber", render_cube),
    SceneSpec("knot", "TREFOIL KNOT", "cyber", render_knot),
    SceneSpec("blackhole", "BLACK HOLE", "amber", render_blackhole),
    SceneSpec("ocean", "3D OCEAN", "cyber", render_ocean),
    SceneSpec("fire", "ASCII FIRE", "fire", render_fire),
]

SCENES_BY_ID: dict[str, SceneSpec] = {s.id: s for s in SCENES}

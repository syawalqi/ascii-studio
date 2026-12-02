# ASCII Studio

A zero-dependency, 100% pure-ASCII 3D and procedural animation showcase in Python (`.,-~:;=!*#$@` — no pixel blocks).

## Run

```bash
python3 run.py
```

Jump straight into a specific scene or print a single preview frame:

```bash
python3 run.py --scene knot
python3 run.py --scene blackhole
python3 run.py --scene donut --preview --plain
```

## Scenes

1. **`donut`** — Classic `donut.c` spinning 3D torus with surface-normal lighting and z-buffer.
2. **`cube`** — Solid shaded spinning 3D cube with per-face lighting and edge highlights.
3. **`knot`** — Spinning 3D mathematical trefoil knot (swept Frenet tube).
4. **`blackhole`** — Swirling accretion disk, gravitational-lensing arcs, photon ring, and twinkling starfield.
5. **`ocean`** — 3D perspective rolling interference wave surface.
6. **`fire`** — Cellular-automata rising ASCII campfire.

## Controls

| Key | Action |
| --- | --- |
| `1`–`6` or `Tab` | Switch scene |
| `W/A/S/D` or Arrows | Tilt / rotate object (or adjust wind/camera) |
| `Space` | Toggle auto-spin |
| `L` | Orbit 3D light source |
| `C` | Cycle retro terminal color theme (Mono, CRT Green, Amber, Cyber, Fire) |
| `+` / `-` | Speed up / slow down |
| `Q` or `Esc` | Quit |

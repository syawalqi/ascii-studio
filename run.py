#!/usr/bin/env python3
"""Interactive pure-ASCII 3D & procedural animation studio."""

from __future__ import annotations

import argparse
import os
import random
import select
import shutil
import sys
import termios
import time
import tty

from canvas import AsciiCanvas, RenderParams, THEMES, THEME_ORDER
from scenes import SCENES, SCENES_BY_ID
from screensaver import run_screensaver_60fps


def _read_keys() -> list[str]:
    fd = sys.stdin.fileno()
    buf = bytearray()
    while select.select([fd], [], [], 0.0)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        buf.extend(chunk)

    keys: list[str] = []
    i = 0
    n = len(buf)
    while i < n:
        b = buf[i]
        if b == 27:
            if i + 2 < n and buf[i + 1] == 91:
                code = chr(buf[i + 2])
                if code == "A":
                    keys.append("UP")
                elif code == "B":
                    keys.append("DOWN")
                elif code == "C":
                    keys.append("RIGHT")
                elif code == "D":
                    keys.append("LEFT")
                i += 3
            else:
                keys.append("ESC")
                i += 1
        elif b == 3:
            keys.append("CTRL_C")
            i += 1
        else:
            keys.append(chr(b))
            i += 1
    return keys


def _format_hud(scene_idx: int, params: RenderParams) -> str:
    tabs = " ".join(
        f"[{i+1}:{s.title}]" if i == scene_idx else f" {i+1}:{s.title} "
        for i, s in enumerate(SCENES)
    )
    theme_name = THEMES[params.theme][0]
    spin = "AUTO" if params.auto_spin else "MANUAL"
    return (
        f" {tabs} | {theme_name} | {spin} {params.speed:.1f}x | "
        f"[1-9] Scene [WASD] Tilt [L] Light [C] Color [Space] Spin [+/-] Speed [Q] Quit"
    )


def _run_interactive(start_scene_idx: int, theme_override: str | None) -> None:
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)

    sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")
    sys.stdout.flush()

    try:
        tty.setraw(fd)
        scene_idx = start_scene_idx
        params = RenderParams(theme=theme_override or SCENES[scene_idx].default_theme)
        target_dt = 1.0 / 30.0
        last_time = time.monotonic()

        while True:
            now = time.monotonic()
            dt = min(0.1, max(0.005, now - last_time))
            last_time = now

            for key in _read_keys():
                if key in ("ESC", "CTRL_C", "q", "Q"):
                    return
                if key in ("1", "2", "3", "4", "5", "6", "7", "8", "9"):
                    idx = int(key) - 1
                    if idx < len(SCENES):
                        scene_idx = idx
                        if theme_override is None:
                            params.theme = SCENES[scene_idx].default_theme
                elif key == "\t":
                    scene_idx = (scene_idx + 1) % len(SCENES)
                    if theme_override is None:
                        params.theme = SCENES[scene_idx].default_theme
                elif key in ("w", "W", "UP"):
                    params.rot_x -= 0.16
                elif key in ("s", "S", "DOWN"):
                    params.rot_x += 0.16
                elif key in ("a", "A", "LEFT"):
                    params.rot_y -= 0.16
                elif key in ("d", "D", "RIGHT"):
                    params.rot_y += 0.16
                elif key == " ":
                    params.auto_spin = not params.auto_spin
                elif key in ("l", "L"):
                    params.light_angle += 0.45
                elif key in ("c", "C"):
                    cur = THEME_ORDER.index(params.theme)
                    params.theme = THEME_ORDER[(cur + 1) % len(THEME_ORDER)]
                    theme_override = params.theme
                elif key in ("+", "="):
                    params.speed = min(3.0, round(params.speed + 0.25, 2))
                elif key in ("-", "_"):
                    params.speed = max(0.25, round(params.speed - 0.25, 2))

            params.time += dt * params.speed

            term = shutil.get_terminal_size((100, 32))
            w = max(40, term.columns)
            h = max(15, term.lines - 1)
            canvas = AsciiCanvas(w, h)
            SCENES[scene_idx].render(canvas, params)
            hud = _format_hud(scene_idx, params)
            sys.stdout.write(canvas.to_ansi(params.theme, hud_line=hud))
            sys.stdout.flush()

            elapsed = time.monotonic() - now
            sleep_time = target_dt - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()


def _run_screensaver(scene_ids: list[str], cycle_seconds: float) -> None:
    """HUD-less fullscreen screensaver cycling only the chosen scenes; exits on any key."""
    specs = [SCENES_BY_ID[sid] for sid in scene_ids if sid in SCENES_BY_ID]
    if not specs:
        specs = [SCENES_BY_ID["jellyfish"], SCENES_BY_ID["blackhole"]]

    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)

    # Pure black background, alternate screen buffer, hide cursor.
    sys.stdout.write("\x1b]11;rgb:00/00/00\x07\x1b[?1049h\x1b[?25l\x1b[2J")
    sys.stdout.flush()

    try:
        tty.setraw(fd)
        idx = random.randrange(len(specs))
        cycle_elapsed = 0.0
        target_dt = 1.0 / 24.0
        last_time = time.monotonic()

        # Use blue quasar palette for blackhole in screensaver mode.
        def _theme_for(spec_id: str) -> str:
            return "cyber" if spec_id == "blackhole" else SCENES_BY_ID[spec_id].default_theme

        params = RenderParams(theme=_theme_for(specs[idx].id))

        while True:
            now = time.monotonic()
            dt = min(0.1, max(0.005, now - last_time))
            last_time = now

            # Exit immediately on ANY keypress.
            if _read_keys():
                return

            params.time += dt
            cycle_elapsed += dt
            if len(specs) > 1 and cycle_elapsed >= cycle_seconds:
                cycle_elapsed = 0.0
                idx = (idx + 1) % len(specs)
                params.theme = _theme_for(specs[idx].id)

            term = shutil.get_terminal_size((100, 32))
            canvas = AsciiCanvas(max(40, term.columns), max(16, term.lines))
            specs[idx].render(canvas, params)
            sys.stdout.write(canvas.to_ansi(params.theme, hud_line=""))
            sys.stdout.flush()

            elapsed = time.monotonic() - now
            sleep_time = target_dt - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="ASCII Studio — pure-ASCII 3D & procedural animations")
    parser.add_argument(
        "--scene",
        choices=[s.id for s in SCENES],
        default="aurora",
        help="Starting scene (default: aurora)",
    )
    parser.add_argument(
        "--theme",
        choices=THEME_ORDER,
        default=None,
        help="Color theme override (default: per-scene theme)",
    )
    parser.add_argument(
        "--screensaver",
        action="store_true",
        help="Run HUD-less fullscreen screensaver (exits on any keypress)",
    )
    parser.add_argument(
        "--screensaver-scenes",
        default="jellyfish,blackhole",
        help="Comma-separated scenes for --screensaver (default: jellyfish,blackhole)",
    )
    parser.add_argument(
        "--cycle-seconds",
        type=float,
        default=20.0,
        help="Seconds between scene switches in --screensaver mode",
    )
    parser.add_argument("--preview", action="store_true", help="Render one frame to stdout and exit")
    parser.add_argument("--plain", action="store_true", help="With --preview, print plain uncolored ASCII")
    parser.add_argument("--time", type=float, default=1.2, help="Time offset for --preview")
    parser.add_argument("--width", type=int, default=84, help="Preview width")
    parser.add_argument("--height", type=int, default=28, help="Preview height")
    args = parser.parse_args()

    if args.screensaver:
        scene_ids = [s.strip() for s in args.screensaver_scenes.split(",") if s.strip()]
        run_screensaver_60fps(scene_ids, hold_seconds=max(3.0, args.cycle_seconds))
        return

    scene_idx = next(i for i, s in enumerate(SCENES) if s.id == args.scene)

    if args.preview:
        spec = SCENES_BY_ID[args.scene]
        params = RenderParams(time=args.time, theme=args.theme or spec.default_theme)
        canvas = AsciiCanvas(args.width, args.height)
        # Warm up fire simulation if previewing fire.
        steps = 25 if args.scene == "fire" else 1
        for step_i in range(steps):
            canvas.clear()
            params.time = args.time + step_i * 0.05
            spec.render(canvas, params)
        print(canvas.to_plain_text() if args.plain else canvas.to_ansi(params.theme))
        return

    _run_interactive(scene_idx, args.theme)


if __name__ == "__main__":
    main()

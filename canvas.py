"""Pure-ASCII canvas with z-buffer and retro terminal color themes."""

from __future__ import annotations

from dataclasses import dataclass

# Classic 12-level ASCII luminance ramp from Andy Sloane's donut.c.
DONUT_RAMP = ".,-~:;=!*#$@"

# Color themes: each maps normalized intensity [0..1] to an ANSI 256-color foreground code.
THEMES: dict[str, tuple[str, list[int]]] = {
    "mono": ("MONO", [240, 244, 248, 252, 255]),
    "crt": ("CRT GREEN", [22, 28, 34, 40, 46, 82, 120]),
    "amber": ("AMBER", [58, 94, 130, 172, 214, 220, 229]),
    "cyber": ("CYBER", [54, 55, 92, 129, 45, 51, 159]),
    "fire": ("FIRE", [52, 88, 124, 160, 196, 202, 208, 214, 220, 226, 231]),
}
THEME_ORDER = list(THEMES.keys())


@dataclass
class RenderParams:
    time: float = 0.0
    rot_x: float = 0.0
    rot_y: float = 0.0
    rot_z: float = 0.0
    light_angle: float = 0.0
    speed: float = 1.0
    auto_spin: bool = True
    theme: str = "crt"


class AsciiCanvas:
    """2D pure-ASCII character buffer with z-buffer and per-cell intensity."""

    def __init__(self, width: int, height: int) -> None:
        self.width = max(32, width)
        self.height = max(14, height)
        self.size = self.width * self.height
        self.chars: list[str] = [" "] * self.size
        self.zbuf: list[float] = [-1e9] * self.size
        self.intensity: list[float] = [0.0] * self.size
        self.colors: list[int] = [-1] * self.size  # Optional explicit ANSI 256-color fg (-1 = use theme)
        self.bg_colors: list[int] = [-1] * self.size  # Optional explicit ANSI 256-color bg (-1 = default)

    def clear(self) -> None:
        self.chars = [" "] * self.size
        self.zbuf = [-1e9] * self.size
        self.intensity = [0.0] * self.size
        self.colors = [-1] * self.size
        self.bg_colors = [-1] * self.size

    def put(self, x: int, y: int, ch: str, intensity: float = 0.7, color: int = -1, bg: int = -1) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = y * self.width + x
            self.chars[idx] = ch
            self.intensity[idx] = intensity
            self.colors[idx] = color
            self.bg_colors[idx] = bg

    def plot_z(
        self,
        x: int,
        y: int,
        inv_z: float,
        ch: str,
        intensity: float,
        color: int = -1,
        bg: int = -1,
    ) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = y * self.width + x
            if inv_z > self.zbuf[idx]:
                self.zbuf[idx] = inv_z
                self.chars[idx] = ch
                self.intensity[idx] = intensity
                self.colors[idx] = color
                self.bg_colors[idx] = bg

    def to_plain_text(self) -> str:
        w = self.width
        return "\n".join("".join(self.chars[y * w : (y + 1) * w]) for y in range(self.height))

    def to_ansi(self, theme_key: str, hud_line: str = "") -> str:
        """Render the pure-ASCII buffer with optional 256-color tinting."""
        _, palette = THEMES.get(theme_key, THEMES["mono"])
        p_max = len(palette) - 1
        w = self.width
        chars = self.chars
        intens = self.intensity
        colors = self.colors
        bg_colors = self.bg_colors

        out: list[str] = ["\x1b[H"]
        for y in range(self.height):
            row_start = y * w
            last_fg = -2
            last_bg = -2
            parts: list[str] = []
            for x in range(w):
                idx = row_start + x
                ch = chars[idx]
                bg = bg_colors[idx]
                if bg != last_bg:
                    parts.append("\x1b[49m" if bg < 0 else f"\x1b[48;5;{bg}m")
                    last_bg = bg
                if ch == " ":
                    parts.append(" ")
                    continue
                explicit = colors[idx]
                if explicit >= 0:
                    fg = explicit
                else:
                    val = intens[idx]
                    ci = 0 if val <= 0.0 else (p_max if val >= 1.0 else int(val * p_max))
                    fg = palette[ci]
                if fg != last_fg:
                    parts.append(f"\x1b[38;5;{fg}m")
                    last_fg = fg
                parts.append(ch)
            parts.append("\x1b[0m")
            out.append("".join(parts))

        if hud_line:
            hud_trimmed = hud_line[:w].ljust(w)
            out.append(f"\x1b[38;5;250m\x1b[48;5;235m{hud_trimmed}\x1b[0m")

        return "\r\n".join(out)

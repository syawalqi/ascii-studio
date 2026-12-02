"""Headless verification tests for ASCII Studio."""

from __future__ import annotations

import unittest

from canvas import AsciiCanvas, RenderParams
from scenes import SCENES


class TestAsciiStudio(unittest.TestCase):
    def test_all_scenes_render_non_empty_pure_ascii(self) -> None:
        for spec in SCENES:
            canvas = AsciiCanvas(80, 26)
            params = RenderParams(time=1.35, theme=spec.default_theme)
            steps = 15 if spec.id == "fire" else 1
            for s in range(steps):
                canvas.clear()
                params.time = 1.35 + s * 0.05
                spec.render(canvas, params)

            plain = canvas.to_plain_text()
            non_space = [ch for ch in plain if ch not in (" ", "\n")]
            self.assertGreater(len(non_space), 60, f"Scene {spec.id} drew too few characters")
            # Ensure 100% pure 7-bit ASCII (no Unicode block pixels).
            self.assertTrue(all(ord(ch) < 128 for ch in plain), f"Scene {spec.id} emitted non-ASCII")

            ansi = canvas.to_ansi(params.theme, hud_line=f" {spec.title}")
            self.assertIn(spec.title, ansi)


if __name__ == "__main__":
    unittest.main()

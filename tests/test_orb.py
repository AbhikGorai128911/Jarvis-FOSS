"""Unit and headless tests for the half-block orby orb."""

from __future__ import annotations

import asyncio
import unittest

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.orb import (
    DEFAULT_ORB_MODE,
    ORB_DEFAULT_SCALE,
    ORB_FALLBACK_BG,
    ORB_MODES,
    ORBY_CYAN,
    ORBY_HUD,
    ORBY_MINT,
    ORBY_RING,
    fit_orb_canvas,
    mode_index,
    mode_state,
    normalize_orb_mode,
    orb_bounds,
    orb_extent,
    orb_palette,
    orb_preferred_scale,
    orb_state_transform,
    render_orb_grid,
    render_px,
)
from jarvis_foss.tui.widgets import (
    ORB_FRAME_INTERVAL,
    ORB_THINKING_FRAME_INTERVAL,
    Orb,
)
from tests.fake_platform import FakePlatform


EXPECTED_MODES = (
    "Breathe",
    "Orbit",
    "Counter",
    "Pendulum",
    "Snap",
    "Radar",
    "Ripple",
    "Morph",
    "Glitch",
    "Float",
)


class TestOrbMaths(unittest.TestCase):
    def test_ten_modes_in_fixed_order_with_breathe_default(self):
        self.assertEqual(ORB_MODES, EXPECTED_MODES)
        self.assertEqual(len(ORB_MODES), 10)
        self.assertEqual(DEFAULT_ORB_MODE, "Breathe")

    def test_unknown_or_bad_mode_falls_back_to_breathe(self):
        for value in (None, "", "Nope", 3, True, [], {}):
            with self.subTest(value=value):
                self.assertEqual(normalize_orb_mode(value), "Breathe")
        for mode in EXPECTED_MODES:
            self.assertEqual(normalize_orb_mode(mode), mode)
        self.assertEqual(mode_index("Radar"), 5)
        self.assertEqual(mode_index("Nope"), 0)
        self.assertEqual(mode_index(12), 0)

    def test_palette_uses_app_background_and_orby_colours(self):
        self.assertEqual(orb_palette("#0b0d10")[0], (11, 13, 16))
        self.assertEqual(orb_palette((1, 2, 3))[0], (1, 2, 3))
        pal = orb_palette("#0b0d10")
        self.assertEqual(
            pal[1:], (ORBY_CYAN, ORBY_MINT, ORBY_RING, ORBY_HUD)
        )
        self.assertEqual(ORB_FALLBACK_BG, (11, 13, 16))

    def test_default_scale_matches_orby_68_percent(self):
        self.assertEqual(ORB_DEFAULT_SCALE, 0.68)
        # orby.py: min(gw, gh) * 0.145 * scale, with gh = (rows-1)*2.
        expected = min(40, (20 - 1) * 2) * 0.145 * 0.68
        self.assertAlmostEqual(orb_preferred_scale(40, 20), expected)
        self.assertAlmostEqual(
            orb_preferred_scale(56, 20), expected
        )

    def test_each_mode_has_maths_and_changes_over_time(self):
        s = orb_preferred_scale(40, 20)
        for mode in ORB_MODES:
            with self.subTest(mode=mode):
                samples = [
                    mode_state(mode, t, s, 40, 40)
                    for t in (0.0, 0.7, 2.1, 4.4)
                ]
                self.assertTrue(
                    all(isinstance(state, dict) for state in samples)
                )
                self.assertGreater(
                    len({repr(sorted(state.items())) for state in samples}),
                    1,
                    f"{mode} did not animate",
                )
                self.assertEqual(
                    mode_state(mode, 1.3, s, 40, 40),
                    mode_state(mode, 1.3, s, 40, 40),
                )

    def test_fit_canvas_matches_preferred_scale_and_fits_screen(self):
        preferred = orb_preferred_scale(40, 20)
        # On a phone the orb starts centred on the banner, leaving about
        # twelve rows above the centre for the full-size orb.
        s, cols, rows = fit_orb_canvas("Breathe", preferred, 38, 12)
        self.assertLessEqual(s, preferred + 1e-9)
        self.assertLessEqual(cols, 38)
        self.assertLessEqual(rows, 12)
        # Default on a phone is roughly 24 x 12 cells, not a tiny dot.
        self.assertGreaterEqual(cols, 20)
        self.assertGreaterEqual(rows, 10)
        self.assertLessEqual(cols, 30)

    def test_ring_and_ripple_get_room_at_full_size(self):
        preferred = orb_preferred_scale(56, 24)
        _sb, breathe_cols, breathe_rows = fit_orb_canvas(
            "Breathe", preferred, 80, 40
        )
        _sr, radar_cols, radar_rows = fit_orb_canvas(
            "Radar", preferred, 80, 40
        )
        _sp, ripple_cols, ripple_rows = fit_orb_canvas(
            "Ripple", preferred, 80, 40
        )
        self.assertGreaterEqual(radar_cols, breathe_cols)
        self.assertGreaterEqual(ripple_cols, breathe_cols)
        self.assertTrue(
            radar_cols > breathe_cols
            or radar_rows > breathe_rows
            or ripple_cols > breathe_cols
            or ripple_rows > breathe_rows
        )

    def test_short_screen_scales_down_and_never_clips(self):
        for mode in ORB_MODES:
            with self.subTest(mode=mode):
                s, cols, rows = fit_orb_canvas(mode, 6.0, 24, 6)
                self.assertLessEqual(cols, 24)
                self.assertLessEqual(rows, 6)
                max_x, max_y = orb_extent(mode, round(s, 5))
                self.assertLessEqual(max_x, (cols - 1) / 2.0)
                self.assertLessEqual(max_y, rows - 0.5)
                grid = render_orb_grid(mode, 1.1, s, cols, rows)
                self.assertEqual(len(grid), rows)
                self.assertTrue(all(len(row) == cols for row in grid))


class TestOrbRendering(unittest.TestCase):
    def test_each_mode_renders_inside_its_area_at_several_times(self):
        preferred = orb_preferred_scale(40, 20)
        for mode in ORB_MODES:
            with self.subTest(mode=mode):
                s, cols, rows = fit_orb_canvas(mode, preferred, 40, 19)
                for t in (0.0, 0.45, 1.7, 3.3, 6.1):
                    grid = render_orb_grid(mode, t, s, cols, rows)
                    self.assertEqual(len(grid), rows)
                    self.assertTrue(all(len(row) == cols for row in grid))
                    drawn = 0
                    for row in grid:
                        for char, fg, bc in row:
                            self.assertEqual(char, "▀")
                            self.assertEqual(len(fg), 3)
                            self.assertEqual(len(bc), 3)
                            for value in fg + bc:
                                self.assertGreaterEqual(value, 0)
                                self.assertLessEqual(value, 255)
                            if fg != ORB_FALLBACK_BG or bc != ORB_FALLBACK_BG:
                                drawn += 1
                    self.assertGreater(drawn, 0)
                    # The outer border is untouched background: no clipping.
                    for col in range(cols):
                        for cell in (grid[0][col], grid[-1][col]):
                            self.assertEqual(cell[1], ORB_FALLBACK_BG)
                            self.assertEqual(cell[2], ORB_FALLBACK_BG)
                    for row in grid:
                        for cell in (row[0], row[-1]):
                            self.assertEqual(cell[1], ORB_FALLBACK_BG)
                            self.assertEqual(cell[2], ORB_FALLBACK_BG)

    def test_render_uses_cyan_core_mint_tbars_and_custom_background(self):
        pal = orb_palette("#0b0d10")
        s = orb_preferred_scale(40, 20)
        grid = render_orb_grid("Breathe", 0.0, s, 32, 16, pal)
        colours = set()
        for row in grid:
            for _char, fg, bc in row:
                colours.add(fg)
                colours.add(bc)
        self.assertIn(ORBY_CYAN, colours)
        # Antialiased half-block T-bars blend mint with the background on
        # this grid, so look for green-dominant mint-tinted pixels in the
        # grid and check the exact mint colour on the T-bar axis itself.
        self.assertTrue(
            any(c[1] > c[2] and c[1] > c[0] for c in colours),
            "expected mint-tinted T-bar pixels",
        )
        st = mode_state("Breathe", 0.0, s, 32, 16)
        tr = orb_state_transform(st)
        bound, core_b = orb_bounds(st)
        tb_x = round((st["sq"] * 0.88 + st["td"]) / 2.0)
        self.assertEqual(
            render_px(float(tb_x), 0.0, st, tr, bound, core_b, pal),
            ORBY_MINT,
        )
        self.assertIn(pal[0], colours)

        custom = orb_palette((1, 2, 3))
        grid = render_orb_grid("Breathe", 0.0, s, 32, 16, custom)
        self.assertEqual(grid[0][0][1], (1, 2, 3))
        self.assertEqual(grid[0][0][2], (1, 2, 3))

    def test_bounds_cover_ring_and_pulse(self):
        s = 3.0
        for mode in ORB_MODES:
            with self.subTest(mode=mode):
                st = mode_state(mode, 2.2, s, 40, 40)
                bound, core_b = orb_bounds(st)
                self.assertGreater(bound, 0.0)
                self.assertGreaterEqual(bound, core_b)
                self.assertGreaterEqual(bound, st["ring_r"])
                self.assertGreaterEqual(bound, st["rip_r"])

    def test_orb_widget_draws_only_while_visible_at_20_fps_max(self):
        self.assertGreaterEqual(ORB_FRAME_INTERVAL, 0.05)
        self.assertLessEqual(ORB_FRAME_INTERVAL, 0.1)
        self.assertGreaterEqual(ORB_THINKING_FRAME_INTERVAL, 1.0 / 8.0)
        orb = Orb()
        self.assertEqual(orb.mode, "Breathe")
        self.assertFalse(orb.display)
        self.assertFalse(orb.is_animating)
        self.assertEqual(orb.frame_interval, ORB_FRAME_INTERVAL)
        orb.set_frame_interval(ORB_THINKING_FRAME_INTERVAL)
        self.assertEqual(orb.frame_interval, ORB_THINKING_FRAME_INTERVAL)


class TestOrbHeadless(unittest.IsolatedAsyncioTestCase):
    async def test_orb_animates_only_while_shown(self) -> None:
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            orb = app.screen.query_one("#orb", Orb)
            self.assertFalse(orb.display)
            self.assertFalse(orb.is_animating)

            preferred = orb_preferred_scale(40, 20)
            s, cols, rows = fit_orb_canvas("Orbit", preferred, 38, 19)
            orb.show("Orbit", s, cols, rows)
            self.assertTrue(orb.display)
            self.assertTrue(orb.is_animating)
            await asyncio.sleep(0.13)
            first_time = orb.time
            self.assertGreater(first_time, 0.0)
            text = orb.render().plain.splitlines()
            self.assertEqual(len(text), rows)
            self.assertTrue(all(len(line) == cols for line in text))

            await asyncio.sleep(0.07)
            self.assertGreater(orb.time, first_time)
            orb.hide()
            self.assertFalse(orb.display)
            self.assertFalse(orb.is_animating)
            stopped_time = orb.time
            await asyncio.sleep(0.08)
            self.assertEqual(orb.time, stopped_time)


if __name__ == "__main__":
    unittest.main()

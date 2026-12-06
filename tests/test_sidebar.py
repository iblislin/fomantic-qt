# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.sidebar and the shared pushable context: sidebar.css's offsets, the module's
lifecycle and clickaway with their defaults."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import _pushable, sidebar
from fomantic_qt.sidebar import Pushable


class GeometryTest(unittest.TestCase):
    def rect(self, direction, transition, q, extent=260.0, w=480.0, h=180.0):
        pw, ph = (extent, h) if direction in ("left", "right") else (w, extent)
        return _pushable.panel_rect(direction, transition, w, h, pw, ph, q)

    def test_the_hidden_panel_sits_one_extent_outside_its_side(self):
        self.assertEqual(self.rect("left", "push", 0.0).x(), -260)
        self.assertEqual(self.rect("right", "push", 0.0).x(), 480)
        self.assertEqual(self.rect("top", "overlay", 0.0, extent=60).y(), -60)
        self.assertEqual(self.rect("bottom", "overlay", 0.0, extent=60).y(), 180)

    def test_uncover_stays_put_and_slide_along_and_out_start_half_an_extent_off(self):
        self.assertEqual(self.rect("left", "uncover", 0.0).x(), 0)
        self.assertEqual(self.rect("left", "slide along", 0.0).x(), -130)
        self.assertEqual(self.rect("left", "slide out", 0.0).x(), 130)
        self.assertEqual(self.rect("right", "slide out", 0.0).x(), 480 - 260 - 130)

    def test_a_shown_panel_is_at_its_side(self):
        for t in _pushable.TRANSITIONS:
            self.assertEqual(self.rect("left", t, 1.0).x(), 0)
            self.assertEqual(self.rect("right", t, 1.0).right(), 480)

    def test_the_page_moves_by_the_panels_extent_or_scales_about_a_point_near_it(self):
        pr = lambda d, t, q, e=260.0: _pushable.pusher_rect(d, t, 480.0, 180.0, e, q)
        self.assertEqual(pr("left", "push", 1.0).x(), 260)
        self.assertEqual(pr("right", "uncover", 1.0).x(), -260)
        self.assertEqual(pr("top", "push", 1.0, 60).y(), 60)
        self.assertEqual(pr("bottom", "slide along", 1.0, 60).y(), -60)
        self.assertEqual(pr("left", "overlay", 1.0).x(), 0)
        r = pr("left", "scale down", 1.0)                         # about `75% 50%`
        self.assertEqual((r.x(), r.y(), r.width(), r.height()), (90, 22.5, 360, 135))
        r = pr("right", "scale down", 1.0)                        # about `25% 50%`
        self.assertEqual((r.x(), r.right()), (30, 390))

    def test_layering(self):
        self.assertEqual([t for t in _pushable.TRANSITIONS if _pushable.panel_above_page(t)],
                         ["overlay", "push", "scale down"])

    def test_the_pusher_transform_is_none_until_something_applies(self):
        css = _pushable.transform_css
        self.assertEqual(css("none", 0, 0, 1.0, True), "none")
        self.assertEqual(css("translate", 260, 0, 0.0, True), "none")
        self.assertEqual(css("translate", 260, 0, 0.0, False), "matrix(1, 0, 0, 1, 0, 0)")
        self.assertEqual(css("translate", 260, 0, 1.0, True), "matrix(1, 0, 0, 1, 260, 0)")
        self.assertEqual(css("scale", 0.75, 0, 1.0, True), "matrix(0.75, 0, 0, 0.75, 0, 0)")


class TokenTest(unittest.TestCase):
    def test_widths_follow_the_variation(self):
        qapp = QApplication.instance() or QApplication([])
        self.assertIsNotNone(qapp)
        px = {k: sidebar.Sidebar(width=k).box_size(480, 180, "left")[0] for k in sidebar.WIDTHS}
        self.assertEqual(px, {"": 260, "thin": 150, "very thin": 60, "wide": 350,
                              "very wide": 475})

    def test_a_top_sidebar_is_as_wide_as_the_context_and_as_high_as_its_content(self):
        QApplication.instance() or QApplication([])
        self.assertEqual(sidebar.Sidebar(extent=60).box_size(480, 180, "top"), (480, 60))

    def test_defaults(self):
        self.assertEqual(sidebar.DEFAULT_TRANSITION,
                         {"left": "uncover", "right": "uncover", "top": "overlay",
                          "bottom": "overlay"})
        self.assertEqual((sidebar.SETTINGS["duration"], sidebar.SETTINGS["closable"]), (500, True))

    def test_unknown_names_are_errors(self):
        QApplication.instance() or QApplication([])
        with self.assertRaises(ValueError):
            Pushable(None, direction="middle")
        with self.assertRaises(ValueError):
            Pushable(None, transition="teleport")
        with self.assertRaises(ValueError):
            sidebar.Sidebar(width="huge")


class LifecycleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        self.win = QWidget()
        self.win.resize(480, 180)
        self.ctx = Pushable(self.win, "left", "push")
        self.ctx.resize(480, 180)
        self.win.show()
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def finish(self):
        for a in self.ctx.animations():
            a.setCurrentTime(a.duration())
            a.stop()
        QApplication.processEvents()

    def click(self, widget, at):
        QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)

    def test_show_adds_visible_animating_and_dimmed_then_drops_animating(self):
        self.assertEqual((self.ctx.phase(), self.ctx.is_dimmed()), ("hidden", False))
        self.ctx.show_sidebar()
        self.assertEqual((self.ctx.phase(), self.ctx.is_dimmed()), ("in", True))
        self.assertTrue(self.ctx.sidebar.isVisible())
        self.finish()
        self.assertEqual((self.ctx.phase(), self.ctx.state()), ("shown", "visible"))
        self.assertEqual(self.ctx.pusher_box().x(), 260)

    def test_hide_keeps_dimmed_until_the_transition_ends(self):
        self.ctx.show_sidebar()
        self.finish()
        self.ctx.hide_sidebar()
        self.assertEqual((self.ctx.phase(), self.ctx.is_dimmed(), self.ctx.is_closing()),
                         ("out", True, True))
        self.finish()
        self.assertEqual((self.ctx.phase(), self.ctx.is_dimmed(), self.ctx.is_closing()),
                         ("hidden", False, False))
        self.assertFalse(self.ctx.sidebar.isVisible())

    def test_show_on_a_visible_sidebar_and_hide_on_a_hidden_one_do_nothing(self):
        self.ctx.hide_sidebar()
        self.assertEqual(self.ctx.phase(), "hidden")
        self.ctx.show_sidebar()
        self.finish()
        self.ctx.show_sidebar()
        self.assertEqual(self.ctx.phase(), "shown")

    def test_the_transition_runs_500_ms_and_dimmer_and_panel_share_one_progress(self):
        self.assertEqual([a.duration() for a in self.ctx.animations()], [500])
        self.ctx.show_sidebar()
        a = self.ctx.animations()[0]
        a.pause()
        a.setCurrentTime(125)
        q = self.ctx.progress()
        self.assertAlmostEqual(q, 0.408511, places=5)         # ease at 0.25
        self.assertAlmostEqual(self.ctx.dimmer_opacity(), q)
        self.assertAlmostEqual(self.ctx.panel_box().x(), -260 * (1 - q))
        self.assertAlmostEqual(self.ctx.pusher_box().x(), 260 * q)

    def test_a_click_on_the_page_hides_but_one_on_the_sidebar_does_not(self):
        self.ctx.show_sidebar()
        self.finish()
        panel = self.ctx.sidebar
        self.click(panel, QPoint(_pushable.OUTSET + 20, _pushable.OUTSET + 20))
        self.assertEqual(self.ctx.phase(), "shown")
        self.click(self.ctx._dim, QPoint(300, 40))
        self.assertEqual(self.ctx.phase(), "out")

    def test_a_click_on_the_page_hides_it_mid_slide_too(self):
        self.ctx.show_sidebar()
        self.click(self.ctx._dim, QPoint(300, 40))
        self.assertEqual(self.ctx.phase(), "out")
        # reversed in flight: a shorter transition, from where it was
        self.assertLessEqual(self.ctx.animations()[0].duration(), 1)

    def test_the_page_is_clickable_while_hidden(self):
        hits = []
        self.ctx.pusher.mouseReleaseEvent = lambda e: hits.append(1)
        self.click(self.ctx.pusher, QPoint(300, 40))
        self.assertEqual(hits, [1])

    def test_keys_do_nothing(self):
        self.ctx.show_sidebar()
        self.finish()
        QTest.keyClick(self.ctx, Qt.Key.Key_Escape)
        self.assertEqual(self.ctx.phase(), "shown")

    def test_closable_off_keeps_it_open(self):
        old = sidebar.SETTINGS["closable"]
        sidebar.SETTINGS["closable"] = False
        try:
            self.ctx.show_sidebar()
            self.finish()
            self.click(self.ctx._dim, QPoint(300, 40))
            self.assertEqual(self.ctx.phase(), "shown")
        finally:
            sidebar.SETTINGS["closable"] = old

    def test_hidden_panels_all_rest_at_the_base_position(self):
        for t in ("uncover", "slide along", "slide out"):
            ctx = Pushable(self.win, "left", t)
            ctx.resize(480, 180)
            self.assertEqual(ctx.panel_box().x(), -260, t)
            self.assertEqual(ctx.panel_transform(), "matrix(1, 0, 0, 1, -260, 0)")

    def test_scale_down_draws_the_page_from_a_snapshot_while_scaled(self):
        ctx = Pushable(self.win, "left", "scale down")
        ctx.resize(480, 180)
        ctx.show()
        self.assertTrue(ctx.pusher.isVisible())          # nothing scales it yet
        ctx.show_sidebar()
        a = ctx.animations()[0]
        a.setCurrentTime(a.duration())
        a.stop()
        QApplication.processEvents()
        self.assertTrue(ctx.pusher.isHidden())           # drawn scaled from a snapshot
        self.assertEqual(ctx.pusher_transform(), "matrix(0.75, 0, 0, 0.75, 0, 0)")
        img = ctx.grab().toImage()
        # the dimmed page occupies x in [90, 450); outside it the context's own white shows
        self.assertEqual(img.pixelColor(300, 60).red(), 153)
        self.assertEqual(img.pixelColor(470, 175).red(), 255)


if __name__ == "__main__":
    unittest.main()

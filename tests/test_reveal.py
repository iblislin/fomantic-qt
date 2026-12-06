# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.reveal: `.ui.reveal` flattened from reveal.css 2.9.4."""

import re
import unittest

from PySide6.QtCore import QAbstractAnimation, QPointF
from PySide6.QtGui import QImage

from fomantic_qt import reveal as rv
from harness import paths
from harness.components import reveal as hv


def decl(css: str, selector: str, prop: str) -> str:
    """``prop`` in the last rule whose selector list has ``selector`` as a whole line."""
    for m in reversed(list(re.finditer(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}",
                                       css))):
        found = re.search(rf"(?<![\w-]){prop}:\s*([^;]+);", m.group(1))
        if found:
            return found.group(1).strip()
    raise AssertionError(f"{selector} {{ {prop} }}")


class RevealCssTest(unittest.TestCase):
    """The library's tables against the pinned dist CSS, rule by rule."""

    @classmethod
    def setUpClass(cls):
        if not paths.FOMANTIC.exists():
            raise unittest.SkipTest("reference/node_modules not installed")
        cls.css = (paths.FOMANTIC / "dist" / "components" / "reveal.css").read_text()

    def test_the_base_transition(self):
        self.assertEqual(decl(self.css, ".ui.reveal > .visible.content", "transition"),
                         rv.TOKENS["transition"])
        self.assertEqual(rv.TOKENS["transition"], "all 0.5s ease 0.1s")

    def test_the_move_transition(self):
        self.assertEqual(decl(self.css, ".ui.move.reveal > .content", "transition"),
                         rv.TOKENS["moveTransition"])
        self.assertEqual(rv.TOKENS["transitionEasing"], "cubic-bezier(0.175, 0.885, 0.32, 1)")

    def test_instant_drops_only_the_delay(self):
        self.assertEqual(decl(self.css, ".ui.instant.reveal > .content", "transition-delay"),
                         "0s !important")

    def test_z_indexes(self):
        self.assertEqual(decl(self.css, ".ui.reveal > .visible.content", "z-index"),
                         f"{rv.TOKENS['topZIndex']} !important")
        self.assertEqual(decl(self.css, ".ui.reveal > .hidden.content", "z-index"),
                         f"{rv.TOKENS['bottomZIndex']} !important")
        self.assertEqual(decl(self.css, ".ui.active.reveal .visible.content,\n"
                              ".ui.reveal:hover .visible.content", "z-index"),
                         f"{rv.TOKENS['activeZIndex']} !important")

    def test_rotation_and_origin(self):
        self.assertEqual(decl(self.css, ".ui.rotate.active.reveal > .visible.content,\n"
                              ".ui.rotate.reveal:hover > .visible.content,\n"
                              ".ui.rotate.right.active.reveal > .visible.content,\n"
                              ".ui.rotate.right.reveal:hover > .visible.content", "transform"),
                         "rotate(110deg)")
        self.assertEqual(decl(self.css, ".ui.rotate.left.active.reveal > .visible.content,\n"
                              ".ui.rotate.left.reveal:hover > .visible.content",
                              "transform"), "rotate(-110deg)")
        self.assertEqual(decl(self.css, ".ui.rotate.left.reveal > .visible.content",
                              "transform-origin"), "bottom left")
        self.assertEqual(rv.TOKENS["rotateDegrees"], "110deg")

    def test_box_rules(self):
        self.assertEqual(decl(self.css, ".ui.reveal", "font-size"), "0")
        self.assertEqual(decl(self.css, ".ui.reveal", "position"), "relative !important")
        self.assertEqual(decl(self.css, ".ui.move.reveal", "overflow"), "hidden !important")
        self.assertEqual(decl(self.css, ".ui.move.reveal > .content", "float"), "left")


class ResolveTest(unittest.TestCase):
    def test_a_fade_transitions_all_on_the_visible_content_with_a_delay(self):
        (t,) = rv.resolve("fade").transitions
        self.assertEqual((t["part"], t["property"], t["duration_ms"], t["delay_ms"], t["easing"]),
                         ("visible", "all", 500.0, 100.0, "defaultEasing"))

    def test_a_move_transitions_transform_on_both_contents(self):
        ts = rv.resolve("move", "up").transitions
        self.assertEqual([(t["part"], t["property"], t["easing"]) for t in ts],
                         [("visible", "transform", "transitionEasing"),
                          ("hidden", "transform", "transitionEasing")])

    def test_instant_has_no_delay_and_keeps_the_duration(self):
        (t,) = rv.resolve("fade", instant=True).transitions
        self.assertEqual((t["delay_ms"], t["duration_ms"]), (0.0, 500.0))

    def test_positions_and_display_by_type(self):
        f, m = rv.resolve("fade"), rv.resolve("move")
        self.assertEqual((f.visible_position, f.hidden_position, f.clip), ("absolute",
                                                                           "relative", False))
        self.assertEqual((m.visible_position, m.hidden_position, m.clip), ("relative",
                                                                           "absolute", True))
        self.assertEqual((f.visible_display, f.hidden_display), ("block", "inline"))
        self.assertEqual((m.visible_display, m.hidden_display), ("block", "block"))

    def test_unknown_types_and_directions_are_refused(self):
        with self.assertRaises(ValueError):
            rv.resolve("flip")
        with self.assertRaises(ValueError):
            rv.resolve("fade", "up")
        with self.assertRaises(ValueError):
            rv.resolve("rotate", "up")


class PoseTest(unittest.TestCase):
    def test_fade_is_opacity_only(self):
        s = rv.resolve("fade")
        self.assertEqual((rv.pose(s, 0.0, 100, 70).opacity, rv.pose(s, 0.25, 100, 70).opacity,
                          rv.pose(s, 1.0, 100, 70).opacity), (1.0, 0.75, 0.0))
        self.assertEqual(rv.pose(s, 0.5, 100, 70).matrix, "none")

    def test_move_translates_by_its_own_size(self):
        cases = {None: (-100.0, 0.0), "right": (100.0, 0.0), "up": (0.0, -70.0),
                 "down": (0.0, 70.0)}
        for direction, (dx, dy) in cases.items():
            s = rv.resolve("move", direction)
            self.assertEqual(rv.pose_rect(s, 1.0, 100, 70).getRect(), (dx, dy, 100.0, 70.0),
                             direction)
        self.assertEqual(rv.pose(rv.resolve("move", "up"), 0.0, 100, 70).matrix, "none")
        self.assertEqual(rv.pose(rv.resolve("move", "up"), 1.0, 100, 70).matrix,
                         "matrix(1, 0, 0, 1, 0, -70)")

    def test_rotate_matrix_and_bounding_boxes_against_chromium(self):
        """What getBoundingClientRect and getComputedStyle reported at 110 degrees: the
        content swings out to the right (or left) of a 100 x 70 box, 24 px above it and 118 px high."""
        right = rv.pose(rv.resolve("rotate"), 1.0, 100, 70)
        self.assertEqual(right.matrix, "matrix(-0.34202, 0.939693, -0.939693, -0.34202, 0, 0)")
        r = rv.pose_rect(rv.resolve("rotate"), 1.0, 100, 70)
        self.assertEqual([round(v) for v in r.getRect()], [100, -24, 100, 118])
        left = rv.pose_rect(rv.resolve("rotate", "left"), 1.0, 100, 70)
        self.assertEqual([round(v) for v in left.getRect()], [-100, -24, 100, 118])
        self.assertEqual(rv.pose(rv.resolve("rotate"), 0.0, 100, 70).matrix,
                         "matrix(1, 0, 0, 1, 0, 0)")

    def test_z_index_follows_the_pointer(self):
        s = rv.resolve("fade")
        self.assertEqual((rv.z_index(s, "visible", False), rv.z_index(s, "visible", True),
                          rv.z_index(s, "hidden", True)), (3, 4, 2))


def image(w=100, h=70):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(0xff2185d0)
    return img


class WidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def reveal(self, **kw):
        return rv.Reveal(image(), image(), **kw)

    def test_the_root_is_as_high_as_the_hidden_content_line_box(self):
        """Chromium: 100 x 80 for a fade (the strut reaches 10 px under the baseline) and
        100 x 70 for a move (the floated content gives the height)."""
        f, m = self.reveal(kind="fade"), self.reveal(kind="move")
        self.assertEqual((f.box_w, f.box_h, m.box_h), (100.0, 80.0, 70.0))
        self.assertEqual((f.width(), f.height()), (300, 280))
        self.assertEqual(f.box_rect().getRect(), (100.0, 100.0, 100.0, 80.0))

    def test_the_hover_runs_a_delay_group_with_the_declared_timing(self):
        w = self.reveal()
        w.set_hover(True)
        self.assertEqual(w.group.state(), QAbstractAnimation.State.Running)
        self.assertEqual((w.pause.duration(), w.anim.duration(), w.progress()), (100, 500, 0.0))
        w.group.setCurrentTime(100 + 250)
        self.assertGreater(w.progress(), 0.0)
        self.assertLess(w.progress(), 1.0)
        w.group.setCurrentTime(600)
        self.assertEqual(w.progress(), 1.0)

    def test_without_the_delay_the_animation_runs_alone(self):
        w = self.reveal()
        w.set_hover(True, delay=False)
        self.assertEqual(w.group.state(), QAbstractAnimation.State.Stopped)
        self.assertEqual(w.anim.state(), QAbstractAnimation.State.Running)
        w.anim.pause()
        w.anim.setCurrentTime(500)
        self.assertEqual(w.progress(), 1.0)

    def test_seeking_an_idle_animation_to_its_end_moves_nothing(self):
        for active, expected in ((False, 0.0), (True, 1.0)):
            w = self.reveal(active=active)
            w.anim.setCurrentTime(w.anim.duration())
            self.assertEqual(w.progress(), expected, active)

    def test_leaving_reverses_from_where_it_is(self):
        w = self.reveal()
        w.set_hover(True, delay=False)
        w.anim.pause()
        w.anim.setCurrentTime(300)
        mid = w.progress()
        w.set_hover(False, delay=False)
        self.assertEqual((w.anim.startValue(), w.anim.endValue()), (mid, 0.0))

    def test_disabled_never_reveals_and_active_stays_open(self):
        d = self.reveal(disabled=True)
        d.set_hover(True, delay=False)
        self.assertEqual((d.progress(), d.pose_now().opacity), (0.0, 1.0))
        a = self.reveal(active=True)
        a.set_hover(True)
        a.set_hover(False)
        self.assertEqual((a.progress(), a.pose_now().opacity), (1.0, 0.0))

    def test_a_clipping_reveal_is_hovered_inside_its_box_only(self):
        w = self.reveal(kind="move")
        self.assertTrue(w._hit(QPointF(150, 140)))
        self.assertFalse(w._hit(QPointF(20, 20)))
        r = self.reveal(kind="rotate")
        r.set_hover(True, delay=False)
        r.anim.pause()
        r.anim.setCurrentTime(500)
        # the picture has swung out to the right of the box, which still counts
        self.assertTrue(r._hit(QPointF(100 + 150, 100 - 10)))


class HarnessTest(unittest.TestCase):
    def test_every_variant_extracts_and_has_two_contents(self):
        self.assertEqual(len(hv.VARIANTS), 10)
        for cls, *_ in hv.VARIANTS.values():
            self.assertIn("reveal", cls.split())
        self.assertEqual(hv.inner_html().count("content"), 2)

    def test_flat_points_stay_off_edges_and_spread_over_the_bands(self):
        pts = hv.flat_points(hv.VISIBLE.copy())
        self.assertGreaterEqual(len(pts), 12)
        colours = {hv.VISIBLE.getpixel(p) for p in pts.values()}
        self.assertGreaterEqual(len(colours), 3)       # the blue, yellow and green bands
        for (x, y) in pts.values():
            self.assertTrue(hv._flat(hv.VISIBLE, x, y))


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.shape: the 3D turn (against the matrices Chromium computed), the sides' sizes and
the module's flip / queue / next-side rules."""

import unittest

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fomantic_qt import shape
from harness import qt_driver
from tests.qt_cleanup import QtCleanup


def make(texts=("1", "2", "3"), **kw):
    qt_driver.app()
    w = shape.Shape(texts, **kw)
    w.show()
    return w


def finish(w):
    for _ in range(8):
        for a in w.tracks():
            if a.state().name == "Running":
                a.setCurrentTime(a.duration())
        QApplication.processEvents()


class Matrices(unittest.TestCase):
    """The matrices Chromium reported for the `.sides` of a 210 x 210 cube at the middle of a
    turn (progress 0.5) and for the coming side, composed here from the module's own formulae."""

    def css(self, m):
        # matrix3d(...) lists the columns of the 4x4 matrix
        return [round(v, 4) for v in m.T.flatten()]

    def test_up_at_the_middle(self):
        sides, nxt = shape.flip_matrices("up", 210, 210, 0.5)
        got = self.css(sides)
        s = 0.707107
        self.assertEqual(got, [1, 0, 0, 0, 0, round(s, 4), round(-s, 4), 0, 0, round(s, 4),
                               round(s, 4), 0, 0, 52.5, -52.5, 1])
        # the coming side: rotateX(90deg) translateZ(105px) translateY(-105px)
        self.assertEqual(self.css(nxt), [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 0, -105, -105, 1])

    def test_right_and_left_a_quarter_of_the_time_in(self):
        from fomantic_qt._css import easing_curve
        p = easing_curve("ease-in-out").valueForProgress(0.25)      # 0.1292 of the turn
        sides, nxt = shape.flip_matrices("right", 210, 210, p)
        got = self.css(sides)
        self.assertAlmostEqual(got[0], 0.9795, places=3)
        self.assertAlmostEqual(got[2], 0.2015, places=3)
        self.assertAlmostEqual(got[12], -13.562, places=1)
        self.assertAlmostEqual(got[14], -13.562, places=1)
        self.assertEqual(self.css(nxt), [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 105, 0, -105, 1])
        sides, nxt = shape.flip_matrices("left", 210, 210, p)
        self.assertEqual(self.css(nxt), [0, 0, 1, 0, 0, 1, 0, 0, -1, 0, 0, 0, -105, 0, -105, 1])

    def test_over_and_back_turn_half_a_circle(self):
        sides, nxt = shape.flip_matrices("over", 210, 210, 1.0)
        self.assertEqual(self.css(sides)[:3], [-1, 0, 0])
        self.assertEqual(self.css(nxt), [-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1])
        sides, _ = shape.flip_matrices("back", 210, 210, 0.5)
        self.assertEqual(self.css(sides)[:3], [0, 0, 1])

    def test_unknown_direction(self):
        with self.assertRaises(ValueError):
            shape.flip_matrices("sideways", 10, 10, 0)

    def test_perspective_makes_a_near_face_larger(self):
        # a point pushed 400 px towards the viewer is scaled by 2000 / (2000 - 400) about the centre
        m = np.eye(4)
        m[2, 3] = 400.0
        x, y, z = shape.project(m, (200.0, 100.0), (100.0, 100.0), 2000.0)
        self.assertAlmostEqual(x, 100 + 100 * 2000 / 1600)
        self.assertAlmostEqual(y, 100.0)
        self.assertEqual(z, 400.0)


class Faces(QtCleanup, unittest.TestCase):
    def test_a_turned_away_face_is_not_visible(self):
        w = make()
        faces = w.faces(0.0, "over")
        self.assertTrue(faces[0].visible)             # the leaving side, as it was
        self.assertFalse(faces[1].visible)            # the coming one starts rotateY(180deg)
        faces = w.faces(1.0, "over")
        self.assertFalse(faces[0].visible)
        self.assertTrue(faces[1].visible)
        w.close()

    def test_up_at_the_start_the_coming_side_is_edge_on_at_the_top(self):
        w = make()
        a, b = w.faces(0.0, "up")
        self.assertTrue(a.visible)
        ys = [y for _, y in b.quad]
        self.assertLess(max(ys) - min(ys), 30)         # Chromium: a 10 px sliver (plus the room)
        w.close()

    def test_the_leaving_side_fades_to_0_6(self):
        w = make()
        self.assertEqual(w.faces(0.0, "up")[0].opacity, 1.0)
        self.assertAlmostEqual(w.faces(0.5, "up")[0].opacity, 0.8)
        self.assertAlmostEqual(w.faces(1.0, "up")[0].opacity, 0.6)
        self.assertEqual(w.faces(0.5, "up")[1].opacity, 1.0)
        w.close()


class Sizes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_a_cube_side_is_15em_square(self):
        w = shape.Shape(("1", "2"))
        self.assertEqual(w.side_size(0), (210.0, 210.0))
        self.assertEqual(w.box_rect().size().toTuple(), (210.0, 210.0))
        # the centred digit: a 154 px content box, a 20 px line, the text 2em wide
        r = w.text_rect()
        self.assertAlmostEqual(r.y(), 28 + (154 - 20) / 2)
        c = w.content_rect()
        self.assertEqual((c.x(), c.y(), c.width(), c.height()), (28.0, 28.0, 154.0, 154.0))

    def test_a_text_side_is_as_wide_as_its_text(self):
        w = shape.Shape(("Hello", "Fantastic", "Go"), kind="text")
        self.assertEqual([w.side_size(i)[0] for i in range(3)], [32.0, 56.0, 18.0])
        self.assertEqual(w.side_size(0)[1], 20.0)

    def test_the_shape_keeps_its_size_while_it_turns(self):
        w = shape.Shape(("Hello", "Fantastic"), kind="text")
        w.flip("up")
        self.assertEqual(w.shape_size(), (32.0, 20.0))
        for a in w.tracks():
            a.setCurrentTime(a.duration())
        self.assertEqual(w.shape_size(), (56.0, 20.0))

    def test_unknown_kind_and_no_sides_are_refused(self):
        with self.assertRaises(ValueError):
            shape.Shape(("a",), kind="sphere")
        with self.assertRaises(ValueError):
            shape.Shape(())


class Module(QtCleanup, unittest.TestCase):
    def test_a_flip_takes_600ms_ease_in_out_and_changes_the_side_at_the_end(self):
        w = make()
        changes, befores = [], []
        w.changed.connect(changes.append)
        w.before_change.connect(befores.append)
        w.flip("up")
        self.assertEqual((w.is_animating(), w.active_index(), befores, changes), (True, 0, [1], []))
        a = w.tracks()[0]
        self.assertEqual(a.duration(), 600)
        a.pause()
        a.setCurrentTime(150)       # a quarter of the time: ease-in-out is well short of a quarter
        self.assertLess(w._p, 0.2)
        a.setCurrentTime(600)
        self.assertEqual((w.is_animating(), w.active_index(), changes), (False, 1, [1]))
        w.close()

    def test_the_sides_come_round(self):
        w = make()
        seen = []
        w.changed.connect(seen.append)
        for d in ("up", "left", "over"):
            w.flip(d)
            finish(w)
        self.assertEqual(seen, [1, 2, 0])
        w.close()

    def test_set_next_side(self):
        w = make()
        w.set_next_side(2)
        self.assertEqual(w.next_index(), 2)
        w.flip("right")
        finish(w)
        self.assertEqual((w.active_index(), w.next_index()), (2, 0))   # the default again
        w.set_next_side(9)                                             # no such side: the default
        self.assertEqual(w.next_index(), 0)
        w.close()

    def test_flips_asked_during_a_flip_are_queued_in_order(self):
        w = make()
        seen = []
        w.changed.connect(seen.append)
        w.flip("up")
        w.flip("down")
        w.flip("left")
        self.assertEqual(w.queued(), 2)
        for _ in range(8):
            finish(w)
            QTest.qWait(5)
        self.assertEqual((seen, w.is_animating(), w.queued()), ([1, 2, 0], False, 0))
        w.close()

    def test_a_shape_with_one_side_has_nothing_to_turn_to(self):
        w = make(("only",))
        w.flip("up")
        self.assertFalse(w.is_animating())
        w.close()

    def test_unknown_direction_is_refused(self):
        w = make()
        with self.assertRaises(ValueError):
            w.flip("sideways")
        w.close()

    def test_a_click_is_counted_inside_the_box(self):
        w = make()
        got = []
        w.clicked.connect(lambda: got.append(1))
        c = w.box_rect().center().toPoint()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c)
        self.assertEqual(got, [1])
        w.close()

    def test_painting_without_the_shadow_changes_the_picture(self):
        w = make()
        w.resize(w.sizeHint())
        with_shadow = w.grab().toImage()
        w.set_side_shadows(False)
        without = w.grab().toImage()
        self.assertNotEqual(with_shadow, without)
        w.close()

    def test_the_declared_transition_list_is_the_shapes(self):
        w = make()
        props = [d["property"] for d in shape.declared_transitions(w)]
        self.assertEqual(props, ["transform", "left", "width", "height"])
        self.assertEqual({d["duration_ms"] for d in shape.declared_transitions(w)}, {600.0})
        w.close()


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.toast: the box geometry and the module's lifecycle rules."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from fomantic_qt import toast
from harness import qt_driver
from tests.qt_cleanup import QtCleanup


def make(position="top right"):
    qt_driver.app()
    w = toast.Toast(428, 130, position)
    w.resize(w.sizeHint())
    return w


def move(w, x, y):
    from PySide6.QtWidgets import QApplication
    QTest.mouseMove(w, QPoint(round(x), round(y)))
    QApplication.processEvents()


def finish_all(w):
    """Jump every animation to its end, round after round (an end starts the next phase)."""
    for _ in range(6):
        for a in w.animations():
            if a.state().name != "Stopped":
                a.setCurrentTime(a.duration())


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_the_numbers_chromium_gives(self):
        g = toast.layout(428, 130, "top right", True, True, margin=0)
        self.assertAlmostEqual(g.box.height(), 67.015625)           # 1 + 65.14 - 0.125 + 1
        self.assertAlmostEqual(g.container.height(), 67.015625 + 7)
        self.assertEqual((g.box.x(), g.box.y(), g.box.width()), (428 - 12 - 350, 12, 350))
        self.assertEqual((g.toast.x(), g.toast.width()), (g.box.x(), 350))   # margin 0 -1px
        self.assertEqual(g.toast.y(), g.box.y() + 1)
        self.assertAlmostEqual(g.toast.height(), 11 + 23.140625 + 20 + 11)

    def test_bottom_right_hangs_from_the_bottom(self):
        g = toast.layout(428, 130, "bottom right", True, False, margin=0)
        self.assertAlmostEqual(g.container.bottom(), 130 - 12)
        self.assertAlmostEqual(g.box.bottom() + 7, g.container.bottom())

    def test_the_close_icon_is_in_the_top_right_corner_of_the_toast(self):
        g = toast.layout(428, 130, "top right", True, True, margin=0)
        self.assertAlmostEqual(g.close.right(), g.toast.right() - 4.2)
        self.assertAlmostEqual(g.close.top(), g.toast.top() + 4.2)
        self.assertEqual(g.close.height(), 14.0)
        self.assertIsNone(toast.layout(428, 130, "top right", True, False).close)

    def test_a_toast_without_a_title_is_a_header_shorter(self):
        self.assertAlmostEqual(toast.box_height(True) - toast.box_height(False), 23.140625)

    def test_only_the_ported_positions(self):
        with self.assertRaises(ValueError):
            toast.layout(428, 130, "top left", True, False)

    def test_scale_is_about_the_box_centre(self):
        from PySide6.QtCore import QRectF
        g = toast.layout(428, 130, "top right", True, False, margin=0)
        r = toast.scaled(g.box, g.box.center(), 0.8)
        self.assertAlmostEqual(r.center().x(), g.box.center().x())
        self.assertAlmostEqual(r.width(), 280.0)
        self.assertEqual(toast.transform_css(1.0, True), "none")
        self.assertEqual(toast.transform_css(0.8, False), "matrix(0.8, 0, 0, 0.8, 0, 0)")
        self.assertIsInstance(r, QRectF)

    def test_colours(self):
        for cls, bg in (("info", "rgb(49,204,236)"), ("success", "rgb(33,186,69)"),
                        ("warning", "rgb(242,192,55)"), ("error", "rgb(219,40,40)")):
            c, text = toast.colours(cls)
            self.assertEqual(f"rgb({c.red()},{c.green()},{c.blue()})", bg)
            self.assertEqual(round(text.alphaF(), 1), 0.9)
        self.assertEqual(toast.colours("neutral")[0].name(), "#ffffff")
        with self.assertRaises(ValueError):
            toast.colours("purple")


class Lifecycle(QtCleanup):
    def build(self, position="top right"):
        return self.shown(make(position))

    def test_visible_at_once_gone_after_scale_out_and_collapse(self):
        w = self.build()
        self.assertEqual((w.is_open(), w.boxes(), w.state()), (False, 0, "default"))
        w.show_toast("hi", "t", "info")
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (True, 1, "in"))
        w._in.setCurrentTime(500)
        self.assertEqual(w.phase(), "shown")
        w.close_toast()
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 1, "out"))
        w._out.setCurrentTime(500)
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 1, "collapse"))
        w._collapse.setCurrentTime(500)
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 0, "gone"))

    def test_the_display_timer_closes_it_and_a_zero_time_never_does(self):
        w = self.build()
        w.show_toast("hi")
        w._in.setCurrentTime(500)
        self.assertEqual(w._wait.duration(), 3000)
        w._wait.setCurrentTime(3000)
        self.assertEqual(w.phase(), "out")
        z = self.build()
        z.show_toast("hi", display_time=0)
        finish_all(z)   # even every animation jumped to its end: no timer, no close
        self.assertEqual(z.phase(), "shown")

    def test_the_timer_is_linear_opacity_one_to_zero_and_back_to_one_when_it_ends(self):
        w = self.build()
        w.show_toast("hi")
        w._wait.pause()
        w._wait.setCurrentTime(750)
        opacity = float(toast.measure(w)["parts"]["wait"]["style"]["opacity"])
        self.assertAlmostEqual(opacity, 0.75, places=3)
        w._wait.setCurrentTime(3000)    # a seek to the end ends it: no fill-mode
        self.assertEqual(w.phase(), "out")

    def test_hover_pauses_the_timer_and_leaving_resumes_it(self):
        w = self.build()
        w.show_toast("hi")
        w._in.setCurrentTime(500)
        c = w.layout().box.center()
        move(w, c.x(), c.y())
        self.assertEqual(w._wait.state().name, "Paused")
        move(w, 2, 2)
        self.assertEqual(w._wait.state().name, "Running")

    def test_a_click_closes_unless_there_is_a_close_icon(self):
        for icon, closes in ((False, True), (True, False)):
            w = self.build()
            w.show_toast("hi", "t", "info", close_icon=icon)
            w._in.setCurrentTime(500)
            c = w.layout().toast.center()
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPoint(round(c.x()), round(c.y())))
            self.assertEqual(w.is_open(), not closes, f"close icon {icon}")

    def test_the_close_icon_closes_it(self):
        w = self.build()
        w.show_toast("hi", "t", "info", close_icon=True)
        w._in.setCurrentTime(500)
        c = w.layout().close.center()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(c.x()), round(c.y())))
        self.assertFalse(w.is_open())

    def test_a_click_is_counted_on_the_host_even_when_nothing_closes(self):
        w = self.build()
        seen = []
        w.clicked.connect(lambda: seen.append(1))
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(40, 40))
        self.assertEqual(len(seen), 1)

    def test_showing_again_replaces_the_toast(self):
        w = self.build()
        w.show_toast("one")
        w._in.setCurrentTime(500)
        w.show_toast("two")
        self.assertEqual((w.phase(), w._cfg["message"]), ("in", "two"))

    def test_the_close_icon_fades_to_one_on_hover(self):
        w = self.build()
        w.show_toast("hi", "t", "info", close_icon=True)
        w._in.setCurrentTime(500)
        self.assertAlmostEqual(w._close_opacity.value, 0.7)
        c = w.layout().close.center()
        move(w, c.x(), c.y())
        w._close_opacity.anim.setCurrentTime(100)
        self.assertAlmostEqual(w._close_opacity.value, 1.0)
        self.assertEqual(w.state(), "close-hover")


if __name__ == "__main__":
    unittest.main()

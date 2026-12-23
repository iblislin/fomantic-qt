# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.toast: the box geometry and the module's lifecycle rules."""

import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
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


def it(w, i=-1):
    """The i-th toast of the container (the newest by default)."""
    return w._items[i]


def finish_all(w):
    """Jump every animation to its end, round after round (an end starts the next phase)."""
    for _ in range(6):
        for a in w.animations():
            if a.state().name != "Stopped":
                a.setCurrentTime(a.duration())


class HarnessSamples(unittest.TestCase):
    def test_tier_3_does_not_sample_the_end_of_the_display_timer(self):
        """The timer's end closes the reference's toast, and the scale out then runs on the wall
        clock: the frame showed whatever the time to the screenshot made of it. The sampler
        multiplies a fraction by the longest animation, which is the timer."""
        from harness import run
        from harness.components.toast import COMPONENT
        timer = toast.SETTINGS["displayTime"]
        script = COMPONENT.browser_state("showing-timed").enter_js
        self.assertNotIn("animate(", script)    # no second animation to take the length from
        times = [f * timer for f in run.sample_fractions(COMPONENT)["ts-anim-top", "showing-timed"]]
        self.assertEqual([round(t) for t in times], [0, 600, 1200, 1800, 2400])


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
        it(w).anim_in.setCurrentTime(500)
        self.assertEqual(w.phase(), "shown")
        w.close_toast()
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 1, "out"))
        it(w).anim_out.setCurrentTime(500)
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 1, "collapse"))
        it(w).anim_collapse.setCurrentTime(500)
        self.assertEqual((w.is_open(), w.boxes(), w.phase()), (False, 0, "gone"))

    def test_the_display_timer_closes_it_and_a_zero_time_never_does(self):
        w = self.build()
        w.show_toast("hi")
        it(w).anim_in.setCurrentTime(500)
        self.assertEqual(it(w).anim_wait.duration(), 3000)
        it(w).anim_wait.setCurrentTime(3000)
        self.assertEqual(w.phase(), "out")
        z = self.build()
        z.show_toast("hi", display_time=0)
        finish_all(z)   # even every animation jumped to its end: no timer, no close
        self.assertEqual(z.phase(), "shown")

    def test_the_timer_is_linear_opacity_one_to_zero_and_back_to_one_when_it_ends(self):
        w = self.build()
        w.show_toast("hi")
        it(w).anim_wait.pause()
        it(w).anim_wait.setCurrentTime(750)
        opacity = float(toast.measure(w)["parts"]["wait"]["style"]["opacity"])
        self.assertAlmostEqual(opacity, 0.75, places=3)
        it(w).anim_wait.setCurrentTime(3000)    # a seek to the end ends it: no fill-mode
        self.assertEqual(w.phase(), "out")

    def test_hover_pauses_the_timer_and_leaving_resumes_it(self):
        w = self.build()
        w.show_toast("hi")
        it(w).anim_in.setCurrentTime(500)
        c = w.layout().box.center()
        move(w, c.x(), c.y())
        self.assertEqual(it(w).anim_wait.state().name, "Paused")
        move(w, 2, 2)
        self.assertEqual(it(w).anim_wait.state().name, "Running")

    def test_a_click_closes_unless_there_is_a_close_icon(self):
        for icon, closes in ((False, True), (True, False)):
            w = self.build()
            w.show_toast("hi", "t", "info", close_icon=icon)
            it(w).anim_in.setCurrentTime(500)
            c = w.layout().toast.center()
            QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPoint(round(c.x()), round(c.y())))
            self.assertEqual(w.is_open(), not closes, f"close icon {icon}")

    def test_the_close_icon_closes_it(self):
        w = self.build()
        w.show_toast("hi", "t", "info", close_icon=True)
        it(w).anim_in.setCurrentTime(500)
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

    def test_the_close_icon_fades_to_one_on_hover(self):
        w = self.build()
        w.show_toast("hi", "t", "info", close_icon=True)
        it(w).anim_in.setCurrentTime(500)
        self.assertAlmostEqual(it(w).close_opacity.value, 0.7)
        c = w.layout().close.center()
        move(w, c.x(), c.y())
        it(w).close_opacity.anim.setCurrentTime(100)
        self.assertAlmostEqual(it(w).close_opacity.value, 1.0)
        self.assertEqual(w.state(), "close-hover")


def click_at(w, p):
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(round(p.x()), round(p.y())))


def settle_in(w):
    for item in w._items:
        item.anim_in.setCurrentTime(500)


class MultiLineAndWidth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_every_message_line_is_a_20px_line_box(self):
        one = toast.layout(428, 130, "top right", True, False, margin=0)
        three = toast.layout(428, 130, "top right", True, False, margin=0, message_lines=3)
        self.assertEqual(one.message.height(), 20.0)
        self.assertEqual(three.message.height(), 60.0)
        self.assertAlmostEqual(three.box.height() - one.box.height(), 40.0)

    def test_a_title_may_wrap_too(self):
        two = toast.layout(428, 130, "top right", 2, False, margin=0)
        self.assertAlmostEqual(two.header.height(), 2 * 23.140625)

    def test_width_moves_the_box_left_and_widens_the_text(self):
        g = toast.layout(528, 130, "top right", True, False, margin=0, width=450)
        self.assertEqual((g.box.x(), g.box.width()), (528 - 12 - 450, 450))
        self.assertEqual((g.toast.x(), g.toast.width()), (g.box.x(), 450))
        self.assertEqual(g.message.width(), 450 - 28)

    def test_a_newline_ends_a_line_and_a_long_message_wraps(self):
        qt_driver.app()
        w = toast.Toast(428, 200, "top right")
        w.show_toast("one\ntwo\n\nfour")
        self.assertEqual(it(w).message_lines, ["one", "two", "", "four"])
        w.show_toast("word " * 40, "T")
        lines = it(w).message_lines
        self.assertGreater(len(lines), 2)
        self.assertEqual(w.layout().message.height(), 20.0 * len(lines))

    def test_the_default_width_is_350_and_can_be_set_for_all_or_one(self):
        qt_driver.app()
        w = toast.Toast(528, 130, "top right")
        a = w.show_toast("a")
        self.assertEqual(w.layout(a).box.width(), 350)
        b = w.show_toast("b", width=300)
        self.assertEqual(w.layout(b).box.width(), 300)
        wide = toast.Toast(528, 130, "top right", toast_width=450)
        c = wide.show_toast("c")
        self.assertEqual(wide.layout(c).box.width(), 450)

    def test_a_width_the_text_cannot_fit_in_is_refused(self):
        qt_driver.app()
        w = toast.Toast(428, 130, "top right")
        with self.assertRaises(ValueError):
            w.show_toast("a", width=20)


class Stacking(QtCleanup):
    def build(self, position="top right", height=300):
        qt_driver.app()
        w = toast.Toast(428, height, position)
        w.resize(w.sizeHint())
        return self.shown(w)

    def test_toasts_stack_in_order_7px_apart(self):
        w = self.build()
        w.show_toast("one", "A")
        w.show_toast("two")
        w.show_toast("three\nlines", "C")
        a, b, c = w.geometries()
        self.assertEqual(w.boxes(), 3)
        self.assertAlmostEqual(b.box.y(), a.box.bottom() + 7)
        self.assertAlmostEqual(c.box.y(), b.box.bottom() + 7)
        self.assertEqual(a.box.x(), b.box.x())

    def test_at_the_bottom_the_container_hangs_from_the_bottom_edge(self):
        w = self.build("bottom right")
        w.show_toast("one", "A")
        w.show_toast("two")
        a, b = w.geometries()
        self.assertAlmostEqual(w.height() - toast.PAINT_OUTSET - 12, b.box.bottom() + 7, places=3)
        self.assertLess(a.box.y(), b.box.y())

    def test_each_toast_has_its_own_timer_and_closes_on_its_own(self):
        w = self.build()
        w.show_toast("one")
        w.show_toast("two")
        settle_in(w)
        first, second = w._items
        self.assertEqual((first.anim_wait.state().name, second.anim_wait.state().name),
                         ("Running", "Running"))
        first.anim_wait.setCurrentTime(3000)
        self.assertEqual((first.phase, second.phase), ("out", "shown"))
        self.assertTrue(w.is_open())

    def test_hovering_one_pauses_only_that_toast(self):
        w = self.build()
        w.show_toast("one", "A")
        w.show_toast("two", "B")
        settle_in(w)
        a, b = w.geometries()
        c = b.box.center()
        move(w, c.x(), c.y())
        first, second = w._items
        self.assertEqual((first.anim_wait.state().name, second.anim_wait.state().name),
                         ("Running", "Paused"))
        c = a.box.center()
        move(w, c.x(), c.y())
        self.assertEqual((first.anim_wait.state().name, second.anim_wait.state().name),
                         ("Paused", "Running"))

    def test_a_click_closes_only_the_toast_it_hit(self):
        w = self.build()
        w.show_toast("one", "A")
        w.show_toast("two", "B")
        settle_in(w)
        click_at(w, w.geometries()[1].toast.center())
        first, second = w._items
        self.assertEqual((first.phase, second.phase), ("shown", "out"))

    def test_a_close_icon_closes_its_own_toast(self):
        w = self.build()
        w.show_toast("one", "A", close_icon=True)
        w.show_toast("two", "B", close_icon=True)
        settle_in(w)
        click_at(w, w.geometries()[0].close.center())
        first, second = w._items
        self.assertEqual((first.phase, second.phase), ("out", "shown"))

    def test_a_toast_moved_from_under_a_still_pointer_is_no_longer_hovered(self):
        w = self.build()
        w.show_toast("one", "A")
        w.show_toast("two", "B")
        settle_in(w)
        first, second = w._items
        c = w.geometries()[1].box.center()
        move(w, c.x(), c.y())
        self.assertEqual(second.anim_wait.state().name, "Paused")
        w.close_toast(first.id)
        first.anim_out.setCurrentTime(500)
        first.anim_collapse.setCurrentTime(500)       # the second now sits where the first was
        self.assertEqual(second.anim_wait.state().name, "Running")

    def test_the_others_close_up_while_a_closed_toast_collapses(self):
        w = self.build()
        w.show_toast("one", "A")
        w.show_toast("two", "B")
        settle_in(w)
        slot = w.geometries()[0].box.height() + 7
        before = w.geometries()[1].box.y()
        first = w._items[0]
        w.close_toast(first.id)
        first.anim_out.setCurrentTime(500)
        self.assertEqual(first.phase, "collapse")
        first.anim_collapse.setCurrentTime(0)
        self.assertAlmostEqual(w.geometries()[1].box.y(), before)
        first.anim_collapse.setCurrentTime(250)       # easeOutCubic: 1 - 0.5^3
        self.assertAlmostEqual(w.geometries()[1].box.y(), before - slot * 0.875, places=2)
        first.anim_collapse.setCurrentTime(500)
        self.assertEqual(w.boxes(), 1)
        self.assertAlmostEqual(w.geometries()[0].box.y(), before - slot, places=3)

    def test_showing_again_adds_a_toast_instead_of_replacing_it(self):
        w = self.build()
        first = w.show_toast("one")
        second = w.show_toast("two")
        self.assertNotEqual(first, second)
        self.assertEqual((w.boxes(), w.phase(first), w.phase(second)), (2, "in", "in"))

    def test_close_toast_closes_one_by_id_or_all(self):
        w = self.build()
        a = w.show_toast("one")
        b = w.show_toast("two")
        settle_in(w)
        w.close_toast(a)
        self.assertEqual((w.phase(a), w.phase(b)), ("out", "shown"))
        w.close_toast()
        self.assertEqual((w.phase(a), w.phase(b)), ("out", "out"))
        self.assertFalse(w.is_open())


class Actions(QtCleanup):
    def build(self):
        qt_driver.app()
        w = toast.Toast(428, 200, "top right")
        w.resize(w.sizeHint())
        return self.shown(w)

    def test_geometry_of_the_action_band_and_its_buttons(self):
        g = toast.layout(428, 200, "top right", True, False, margin=0,
                         buttons=((85.0, 36.0), (91.0, 36.0)))
        self.assertAlmostEqual(g.toast.height(), 112.640625, places=3)
        self.assertAlmostEqual(g.box.height(), 114.515625, places=3)
        self.assertEqual((g.actions.x(), g.actions.width()), (g.toast.x(), 350))
        self.assertAlmostEqual(g.actions.y(), g.message.bottom() + 7)
        self.assertAlmostEqual(g.actions.height(), 54.5)
        first, second = g.buttons
        self.assertAlmostEqual(second.right(), g.actions.right() - 7 - 3.5)   # right aligned
        self.assertAlmostEqual(second.x() - first.right(), 3.5)
        self.assertAlmostEqual(first.y(), g.actions.y() + 1 + 7)

    def test_buttons_wrap_into_rows_of_the_widest_that_fits(self):
        g = toast.layout(428, 200, "top right", True, False, margin=0,
                         buttons=((105.0, 36.0), (190.0, 36.0), (120.0, 36.0)))
        a, b, c = g.buttons
        self.assertEqual(a.y(), b.y())
        self.assertAlmostEqual(c.y(), a.y() + 36)
        self.assertAlmostEqual(c.right(), g.actions.right() - 7 - 3.5)
        self.assertAlmostEqual(g.actions.height(), 90.5)

    def test_clicking_an_action_runs_it_and_closes_the_toast(self):
        w = self.build()
        calls = []
        tid = w.show_toast("hi", "t", "info", actions=[
            toast.ToastAction("Details", lambda: calls.append("details")),
            toast.ToastAction("Dismiss", lambda: calls.append("dismiss"), "primary")])
        settle_in(w)
        click_at(w, w.layout(tid).buttons[1].center())
        self.assertEqual(calls, ["dismiss"])
        self.assertEqual(w.phase(tid), "out")

    def test_an_action_returning_false_keeps_the_toast_open(self):
        w = self.build()
        tid = w.show_toast("hi", actions=[toast.ToastAction("Retry", lambda: False)])
        settle_in(w)
        click_at(w, w.layout(tid).buttons[0].center())
        self.assertEqual(w.phase(tid), "shown")

    def test_an_action_without_a_callback_just_closes(self):
        w = self.build()
        tid = w.show_toast("hi", actions=[toast.ToastAction("OK")])
        settle_in(w)
        click_at(w, w.layout(tid).buttons[0].center())
        self.assertEqual(w.phase(tid), "out")

    def test_the_action_signal_names_the_toast_and_the_button(self):
        w = self.build()
        seen = []
        w.actionTriggered.connect(lambda t, i: seen.append((t, i)))
        tid = w.show_toast("hi", actions=[toast.ToastAction("A"), toast.ToastAction("B")])
        settle_in(w)
        click_at(w, w.layout(tid).buttons[1].center())
        self.assertEqual(seen, [(tid, 1)])

    def test_a_click_on_the_rest_of_a_toast_with_actions_does_not_close_it(self):
        w = self.build()
        tid = w.show_toast("hi", "t", actions=[toast.ToastAction("OK")])
        settle_in(w)
        click_at(w, w.layout(tid).message.center())
        click_at(w, w.layout(tid).actions.topLeft() + QPointF(20, 20))
        self.assertEqual(w.phase(tid), "shown")

    def test_press_and_release_must_be_on_the_same_action(self):
        w = self.build()
        tid = w.show_toast("hi", actions=[toast.ToastAction("A"), toast.ToastAction("B")])
        settle_in(w)
        g = w.layout(tid)
        a, b = (QPoint(round(r.center().x()), round(r.center().y())) for r in g.buttons)
        QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b)
        self.assertEqual(w.phase(tid), "shown")

    def test_an_action_button_is_hovered_and_pressed_like_a_button(self):
        w = self.build()
        tid = w.show_toast("hi", actions=[toast.ToastAction("A")])
        settle_in(w)
        c = w.layout(tid).buttons[0].center()
        move(w, c.x(), c.y())
        self.assertEqual(w._items[0].buttons[0].state(), "hover")
        move(w, 2, 2)
        self.assertEqual(w._items[0].buttons[0].state(), "default")

    def test_an_unknown_action_variant_is_refused(self):
        w = self.build()
        with self.assertRaises(ValueError):
            w.show_toast("hi", actions=[toast.ToastAction("A", variant="purple")])


if __name__ == "__main__":
    unittest.main()

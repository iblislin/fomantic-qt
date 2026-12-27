# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The transition `glow` (#112): for a widget (``Transition``) and for one row of a ``Table``."""

import os
import re
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from fomantic_qt import table as T
from fomantic_qt import transition as tr
from harness import paths
from tests.qt_cleanup import QtCleanup

APP = QApplication.instance() or QApplication([])
MOMENTS = (0.0, 0.15, 0.3, 0.6, 1.0)


class FromTheCss(unittest.TestCase):
    def setUp(self):
        self.css = (paths.FOMANTIC / "dist" / "components" / "transition.css").read_text()

    def test_the_colour_the_moments_and_the_timing_are_those_of_the_css(self):
        frames = re.search(r"@keyframes glow \{(.*?)\n\}", self.css, re.S).group(1)
        steps = re.findall(r"(\d+)% \{\s*background-color: (#\w+);", frames)
        self.assertEqual(steps, [("0", "#fcfcfd"), ("30", tr.GLOW_COLOUR), ("100", "#fcfcfd")])
        self.assertEqual([k.offset for k in tr.STATIC["glow"].inward.keyframes], [0.0, 0.3, 1.0])
        rule = re.search(r"\.transition\.glow \{\s*animation-duration: (\d+)ms;\s*"
                         r"animation-timing-function: ([^;]+);", self.css)
        self.assertEqual((float(rule.group(1)), rule.group(2)),
                         (tr.STATIC["glow"].duration_ms(), tr.STATIC["glow"].easing_spec()))

    def test_the_light_comes_and_goes(self):
        easing = tr.STATIC["glow"].easing_spec()
        found = [tr.glow_light(p, easing) for p in MOMENTS]
        self.assertEqual((found[0], found[2], found[4]), (0.0, 1.0, 0.0))
        self.assertTrue(0.0 < found[1] < 1.0 and 0.0 < found[3] < 1.0, found)

    def test_a_dark_ground_gets_less_of_it(self):
        self.assertEqual(tr.glow_tint(1.0, QColor("#ffffff")).alphaF(), 1.0)
        self.assertAlmostEqual(tr.glow_tint(1.0, QColor("#1b1c1d")).alphaF(), tr.GLOW_DARK_PEAK, 3)
        self.assertEqual(tr.glow_tint(0.0, QColor("#ffffff")).alpha(), 0)

    def test_a_direction_is_refused(self):
        with self.assertRaises(ValueError):
            tr.parse_animation("glow in")
        self.assertEqual(tr.parse_animation("glow"), ("glow", None))


class OnAWidget(QtCleanup):
    def make(self, ground="#ffffff"):
        window = QWidget()
        palette = window.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(ground))
        window.setPalette(palette)
        window.setAutoFillBackground(True)
        label = QLabel("word", window)
        label.setGeometry(10, 10, 100, 30)
        window.resize(120, 50)
        self.shown(window)
        APP.processEvents()
        return window, label, tr.Transition(label, "transition visible")

    def at(self, transition, progress):
        anim = transition.animations()[0]
        anim.pause()
        anim.setCurrentTime(round(anim.duration() * progress))
        APP.processEvents()

    def pixel(self, window):
        return window.grab().toImage().pixelColor(int(105 * window.devicePixelRatio()), 14).name()

    def test_it_begins_and_ends_with_the_ground_that_is_there(self):
        for ground, lit in (("#ffffff", "#fff6cd"), ("#e0e1e2", "#fff6cd")):
            window, label, transition = self.make(ground)
            before = self.pixel(window)
            self.assertEqual(before, ground)
            self.assertTrue(transition.animate("glow"))
            seen = []
            for moment in (0.0, 0.3, 1.0):
                self.at(transition, moment) if moment < 1.0 else transition.stop()
                seen.append(self.pixel(window))
            self.assertEqual(seen, [ground, lit, ground])
            self.assertEqual((transition.is_animating(), label.isVisible(), label.graphicsEffect()),
                             (False, True, None))

    def test_a_second_glow_starts_again(self):
        _window, _label, transition = self.make()
        transition.animate("glow")
        self.at(transition, 0.3)
        self.assertEqual(transition.light(), 1.0)
        self.assertTrue(transition.animate("glow"))
        self.assertEqual((transition.light(), transition.queued()), (0.0, 0))
        self.assertEqual(transition.animations()[0].currentTime(), 0)

    def test_the_dark_ground_is_lit_but_not_to_the_full(self):
        window, _label, transition = self.make("#1b1c1d")
        transition.animate("glow")
        self.at(transition, 0.3)
        lit = QColor(self.pixel(window))
        self.assertTrue(0.15 < lit.lightnessF() < 0.45, lit.name())

    def test_a_hidden_widget_stays_hidden(self):
        _window, label, transition = self.make()
        label.hide()
        transition.animate("glow")
        transition.stop()
        self.assertFalse(label.isVisible())


class OnARow(QtCleanup):
    def make(self, rows=12, **options):
        options.setdefault("striped", True)
        table = T.Table(("Word", "From"), tuple((f"w{i}", "you") for i in range(rows)), width=300.0,
                        **options)
        self.shown(table)
        APP.processEvents()
        return table

    def at(self, table, row, progress):
        anim = table.glow_animation(row)
        anim.pause()
        anim.setCurrentTime(round(anim.duration() * progress))
        APP.processEvents()

    def pixel(self, table, row):
        rect = table._layout.rows[row]
        ratio = table.devicePixelRatio()
        return table.grab().toImage().pixelColor(int((rect.right() - 4) * ratio),
                                                 int(rect.center().y() * ratio)).name()

    def test_the_row_lights_up_and_goes_back_to_its_own_ground(self):
        table = self.make(selectable=True)
        table.set_rows((("a", "b"), T.RowSpec(("c", "d"), "positive"), ("e", "f"), ("g", "h")))
        APP.processEvents()
        for row in (1, 2, 3):           # a state, plain, striped
            before = self.pixel(table, row)
            table.glow_row(row)
            self.at(table, row, 0.0)
            self.assertEqual(self.pixel(table, row), before)
            self.at(table, row, 0.3)
            self.assertEqual(self.pixel(table, row), tr.GLOW_COLOUR, (row, table.row_glow(row)))
            self.assertNotEqual(self.pixel(table, 0), tr.GLOW_COLOUR, "the control: that row alone")
            table.glow_animation(row).setCurrentTime(table.glow_animation(row).duration())
            APP.processEvents()
            self.assertEqual((self.pixel(table, row), table.row_glow(row)), (before, 0.0))

    def test_again_on_the_same_row_starts_again_with_one_animation(self):
        table = self.make()
        table.glow_row(2)
        first = table.glow_animation(2)
        self.at(table, 2, 0.3)
        table.glow_row(2)
        self.assertIs(table.glow_animation(2), first)
        self.assertEqual((table.row_glow(2), first.currentTime()), (0.0, 0))

    def test_no_motion_wanted(self):
        table = self.make()
        table.glow_row(1, animate=False)
        self.assertIsNone(table.glow_animation(1))
        table.glow_row(1)
        table.glow_row(1, animate=False)
        self.assertEqual((table.glow_animation(1), table.row_glow(1)), (None, 0.0))

    def test_no_such_row(self):
        with self.assertRaises(IndexError):
            self.make().glow_row(12)

    def test_a_row_that_stays_keeps_its_glow_and_another_one_ends_it(self):
        table = self.make(rows=3)
        table.glow_row(0)
        table.glow_row(1)
        table.set_rows((("w0", "you"), ("new", "you"), ("w2", "you")))
        self.assertIsNotNone(table.glow_animation(0))
        self.assertIsNone(table.glow_animation(1))
        table.set_rows(())
        self.assertIsNone(table.glow_animation(0))

    def test_a_frame_paints_the_rows_that_glow_and_no_others(self):
        table = self.make(rows=200)
        for row in range(10):
            table.glow_row(row)
        for row in range(10):
            table.glow_animation(row).pause()
        APP.processEvents()
        areas = []

        class Spy(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.Paint:
                    areas.append(event.region().boundingRect())
                return False
        spy = Spy()
        table.installEventFilter(spy)
        table.glow_animation(4).setCurrentTime(300)
        APP.processEvents()
        table.removeEventFilter(spy)
        self.assertTrue(areas, "the control: it painted")
        row = table._layout.rows[4]
        self.assertLessEqual(max(a.height() for a in areas), row.height() + 2)

    def test_the_light_is_lit_on_a_clock(self):
        table = self.make(rows=2)
        table.glow_row(0)
        anim = table.glow_animation(0)
        self.assertEqual((anim.duration(), anim.state()), (2000, anim.State.Running))


if __name__ == "__main__":
    unittest.main()

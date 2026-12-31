# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``fomantic_qt.contrib.underline_link`` (#97): the line of the website fomantic-ui.com. Not a part of
Fomantic-UI, so these tests are its whole acceptance."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QAbstractAnimation, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from fomantic_qt.contrib.underline_link import UnderlineLink, UnderlineLinkText
from fomantic_qt.link import OUTSET, TextLink
from tests import less_motion
from tests.test_link import LONG, Base, render, two

Running = QAbstractAnimation.State.Running


class CountingText(UnderlineLinkText):
    def __init__(self, *args, **kw):
        self.asked: list = []
        super().__init__(*args, **kw)

    def update(self, *args) -> None:
        self.asked.append(args[0] if args else self.rect())
        super().update(*args)


class UnderlineTest(Base):
    def at(self, w, index: int, ms: int) -> None:
        anim = w._underlines[index].anim
        anim.pause()
        anim.setCurrentTime(ms)

    def drawn(self, w, rect) -> list[int]:
        """The columns of ``rect`` that hold ink of the line (blue, on the row of the line)."""
        img, y = render(w), int(rect.y())
        return [x for x in range(int(rect.x()) - 2, int(rect.right()) + 3)
                if 0 <= x < img.width() and img.pixelColor(x, y).blue() > img.pixelColor(x, y).red() + 40
                and img.pixelColor(x, y - 0).alpha() == 255]

    def test_the_line_grows_from_the_middle_to_the_width_of_the_text_in_200_ms(self):
        w = UnderlineLink("A link with a line", width=None)
        self.window(w)
        (line,) = w.underline_rects(0)
        text = w.layout_now().rects(0)[0]
        self.assertEqual((line.width(), line.height()), (text.width(), 1.0))
        self.assertEqual(line.y(), OUTSET + text.bottom() - 2)
        self.assertEqual(w.underline(0), 0.0)
        QTest.mouseMove(*self.point(w, 0))
        self.app.processEvents()
        anim = w._underlines[0].anim
        self.assertEqual((anim.state(), anim.duration()), (Running, 200))
        seen = []
        for ms in (0, 50, 100, 150, 200):
            self.at(w, 0, ms)
            seen.append(w.underline(0))
        self.assertEqual((seen[0], seen[-1]), (0.0, 1.0))
        self.assertEqual(seen, sorted(seen))
        self.assertGreater(seen[2], 0.7)                # (`ease`, not a straight line)
        self.at(w, 0, 100)
        half = self.drawn(w, line)
        anim.setCurrentTime(200)
        full = self.drawn(w, line)
        self.assertAlmostEqual(len(full), line.width(), delta=2)
        self.assertLess(len(half), len(full))
        self.assertAlmostEqual((half[0] + half[-1]) / 2, (full[0] + full[-1]) / 2, delta=1)
        self.assertEqual(render(w).pixelColor(int(line.center().x()), int(line.y())).name(), "#2c76bf")

    def test_it_goes_back_when_the_pointer_and_the_focus_are_gone(self):
        other, w = QPushButton("b"), UnderlineLink("A link")
        self.window(other, w)
        w.setFocus(Qt.FocusReason.TabFocusReason)
        w._underlines[0].anim.setCurrentTime(200)
        self.assertEqual(w.underline(0), 1.0)
        w.set_hover(0)
        w.set_hover(None)
        self.assertEqual(w._underlines[0].end, 1.0)         # (the focus still holds it)
        other.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertEqual(w._underlines[0].end, 0.0)
        w._underlines[0].anim.setCurrentTime(200)
        self.assertEqual(w.underline(0), 0.0)

    def test_each_link_and_each_line_has_its_own(self):
        w = UnderlineLinkText(two(), width=360)
        self.window(w)
        w.set_hover(1)
        self.at(w, 1, 200)
        self.assertEqual((w.underline(0), w.underline(1)), (0.0, 1.0))
        long = UnderlineLinkText(LONG, width=200)
        self.window(long)
        first, second = long.underline_rects(0)
        self.assertNotEqual((first.y(), first.width()), (second.y(), second.width()))
        long.set_hover(0)
        self.at(long, 0, 200)
        for line in (first, second):
            self.assertAlmostEqual(len(self.drawn(long, line)), line.width(), delta=2)

    def test_a_frame_repaints_only_the_lines_of_the_link(self):
        w = CountingText(("before ", *LONG), width=200)
        self.window(w)
        w.set_hover(0)
        w.asked.clear()
        for ms in range(10, 200, 20):
            w._underlines[0].anim.setCurrentTime(ms)
        lines = [r.toAlignedRect() for r in w.underline_rects(0)]
        self.assertEqual(len(w.asked), 10 * len(lines))
        self.assertEqual({r.getRect() for r in w.asked}, {r.getRect() for r in lines})
        self.assertLessEqual(max(r.height() for r in w.asked), 1)

    def test_it_runs_whatever_the_setting_for_less_motion_says(self):
        with less_motion.asked_for():
            w = UnderlineLink("A link")
            self.window(w)
            w.set_hover(0)
            self.assertEqual(w._underlines[0].anim.state(), Running)

    def test_a_hidden_widget_does_not_animate_and_new_parts_have_new_lines(self):
        w = UnderlineLinkText(two(), width=360)
        w.set_hover(0)                                      # not shown yet: there at once
        self.assertEqual(w.underline(0), 1.0)
        self.window(QPushButton("b"), w)                    # (the button has the focus, not a link)
        w.set_hover(1)
        w.hide()
        self.assertEqual((w.underline(0), w.underline(1)), (0.0, 1.0))
        self.assertNotEqual(w._underlines[1].anim.state(), Running)
        w.set_parts((TextLink("one"),))
        self.assertEqual((len(w._underlines), w.underline(0)), (1, 0.0))


if __name__ == "__main__":
    unittest.main()

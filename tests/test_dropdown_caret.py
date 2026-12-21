# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.dropdown: the caret is the solid down triangle of Fomantic's Dropdown icon font.

Read in headless Chromium (`.ui.selection.dropdown > .dropdown.icon`, 196 x 38 box at (20, 20)):
the icon element is 29 x 36.58 px at (183.42, 21) with 11 px of padding, so its content box is the
glyph's 7 px advance; the glyph's ink spans 6.9 px from the content box's left edge, and 5.1 to
9.0 px under its top; the colour is rgba(0,0,0,.87) at opacity .5 (1 when focused or open). A
Button with a menu draws the same glyph, so both use ``button.caret_polygon``.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt import button
from fomantic_qt.dropdown import Dropdown
from tests.qt_cleanup import QtCleanup


class CaretTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, **kw):
        win = QWidget()
        win.resize(400, 200)
        win.setStyleSheet("background: #fff")
        self.track(win)
        d = Dropdown(["Apple", "Banana"], "Choose", None, win, **kw)
        d.resize(d.sizeHint())
        d.move(14, 14)
        win.show()
        d.clearFocus()
        win.setFocus()
        QApplication.processEvents()
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        return d

    def picture(self, d):
        img = QImage(d.size(), QImage.Format.Format_ARGB32)
        img.fill(0)
        d.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def test_the_caret_box_is_one_em_of_the_icon_font(self):
        b = self.make().caret_box()
        self.assertEqual((b.width(), b.height()), (12.0, 12.0))

    def test_the_caret_box_is_centred_on_the_glyph_advance(self):
        d = self.make()
        _, inner, _ = d.icon_rects()
        self.assertAlmostEqual(d.caret_box().center().x(), inner.center().x(), places=6)
        self.assertAlmostEqual(d.caret_box().y() - inner.y(), 0.9, places=6)

    def test_the_triangle_is_where_chromium_has_its_ink(self):
        d = self.make()
        poly = button.caret_polygon(d.caret_box()).boundingRect()
        content = d.icon_rects()[1]
        self.assertAlmostEqual(poly.left() - content.left(), 0.0, delta=0.01)       # ink from the left edge
        self.assertAlmostEqual(poly.width(), 7.0, delta=0.01)                       # 6.9 px in Chromium
        self.assertAlmostEqual(poly.top() - content.top(), 5.1, delta=0.01)
        self.assertAlmostEqual(poly.bottom() - content.top(), 8.85, delta=0.2)    # 9.0 in Chromium

    def test_the_ink_of_the_picture_is_a_triangle_not_a_chevron(self):
        d = self.make()
        img = self.picture(d)
        b = d.caret_box()
        dark = {}
        for y in range(round(b.top()), round(b.bottom())):
            dark[y] = sum(255 - img.pixelColor(x, y).lightness()
                          for x in range(round(b.left()), round(b.right())))
        rows = [y for y, v in dark.items() if v > 40]
        self.assertTrue(rows)
        widths = [dark[y] for y in rows]
        self.assertEqual(widths, sorted(widths, reverse=True))      # widest at the top, narrowing down
        self.assertGreater(widths[0], 2 * widths[-1])

    def test_it_is_drawn_the_same_way_as_the_button_caret(self):
        # one drawing code: the polygon of the button module
        self.assertIs(__import__("fomantic_qt.dropdown", fromlist=["x"]).caret_polygon,
                      button.caret_polygon)

    def test_the_caret_is_lighter_until_the_box_has_the_focus(self):
        d = self.make()
        before = self.picture(d)
        d.setFocus()
        for t in d.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        QApplication.processEvents()
        after = self.picture(d)
        b = d.caret_box()
        x, y = round(b.center().x()), round(b.top() + 5)
        self.assertLess(after.pixelColor(x, y).lightness(), before.pixelColor(x, y).lightness())

    def test_an_error_dropdown_has_a_red_caret(self):
        d = self.make(error=True)
        b = d.caret_box()
        c = self.picture(d).pixelColor(round(b.center().x()), round(b.top() + 5))
        self.assertGreater(c.red(), c.green() + 20)


if __name__ == "__main__":
    unittest.main()

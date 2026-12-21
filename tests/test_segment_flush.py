# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.segment.Segment(flush=True): the widget is the border box (issue #52).

Read in headless Chromium on Fomantic-UI 2.9.4, in a 400 px wide container, a `ui two top attached
buttons` group (x -1, 402 x 36) and a `ui bottom attached segment` under it (x -1, y 36, 402 x 49):
the segment's box has the group's edges, and its `0 2px 1px -1px rgba(34,36,38,.15)` shadow is
the only ink outside it, 2 px under it. Its top border is gone (the group's bottom is its edge)
and its sides and bottom have the border #d4d4d5.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt.segment import PAINT_OUTSET, Segment, resolve, shadow_reach


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def picture(self, w):
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(0xffffffff)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img

    def seg(self, *args, **kw):
        w = Segment(*args, **kw)
        w.resize(w.sizeHint())
        self.addCleanup(w.deleteLater)
        return w


class ChromiumTest(Base):
    def test_a_bottom_attached_segment_under_buttons_is_the_boxes_size(self):
        w = self.seg("Some text in the segment", attached="bottom", follows_attached=True,
                     width=402, flush=True)
        self.assertEqual(w.box_rect().getRect(), (0.0, 0.0, 402.0, 49.0))      # 402 x 49
        self.assertEqual(w.margins, (0.0, 0.0, 2.0, 0.0))                      # the shadow, 2 px
        self.assertEqual((w.sizeHint().width(), w.sizeHint().height()), (402, 51))

    def test_the_edges_of_the_box_are_the_edges_of_the_widget(self):
        w = self.seg("Some text", attached="bottom", follows_attached=True, width=402,
                     flush=True)
        img = self.picture(w)
        border = (212, 212, 213)
        px = lambda x, y: (lambda c: (c.red(), c.green(), c.blue()))(img.pixelColor(x, y))
        self.assertEqual(px(0, 25), border)              # the left border is the widget's first column
        self.assertEqual(px(401, 25), border)            # and the right one its last
        self.assertEqual(px(200, 0), (255, 255, 255))    # no top border: it follows the buttons
        self.assertEqual(px(200, 48), border)            # the bottom border
        self.assertEqual(px(200, 49), (226, 226, 226))   # the shadow under it (225 in Chromium)

    def test_a_top_attached_segment_has_no_room_at_all(self):
        w = self.seg("x", attached="top", width=402, flush=True)
        self.assertEqual(w.margins, (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(w.box_rect().size().toSize(), w.size())

    def test_the_shadow_reach_is_what_paint_box_draws(self):
        s = resolve(attached="bottom")
        top, right, bottom, left = shadow_reach(s.box.shadows)
        self.assertEqual((top, bottom), (0, 2))
        self.assertLessEqual(max(right, left), 1)            # the blur leaks under a px at the sides
        self.assertEqual(shadow_reach(resolve(attached="top").box.shadows), (0, 0, 0, 0))
        self.assertEqual(shadow_reach([]), (0, 0, 0, 0))


class DefaultTest(Base):
    def test_without_flush_nothing_changes(self):
        w = self.seg("x", attached="bottom", width=402)
        self.assertEqual(w.margins, (float(PAINT_OUTSET), float(PAINT_OUTSET) - 1,
                                     float(PAINT_OUTSET), float(PAINT_OUTSET) - 1))
        self.assertEqual(w.box_rect().x(), 17.0)
        self.assertFalse(w.flush)

    def test_a_plain_segment_is_not_flush_by_default(self):
        w = self.seg("x", width=300)
        self.assertEqual(w.box_rect().getRect()[:2], (18.0, 18.0))
        self.assertEqual(w.sizeHint().height(), round(w.box_height()) + 36)


class OtherVariantsTest(Base):
    def test_a_raised_segment_keeps_the_room_for_its_shadow_on_every_side(self):
        w = self.seg("x", variant="raised", width=300, flush=True)
        top, right, bottom, left = w.margins
        self.assertTrue(all(v > 0 for v in (top, right, bottom, left)))
        self.assertLess(max(w.margins), PAINT_OUTSET)
        # nothing of the shadow is cut: its ink (alpha 1/255 or more), measured from the box,
        # is what the segment with the full outset draws
        plain = self.seg("x", variant="raised", width=300)

        def ink(widget):
            img = QImage(widget.size(), QImage.Format.Format_ARGB32)
            img.fill(0)
            widget.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
            pts = [(x, y) for y in range(img.height()) for x in range(img.width())
                   if img.pixelColor(x, y).alpha() >= 1]
            box = widget.box_rect()
            return (min(x for x, _ in pts) - box.x(), min(y for _, y in pts) - box.y(),
                    max(x for x, _ in pts) + 1 - box.right(), max(y for _, y in pts) + 1 - box.bottom())

        self.assertEqual(ink(w), ink(plain))

    def test_a_basic_segment_has_no_shadow_so_no_room(self):
        w = self.seg("x", variant="basic", width=300, flush=True)
        self.assertEqual(w.margins, (0.0, 0.0, 0.0, 0.0))

    def test_a_stacked_segment_cannot_be_flush(self):
        with self.assertRaises(ValueError):
            Segment("x", variant="stacked", flush=True)

    def test_a_flush_segment_with_content_sizes_by_its_layout(self):
        from PySide6.QtWidgets import QLabel
        w = Segment(width=402, attached="bottom", follows_attached=True, flush=True)
        label = QLabel("a widget")
        w.content_layout.addWidget(label)
        self.addCleanup(w.deleteLater)
        w.resize(w.sizeHint())
        # the layout's margins are the borders and padding only: no outset of 18 px
        self.assertEqual(w.content_layout.contentsMargins().left(), 1 + 14)
        self.assertEqual(w.content_layout.contentsMargins().top(), 0 + 14)
        self.assertEqual(w.content_layout.contentsMargins().bottom(), 14 + 1 + 2)

    def test_a_flush_placeholder_segment_has_its_min_height_less_the_outset(self):
        w = Segment(variant="placeholder", width=300, flush=True)
        self.addCleanup(w.deleteLater)
        w.resize(w.sizeHint())
        plain = Segment(variant="placeholder", width=300)
        self.addCleanup(plain.deleteLater)
        plain.resize(plain.sizeHint())
        self.assertLess(w.sizeHint().height(), plain.sizeHint().height())
        self.assertEqual(plain.sizeHint().height() - w.sizeHint().height(),
                         2 * PAINT_OUTSET - sum(w.margins[0::2]))


if __name__ == "__main__":
    unittest.main()

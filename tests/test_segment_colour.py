# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Segment(colour=...)``: `.ui.red.segment` (#95). The harness compares each colour and each form with the
browser; here are the forms that depend on what is above the segment, and a change at run time."""

import unittest
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPoint, QRect
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from fomantic_qt import segment
from fomantic_qt._box import inner_radii
from fomantic_qt._css import css_colour as rgba
from fomantic_qt.dimmer import DimmableSegment
from fomantic_qt.segment import COLOURS, Segment, resolve
from tests.qt_cleanup import QtCleanup

RED = "rgba(219, 40, 40, 1)"


class Counter(QObject):
    """Counts the events of one kind that an object gets."""

    def __init__(self, kind, *watched):
        super().__init__()
        self.kind, self.seen = kind, 0
        for obj in watched:
            obj.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += event.type() == self.kind
        return False


class CascadeTest(unittest.TestCase):
    def test_the_line_is_in_every_form(self):
        """`.ui.ui.ui.ui.ui.red.segment:not(.inverted)` beats each `border` and `border-top` rule."""
        forms = [{"variant": v} for v in segment.VARIANTS] + [
            {"variant": "vertical", "first": False}, {"attached": "top"}, {"attached": "bottom"},
            {"attached": "bottom", "follows_attached": True}, {"variant": "basic", "placeholder": True}]
        for form in forms:
            plain, red = resolve(**form), resolve(**form, colour="red")
            with self.subTest(**form):
                self.assertEqual(red.box.border_width, (2.0, *plain.box.border_width[1:]))
                self.assertEqual(rgba(red.box.border_colors[0]), RED)
                self.assertEqual([rgba(c) for c in red.box.border_colors[1:]],
                                 [rgba(c) for c in plain.box.border_colors[1:]])
                for name in ("background", "padding", "radius"):
                    self.assertEqual(getattr(red.box, name), getattr(plain.box, name))
                self.assertEqual((red.overhang, red.min_height, red.page),
                                 (plain.overhang, plain.min_height, plain.page))

    def test_an_unknown_colour(self):
        for name in ("primary", "secondary", "#ff0000", ""):
            with self.assertRaises(ValueError):
                resolve(colour=name)

    def test_the_inner_radius_of_a_corner_is_that_of_its_own_borders(self):
        self.assertEqual(inner_radii(4.0, (2.0, 1.0, 1.0, 1.0)), (2.0, 2.0, 3.0, 3.0))
        self.assertEqual(inner_radii((4.0, 4.0, 0.0, 0.0), (1.0, 1.0, 1.0, 1.0)), (3.0, 3.0, 0.0, 0.0))


class SubclassTest(QtCleanup):
    def test_a_style_of_a_subclass_is_not_asked_for_before_the_subclass_is_ready(self):
        """(0.24.0 asked for it in the constructor of Segment, #95)"""
        for base in (Segment, DimmableSegment):
            class Dark(base):
                def __init__(self):
                    super().__init__("Text")
                    self.border = (5.0, 1.0, 1.0, 1.0)      # after the constructor of the library

                def style_now(self):
                    s = super().style_now()
                    return replace(s, box=replace(s.box, border_width=self.border))
            with self.subTest(base.__name__):
                seg, plain = Dark(), base("Text")
                margins = seg.content_layout.contentsMargins()
                self.assertEqual(margins, plain.content_layout.contentsMargins())
                seg.set_colour("red")                       # now the style of the subclass counts
                self.assertEqual(seg.content_layout.contentsMargins().top(), margins.top() + 4)


class RunTimeTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def page(self, seg: Segment, *inside: QWidget) -> QWidget:
        """The segment in a column between two labels."""
        for w in inside:
            seg.content_layout.addWidget(w)
        page = QWidget()
        column = QVBoxLayout(page)
        page.above, page.below = QLabel("above"), QLabel("below")
        for w in (page.above, seg, page.below):
            column.addWidget(w)
        column.addStretch(1)
        page.resize(420, 400)
        self.shown(page)
        QApplication.processEvents()
        return page

    def test_the_box_is_a_pixel_taller_and_the_content_moves_by_it(self):
        child = QLabel("00:12")
        child.setFixedHeight(30)
        seg = Segment(width=None, flush=True)
        page = self.page(seg, child)
        before = seg.height(), seg.box_rect().height(), child.geometry(), page.below.y(), page.above.y()
        seg.set_colour("red")
        QApplication.processEvents()
        height, box, at, below, above = before
        self.assertEqual((seg.height(), seg.box_rect().height()), (height + 1, box + 1))
        self.assertEqual(child.geometry(), QRect(at.x(), at.y() + 1, at.width(), at.height()))
        self.assertEqual((page.below.y(), page.above.y()), (below + 1, above))
        seg.set_colour(None)
        QApplication.processEvents()
        self.assertEqual((seg.height(), seg.box_rect().height(), child.geometry(), page.below.y(),
                          page.above.y()), before)

    def test_a_form_without_a_border_is_two_pixels_taller(self):
        for variant in ("basic", "vertical"):
            seg = Segment("text", variant)
            height = seg.sizeHint().height()
            seg.set_colour("teal")
            self.assertEqual(seg.sizeHint().height(), height + 2, variant)

    def test_the_widgets_stay_and_no_other_colour_makes_a_layout(self):
        """A recording that switches the line on and off: nothing is built again."""
        child = QLabel("00:12")
        seg = Segment(width=None)
        page = self.page(seg, child)
        shown = Counter(QEvent.Type.Hide, child, seg)
        for name in ("red", None, "red"):
            seg.set_colour(name)
            QApplication.processEvents()
        self.assertEqual(shown.seen, 0)
        self.assertIs(child.parentWidget(), seg)
        layouts, paints = Counter(QEvent.Type.LayoutRequest, page), Counter(QEvent.Type.Paint, seg)
        seg.set_colour("red")               # the value it has
        QApplication.processEvents()
        self.assertEqual((layouts.seen, paints.seen), (0, 0))

    def test_a_wrong_colour_changes_nothing(self):
        seg = Segment("text", colour="red")
        with self.assertRaises(ValueError):
            seg.set_colour("primary")
        self.assertEqual(seg.colour(), "red")
        with self.assertRaises(ValueError):
            Segment("text", colour="primary")

    def test_the_line_is_painted_in_each_colour(self):
        seg = self.track(Segment("text", width=200, flush=True))
        for name in COLOURS:
            seg.set_colour(name)
            seg.resize(seg.sizeHint())
            img = QImage(seg.size(), QImage.Format.Format_RGB32)
            img.fill(QColor("white"))
            seg.render(img, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
            x, y = 100, round(seg.box_rect().top())
            line = [img.pixelColor(x, y + i).name() for i in range(3)]
            self.assertEqual(line, [segment.TOKENS[name]] * 2 + ["#ffffff"], name)

    def test_a_placeholder_keeps_its_least_height(self):
        """`min-height: 18rem` is that of the border box: an empty box does not grow."""
        seg = Segment(variant="placeholder")
        height = seg.sizeHint().height()
        seg.set_colour("red")
        self.assertEqual(seg.sizeHint().height(), height)
        self.assertEqual(seg.content_layout.contentsMargins().top(),
                         round(seg.margins[0]) + 2 + 14)

    def test_the_dimmer_leaves_the_line_free(self):
        seg = self.track(DimmableSegment("text"))
        top = seg.dimmer_rect().top()
        seg.set_colour("red")
        self.assertEqual(seg.dimmer_rect().top(), top + 1)
        self.assertEqual(seg.dimmer.geometry().top(), round(top) + 1)


if __name__ == "__main__":
    unittest.main()

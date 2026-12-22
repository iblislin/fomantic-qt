# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.form.FormField: widgets in the label row (issue #47).

Read in headless Chromium on Fomantic-UI 2.9.4, in a 368 px wide `.ui.form .field`: a basic label
(`<div class="ui basic label">Needs restart</div>`) after the text "Name" is an inline-block, aligned
on the text's baseline. It is 88.97 x 25.97 px and starts 38 px from the left (the text's advance
and one space), at the top of the row, so the row is 25.97 px tall, and the input starts 4 px
under it (y 29.97). The text sits lower in the row than without the label: its baseline is the
label's. When the text is long, the label wraps to a row of its own, at x = 0. The `required` mark
(`label::after`) follows the last inline content, the badge. A toggle at the right end (a float)
is at the top of the row with its right edge at the field's.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import QWidget

from fomantic_qt import form
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.label import Label

LONG = "A label that is long enough to wrap in this narrow field of text"


class Box(QWidget):
    """A widget of a given size, with or without a text baseline."""

    def __init__(self, w, h, base=None, parent=None):
        super().__init__(parent)
        self._size, self._base = QSize(w, h), base
        if base is not None:
            self.baseline = lambda: base

    def sizeHint(self):
        return self._size


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def field(self, label="Name", *, after=(), end=(), width=368, **kw):
        f = form.FormField(label, width=width, **kw)
        for w in after:
            f.add_label_widget(w, "after")
        for w in end:
            f.add_label_widget(w, "end")
        f.resize(f.sizeHint())
        self.addCleanup(f.deleteLater)
        return f

    def picture(self, w):
        img = QImage(w.size(), QImage.Format.Format_ARGB32)
        img.fill(0xffffffff)
        w.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img


class BadgeTest(Base):
    def test_a_badge_after_the_text_is_where_chromium_has_it(self):
        badge = Label("Needs restart", basic=True)
        f = self.field(after=[badge])
        self.assertEqual(badge.geometry().getRect(), (38, 0, 89, 26))      # 38, 0, 88.97 x 25.97
        self.assertEqual(f.input_rect().y(), 30.0)                          # 29.97
        self.assertEqual(f.sizeHint().height(), 68)                         # + 38

    def test_the_text_moves_down_to_the_badges_baseline(self):
        f = self.field(after=[Label("Needs restart", basic=True)])
        plain = self.field()
        self.assertEqual(plain.label_rect().top(), 0.0)
        self.assertAlmostEqual(f.label_rect().top(), 2.0, delta=0.01)   # the badge's baseline is 2 px lower
        lay = f._label_layout(f._width)
        self.assertEqual(lay.rows[0].height, 26.0)

    def test_label_rect_stays_the_text(self):
        f = self.field(after=[Label("Needs restart", basic=True)])
        r = f.label_rect()
        self.assertEqual((r.x(), r.width(), r.height()), (0.0, 368.0, 20.0))
        self.assertEqual(f.label_lines(), ["Name"])

    def test_a_field_without_widgets_is_what_it_was(self):
        f = self.field()
        self.assertEqual((f.label_rect().getRect(), f.input_rect().y(), f.sizeHint().height()),
                         ((0.0, 0.0, 368.0, 20.0), 24.0, 62))
        e = self.field(error=True, prompt="Bad")
        self.assertEqual(e.label_widgets(), [])

    def test_a_long_text_wraps_and_the_badge_goes_to_a_row_of_its_own(self):
        badge = Label("Restart", basic=True)
        f = self.field(LONG, after=[badge])
        self.assertEqual(f.label_lines(), [LONG])
        self.assertEqual(badge.geometry().getRect(), (0, 20, 57, 26))      # (0, 20, 56.97, 25.97)
        self.assertEqual(f.input_rect().y(), 50.0)                          # 49.97
        self.assertEqual(f.sizeHint().height(), 88)                         # 45.97 + 4 + 38

    def test_the_badge_stays_on_the_last_line_when_it_fits(self):
        badge = Label("x", basic=True)
        f = self.field("Name of the field", after=[badge], width=90)
        lines = f.label_lines()
        self.assertGreater(len(lines), 1)
        row = f._label_layout(f._width).placed[0][2]
        self.assertEqual(row, len(lines) - 1)

    def test_two_badges_are_a_space_apart(self):
        a, b = Label("One", basic=True), Label("Two", basic=True)
        f = self.field(after=[a, b])
        gap = f.style_now().label
        from fomantic_qt._box import text_width
        space = text_width(" ", gap.font_px, gap.font_weight)
        self.assertAlmostEqual(b.geometry().x() - (a.geometry().x() + a.width()), space, delta=1.0)

    def test_the_required_mark_follows_the_badge(self):
        badge = Label("Needs restart", basic=True)
        f = self.field(required=True, after=[badge])
        mark = f._label_layout(f._width).mark
        self.assertAlmostEqual(mark[0], 38 + 88.97 + 2.6, delta=1.0)
        self.assertEqual(mark[1], 0)

    def test_the_required_mark_gets_a_line_when_nothing_fits_after_the_badge(self):
        f = self.field("Name", required=True, after=[Label("x" * 40, basic=True)], width=250)
        lay = f._label_layout(f._width)
        self.assertEqual(f.label_lines()[-1], "")
        self.assertEqual(lay.mark[1], len(lay.rows) - 1)


class EndTest(Base):
    def test_an_end_widget_has_its_right_edge_at_the_fields(self):
        t = Checkbox("No limit", "toggle")
        f = self.field(end=[t])
        self.assertEqual(t.geometry().x() + t.box_rect().right(), 368.0)
        self.assertEqual(f.label_widgets(), [t])

    def test_the_text_wraps_in_the_width_the_end_widgets_leave(self):
        t = Checkbox("No limit", "toggle")
        plain = self.field(LONG, width=260)
        with_end = self.field(LONG, end=[t], width=260)
        self.assertLess(len(plain.label_lines()), len(with_end.label_lines()))

    def test_the_end_widget_is_on_the_first_row_with_the_text(self):
        t = Checkbox("No limit", "toggle")
        f = self.field(LONG, end=[t], width=260)
        lay = f._label_layout(f._width)
        self.assertEqual([r for _, _, r in lay.placed], [0])

    def test_two_end_widgets_keep_their_order(self):
        a, b = Box(30, 20, 14), Box(40, 20, 14)
        self.field(end=[a, b])
        self.assertLess(a.geometry().x(), b.geometry().x())
        self.assertEqual(b.geometry().right() + 1, 368)

    def test_a_toggle_at_the_end_is_at_the_top_of_the_row_as_chromium_floats_it(self):
        # Chromium: the float is at y 0 with its right edge at 368; the row stays 20 px (the
        # float is not counted) and the input is at y 24
        t = Checkbox("No limit", "toggle")
        f = self.field(end=[t])
        box = f.box_rect()          # (the toggle's ink margin is 1 px above it)
        self.assertEqual(box.getRect(), (0.0, 1.0, 368.0, 62.0))
        self.assertEqual(t.geometry().y() + t.box_rect().y(), box.top())
        self.assertEqual(f.input_rect().y() - box.top(), 24.0)
        self.assertEqual(f.label_rect().getRect(), (0.0, box.top(), 368.0, 20.0))

    def test_a_badge_and_a_toggle_share_the_row(self):
        badge, t = Label("Needs restart", basic=True), Checkbox("No limit", "toggle")
        f = self.field(after=[badge], end=[t])
        top = f.box_rect().top()
        self.assertEqual(t.geometry().y() + t.box_rect().y(), top)         # the top of the row
        self.assertEqual(badge.geometry().translated(0, -round(top)).getRect(), (38, 0, 89, 26))
        self.assertEqual(f.input_rect().y() - top, 30.0)                    # the badge's row

    def test_an_end_widget_does_not_move_the_text(self):
        plain = self.field()
        f = self.field(end=[Box(40, 30, base=24)])
        self.assertEqual(f.label_rect().top(), plain.label_rect().top())

    def test_the_text_line_and_a_widget_are_aligned_on_their_baselines(self):
        w = Box(40, 30, base=24)                        # its baseline is 24 px down
        f = self.field(after=[w])
        lay = f._label_layout(f._width)
        row = lay.rows[0]
        text_base = row.top + row.base
        self.assertEqual(w.geometry().y() + 24, round(text_base))
        self.assertGreaterEqual(row.height, 30.0)

    def test_a_widget_without_a_baseline_is_centred_on_the_line(self):
        w = Box(40, 40)
        f = self.field(after=[w])
        lay = f._label_layout(f._width)
        centre_of_line = lay.text_top + 10.0
        self.assertAlmostEqual(w.geometry().y() + 20.0, centre_of_line, delta=1.0)

    def test_a_tall_widget_makes_the_row_taller(self):
        f = self.field(after=[Box(40, 44, base=30)])
        self.assertGreaterEqual(f.input_rect().y(), 44 + 4)

    def test_a_float_taller_than_the_row_stops_short_of_the_input(self):
        f = self.field(end=[Box(40, 44, base=30)])
        self.assertEqual(f.input_rect().y(), 44.0)             # the row is 40 and the gap 4

    def test_a_short_widget_does_not_change_the_row(self):
        f = self.field(after=[Box(40, 12, base=9)])
        self.assertEqual((f.input_rect().y(), f.label_rect().top()), (24.0, 0.0))


class NoLabelTest(Base):
    def test_a_row_of_widgets_without_a_label(self):
        t = Checkbox("No limit", "toggle")
        f = self.field(None, end=[t])
        lay = f._label_layout(f._width)
        self.assertEqual(f.label_lines(), [])
        self.assertTrue(f.label_rect().isEmpty() or f.label_rect().height() == 0.0)
        self.assertGreater(f.input_rect().y(), t.box_rect().height())      # the row, then the gap
        self.assertEqual(len(lay.rows), 1)


class LayoutTest(Base):
    def test_the_field_that_follows_its_layout_wraps_at_the_width_it_gets(self):
        t = Checkbox("No limit", "toggle")
        f = form.FormField(LONG, width=None)
        f.add_label_widget(t, "end")
        wide, narrow = f.heightForWidth(700), f.heightForWidth(260)
        self.assertGreater(narrow, wide)
        self.addCleanup(f.deleteLater)

    def test_the_natural_and_the_minimum_width_count_the_widgets(self):
        t = Checkbox("No limit", "toggle")
        badge = Label("Needs restart", basic=True)
        f = form.FormField("Name", width=None)
        plain_natural, plain_min = f.natural_width(), f.min_layout_width()
        f.add_label_widget(badge, "after")
        f.add_label_widget(t, "end")
        self.addCleanup(f.deleteLater)
        self.assertGreater(f.natural_width(), plain_natural)
        self.assertGreaterEqual(f.min_layout_width(), max(badge.width(), t.box_rect().width()))
        self.assertGreaterEqual(f.min_layout_width(), plain_min)

    def test_the_widgets_are_children_and_follow_a_resize(self):
        badge = Label("Needs restart", basic=True)
        f = form.FormField(LONG, width=None)
        f.add_label_widget(badge, "after")
        self.addCleanup(f.deleteLater)
        f.resize(f.sizeHint())
        self.assertIs(badge.parent(), f)
        f.setFixedWidth(700)
        f.relayout()
        wide_y = badge.geometry().y()
        f.setFixedWidth(260)
        f.relayout()
        self.assertGreater(badge.geometry().y(), wide_y)


class ApiTest(Base):
    def test_where_is_after_or_end(self):
        f = form.FormField("Name")
        self.addCleanup(f.deleteLater)
        with self.assertRaises(ValueError):
            f.add_label_widget(Box(10, 10), "before")
        w = Box(10, 10)
        f.add_label_widget(w)                                  # the default is "after"
        with self.assertRaises(ValueError):
            f.add_label_widget(w, "end")

    def test_remove_label_widget(self):
        f = self.field(after=[Label("x", basic=True)])
        w = f.label_widgets()[0]
        f.remove_label_widget(w)
        self.assertEqual((f.label_widgets(), w.parent(), f.input_rect().y()), ([], None, 24.0))
        w.deleteLater()

    def test_a_widget_in_the_row_is_drawn_with_the_field(self):
        f = self.field(after=[Label("Needs restart", basic=True)])
        img = self.picture(f)
        # the badge's top border row, inside the field, is not white
        self.assertNotEqual(img.pixelColor(60, 0).rgb(), 0xffffffff)


class BaselineTest(Base):
    def ink_bottom(self, w, x0, x1, y0, y1):
        img = self.picture(w)
        rows = [y for y in range(y0, y1) for x in range(x0, x1) if img.pixelColor(x, y).lightness() < 100]
        return max(rows) + 1

    def test_label_baseline_is_where_its_text_stands(self):
        lab = Label("Hxl", basic=True)
        lab.resize(lab.sizeHint())
        b = lab.baseline()
        bottom = self.ink_bottom(lab, 4, lab.width() - 4, 3, lab.height() - 3)   # H and l: no descender
        self.assertAlmostEqual(bottom, b, delta=1.0)

    def test_checkbox_baseline_is_where_its_text_stands(self):
        c = Checkbox("HEH", "toggle")
        c.resize(c.sizeHint())
        t, _, _, left = c.margins()
        bottom = self.ink_bottom(c, left + 63, c.width(), 0, c.height())
        self.assertAlmostEqual(bottom - t, c.baseline(), delta=1.0)

    def test_checkbox_without_text_has_the_middle_of_its_box(self):
        self.assertEqual(Checkbox("", "toggle").baseline(), 10.5)


if __name__ == "__main__":
    unittest.main()

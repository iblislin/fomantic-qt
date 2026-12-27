# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Table(definition=True)``: `.ui.definition.table` (#94). The harness compares it with the browser; here
are the parts of it that an application uses at run time."""

import unittest

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QHelpEvent, QImage, QMouseEvent, QPainter
from PySide6.QtWidgets import QApplication, QLabel, QToolTip, QWidget

from fomantic_qt import table
from fomantic_qt._box import text_width
from fomantic_qt._css import css_colour as rgba
from fomantic_qt.table import RowSpec, Span, Table
from tests.qt_cleanup import QtCleanup

APP = {"compact": True, "celled": True, "striped": True, "selectable": True}
NAME = "rgba(0, 0, 0, 0.95)"
TEXT = "rgba(0, 0, 0, 0.87)"
TINT = "rgba(0, 0, 0, 0.03)"
CLEAR = "rgba(0, 0, 0, 0)"


def look(t: Table, row: int, k: int) -> tuple:
    bg, fg, weight = t.cell_look(row, k)
    return rgba(bg), rgba(fg), weight


def over(*layers: QColor) -> QColor:
    """The layers on white, as 8 bit colours."""
    out = [255.0] * 3
    for c in layers:
        out = [c.alphaF() * v + (1 - c.alphaF()) * o
               for v, o in zip((c.red(), c.green(), c.blue()), out, strict=True)]
    return QColor(*map(round, out))


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, headers=("Name", "Value"), rows=(("Host", "a"), ("Port", "b")), **kw) -> Table:
        return self.track(Table(headers, rows, **{"width": 400, "definition": True, **kw}))

    def picture(self, t: Table) -> QImage:
        img = QImage(t.size(), QImage.Format.Format_RGB32)
        img.fill(QColor("white"))
        t.render(img, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
        return img

    def assertNear(self, got: QColor, want: QColor) -> None:  # noqa: N802
        off = max(abs(a - b) for a, b in zip(got.getRgb(), want.getRgb(), strict=True))
        self.assertLessEqual(off, 1, (got.name(), want.name()))


class CellTest(Base):
    def test_the_first_cell_names_the_row_whatever_its_state(self):
        for state in table.STATES:
            t = self.make(rows=(RowSpec(("Host", "a"), state),), selectable=True)
            t._set_hover(0)
            self.assertEqual(look(t, 0, 0), (TINT, NAME, 700), state)
            self.assertEqual(look(t, 0, 1)[0::2], (CLEAR, 400), state)

    def test_ignored_and_definition_cells(self):
        rows = (RowSpec(("a", "b", "c"), ignored=True), RowSpec(("a", "b", "c"), definition=(2,)),
                RowSpec(("a", "b", "c"), "disabled", definition=(2,)),
                RowSpec(("a", "b", "c"), ignored=True, definition=(0,)))
        t = self.make(("x", "y", "z"), rows)
        self.assertEqual([look(t, 0, k) for k in range(3)], [(CLEAR, TEXT, 400)] * 3)
        self.assertEqual(look(t, 1, 2), (TINT, NAME, 700))
        # table.css: `tr.disabled td` beats `tr td.definition`, but not the rule for the first cell
        self.assertEqual(look(t, 2, 0), (TINT, NAME, 700))
        self.assertEqual(look(t, 2, 2), (TINT, "rgba(40, 40, 40, 0.3)", 700))
        self.assertEqual(look(t, 3, 0), (TINT, NAME, 700))      # (`td.ignored.definition`)

    def test_they_change_nothing_in_another_table(self):
        plain = self.make(definition=False)
        marked = self.make(definition=False, full_width_head=True,
                           rows=(RowSpec(("Host", "a"), ignored=True, definition=(1,)), ("Port", "b")))
        self.assertEqual(self.picture(marked), self.picture(plain))

    def test_a_definition_column_that_does_not_exist(self):
        with self.assertRaises(IndexError):
            self.make(rows=(RowSpec(("a", "b"), definition=(2,)),))

    def test_a_span_is_one_cell(self):
        t = self.make(("x", "y", "z"),
                      ((Span("Group", 2), "c"), RowSpec(("a", Span("b", 2)), definition=(2,))))
        self.assertEqual([look(t, 0, 0)[2], look(t, 0, 1)[2]], [700, 400])
        self.assertEqual(look(t, 1, 1), (TINT, NAME, 700))
        self.assertEqual([b.border[3] for row in t.layout().boxes for b in row], [0.0, 1.0, 0.0, 1.0])

    def test_indents_keep_what_a_row_says(self):
        t = self.make()
        t.set_rows((RowSpec(("a", "b"), ignored=True, definition=(1,)),), indents=(1,))
        self.assertEqual((t.rows[0].indent, t.rows[0].ignored, t.rows[0].definition), (1, True, (1,)))


class BackgroundTest(Base):
    def test_the_tint_is_over_the_background_of_the_row(self):
        """`compact celled striped selectable`: stripe, state and hover, each below the tint."""
        rows = (("a", "x"), ("b", "x"), RowSpec(("c", "x"), "positive"), RowSpec(("d", "x"), "active"))
        t = self.make(rows=rows, **APP)
        tint = table.colour(table.TOKENS["definitionColumnBackground"])
        for hover in (-1, 0, 1, 2, 3):
            t._set_hover(hover)
            img = self.picture(t)
            for i in range(4):
                row, y = t.row_style(i).background, int(t.layout().rows[i].bottom()) - 2
                with self.subTest(hover=hover, row=i):
                    self.assertNear(img.pixelColor(4, y), over(row, tint))
                    self.assertNear(img.pixelColor(int(t.layout().col_x[1]) + 4, y), over(row))


class HeadTest(Base):
    def test_the_first_title(self):
        t = self.make()
        self.assertEqual([rgba(c) for c in t.head_look(0)[:2]],
                         [rgba(QColor("white")), "rgba(0, 0, 0, 0.4)"])
        self.assertEqual([t.head_look(j)[2] for j in (0, 1)], [400, 700])
        full = self.make(full_width_head=True)
        self.assertEqual(full.head_look(0), full.head_look(1))

    def test_it_covers_the_border_of_the_table(self):
        plain, t = self.picture(self.make(full_width_head=True)), self.make()
        img, white = self.picture(t), QColor("white")
        for at in ((40, 0), (0, 20), (0, 0)):
            self.assertEqual(img.pixelColor(*at), white, at)
        self.assertNotEqual(plain.pixelColor(40, 0), white)
        self.assertNotEqual(plain.pixelColor(0, 20), white)
        x, h = int(t.layout().col_x[1]) + 20, t.height()
        self.assertEqual(img.pixelColor(x, 0), plain.pixelColor(x, 0))      # only over the first column
        self.assertEqual(img.pixelColor(0, h - 20), plain.pixelColor(0, h - 20))

    def test_it_covers_the_border_at_each_width_of_the_first_column(self):
        """0.24.0 left the border on the left at some widths (QPainterPath.subtracted lost a side), and at others
        that on top."""
        for compact in (False, True):           # (the height of the title counts too)
            white, bad, seen = QColor("white"), [], set()
            t = self.make(("", "B"), (("a", "b"),), celled=True, compact=compact)
            for asked in range(1, 361):
                t.set_column_width(0, asked)
                width = round(t.layout().col_x[1] - t.layout().col_x[0])
                if width in seen:
                    continue
                seen.add(width)
                img = self.picture(t)
                left, top = img.pixelColor(0, 20), img.pixelColor(width // 2, 0)
                if (left, top) != (white, white):
                    bad.append((width, left.name(), top.name()))
                self.assertNotEqual(img.pixelColor(width + 10, 0), white, width)    # not over the second title
            with self.subTest(compact=compact):
                self.assertTrue(min(seen) < 45 and len(seen) > 300, sorted(seen)[:3])
                self.assertEqual(bad, [])

    def test_the_cover_of_a_cell_that_is_narrower_than_the_corner(self):
        """(no column is so narrow today: its padding is wider)"""
        t, bad = self.make(), []
        for radius, height in ((0.0, 57), (4.0, 57), (4.0, 40)):
            for width in range(1, 80):
                img = QImage(120, 90, QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(0)
                p = QPainter(img)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                t._paint_page_corner(p, QRectF(10, 10, width, height), (radius, 0.0, 0.0, 0.0))
                p.end()
                at = {"left": (9, 30), "top": (10 + width - 1, 9), "cell": (10 + width // 2, 30),
                      "foot": (10 + width // 2, 10 + height - 1), "beside": (10 + width + 1, 30), "under": (10, 70)}
                got = {name: img.pixelColor(*xy).alpha() for name, xy in at.items()}
                if got != {"left": 255, "top": 255, "cell": 0, "foot": 0, "beside": 0, "under": 0}:
                    bad.append((radius, height, width, got))
        self.assertEqual(bad, [])

    def test_an_empty_first_title_has_no_tooltip(self):
        """`pointer-events: none`, but for a title that is `:not(:empty)`."""
        for title, full, shown in (("", False, False), ("x", False, True), ("", True, True)):
            t = self.shown(self.make((title, "Value"), full_width_head=full))
            t.set_header_tooltip(0, "a tip")
            at = t.header_rect(0).center().toPoint()
            event = QHelpEvent(QEvent.Type.ToolTip, at, t.mapToGlobal(at))
            self.assertEqual(t._show_title_tip(event), shown, (title, full))
        QToolTip.hideText()

    def test_no_head(self):
        for definition in (False, True):
            t, other = self.make(definition=definition, head=False), self.make(definition=definition)
            lay = t.layout()
            self.assertEqual(lay.rows[0].top(), 1.0)
            self.assertEqual(lay.height, other.layout().height - other.layout().head.height())
            self.assertEqual(t.header_at(QPointF(5, 1)), -1)
            img = self.picture(t)
            self.assertEqual(img.pixelColor(40, 0), img.pixelColor(300, 0))     # (the border is whole)

    def test_full_width_is_a_class_of_the_head(self):
        """(`thead.full-width`: a table without a `thead` has nothing that could have it)"""
        with self.assertRaises(ValueError):
            Table(("a", "b"), definition=True, head=False, full_width_head=True)

    def test_the_titles_of_no_head_take_no_width(self):
        long = "a title that is much longer than any cell"
        self.assertLess(self.make((long, "b"), head=False, width=None).natural_width(), 150)
        self.assertGreater(self.make((long, "b"), width=None).natural_width(), 200)


class LayoutTest(Base):
    def test_a_bold_name_is_wider(self):
        name = "Memory of the program"
        bold, plain = (self.make(("", ""), ((name, "x"),), collapsing=(0,), definition=d).layout().col_w[0]
                       for d in (True, False))
        self.assertAlmostEqual(bold - plain, text_width(name, 14, 700) - text_width(name, 14, 400), delta=0.05)

    def test_the_first_title_is_measured_in_its_own_weight(self):
        title = "What this is"
        full, own = (self.make((title, ""), (("a", "x"),), collapsing=(0,), full_width_head=f)
                     .layout().col_w[0] for f in (True, False))
        self.assertAlmostEqual(full - own, text_width(title, 14, 700) - text_width(title, 14, 400), delta=0.05)

    def test_a_bold_name_wraps_where_a_bold_text_does(self):
        t = self.make(rows=(("The memory that the program uses now", "x " * 60),))
        lay = t.layout()
        self.assertGreater(len(lay.lines[0][0]), 1)
        self.assertLessEqual(max(text_width(line, 14, 700) for line in lay.lines[0][0]),
                             lay.col_w[0] - 22 + 0.05)

    def test_the_second_column_has_the_border_and_its_width(self):
        for celled in (False, True):
            t = self.make(("x", "y", "z"), (("a", "b", "c"),), celled=celled)
            lay, x = t.layout(), round(t.layout().col_x[1])
            self.assertEqual([b.border[3] for b in lay.boxes[0]], [0.0, 1.0, float(celled)])
            self.assertEqual([b.border[3] for b in lay.head_boxes], [0.0, 1.0, float(celled)])
            img = self.picture(t)
            for y in (20, int(lay.rows[0].top()) + 8):      # (.15 of the text's black, not .1)
                beside = img.pixelColor(x + 2, y).lightness()
                self.assertLess(img.pixelColor(x, y).lightness(), beside - 25)


class RunTimeTest(Base):
    def test_set_text(self):
        t = self.make(collapsing=(0,), **APP)
        before = t.layout().col_w[0]
        t.set_text(0, 0, "A much longer name")
        width = t.layout().col_w[0]
        self.assertGreater(width, before)
        self.assertEqual(look(t, 0, 0), (TINT, NAME, 700))
        t.set_text(0, 1, "another value")
        self.assertEqual((t.layout().col_w[0], look(t, 0, 1)[2]), (width, 400))

    def test_widgets_in_both_columns(self):
        made = [QLabel("a"), QLabel("b")]
        for w in made:
            w.setFixedSize(40, 12)
        font = made[0].font()
        t = self.shown(self.make(rows=((made[0], "x"), ("Port", made[1])), **APP))
        lay = t.layout()
        for w, (i, k) in zip(made, ((0, 0), (1, 1)), strict=True):
            self.assertTrue(lay.cells[i][k].contains(QRectF(w.geometry())))
        self.assertEqual(made[0].font(), font)
        at = QPointF(made[1].geometry().center())
        QApplication.sendEvent(t, QMouseEvent(QEvent.Type.MouseMove, at, t.mapToGlobal(at),
                                              Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                              Qt.KeyboardModifier.NoModifier))
        self.assertEqual(t.hover_row(), 1)
        t.set_rows((("Host", "x"),))
        self.assertEqual(look(t, 0, 0), (TINT, NAME, 700))

    def test_new_headers(self):
        t = self.make()
        t.set_headers(("", "a", "b"), rows=(("n", "x", "y"),))
        self.assertEqual([b.border[3] for b in t.layout().boxes[0]], [0.0, 1.0, 0.0])

    def test_the_width_that_a_layout_asks_for(self):
        name = "Memory of the program"
        bold, plain = (self.make(("", ""), ((name, "x"),), width=None, definition=d).natural_width()
                       for d in (True, False))
        wider = text_width(name, 14, 700) - text_width(name, 14, 400)
        self.assertNotEqual(wider, 0)
        self.assertAlmostEqual(bold - plain, wider + 1, delta=0.05)     # (and the border)


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.table column spans: widths, cell rects, paddings and borders, and the API."""

import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import table
from fomantic_qt.table import RowSpec, Span

HEADERS = ("Name", "Status")
HEADERS3 = ("Name", "Status", "Owner")
LONG = "a group heading far wider than the two headers together"


def sized(w, h):
    from PySide6.QtWidgets import QWidget
    x = QWidget()
    x.setFixedSize(w, h)
    return x


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class SpanValueTest(unittest.TestCase):
    def test_a_span_covers_at_least_two_columns(self):
        with self.assertRaises(ValueError):
            Span("x", 1)

    def test_a_span_is_frozen_and_bold_is_off_by_default(self):
        s = Span("x", 2)
        self.assertFalse(s.bold)
        with self.assertRaises(AttributeError):
            s.columns = 3


class ColumnSumTest(QtCase):
    def test_the_columns_of_a_row_must_add_up_to_the_headers(self):
        with self.assertRaises(ValueError):
            table.layout(HEADERS3, (RowSpec((Span(LONG, 2),)),))
        with self.assertRaises(ValueError):
            table.Table(HEADERS3, (RowSpec((Span(LONG, 3), "x")),))
        self.assertEqual(len(table.layout(HEADERS3, (RowSpec((Span(LONG, 2), "x")),)).cells[0]), 2)

    def test_a_plain_row_with_a_span_is_not_padded_with_empty_cells(self):
        w = table.Table(HEADERS3, width=768)
        with self.assertRaises(ValueError):
            w.set_rows([(Span("group", 2),)])
        w.set_rows([(Span("group", 2), "x")])
        self.assertEqual(w.rows[0].cells, (Span("group", 2), "x"))

    def test_a_plain_row_without_spans_is_still_padded(self):
        w = table.Table(HEADERS3, width=768)
        w.set_rows([("only",)])
        self.assertEqual(w.rows[0].cells, ("only", "", ""))


class SpanWidthTest(QtCase):
    def test_a_span_wider_than_its_columns_widens_them_in_proportion(self):
        lay = table.layout(HEADERS, (RowSpec((Span(LONG, 2),)),), width=None)
        need = table.text_width(LONG, 14, 400) + 22        # 11 px padding each side
        self.assertAlmostEqual(lay.cells[0][0].width(), need, delta=1 / 64)
        tw = table.text_width
        a = tw("Name", 14, 700) + 22
        b = tw("Status", 14, 700) + 22
        self.assertAlmostEqual(lay.col_w[0] / lay.col_w[1], a / b, places=2)

    def test_a_narrower_span_changes_no_width(self):
        plain = table.layout(HEADERS, (RowSpec(("x", "y")),), width=768)
        spanned = table.layout(HEADERS, (RowSpec((Span("x", 2),)),), width=768)
        self.assertEqual(spanned.col_w, plain.col_w)

    def test_a_span_is_measured_at_weight_700_when_bold(self):
        bold = table.layout(HEADERS, (RowSpec((Span(LONG, 2, bold=True),)),), width=None)
        plain = table.layout(HEADERS, (RowSpec((Span(LONG, 2),)),), width=None)
        self.assertAlmostEqual(bold.cells[0][0].width(),
                               table.text_width(LONG, 14, 700) + 22, delta=1 / 64)
        self.assertNotAlmostEqual(bold.cells[0][0].width(), plain.cells[0][0].width(), places=1)

    def test_the_widened_columns_are_shared_by_the_other_rows_too(self):
        lay = table.layout(HEADERS, (RowSpec(("a", "b")), RowSpec((Span(LONG, 2),))), width=None)
        self.assertAlmostEqual(lay.cells[1][0].width(), sum(lay.col_w), delta=1 / 64)
        self.assertEqual(len(lay.cells[1]), 1)


class SpanGeometryTest(QtCase):
    def test_a_span_rect_is_the_union_of_its_columns(self):
        lay = table.layout(HEADERS3, (RowSpec((Span("Group", 2, bold=True), "x")),
                                      RowSpec(("y", Span("Group", 2)))), width=768)
        first = lay.cells[0][0]
        self.assertEqual((first.left(), first.right()),
                         (lay.col_x[0], lay.col_x[1] + lay.col_w[1]))
        self.assertEqual(lay.cells[0][1].left(), lay.col_x[2])
        second = lay.cells[1][1]
        self.assertEqual((second.left(), second.right()),
                         (lay.col_x[1], lay.col_x[2] + lay.col_w[2]))
        self.assertEqual(second.top(), lay.rows[1].top())

    def test_cell_cols_name_the_columns_of_each_logical_cell(self):
        lay = table.layout(HEADERS3, (RowSpec((Span("g", 2), "x")),
                                      RowSpec(("y", Span("g", 2)))), width=768)
        self.assertEqual(lay.cell_cols, [[(0, 2), (2, 1)], [(0, 1), (1, 2)]])
        self.assertEqual(len(lay.boxes[0]), 2)
        self.assertEqual(len(lay.contents[1]), 2)

    def test_the_content_sits_in_the_span_at_its_first_column_padding(self):
        lay = table.layout(HEADERS, (RowSpec((Span("g", 2, bold=True),)),), width=768)
        self.assertEqual(lay.contents[0][0].left(), lay.cells[0][0].left() + 11)
        self.assertEqual(lay.contents[0][0].top(), lay.rows[0].top() + 11)


class SpanBoxTest(QtCase):
    def test_very_basic_zeroes_the_outer_padding_of_the_first_and_last_column_only(self):
        lead = table.layout(HEADERS3, (RowSpec((Span("g", 2), "x")),), very_basic=True)
        self.assertEqual(lead.boxes[0][0].pad, (11.0, 11.0, 11.0, 0.0))
        self.assertEqual(lead.boxes[0][1].pad[1], 0.0)
        tail = table.layout(HEADERS3, (RowSpec(("x", Span("g", 2))),), very_basic=True)
        self.assertEqual(tail.boxes[0][1].pad, (11.0, 0.0, 11.0, 11.0))

    def test_celled_gives_a_span_the_left_border_of_its_first_column(self):
        lead = table.layout(HEADERS3, (RowSpec((Span("g", 2), "x")),), celled=True)
        self.assertEqual(lead.boxes[0][0].border[3], 0.0)
        self.assertEqual(lead.boxes[0][1].border[3], 1.0)
        mid = table.layout(HEADERS3, (RowSpec(("x", Span("g", 2))),), celled=True)
        self.assertEqual(mid.boxes[0][1].border[3], 1.0)

    def test_a_span_has_the_top_border_of_a_body_row(self):
        lay = table.layout(HEADERS, (RowSpec((Span("g", 2),)), RowSpec((Span("g", 2),))))
        self.assertEqual((lay.boxes[0][0].border[0], lay.boxes[1][0].border[0]), (0.0, 1.0))


class SpanApiTest(QtCase):
    def test_cell_and_set_text_address_the_span_from_any_column_it_covers(self):
        w = table.Table(HEADERS3, (RowSpec(("a", Span("Group", 2, bold=True))),), width=768)
        self.assertEqual((w.cell(0, 0), w.cell(0, 1), w.cell(0, 2)), ("a", "Group", "Group"))
        w.set_text(0, 2, "Newer")
        self.assertEqual(w.rows[0].cells, ("a", Span("Newer", 2, bold=True)))
        self.assertEqual(w.cell(0, 1), "Newer")

    def test_set_text_refuses_a_widget_span(self):
        w = table.Table(HEADERS3, (RowSpec((Span(sized(5, 5), 2), "x")),), width=768)
        with self.assertRaises(ValueError):
            w.set_text(0, 0, "text")

    def test_a_widget_span_is_placed_over_its_columns(self):
        w = table.Table(HEADERS3, width=768)
        child = sized(40, 20)
        w.set_rows([(Span(child, 2), "x")])
        lay = w.layout()
        self.assertIs(w.cell(0, 1), child)
        self.assertEqual(child.geometry().x(), round(lay.col_x[0] + 11))
        self.assertEqual(child.geometry().width(), 40)
        self.assertIs(child.parentWidget(), w)

    def test_a_span_row_is_hovered_like_any_other_row(self):
        w = table.Table(HEADERS3, (RowSpec((Span("g", 2), "x")),), selectable=True, width=768)
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(w.layout().rows[0].center()),
            w.mapToGlobal(w.layout().rows[0].center()), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        self.assertEqual(w.hover_row(), 0)

    def test_a_span_row_paints(self):
        w = table.Table(HEADERS3, (RowSpec((Span("Group", 2, bold=True), "x")),
                                   RowSpec(("a", "b", "c"))), celled=True, width=768)
        w.resize(w.sizeHint())
        self.assertFalse(w.grab().isNull())


if __name__ == "__main__":
    unittest.main()

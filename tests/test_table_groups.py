# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.table: collapsing columns, a column width, hidden rows and collapsible rows."""

import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from fomantic_qt import table
from fomantic_qt.table import RowSpec, Span

HEADERS = ("Model", "Size", "State")
LONG = "a state text that is long enough to wrap in a narrow table of three columns"


def sized(w, h):
    x = QWidget()
    x.setFixedSize(w, h)
    return x


def pump(n=5):
    for _ in range(n):
        QApplication.processEvents()


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def own(self, w):
        from harness import qt_driver
        self.addCleanup(qt_driver.dispose, w)       # now, and not by a collection in a later test
        return w


def model_rows(widget=None, expanded=False, summary="4 models, 1 downloaded"):
    return [RowSpec((Span("Newest", 3, bold=True),)),
            RowSpec(("r6 q8_0", "874 MB", "In use")),
            RowSpec(("r6 f16", "1.6 GB", "Not downloaded")),
            RowSpec((Span("Older", 3, bold=True),), collapsible=True, expanded=expanded,
                    summary=summary),
            RowSpec(("r4 q8_0", "800 MB", widget if widget is not None else "Downloaded")),
            RowSpec(("r3.2 f16", "1.6 GB", "Not downloaded"))]


class ColumnWidthTest(QtCase):
    def test_a_collapsing_column_is_its_text_on_one_line_and_takes_no_excess(self):
        rows = (RowSpec(("r3.2 q8_0", "1.6 GB", LONG)),)
        plain = table.layout(HEADERS, rows, compact=True, width=300)
        folded = table.layout(HEADERS, rows, compact=True, width=300, collapsing=(0, 1))
        one_line = table.column_widths(HEADERS, rows, compact=True, wraps=False)[1]
        # control: without collapsing the narrow table wraps the name
        self.assertLess(plain.col_w[0], one_line[0])
        self.assertEqual(folded.col_w[0], one_line[0])
        self.assertEqual(folded.col_w[1], one_line[1])
        self.assertEqual(folded.lines[0][0], ["r3.2 q8_0"])
        wide = table.layout(HEADERS, rows, compact=True, width=2000, collapsing=(0, 1))
        self.assertEqual(wide.col_w[:2], folded.col_w[:2], "the excess goes to the state")
        self.assertAlmostEqual(sum(wide.col_w), 2000 - 2 * wide.border, places=3)

    def test_a_column_width_is_a_floor_and_takes_no_excess(self):
        rows = (RowSpec(("a", "b", "c")),)
        lay = table.layout(HEADERS, rows, width=900, widths={0: 200.0})
        self.assertEqual(lay.col_w[0], 200.0)
        w = self.own(table.Table(HEADERS, rows, width=900))
        w.set_column_width(0, 150)
        self.assertEqual(w.layout().col_w[0], 150.0)
        self.assertEqual(w.column_width(0), 150.0)
        w.set_column_width(0, None)
        self.assertGreater(w.layout().col_w[0], 150.0, "the excess is shared again")

    def test_a_column_that_does_not_exist_changes_nothing(self):
        def seen(w):
            pump()
            return (w.collapsing, [w.column_width(c) for c in range(-3, 9)], w.layout(), w.size(),
                    w.sizeHint(), w.minimumSizeHint(), w.grab().toImage())

        w = self.own(table.Table(HEADERS, model_rows(expanded=True), width=None, celled=True,
                                 collapsing=(1,)))
        w.set_column_width(0, 150)
        w.resize(500, w.height())
        w.show()
        before = seen(w)
        layouts = []
        lay_out, w._lay_out = w._lay_out, lambda: layouts.append(1) or lay_out()
        for column in (3, 7, -1, -3, -4):
            for name, change in (
                    ("a width", lambda c=column: w.set_column_width(c, 50)),
                    ("no width", lambda c=column: w.set_column_width(c, None)),
                    ("collapsing", lambda c=column: w.set_collapsing((c,))),
                    ("collapsing, after a good one", lambda c=column: w.set_collapsing((0, c)))):
                with self.subTest(name, column=column):
                    with self.assertRaisesRegex(IndexError, f"column {column} .* 3 columns"):
                        change()
                    self.assertEqual(seen(w), before)
        self.assertEqual(layouts, [])
        w.set_rows(model_rows())            # the next layout works
        w.set_collapsing(c for c in (0, 2))
        w.set_column_width(2, 90)
        self.assertEqual((w.collapsing, w.column_width(2)), ((0, 2), 90.0))
        self.assertNotEqual(seen(w)[-1], before[-1], "the control: a good one is seen")

    def test_a_new_table_refuses_a_collapsing_column_that_does_not_exist(self):
        for columns in ((3,), (-1,), (0, 7)):
            with self.subTest(columns), self.assertRaisesRegex(IndexError, "3 columns"):
                self.own(table.Table(HEADERS, (("a", "b", "c"),), collapsing=columns))
        w = self.own(table.Table(HEADERS, (("a", "b", "c"),), collapsing=iter((0, 2))))
        self.assertEqual(w.collapsing, (0, 2))

    def test_share_out_gives_the_rest_to_the_auto_columns_only(self):
        out = table.share_out(300.0, [50.0, 50.0, 50.0], [50.0, 50.0, 50.0],
                              [True, False, True])
        self.assertEqual(out, [50.0, 200.0, 50.0])
        self.assertEqual(table.share_out(300.0, [50.0] * 3, [50.0] * 3), [100.0] * 3)


class BlockTest(QtCase):
    def wrapping(self, text):
        from PySide6.QtWidgets import QHBoxLayout, QLabel
        w = QWidget()
        label = QLabel(text)
        label.setWordWrap(True)
        QHBoxLayout(w).addWidget(label)
        w.layout().setContentsMargins(0, 0, 0, 0)
        return w

    def test_a_block_fills_its_cell_and_wraps_with_the_column(self):
        cell = self.wrapping("Checksum mismatch, download it again")
        inline = self.wrapping("Checksum mismatch, download it again")
        rows = (RowSpec(("r3.2 q8_0", "1.6 GB", table.Block(cell))),)
        lo, hi = table.column_widths(HEADERS, rows)
        self.assertLess(lo[2], hi[2], "a block can be narrower than its size hint")
        flat = table.column_widths(HEADERS, (RowSpec(("r3.2 q8_0", "1.6 GB", inline)),))
        self.assertEqual(flat[0][2], flat[1][2], "an inline widget cell does not shrink")
        w = self.own(table.Table(HEADERS, rows, width=None))
        w.resize(round(w.min_layout_width()) + 10, 100)
        w.relayout()
        content = w.layout().contents[0][2]
        self.assertEqual(cell.width(), round(content.width()), "it fills the cell")
        self.assertGreater(cell.height(), cell.sizeHint().height(), "it wrapped, taller")
        self.assertIs(w.cell(0, 2), cell)


class OverflowWrapTest(QtCase):
    def test_anywhere_lets_a_long_path_break_so_the_table_can_be_narrow(self):
        path = "/home/someone/.local/share/application/models/ggml-model-name-q8_0.bin"
        rows = (RowSpec(("Model", path, "x")),)
        normal = self.own(table.Table(HEADERS, rows, width=None))
        anywhere = self.own(table.Table(HEADERS, rows, width=None, overflow_wrap="anywhere"))
        self.assertLess(anywhere.min_layout_width(), normal.min_layout_width() / 2)
        anywhere.resize(round(anywhere.min_layout_width()) + 40, 100)
        anywhere.relayout()
        self.assertGreater(len(anywhere.layout().lines[0][1]), 1, "the path wraps")
        with self.assertRaises(ValueError):
            table.Table(HEADERS, rows, overflow_wrap="break-all")


class HiddenRowTest(QtCase):
    def test_a_hidden_row_has_no_height_and_keeps_its_widget(self):
        cell = sized(30, 50)
        w = self.own(table.Table(HEADERS, [RowSpec(("a", "b", cell)), RowSpec(("x", "y", "z"))],
                                 width=600))
        w.show()
        before = w.height()
        w.set_row_hidden(0, True)
        self.assertLess(w.height(), before)
        self.assertEqual(w.layout().rows[0].height(), 0.0)
        self.assertFalse(cell.isVisible())
        self.assertIs(w.cell(0, 2), cell)
        w.set_row_hidden(0, False)
        self.assertEqual(w.height(), before)
        self.assertTrue(cell.isVisible())


class CollapsibleRowTest(QtCase):
    def make(self, widget=None, expanded=False, width=600):
        host = self.own(QWidget())
        box = QVBoxLayout(host)
        w = table.Table(HEADERS, model_rows(widget, expanded), celled=True, striped=True,
                        selectable=True, compact=True, width=None, collapsing=(0, 1))
        box.addWidget(w)
        box.addStretch(1)
        host.resize(width, 700)
        host.show()
        pump()
        return w

    def test_a_collapsible_row_is_one_span_over_every_column(self):
        with self.assertRaises(ValueError):
            table.Table(HEADERS, [RowSpec(("a", "b", "c"), collapsible=True)])

    def test_it_starts_closed_and_its_rows_take_no_room(self):
        cell = sized(40, 20)
        w = self.make(cell)
        self.assertEqual(w.groups(), [3])
        self.assertEqual(w.group_rows(3), [4, 5])
        self.assertEqual(w.group_phase(3), "closed")
        lay = w.layout()
        self.assertEqual(lay.shown, [True, True, True, True, False, False])
        self.assertAlmostEqual(lay.height, lay.rows[3].bottom() + lay.border, places=3)
        self.assertFalse(cell.isVisible(), "a closed group's widget takes no focus")
        self.assertEqual(w.row_at(QPointF(10, lay.rows[3].bottom() + 2)), -1)

    def test_open_at_once_and_the_columns_do_not_change(self):
        w = self.make()
        closed = list(w.layout().col_w)
        w.open_group(3, animate=False)
        pump()
        self.assertEqual(w.group_phase(3), "open")
        self.assertTrue(all(w.layout().shown))
        self.assertEqual(w.layout().col_w, closed)
        self.assertEqual(w.height(), table.snap(w._natural.height))

    def test_expanded_starts_open(self):
        w = self.make(expanded=True)
        self.assertEqual(w.group_phase(3), "open")
        self.assertTrue(w.group_open(3))

    def test_the_rows_above_never_move_while_it_slides_and_the_table_grows(self):
        cell = sized(40, 20)
        w = self.make(cell)
        above = [QPointF(r.topLeft()) for r in w.layout().rows[:4]]
        heights = [r.height() for r in w.layout().rows[:4]]
        w.open_group(3)
        slide = w.group_animation(3)
        slide.pause()
        seen = []
        for t in range(0, slide.duration() + 1, 25):
            slide.setCurrentTime(t)
            pump(1)
            lay = w.layout()
            self.assertEqual([QPointF(r.topLeft()) for r in lay.rows[:4]], above, f"at {t} ms")
            self.assertEqual([r.height() for r in lay.rows[:4]], heights, f"at {t} ms")
            seen.append(w.height())
        self.assertEqual(seen, sorted(seen))
        self.assertGreater(len(set(seen)), 5, seen)                 # control: it slid
        slide.setCurrentTime(slide.duration())
        pump()
        self.assertEqual(w.group_phase(3), "open")
        self.assertTrue(cell.isVisible())
        # the widget is in its column, as an open row's would be
        rect = w.layout().contents[4][2]
        self.assertEqual(cell.mapTo(w, cell.rect().topLeft()).x(), round(rect.x()))

    def test_close_slides_up_and_hides_the_widgets(self):
        cell = sized(40, 20)
        w = self.make(cell, expanded=True)
        w.close_group(3)
        self.assertEqual(w.group_phase(3), "closing")
        slide = w.group_animation(3)
        slide.setCurrentTime(slide.duration())
        pump()
        self.assertEqual(w.group_phase(3), "closed")
        self.assertFalse(cell.isVisible())

    def test_a_click_on_the_row_toggles_it_and_is_reported(self):
        w = self.make()
        clicked = []
        w.groupClicked.connect(clicked.append)
        centre = w.layout().rows[3].center().toPoint()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=centre)
        self.assertEqual(clicked, [3])
        self.assertEqual(w.group_phase(3), "opening")
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=centre)
        self.assertEqual(w.group_phase(3), "closing")
        # a click on another row toggles nothing
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=w.layout().rows[1].center().toPoint())
        self.assertEqual(clicked, [3, 3])

    def test_tab_reaches_the_row_and_enter_and_space_toggle_it(self):
        w = self.make()
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.TabFocus)
        w.setFocus(Qt.FocusReason.TabFocusReason)
        pump()
        self.assertEqual(w.focused_group(), 3)
        QTest.keyClick(w, Qt.Key.Key_Return)
        self.assertEqual(w.group_phase(3), "opening")
        w._finish(3)
        QTest.keyClick(w, Qt.Key.Key_Space)
        self.assertEqual(w.group_phase(3), "closing")

    def test_a_table_with_no_collapsible_row_takes_no_focus(self):
        w = self.own(table.Table(HEADERS, [("a", "b", "c")]))
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.NoFocus)

    def test_the_summary_is_kept_and_changed_in_place(self):
        w = self.make()
        self.assertEqual(w.summary(3), "4 models, 1 downloaded")
        w.set_summary(3, "4 models, 2 downloaded")
        self.assertEqual(w.summary(3), "4 models, 2 downloaded")
        w.set_text(3, 0, "Older rounds")
        self.assertTrue(w.rows[3].collapsible, "set_text keeps the row a collapsible one")
        self.assertEqual(w.summary(3), "4 models, 2 downloaded")

    def test_the_title_text_starts_after_the_chevron(self):
        plain = table.layout(HEADERS, (RowSpec((Span("Older", 3, bold=True),)),), compact=True)
        fold = table.layout(HEADERS, (RowSpec((Span("Older", 3, bold=True),), collapsible=True),),
                            compact=True)
        icon_w, _, gap = table.fold_icon_box()
        self.assertAlmostEqual(fold.contents[0][0].left() - plain.contents[0][0].left(),
                               icon_w + gap, places=3)

    def test_cell_at_and_cell_rect(self):
        w = self.make(expanded=True)
        rect = w.cell_rect(1, 1)
        self.assertEqual(w.cell_at(rect.center()), (1, 1))
        self.assertEqual(w.cell_at(w.cell_rect(3, 2).center()), (3, 0), "a span: its first column")
        self.assertEqual(w.cell_at(QPointF(-5, -5)), (-1, -1))


if __name__ == "__main__":
    unittest.main()

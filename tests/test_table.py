# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.table: table.css's column widths, cell boxes, row states and hover."""

import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fomantic_qt import table
from fomantic_qt._css import css_colour as rgba

HEADERS = ("Name", "Status")
PLAIN = tuple(table.RowSpec(c) for c in (("John", "Pending"), ("Jamie", "Approved"),
                                         ("Jill", "Denied")))
STATE_ROWS = tuple(table.RowSpec(*r) for r in (
    (("John", "Pending"), None), (("Jamie", "Selected"), "active"),
    (("Jill", "Approved"), "positive"), (("Jack", "Denied"), "negative"),
    (("Jess", "Expiring"), "warning"), (("Joan", "Archived"), "disabled")))


class QtCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()


class RowStyleTest(unittest.TestCase):
    def test_plain_striped_and_state_rows(self):
        self.assertEqual(table.resolve_row().background.alpha(), 0)
        self.assertEqual(rgba(table.resolve_row(striped=True).background),
                         "rgba(0, 0, 50, 0.02)")
        pos = table.resolve_row("positive")
        self.assertEqual((pos.background.name(), pos.color.name()), ("#fcfff5", "#2c662d"))
        act = table.resolve_row("active")
        self.assertEqual((act.background.name(), rgba(act.color)), ("#e0e0e0", "rgba(0, 0, 0, 0.87)"))

    def test_a_state_beats_the_stripe(self):
        self.assertEqual(table.resolve_row("negative", striped=True).background.name(), "#fff6f6")

    def test_hover_has_its_own_colours_per_state(self):
        h = table.resolve_row(hover=True)
        self.assertEqual((rgba(h.background), rgba(h.color)),
                         ("rgba(0, 0, 0, 0.05)", "rgba(0, 0, 0, 0.95)"))
        w = table.resolve_row("warning", hover=True)
        self.assertEqual((w.background.name(), w.color.name()), ("#fff4e4", "#493107"))
        a = table.resolve_row("active", hover=True)
        self.assertEqual(a.background.name(), "#e0e0e0")     # `tr.active:hover` keeps the active fill

    def test_disabled_row_keeps_the_table_colour_and_never_takes_the_hover(self):
        d = table.resolve_row("disabled", hover=True)
        self.assertEqual(rgba(d.color), "rgba(0, 0, 0, 0.87)")
        self.assertEqual(d.background.alpha(), 0)

    def test_unknown_state(self):
        with self.assertRaises(ValueError):
            table.resolve_row("sorted")


class CellBoxTest(unittest.TestCase):
    def box(self, header, col=0, ncols=2, row=0, **kw):
        kw = {"compact": False, "celled": False, "very_basic": False, **kw}
        return table._cell_box(header, col, ncols, row, **kw)

    def test_header_cell_has_a_bottom_border_and_td_a_top_border_but_the_first_row(self):
        th = self.box(True)
        self.assertEqual((th.pad, th.border), ((13.0, 11.0, 13.0, 11.0), (0.0, 0.0, 1.0, 0.0)))
        first, later = self.box(False, row=0), self.box(False, row=1)
        self.assertEqual((first.pad, first.border[0]), ((11.0, 11.0, 11.0, 11.0), 0.0))
        self.assertEqual(later.border[0], 1.0)

    def test_celled_adds_a_left_border_to_every_cell_but_the_first(self):
        self.assertEqual(self.box(False, 0, celled=True).border[3], 0.0)
        self.assertEqual(self.box(False, 1, celled=True).border[3], 1.0)
        self.assertEqual(self.box(True, 1, celled=True).border[3], 1.0)

    def test_compact_paddings(self):
        td, th = self.box(False, compact=True), self.box(True, compact=True)
        self.assertEqual(td.pad, (7.0, 9.8, 7.0, 9.8))
        self.assertEqual(th.pad, (13.0, 9.8, 13.0, 9.8))     # only the sides change

    def test_very_basic_drops_the_outer_paddings_and_the_headers_top(self):
        first, last = self.box(False, 0, very_basic=True), self.box(False, 1, very_basic=True)
        self.assertEqual((first.pad[3], first.pad[1]), (0.0, 11.0))
        self.assertEqual((last.pad[1], last.pad[3]), (0.0, 11.0))
        self.assertEqual(self.box(True, very_basic=True).pad[0], 0.0)

    def test_the_declared_padding_is_not_truncated_but_layout_uses_1_64_px(self):
        b = self.box(False, compact=True)
        self.assertEqual(b.pad[1], 9.8)
        self.assertEqual(b.lu_pad()[1], 9.796875)


class LayoutTest(QtCase):
    def lay(self, rows=PLAIN, **kw):
        return table.layout(HEADERS, rows, width=768, **kw)

    def test_default_table_measured_in_the_reference(self):
        lay = self.lay()
        self.assertEqual(lay.col_w, [320.515625, 445.484375])
        self.assertEqual((lay.head.height(), [r.height() for r in lay.rows], lay.height),
                         (47.0, [42.0, 43.0, 43.0], 177.0))
        self.assertEqual(lay.head_cells[1].x(), 321.515625)
        self.assertEqual(sum(lay.col_w), 766.0)                # 768 less the 1 px borders

    def test_celled_compact_and_very_basic_columns(self):
        self.assertEqual(self.lay(celled=True).col_w, [318.265625, 447.734375])
        self.assertEqual(self.lay(compact=True).col_w, [318.3125, 447.6875])
        vb = self.lay(very_basic=True)
        self.assertEqual((vb.col_w, vb.border, vb.head.height(), vb.height),
                         ([309.78125, 458.21875], 0.0, 34.0, 162.0))

    def test_excess_width_is_shared_in_proportion_to_max_content(self):
        lay = self.lay()
        tw = table.text_width
        a = max(tw("Name", 14, 700), tw("John", 14, 400), tw("Jamie", 14, 400), tw("Jill", 14, 400)) + 22
        b = max(tw("Status", 14, 700), tw("Pending", 14, 400), tw("Approved", 14, 400),
                tw("Denied", 14, 400)) + 22
        self.assertAlmostEqual(lay.col_w[0] / lay.col_w[1], a / b, places=3)

    def test_a_table_is_never_narrower_than_its_widest_words(self):
        # as in a browser, where it overflows its container (tests/test_text_wrap.py)
        lay = table.layout(HEADERS, PLAIN, width=60)
        self.assertEqual(lay.width, table.layout(HEADERS, PLAIN, width=None).width)   # one word each

    def test_cells_stack_in_rows_below_the_header(self):
        lay = self.lay()
        self.assertEqual([r.y() for r in lay.rows], [48.0, 90.0, 133.0])
        self.assertEqual(lay.cells[1][0].y(), 90.0)


class WidgetTest(QtCase):
    def make(self, rows=STATE_ROWS, **kw):
        kw.setdefault("selectable", True)
        return table.Table(HEADERS, rows, width=768, **kw)

    def move_to(self, w, point):
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(point), w.mapToGlobal(QPointF(point)),
            Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def test_size_is_the_layout(self):
        w = self.make(PLAIN)
        self.assertEqual((w.width(), w.height()), (768, 177))

    def test_hover_follows_the_row_under_the_pointer(self):
        w = self.make()
        self.assertEqual((w.state(), w.hover_row()), ("default", -1))
        self.move_to(w, w.layout().rows[2].center())
        self.assertEqual((w.state(), w.hover_row()), ("hover-3", 2))
        self.assertEqual(rgba(w.row_style(2).background), "rgba(247, 255, 230, 1)")

    def test_a_disabled_row_and_the_header_are_never_hovered(self):
        w = self.make()
        self.move_to(w, w.layout().rows[5].center())
        self.assertEqual(w.hover_row(), -1)
        self.move_to(w, w.layout().head.center())
        self.assertEqual(w.hover_row(), -1)

    def test_a_table_that_is_not_selectable_tracks_hover_but_keeps_its_look(self):
        w = self.make(PLAIN, selectable=False)
        self.move_to(w, w.layout().rows[1].center())
        self.assertEqual(w.hover_row(), 1)
        self.assertEqual(w.row_style(1).background.alpha(), 0)

    def test_hover_fades_the_cell_colour_over_0_1_s_and_the_background_at_once(self):
        w = self.make()
        self.move_to(w, w.layout().rows[0].center())
        t = w.row_track(0, "color")
        self.assertEqual(t.anim.duration(), 100)
        self.assertEqual(t.start.name(), "#000000")
        self.assertEqual(rgba(t.end), "rgba(0, 0, 0, 0.95)")
        self.assertEqual(rgba(w.row_style(0).background), "rgba(0, 0, 0, 0.05)")

    def test_disabled_cells_have_their_own_colour(self):
        w = self.make()
        self.assertEqual(rgba(w.row_track(5, "color").value), "rgba(40, 40, 40, 0.3)")

    def test_active_row_is_the_state_not_the_click(self):
        w = self.make()
        self.assertEqual(w.active_row(), 1)
        from PySide6.QtTest import QTest
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         w.layout().rows[3].center().toPoint())
        self.assertEqual(w.active_row(), 1)

    def test_a_click_is_reported(self):
        from PySide6.QtTest import QTest
        w = self.make()
        clicks = []
        w.clicked.connect(lambda: clicks.append(1))
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         w.layout().rows[0].center().toPoint())
        self.assertEqual(clicks, [1])

    def test_declared_transitions_are_the_header_and_first_cell(self):
        d = table.declared_transitions(self.make())
        self.assertEqual([(x["part"], x["property"], x["duration_ms"]) for x in d],
                         [("th1", "background", 100.0), ("th1", "color", 100.0),
                          ("r1c1", "background", 100.0), ("r1c1", "color", 100.0)])

    def test_bad_input_is_an_error(self):
        with self.assertRaises(ValueError):
            table.Table(HEADERS, (table.RowSpec(("a", "b"), "sorted"),))
        with self.assertRaises(ValueError):
            table.Table(HEADERS, (table.RowSpec(("only one",)),))


def sized(w, h):
    """A widget cell of a fixed size, as a QWidgetItem sees it."""
    from PySide6.QtWidgets import QWidget
    x = QWidget()
    x.setFixedSize(w, h)
    return x


class SetRowsTest(QtCase):
    def make(self, **kw):
        kw.setdefault("selectable", True)
        return table.Table(HEADERS, width=768, **kw)

    def move_to(self, w, point):
        QApplication.sendEvent(w, QMouseEvent(
            QEvent.Type.MouseMove, QPointF(point), w.mapToGlobal(QPointF(point)),
            Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def test_rows_are_optional_and_set_rows_replaces_the_body(self):
        w = self.make()
        head = 1 + 47 + 1                                       # the borders and the header row
        self.assertEqual((len(w.rows), w.height()), (0, head))
        w.set_rows([("John", "Pending"), ("Jamie", "Approved")])
        self.assertEqual([r.cells for r in w.rows], [("John", "Pending"), ("Jamie", "Approved")])
        self.assertEqual(w.height(), head + 42 + 43)
        w.set_rows([("Jill", "Denied")])
        self.assertEqual((len(w.rows), w.height()), (1, head + 42))

    def test_set_rows_pads_a_short_row_and_refuses_a_long_one(self):
        w = self.make()
        w.set_rows([("only",)])
        self.assertEqual(w.rows[0].cells, ("only", ""))
        with self.assertRaises(ValueError):
            w.set_rows([("a", "b", "c")])

    def test_a_row_may_carry_its_state(self):
        w = self.make()
        w.set_rows([table.RowSpec(("a", "b"), "positive")])
        self.assertEqual(w.row_style(0).background.name(), "#fcfff5")

    def test_indents_move_the_first_cell_of_a_row_in(self):
        w = self.make()
        w.set_rows([("Total", "1"), ("Child", "2"), ("Grandchild", "3")], indents=[0, 1, 2])
        boxes = w.layout().boxes
        self.assertEqual([b[0].pad[3] for b in boxes], [11.0, 11.0 + 21.0, 11.0 + 42.0])
        self.assertEqual([b[1].pad[3] for b in boxes], [11.0] * 3)      # only the first cell
        # a level the list does not reach, or 0, is no indent
        w.set_rows([("a", "1"), ("b", "2")], indents=[1])
        self.assertEqual([b[0].pad[3] for b in w.layout().boxes], [32.0, 11.0])

    def test_the_indent_widens_the_first_column(self):
        flat, nested = self.make(), self.make()
        flat.set_rows([("Total", "1")])
        nested.set_rows([("Total", "1")], indents=[2])
        self.assertGreater(nested.layout().col_w[0], flat.layout().col_w[0])

    def test_a_widget_cell_sets_its_columns_width_and_its_rows_height(self):
        w = self.make(compact=True)
        child = sized(56, 30)
        w.set_rows([("Total", child), ("Other", "text")])
        lay = w.layout()
        # compact: 7 px above and below; the first body row has no top border
        self.assertEqual(lay.rows[0].height(), 7 + 30 + 7)
        self.assertEqual(lay.rows[1].height(), 1 + 7 + 20 + 7)
        # the widget sits at the cell's content box: left padding in, vertically centred
        c = lay.cells[0][1]
        self.assertEqual(lay.contents[0][1].topLeft().toPoint().x(), round(c.left() + 9.8))
        self.assertEqual(lay.contents[0][1].size().toSize().width(), 56)
        self.assertEqual(child.geometry().size().width(), 56)
        self.assertEqual(child.geometry().y(), round(lay.rows[0].top() + 7))
        self.assertIs(child.parentWidget(), w)

    def test_a_widget_cell_is_laid_out_in_its_column(self):
        w = self.make()
        child = sized(60, 24)
        w.set_rows([("a", child)])
        lay = w.layout()
        self.assertGreaterEqual(lay.col_w[1], 60 + 22)           # its max-content and paddings
        self.assertEqual(child.x(), round(lay.col_x[1] + 11))

    def test_text_in_a_row_made_taller_by_a_widget_is_centred(self):
        w = self.make()
        w.set_rows([("Total", sized(40, 30))])
        lay = w.layout()
        # row: 11 + 30 + 11 = 52; a text cell is 11 + 20 + 11 = 42: 5 px more above its text
        self.assertEqual(lay.contents[0][0].top() - lay.rows[0].top(), 11 + 5)
        self.assertEqual(lay.contents[0][1].top() - lay.rows[0].top(), 11)

    def test_a_widget_taller_than_the_line_in_every_cell_of_a_row(self):
        w = self.make()
        w.set_rows([(sized(10, 25), sized(10, 31))])
        self.assertEqual(w.layout().rows[0].height(), 11 + 31 + 11)

    def test_set_rows_deletes_the_old_widget_cells(self):
        import shiboken6
        from PySide6.QtCore import QEvent as E
        w = self.make()
        child = sized(10, 10)
        w.set_rows([("a", child)])
        w.set_rows([("a", "b")])
        QApplication.sendPostedEvents(None, E.Type.DeferredDelete)
        self.assertFalse(shiboken6.isValid(child))

    def test_set_text_changes_a_cell_in_place_and_keeps_the_hover(self):
        w = self.make()
        w.set_rows([("John", "Pending"), ("Jamie", "Approved")])
        self.move_to(w, w.layout().rows[1].center())
        track = w.row_track(1, "color")
        before = w.layout().col_w[1]
        w.set_text(1, 1, "Approved by the committee")
        self.assertEqual(w.rows[1].cells, ("Jamie", "Approved by the committee"))
        self.assertEqual(w.hover_row(), 1)
        self.assertIs(w.row_track(1, "color"), track)           # not rebuilt: no restarted fade
        self.assertGreater(w.layout().col_w[1], before)         # the column follows its content
        self.assertEqual(w.state(), "hover-2")

    def test_set_text_refuses_a_widget_cell(self):
        w = self.make()
        w.set_rows([("a", sized(5, 5))])
        with self.assertRaises(ValueError):
            w.set_text(0, 1, "text")

    def test_the_pointer_over_a_widget_cell_is_over_its_row(self):
        from PySide6.QtGui import QEnterEvent
        w = self.make()
        child = sized(40, 24)
        w.set_rows([("a", "b"), ("c", child)])
        w.show()
        pos = QPointF(child.width() / 2, child.height() / 2)
        QApplication.sendEvent(child, QEnterEvent(pos, child.mapTo(w, pos.toPoint()),
                                                  child.mapToGlobal(pos)))
        self.assertEqual(w.hover_row(), 1)
        # the pointer leaving the table clears it, as it does from a text cell
        QApplication.sendEvent(w, QEvent(QEvent.Type.Leave))
        self.assertEqual(w.hover_row(), -1)
        w.hide()

    def test_a_widget_inside_a_widget_cell_also_hovers_the_row(self):
        from PySide6.QtGui import QEnterEvent
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget
        w = self.make()
        box = QWidget()
        QHBoxLayout(box).addWidget(inner := QLabel("x"))
        w.set_rows([("a", "b"), ("c", box)])
        w.show()
        pos = QPointF(2, 2)
        QApplication.sendEvent(inner, QEnterEvent(pos, pos, inner.mapToGlobal(pos)))
        self.assertEqual(w.hover_row(), 1)
        w.hide()


if __name__ == "__main__":
    unittest.main()

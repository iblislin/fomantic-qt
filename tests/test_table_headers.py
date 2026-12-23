# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.table: the tooltip and the rectangle of a column title, and new columns (#70)."""

import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QHelpEvent, QImage
from PySide6.QtWidgets import QApplication, QLineEdit, QToolTip, QVBoxLayout, QWidget
from shiboken6 import isValid

from fomantic_qt import table
from fomantic_qt.table import RowSpec, Span, Table

THREE = ("Model", "Size", "State")
ROWS = (("r6 q8_0", "874 MB", "In use"), ("r6 f16", "1.6 GB", "Not downloaded"))


def pump(n=5):
    for _ in range(n):
        QApplication.processEvents()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def pixels(w, scale=1.0):
    image = QImage(round(w.width() * scale), round(w.height() * scale), QImage.Format.Format_ARGB32)
    image.setDevicePixelRatio(scale)
    image.fill(Qt.GlobalColor.white)
    w.render(image, QPoint(0, 0))
    return image


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def own(self, w):
        from harness import qt_driver
        self.addCleanup(qt_driver.dispose, w)
        return w

    def table(self, titles=THREE, rows=ROWS, cls=Table, **kw):
        return self.own(cls(titles, rows, **{"celled": True, "width": 600, **kw}))

    def layouts(self, w):
        """The list that gets an item for each new layout."""
        made, lay_out = [], w._lay_out
        w._lay_out = lambda: made.append(1) or lay_out()
        return made

    def state(self, w):
        return (w.headers, w.collapsing, dict(w._widths), w.rows, w.layout(), w.size(), w.sizeHint(),
                [w.header_tooltip(c) for c in range(len(w.headers))], pixels(w))


class TitleTooltip(Case):
    def rest(self, w, at):
        """What the pointer that rests at ``at`` shows: (text, rectangle), None for no tooltip."""
        event = QHelpEvent(QEvent.Type.ToolTip, at, w.mapToGlobal(at))
        with mock.patch.object(table.QToolTip, "showText") as shown:
            QApplication.sendEvent(w, event)
        return shown.call_args and (shown.call_args.args[1], shown.call_args.args[3])

    def over(self, w, column):
        return self.rest(w, w.header_rect(column).center().toPoint())

    def test_the_pointer_on_a_title_shows_its_tooltip(self):
        w = self.table()
        w.set_header_tooltip(1, "The size of the file")
        self.assertEqual(w.header_tooltip(1), "The size of the file")
        text, rect = self.over(w, 1)
        self.assertIn("The size of the file", text)
        self.assertTrue(QRectF(rect).contains(w.header_rect(1)))
        self.assertIsNone(self.over(w, 0))
        self.assertIsNone(self.rest(w, w.cell_rect(0, 1).center().toPoint()), "a cell below it")
        w.set_header_tooltip(1, "")
        self.assertEqual((w.header_tooltip(1), self.over(w, 1)), ("", None))

    def test_qt_shows_it(self):
        w = self.table()
        w.show()
        w.set_header_tooltip(0, "What it is")
        at = w.header_rect(0).center().toPoint()
        self.addCleanup(QToolTip.hideText)
        QApplication.sendEvent(w, QHelpEvent(QEvent.Type.ToolTip, at, w.mapToGlobal(at)))
        self.assertIn("What it is", QToolTip.text())

    def test_the_text_is_plain(self):
        w = self.table()
        w.set_header_tooltip(0, "<b>x</b> & y\nz")
        self.assertEqual(w.header_tooltip(0), "<b>x</b> & y\nz")
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp; y<br>z", self.over(w, 0)[0])

    def test_the_tooltip_of_the_table_shows_where_a_title_has_none(self):
        w = self.table()
        w.setToolTip("the table's")
        w.set_header_tooltip(0, "the title's")
        w.show()
        self.addCleanup(QToolTip.hideText)
        for column, text in ((1, "the table's"), (0, "the title's")):
            at = w.header_rect(column).center().toPoint()
            QApplication.sendEvent(w, QHelpEvent(QEvent.Type.ToolTip, at, w.mapToGlobal(at)))
            self.assertIn(text, QToolTip.text())
        self.assertEqual(w.toolTip(), "the table's")

    def test_it_costs_no_layout_and_stays_with_new_rows(self):
        w = self.table()
        made = self.layouts(w)
        with mock.patch.object(w, "update") as updated:
            w.set_header_tooltip(2, "The state")
        self.assertEqual((made, updated.call_count), ([], 0))
        w.set_rows(ROWS[:1])
        self.assertEqual(w.header_tooltip(2), "The state")

    def test_a_column_that_does_not_exist(self):
        w = self.table()
        for ask in (lambda c: w.set_header_tooltip(c, "x"), w.header_tooltip, w.header_rect,
                    w.column_width):
            for column in (3, -1):
                with self.assertRaises(IndexError):
                    ask(column)


class TitleRect(Case):
    def test_it_is_there_before_the_table_is_shown(self):
        """The constructor makes the first layout."""
        w = self.table(width=None)
        self.assertFalse(w.isVisible())
        rects = [w.header_rect(c) for c in range(3)]
        self.assertTrue(all(r.width() > 0 and r.height() > 0 for r in rects))
        self.assertEqual(rects, w.layout().head_cells)
        rects[0].setWidth(1)
        self.assertNotEqual(w.header_rect(0).width(), 1, "a copy")

    def test_the_title_at_a_point(self):
        w = self.table()
        for column in range(3):
            self.assertEqual(w.header_at(w.header_rect(column).center()), column)
            self.assertEqual(w.header_at(w.header_rect(column).center().toPoint()), column)
        for at in (w.cell_rect(0, 0).center(), QPointF(-5, 5), QPointF(5, 5000)):
            self.assertEqual(w.header_at(at), -1)


class NewColumns(Case):
    def edits(self, n=2):
        return [QLineEdit(str(i)) for i in range(n)]

    def test_columns_and_rows_in_one_layout(self):
        w = self.table()
        made = self.layouts(w)
        w.set_headers(THREE[:2], rows=[r[:2] for r in ROWS])
        self.assertEqual((w.headers, len(made)), (THREE[:2], 1))
        self.assertEqual(w.cell(1, 1), "1.6 GB")

    def test_the_pixels_are_those_of_a_new_table(self):
        for width in (None, 600, 150):
            changed = self.table(width=width, collapsing=(0, 2))
            changed.set_headers(("Name", "State"), (1,), rows=[(a, c) for a, _b, c in ROWS])
            new = self.table(("Name", "State"), [(a, c) for a, _b, c in ROWS], width=width,
                             collapsing=(1,))
            for w in (changed, new):
                if width is None:
                    w.resize(300, w.height())
            self.assertEqual((changed.size(), changed.sizeHint(), changed.minimumSizeHint()),
                             (new.size(), new.sizeHint(), new.minimumSizeHint()))
            for scale in (1.0, 1.25, 1.5):
                self.assertEqual(pixels(changed, scale), pixels(new, scale), (width, scale))

    def test_other_titles_keep_the_rows(self):
        edit = QLineEdit("x")
        w = self.table(rows=[RowSpec((edit, "b", "c"), "active"), ("d", "e", "f")], collapsing=(1,))
        w.set_column_width(0, 200)
        made = self.layouts(w)
        with mock.patch.object(w, "set_rows") as set_rows:
            w.set_headers(("Modell", "Größe", "Zustand"))
        set_rows.assert_not_called()
        self.assertEqual((w.headers, w.collapsing, w.column_width(0), w.active_row(), len(made)),
                         (("Modell", "Größe", "Zustand"), (1,), 200.0, 0, 1))
        self.assertIs(w.cell(0, 0), edit)
        pump()
        self.assertTrue(isValid(edit))

    def test_the_hover_follows_the_rows_under_a_higher_title(self):
        """Longer titles wrap, the rows move down, and the pointer that rests is on another row."""
        for rows in (None, ROWS):
            w = self.table(width=240, selectable=True)
            w.show()
            at = w.mapToGlobal(w.cell_rect(1, 0).center().toPoint())
            with mock.patch.object(w, "underMouse", return_value=True), \
                    mock.patch.object(table.QCursor, "pos", return_value=at):
                w._hover_at_global(at)
                self.assertEqual(w.hover_row(), 1)
                w.set_headers(("Name of the model that listens", *THREE[1:]), rows=rows)
                self.assertGreater(w.cell_rect(1, 0).top(), w.mapFromGlobal(at).y())
                self.assertEqual(w.hover_row(), w.row_at(w.mapFromGlobal(at)))
                self.assertNotEqual(w.hover_row(), 1)

    def test_nothing_new_costs_nothing(self):
        w = self.table(collapsing=(1,))
        made = self.layouts(w)
        with mock.patch.object(w, "update") as updated, \
                mock.patch.object(w, "updateGeometry") as asked:
            w.set_headers(THREE)
            w.set_headers(list(THREE), (1,))
        self.assertEqual((made, updated.call_count, asked.call_count), ([], 0, 0))
        w.set_headers(THREE, ())
        self.assertEqual((w.collapsing, len(made)), ((), 1), "the control")

    def test_what_belongs_to_a_column(self):
        w = self.table(collapsing=(0, 2))
        w.set_column_width(1, 90)
        w.set_column_width(2, 80)
        for column, title in enumerate(THREE):
            w.set_header_tooltip(column, f"about {title}")

        def tips():
            return [w.header_tooltip(c) for c in range(len(w.headers))]
        w.set_headers(THREE[:2], rows=())
        self.assertEqual((w.collapsing, w.column_width(1), tips()),
                         ((0,), 90.0, ["about Model", "about Size"]))
        w.set_headers(THREE, rows=())       # the column comes back without what it had
        self.assertEqual((w.collapsing, w.column_width(2), tips()),
                         ((0,), None, ["about Model", "about Size", ""]))
        w.set_headers(("New", *THREE), rows=())
        self.assertEqual(tips(), [""] * 4, "none moves to another column")
        self.assertEqual(w.column_width(1), 90.0)

    def test_the_active_row(self):
        w = self.table(rows=[ROWS[0], RowSpec(ROWS[1], "active")])
        w.set_headers(THREE[:2], rows=[RowSpec(ROWS[0][:2], "active"), ROWS[1][:2]])
        self.assertEqual(w.active_row(), 0)
        w.set_headers(THREE[:2], rows=[r[:2] for r in ROWS])
        self.assertEqual(w.active_row(), -1, "the new rows say it")

    def test_a_widget_in_the_new_rows_keeps_the_focus_and_another_one_goes(self):
        window = self.own(QWidget())
        box = QVBoxLayout(window)
        outside, edits = QLineEdit("outside"), self.edits(3)
        w = Table(THREE, [(e, "b", "c") for e in edits], width=None, celled=True)
        box.addWidget(outside)
        box.addWidget(w)
        window.show()
        window.activateWindow()
        pump()
        edits[1].setFocus()
        self.assertTrue(edits[1].hasFocus())
        w.set_headers(THREE[:2], rows=[(edits[1], "b"), (edits[2], "e")])
        pump()
        self.assertEqual([isValid(e) for e in edits], [False, True, True])
        self.assertTrue(edits[1].hasFocus())
        self.assertTrue(edits[1].isVisible())
        w.set_headers(THREE, rows=[(edits[2], "b", "c")])
        pump()
        self.assertEqual([isValid(e) for e in edits], [False, False, True])
        focused = QApplication.focusWidget()
        self.assertTrue(focused is None or isValid(focused))
        for _ in range(3):                  # nothing of the old rows is asked or painted
            w.resize(w.width() - 10, w.height())
            edits[2].setText("longer than before")
            edits[2].updateGeometry()
            pump()
            window.grab()

    def test_the_active_row_holds_the_widget_with_the_focus(self):
        """The widget stays with its focus in another row; the state `active` does not go with it.
        Then the active row goes with its widget, and nothing asks or paints the deleted one."""
        window = self.own(QWidget())
        box = QVBoxLayout(window)
        edits = self.edits()
        w = Table(THREE, [RowSpec((edits[0], "b", "c"), "active"), (edits[1], "e", "f")],
                  width=None, celled=True, selectable=True)
        box.addWidget(w)
        box.addWidget(QLineEdit("outside"))
        window.show()
        window.activateWindow()
        pump()
        edits[0].setFocus()
        self.assertTrue(edits[0].hasFocus())
        w.set_headers(THREE[:2], rows=[RowSpec((edits[1], "e"), "active"), (edits[0], "b")])
        pump()
        self.assertEqual((w.active_row(), w.cell(1, 0)), (0, edits[0]))
        self.assertTrue(edits[0].hasFocus() and isValid(edits[1]))
        edits[1].setFocus()
        w.set_headers(THREE, rows=[("a", "b", "c"), (edits[0], "e", "f")])
        pump()
        self.assertEqual((w.active_row(), [isValid(e) for e in edits]), (-1, [True, False]))
        focused = QApplication.focusWidget()
        self.assertTrue(focused is None or isValid(focused))
        for width in (500, 300):
            window.resize(width, window.height())
            edits[0].updateGeometry()
            pump()
            window.grab()
            self.assertEqual(w.cell_at(w.cell_rect(1, 2).center()), (1, 2))

    def test_a_slot_that_reads_the_table_while_the_focus_moves(self):
        window = self.own(QWidget())
        box = QVBoxLayout(window)
        edits, seen = self.edits(), []
        w = Table(THREE, [(e, "b", "c") for e in edits], width=None)
        box.addWidget(w)
        box.addWidget(QLineEdit("outside"))
        window.show()
        window.activateWindow()
        pump()
        edits[0].setFocus()

        def moved(_old, _new):
            seen.append((len(w.headers), w.cell(0, 1), w.header_at(w.header_rect(1).center())))
        QApplication.instance().focusChanged.connect(moved)
        self.addCleanup(QApplication.instance().focusChanged.disconnect, moved)
        w.set_headers(THREE[:2], rows=[("a", "new")])
        pump()
        self.assertEqual(set(seen), {(2, "new", 1)})

    def test_a_group_that_slides_goes_on_under_other_titles(self):
        rows = [RowSpec((Span("Older", 3, bold=True),), collapsible=True),
                RowSpec(("a", "b", "c")), RowSpec(("d", "e", "f"))]
        w = self.table(rows=rows)
        w.show()
        w.open_group(0)
        w.group_animation(0).setCurrentTime(100)
        height = w.height()
        w.set_headers(("A", "B", "C"))
        self.assertEqual((w.group_phase(0), w.height()), ("opening", height))
        w.group_animation(0).setCurrentTime(w.group_animation(0).duration())
        self.assertGreater(w.height(), height)
        w.set_headers(("A", "B"), rows=[RowSpec((Span("Older", 2),), collapsible=True),
                                        RowSpec(("a", "b"))])
        self.assertEqual((w.groups(), w.group_phase(0)), ([0], "closed"))

    def test_an_error_changes_nothing(self):
        edit = QLineEdit("x")
        w = self.table(rows=[(edit, "b", "c"), *ROWS], collapsing=(1,))
        w.set_column_width(2, 90)
        w.set_header_tooltip(0, "tip")
        before, made = self.state(w), self.layouts(w)

        def broken():
            yield ("a", "b")
            raise RuntimeError("the application's")
        for error, call in (
                (ValueError, lambda: w.set_headers(())),
                (ValueError, lambda: w.set_headers((), rows=())),
                (ValueError, lambda: w.set_headers(THREE[:2])),
                (ValueError, lambda: w.set_headers((*THREE, "More"))),
                (ValueError, lambda: w.set_headers(THREE[:2], rows=ROWS)),
                (ValueError, lambda: w.set_headers(THREE, indents=[1])),
                (IndexError, lambda: w.set_headers(THREE[:2], (2,), rows=())),
                (IndexError, lambda: w.set_headers(THREE[:2], (-1,), rows=())),
                (RuntimeError, lambda: w.set_headers(THREE[:2], rows=broken()))):
            with self.assertRaises(error):
                call()
            self.assertEqual(self.state(w), before)
        self.assertEqual(made, [])
        pump()
        self.assertTrue(isValid(edit))
        w.set_headers(("A",), rows=[("a",)], indents=[1])
        self.assertEqual((w.headers, w.rows[0].indent), (("A",), 1), "the control")

    def test_a_table_that_is_empty_or_hidden(self):
        w = self.table(rows=())
        w.set_headers(("A", "B"))           # no row that could not fit
        self.assertEqual(len(w.layout().head_cells), 2)
        self.assertGreater(w.height(), 0)
        w.show()
        self.assertEqual(w.header_rect(1), w.layout().head_cells[1])

    def test_a_subclass_with_rows_of_its_own(self):
        class Padded(Table):
            def set_rows(self, rows, indents=None):
                super().set_rows([(*r, *[""] * (len(self.headers) - len(r) - 1), "end") for r in rows],
                                 indents)
        w = self.table(cls=Padded, rows=())
        w.set_headers(("A", "B", "C", "D"), rows=[("a",)])
        self.assertEqual([w.cell(0, c) for c in range(4)], ["a", "", "", "end"])


if __name__ == "__main__":
    unittest.main()

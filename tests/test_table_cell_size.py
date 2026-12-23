# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A widget cell of a `Table` that asks for another size (issue #58): the table lays itself out
again, once for each turn of the event loop, and only when a size is really another one.

The tests count the calls of ``table.layout``. Each of them also makes a change that must cause a
layout, so none passes because nothing was counted."""

from __future__ import annotations

import contextlib
import gc
import io
import weakref
from unittest import mock

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QSize
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget
from shiboken6 import isValid

from fomantic_qt import table
from fomantic_qt.button import Button
from fomantic_qt.contrib.download import DownloadRow
from fomantic_qt.table import Block, RowSpec, Span, Table
from tests.qt_cleanup import QtCleanup

HEADERS = ("Model", "State", "Do")


class Cell(QWidget):
    """A leaf widget with a size hint that a test sets."""

    def __init__(self, w: int, h: int = 20):
        super().__init__()
        self._hint = QSize(w, h)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._hint

    def ask(self, w: int, h: int = 20) -> None:
        self._hint = QSize(w, h)
        self.updateGeometry()


class Restless(QWidget):
    """A cell that asks for another width at each width it gets."""

    def __init__(self):
        super().__init__()
        self.wide = 100

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.wide if self.width() != self.wide else self.wide - 40, 20)

    def resizeEvent(self, event) -> None:  # noqa: N802
        self.updateGeometry()


class Wrapped(QWidget):
    """A block that is as tall as its text at the width it has now, and tells only its size hint
    (no height for width): right only after a second layout."""

    AREA = 12000

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(40, 10)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.AREA // 20, max(10, self.AREA // max(self.width(), 1)))

    def resizeEvent(self, event) -> None:  # noqa: N802
        self.updateGeometry()


class Requests(QObject):
    """Counts the LayoutRequests of the widget it watches."""

    seen = 0

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += event.type() == QEvent.Type.LayoutRequest
        return False


class CellSizeTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(table, "layout", wraps=table.layout)
        self.layouts = patch.start()
        self.addCleanup(patch.stop)

    def spin(self, passes: int = 10) -> None:
        for _ in range(passes):
            QCoreApplication.processEvents()

    def count(self, change, passes: int = 10) -> int:
        """The layouts that ``change()`` causes, when all the events before it are done."""
        self.spin()
        self.layouts.reset_mock()
        change()
        self.spin(passes)
        return self.layouts.call_count

    def table(self, *cells, show: bool = True, **kw) -> Table:
        """One row for each cell, which is in the last (collapsing) column."""
        kw = {"celled": True, "width": 500, "collapsing": (2,), **kw}
        t = Table(HEADERS, tuple((f"m{i}", "ready", c) for i, c in enumerate(cells)), **kw)
        return self.shown(t) if show else self.track(t)

    def grouped(self, *cells, expanded: bool) -> Table:
        rows = [RowSpec((Span("Older", 3, bold=True),), collapsible=True, expanded=expanded)]
        rows += [RowSpec((f"m{i}", "ready", c)) for i, c in enumerate(cells)]
        return self.shown(Table(HEADERS, rows, celled=True, width=500, collapsing=(2,)))

    def assertLaidOut(self, t: Table) -> None:  # noqa: N802
        """The table is as a new layout of its cells makes it, and each cell has its size."""
        lay = table.layout(t.headers, t.rows, t.celled, t.compact, t.very_basic, t._width,
                           collapsing=t.collapsing)
        self.assertEqual(t.layout().col_w, lay.col_w)
        self.assertEqual([r.height() for r in t.layout().rows], [r.height() for r in lay.rows])
        self.assertEqual(t.height(), table.snap(t.layout().height))
        for r in t.rows:
            for c in r.cells:
                if isinstance(c, QWidget) and not c.isHidden():
                    self.assertEqual(c.size(), c.sizeHint())

    # -- where the cell is -------------------------------------------------------------
    def test_a_cell_of_a_row_takes_its_new_size(self):
        a, b = Cell(65), Cell(30)
        t = self.table(a, b)
        column = t.layout().col_w[2]
        for size in ((39, 20), (90, 20), (90, 44), (45, 12)):
            with self.subTest(size=size):
                self.assertEqual(self.count(lambda: a.ask(*size)), 1)
                self.assertLaidOut(t)
        self.assertEqual(t.layout().col_w[2], column - 20)

    def test_a_button_that_loses_its_text(self):
        b = Button("Use this one")
        t = self.table(b)
        before = b.width()

        def icon_only():
            b.set_icon("heart")
            b.setText("")
        self.assertEqual(self.count(icon_only), 1)
        self.assertLess(b.width(), before)
        self.assertLaidOut(t)

    def test_a_cell_of_an_open_group_takes_its_new_size(self):
        a = Cell(65)
        t = self.grouped(a, Cell(30), expanded=True)
        self.assertIsNot(a.parentWidget(), t)       # (it is in the clip of the group)
        self.assertEqual(self.count(lambda: a.ask(39, 30)), 1)
        self.assertLaidOut(t)

    def test_a_change_in_a_closed_group_is_seen_when_it_opens(self):
        for animate in (False, True):
            with self.subTest(animate=animate):
                a = Cell(65)
                t = self.grouped(a, Cell(30), expanded=False)
                self.assertEqual(self.count(lambda: a.ask(90)), 0, "Qt tells a hidden clip nothing")

                def open_():
                    t.open_group(0, animate=animate)
                    t.group_animation(0).setCurrentTime(t.group_animation(0).duration())
                self.assertEqual(self.count(open_), 1)
                self.assertLaidOut(t)

    def test_new_rows_while_a_cell_of_a_group_still_asks(self):
        """The request waits for the clip of the group that the new rows replace. (An error in an
        event handler does not raise: PySide prints it.)"""
        a = Cell(65)
        t = self.grouped(a, expanded=True)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(self.count(lambda: (a.ask(39), t.set_rows(t.rows))), 1)
            self.assertEqual(self.count(lambda: a.ask(50)), 1)
        self.assertEqual(errors.getvalue(), "")
        self.assertLaidOut(t)

    def test_a_change_in_a_hidden_table_is_seen_when_it_is_shown(self):
        a, pages = Cell(65), QStackedWidget()
        t = self.table(a, show=False)
        pages.addWidget(t)
        pages.addWidget(QWidget())
        self.shown(pages)
        self.assertEqual(self.count(lambda: pages.setCurrentIndex(1)), 0)
        self.assertEqual(self.count(lambda: a.ask(39)), 0)
        self.assertEqual(self.count(lambda: pages.setCurrentIndex(0)), 1)
        self.assertLaidOut(t)
        # nothing changed: to show it again costs no layout
        self.assertEqual(self.count(lambda: (pages.setCurrentIndex(1), self.spin(),
                                             pages.setCurrentIndex(0))), 0)

    def test_a_cell_that_the_application_destroys_raises_nothing(self):
        """Qt tells the table while the cell goes, and an exception must not go back to Qt."""
        a, b = Cell(65), Cell(30)
        t = self.table(a, b)
        self.assertEqual(self.count(lambda: a.ask(39)), 1)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            a.deleteLater()
            self.spin()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.assertEqual(self.count(lambda: b.ask(50)), 0)
        self.assertEqual(errors.getvalue(), "")
        self.assertFalse(isValid(a))

    def test_the_layout_around_the_table_follows(self):
        page = QWidget()
        box = QVBoxLayout(page)
        a, below = Cell(65), QLabel("below")
        t = self.table(a, show=False, width=None)
        box.addWidget(t)
        box.addWidget(below)
        box.addStretch(1)
        page.resize(500, 400)
        self.shown(page)
        self.spin()
        y, height = below.y(), t.height()
        self.count(lambda: a.ask(65, 60))
        self.assertGreater(t.height(), height)
        self.assertEqual(below.y() - y, t.height() - height)
        self.assertLaidOut(t)
        # a wider cell in the same row height: the page cannot be as narrow as before
        least, height = box.minimumSize().width(), t.height()
        self.count(lambda: a.ask(105, 60))
        self.assertEqual(t.height(), height)
        self.assertEqual(box.minimumSize().width(), least + 40)

    # -- how many layouts --------------------------------------------------------------
    def test_many_changes_in_one_turn_make_one_layout(self):
        cells = [Cell(30 + i) for i in range(6)]
        t = self.grouped(*cells, expanded=True)
        plain = Cell(20)
        t.set_rows([*t.rows, RowSpec((Span("Other", 3),)), RowSpec(("x", "ready", plain))])
        self.assertIs(plain.parentWidget(), t)      # (so two parents get a request)

        def change():
            for n in (50, 60, 70):
                for i, c in enumerate((*cells, plain)):
                    c.ask(n + i, 20 + i)
        self.assertEqual(self.count(change), 1)
        self.assertLaidOut(t)

    def test_a_cell_is_asked_once_in_a_layout_and_once_in_a_check(self):
        a = Cell(65)
        t = self.table(a, show=False, width=None)
        t.resize(200, 100)
        self.shown(t)
        self.spin()
        with mock.patch.object(table, "widget_size", side_effect=table.widget_size) as asked:
            t.relayout()
            self.assertEqual(asked.call_count, 1)
            self.count(a.updateGeometry)
            self.assertEqual(asked.call_count, 2)
            a.ask(39)
            t.relayout()                    # (and no answer is kept for the next layout)
            self.assertEqual(a.width(), 39)

    def test_a_question_about_the_width_reads_the_rows_once(self):
        """The layout around a table asks for its width many times."""
        a = Cell(65)
        t = self.table(a, Cell(30), Block(Cell(50)), width=None)      # `a` is the widest
        for ask, other in ((t.natural_width, t.min_layout_width), (t.min_layout_width, t.natural_width)):
            ask(), other()
            with mock.patch.object(table, "column_widths", wraps=table.column_widths) as read:
                kept = [ask() for _ in range(5)]
                other(), t.sizeHint(), t.minimumSizeHint()
                self.assertEqual(read.call_count, 0)
                a._hint = QSize(a.sizeHint().width() + 200, 20)     # it tells nobody
                self.assertEqual(ask(), kept[0] + 200)
                self.assertEqual(ask(), kept[0] + 200)
                self.assertEqual(read.call_count, 1)

    def test_a_question_while_new_rows_go_in_is_about_the_new_rows(self):
        """A cell that is shown asks for the width: the rows are new, the layout is not made yet."""
        seen, asked = [], []

        class Counted(Cell):
            def sizeHint(self) -> QSize:  # noqa: N802
                asked.append(self)
                return super().sizeHint()

        class Asks(Counted):
            def showEvent(self, event) -> None:  # noqa: N802
                super().showEvent(event)
                seen.append(t.natural_width())
        old = Counted(65)
        t = self.table(old, width=None)
        before = t.natural_width()
        self.assertIn(old, asked)
        asked.clear()
        t.set_rows([("m0", "a much longer text than before", Asks(65))])
        self.assertTrue(asked)
        self.assertNotIn(old, asked)
        self.assertEqual(seen, [t.natural_width()])
        self.assertGreater(seen[0], before)

    def test_the_kept_width_does_not_keep_an_old_cell(self):
        for width in (None, 500):
            t = self.table(Cell(65), width=width)
            t.natural_width()
            gone = weakref.ref(t.cell(0, 2))
            t.set_rows([("m0", "ready", "text")])
            self.spin()
            self.layouts.reset_mock()           # (it keeps the arguments of each call)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            gc.collect()
            self.assertIsNone(gone(), width)

    def test_the_kept_width_follows_each_change(self):
        """Each answer is that of a new table with the same cells, shown or hidden."""
        for show in (True, False):
            cell, block, late = Cell(65), Cell(80), Cell(300)
            t = self.table(cell, Block(block), show=show, width=None)

            def fresh():
                return [sum(table.column_widths(t.headers, t.rows, True, wraps=w, collapsing=t.collapsing,
                                                widths=t._widths)[0]) + 2 for w in (False, True)]

            def both():
                return [t.natural_width(), t.min_layout_width()]
            seen = [both()]
            for what, change in (
                    ("a block", lambda: setattr(block, "_hint", QSize(150, 20))),
                    ("another row", lambda: t.set_rows([(cell, "x", late)])),
                    ("the widget is hidden", lambda: late.hide()),
                    ("and shown", lambda: late.show()),
                    ("the row is hidden", lambda: t.set_row_hidden(0, True)),
                    ("and shown", lambda: t.set_row_hidden(0, False)),
                    ("a text", lambda: t.set_text(0, 1, "a longer text")),
                    ("a column", lambda: t.set_column_width(1, 400)),
                    ("collapsing", lambda: t.set_collapsing((0, 1))),
                    ("a title", lambda: t.set_headers(("A title that is much longer", "b", "c")))):
                with self.subTest(what=what, show=show):
                    change()
                    seen.append(both())
                    self.assertEqual(seen[-1], fresh())
            self.assertGreater(len({tuple(x) for x in seen}), 7, "the control: the widths did change")

    def test_a_request_without_a_new_size_makes_no_layout(self):
        a, b = Cell(65), Cell(30)
        t = self.table(a, b)
        self.assertEqual(self.count(lambda: a.ask(39)), 1)
        self.assertEqual(self.count(a.updateGeometry), 0)
        self.assertEqual(self.count(lambda: (a.ask(80), a.ask(39))), 0, "there and back")
        self.assertEqual(self.count(t.update), 0)

    def test_a_download_that_reports_progress_makes_no_layout(self):
        state = QWidget()
        row = QHBoxLayout(state)
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel("Not downloaded")
        download = DownloadRow({"waiting": "Waiting", "downloaded": "Downloaded",
                                "checking": "Checking"}, compact=True)
        row.addWidget(label)
        row.addWidget(download, 1)
        download.hide()
        t = self.shown(Table(HEADERS, (("m0", Block(state), "Get"), ("m1", "ready", "Get")),
                             celled=True, width=500))

        def start():
            label.hide()
            download.set_waiting()
            download.show()
        self.assertGreaterEqual(self.count(start), 1)
        self.count(lambda: download.set_bytes(1, 1000))
        for n in range(20, 900, 40):
            self.assertEqual(self.count(lambda n=n: download.set_bytes(n, 1000), 4), 0)
        # and where a report does ask the table for a layout, the check of the sizes answers it
        requests = Requests(t)
        t.installEventFilter(requests)
        self.assertEqual(self.count(state.updateGeometry), 0)
        self.assertEqual(requests.seen, 1)

    # -- a hint that follows from the width ----------------------------------------------
    def test_a_cell_that_never_agrees_with_its_width_makes_no_endless_loop(self):
        inner, outer = Restless(), QWidget()        # (one more, inside a layout of its own)
        QHBoxLayout(outer).addWidget(inner)
        alone = Restless()
        for name, cell, restless in (("alone", alone, alone), ("in a layout", outer, inner)):
            with self.subTest(cell=name):
                self.table(cell)
                self.spin(50)

                def ask(restless=restless):
                    restless.wide = 200
                    restless.updateGeometry()
                n = self.count(ask, 200)
                self.assertGreaterEqual(n, 1)
                self.assertLessEqual(n, 2)
                self.assertEqual(self.count(lambda: None, 200), 0, "it is at rest")

    def test_a_block_as_tall_as_its_width_makes_it_gets_that_height(self):
        w, a = Wrapped(), Cell(65)
        self.shown(Table(HEADERS, ((Block(w), "ready", a),), celled=True, width=500,
                         collapsing=(2,)))
        self.spin()
        self.assertEqual(w.height(), w.sizeHint().height())
        before = w.width()
        self.assertEqual(self.count(lambda: a.ask(200)), 2)
        self.assertLess(w.width(), before)
        self.assertEqual(w.height(), w.sizeHint().height())
        self.assertEqual(self.count(lambda: None), 0)

    # -- shown and hidden ----------------------------------------------------------------
    def test_a_hidden_cell_takes_no_room(self):
        """`display: none` on what the `td` holds: the cell is empty, its paddings stay."""
        for name, wrap in (("plain", lambda w: w), ("block", Block)):
            with self.subTest(cell=name):
                a, b = Cell(90, 50), Cell(65)
                t = self.shown(Table(HEADERS, (("m0", "ready", wrap(a)), ("m1", "ready", b)),
                                     celled=True, width=500, collapsing=(2,)))
                self.spin()
                full = t.layout()
                self.assertEqual(self.count(a.hide), 1)
                empty = table.layout(HEADERS, (RowSpec(("m0", "ready", "")),
                                               RowSpec(("m1", "ready", b))),
                                     celled=True, width=500, collapsing=(2,))
                self.assertEqual(t.layout().col_w, empty.col_w)
                self.assertEqual([r.height() for r in t.layout().rows],
                                 [r.height() for r in empty.rows])
                self.assertEqual(self.count(a.show), 1)
                self.assertEqual(t.layout().col_w, full.col_w)
                self.assertEqual(t.layout().rows, full.rows)
                self.assertEqual(a.height(), 50)

    def test_a_hidden_cell_that_retains_its_size_keeps_its_room(self):
        """`visibility: hidden`."""
        for name, wrap in (("plain", lambda w: w), ("block", Block)):
            with self.subTest(cell=name):
                a = Cell(90, 50)
                policy = a.sizePolicy()
                policy.setRetainSizeWhenHidden(True)
                a.setSizePolicy(policy)
                t = self.shown(Table(HEADERS, (("m0", "ready", wrap(a)),), celled=True, width=500,
                                     collapsing=(2,)))
                self.spin()
                before = t.layout().col_w
                self.assertEqual(self.count(a.hide), 0)
                self.assertEqual(t.layout().col_w, before)
                self.assertEqual(self.count(lambda: a.ask(120, 50)), 1)
                self.assertGreater(t.layout().col_w[2], before[2])


class Scripted(QWidget):
    """A block that answers each question for its height with the next number of a script."""

    def __init__(self):
        super().__init__()
        self.answers = [0]

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class FixedHeightTest(QtCleanup):
    """A layout inside a layout: Qt sets the minimum height first, and that resizes the table (#64)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def grown(self, answers, cls=Table):
        cell = Scripted()
        t = cls(("Name", "Cell"), [], celled=True, width=None)
        t.set_rows([("a row", Block(cell))])
        t.resize(300, 10)
        self.shown(t)
        QCoreApplication.processEvents()
        before = t.minimumHeight()
        cell.answers = answers
        t.relayout()
        return t, t.minimumHeight() - before

    def assertOneHeight(self, t: Table) -> None:  # noqa: N802
        self.assertEqual(t.minimumHeight(), t.maximumHeight())
        self.assertEqual(t.height(), t.minimumHeight())

    def test_the_minimum_and_the_maximum_are_the_height_of_the_last_layout(self):
        for answers in ([100, 200], [200, 100], [100, 200, 150], [150, 100, 200]):
            with self.subTest(answers=answers):
                t, grown = self.grown(list(answers))
                self.assertOneHeight(t)
                self.assertEqual(t.height(), table.snap(t.layout().height))
                self.assertGreater(grown, 50)           # control: the cell did ask

    def test_a_cell_that_never_settles_starts_no_endless_loop(self):
        t, _ = self.grown([100 + 10 * i for i in range(400)])
        self.assertOneHeight(t)

    def test_a_subclass_that_corrects_the_height_itself_does_no_harm(self):
        class Corrects(Table):
            """The workaround of an application for the versions up to 0.15.0."""

            def setFixedHeight(self, height):  # noqa: N802
                self.asked = height
                super().setFixedHeight(height)
                if self.asked != height:
                    super().setFixedHeight(self.asked)
        t, _ = self.grown([100, 200], Corrects)
        self.assertOneHeight(t)
        self.assertEqual(t.height(), table.snap(t.layout().height))

    def test_a_layout_that_raises_does_not_keep_the_table_from_the_next_size(self):
        t, _ = self.grown([100])
        with mock.patch.object(QWidget, "setFixedHeight", side_effect=RuntimeError("stop")), \
                self.assertRaises(RuntimeError):
            t.relayout()
        t.set_rows([("a row", "text")])
        self.assertOneHeight(t)


class MinWidthTest(QtCleanup):
    """The widths that a table reports count what its layout counts (#65)."""

    ROWS = [("a name", "one long line of words that could wrap")]

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def make(self, **kw) -> Table:
        return self.shown(Table(("Name", "Text"), self.ROWS, celled=True, width=None, **kw))

    def assertFits(self, t: Table) -> None:  # noqa: N802
        """At its least width the table is as wide as its columns, and at its natural width too."""
        for hint in (t.min_layout_width(), t.natural_width(), t.minimumSizeHint().width()):
            t.resize(table.math.ceil(hint), 100)
            self.assertLessEqual(sum(t.layout().col_w), t.width())
            self.assertLessEqual(t.cell_rect(0, 1).right(), t.width())

    def test_a_collapsing_column(self):
        plain, t = self.make(), self.make(collapsing=(1,))
        self.assertFits(plain)
        self.assertFits(t)
        self.assertGreater(t.min_layout_width(), plain.min_layout_width() + 100)
        self.assertEqual(t.natural_width(), plain.natural_width())

    def test_a_column_with_a_width(self):
        t = self.make()
        plain = t.min_layout_width(), t.natural_width()
        t.set_column_width(0, 400)
        self.assertFits(t)
        self.assertGreater(t.min_layout_width(), 400)
        t.set_column_width(0, None)
        self.assertEqual((t.min_layout_width(), t.natural_width()), plain)

    def test_collapsing_that_is_set_later(self):
        t = self.make()
        before = t.min_layout_width()
        t.set_collapsing((1,))
        self.assertFits(t)
        self.assertGreater(t.min_layout_width(), before)

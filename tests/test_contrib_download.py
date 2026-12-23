# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.contrib.download (#24): the formatting, the repaint limit, the states and their
buttons, the signals, the texts, the lifetime, and the rule that the core never imports contrib.

This is not a port of a Fomantic module, so nothing here is compared against Fomantic; these
tests are its whole acceptance.
"""

from __future__ import annotations

import ast
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import shiboken6
from PySide6.QtCore import QAbstractAnimation, Qt
from PySide6.QtGui import QAccessible, QKeySequence, QTextDocument
from PySide6.QtGui import Qt as GuiQt       # QtGui's Qt namespace holds mightBeRichText
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.contrib import download
from fomantic_qt.contrib.download import (REPAINT_INTERVAL_MS, STATES, TEXTS, DownloadRow,
                                          format_progress, format_size)
from tests.qt_cleanup import QtCleanup

PACKAGE = Path(download.__file__).resolve().parents[1]
MB = 1_000_000
GB = 1_000_000_000


class FormatTest(unittest.TestCase):
    def test_the_examples_of_the_issue(self):
        self.assertEqual(format_progress(49_500_000, 109_800_000), "49.5 / 109.8 MB")
        self.assertEqual(format_progress(400_000_000, 1_600_000_000), "0.4 / 1.6 GB")
        self.assertEqual(format_size(49_500_000), "49.5 MB")

    def test_an_unknown_total_is_the_size_alone(self):
        self.assertEqual(format_progress(49_500_000, 0), "49.5 MB")
        self.assertEqual(format_progress(49_500_000, None), "49.5 MB")
        self.assertEqual(format_progress(0, None), "0 B")

    def test_the_unit_borders(self):
        cases = [(0, "0 B"), (999, "999 B"), (1000, "1.0 kB"), (1049, "1.0 kB"),
                 (1050, "1.1 kB"),                      # half rounds up
                 (999_949, "999.9 kB"),
                 (999_950, "1.0 MB"),                   # 999.95 kB is not "1000.0 kB"
                 (999_999, "1.0 MB"),
                 (1_000_000, "1.0 MB"),
                 (999_949_999, "999.9 MB"),
                 (999_950_000, "1.0 GB"),               # 999.95 MB
                 (1_600_000_000, "1.6 GB"),
                 (999_950_000_000, "1.0 TB"),
                 (5_000_000_000_000_000, "5000.0 TB")]  # the largest unit does not carry on
        for n, text in cases:
            with self.subTest(n=n):
                self.assertEqual(format_size(n), text)

    def test_the_unit_follows_the_total_not_the_done(self):
        self.assertEqual(format_progress(500, 1_600_000_000), "0.0 / 1.6 GB")
        self.assertEqual(format_progress(999_950, 1_000_000_000), "0.0 / 1.0 GB")
        self.assertEqual(format_progress(1_000_000, 999_949), "1000.0 / 999.9 kB")
        self.assertEqual(format_progress(500, 999), "500 / 999 B")
        # the total rounds up into the next unit and drags the done with it
        self.assertEqual(format_progress(999_949, 999_950), "1.0 / 1.0 MB")

    def test_a_total_smaller_than_the_done_is_written_as_it_is(self):
        self.assertEqual(format_progress(2 * MB, MB), "2.0 / 1.0 MB")

    def test_a_negative_count_is_an_error(self):
        for call in (lambda: format_size(-1), lambda: format_progress(-1, 5),
                     lambda: format_progress(5, -1)):
            with self.assertRaises(ValueError):
                call()


def _names_contrib(name: str) -> bool:
    return name == "fomantic_qt.contrib" or name.startswith("fomantic_qt.contrib.")


def _import_call_name(call: ast.Call) -> str | None:
    """`import_module` or `__import__` when the call is one of them, as a name or an attribute."""
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
    return name if name in ("import_module", "__import__") else None


def _literal_target(call: ast.Call) -> str | None:
    """The module an import call names with a string literal: absolute, or relative with a
    literal `package` (`import_module(".x", "fomantic_qt")`). None when it names nothing that
    can be read."""
    if _import_call_name(call) is None or not call.args:
        return None
    first = call.args[0]
    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
        return None
    target = first.value
    if _import_call_name(call) == "__import__" or not target.startswith("."):
        return target
    package = None
    if len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
        package = call.args[1].value
    for keyword in call.keywords:
        if keyword.arg == "package" and isinstance(keyword.value, ast.Constant):
            package = keyword.value.value
    if not isinstance(package, str):
        return None
    level = len(target) - len(target.lstrip("."))
    parts = package.split(".")
    rest = target[level:]
    return ".".join(parts[:len(parts) - level + 1] + ([rest] if rest else []))


class CoreNeverImportsContribTest(unittest.TestCase):
    """The core (every module of fomantic_qt except contrib) never imports fomantic_qt.contrib.

    The scan reads each module with ast: its imports at module level and inside functions,
    absolute and relative (``from . import contrib``, ``from .contrib import x``,
    ``from .. import contrib``), and calls of importlib.import_module and __import__ whose name
    is a string literal. A name built at run time cannot be read; the core has one such call,
    and the test below names it.
    """

    @staticmethod
    def imports_of(source: str, module: str) -> set[str]:
        """The modules a source imports, as absolute dotted names. `module` is the module the
        source belongs to: its relative imports are resolved against it."""
        found = set()
        pkg = module.rsplit(".", 1)[0]
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                found |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = pkg.split(".")[:len(pkg.split(".")) - node.level + 1]
                    base = ".".join(parts + ([node.module] if node.module else []))
                found.add(base)
                found |= {f"{base}.{a.name}" for a in node.names}
            elif isinstance(node, ast.Call):
                target = _literal_target(node)
                if target is not None:
                    found.add(target)
        return found

    def contrib_hits(self, source: str, module: str) -> set[str]:
        return {name for name in self.imports_of(source, module) if _names_contrib(name)}

    # Each planted form is written to a temporary file and must be found there (True), or it
    # is a negative control and must not be (False).
    PLANTED = (
        ("from fomantic_qt.contrib import download\n", "fomantic_qt.planted", True),
        ("from fomantic_qt import contrib\n", "fomantic_qt.planted", True),
        ("from . import contrib\n", "fomantic_qt.planted", True),
        ("from .contrib.download import DownloadRow\n", "fomantic_qt.planted", True),
        ("from .. import contrib\n", "fomantic_qt.sub.leaf", True),
        ("def load():\n    from fomantic_qt.contrib import striped_progress\n",
         "fomantic_qt.planted", True),
        ("import fomantic_qt.contrib.centered_progress\n", "fomantic_qt.planted", True),
        ("import importlib\nimportlib.import_module('fomantic_qt.contrib.download')\n",
         "fomantic_qt.planted", True),
        ("from importlib import import_module\nimport_module('.contrib', 'fomantic_qt')\n",
         "fomantic_qt.planted", True),
        ("__import__('fomantic_qt.contrib')\n", "fomantic_qt.planted", True),
        ("from fomantic_qt import progress\nfrom . import button\n", "fomantic_qt.planted", False),
        ("from fomantic_qt.contribute import helper\n", "fomantic_qt.planted", False),
        ("import importlib\nimportlib.import_module('fomantic_qt.progress')\n",
         "fomantic_qt.planted", False),
    )

    def test_the_scanner_sees_what_it_looks_for(self):      # controls, in temporary files
        with tempfile.TemporaryDirectory() as folder:
            for index, (source, module, expected) in enumerate(self.PLANTED):
                path = Path(folder) / f"planted_{index}.py"
                path.write_text(source, encoding="utf-8")
                with self.subTest(source=source):
                    hits = self.contrib_hits(path.read_text(encoding="utf-8"), module)
                    self.assertEqual(bool(hits), expected, hits)
        self.assertIn("fomantic_qt.progress",
                      self.imports_of((PACKAGE / "contrib" / "download.py").read_text(),
                                      "fomantic_qt.contrib.download"))

    def test_nothing_outside_contrib_imports_contrib(self):
        files = [p for p in PACKAGE.rglob("*.py") if "contrib" not in p.relative_to(PACKAGE).parts]
        self.assertGreater(len(files), 50)                   # the corpus is not empty
        for path in files:
            module = ".".join(("fomantic_qt", *path.relative_to(PACKAGE).with_suffix("").parts))
            with self.subTest(module=module):
                self.assertEqual(self.contrib_hits(path.read_text(), module), set())

    def test_the_core_has_one_name_built_at_run_time_and_it_is_known(self):
        """A call whose name is not a literal cannot be read. The core has one: `_table_of`
        imports `fomantic_qt.<component>` for a component that matches [a-z][a-z0-9_]* (no dot),
        so it reaches the package fomantic_qt.contrib, which imports nothing, and no contrib
        module. A new one fails here: read it and extend the known list, or use a literal."""
        known = {("fomantic_qt.config", "_table_of")}
        found = set()
        for path in PACKAGE.rglob("*.py"):
            if "contrib" in path.relative_to(PACKAGE).parts:
                continue
            module = ".".join(("fomantic_qt", *path.relative_to(PACKAGE).with_suffix("").parts))
            tree = ast.parse(path.read_text())
            owner = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for inner in ast.walk(node):
                        owner.setdefault(id(inner), node.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and _import_call_name(node) is not None:
                    first = node.args[0] if node.args else None
                    if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                        found.add((module, owner.get(id(node), "<module>")))
        self.assertEqual(found, known)

    def test_the_download_module_does_not_use_deleteLater(self):
        self.assertNotIn("deleteLater", (PACKAGE / "contrib" / "download.py").read_text())


def tooltip_document(tooltip: str) -> QTextDocument:
    """What Qt's tooltip label makes of a tooltip string it shows as rich text."""
    doc = QTextDocument()
    doc.setHtml(tooltip)
    return doc


def tooltip_text(tooltip: str) -> str:
    """The plain text a tooltip shows."""
    return tooltip_document(tooltip).toPlainText()


def tooltip_images(tooltip: str) -> list[str]:
    """The image resources the tooltip would load (an ``<img>``)."""
    found = []
    doc = tooltip_document(tooltip)        # the blocks below must not outlive it
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if fmt.isImageFormat():
                found.append(fmt.toImageFormat().name())
            it += 1
        block = block.next()
    return found


class RowCase(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def row(self, *args, **kwargs) -> DownloadRow:
        return self.track(DownloadRow(*args, **kwargs))

    def clock(self):
        """A clock the test moves by hand, in place of the monotonic one."""
        now = [0.0]
        patcher = mock.patch.object(download, "_monotonic", lambda: now[0])
        patcher.start()
        self.addCleanup(patcher.stop)
        return now


class RepaintLimitTest(RowCase):
    def test_the_first_value_is_shown_at_once(self):
        now = self.clock()
        row = self.row()
        row.set_bytes(1000, 100 * MB)
        self.assertEqual(row.text(), "Downloaded 0.0 / 100.0 MB")
        row.set_bytes(5 * MB, 100 * MB)         # 0 ms later: held back
        self.assertEqual(row.text(), "Downloaded 0.0 / 100.0 MB")
        now[0] = 0.1
        row.set_bytes(6 * MB, 100 * MB)         # the interval has passed: shown at once
        self.assertEqual(row.text(), "Downloaded 6.0 / 100.0 MB")

    def test_ten_thousand_calls_in_a_second_change_the_text_at_most_eleven_times(self):
        now = self.clock()
        row = self.row()
        total = 10_000 * 1000
        seen = [row.text()]
        for i in range(10_000):
            now[0] = i * 0.0001
            row.set_bytes((i + 1) * 1000, total)
            if row.text() != seen[-1]:
                seen.append(row.text())
        self.assertTrue(row._timer.isActive())                # the last value is waiting ...
        self.assertNotEqual(row.text(), "Downloaded 10.0 / 10.0 MB")
        QTest.qWait(REPAINT_INTERVAL_MS + 100)                # ... and the timer shows it
        if row.text() != seen[-1]:
            seen.append(row.text())
        changes = len(seen) - 1                               # the "Waiting" text is not one
        self.assertLessEqual(changes, 11)
        self.assertGreaterEqual(changes, 5)                   # and it did not just stop
        self.assertEqual(row.text(), "Downloaded 10.0 / 10.0 MB")   # the last value, shown
        self.assertEqual(row._progress.percent(), 100.0)
        self.assertFalse(row._timer.isActive())

    def test_the_bar_follows_the_same_limit(self):
        now = self.clock()
        row = self.row()
        row.set_bytes(10 * MB, 100 * MB)
        self.assertEqual(row._progress.percent(), 10.0)
        row.set_bytes(60 * MB, 100 * MB)
        self.assertEqual(row._progress.percent(), 10.0)       # held back
        self.assertEqual(row.percent, 60.0)                   # the property is the latest value
        now[0] = 0.2
        row.set_bytes(70 * MB, 100 * MB)
        self.assertEqual(row._progress.percent(), 70.0)

    def test_the_accessible_text_follows_the_same_limit(self):
        now = self.clock()
        row = self.row()
        row.set_bytes(10 * MB, 100 * MB)
        row.set_bytes(60 * MB, 100 * MB)
        self.assertEqual(row.accessibleName(), "Downloaded 10.0 / 100.0 MB")
        now[0] = 0.2
        row.set_bytes(70 * MB, 100 * MB)
        self.assertEqual(row.accessibleName(), "Downloaded 70.0 / 100.0 MB")

    def test_the_last_value_is_never_lost(self):
        self.clock()
        row = self.row()
        row.set_bytes(10 * MB, 100 * MB)
        row.set_bytes(99 * MB, 100 * MB)                      # held back, and nothing follows
        self.assertTrue(row._timer.isActive())
        QTest.qWait(REPAINT_INTERVAL_MS + 100)
        self.assertEqual(row.text(), "Downloaded 99.0 / 100.0 MB")

    def test_a_change_of_state_shows_at_once_and_drops_the_waiting_value(self):
        self.clock()
        row = self.row()
        row.set_bytes(10 * MB, 100 * MB)
        row.set_bytes(60 * MB, 100 * MB)
        row.set_checking()
        self.assertFalse(row._timer.isActive())
        self.assertEqual(row.text(), "Checking")
        self.assertEqual(row._progress.percent(), 100.0)
        QTest.qWait(REPAINT_INTERVAL_MS + 100)
        self.assertEqual(row.text(), "Checking")               # the dropped value did not return

    def test_the_timer_waits_only_while_a_value_waits(self):
        now = self.clock()
        row = self.row()
        self.assertFalse(row._timer.isActive())               # new
        self.assertTrue(row._timer.isSingleShot())
        row.set_waiting()
        self.assertFalse(row._timer.isActive())
        row.set_bytes(MB, 100 * MB)
        self.assertFalse(row._timer.isActive())               # the first value was shown
        row.set_bytes(2 * MB, 100 * MB)
        self.assertTrue(row._timer.isActive())
        row.set_bytes(3 * MB, 100 * MB)
        self.assertLessEqual(row._timer.interval(), REPAINT_INTERVAL_MS)
        QTest.qWait(REPAINT_INTERVAL_MS + 100)
        self.assertFalse(row._timer.isActive())               # shown, so idle again
        now[0] = 5.0
        row.set_bytes(3 * MB, 100 * MB)                       # the value on screen: no timer
        self.assertFalse(row._timer.isActive())
        for finish in (row.set_done, row.set_checking, row.set_waiting):
            row.set_bytes(4 * MB, 100 * MB)
            finish()
            self.assertFalse(row._timer.isActive())
        row.set_failed("x")
        self.assertFalse(row._timer.isActive())
        row.set_cancelled()
        self.assertFalse(row._timer.isActive())

    def test_a_value_equal_to_the_one_on_screen_cancels_the_wait(self):
        self.clock()
        row = self.row()
        row.set_bytes(10 * MB, 100 * MB)
        row.set_bytes(20 * MB, 100 * MB)
        self.assertTrue(row._timer.isActive())
        row.set_bytes(10 * MB, 100 * MB)
        self.assertFalse(row._timer.isActive())


class TextWidthTest(RowCase):
    @staticmethod
    def hints(row):
        """The row's size hints once its layout has been told (the layout request is posted)."""
        QApplication.processEvents()
        return row.sizeHint().width(), row.minimumSizeHint().width()

    def test_the_size_does_not_change_while_the_digits_do(self):
        now = self.clock()
        row = self.shown(DownloadRow())
        total = 109_800_000
        row.set_bytes(1, total)
        first = self.hints(row)
        steps = [999, 1000, 999_949, 1_111_111, 8_888_888, 49_500_000, 77_777_777, 100_000_000,
                 109_800_000]
        for i, done in enumerate(steps, 1):
            now[0] = i            # a second apart: every value is shown at once
            row.set_bytes(done, total)
            self.assertEqual(self.hints(row), first, row.text())
        self.assertEqual(row.text(), "Downloaded 109.8 / 109.8 MB")

    def test_the_line_is_as_wide_as_the_widest_text(self):
        row = self.shown(DownloadRow())
        self.clock()
        row.set_bytes(1, 109_800_000)
        line = row._line
        digit = line.widest_digit()
        self.assertEqual(digit, max("0123456789", key=lambda d: line.width_of(d * 4)))
        widest = line.width_of(f"Downloaded {digit * 3}.{digit} / {digit * 3}.{digit} MB")
        self.assertEqual(line.sizeHint().width(), widest)
        for d in "0123456789":
            self.assertLessEqual(line.width_of(f"Downloaded {d * 3}.{d} / {d * 3}.{d} MB"), widest)

    def test_a_new_total_makes_the_width_again_and_a_new_download_forgets_it(self):
        now = self.clock()
        row = self.shown(DownloadRow())
        row.set_bytes(1, 109_800_000)
        wide = self.hints(row)[0]
        now[0] = 1.0
        row.set_bytes(1, 1_800_000)
        self.assertLess(self.hints(row)[0], wide)
        row.set_waiting()
        self.assertEqual(row._line.sizeHint().width(), row._line.width_of("Waiting"))

    def test_the_compact_text_keeps_the_width_of_100_percent(self):
        now = self.clock()
        row = self.shown(DownloadRow(compact=True))
        row.set_bytes(0, 100)
        first = self.hints(row)
        for i, done in enumerate((1, 5, 10, 50, 99, 100), 1):
            now[0] = i
            row.set_bytes(done, 100)
            self.assertEqual(self.hints(row), first, row.text())
        self.assertEqual(row.text(), "100%")


class StatesTest(RowCase):
    def buttons(self, row):
        return [b.text() for b in (row.cancel_button, row.retry_button)
                if row._buttons.currentWidget() is b]

    def test_a_new_row_waits(self):
        row = self.row()
        self.assertEqual(row.state, "waiting")
        self.assertEqual(row.percent, 0.0)
        self.assertEqual(row.text(), "Waiting")
        self.assertEqual(self.buttons(row), ["Cancel"])

    def test_every_state_and_its_button(self):
        self.clock()
        row = self.row()
        seen = {}
        row.set_waiting()
        seen["waiting"] = (row.text(), self.buttons(row))
        row.set_bytes(49_500_000, 109_800_000)
        seen["running"] = (row.text(), self.buttons(row))
        row.set_checking()
        seen["checking"] = (row.text(), self.buttons(row))
        row.set_done()
        seen["done"] = (row.text(), self.buttons(row))
        row.set_failed("disk full")
        seen["failed"] = (row.text(), self.buttons(row))
        row.set_cancelled()
        seen["cancelled"] = (row.text(), self.buttons(row))
        self.assertEqual(seen, {
            "waiting": ("Waiting", ["Cancel"]),
            "running": ("Downloaded 49.5 / 109.8 MB", ["Cancel"]),
            "checking": ("Checking", []),
            "done": ("Done", []),
            "failed": ("disk full", ["Retry"]),
            "cancelled": ("Cancelled", []),
        })
        self.assertEqual(set(seen), set(STATES))

    def test_the_state_property_follows(self):
        self.clock()
        row = self.row()
        for call, state in ((lambda: row.set_bytes(1, 10), "running"),
                            (row.set_checking, "checking"), (row.set_done, "done"),
                            (lambda: row.set_failed("x"), "failed"),
                            (row.set_cancelled, "cancelled"), (row.set_waiting, "waiting")):
            call()
            self.assertEqual(row.state, state)

    def test_percent(self):
        self.clock()
        row = self.row()
        row.set_bytes(25 * MB, 100 * MB)
        self.assertEqual(row.percent, 25.0)
        row.set_bytes(200 * MB, 100 * MB)                    # more than the total: 100
        self.assertEqual(row.percent, 100.0)
        row.set_bytes(5, 0)                                  # unknown total: no percentage
        self.assertEqual(row.percent, 0.0)
        row.set_done()
        self.assertEqual(row.percent, 100.0)

    def test_an_unknown_total_shows_the_size_alone_and_no_percentage(self):
        self.clock()
        row = self.row()
        row.set_bytes(49_500_000, 0)
        self.assertEqual(row.text(), "Downloaded 49.5 MB")
        self.assertFalse(row._progress.show_percent)
        row.set_bytes(49_500_000, None)
        self.assertEqual(row.text(), "Downloaded 49.5 MB")

    def test_the_bar_colours(self):
        self.clock()
        row = self.row()
        row.set_bytes(MB, 10 * MB)
        self.assertEqual(row._progress.state(), "default")
        row.set_done()
        self.assertEqual(row._progress.state(), "success")
        row.set_failed("x")
        self.assertEqual(row._progress.state(), "error")
        row.set_waiting()
        self.assertEqual(row._progress.state(), "default")

    def test_the_colour_goes_to_the_bar_and_done_and_failed_still_win(self):
        from fomantic_qt._css import css_colour
        self.clock()
        for compact in (False, True):
            plain = self.row(compact=compact)
            self.assertIsNone(plain._progress.color())           # the default: Fomantic's grey
            row = self.row(color="primary", compact=compact)
            row.set_bytes(MB, 10 * MB)
            self.assertEqual(row._progress.color(), "primary")
            self.assertEqual(css_colour(row._progress.style_now().bar.background),
                             "rgba(33, 133, 208, 1)")
            row.set_done()
            self.assertEqual(css_colour(row._progress.style_now().bar.background),
                             "rgba(33, 186, 69, 1)")
            row.set_waiting()
            row.set_bytes(MB, 10 * MB)
            row.set_failed("x")
            self.assertEqual(css_colour(row._progress.style_now().bar.background),
                             "rgba(219, 40, 40, 1)")
            row.set_waiting()
            self.assertEqual(row._progress.color(), "primary")   # a new download keeps it
        with self.assertRaises(ValueError):
            DownloadRow(color="mauve")

    def test_a_failure_shows_its_reason_red_and_in_a_tooltip(self):
        row = self.row()
        row.set_failed("the checksum does not match")
        self.assertEqual(row.text(), "the checksum does not match")
        self.assertEqual(row._line.variant["state"], "error")
        self.assertEqual(tooltip_text(row.toolTip()), "the checksum does not match")
        row.set_failed()
        self.assertEqual(row.text(), "Failed")
        self.assertEqual(row.toolTip(), "")                 # empty stays empty: no tooltip
        row.set_waiting()
        self.assertIsNone(row._line.variant["state"])
        self.assertEqual(row.toolTip(), "")

    def test_a_late_value_does_not_revive_a_finished_row(self):
        self.clock()
        row = self.row()
        row.set_bytes(MB, 10 * MB)
        for finish, state in ((row.set_cancelled, "cancelled"), (row.set_done, "done"),
                              (row.set_checking, "checking"), (lambda: row.set_failed("x"), "failed")):
            finish()
            row.set_bytes(9 * MB, 10 * MB)
            self.assertEqual(row.state, state)
            self.assertFalse(row._timer.isActive())
        row.set_waiting()                                    # a new download starts
        row.set_bytes(MB, 10 * MB)
        self.assertEqual(row.state, "running")

    def test_a_bad_count_is_an_error(self):
        row = self.row()
        with self.assertRaises(ValueError):
            row.set_bytes(-1, 10)
        with self.assertRaises(ValueError):
            row.set_bytes(1, -10)


class LinePlacementTest(RowCase):
    """The text of the normal form is centred under the bar (Fomantic's `.ui.progress > .label`
    has `text-align: center`); the compact form keeps its text beside the bar."""

    # The ink of a text is not its advance box: the left bearing of one end and the right bearing
    # of the other differ by up to 2 px in the bold face, so the ink centre is within 2 px.
    TOLERANCE = 2.0

    @staticmethod
    def ink_centre(widget) -> float:
        """The x centre of the painted pixels of ``widget`` (they differ from the background)."""
        image = widget.grab().toImage()
        background = image.pixel(0, 0)
        columns = [x for x in range(image.width())
                   if any(image.pixel(x, y) != background for y in range(image.height()))]
        assert columns, "the widget painted nothing"
        return (columns[0] + columns[-1] + 1) / 2.0

    def centre_gap(self, row) -> float:
        line, bar = row._line, row._progress
        return (line.x() + self.ink_centre(line)) - (bar.x() + bar.width() / 2.0)

    def test_the_line_is_centred_under_the_bar_in_every_state(self):
        now = self.clock()
        row = self.shown(DownloadRow(percent_position="end"))
        row.resize(420, row.sizeHint().height())
        QTest.qWait(0)
        steps = [("waiting", lambda: row.set_waiting()),
                 ("running", lambda: row.set_bytes(49_500_000, 109_800_000)),
                 ("checking", lambda: row.set_checking()),
                 ("done", lambda: row.set_done()),
                 ("failed", lambda: row.set_failed("No space left"))]
        for state, act in steps:
            with self.subTest(state=state):
                now[0] += 1.0
                act()
                QTest.qWait(0)
                self.assertEqual(row.state, state)
                self.assertLessEqual(abs(self.centre_gap(row)), self.TOLERANCE, row.text())

    def test_it_is_centred_with_the_centred_percentage_too(self):
        self.clock()
        row = self.shown(DownloadRow(percent_position="center"))
        row.resize(420, row.sizeHint().height())
        row.set_bytes(49_500_000, 109_800_000)
        QTest.qWait(0)
        self.assertLessEqual(abs(self.centre_gap(row)), self.TOLERANCE)

    def test_the_instrument_sees_a_left_aligned_line(self):             # control
        self.clock()
        row = self.shown(DownloadRow())
        row.resize(420, row.sizeHint().height())
        row.set_bytes(49_500_000, 109_800_000)
        QTest.qWait(0)
        row._line._centered = False
        self.assertGreater(abs(self.centre_gap(row)), 20.0)

    def test_a_text_wider_than_the_line_starts_at_the_left_edge(self):
        row = self.shown(DownloadRow())
        row.resize(120, row.sizeHint().height())
        row.set_failed("A reason that is much too long to fit in this narrow row")
        QTest.qWait(0)
        line = row._line
        self.assertGreater(line.layout_now().width, line.width())
        image = line.grab().toImage()
        background = image.pixel(0, 0)
        first = next(x for x in range(image.width())
                     if any(image.pixel(x, y) != background for y in range(image.height())))
        self.assertLessEqual(first, 2)

    def test_the_compact_line_stays_beside_the_bar(self):
        row = self.shown(DownloadRow(compact=True))
        row.resize(260, row.sizeHint().height())
        QTest.qWait(0)
        self.assertGreaterEqual(row._line.x(), row._progress.x() + row._progress.width())
        self.assertFalse(row._line._centered)


class LineWeightTest(RowCase):
    """The text line of the normal form is the progress label: bold as Fomantic's, or what the
    application sets in the variable ``progress.labelFontWeight``."""

    def test_the_default_line_is_bold_and_the_compact_one_is_regular(self):
        self.assertEqual(self.row()._line.style_now().font_weight, 700)
        self.assertEqual(self.row(compact=True)._line.style_now().font_weight, 400)

    def test_the_bold_line_is_what_is_painted_and_measured(self):
        row = self.row()
        self.clock()
        row.set_bytes(49_500_000, 109_800_000)
        line = row._line
        bold = line.width_of(line.text())
        plain = download._Line(row)
        plain._text = line.text()
        self.assertNotEqual(bold, plain.width_of(plain.text()))   # the weight reaches the metrics
        self.assertEqual(line.sizeHint().width(), max(bold, line._reserved))

    def test_the_variable_sets_the_line_and_the_centred_percentage(self):
        from tests.test_configure import _run
        res = _run("""
            import fomantic_qt
            fomantic_qt.configure(variables={"progress.labelFontWeight": "normal",
                                             "progress.progressFontWeight": "normal"})
            from fomantic_qt.contrib.download import DownloadRow
            row = DownloadRow(percent_position="center")
            compact = DownloadRow(compact=True)
            row.set_bytes(49_500_000, 109_800_000)
            print(json.dumps({"line": row._line.style_now().font_weight,
                              "compact": compact._line.style_now().font_weight,
                              "percent": row._progress.style_now().percent_weight}))
        """)
        self.assertEqual(res, {"line": 400, "compact": 400, "percent": 400})

    def test_the_centred_percentage_is_bold_by_default(self):
        row = self.row(percent_position="center")
        self.assertEqual(row._progress.style_now().percent_weight, 700)


class CancelButtonTest(RowCase):
    def test_the_cancel_button_is_the_grey_default_button(self):
        row = self.row()
        self.assertEqual(row.cancel_button.variant, "default")
        self.assertEqual(row.retry_button.variant, "primary")

    def test_a_basic_cancel_button_is_an_option(self):
        self.assertEqual(self.row(cancel_variant="basic").cancel_button.variant, "basic")

    def test_an_unknown_variant_is_an_error(self):
        with self.assertRaises(ValueError):
            DownloadRow(cancel_variant="huge")

    def test_the_grey_button_paints_the_buttons_grey(self):
        """Control: the variant reaches the paint (a basic button is white inside)."""
        grey = self.shown(DownloadRow())
        basic = self.shown(DownloadRow(cancel_variant="basic"))
        pixels = []
        for row in (grey, basic):
            image = row.cancel_button.grab().toImage()
            pixels.append(image.pixelColor(image.width() // 2, 3).name())
        self.assertEqual(pixels[0], "#e0e1e2")
        self.assertNotEqual(pixels[0], pixels[1])


class SignalTest(RowCase):
    def test_cancel_is_asked_while_waiting_and_running(self):
        self.clock()
        row = self.row()
        got = []
        row.cancelRequested.connect(lambda: got.append("cancel"))
        row.retryRequested.connect(lambda: got.append("retry"))
        row.cancel_button.click()
        row.set_bytes(MB, 10 * MB)
        row.cancel_button.click()
        self.assertEqual(got, ["cancel", "cancel"])
        self.assertEqual(row.state, "running")               # the row only asks

    def test_retry_is_asked_after_a_failure(self):
        row = self.row()
        got = []
        row.cancelRequested.connect(lambda: got.append("cancel"))
        row.retryRequested.connect(lambda: got.append("retry"))
        row.set_failed("no network")
        row.retry_button.click()
        self.assertEqual(got, ["retry"])
        self.assertEqual(row.state, "failed")

    def test_a_button_is_clicked_with_the_pointer(self):
        row = self.shown(DownloadRow())
        row.resize(360, row.sizeHint().height())
        got = []
        row.cancelRequested.connect(lambda: got.append("cancel"))
        row.retryRequested.connect(lambda: got.append("retry"))
        QTest.mouseClick(row.cancel_button, Qt.MouseButton.LeftButton)
        self.assertEqual(got, ["cancel"])
        row.set_failed("x")
        QTest.mouseClick(row.retry_button, Qt.MouseButton.LeftButton)
        self.assertEqual(got, ["cancel", "retry"])

    def test_only_the_button_of_the_state_is_visible(self):
        row = self.shown(DownloadRow())
        row.resize(360, row.sizeHint().height())
        QTest.qWait(0)
        self.assertTrue(row.cancel_button.isVisible())
        self.assertFalse(row.retry_button.isVisible())
        row.set_failed("x")
        self.assertFalse(row.cancel_button.isVisible())
        self.assertTrue(row.retry_button.isVisible())
        row.set_done()
        self.assertFalse(row.cancel_button.isVisible())
        self.assertFalse(row.retry_button.isVisible())

    def test_the_bar_keeps_its_width_when_the_button_goes(self):
        row = self.shown(DownloadRow())
        row.resize(360, row.sizeHint().height())
        QTest.qWait(0)
        before = row._progress.width()
        row.set_done()
        self.assertEqual(row._progress.width(), before)


class CompactTest(RowCase):
    def test_it_has_no_button(self):
        row = self.shown(DownloadRow(compact=True))
        row.resize(260, row.sizeHint().height())
        self.assertFalse(row.cancel_button.isVisible())
        self.assertFalse(row.retry_button.isVisible())
        self.assertIsNone(row._buttons)

    def test_it_is_one_line_with_a_thin_bar(self):
        row = self.row(compact=True)
        self.assertEqual(row._progress.size_name, "tiny")
        self.assertFalse(row._progress.show_percent)
        self.assertLess(row.sizeHint().height(), self.row().sizeHint().height())
        self.assertLessEqual(row.sizeHint().height(), 20)

    def test_its_text_is_the_percentage_and_the_tooltip_the_download(self):
        self.clock()
        row = self.row(compact=True)
        row.set_bytes(45 * MB, 100 * MB)
        self.assertEqual(row.text(), "45%")
        self.assertEqual(tooltip_text(row.toolTip()), "Downloaded 45.0 / 100.0 MB")
        row.set_failed("disk full")
        self.assertEqual(row.text(), "Failed")
        self.assertEqual(tooltip_text(row.toolTip()), "disk full")
        row.set_done()
        self.assertEqual(row.text(), "Done")

    def test_an_unknown_total_shows_the_size(self):
        self.clock()
        row = self.row(compact=True)
        row.set_bytes(49_500_000, 0)
        self.assertEqual(row.text(), "49.5 MB")


class TextsTest(RowCase):
    def test_english_is_the_default(self):
        row = self.row()
        self.assertEqual(row.cancel_button.text(), "Cancel")
        self.assertEqual(row.retry_button.text(), "Retry")

    def test_zh_tw(self):
        self.clock()
        row = self.row(locale="zh-TW")
        self.assertEqual(row.cancel_button.text(), "取消")
        self.assertEqual(row.retry_button.text(), "重試")
        got = {}
        row.set_bytes(49_500_000, 109_800_000)
        got["running"] = row.text()
        row.set_checking()
        got["checking"] = row.text()
        row.set_done()
        got["done"] = row.text()
        row.set_cancelled()
        got["cancelled"] = row.text()
        self.assertEqual(got, {"running": "已下載 49.5 / 109.8 MB", "checking": "正在檢查",
                               "done": "已完成", "cancelled": "已取消"})

    def test_the_locale_is_spelled_leniently(self):
        for name in ("zh-TW", "zh_TW", "zh-tw"):
            self.assertEqual(self.row(locale=name).cancel_button.text(), "取消")

    def test_a_given_text_wins(self):
        row = self.row({"cancel": "Stop", "done": "Finished"}, locale="zh-TW")
        self.assertEqual(row.cancel_button.text(), "Stop")
        self.assertEqual(row.retry_button.text(), "重試")
        row.set_done()
        self.assertEqual(row.text(), "Finished")

    def test_every_locale_has_every_key(self):
        for name, texts in TEXTS.items():
            self.assertEqual(set(texts), set(TEXTS["en"]), name)

    def test_an_unknown_key_or_locale_is_an_error(self):
        with self.assertRaises(ValueError):
            DownloadRow({"cancle": "x"})
        with self.assertRaises(ValueError):
            DownloadRow(locale="fr")
        with self.assertRaises(TypeError):
            DownloadRow({"cancel": 5})


class AnimationTest(RowCase):
    def sheen(self, row):
        return row._progress.sheen_animation().state()

    def test_the_bar_animates_while_it_downloads_and_is_shown(self):
        self.clock()
        row = self.shown(DownloadRow())
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)      # waiting
        row.set_bytes(MB, 10 * MB)
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)
        row.set_checking()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)

    def test_nothing_animates_after_the_end(self):
        self.clock()
        row = self.shown(DownloadRow())
        for finish in (row.set_done, lambda: row.set_failed("x"), row.set_cancelled):
            row.set_waiting()
            row.set_bytes(MB, 10 * MB)
            self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)
            finish()
            self.assertEqual(self.sheen(row), QAbstractAnimation.State.Stopped)
        self.assertEqual(row._timer.isActive(), False)

    def test_nothing_animates_while_hidden(self):
        self.clock()
        row = self.row()                                      # never shown
        row.set_bytes(MB, 10 * MB)
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Stopped)
        row.show()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)
        row.hide()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Stopped)
        row.set_bytes(2 * MB, 10 * MB)
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Stopped)
        row.show()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)

    def test_a_hidden_parent_stops_it_too(self):
        self.clock()
        parent = self.shown(QWidget())
        row = DownloadRow(parent=parent)
        row.set_bytes(MB, 10 * MB)
        row.show()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Running)
        parent.hide()
        self.assertEqual(self.sheen(row), QAbstractAnimation.State.Stopped)


class AccessibleTest(RowCase):
    def test_name_and_description_through_qaccessible(self):
        self.clock()
        row = self.shown(DownloadRow())
        row.set_bytes(45 * MB, 100 * MB)
        iface = QAccessible.queryAccessibleInterface(row)
        self.assertIsNotNone(iface)
        self.assertEqual(iface.text(QAccessible.Text.Name), "Downloaded 45.0 / 100.0 MB")
        self.assertEqual(iface.text(QAccessible.Text.Description), "45%")
        row.set_failed("disk full")
        self.assertEqual(iface.text(QAccessible.Text.Name), "disk full")
        row.set_done()
        self.assertEqual(iface.text(QAccessible.Text.Name), "Done")
        self.assertEqual(iface.text(QAccessible.Text.Description), "100%")


EVIL = '<img src="file:///x"><b>a</b> & b'


class LiteralTextTest(RowCase):
    """A failure's reason may come from a server or a file name: it is shown as it is."""

    def test_the_instrument_sees_what_it_looks_for(self):       # controls
        self.assertTrue(GuiQt.mightBeRichText(EVIL))            # raw, Qt would render it as HTML
        self.assertEqual(tooltip_images(EVIL), ["file:///x"])   # and load the image
        self.assertNotEqual(tooltip_text(EVIL), EVIL)           # and swallow the tags
        self.assertEqual(tooltip_images("<p>plain</p>"), [])

    def check_tooltip(self, row):
        tip = row.toolTip()
        self.assertEqual(tooltip_text(tip), EVIL)
        self.assertEqual(tooltip_images(tip), [])
        self.assertTrue(GuiQt.mightBeRichText(tip))              # explicit rich text, escaped

    def test_the_normal_form_tooltip_is_literal(self):
        row = self.row()
        row.set_failed(EVIL)
        self.check_tooltip(row)

    def test_the_compact_form_tooltip_is_literal(self):
        row = self.row(compact=True)
        row.set_failed(EVIL)
        self.check_tooltip(row)

    def test_every_other_tooltip_is_literal_too(self):
        # the compact tooltip also carries the application's own texts
        for key, call in (("done", lambda r: r.set_done()), ("waiting", lambda r: r.set_waiting()),
                          ("checking", lambda r: r.set_checking()),
                          ("cancelled", lambda r: r.set_cancelled())):
            row = self.row({key: EVIL}, compact=True)
            call(row)
            self.check_tooltip(row)
        row = self.row({"downloaded": EVIL}, compact=True)
        self.clock()
        row.set_bytes(MB, 10 * MB)
        self.assertEqual(tooltip_text(row.toolTip()), f"{EVIL} 0.1 / 10.0 MB".replace("0.1", "1.0"))
        self.assertEqual(tooltip_images(row.toolTip()), [])

    def test_a_multi_line_reason_keeps_its_lines_and_spaces(self):
        row = self.row()
        reason = "line one\n  indented & <two>"
        row.set_failed(reason)
        self.assertEqual(tooltip_text(row.toolTip()), reason)

    def test_the_line_and_the_accessible_text_are_literal(self):
        for compact in (False, True):
            row = self.shown(DownloadRow(compact=compact))
            row.set_failed(EVIL)
            if compact:
                self.assertEqual(row.text(), "Failed")
            else:
                self.assertEqual(row.text(), EVIL)
                self.assertEqual(row._line.sizeHint().width(), max(row._line.width_of(EVIL),
                                                                   row._line._reserved))
                self.assertEqual(row._line.variant["state"], "error")
            self.assertEqual(row.accessibleName(), EVIL)
            iface = QAccessible.queryAccessibleInterface(row)
            self.assertEqual(iface.text(QAccessible.Text.Name), EVIL)

    def test_the_reason_never_reaches_a_button(self):
        row = self.row()
        row.set_failed("Stop &go <b>x</b>")
        self.assertEqual((row.cancel_button.text(), row.retry_button.text()), ("Cancel", "Retry"))
        # the default button texts carry no mnemonic for Qt to register
        for text in TEXTS.values():
            for key in ("cancel", "retry"):
                self.assertEqual(QKeySequence.mnemonic(text[key]).toString(), "")


class LifetimeTest(RowCase):
    def test_every_child_has_a_parent(self):
        row = self.row()
        children = row.findChildren(QWidget)
        self.assertGreaterEqual(len(children), 5)
        self.assertTrue(all(c.parent() is not None for c in children))
        self.assertIsNone(row.parent())                       # the caller's to place

    def test_deleting_the_row_while_its_timer_waits_is_safe(self):
        self.clock()
        problems = []
        row = DownloadRow()
        row.set_bytes(MB, 10 * MB)
        row.set_bytes(2 * MB, 10 * MB)
        timer = row._timer
        self.assertTrue(timer.isActive())
        old_hook = sys.excepthook
        sys.excepthook = lambda *a: problems.append(a)
        try:
            shiboken6.delete(row)
            self.assertFalse(shiboken6.isValid(timer))        # the timer went with the row
            QTest.qWait(REPAINT_INTERVAL_MS + 100)
        finally:
            sys.excepthook = old_hook
        self.assertEqual(problems, [])

    def test_a_row_deleted_later_with_the_loop_running_is_safe(self):
        self.clock()
        problems = []
        parent = QWidget()
        row = DownloadRow(parent=parent)
        row.set_bytes(MB, 10 * MB)
        row.set_bytes(2 * MB, 10 * MB)
        old_hook = sys.excepthook
        sys.excepthook = lambda *a: problems.append(a)
        try:
            parent.deleteLater()
            QTest.qWait(REPAINT_INTERVAL_MS + 100)
        finally:
            sys.excepthook = old_hook
        self.assertFalse(shiboken6.isValid(row))
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A ``Message(width=None)`` at its own size hint has the lines it has with all the room in the
world (issue #28): the hint is a whole number, and one that is a fraction of a px less than the
text needs must not wrap it."""

from __future__ import annotations

import itertools
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget

from fomantic_qt import config, message

ROOT = Path(__file__).resolve().parents[1]
SCALES = (1.0, 1.25, 1.5)
WORDS = ("Saved", "the", "file", "to", "a", "very", "distant", "server,", "Wafer", "iilli", "檔案",
         "已經儲存。", "100%", "mm")
WIDE = 100000


def texts():
    """Many texts of one to eight words, of different widths."""
    for n in range(1, 9):
        for start in range(n % 2, len(WORDS), 2):
            yield " ".join(itertools.islice(itertools.cycle(WORDS), start, start + n))


def messages(size: str):
    """Each kind of content whose width a size hint rounds."""
    for k, text in enumerate(texts()):
        yield message.Message(text=text, size=size, width=None)
        if k % 4 == 0:
            yield message.Message(header=text, text="ok", size=size, width=None)
            yield message.Message(items=(text, "ok"), size=size, width=None)
            yield message.Message(text=text, icon="inbox", closable=True, size=size, width=None)
            yield message.Message(text=text, compact=True, size=size, width=None)
            # a text that a label draws, which measures it in its own way
            yield message.Message(text=text, selectable=True, size=size, width=None)
            yield message.Message(text=text.replace("file", "<b>file</b>"), text_format="rich",
                                  icon="inbox", size=size, width=None)


def line_count(m) -> int:
    return sum(len(b.lines) for b in m.layout().blocks)


def wrapped_at_the_hint() -> tuple[list, int, int]:
    """(the messages that have more lines, or more height, at their hint than with no limit; how
    many hints rounded the width down; how many messages there were)."""
    bad, down, n = [], 0, 0
    for size in message.SIZES:
        for m in messages(size):
            hint = m.sizeHint()
            n, down = n + 1, down + (hint.width() < m.natural_width())
            m.resize(WIDE, hint.height())
            m.relayout()                # (a widget that is not shown gets no resizeEvent)
            free = line_count(m)
            m.resize(hint)
            m.relayout()
            if (line_count(m),m.heightForWidth(hint.width())) != (free, m.heightForWidth(WIDE)):
                bad.append((size, m.text() or m.header() or m.items(), hint.width(),
                            m.natural_width()))
            m.deleteLater()
    return bad, down, n


class HintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_no_message_wraps_at_its_own_hint(self):
        for scale in SCALES:
            with self.subTest(scale=scale), mock.patch.object(config, "_em_px", 14.0 * scale):
                bad, down, n = wrapped_at_the_hint()
                self.assertEqual(bad, [])
                self.assertGreater(n, 1000)
                self.assertGreater(down, 50)        # (the case is in the corpus)

    def test_nor_on_a_scaled_screen(self):
        code = ("from harness import qt_driver; app = qt_driver.app()\n"
                "from tests.test_message_hint import wrapped_at_the_hint\n"
                "bad, down, n = wrapped_at_the_hint()\n"
                "print(app.primaryScreen().devicePixelRatio(), len(bad), n > 1000, bad[:3])")
        for scale in SCALES[1:]:
            with self.subTest(scale=scale):
                out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                                     text=True, timeout=300,
                                     env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                                          "QT_SCALE_FACTOR": str(scale)})
                self.assertEqual(out.stdout.split("\n")[0], f"{scale} 0 True []", out.stderr)

    def test_the_width_a_label_needs_is_measured_once_for_a_text(self):
        with mock.patch.object(message, "_one_line_width", return_value=700.0) as measure:
            m = message.Message(text="A text <b>of its own</b>", text_format="rich", width=None)
            self.assertEqual(m.sizeHint().width(), 700 + 42)
            for _ in range(3):
                m._invalidate()
                m.sizeHint(), m.heightForWidth(300), m.minimumSizeHint()
            self.assertEqual(measure.call_count, 1)
            m.set_text("Another <b>text</b>")
            m.sizeHint()
            self.assertEqual(measure.call_count, 2)
        message._label_widths.clear_all()           # (700 px is not the truth)

    def one_that_rounds_down(self):
        for text in texts():
            m = message.Message(text=text, size="mini", width=None)
            if 0.0< m.natural_width() - m.sizeHint().width() < 0.5 and " " in text:
                return m
            m.deleteLater()
        raise AssertionError("no text rounds down")

    def test_in_a_layout_and_one_px_less(self):
        with mock.patch.object(config, "_em_px", 17.5):
            m = self.one_that_rounds_down()
            host = QWidget()
            self.addCleanup(host.deleteLater)
            lay = QHBoxLayout(host)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(m)
            host.resize(m.sizeHint())
            host.show()
            QApplication.processEvents()
            self.assertEqual(m.size(), m.sizeHint())
            self.assertEqual(line_count(m), 1)
            # a width that is really too small still wraps
            narrow = m.sizeHint().width() - 1
            self.assertGreater(m.heightForWidth(narrow), m.sizeHint().height())
            host.resize(narrow, m.heightForWidth(narrow))
            QApplication.processEvents()
            self.assertEqual(line_count(m), 2)


if __name__ == "__main__":
    unittest.main()

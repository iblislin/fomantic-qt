# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What a question about the size costs (#62), as tests/test_button_cost.py has it for `Button`: the
same question again parses no colour, resolves no style and measures no text, and the remembered
answer is never a stale one."""

from __future__ import annotations

import contextlib
import importlib
import unittest
from collections import Counter
from unittest import mock

from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtWidgets import QWidget

from fomantic_qt import _box, config
from fomantic_qt.checkbox import Checkbox
from fomantic_qt.contrib.centered_progress import CenteredProgress
from fomantic_qt.contrib.striped_progress import StripedProgress
from fomantic_qt.dropdown import Dropdown
from fomantic_qt.header import Header
from fomantic_qt.icon import Icon
from fomantic_qt.input import Input
from fomantic_qt.label import Label
from fomantic_qt.progress import Progress
from fomantic_qt.segment import Segment
from fomantic_qt.text import Text
from harness import qt_driver

MODULES = ("progress", "checkbox", "dropdown", "header", "icon", "input", "label", "segment", "text")
MAKERS = {
    "progress": lambda: Progress(40, "A label"),
    "progress in a layout": lambda: Progress(40, "A label", width=None),
    "indeterminate": lambda: Progress(indeterminate=True, text="Wait", width=None),
    "tiny progress": lambda: Progress(40, size="tiny"),
    "centred progress": lambda: CenteredProgress(40, "A label"),
    "striped progress": lambda: StripedProgress(40),
    "checkbox": lambda: Checkbox("A text"), "toggle": lambda: Checkbox("A text", "toggle"),
    "toggle without a text": lambda: Checkbox("", "toggle"),
    "dropdown": lambda: Dropdown(["a", "b"]), "header": lambda: Header("A header"),
    "icon": lambda: Icon("search"), "input": Input, "label": lambda: Label("A label"),
    "segment": lambda: Segment("Some text"), "text": lambda: Text("Some text"),
}


@contextlib.contextmanager
def counted():
    """Count the colours parsed, the styles resolved and the font metrics made inside the block."""
    n: Counter = Counter()

    def counting(original, what):
        def wrapper(*args, **kwargs):
            n[what] += 1
            return original(*args, **kwargs)
        return wrapper

    with contextlib.ExitStack() as patches:
        for module in map(importlib.import_module, (f"fomantic_qt.{m}" for m in MODULES)):
            for name, what in (("colour", "colour"), ("resolve", "style"),
                               ("QFontMetricsF", "metrics")):
                if hasattr(module, name):
                    patches.enter_context(mock.patch.object(
                        module, name, counting(getattr(module, name), what)))
        patches.enter_context(mock.patch.object(
            _box, "font_text_width", counting(_box.font_text_width, "metrics")))
        yield n


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def keep(self, widget):
        self.addCleanup(widget.deleteLater)
        return widget

    @staticmethod
    def answers(w: QWidget) -> tuple:
        return w.sizeHint().toTuple(), w.minimumSizeHint().toTuple(), w.heightForWidth(100)


class CostTest(Base):
    def test_the_same_question_again_does_no_work(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                w = self.keep(make())
                first = self.answers(w)
                # `resolve` is in the key of a shared style: ask once with the counting ones
                with counted() as n:
                    self.answers(w)
                    n.clear()
                    self.assertEqual(self.answers(w), first)
                    self.assertEqual(n, Counter())

    def test_the_counter_counts(self):
        """The control: each kind of work is seen when it is done."""
        with counted() as n:
            _box.Memo.clear_all()
            for name in ("progress", "toggle", "text"):
                self.answers(self.keep(MAKERS[name]()))
        self.assertGreater(n["colour"], 5)
        self.assertGreater(n["style"], 2)
        self.assertGreater(n["metrics"], 2)

    def test_the_font_family_is_no_import_at_each_question(self):
        config.families()
        with mock.patch("builtins.__import__", side_effect=AssertionError("an import")):
            self.assertEqual(len(config.families()), 1)


class NotStaleTest(Base):
    """Each value that an answer depends on: change it, and the answer is that of a new widget."""

    def fresh(self, make) -> tuple:
        _box.Memo.clear_all()
        return self.answers(self.keep(make()))

    def assertFollows(self, w, change, make) -> None:
        before = self.answers(w)
        change(w)
        now = self.answers(w)
        self.assertNotEqual(now, before)
        self.assertEqual(now, self.fresh(make))

    def test_a_checkbox(self):
        big = QFont(self.keep(Checkbox("x")).font())
        big.setPixelSize(29)

        def with_font(variant):
            w = Checkbox("A text", variant)
            w.setFont(big)
            return w
        for variant in ("checkbox", "toggle"):
            self.assertFollows(self.keep(Checkbox("A text", variant)), lambda w: w.setText("Other text"),
                               lambda v=variant: Checkbox("Other text", v))
            self.assertFollows(self.keep(Checkbox("A text", variant)), lambda w: w.setFont(big),
                               lambda v=variant: with_font(v))
        a, b = self.answers(self.keep(Checkbox("A", "toggle"))), self.answers(self.keep(Checkbox("A")))
        self.assertNotEqual(a, b)

    def test_kerning_is_in_the_key_of_a_checkbox(self):
        w = self.keep(Checkbox("AVAVAVAVAVAV To Ty"))
        f = QFont(w.font())
        f.setPixelSize(40)
        w.setFont(f)
        kerned = self.answers(w)
        f.setKerning(False)
        w.setFont(f)
        self.assertNotEqual(QFontMetricsF(f).horizontalAdvance(w.text()), 0)
        loose = self.answers(w)
        _box.Memo.clear_all()
        self.assertEqual(self.answers(w), loose)
        self.assertNotEqual(kerned, loose)

    def test_the_margins_and_the_class_of_a_checkbox(self):
        class Wide(Checkbox):
            def _label_x(self):
                return super()._label_x() + 30

        plain = self.answers(self.keep(Checkbox("A text", "toggle")))
        self.assertEqual(self.answers(self.keep(Wide("A text", "toggle")))[0][0], plain[0][0] + 30)
        w = self.keep(Checkbox("A text", "toggle"))
        self.answers(w)
        t, r, b, left = w.margins
        w.margins = (t, r + 9, b, left)
        self.assertEqual(self.answers(w)[0], (plain[0][0] + 9, plain[0][1]))

    def test_a_hint_is_the_callers_own(self):
        w = self.keep(Checkbox("A text"))
        w.sizeHint().setWidth(1)
        self.assertGreater(w.sizeHint().width(), 1)

    def test_the_theme_variables(self):
        for module, token, value, make in (
                ("progress", "barHeight", "40px", lambda: Progress(40)),
                ("progress", "labelOffset", "20px", lambda: Progress(40, "A label")),
                ("checkbox", "checkboxSize", "40px", lambda: Checkbox("")),
                ("checkbox", "toggleHandleSize", "40px", lambda: Checkbox("", "toggle")),
                ("text", "massive", "4em", lambda: Text("Some text", size="massive")),
                ("icon", "width", "3em", lambda: Icon("search")),
                ("segment", "verticalPadding", "40px", lambda: Segment("Some text"))):
            table = importlib.import_module(f"fomantic_qt.{module}").TOKENS
            with self.subTest(f"{module}.{token}"):
                w = self.keep(make())
                before = self.answers(w)
                with mock.patch.dict(table, {token: value}):
                    # (Progress and Icon take some lengths when they are made: ask a new one)
                    now = self.answers(self.keep(make()))
                    self.assertNotEqual(now, before)
                    self.assertEqual(now, self.fresh(make))
                self.assertEqual(self.answers(self.keep(make())), before)

    def test_a_subclass_with_a_style_of_its_own(self):
        """`style_now()` is public: an application (and the text line of DownloadRow) overrides it."""
        def bigger(cls, change):
            class Mine(cls):
                def style_now(self):
                    s = super().style_now()
                    change(s)
                    return s
            return Mine

        for cls, args, change in (
                (Text, ("Some text",), lambda s: setattr(s, "font_weight", 700)),
                (Icon, ("search",), lambda s: setattr(s, "width", 50.0)),
                (Segment, ("Some text",), lambda s: setattr(s.box, "padding", (30, 30, 30, 30))),
                (Progress, (40,), lambda s: setattr(s, "bar_height", 44.0))):
            with self.subTest(cls.__name__):
                plain = self.answers(self.keep(cls(*args)))
                self.assertNotEqual(self.answers(self.keep(bigger(cls, change)(*args))), plain)

    def test_what_makes_a_segment_or_a_text_larger(self):
        w = self.keep(Segment("Some text", width=None))
        self.answers(w)
        for variant in ("padded", "stacked"):
            other = self.keep(Segment("Some text", variant, width=None))
            self.assertNotEqual(self.answers(other)[0], self.answers(w)[0], variant)
        self.assertNotEqual(self.answers(self.keep(Text("Some text", size="huge"))),
                            self.answers(self.keep(Text("Some text"))))

    def test_the_size_of_a_progress(self):
        self.assertNotEqual(self.answers(self.keep(Progress(40, size="tiny"))),
                            self.answers(self.keep(Progress(40))))


if __name__ == "__main__":
    unittest.main()

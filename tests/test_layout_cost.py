# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What a question about a widget's size costs, and that a remembered answer is never a stale one.

A layout asks each widget for its height many times in one pass. An application page of 16 form
fields asked 188 times when it was shown again, and each time the field resolved its whole style
(35 times, colours included) and measured its label. These tests count work, not milliseconds."""

from __future__ import annotations

import contextlib
import unittest
from collections import Counter
from unittest import mock

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import _box, _css, _textflow, config, form, header
from fomantic_qt import input as finput
from fomantic_qt import label

LONG = "A label of several words that needs more than one line 而且也有中文字"


@contextlib.contextmanager
def counted():
    """Count the colours parsed, the styles resolved and the texts measured inside the block."""
    n: Counter = Counter()

    def count(module, name, what):
        original = getattr(module, name)

        def wrapper(*args, **kwargs):
            n[what] += 1
            return original(*args, **kwargs)
        return mock.patch.object(module, name, wrapper)

    with contextlib.ExitStack() as stack:
        for module in (form, header, label, finput):
            stack.enter_context(count(module, "colour", "colour"))
        stack.enter_context(count(form, "resolve", "resolve"))
        stack.enter_context(count(_box, "font_text_width", "measure"))
        stack.enter_context(count(_box, "QFontMetricsF", "font metrics"))
        yield n


class Wrapping(QWidget):
    """A control whose height depends on its width, and that counts what it is asked."""

    def __init__(self, area: int = 12000):
        super().__init__()
        self.area, self.asked = area, Counter()
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        self.asked["height"] += 1
        return max(20, self.area // max(width, 1))

    def sizeHint(self):  # noqa: N802
        self.asked["hint"] += 1
        return QSize(200, max(20, self.area // 200))

    def minimumSizeHint(self):  # noqa: N802
        self.asked["minimum"] += 1
        return QSize(50, 20)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def keep(self, widget):
        self.addCleanup(widget.deleteLater)
        return widget


class CostTest(Base):
    def widgets(self):
        yield "field", form.FormField(LONG, width=None)
        yield "required", form.FormField(LONG, required=True, width=None)
        yield "prompt", form.FormField(LONG, error=True, prompt="Wrong", width=None)
        yield "control", form.FormField(LONG, width=None, control=Wrapping())
        yield "input", form.FormField(LONG, width=None, control=finput.Input(label="km"))
        badge = form.FormField(LONG, required=True, width=None)
        badge.add_label_widget(label.Label("new", size="small"))
        yield "badge", badge
        yield "header", header.Header(LONG, dividing=True, width=None)
        yield "icon header", header.Header(LONG, icon="settings", sub_text=LONG, width=None)

    def test_the_same_question_again_measures_and_resolves_nothing(self):
        for name, widget in self.widgets():
            self.keep(widget)
            with self.subTest(name):
                first = (widget.heightForWidth(220), widget.sizeHint(), widget.minimumSizeHint())
                with counted() as n:
                    again = (widget.heightForWidth(220), widget.sizeHint(),
                             widget.minimumSizeHint())
                self.assertEqual(again, first)
                self.assertEqual(n, Counter())

    def test_a_field_s_geometry_parses_no_colour_even_the_first_time(self):
        field = self.keep(form.FormField(LONG, required=True, width=None))
        _box.Memo.clear_all()
        with counted() as n:
            field.heightForWidth(220)
            field.sizeHint()
            field.minimumSizeHint()
            field.input_rect()
            field.label_rect()
        self.assertEqual((n["colour"], n["resolve"]), (0, 0))
        self.assertGreater(n["measure"], 0)          # the counters do count

    def test_another_field_with_the_same_label_measures_nothing(self):
        self.keep(form.FormField(LONG, width=None)).heightForWidth(220)
        other = self.keep(form.FormField(LONG, width=None))
        with counted() as n:
            other.heightForWidth(220)
        self.assertEqual(n, Counter())

    def test_one_question_asks_the_control_for_its_height_once(self):
        control = Wrapping()
        field = self.keep(form.FormField(LONG, width=None, control=control))
        control.asked.clear()
        field.heightForWidth(220)
        self.assertEqual(control.asked["height"], 1)
        self.assertLessEqual(control.asked["hint"], 1)

    def nested(self, depth: int, wrap) -> tuple[form.FormField, Wrapping]:
        inner = Wrapping()
        field = form.FormField(LONG, width=None, control=inner)
        for _ in range(depth - 1):
            field = form.FormField(LONG, width=None, control=wrap(field))
        self.keep(field)
        field.sizeHint()
        inner.asked.clear()
        return field, inner

    def test_the_questions_do_not_multiply_with_the_depth(self):
        """A field in a field in a field: a field asks its control for its size hint and for its
        height once each, so a level at most doubles the questions to the innermost control (it
        was 3, 33, 495, 7425 for these depths)."""
        for depth in (1, 2, 3, 4):
            field, inner = self.nested(depth, lambda f: f)
            field.heightForWidth(433)
            self.assertLessEqual(inner.asked["height"], 2 ** (depth - 1))

    def test_nor_with_a_layout_at_each_level(self):
        """The same with each field in a widget with a layout, which asks twice in one answer and
        remembers it."""
        def in_a_layout(field):
            host = QWidget()
            policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            host.setSizePolicy(policy)
            box = QVBoxLayout(host)
            box.setContentsMargins(3, 0, 3, 0)
            box.addWidget(field)
            return host
        for depth in (1, 2, 3, 4):
            field, inner = self.nested(depth, in_a_layout)
            field.heightForWidth(433)        # a width that no layout below was asked for
            self.assertLessEqual(inner.asked["height"], 2 * depth)


class InvalidationTest(Base):
    """Each thing that changes a size, changed after the answer was given once."""

    def field(self, **kwargs):
        field = self.keep(form.FormField(LONG, width=None, **kwargs))
        field.heightForWidth(220), field.sizeHint(), field.minimumSizeHint()
        return field

    def test_the_text(self):
        field = self.field()
        tall = field.heightForWidth(220)
        field.label_text = "short"
        self.assertLess(field.heightForWidth(220), tall)
        self.assertEqual(field.label_lines(), ["short"])
        other = "Other words of about the same length, and they too need more lines"
        field.label_text = other
        self.assertEqual("".join(field._label_lines_in(220)).replace(" ", ""),
                         other.replace(" ", ""))

    def test_the_widest_word(self):
        field = self.field()
        field.label_text = "a" * 80
        self.assertGreater(field.minimumSizeHint().width(), 400)

    def test_the_width(self):
        field = self.field()
        self.assertGreater(field.heightForWidth(220), field.heightForWidth(900))
        self.assertGreater(len(field._label_lines_in(120)), len(field._label_lines_in(300)))

    def test_the_required_mark(self):
        field = self.keep(form.FormField("A label that is wider than its input " * 2, width=None))
        plain = field.sizeHint().width()
        field.required = True
        self.assertGreater(field.sizeHint().width(), plain)
        self.assertGreater(field.metrics_now().required_left, 0.0)

    def test_the_variant(self):
        small, huge = (self.keep(label.Label("new", size=s)) for s in ("small", "huge"))
        self.assertGreater(huge.sizeHint().height(), small.sizeHint().height())

    def test_the_prompt(self):
        field = self.field()
        plain = field.heightForWidth(220)
        field.set_error(True, "Wrong")
        with_prompt = field.heightForWidth(220)
        self.assertGreater(with_prompt, plain + 14)
        field.set_error(False)
        self.assertEqual(field.heightForWidth(220), plain)

    def test_the_control_at_once(self):
        # no event has run in between: what a control answers is not remembered
        control = Wrapping()
        field = self.field(control=control)
        before = field.heightForWidth(400)
        control.area *= 3
        self.assertEqual(field.heightForWidth(400) - before, 60)

    def test_a_label_widget(self):
        field = self.keep(form.FormField("Name", width=None))
        plain = field.sizeHint().width()
        badge = label.Label("b" * 60)
        field.add_label_widget(badge)
        wide = field.sizeHint().width()
        self.assertGreater(wide, plain)
        badge.set_text("b" * 80)
        self.assertGreater(field.sizeHint().width(), wide)

    def test_the_root_em(self):
        field, head = self.field(), self.keep(header.Header(LONG, width=None))
        inp = self.keep(finput.Input(label="km"))
        before = [w.sizeHint() for w in (field, head, inp)]
        with mock.patch.object(config, "_em_px", 21.0):
            for w, old in zip((field, head, inp), before):
                self.assertGreater(w.sizeHint().height(), old.height())
                self.assertGreater(w.sizeHint().width(), old.width())
        self.assertEqual([w.sizeHint() for w in (field, head, inp)], before)

    def test_a_theme_variable(self):
        field, head = self.field(), self.keep(header.Header(LONG, width=None))
        tag = self.keep(label.Label("new"))
        before = [w.sizeHint().height() for w in (field, head, tag)]
        with (mock.patch.dict(form.TOKENS, labelDistance="24px"),
              mock.patch.dict(header.TOKENS, lineHeight="2.5em"),
              mock.patch.dict(label.TOKENS, verticalPadding="17px")):
            after = [w.sizeHint().height() for w in (field, head, tag)]
        for old, new in zip(before, after):
            self.assertGreater(new, old)

    def test_configure_counts_as_a_change(self):
        key = config.state_key()
        self.addCleanup(self.restore, vars(config).copy())
        config._frozen = False
        config.configure(variables={"form.labelDistance": "9px"})
        self.assertNotEqual(config.state_key(), key)

    @staticmethod
    def restore(state):
        config._frozen = False
        config.configure()
        config._version, config._frozen = state["_version"], state["_frozen"]

    def test_the_font_family(self):
        field = self.field()
        with mock.patch.object(config, "_families", ("Another Family",)), counted() as n:
            field.heightForWidth(220)
        self.assertGreater(n["measure"], 0)

    def test_the_font_weight_and_size(self):
        narrow = _box.text_width(LONG, 14.0, 400)
        self.assertGreater(_box.text_width(LONG, 20.0, 400), narrow)
        self.assertNotEqual(_box.text_width("mmmm iiii", 14.0, 700),
                            _box.text_width("mmmm iiii", 14.0, 400))

    def test_the_fonts_of_the_application(self):
        # another font file may give the same family another face
        field = self.field()
        with counted() as n:
            field.heightForWidth(220)
            self.assertEqual(n["measure"], 0)
            QGuiApplication.instance().fontDatabaseChanged.emit()
            field.heightForWidth(220)
        self.assertGreater(n["measure"], 0)
        self.assertGreater(n["font metrics"], 0)

    def test_the_logical_dpi_of_a_size_in_points(self):
        # a fractional pixel size is kept in points, which the screen's DPI turns into pixels
        _box.text_width(LONG, 13.5, 400), _box.text_width(LONG, 13.0, 400)
        with mock.patch.object(_box, "_logical_dpi", lambda: 144.0):
            with counted() as n:
                _box.text_width(LONG, 13.0, 400)
                self.assertEqual(n["measure"], 0)
                _box.text_width(LONG, 13.5, 400)
        self.assertEqual(n["measure"], 1)


class MemoTest(Base):
    def test_a_memo_is_bounded_and_drops_the_least_recently_used(self):
        memo = _box.Memo(3)
        self.addCleanup(_box.Memo._all.remove, memo)
        for key in "abc":
            memo.get(key, lambda: key)
        memo.get("a", self.fail)
        memo.get("d", lambda: "d")
        self.assertEqual(len(memo), 3)
        memo.get("a", self.fail)
        self.assertEqual(memo.get("b", lambda: "made again"), "made again")

    def test_a_long_run_of_texts_does_not_grow_the_memos(self):
        for k in range(5000):
            _box.text_width(f"text {k}", 14.0, 400)
        self.assertLessEqual(len(_box._widths), 4096)
        self.assertGreater(len(_box._widths), 1000)

    def test_the_caller_may_change_what_it_gets(self):
        c = _css.colour("#ff0000")
        c.setAlphaF(0.1)
        self.assertEqual(_css.colour("#ff0000"), QColor(255, 0, 0))
        f = _box.font(14.0, 400)
        f.setItalic(True)
        self.assertFalse(_box.font(14.0, 400).italic())
        lines = _textflow.fit_lines(LONG, 100.0, 14.0, 400)
        lines.append("")
        self.assertNotEqual(_textflow.fit_lines(LONG, 100.0, 14.0, 400)[-1], "")

    def test_a_style_to_paint_with_is_not_the_shared_one(self):
        tag = self.keep(label.Label("new"))
        tag.style_now().box.font_px = 99.0
        self.assertNotEqual(tag._geometry_style().box.font_px, 99.0)
        self.assertIsNot(tag.style_now(), tag._geometry_style())


if __name__ == "__main__":
    unittest.main()

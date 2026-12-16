# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Header``, ``FormField`` and ``Table`` wrap at the width the layout gives (issue #21).

What the wrapped boxes are is compared with the browser by the harness components
``header-narrow``, ``form-field-narrow`` and ``table-narrow``. Here: that a layout can make the
widgets that narrow, how narrow, and that each has its wrapped height there.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from fomantic_qt import form, header, table
from fomantic_qt._box import text_width

LATIN = "A long sentence that should wrap in a narrow window. " * 4
CJK = "這是一段很長的中文訊息，應該要在狹窄的視窗中換行顯示，而不是把整個視窗撐寬。" * 3
WORD = "Supercalifragilisticexpialidocious"


def _header(text, **kw):
    return header.Header(text, width=None, **kw)


def _icon_header(text):
    return header.Header(text, icon="settings", sub_text=text, width=None)


def _field(text, **kw):
    return form.FormField(text, width=None, **kw)


def _table(text):
    return table.Table(("Name", "What happened"), ((("Ann", text),), (("Bob", "Nothing"),)),
                       celled=True, width=None)


MAKERS = {"Header": _header, "Header with an icon": _icon_header, "FormField": _field,
          "required FormField": lambda text: _field(text, required=True), "Table": _table}


class WrapCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        cls.app = qt_driver.app()

    def setUp(self):
        self._hosts: list[QWidget] = []

    def tearDown(self):
        for h in self._hosts:
            h.close()
            h.deleteLater()

    def host(self, widget, width: int, height: int = 200) -> QWidget:
        """A window ``width`` px wide that holds the widget and a stretch, shown."""
        h = QWidget()
        lay = QVBoxLayout(h)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(widget)
        lay.addStretch()
        self._hosts.append(h)
        h.resize(width, height)
        h.show()
        self.settle()
        return h

    def settle(self):
        for _ in range(4):      # a table sets its height once it knows its width
            self.app.processEvents()


class WindowTest(WrapCase):
    def test_a_long_text_no_longer_forces_the_window_wide(self):
        for script, text in (("Latin", LATIN), ("CJK", CJK)):
            for name, make in MAKERS.items():
                with self.subTest(name, script=script):
                    w = make(text)
                    host = self.host(w, 400)
                    self.assertEqual(host.width(), 400)
                    self.assertEqual(w.width(), 400)
                    self.assertEqual(w.box_dict()["width"], 400.0)
                    self.assertGreater(w.sizeHint().width(), 1000)      # still the one line

    def test_the_height_follows_the_width_both_ways(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                w = make(LATIN)
                host = self.host(w, 400, 900)
                tall = w.height()
                host.resize(700, 900)
                self.settle()
                short = w.height()
                self.assertLess(short, tall)
                host.resize(400, 900)
                self.settle()
                self.assertEqual(w.height(), tall)
                one_line = make("Title")
                self.host(one_line, 400, 900)
                self.assertLess(one_line.height(), short)

    def test_everything_is_inside_the_widget(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                w = make(LATIN)
                self.host(w, 330, 900)
                if isinstance(w, form.FormField):
                    self.assertLessEqual(w.input_rect().bottom(), w.height())
                    self.assertEqual(w.field.geometry().center().y(),
                                     round(w.text_rect().center().y()) - 1)
                else:
                    self.assertAlmostEqual(w.box_dict()["height"], w.height(), delta=0.51)

    def test_in_a_scroll_area(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                w = make(LATIN)
                inner = QWidget()
                lay = QVBoxLayout(inner)
                lay.setContentsMargins(0, 0, 0, 0)
                lay.addWidget(w)
                area = QScrollArea()
                area.setWidgetResizable(True)
                area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                area.setWidget(inner)
                self.host(area, 320, 90)
                self.settle()
                self.assertEqual(w.width(), area.viewport().width())
                need = w.heightForWidth(w.width()) if w.hasHeightForWidth() \
                    else round(w.box_dict()["height"])
                self.assertGreaterEqual(inner.height(), need)


class MinimumWidthTest(WrapCase):
    def test_the_widest_word(self):
        self.assertEqual(_header(f"a b {WORD} c", tag="h3").minimumSizeHint().width(),
                         text_width(WORD, 18.0, 700))
        self.assertEqual(_field(f"a b {2 * WORD} c").minimumSizeHint().width(),
                         text_width(2 * WORD, 13.0, 700))
        lo, _ = table.column_widths(("a", "b"), (table.RowSpec(("x", f"a {WORD}")),))
        self.assertEqual(lo, [text_width("a", 14.0, 700) + 22, text_width(WORD, 14.0, 400) + 22])
        t = table.Table(("a", "b"), ((("x", f"a {WORD}"),),), width=None)
        self.assertEqual(t.minimumSizeHint().width(), sum(lo) + 2)      # and its two borders

    def test_a_layout_stops_there(self):
        for name, make in MAKERS.items():
            with self.subTest(name):
                w = make(f"a b {WORD} c")
                host = self.host(w, 50)
                self.assertEqual(w.width(), w.minimumSizeHint().width())
                self.assertGreaterEqual(host.width(), text_width(WORD, 13.0, 400))

    def test_a_field_keeps_its_inputs_own_width(self):
        # what it was before the label wrapped: a short label changes nothing
        short, long = _field("Name"), _field(LATIN)
        self.assertEqual(short.minimumSizeHint(), short.sizeHint())
        self.assertEqual(long.minimumSizeHint().width(), short.sizeHint().width())

    def test_a_field_around_a_control_keeps_the_controls_hint(self):
        from fomantic_qt.input import Input
        control = Input(label="sec", label_side="right")
        hint = control.sizeHint().width()
        self.assertEqual(_field(LATIN, control=control).minimumSizeHint().width(), hint)

    def test_the_fixed_widths_wrap_and_keep_their_width(self):
        for w in (header.Header(LATIN, width=260.0), form.FormField(LATIN, width=260.0),
                  table.Table(("a", "b"), ((("x", LATIN),),), width=260.0)):
            with self.subTest(type(w).__name__):
                self.assertEqual(w.sizeHint().width(), 260)
                self.assertEqual(w.minimumSizeHint(), w.sizeHint())
                self.assertFalse(w.hasHeightForWidth())
                self.assertGreater(w.sizeHint().height(), 80)


class OneLineTest(WrapCase):
    """A text that fits is laid out as it always was."""

    def test_at_its_hint_a_widget_is_one_line(self):
        # a header's icon cell is 42.46875 px at h2: the hint is a whole number, less than the
        # natural width, and the text must not wrap for that
        rounded_down = 0
        for icon in ("settings", "folder", "file", "lock"):
            for tag in header.TAGS:
                w = header.Header("Account Settings", tag=tag, icon=icon,
                                  sub_text="Manage your preferences", width=None)
                hint = w.sizeHint()
                rounded_down += hint.width() < w.natural_width()
                with self.subTest(icon=icon, tag=tag):
                    self.assertEqual(w.heightForWidth(hint.width()), hint.height())
                    w.resize(hint)
                    self.assertEqual((len(w.layout_now().lines), len(w.layout_now().sub_lines)),
                                     (1, 1))
        self.assertGreater(rounded_down, 5)
        t =table.Table(("Name", "Some words"), ((("Ann Lee", "a b c"),),), compact=True,
                        width=None)
        t.resize(t.sizeHint())
        self.assertEqual(t.layout().head_lines, [["Name"], ["Some words"]])
        f = _field("The name of the person who is responsible", required=True)
        self.assertEqual(f.heightForWidth(f.sizeHint().width()), f.sizeHint().height())

    def test_its_white_space_is_kept(self):
        text = "two  spaces"
        self.assertEqual(_header(text).layout_now().lines, [text])
        self.assertEqual(_field(text).label_lines(), [text])
        self.assertEqual(_table(text).layout().lines[0][1], [text])

    def test_an_empty_text_is_a_line(self):
        self.assertEqual(_header("", tag="h1").sizeHint().height(), 36)
        self.assertEqual(_field("").label_rect().height(), 20)
        self.assertEqual(_table("").layout().rows[0].height(), 42)


class FieldTest(WrapCase):
    def test_the_required_mark_has_a_line_when_it_does_not_fit(self):
        label = "Name of the responsible person"
        text = text_width(label, 13.0, 700)
        mark = 2.6 + text_width("*", 13.0, 700)
        for width, lines in ((text + mark, [label]), (text + mark - 0.5, [label, ""]),
                             (text, [label, ""])):
            with self.subTest(width=width):
                f = form.FormField(label, required=True, width=width)
                self.assertEqual(f.label_lines(), lines)
                self.assertEqual(f.input_rect().y(), 20.0 * len(lines) + 4.0)
        self.assertAlmostEqual(_field(label, required=True).natural_width(),
                               max(text + mark, _field("").natural_width()))

    def test_an_error_prompt_moves_down_with_the_label(self):
        one = form.FormField("Name", error=True, prompt="Enter a name", width=260.0)
        many = form.FormField(LATIN, error=True, prompt="Enter a name", width=260.0)
        extra = 20.0 * (len(many.label_lines()) - 1)
        self.assertGreater(extra, 0)
        self.assertEqual(many.prompt_rect().y(), one.prompt_rect().y() + extra)
        self.assertEqual(many.sizeHint().height(), one.sizeHint().height() + extra)

    def test_an_inline_field_keeps_its_label_on_one_line(self):
        from fomantic_qt.form_ui import InlineFormField
        f = InlineFormField(LATIN, width=2000.0)
        self.assertEqual(f.label_lines(), [LATIN])
        self.assertEqual(f.label_rect().height(), 20.0)


class TableTest(WrapCase):
    def test_share_out(self):
        lo, hi = [10.0, 20.0, 30.0], [10.0, 60.0, 110.0]
        self.assertEqual(table.share_out(5.0, lo, hi), lo)
        self.assertEqual(table.share_out(120.0, lo, hi), [10.0, 40.0, 70.0])    # half the way
        self.assertEqual(table.share_out(180.0, lo, hi), hi)
        self.assertEqual(table.share_out(360.0, lo, hi), [20.0, 120.0, 220.0])
        self.assertEqual(table.share_out(9.0, [0.0] * 3, [0.0] * 3), [3.0, 3.0, 3.0])

    def test_the_columns_add_up_to_the_table(self):
        for width in (200, 263, 311, 467.0, 1200):
            lay = table.layout(("Name", "What happened"), (table.RowSpec(("Ann", LATIN)),),
                               celled=True, width=width)
            self.assertEqual(sum(lay.col_w) + 2, width)

    def test_a_new_text_is_wrapped_in_place(self):
        t = _table("short")
        self.host(t, 300, 500)
        before = t.height()
        t.set_text(0, 1, LATIN)
        self.settle()
        self.assertGreater(t.height(), before)
        self.assertEqual(" ".join(t.layout().lines[0][1]), LATIN.strip())
        t.set_text(0, 1, "short")
        self.settle()
        self.assertEqual(t.height(), before)

    def test_a_widget_cell_keeps_its_size(self):
        def button():
            w = QWidget()
            w.setFixedSize(90, 30)
            return w
        t = table.Table(("Name", "What"), ((("Ann", button()),), ((LATIN, "x"),)), width=None)
        self.assertEqual(t.layout().contents[0][1].size().toTuple(), (90.0, 30.0))
        self.host(t, 260, 900)
        self.assertEqual(t.layout().col_w[1], 112.0)
        self.assertEqual(t.cell(0, 1).size().toTuple(), (90, 30))

    def test_a_wide_table_is_never_asked_for_its_words(self):
        # a table as wide as its texts costs what it did: no word is measured
        from unittest import mock
        with mock.patch.object(table, "min_content", side_effect=AssertionError):
            table.Table(("Name", "What"), ((("Ann", "a b c"),),), width=768.0)


if __name__ == "__main__":
    unittest.main()

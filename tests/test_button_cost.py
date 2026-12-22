# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""What a question about the size of a `Button` costs (issue #59), and that the remembered answer is
never a stale one. A table asks each button in it for its size at each check of its cells."""

from __future__ import annotations

import contextlib
import unittest
from collections import Counter
from unittest import mock

from PySide6.QtCore import QRectF
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage
from PySide6.QtWidgets import QMenu, QWidget

from fomantic_qt import _box, button, config, icon
from fomantic_qt.button import EXTRA_TOKENS, VARIANTS, Button
from fomantic_qt.state import StateButton
from fomantic_qt.table import Table


@contextlib.contextmanager
def counted():
    """Count the styles resolved, the colours parsed and the texts measured inside the block."""
    n: Counter = Counter()

    def count(name, what):
        original = getattr(button, name)

        def wrapper(*args, **kwargs):
            n[what] += 1
            return original(*args, **kwargs)
        return mock.patch.object(button, name, wrapper)
    with count("resolve_style", "resolve"), count("colour", "colour"), \
            count("font_text_width", "measure"):
        yield n


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def keep(self, widget):
        self.addCleanup(widget.deleteLater)
        return widget

    def forms(self):
        """Each form of a button's content, in each variant."""
        for variant in VARIANTS:
            for name, kw in (("text", {}), ("icon", {"icon": "heart"}),
                             ("right icon", {"icon": "heart", "icon_side": "right"}),
                             ("labeled", {"icon": "heart", "labeled": True}),
                             ("circular", {"circular": True})):
                yield f"{variant} {name}", self.keep(Button("Use it", variant, **kw))
            yield f"{variant} icon only", self.keep(Button("", variant, icon="heart"))
            with_menu = self.keep(Button("Use it", variant))
            menu = QMenu()
            with_menu.set_menu(menu)
            self.addCleanup(menu.deleteLater)
            yield f"{variant} menu", with_menu


class CostTest(Base):
    def test_the_same_question_again_resolves_and_measures_nothing(self):
        for name, b in self.forms():
            with self.subTest(name):
                first = b.sizeHint(), b.minimumSizeHint(), b.box_size(), b.icon_rect()
                with counted() as n, mock.patch.object(b, "_make_layout", self.fail):
                    again = b.sizeHint(), b.minimumSizeHint(), b.box_size(), b.icon_rect()
                self.assertEqual(again, first)
                self.assertEqual(n, Counter())

    def test_the_first_question_parses_no_colour(self):
        b = self.keep(Button("Use it", icon="heart"))
        _box.Memo.clear_all()
        with counted() as n:
            b.sizeHint()
        self.assertEqual(n, Counter(measure=1))

    def test_the_state_changes_no_size_and_asks_nothing(self):
        b = self.keep(Button("Use it", "primary"))
        hint = b.sizeHint()
        for change in (lambda: b.set_loading(True), lambda: b.set_active(True),
                       lambda: b.setEnabled(False)):
            change()
            with counted() as n:
                self.assertEqual(b.sizeHint(), hint)
            self.assertEqual(n, Counter())

    def test_a_repaint_measures_no_text(self):
        for name, b in self.forms():
            b.resize(b.sizeHint())
            image = QImage(b.size(), QImage.Format.Format_ARGB32_Premultiplied)
            with self.subTest(name), counted() as n:
                b.render(image)
                self.assertEqual(n["measure"], 0)
                self.assertGreater(n["resolve"], 0)     # (the counters do count)

    def test_the_check_of_a_table_measures_nothing(self):
        buttons = [Button("Use"), Button("", icon="heart"), Button("Get", "primary")]
        from harness import qt_driver
        t = Table(("a", "b"), tuple((str(i), b) for i, b in enumerate(buttons)))
        self.addCleanup(qt_driver.dispose, t)
        t.show()
        with counted() as n:
            t._check_cells()
        self.assertEqual(n, Counter())


class InvalidationTest(Base):
    """Each thing that changes the size, changed after the answer was given once."""

    def changed(self, b: Button, change) -> tuple:
        """The box before and after ``change()``; the answer after it is that of a button that
        has no remembered answer."""
        before = b.box_size()
        change()
        after = b.box_size()
        _box.Memo.clear_all()
        self.assertEqual(b.box_size(), after)
        self.assertNotEqual(before, after)
        return before, after

    def test_the_text(self):
        b = self.keep(Button("Use"))
        self.changed(b, lambda: b.setText("Use this one"))
        c = self.keep(Button("Use", icon="heart"))
        self.changed(c, lambda: c.setText(""))

    def test_the_icon(self):
        b = self.keep(Button("Use"))
        self.changed(b, lambda: b.set_icon("heart"))
        self.changed(b, lambda: b.set_icon(None))
        left = self.keep(Button("Use", icon="heart", labeled=True))
        right = self.keep(Button("Use", icon="heart", labeled=True, icon_side="right"))
        for b in (left, right):
            b.resize(b.sizeHint())
        self.assertEqual(left.icon_rect().left(), 0.0)
        self.assertGreater(right.icon_rect().left(), 20.0)
        plain = self.keep(Button("Use", icon="heart"))
        self.assertGreater(left.box_size()[0], plain.box_size()[0])

    def test_circular_and_menu(self):
        b = self.keep(Button("", icon="heart"))
        self.changed(b, lambda: b.set_circular(True))
        c, menu = self.keep(Button("Use")), self.keep(QMenu())
        self.changed(c, lambda: c.set_menu(menu))
        self.changed(c, lambda: c.set_menu(None))

    def test_the_variant_set_as_an_attribute(self):
        b = self.keep(Button("mmmm iiii"))

        def change():
            b.variant = "basic"             # weight 400, not 700
        self.changed(b, change)

    def test_the_font(self):
        b = self.keep(Button("Use it"))

        def size():
            f = b.font()
            f.setPixelSize(21)
            b.setFont(f)

        def spacing():
            f = b.font()
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3.0)
            b.setFont(f)
        self.changed(b, size)
        self.changed(b, spacing)
        pairs = self.keep(Button("AVAVAV"))

        def kerning():
            f = pairs.font()
            f.setKerning(False)
            pairs.setFont(f)
        self.changed(pairs, kerning)

        def family():
            f = b.font()
            f.setFamilies([QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()])
            b.setFont(f)
        before = b._text_key()
        family()
        self.assertNotEqual(b._text_key(), before)

    def test_the_font_of_a_parent_that_the_button_inherits(self):
        host = self.keep(QWidget())
        b = Button("Use it", parent=host)
        b.setFont(QFont())                  # (its own font given up)

        def change():
            f = host.font()
            f.setPixelSize(29)
            host.setFont(f)
        self.changed(b, change)

    def test_the_dpi_of_a_size_in_points(self):
        b = self.keep(Button("Use it"))
        f = b.font()
        f.setPointSizeF(10.5)
        b.setFont(f)
        b.sizeHint()
        with mock.patch.object(button, "_logical_dpi", lambda: 144.0), counted() as n:
            b.sizeHint()
        self.assertEqual(n["measure"], 1)

    def test_the_root_em_and_the_variables(self):
        b = self.keep(Button("Use it", icon="heart"))
        before = b.box_size()
        with mock.patch.object(config, "_em_px", 21.0):
            self.assertGreater(b.box_size()[1], before[1])
        with mock.patch.dict(button.T, horizontalPadding="40px"):
            self.assertGreater(b.box_size()[0], before[0])
        with mock.patch.dict(EXTRA_TOKENS, iconDistance="20px"):
            self.assertGreater(b.box_size()[0], before[0])
        with mock.patch.dict(icon.TOKENS, width="3em"):
            self.assertGreater(b.box_size()[0], before[0])
        self.assertEqual(b.box_size(), before)

    def test_the_fonts_of_the_application(self):
        b = self.keep(Button("Use it"))
        b.sizeHint()
        QGuiApplication.instance().fontDatabaseChanged.emit()
        with counted() as n:
            b.sizeHint()
        self.assertEqual(n["measure"], 1)

    def test_the_caller_may_change_what_it_gets(self):
        b = self.keep(Button("Use it", icon="heart"))
        b.resize(b.sizeHint())
        box = QRectF(b.icon_rect())
        b.icon_rect().translate(100, 0)
        self.assertEqual(b.icon_rect(), box)

    def test_the_weight_is_that_of_the_style(self):
        """The geometry reads the weight and the padding without the style: they stay the same."""
        for variant in VARIANTS:
            for state in ("default", "hover", "focus", "active", "disabled"):
                s = button.resolve_style(variant, state)
                self.assertEqual(button.font_weight(variant), s.font_weight)
        toggle = self.keep(StateButton("Vote", toggle=True))
        toggle.set_active(True)
        self.assertEqual(toggle.style_now().font_weight, button.font_weight("default"))


if __name__ == "__main__":
    unittest.main()

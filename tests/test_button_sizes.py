# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The sizes of a button, `mini` to `massive`, and a label between two buttons (#116).

No expected length is written here: ``Css`` reads each one from the rules of the pinned stylesheets
(``em`` of the font of the size, ``rem`` of the 14 px root)."""

from __future__ import annotations

import re
import unittest
from functools import lru_cache
from unittest import mock

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMenu, QWidget

from fomantic_qt import _box
from fomantic_qt import button as button_module
from fomantic_qt._box import baseline
from fomantic_qt.button import SIZES, VARIANTS, Button, LabeledButton
from fomantic_qt.button_group import ButtonGroup
from fomantic_qt.input import Input
from harness import paths
from tests.qt_cleanup import QtCleanup

ROOT_PX = 14.0


@lru_cache
def rules(sheet: str) -> dict[str, dict[str, str]]:
    """selector -> its declarations, from ``dist/components/<sheet>.css`` (a later rule adds to them)."""
    text = (paths.FOMANTIC / "dist/components" / f"{sheet}.css").read_text()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out: dict[str, dict[str, str]] = {}
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        own = dict(map(str.strip, d.split(":", 1)) for d in body.split(";") if ":" in d)
        for selector in selectors.split(","):
            out.setdefault(" ".join(selector.split()), {}).update(own)
    return out


def number(value: str, unit: str) -> float:
    """The number of ``value``, which must have this ``unit``."""
    value = value.replace("!important", "").strip()
    assert value.endswith(unit) and not value.removesuffix(unit)[-1].isalpha(), (value, unit)
    return float(value.removesuffix(unit))


class Css:
    """The lengths of `ui <size> button` in px, from the stylesheets."""

    def __init__(self, size: str):
        b = rules("button")
        rule = b[".ui.button"] if size == "medium" else b[f".ui.ui.ui.ui.{size}.button"]
        self.font = number(rule["font-size"], "rem") * ROOT_PX
        self.vertical, self.horizontal = (self.em(v) for v in b[".ui.button"]["padding"].split()[:2])
        self.line = self.em(b[".ui.button"]["line-height"])
        self.radius = number(b[".ui.button"]["border-radius"], "rem") * ROOT_PX
        self.icon_padding = self.em(
            b[".ui.icon.button:not(.animated):not(.compact):not(.labeled)"]["padding"].split()[0])
        self.icon_width = self.em(rules("icon")["i.icon"]["width"])
        inline = b[".ui.button:not(.icon) > .icon:not(.button):not(.dropdown)"]["margin"].split()
        self.icon_gap, self.icon_pull = self.em(inline[1]), self.em(inline[3])
        self.labeled_padding = self.em(b[".ui.labeled.icon.button"]["padding-left"])
        self.labeled_width = self.em(b[".ui.labeled.icon.button > .icon"]["width"])
        self.circular_min = self.em(b[".ui.ui.ui.ui.circular.button"]["min-width"])
        self.circular_icon = self.em(b[".ui.circular.button > .icon"]["width"])
        self.loader = self.em(b[".ui.loading.button::before"]["width"])
        self.loader_line = self.em(b[".ui.loading.button::before"]["border"].split()[0])
        caret = rules("dropdown")[".ui.dropdown:not(.labeled) > .dropdown.icon"]
        self.caret = self.em(caret["font-size"])
        self.caret_gap = number(caret["margin"].split()[3], "em") * self.caret
        label = rules("label")[".ui.label"]["padding"].split()
        joined = number(b[".ui.labeled.button > .label"]["font-size"], "em") * self.font
        self.label_font = joined
        self.label_vertical, self.label_horizontal = (number(v, "em") * joined for v in label[:2])

    def em(self, value: str) -> float:
        return number(value, "em") * self.font


def picture(widget) -> QImage:
    return widget.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def close_to(self, got, want):
        self.assertAlmostEqual(got, want, delta=0.001)


@unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
class CssTest(Base):
    """Each length of each size is that of the stylesheet."""

    def each(self):
        for size in SIZES:
            with self.subTest(size):
                yield size, Css(size)

    def test_the_reader_reads_what_the_usual_button_is_known_to_have(self):
        css = Css("medium")
        self.assertEqual(css.font, 14.0)
        self.close_to(css.vertical, 11.0)
        self.close_to(css.horizontal, 21.0)
        self.close_to(css.radius, 4.0)

    def test_the_names_are_those_of_the_stylesheet(self):
        found = {m[1] for s in rules("button") if (m := re.fullmatch(r"\.ui\.ui\.ui\.ui\.(\w+)\.button", s))}
        self.assertEqual(set(SIZES), (found - {"circular"}) | {"medium"})

    def test_the_font_the_padding_and_the_corners(self):
        for size, css in self.each():
            b = Button("Like", size=size)
            self.assertEqual(b.size_name, size)
            self.assertEqual(b.font().pixelSize(), round(css.font))
            self.close_to(css.font, round(css.font))        # (a whole number of px at the usual root)
            for got, want in zip(b.padding(), (css.vertical, css.horizontal) * 2, strict=True):
                self.close_to(got, want)
            self.assertEqual(b.style_now().padding, b.padding())
            for corner in range(4):
                self.close_to(b.corner_radius(corner), css.radius)
            w, h = b.box_size()
            self.close_to(h, css.line + 2 * css.vertical)
            self.close_to(w, b._text_width() + 2 * css.horizontal)

    def test_an_icon_alone(self):
        for size, css in self.each():
            b = Button(icon="heart", size=size)
            b.resize(b.sizeHint())
            self.close_to(b.padding()[3], css.icon_padding)
            self.close_to(b.box_size()[0], 2 * css.icon_padding + css.icon_width)
            self.close_to(b.box_size()[1], 2 * css.icon_padding + css.line)
            self.close_to(b.icon_rect().width(), css.icon_width)
            self.close_to(b.icon_rect().height(), css.line)

    def test_an_icon_beside_the_text(self):
        for size, css in self.each():
            left, right = (Button("Like", icon="heart", icon_side=side, size=size) for side in ("left", "right"))
            wide = css.horizontal * 2 + css.icon_width + css.icon_gap + css.icon_pull + left._text_width()
            for b in (left, right):
                b.resize(b.sizeHint())
                self.close_to(b.box_size()[0], wide)
            self.close_to(left.icon_rect().left(), css.horizontal + css.icon_pull)
            self.close_to(left.text_x() - left.icon_rect().right(), css.icon_gap)

    def test_a_labeled_icon(self):
        for size, css in self.each():
            for side in ("left", "right"):
                b = Button("Like", icon="heart", labeled=True, icon_side=side, size=size)
                b.resize(b.sizeHint())
                self.close_to(b.padding()[3 if side == "left" else 1], css.labeled_padding)
                self.close_to(b.icon_rect().width(), css.labeled_width)
                self.close_to(b.box_size()[0], css.labeled_padding + css.horizontal + b._text_width())

    def test_a_circular_button(self):
        for size, css in self.each():
            b = Button(icon="heart", circular=True, size=size)
            b.resize(b.sizeHint())
            self.close_to(b.icon_rect().width(), css.circular_icon)
            self.close_to(b.box_size()[0], max(css.circular_min, css.circular_icon + 2 * css.icon_padding))
            self.close_to(b.corner_radius(0), min(b.width(), b.height()) / 2)
            # (the padding alone is wider than the minimum, so the box never shows it)
            self.close_to(b._em("circularMinWidth"), css.circular_min)

    def test_the_ring_of_a_loading_button(self):
        for size, css in self.each():
            b = Button("Like", size=size)
            b.set_loading(True)
            b.resize(b.sizeHint())
            self.assertAlmostEqual(b.spinner_ring().width(), css.loader, delta=1.0)     # (on whole pixels)
            self.assertEqual(b.loader_border(), int(css.loader_line + 0.001))           # (Chromium floors it)
            self.assertAlmostEqual(b.spinner_ring().center().x(), b.width() / 2, delta=0.5)

    def test_the_caret_of_a_menu(self):
        for size, css in self.each():
            b, menu = Button("Like", size=size), QMenu()
            plain = b.box_size()[0]
            b.set_menu(menu)
            self.close_to(b.box_size()[0], plain + css.caret_gap + css.caret)
            self.close_to(b._layout().menu.width(), css.caret)
            menu.deleteLater()

    def test_the_label_of_a_pair_has_the_font_of_the_button(self):
        for size, css in self.each():
            for side in ("left", "right"):
                w = LabeledButton("Like", "2,048", label_side=side, size=size)
                self.assertEqual((w.size_name, w.button.size_name), (size, size))
                box = w.label_widget.style_now().box
                self.close_to(box.font_px, css.label_font)
                self.close_to(box.padding[0] + box.border_width[0], css.label_vertical)
                self.close_to(box.padding[3] + box.border_width[3], css.label_horizontal)
                self.close_to(box.radius, css.radius)
                self.assertEqual(box.border_width, (1.0,) * 4)
                self.assertEqual(w.sizeHint().height(), round(css.line + 2 * css.vertical))

    def test_the_members_of_a_group(self):
        for size, css in self.each():
            for attached in (None, "top"):
                g = ButtonGroup(["One", "Two"], attached=attached, size=size)
                self.assertEqual(g.size_name, size)
                for m in g.members():
                    self.assertEqual((m.size_name, m.font().pixelSize()), (size, round(css.font)))
                self.assertEqual(g.sizeHint().height(), round(css.line + 2 * css.vertical))


class ButtonTest(Base):
    def test_the_usual_size_has_the_name_medium(self):
        for b in (Button("Like"), LabeledButton("Like", "1"), ButtonGroup(["A"])):
            self.assertEqual(b.size_name, "medium")

    def test_an_unknown_size_is_refused(self):
        for make in (lambda: Button("a", size="big deal"), lambda: LabeledButton("a", "b", size="xs"),
                     lambda: ButtonGroup(["a"], size=None)):
            with self.assertRaises(ValueError):
                make()

    def test_two_sizes_do_not_share_a_remembered_answer(self):
        # (the same font by hand: only the name of the size differs)
        a, b = Button("Like", size="mini"), Button("Like", size="massive")
        b.setFont(a.font())
        self.assertLess(a.box_size()[1], b.box_size()[1])

    def test_each_form_paints_in_each_size(self):
        forms = ({}, {"icon": "heart"}, {"icon": "heart", "labeled": True}, {"circular": True, "icon": "heart"})
        for size in SIZES:
            for variant in VARIANTS:
                for kw in forms:
                    for text in ("Like", ""):
                        b = Button(text, variant, size=size, **kw)
                        b.resize(b.sizeHint())
                        content = picture(b)
                        b.set_loading(True)
                        self.assertNotEqual(content, picture(b), (size, variant, kw, text))

    def test_the_text_is_on_the_baseline_that_chromium_gives_it(self):
        """The padding of most sizes ends inside a pixel, so centred by Qt the text was a pixel too high
        (`mini`, `huge`) or too low (`tiny`, `small`). An `l` stands on the baseline: its last row of ink."""
        for size in SIZES:
            b = Button("llll", size=size)
            b.resize(b.sizeHint())
            css, img = Css(size), picture(b)
            foot = max(y for y in range(img.height()) for x in range(6, img.width() - 6)
                       if img.pixelColor(x, y).red() < 150)
            base = baseline(css.vertical, css.line, css.font, 700)
            self.assertEqual(foot + 1, round(base), size)

    def test_a_repaint_of_a_sized_button_measures_no_text(self):
        b = Button("Like", size="mini")
        b.resize(b.sizeHint())
        picture(b)
        with mock.patch.object(_box, "QFontMetricsF", side_effect=AssertionError("a measurement")):
            picture(b)

    def test_a_small_button_in_an_input_is_as_tall_as_the_input(self):
        b = Button("Add", size="mini")
        field = Input(action=b)
        field.resize(field.sizeHint())
        self.assertEqual(b.height(), field.height())
        self.assertAlmostEqual(b._lower(), (b.height() - b.box_size()[1]) / 2, delta=0.001)
        self.assertEqual(round(field.action_width()), b.sizeHint().width())

    def test_the_configured_root_reaches_each_size(self):
        from fomantic_qt import config
        with mock.patch.object(config, "_em_px", 28.0):
            b = Button("Like", size="mini")
            self.assertEqual(b.font().pixelSize(), 22)
            self.assertEqual(b.corner_radius(0), 8.0)


class PagerTest(Base):
    """button | label | button."""

    def pager(self, first="", second="", label="1/3", variant="default", **kw):
        w = LabeledButton(first, label, variant, icon=None if first else "chevron left", label_link=False, **kw)
        other = w.add_button(second, variant, icon=None if second else "chevron right")
        w.resize(w.sizeHint())
        return w, other

    def test_the_second_button_is_that_of_the_pair(self):
        for size in SIZES:
            w, other = self.pager(size=size)
            self.assertIs(w.second_button, other)
            self.assertIs(other.parentWidget(), w)
            self.assertEqual((other.size_name, other.icon_name(), other.text()), (size, "chevron right", ""))
        self.assertIsNone(LabeledButton("a", "b").second_button)

    def test_there_is_one_second_button(self):
        w, _ = self.pager()
        with self.assertRaises(ValueError):
            w.add_button("More")

    def test_the_parts_touch_and_the_label_is_over_the_last_pixel_of_the_left_button(self):
        for size in SIZES:
            for side in ("right", "left"):
                w, other = self.pager(size=size, label_side=side)
                left, right = (w.button, other) if side == "right" else (other, w.button)
                a, lab, b = left.geometry(), w.label_widget.geometry(), right.geometry()
                self.assertEqual((a.x(), a.width()), (0, left.sizeHint().width()))
                self.assertEqual(lab.x(), a.width() - button_module.LABEL_OVERLAP_PX)
                self.assertEqual(b.x(), lab.x() + lab.width())
                self.assertEqual((b.width(), b.x() + b.width()), (right.sizeHint().width(), w.width()))
                self.assertEqual({a.height(), lab.height(), b.height()}, {w.height()})

    def test_only_the_outer_corners_are_round(self):
        for side in ("right", "left"):
            w, other = self.pager(label_side=side)
            left, right = (w.button, other) if side == "right" else (other, w.button)
            self.assertEqual(left.corners, (True, False, False, True))
            self.assertEqual(right.corners, (False, True, True, False))
            self.assertEqual(w.label_widget.corners, (False,) * 4)

    def test_there_is_one_line_at_each_join(self):
        """The line of the label, one pixel wide, between the grey of the buttons and the white of the label."""
        for size in ("mini", "medium", "massive"):
            w, other = self.pager(size=size)
            img, y = picture(w), 5
            lab = w.label_widget.geometry()
            row = [img.pixelColor(x, y).name() for x in range(w.width())]
            grey, white = row[lab.x() - 3], row[lab.x() + 3]
            self.assertNotEqual(grey, white)
            for edge, order in ((lab.x(), (grey, white)), (lab.right(), (white, grey))):
                self.assertEqual((row[edge - 1], row[edge + 1]), order)
                self.assertNotIn(row[edge], (grey, white))

    def test_a_wider_pair_gives_each_button_the_same_more(self):
        w, other = self.pager()
        w.show()                # (Qt tells a hidden widget its size later)
        before = w.button.width(), w.label_widget.width(), other.width()
        w.resize(w.width() + 41, w.height())
        after = w.button.width(), w.label_widget.width(), other.width()
        self.assertEqual(tuple(b - a for a, b in zip(before, after)), (20, 0, 21))
        self.assertEqual(other.geometry().right() + 1, w.width())
        w.close()

    def test_a_new_label_moves_the_second_button(self):
        w, other = self.pager()
        before = other.x()
        w.set_label("1,000/3,000")
        w.resize(w.sizeHint())
        self.assertGreater(other.x(), before + 20)
        self.assertEqual(other.geometry().right() + 1, w.width())

    def test_each_button_has_its_own_signal_and_its_own_state(self):
        w, other = self.pager()
        w.show()
        got = []
        w.clicked.connect(lambda: got.append("first"))
        other.clicked.connect(lambda: got.append("second"))
        for target, want in ((w.button, ["first"]), (other, ["second"]), (w.label_widget, [])):
            QTest.mouseClick(target, Qt.MouseButton.LeftButton)
            self.assertEqual(got, want)
            got.clear()
        w.button.setEnabled(False)
        self.assertEqual((w.button.state(), other.isEnabled()), ("disabled", True))
        QTest.mouseClick(w.button, Qt.MouseButton.LeftButton)
        QTest.mouseClick(other, Qt.MouseButton.LeftButton)
        self.assertEqual(got, ["second"])
        got.clear()
        w.button.setEnabled(True)
        other.setEnabled(False)
        QTest.mouseClick(other, Qt.MouseButton.LeftButton)
        QTest.mouseClick(w.button, Qt.MouseButton.LeftButton)
        self.assertEqual(got, ["first"])
        w.close()

    def test_tab_goes_from_the_left_to_the_right(self):
        """Also when the second button comes after the rest of the window was made."""
        for side in ("right", "left"):
            window = QWidget()
            lay = QHBoxLayout(window)
            before = QLineEdit()
            w = LabeledButton("", "1/3", icon="chevron left", label_side=side)
            after = QLineEdit()
            for part in (before, w, after):
                lay.addWidget(part)
            other = w.add_button(icon="chevron right")
            window.show()
            window.activateWindow()
            before.setFocus()
            QApplication.processEvents()
            seen = []
            for _ in range(3):
                QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
                seen.append(QApplication.focusWidget())
            pair = [w.button, other] if side == "right" else [other, w.button]
            self.assertEqual(seen, [*pair, after], side)
            window.close()
            window.deleteLater()

    def test_a_screen_reader_finds_two_buttons_with_their_names(self):
        w, other = self.pager()
        w.button.setAccessibleName("Previous page")
        other.setAccessibleName("Next page")
        for b, name in ((w.button, "Previous page"), (other, "Next page")):
            face = QAccessible.queryAccessibleInterface(b)
            self.assertEqual((face.role(), face.text(QAccessible.Text.Name)),
                             (QAccessible.Role.PushButton, name))

    def test_a_visible_pair_shows_a_button_that_comes_later(self):
        window = QWidget()
        w = LabeledButton("Back", "1/3", parent=window)
        window.show()
        other = w.add_button("Next")
        self.assertTrue(other.isVisible())
        w.resize(w.sizeHint())
        self.assertEqual(other.geometry().right() + 1, w.width())
        window.close()
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()

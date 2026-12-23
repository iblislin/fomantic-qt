# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A long error prompt of a ``FormField`` wraps (issue #28).

form.css has `.ui.form .field .prompt.label { white-space: normal }` and the label is an
inline-block: it is as wide as its text on one line, at most the field less its own left margin,
and as tall as its lines (`line-height: 1`, 12 px each)."""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QRegion
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from fomantic_qt import config, form
from fomantic_qt._box import text_width
from tests.test_layout_cost import Wrapping, counted

SHORT = "Please enter a value"
LATIN = "The address must have a street, a number, a town and a country, and none can be empty"
CJK = "地址必須包含街道、門牌號碼、城市與國家，而且每一個欄位都不可以是空白，請重新輸入一次。"
WORD = "W" * 60
LINE, ONE = 12, 26              # a line of the prompt; the prompt with one line
LEFT, SIDES = 0.14285714 * 12, 2 * 0.833 * 12   # its left margin; its padding with the borders


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def field(self, prompt, width=None, **kwargs):
        f = form.FormField("Address", error=True, prompt=prompt, width=width, **kwargs)
        self.addCleanup(f.deleteLater)
        return f


class LinesTest(Base):
    def test_a_long_prompt_has_lines_that_fit_and_lose_no_text(self):
        for text, sep in ((LATIN, " "), (CJK, "")):
            for width in (180.0, 220.0, 300.0):
                with self.subTest(text=text[:5], width=width):
                    lines = self.field(text, width).prompt_lines()
                    self.assertGreater(len(lines), 1)
                    self.assertEqual(sep.join(lines), text)
                    for line in lines:
                        self.assertLessEqual(text_width(line, 12.0, 700), width - LEFT - SIDES)

    def test_a_wrapped_prompt_fills_the_field_and_is_as_tall_as_its_lines(self):
        f = self.field(LATIN, 220.0)
        n = len(f.prompt_lines())
        self.assertEqual(f.prompt_rect().getRect(), (2.0, 74.0, 218.0, ONE + (n - 1) * LINE))

    def test_a_prompt_that_fits_is_as_it_was(self):
        wide = LEFT + SIDES + text_width(SHORT, 12.0, 700)
        for width, lines in ((wide + 0.1, 1), (wide - 0.5, 2)):
            with self.subTest(width=width):
                self.assertEqual(len(self.field(SHORT, width).prompt_lines()), lines)
        self.assertEqual(self.field(SHORT, 368.0).prompt_rect().getRect(),
                         (2.0, 74.0, round(SIDES + text_width(SHORT, 12.0, 700)), ONE))

    def test_without_a_prompt_there_are_no_lines(self):
        self.assertEqual(form.FormField("Address").prompt_lines(), [])


class SizeTest(Base):
    def test_each_question_about_the_height_counts_the_lines(self):
        for name, control in (("own input", None), ("control", Wrapping)):
            with self.subTest(name):
                one, many = (self.field(t, control=control and control()) for t in ("No", LATIN))
                for width in (240, 300, 420, 1200):
                    n = len(many._prompt_lines_in(float(width)))
                    self.assertEqual(many.heightForWidth(width),
                                     one.heightForWidth(width) + (n - 1) * LINE)
                n = len(many._prompt_lines_in(float(many.sizeHint().width())))
                self.assertGreater(n, 1)
                for size, size_of_one in ((many.sizeHint(), one.sizeHint()),
                                          (many.minimumSizeHint(), one.minimumSizeHint())):
                    self.assertEqual(size.height(), size_of_one.height() + (n - 1) * LINE)

    def test_a_fixed_field_is_as_tall_as_its_prompt_needs(self):
        f = self.field(LATIN, 220.0)
        self.assertEqual(f.sizeHint().height(), f.prompt_rect().bottom())
        self.assertGreater(f.sizeHint().height(), 100)

    def test_the_prompt_does_not_widen_the_field(self):
        self.assertEqual(self.field(LATIN).sizeHint().width(),
                         form.FormField("Address", width=None).sizeHint().width())

    def test_a_word_wider_than_the_field_breaks_and_never_widens_it(self):
        # A settings page has no horizontal scroll bar: a field as wide as a long path pushed the
        # controls of the whole page out of the window.
        plain = form.FormField("Address", width=None)
        for text in ("No " + WORD, "/a/long/path/" * 10, "路徑" + WORD):
            with self.subTest(text[:8]):
                f = self.field(text)
                self.assertEqual(f.sizeHint().width(), plain.sizeHint().width())
                self.assertEqual(f.minimumSizeHint().width(), plain.minimumSizeHint().width())
                self.assertEqual(f.min_layout_width(), plain.min_layout_width())
                fixed = self.field(text, 220.0)
                lines = fixed.prompt_lines()
                self.assertEqual("".join(lines).replace(" ", ""), text.replace(" ", ""))
                for line in lines:
                    self.assertLessEqual(text_width(line, 12.0, 700), 220.0 - LEFT - SIDES)
                self.assertLessEqual(fixed.prompt_rect().right(), 220.0)
                self.assertEqual(fixed.sizeHint().height(), fixed.prompt_rect().bottom())

    def test_a_layout_gives_the_room_and_takes_it_back(self):
        host = QWidget()
        self.addCleanup(host.deleteLater)
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        f = form.FormField("Address", width=None)
        lay.addWidget(f)
        lay.addStretch(1)
        host.resize(260, 400)
        host.show()
        QApplication.processEvents()
        self.assertEqual(f.height(), 62)
        f.set_error(True, LATIN)
        QApplication.processEvents()
        self.assertGreater(len(f.prompt_lines()), 1)
        self.assertEqual(f.height(), 62 + 12 + ONE + LINE * (len(f.prompt_lines()) - 1))
        self.assertEqual(f.prompt_rect().bottom(), f.height())
        host.resize(700, 400)
        QApplication.processEvents()
        self.assertEqual(f.height(), 100)

    def test_the_root_em_scales_the_lines(self):
        with mock.patch.object(config, "_em_px", 21.0):
            f = self.field(LATIN, 330.0)
            n = len(f.prompt_lines())
            self.assertGreater(n, 1)
            # (2 x 0.5833em of padding with the borders, and a line of 18 px)
            self.assertEqual(f.prompt_rect().height(), 39 + (n - 1) * 18)


class CostTest(Base):
    def test_the_same_question_again_costs_nothing(self):
        f = self.field(LATIN)
        first = (f.heightForWidth(220), f.sizeHint(), f.minimumSizeHint())
        with counted() as n:
            self.assertEqual((f.heightForWidth(220), f.sizeHint(), f.minimumSizeHint()), first)
        self.assertEqual(dict(n), {})

    def test_another_text_is_another_answer(self):
        f = self.field(LATIN)
        tall = f.heightForWidth(220)
        f.show_prompt(SHORT)
        self.assertLess(f.heightForWidth(220), tall)


class PaintTest(Base):
    def picture(self, f, part=None, scale=1.0):
        img = QImage(f.size() * scale, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(scale)
        img.fill(QColor("white"))
        if part is None:
            f.render(img)
        else:
            f.render(img, part.topLeft(), QRegion(part))
        return img

    def shown(self):
        f = self.field(LATIN, 220.0)
        f.resize(f.sizeHint())
        return f

    def test_every_line_is_painted(self):
        f = self.shown()
        img, r = self.picture(f), f.prompt_rect()
        for k in range(len(f.prompt_lines())):
            top = int(r.top()) + 7 + k * LINE
            ink = sum(img.pixelColor(x, y).lightness() < 160
                      for y in range(top, top + LINE) for x in range(12, 200))
            self.assertGreater(ink, 60, k)

    def test_a_part_that_misses_the_prompt_does_not_paint_it(self):
        f = self.shown()
        with mock.patch.object(form.FormField, "_paint_prompt") as paint:
            self.picture(f, QRect(20, 30, 40, 16))      # inside the input
            paint.assert_not_called()
            self.picture(f, QRect(20, 90, 40, 16))
            paint.assert_called_once()

    def test_leaving_the_prompt_out_changes_no_pixel(self):
        """The same part, with the test of the exposed part and without it."""
        f = self.shown()
        for scale in (1.0, 1.25, 1.5):
            for part in (QRect(0, 40, 220, 26), QRect(90, 58, 40, 6), QRect(90, 62, 40, 14),
                         QRect(0, 60, 220, 9), QRect(5, 95, 100, 20)):
                with self.subTest(part=part, scale=scale):
                    got = self.picture(f, part, scale)
                    with mock.patch.object(form.Exposed, "meets", lambda *a: True):
                        self.assertEqual(got, self.picture(f, part, scale))


class BrowserTest(unittest.TestCase):
    """The same prompt in the reference browser, in one family for both sides."""

    def test_the_prompt_has_the_size_it_has_in_the_browser(self):
        from harness import paths
        from tests import cjk_faces
        cjk_faces.load()
        family = cjk_faces.WITH_BOLD
        dist = paths.FOMANTIC / "dist" / "components"
        links = "".join(f'<link rel="stylesheet" href="{(dist / name).as_uri()}">'
                        for name in ("reset.css", "site.css", "form.css", "label.css"))
        widths = (180, 220, 300, 640)
        body = links + "".join(
            f'<div class="ui form" style="width: {w}px"><div class="field error">'
            f'<label>Address</label><input type="text">'
            f'<div class="ui basic red pointing prompt label" id="p{w}">{LATIN}</div></div></div>'
            for w in widths)
        rects = cjk_faces.in_browser(
            body, f"* {{ font-family: '{cjk_faces.latin(family)}' !important; }}")["rects"]
        with cjk_faces.in_family(family):
            for w in widths:
                f = form.FormField("Address", error=True, prompt=LATIN, width=float(w))
                got = f.prompt_rect()
                f.deleteLater()
                with self.subTest(width=w):
                    self.assertAlmostEqual(got.height(), rects[f"p{w}"]["height"], delta=0.51)
                    self.assertAlmostEqual(got.width(), rects[f"p{w}"]["width"], delta=1.0)


if __name__ == "__main__":
    unittest.main()

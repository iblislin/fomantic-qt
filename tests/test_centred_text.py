# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The text of a button and of a checkbox is on one baseline, whatever font its glyphs come from (#99).

The browser places a line by the main font. Qt centres the line, and a glyph of a fallback font with a
larger ascent makes that higher: Chinese text was 0.75 px too low at 14 px. The fallback face of
``cjk_faces.TALL`` draws `新增文件` as `HEAR`, so an equal baseline is an equal first and last row of ink."""

import unittest

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import _box
from fomantic_qt.button import Button
from fomantic_qt.checkbox import Checkbox
from tests import cjk_faces
from tests.cjk_faces import TALL, WITH_BOLD, in_browser, in_family
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.25, 1.5, 2.0)
TEXTS = ("HEAR", "新增文件", "H增文R", "HEA件")
# (Not a bold button in TALL: `_synth_bold` draws it, on the right baseline, but its strokes are higher.)
MAKERS = {"button": lambda text: Button(text, "basic"),
          "button with an icon": lambda text: Button(text, "basic", icon="search"),
          "checkbox": Checkbox, "toggle": lambda text: Checkbox(text, "toggle")}
TEXT_X = {"button": 12, "button with an icon": 42, "checkbox": 24, "toggle": 52}    # (right of the box)


def ink(grey: list[list[int]]) -> tuple[int, int]:
    """The first and last row that differ from the ground in at least half of the strongest ink."""
    ground = grey[len(grey) // 2][0]
    far = [max(abs(v - ground) for v in row) for row in grey]
    assert max(far) > 60, "no ink"
    hit = [y for y, v in enumerate(far) if v > max(far) / 2]
    return hit[0], hit[-1]


def rows(w: QWidget, scale: float, left: int, edge: int) -> tuple[int, int]:
    """The first and last row of the ink right of ``left``, without a frame of ``edge`` px."""
    img = QImage(w.size() * scale, QImage.Format.Format_RGB32)
    img.setDevicePixelRatio(scale)
    img.fill(0xffffffff)
    w.render(img, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
    edge = round(edge * scale)
    first, last = ink([[img.pixelColor(x, y).lightness() for x in range(round(left * scale), img.width() - edge)]
                       for y in range(edge, img.height() - edge)])
    return edge + first, edge + last


class CentredTextTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        cjk_faces.load()

    def rows(self, make, text: str, scale: float, left: int, edge: int, family: str = TALL) -> tuple[int, int]:
        with in_family(family):
            w = self.track(make(text))
            w.resize(w.sizeHint())
            return rows(w, scale, left, edge)

    def test_every_text_is_on_the_baseline_of_the_main_font(self):
        for name, make in MAKERS.items():
            place = TEXT_X[name], 4 if name.startswith("button") else 0
            for scale in SCALES:
                want = self.rows(make, TEXTS[0], scale, *place)
                for text in TEXTS[1:]:
                    with self.subTest(name, scale=scale, text=text):
                        self.assertEqual(self.rows(make, text, scale, *place), want)

    def test_a_button_has_the_baseline_of_the_browser(self):
        """To one device pixel: at the scale 2 Latin text is that much lower than in the browser."""
        from harness import paths
        sheet = (paths.FOMANTIC / "dist/components/button.css").as_uri()
        for family, css_class, make in ((TALL, "ui basic button", MAKERS["button"]),
                                        (WITH_BOLD, "ui button", Button)):
            body = f'<link rel="stylesheet" href="{sheet}">' + "".join(
                f'<button id="b{i}" class="{css_class}" style="position: absolute; left: 0; '
                f'top: {60 * i}px">{text}</button>' for i, text in enumerate(TEXTS))
            style = (f"html {{ font-size: 14px; }} .button {{ font-family: '{cjk_faces.latin(family)}', "
                     f"'{family}' !important; }} .basic.button {{ font-weight: 400 !important; }}")
            for scale in SCALES:
                page, found, edge = in_browser(body, style, scale=scale), set(), round(4 * scale)
                for i, text in enumerate(TEXTS):
                    r = page["rects"][f"b{i}"]
                    crop = page["image"].crop([round(v * scale) for v in (
                        r["x"] + 8, r["y"], r["x"] + r["width"] - 8, r["y"] + r["height"])])
                    data = crop.tobytes()
                    want = tuple(edge + v for v in ink([
                        list(data[y * crop.width:(y + 1) * crop.width]) for y in range(edge, crop.height - edge)]))
                    found.add(want)
                    with self.subTest(css_class, scale=scale, text=text):
                        got = self.rows(make, text, scale, 12, 4, family)
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want, strict=True)), 1, (got, want))
                self.assertEqual(len(found), 1, (css_class, scale, found))


class DrawAlignedTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        cjk_faces.load()

    def picture(self, draw, text: str) -> QImage:
        img = QImage(160, 60, QImage.Format.Format_RGB32)
        img.fill(0xffffffff)
        with in_family(TALL):
            p = QPainter(img)
            p.setFont(_box.font(14, 400))
            draw(p, QRectF(5, 5, 150, 50), Qt.AlignmentFlag.AlignCenter, text)
            p.end()
        return img

    def test_text_in_the_main_font_and_more_than_one_line_are_as_qt_draws_them(self):
        def qt(p, rect, flags, text):
            p.drawText(rect, flags, text)
        for text in ("HEAR", "Search a jpg", "", "two\nlines", "新增\n文件"):
            self.assertEqual(self.picture(_box.draw_aligned, text), self.picture(qt, text), repr(text))
        self.assertNotEqual(self.picture(_box.draw_aligned, "新增"), self.picture(qt, "新增"))

    def test_a_text_is_measured_once(self):
        with in_family(TALL):
            f = _box.font(14, 400)
            _box._fallback_rise(f, "新增文")
            known = len(_box._rises)
            _box._fallback_rise(f, "新增文")
            self.assertEqual(len(_box._rises), known)
            _box._fallback_rise(_box.font(15, 400), "新增文")
            self.assertEqual(len(_box._rises), known + 1)


if __name__ == "__main__":
    unittest.main()

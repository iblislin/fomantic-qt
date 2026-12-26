# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Icons at the scale of the screen (#101): each component draws its icon with the ratio of the painter's
device, so its edges are those of the screen's pixels and not of CSS px."""

from __future__ import annotations

import ast
import collections
import pathlib
import sys
import unittest
from unittest import mock

from PySide6.QtCore import QEvent, QPoint, QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QTransform
from PySide6.QtWidgets import QApplication, QWidget

import fomantic_qt
from fomantic_qt import icon
from fomantic_qt._box import Memo
from harness import qt_driver, registry

RATIOS = (1.0, 1.25, 1.5, 1.75, 2.0, 3.0)
INK = QColor(20, 40, 160)
NAME, SIDE = "folder", 60       # the icon and the side of the canvas, in CSS px


def canvas(ratio: float) -> QImage:
    side = round(SIDE * ratio)
    img = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(ratio)
    img.fill(0)
    return img


def drawn(ratio: float, size: int, at: QPointF, turn: float = 0.0, method=None) -> QImage:
    """The icon at ``at``, turned by ``turn`` degrees round its centre."""
    img = canvas(ratio)
    p = QPainter(img)
    p.translate(at.x() + size / 2, at.y() + size / 2)
    p.rotate(turn)
    (method or icon.draw)(p, QPointF(-size / 2, -size / 2), NAME, size, INK)
    p.end()
    return img


def as_before(p: QPainter, at: QPointF, name: str, size: int, colour: QColor) -> None:
    p.drawImage(at, icon.render(name, size, colour))


class DrawTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_at_the_ratio_one_nothing_changes(self):
        for size in (9, 14, 18, 27, 40):
            for x in (0.0, 3.0, 3.25, 3.5, 3.75):
                for turn in (0.0, 30.0, 90.0):
                    at = QPointF(x, x + 1)
                    self.assertEqual(drawn(1.0, size, at, turn), drawn(1.0, size, at, turn, as_before),
                                     (size, x, turn))

    def test_it_is_the_glyph_of_the_screens_pixels_at_its_place(self):
        """Not one pixel is resampled, and the place is the nearest whole pixel."""
        for ratio in RATIOS[1:]:
            for size in (14, 15, 18, 40):
                for x in (3.0, 3.5, 4.2):
                    img = drawn(ratio, size, QPointF(x, x + 1))
                    glyph = icon.render(NAME, size, INK, ratio)
                    side = glyph.width()
                    self.assertEqual(side, round(size * ratio))
                    left, top = (round((v + size / 2) * ratio - side / 2 + 1e-9) for v in (x, x + 1))
                    found = [img.copy(left + dx, top + dy, side, side) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
                    glyph.setDevicePixelRatio(1.0)
                    for f in found:
                        f.setDevicePixelRatio(1.0)
                    with self.subTest(ratio=ratio, size=size, x=x):
                        self.assertIn(glyph, found)

    def test_a_quarter_turn_is_sharp_too(self):
        for ratio in RATIOS[1:]:
            glyph = icon.render(NAME, 14, INK, ratio)
            glyph.setDevicePixelRatio(1.0)
            turned = glyph.transformed(QTransform().rotate(90)).convertToFormat(glyph.format())
            img = drawn(ratio, 14, QPointF(4, 4), 90.0)
            side, near = glyph.width(), round(4 * ratio)
            found = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    f = img.copy(near + dx, near + dy, side, side)
                    f.setDevicePixelRatio(1.0)
                    found.append(f)
            with self.subTest(ratio=ratio):
                self.assertIn(turned, found)

    def test_the_size_and_the_place_are_the_same_at_each_ratio(self):
        def box(img: QImage, ratio: float):
            hit = [(x, y) for y in range(img.height()) for x in range(img.width())
                   if img.pixelColor(x, y).alpha() > 60]
            xs, ys = [x for x, _ in hit], [y for _, y in hit]
            return [v / ratio for v in (min(xs), min(ys), max(xs) + 1, max(ys) + 1)]
        want = box(drawn(3.0, 18, QPointF(5, 6)), 3.0)
        for ratio in RATIOS:
            got = box(drawn(ratio, 18, QPointF(5, 6)), ratio)
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want, strict=True)), 1.0, ratio)

    def test_a_painter_that_scales_for_itself_does_not_change_the_glyph(self):
        """(a popup that grows: the ratio is that of the screen, or each frame makes another image)"""
        asked = []
        real = icon.render

        def spy(name, size, colour, ratio=1.0):
            asked.append(ratio)
            return real(name, size, colour, ratio)
        Memo.clear_all()
        with mock.patch.object(icon, "render", spy):
            for scale in (0.3, 0.7, 1.0):
                img = canvas(2.0)
                p = QPainter(img)
                p.scale(scale, scale)
                icon.draw(p, QPointF(4, 4), NAME, 14, INK)
                p.end()
        self.assertEqual(asked, [2.0])

    def test_the_image_is_made_once_for_each_ratio_and_colour(self):
        Memo.clear_all()
        with mock.patch.object(icon, "render", side_effect=icon.render) as made:
            for _ in range(3):
                for ratio in RATIOS:
                    drawn(ratio, 14, QPointF(4, 4))
            self.assertEqual(made.call_count, len(RATIOS))
            img = canvas(1.0)
            p = QPainter(img)
            icon.draw(p, QPointF(4, 4), NAME, 14, QColor(255, 0, 0))
            icon.draw(p, QPointF(4, 4), NAME, 15, INK)
            icon.draw(p, QPointF(4, 4), "home", 14, INK)
            p.end()
            self.assertEqual(made.call_count, len(RATIOS) + 3)

    def test_a_turn_that_is_not_a_quarter_is_smooth_and_the_painters_hint_is_kept(self):
        smooth = QPainter.RenderHint.SmoothPixmapTransform
        for turn, same in ((0.0, True), (30.0, False)):
            img = canvas(2.0)
            p = QPainter(img)
            p.translate(30, 30)
            p.rotate(turn)
            kept = []
            for hint in (False, True):
                p.setRenderHint(smooth, hint)
                icon.draw(p, QPointF(-7, -7), NAME, 14, INK)
                kept.append(p.testRenderHint(smooth))
            p.end()
            self.assertEqual(kept, [False, True])
            # a plain copy without smoothing: the same at a quarter turn, another picture at 30 degrees
            glyph, plain = icon.render(NAME, 14, INK, 2.0), canvas(2.0)
            p = QPainter(plain)
            p.translate(30, 30)
            p.rotate(turn)
            for _ in range(2):
                p.drawImage(QPointF(-7, -7), glyph)
            p.end()
            self.assertEqual(img == plain, same, turn)

    def test_the_images_kept_are_bounded(self):
        img = canvas(1.0)
        p = QPainter(img)
        for red in range(200):
            icon.draw(p, QPointF(4, 4), NAME, 14, QColor(red, 0, 0))
        p.end()
        self.assertEqual(len(icon._glyphs), 64)

    def test_the_weight_follows_the_css_size(self):
        for size in (14, 23, 24, 54):
            weights = {icon.weight_for(size, ratio) for ratio in RATIOS}
            self.assertEqual(weights, {"thin" if size >= 24 else "regular"}, size)


# The modules that draw an icon, and the harness components whose specimens show it.
MODULES = {"accordion", "breadcrumb", "button", "calendar", "dropdown", "feed", "flyout", "header", "icon",
           "input", "label", "list", "menu", "message", "nag", "search", "statistic", "step", "table", "toast"}
LAYERED = {"nag", "toast"}      # these paint all they have into an image of the ratio 1, the text too


class CallerTest(unittest.TestCase):
    """Every component at the ratios 1 and 2: which module asks for which glyph."""

    def asked(self, ratio: float) -> dict[str, collections.Counter]:
        """{module: {(name, size, ratio): times}} for one paint of each specimen of the harness."""
        out = collections.defaultdict(collections.Counter)
        real = icon.render

        def spy(name, size, colour, device_pixel_ratio=1.0):
            frame = sys._getframe(1)
            while frame.f_code.co_name in ("draw", "<lambda>", "get"):
                frame = frame.f_back
            module = frame.f_globals["__name__"].removeprefix("fomantic_qt.")
            out[module][name, size, device_pixel_ratio] += 1
            return real(name, size, colour, device_pixel_ratio)
        with mock.patch.object(icon, "render", spy):
            for comp in registry.discover().values():
                if comp.name.split("-")[0] not in MODULES | {"form"}:
                    continue
                for spec in comp.specimens():
                    host = QWidget()
                    widget = comp.qt_build(spec, host)
                    host.resize(widget.size())
                    if comp.name in ("flyout", "toast"):        # these show their icon in one state
                        for state in {"visible", "shown"} & set(spec.states):
                            comp.qt_set_state(widget, state)
                        qt_driver.settle(comp, widget)
                    Memo.clear_all()                            # each paint makes its images
                    img = QImage(widget.size() * ratio, QImage.Format.Format_ARGB32_Premultiplied)
                    img.setDevicePixelRatio(ratio)
                    img.fill(0)
                    widget.render(img, QPoint(0, 0))
                    host.deleteLater()
                QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return out

    def test_each_module_asks_for_the_ratio_and_not_more_often(self):
        qt_driver.app()
        one, two = self.asked(1.0), self.asked(2.0)
        self.assertEqual({m for m in two if m in MODULES} | {"table", "dropdown"}, MODULES)
        for module in two:
            with self.subTest(module):
                want = 1.0 if module in LAYERED else 2.0
                self.assertEqual({ratio for _, _, ratio in two[module]}, {want})
                self.assertEqual(sum(two[module].values()), sum(one[module].values()))

    def test_no_module_goes_past_draw(self):
        root = pathlib.Path(fomantic_qt.__file__).parent
        direct, through = [], 0
        for path in sorted(root.rglob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in ("_icon", "icon"):
                    if node.func.attr == "render":
                        direct.append(f"{path.name}:{node.lineno}")
                    through += node.func.attr == "draw"
        self.assertEqual(direct, [], "use icon.draw(): render() alone does not know the screen's ratio")
        self.assertGreaterEqual(through, 23)


class OtherCallersTest(unittest.TestCase):
    """The two calls that no specimen of the harness shows."""

    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def ratios(self, widget: QWidget) -> set[float]:
        asked, real = set(), icon.render

        def spy(name, size, colour, ratio=1.0):
            asked.add(ratio)
            return real(name, size, colour, ratio)
        widget.resize(widget.sizeHint())
        img = QImage(widget.size() * 2, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(2)
        Memo.clear_all()
        with mock.patch.object(icon, "render", spy):
            widget.render(img, QPoint(0, 0))
        widget.deleteLater()
        return asked

    def test_the_chevron_of_a_table_and_the_label_icon_of_a_dropdown(self):
        from fomantic_qt.dropdown import Dropdown
        from fomantic_qt.table import RowSpec, Span, Table
        self.assertEqual(self.ratios(Table(("a", "b"), (RowSpec((Span("Older", 2),), collapsible=True),
                                                       ("x", "y")))), {2.0})
        self.assertEqual(self.ratios(Dropdown(["a"], label_icon="folder")), {2.0})


if __name__ == "__main__":
    unittest.main()

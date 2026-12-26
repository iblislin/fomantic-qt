# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Header(colour=...)`` and ``IconHeader(colour=..., disabled=...)``: `.ui.red.header`,
`.ui.disabled.header` (#98). The harness compares each colour with the browser; here is the change at run
time, for a drop zone that turns blue while a file is over it."""

import unittest
from collections import Counter as Counts

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from fomantic_qt import header
from fomantic_qt._css import css_colour as rgba
from fomantic_qt.header import Header, IconHeader, resolve
from fomantic_qt.segment import Segment
from tests.qt_cleanup import QtCleanup

RED, BLUE = "rgba(219, 40, 40, 1)", "rgba(33, 133, 208, 1)"
TEXT, MUTED = "rgba(0, 0, 0, 0.87)", "rgba(0, 0, 0, 0.6)"


class Counter(QObject):
    """Counts the events of these kinds that an object gets."""

    def __init__(self, watched, *kinds):
        super().__init__()
        self.kinds, self.seen = kinds, 0
        watched.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        self.seen += event.type() in self.kinds
        return False


class CascadeTest(unittest.TestCase):
    def test_the_colours_are_those_of_the_stylesheet(self):
        self.assertEqual(len(header.COLOURS), 15)
        self.assertEqual(rgba(resolve(colour="red").box.color), RED)
        self.assertEqual(rgba(resolve(colour="primary").box.color), BLUE)
        self.assertEqual(rgba(resolve(colour="secondary").box.color), "rgba(27, 28, 29, 1)")
        for name in ("info", "#ff0000", ""):
            with self.assertRaises(ValueError):
                resolve(colour=name)

    def test_the_colour_changes_the_text_and_nothing_else(self):
        for form in ({}, {"tag": "h1"}, {"size": "huge"}, {"sub": True}, {"disabled": True}):
            plain, red = resolve(**form), resolve(**form, colour="red")
            with self.subTest(**form):
                self.assertEqual(rgba(red.box.color), RED)
                self.assertEqual(rgba(red.sub_color), MUTED)        # `.ui.header .sub.header`
                self.assertEqual((red.box.padding, red.box.border_width, red.box.opacity, red.font_px),
                                 (plain.box.padding, plain.box.border_width, plain.box.opacity,
                                  plain.font_px))

    def test_a_dividing_header_has_a_line_of_two_px_in_its_colour(self):
        plain, red = resolve(dividing=True).box, resolve(dividing=True, colour="red").box
        self.assertEqual((plain.border_width, red.border_width), ((0, 0, 1, 0), (0, 0, 2, 0)))
        self.assertEqual(rgba(red.border_colors[2]), RED)
        self.assertEqual(red.padding, plain.padding)


class Base(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def picture(self, w: QWidget) -> QImage:
        img = QImage(w.size(), QImage.Format.Format_RGB32)
        img.fill(QColor("white"))
        w.render(img, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
        return img

    def strongest(self, img: QImage, rect: QRectF) -> QColor:
        """The pixel in ``rect`` that is farthest from white."""
        r = rect.toAlignedRect().intersected(img.rect())
        return min((img.pixelColor(x, y) for x in range(r.left(), r.right() + 1)
                    for y in range(r.top(), r.bottom() + 1)), key=lambda c: c.red() + c.green() + c.blue())

    def assertNear(self, got: QColor, want: str, alpha: float = 1.0) -> None:  # noqa: N802
        """``got`` is ``want`` at ``alpha`` over white."""
        c = QColor(want)
        mixed = [round(alpha * v + (1 - alpha) * 255) for v in (c.red(), c.green(), c.blue())]
        off = max(abs(a - b) for a, b in zip((got.red(), got.green(), got.blue()), mixed, strict=True))
        self.assertLessEqual(off, 8, (got.name(), mixed))


class IconHeaderTest(Base):
    def make(self, **kw) -> IconHeader:
        w = self.track(IconHeader("Drop a file here", "folder", "or choose one", width=240, **kw))
        w.resize(w.sizeHint())
        return w

    def test_the_icon_and_the_text_have_the_colour_and_the_sub_header_does_not(self):
        plain, red = self.make(), self.make(colour="red")
        parts, img = red.part_rects(), self.picture(red)
        text = QRectF(0, parts["content"].top(), 240, parts["sub"].top() - parts["content"].top())
        self.assertNear(self.strongest(img, parts["icon"]), "#db2828")
        self.assertNear(self.strongest(img, text), "#db2828")
        sub = parts["sub"].toAlignedRect()
        self.assertEqual(img.copy(sub), self.picture(plain).copy(sub))

    def test_disabled_fades_all_of_it(self):
        w = self.make(colour="blue", disabled=True)
        parts, img = w.part_rects(), self.picture(w)
        self.assertEqual(w.state(), "disabled")
        self.assertNear(self.strongest(img, parts["icon"]), "#2185d0", 0.45)
        full = self.strongest(self.picture(self.make()), parts["sub"])
        faded = self.strongest(img, parts["sub"])
        self.assertAlmostEqual(255 - faded.red(), 0.45 * (255 - full.red()), delta=3)

    def test_the_opacity_is_that_of_the_whole_header(self):
        """`opacity` is on the header, not on each colour: the browser paints the text first, and then takes
        0.45 of its alpha, cut to a whole step of 255. On the placeholder's background Chromium's ink is
        (152, 153, 153). Its blend of the blue is 153.55, which Chromium cuts and Qt rounds."""
        w = self.make(disabled=True)
        img = QImage(w.size() * 4, QImage.Format.Format_RGB32)
        img.setDevicePixelRatio(4)
        img.fill(QColor("#f9fafb"))
        w.render(img, QPoint(0, 0), renderFlags=QWidget.RenderFlag.DrawChildren)
        seen = Counts((img.pixelColor(x, y).name() for y in range(0, img.height(), 3)
                       for x in range(0, img.width(), 3)))
        ground, ink = (QColor(name) for name, _ in seen.most_common(2))
        self.assertEqual(ground.name(), "#f9fafb")
        self.assertEqual((ink.red(), ink.green()), (152, 153))
        self.assertIn(ink.blue(), (153, 154))

    def test_a_change_at_run_time_is_the_same_as_a_new_header(self):
        w = self.make()
        before = self.picture(w)
        for colour, disabled in (("blue", False), ("red", False), ("red", True), (None, True)):
            w.set_colour(colour)
            w.set_disabled(disabled)
            self.assertEqual((w.colour(), w.state()), (colour, "disabled" if disabled else "default"))
            self.assertEqual(self.picture(w), self.picture(self.make(colour=colour, disabled=disabled)))
        w.set_disabled(False)
        self.assertEqual(self.picture(w), before)

    def test_a_change_paints_once_and_asks_for_no_layout(self):
        page = QWidget()
        column = QVBoxLayout(page)
        w = IconHeader("Drop a file here", "folder", "or choose one")
        column.addWidget(w)
        column.addWidget(QLabel("below"))
        self.shown(page)
        QApplication.processEvents()
        size = w.size()
        layouts, paints = Counter(page, QEvent.Type.LayoutRequest), Counter(w, QEvent.Type.Paint)
        for step, (change, value) in enumerate(((w.set_colour, "blue"), (w.set_disabled, True),
                                                (w.set_colour, None), (w.set_disabled, False)), 1):
            for _ in range(2):          # (the second time it has the value)
                change(value)
                QApplication.processEvents()
            self.assertEqual((paints.seen, layouts.seen), (step, 0))
        self.assertEqual(w.size(), size)

    def test_a_wrong_colour_changes_nothing(self):
        w = self.make(colour="red")
        with self.assertRaises(ValueError):
            w.set_colour("info")
        self.assertEqual(w.colour(), "red")
        with self.assertRaises(ValueError):
            IconHeader("x", colour="info")

    def test_the_header_of_a_placeholder_segment(self):
        seg = Segment(variant="placeholder")
        head = seg.set_header("No file", "folder")
        head.set_colour("red")
        self.assertIs(seg.set_header("Not this file", "folder"), head)
        self.assertEqual(head.colour(), "red")          # (a new text keeps it)

    def test_a_drop_zone_at_run_time_is_the_same_as_one_made_so(self):
        """`ui blue placeholder segment` with a `ui blue icon header`: from none to blue, red, disabled and
        back, each the same as a segment that was made in that state, also in a narrow container."""
        def zone(width, colour=None, disabled=False) -> Segment:
            seg = self.track(Segment(variant="placeholder", width=None, colour=colour))
            head = seg.set_header("Drop a file here", "folder", "or choose one of the files that you have")
            head.set_colour(colour)
            head.set_disabled(disabled)
            seg.resize(width, seg.heightForWidth(width))
            seg.content_layout.activate()
            return seg
        for width in (150, 400):
            seg = zone(width)
            head, size = seg.header(), seg.size()
            for colour, disabled in ((None, False), ("blue", False), ("red", False), (None, False),
                                     (None, True), ("blue", False), (None, False)):
                seg.set_colour(colour)
                head.set_colour(colour)
                head.set_disabled(disabled)
                seg.content_layout.activate()
                made = zone(width, colour, disabled)
                with self.subTest(width=width, colour=colour, disabled=disabled):
                    self.assertEqual(seg.size(), size)      # (18rem hold it: the line takes no room)
                    self.assertEqual(seg.heightForWidth(width), made.heightForWidth(width))
                    self.assertEqual(head.geometry(), made.header().geometry())
                    self.assertEqual(self.picture(seg), self.picture(made))
            self.assertIs(seg.header(), head)


class HeaderTest(Base):
    def make(self, **kw) -> Header:
        w = self.track(Header("Account Settings", tag="h2", icon="settings", sub_text="Preferences", **kw))
        w.resize(w.sizeHint())
        return w

    def test_the_icon_and_the_text_have_the_colour(self):
        w = self.make(colour="teal")
        lay, img = w.layout_now(), self.picture(w)
        self.assertNear(self.strongest(img, lay.icon), "#00b5ad")
        self.assertNear(self.strongest(img, lay.text), "#00b5ad")
        sub = lay.sub.toAlignedRect()
        self.assertEqual(img.copy(sub), self.picture(self.make()).copy(sub))

    def test_a_change_at_run_time(self):
        w = self.make()
        size = w.sizeHint()
        for colour, disabled in (("blue", False), ("blue", True), (None, False)):
            w.set_colour(colour)
            w.set_disabled(disabled)
            self.assertEqual((w.colour(), w.state()), (colour, "disabled" if disabled else "default"))
            self.assertEqual(w.sizeHint(), size)
            self.assertEqual(self.picture(w), self.picture(self.make(colour=colour, disabled=disabled)))

    def test_the_line_of_a_dividing_header_makes_it_a_pixel_taller(self):
        page = QWidget()
        column = QVBoxLayout(page)
        # (an h5: its line is 18 px, so the rule is on whole pixels)
        w, below = Header("Status", tag="h5", dividing=True, width=None), QLabel("below")
        column.addWidget(w)
        column.addWidget(below)
        column.addStretch(1)
        page.resize(300, 200)
        self.shown(page)
        QApplication.processEvents()
        height, y = w.height(), below.y()
        w.set_colour("red")
        QApplication.processEvents()
        self.assertEqual((w.height(), below.y()), (height + 1, y + 1))
        img = self.picture(w)
        self.assertEqual([img.pixelColor(100, w.height() - k).name() for k in (1, 2)], ["#db2828"] * 2)
        w.set_colour(None)
        QApplication.processEvents()
        self.assertEqual((w.height(), below.y()), (height, y))


if __name__ == "__main__":
    unittest.main()

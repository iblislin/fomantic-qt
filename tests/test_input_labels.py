# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.input.Input: a label on each side, and an icon given as a QIcon or a QPixmap
(issue #51).

Read in headless Chromium on Fomantic-UI 2.9.4, `<div class="ui right labeled input">` with a label
first and last: an icon label (37.31 px), the <input> (201 px) and a basic label `kg` (37.31 px)
are 275.63 px wide and 38 px tall. A text label `http://` and a `.com` label are 64.31 + 201 +
53.31 px. The <input> has square corners and a transparent border on both sides (the first rule
`.label:first-child + input`, the second `.right.labeled > input` with `!important`), and the blue
focus colour on both when it has the focus. The first label has the radius `4px 0 0 4px`, the last
`0 4px 4px 0`; a basic last label is white with the input's border (`1px`, padding less the
border). A disabled input fades everything.
"""

from __future__ import annotations

import unittest

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt.input import Input, resolve
from harness import qt_driver


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def make(self, **kw):
        host = QWidget()
        self.addCleanup(qt_driver.dispose, host)
        w = Input(parent=host, **kw)
        w.resize(w.sizeHint())
        host.resize(w.size())
        for t in w.tracks():
            t.anim.setCurrentTime(t.anim.duration())
        return w

    def picture(self, w, dpr=1.0):
        host = w.parentWidget()
        size = host.size()
        img = QImage(int(size.width() * dpr), int(size.height() * dpr),
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0xffffffff)
        host.render(img, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)
        return img


class GeometryTest(Base):
    def test_an_icon_label_an_input_and_a_basic_label_are_chromiums_boxes(self):
        w = self.make(label_icon="search", right_label="kg", right_label_basic=True)
        self.assertEqual(w.label_rect().getRect(), (0.0, 0.0, 37.0, 38.0))              # 37.31
        self.assertEqual(w.field_rect().getRect(), (37.0, 0.0, 201.0, 38.0))
        self.assertEqual(w.right_label_rect().getRect(), (238.0, 0.0, 37.0, 38.0))      # 37.31
        self.assertEqual(w.sizeHint(), QSize(275, 38))                                  # 275.63

    def test_two_text_labels(self):
        w = self.make(label="http://", right_label=".com")
        self.assertEqual(w.label_rect().width(), 64.0)                                  # 64.31
        self.assertEqual(w.field_rect().getRect(), (64.0, 0.0, 201.0, 38.0))
        self.assertEqual(w.right_label_rect().getRect(), (265.0, 0.0, 53.0, 38.0))      # 53.31
        self.assertEqual(w.sizeHint(), QSize(318, 38))

    def test_a_fluid_input_takes_what_both_labels_leave(self):
        host = QWidget()
        self.addCleanup(qt_driver.dispose, host)
        w = Input(label="http://", right_label=".com", fluid=True, parent=host)
        w.resize(500, 38)
        self.assertEqual(w.field_rect().width(), 500 - 64 - 53)
        self.assertEqual(w.right_label_rect().right(), 500.0)

    def test_a_basic_label_counts_its_border(self):
        basic = self.make(right_label="kg", right_label_basic=True)
        filled = self.make(right_label="kg")
        # 1 + (11.662 - 1) + 'kg' + (11.662 - 1) + 1 is the filled label's 11.662 x 2 + 'kg'
        self.assertEqual(basic.right_label_width(), filled.right_label_width())
        self.assertEqual(basic.right_label_width(), 37.0)

    def test_without_a_right_label_nothing_changes(self):
        w = self.make(label="http://")
        self.assertIsNone(w.right_label_rect())
        self.assertFalse(w.has_right_label())
        self.assertEqual((w.right_label_width(), w.sizeHint().width()), (0.0, 265))

    def test_the_old_one_label_forms_are_unchanged(self):
        left = self.make(label="http://")
        right = self.make(label="kg", label_side="right")
        self.assertEqual(left.field_rect().x(), 64.0)
        self.assertEqual((right.field_rect().x(), right.label_rect().x()), (0.0, 201.0))

    def test_a_click_on_the_right_label_does_not_focus_the_input(self):
        from PySide6.QtTest import QTest
        w = self.make(label_icon="search", right_label="kg")
        w.show()
        w.window().show()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(260, 19))
        self.assertFalse(w.field.hasFocus())


class StyleTest(Base):
    def test_the_input_is_square_with_a_clear_border_on_both_sides(self):
        s = resolve(label=True, right_label=True)
        self.assertEqual(s.field.radius, (0.0, 0.0, 0.0, 0.0))
        sides = s.field.border_colors
        self.assertEqual((sides[1].alpha(), sides[3].alpha()), (0, 0))
        self.assertGreater(sides[0].alpha(), 0)

    def test_the_seams_are_blue_when_it_has_the_focus(self):
        s = resolve("focus", label=True, right_label=True)
        sides = s.field.border_colors
        self.assertEqual(sides[1].name(), "#85b7d9")
        self.assertEqual(sides[3].name(), "#85b7d9")

    def test_the_labels_have_the_outer_corners(self):
        s = resolve(label=True, right_label=True)
        self.assertEqual(s.label.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual(s.right_label.radius, (0.0, 4.0, 4.0, 0.0))

    def test_a_basic_right_label_is_white_with_the_border(self):
        s = resolve(label=True, right_label=True, right_basic=True)
        b = s.right_label
        self.assertEqual(b.background.name(), "#ffffff")
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        self.assertAlmostEqual(b.padding[3], 10.662, delta=0.01)       # 11.662 less the border
        self.assertEqual((b.color.red(), b.color.alpha()), (0, round(0.87 * 255)))

    def test_a_filled_right_label_is_the_grey_one(self):
        b = resolve(label=True, right_label=True).right_label
        self.assertEqual(b.background.name(), "#e8e8e8")
        self.assertEqual(b.border_width, (0.0, 0.0, 0.0, 0.0))

    def test_one_label_on_the_left_is_what_it_was(self):
        s = resolve(label=True)
        self.assertEqual(s.field.radius, (0.0, 4.0, 4.0, 0.0))
        self.assertIsNone(s.right_label)
        r = resolve(label=True, label_side="right")
        self.assertEqual(r.field.radius, (4.0, 0.0, 0.0, 4.0))

    def test_no_label_no_square_corners(self):
        self.assertEqual(resolve().field.radius, 4.0)

    def test_only_a_right_label(self):
        s = resolve(right_label=True)
        self.assertEqual(s.field.radius, (4.0, 0.0, 0.0, 4.0))


class PaintTest(Base):
    def test_the_picture_has_chromiums_seams(self):
        # Chromium, y 19 (mid height): the left label is #e8e8e8 up to x 36, the right basic label's
        # border is the one dark column (222) at x 238, and the white input is between
        w = self.make(label_icon="search", right_label="kg", right_label_basic=True)
        img = self.picture(w)
        self.assertEqual(img.pixelColor(2, 19).name(), "#e8e8e8")
        self.assertEqual(img.pixelColor(36, 25).name(), "#e8e8e8")
        self.assertEqual(img.pixelColor(100, 25).name(), "#ffffff")
        self.assertEqual(img.pixelColor(238, 19).red(), 222)            # the basic label's border
        self.assertEqual(img.pixelColor(237, 19).name(), "#ffffff")     # the input's side is clear
        self.assertEqual(img.pixelColor(37, 19).name(), "#ffffff")

    def test_a_filled_right_label_is_grey(self):
        w = self.make(label="http://", right_label=".com")
        img = self.picture(w)
        self.assertEqual(img.pixelColor(270, 5).name(), "#e8e8e8")
        self.assertEqual(img.pixelColor(2, 5).alpha(), 0xff)

    def test_the_text_of_the_right_label_is_drawn(self):
        a = self.make(right_label="kg", right_label_basic=True)
        b = self.make(right_label=" ", right_label_basic=True)
        x0 = int(a.right_label_rect().left())
        ia, ib = self.picture(a), self.picture(b)
        w = int(a.right_label_rect().width())
        self.assertNotEqual(ia.copy(x0 + 3, 3, w - 6, 32), ib.copy(x0 + 3, 3, w - 6, 32))

    def test_a_disabled_input_fades_both_labels(self):
        on = self.make(label_icon="search", right_label="kg", right_label_basic=True)
        off = self.make(label_icon="search", right_label="kg", right_label_basic=True,
                        disabled=True)
        a, b = self.picture(on).pixelColor(10, 6), self.picture(off).pixelColor(10, 6)
        self.assertEqual(a.name(), "#e8e8e8")
        self.assertAlmostEqual(b.red(), 255 - (255 - 232) * 0.45, delta=2)


class ErrorLabelsTest(Base):
    """Chromium, `.ui.labeled.input.error` / `.ui.right.labeled.input.error`: the first label has
    a 1 px border of #e0b4b4 on top, bottom and left (its width is 1 px more), the last one on
    top, bottom and right; a basic last label keeps its own grey left border."""

    ERR = (224, 180, 180)

    def rgb(self, img, x, y):
        c = img.pixelColor(x, y)
        return (c.red(), c.green(), c.blue())

    def test_the_first_label_has_a_border_on_top_bottom_and_left(self):
        b = resolve(error=True, label=True).label
        self.assertEqual(b.border_width, (1.0, 0.0, 1.0, 1.0))
        self.assertEqual(b.border_color.name(), "#e0b4b4")

    def test_a_right_label_has_it_on_top_bottom_and_right(self):
        b = resolve(error=True, label=True, label_side="right").label
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 0.0))

    def test_the_last_of_two_labels_has_it_on_top_bottom_and_right(self):
        s = resolve(error=True, label=True, right_label=True)
        self.assertEqual(s.label.border_width, (1.0, 0.0, 1.0, 1.0))
        self.assertEqual(s.right_label.border_width, (1.0, 1.0, 1.0, 0.0))

    def test_a_basic_last_label_keeps_its_grey_left_border(self):
        b = resolve(error=True, label=True, right_label=True, right_basic=True).right_label
        self.assertEqual(b.border_width, (1.0, 1.0, 1.0, 1.0))
        top, right, bottom, left = b.border_colors
        self.assertEqual((top.name(), right.name(), bottom.name()), ("#e0b4b4",) * 3)
        self.assertEqual((left.red(), left.alpha()), (34, round(0.15 * 255)))

    def test_without_the_error_the_labels_have_no_border(self):
        self.assertEqual(resolve(label=True, right_label=True).label.border_width, (0.0,) * 4)
        self.assertEqual(resolve(label=True, right_label=True).right_label.border_width, (0.0,) * 4)

    def test_the_border_makes_the_label_wider_by_a_pixel_as_in_chromium(self):
        # 65.31 / 54.31 / 38.31 px in Chromium against 64.31 / 53.31 / 37.31 without it
        self.assertEqual(self.make(label="http://", error=True).label_width(), 65.0)
        self.assertEqual(self.make(label="http://").label_width(), 64.0)
        self.assertEqual(self.make(label="http://", right_label=".com",
                                   error=True).right_label_width(), 54.0)
        self.assertEqual(self.make(label_icon="search", error=True).label_width(), 38.0)
        self.assertEqual(self.make(label=".com", label_side="right", error=True).label_width(), 54.0)
        # a basic label has its border already
        self.assertEqual(self.make(label_icon="search", right_label="kg", right_label_basic=True,
                                   error=True).right_label_width(), 37.0)

    def test_the_boxes_are_chromiums(self):
        w = self.make(label="http://", right_label=".com", error=True)
        self.assertEqual(w.label_rect().getRect(), (0.0, 0.0, 65.0, 38.0))
        self.assertEqual(w.field_rect().getRect(), (65.0, 0.0, 201.0, 38.0))
        self.assertEqual(w.right_label_rect().getRect(), (266.0, 0.0, 54.0, 38.0))

    def test_the_picture_has_the_error_borders_of_chromium(self):
        w = self.make(label="http://", right_label=".com", error=True)
        img = self.picture(w)
        err = self.ERR
        self.assertEqual(self.rgb(img, 0, 19), err)          # the left border of the first label
        self.assertEqual(self.rgb(img, 30, 0), err)          # its top border
        self.assertEqual(self.rgb(img, 30, 37), err)         # its bottom border
        self.assertEqual(self.rgb(img, 64, 19), (232, 232, 232))     # no border at the seam
        self.assertEqual(self.rgb(img, 65, 19), (255, 246, 246))     # the error fill of the input
        self.assertEqual(self.rgb(img, 266, 19), (232, 232, 232))
        self.assertEqual(self.rgb(img, 300, 0), err)         # the last label's top border
        self.assertEqual(self.rgb(img, 319, 19), err)        # and its right one

    def test_a_label_on_the_right_alone(self):
        w = self.make(label=".com", label_side="right", error=True)
        img = self.picture(w)
        self.assertEqual(self.rgb(img, 230, 0), self.ERR)
        self.assertEqual(self.rgb(img, 253, 19), (232, 232, 232))
        self.assertEqual(self.rgb(img, 254, 19), self.ERR)

    def test_the_icon_label_and_the_basic_label(self):
        w = self.make(label_icon="search", right_label="kg", right_label_basic=True, error=True)
        img = self.picture(w)
        self.assertEqual(self.rgb(img, 0, 19), self.ERR)
        self.assertEqual(self.rgb(img, 37, 19), (232, 232, 232))
        self.assertEqual(self.rgb(img, 38, 19), (255, 246, 246))
        self.assertEqual(self.rgb(img, 239, 19), (222, 222, 223))     # the basic label's grey left border
        self.assertEqual(self.rgb(img, 260, 0), self.ERR)

    def test_the_text_moves_down_by_the_border(self):
        # a label's content starts at its border + padding: 12 px under its top with the border
        w = self.make(label="http://", error=True)
        plain = self.make(label="http://")
        self.assertEqual(w.style_now().label.border_width[0] + w.style_now().label.padding[0], 12.0)
        self.assertEqual(plain.style_now().label.padding[0], 11.0)
        a, b = self.picture(w), self.picture(plain)
        top = lambda img: min(y for y in range(38) for x in range(5, 60)
                              if img.pixelColor(x, y).lightness() < 150
                              and not (y in (0, 37)) and x > 1 and img.pixelColor(x, y).red() < 150)
        self.assertEqual(top(a) - top(b), 1)

    def test_the_icon_moves_with_it(self):
        w = self.make(label_icon="search", error=True)
        plain = self.make(label_icon="search")
        self.assertEqual(w.label_icon_rect().x() - plain.label_icon_rect().x(), 1.0)
        self.assertEqual(w.label_icon_rect().y() - plain.label_icon_rect().y(), 1.0)


class QIconTest(Base):
    def square(self, size, colour, dpr=1.0):
        pm = QPixmap(size, size)
        pm.fill(QColor(colour))
        pm.setDevicePixelRatio(dpr)
        return pm

    def test_a_qicon_is_a_one_em_square_label(self):
        w = self.make(label_icon=QIcon(self.square(14, "red")))
        self.assertEqual(w.label_rect().width(), 37.0)                  # 2 x 11.662 + 14
        self.assertEqual(w.label_icon_rect().getRect(), (11.662, 11.0, 14.0, 14.0))

    def test_a_qpixmap_works_like_a_qicon(self):
        a = self.make(label_icon=self.square(14, "red"))
        b = self.make(label_icon=QIcon(self.square(14, "red")))
        self.assertTrue(isinstance(a.label_icon, QIcon))
        self.assertEqual(self.picture(a), self.picture(b))

    def test_the_icon_is_drawn_in_its_own_colours_in_the_middle_of_the_label(self):
        w = self.make(label_icon=QIcon(self.square(14, "#ff0000")))
        img = self.picture(w)
        self.assertEqual(img.pixelColor(18, 19).name(), "#ff0000")
        self.assertEqual(img.pixelColor(18, 8).name(), "#e8e8e8")       # above it: the label's grey
        self.assertEqual(img.pixelColor(2, 19).name(), "#e8e8e8")

    def test_the_icon_is_painted_at_physical_pixels(self):
        # an icon drawn at 2x (28 physical px, a pixel ratio of 2) with a stroke one physical pixel
        # wide: on a 2x device the stroke stays one physical pixel wide, on a 1x one it is scaled
        pm = QPixmap(28, 28)
        pm.fill(QColor("#ff0000"))
        painter = QPainter(pm)
        painter.fillRect(10, 0, 1, 28, QColor("#0000ff"))               # one physical pixel wide
        painter.end()
        pm.setDevicePixelRatio(2.0)                                      # 28 physical = 14 logical px
        w = self.make(label_icon=QIcon(pm))
        two = self.picture(w, 2.0)
        origin = round(w.label_icon_rect().center().x() - 7) * 2          # physical x it is drawn at
        top = int(w.label_icon_rect().y() * 2) + 4
        blue = [x for x in range(origin - 4, origin + 40)
                if two.pixelColor(x, top).name() == "#0000ff"]
        self.assertEqual(len(blue), 1)
        self.assertEqual(blue[0] - origin, 10)

    def test_a_fomantic_icon_name_still_works_and_is_checked(self):
        w = self.make(label_icon="search")
        self.assertEqual(w.label_rect().width(), 37.0)
        with self.assertRaises(ValueError):
            Input(label_icon="no-such-icon")

    def test_the_icon_goes_with_a_right_label(self):
        w = self.make(label_icon=QIcon(self.square(14, "#00aa00")), right_label="kg",
                      right_label_basic=True)
        self.assertEqual(w.sizeHint(), QSize(275, 38))
        self.assertEqual(self.picture(w).pixelColor(18, 19).name(), "#00aa00")


class SetterTest(Base):
    def test_set_label_changes_the_text_in_place(self):
        w = self.make(label="http://")
        w.set_label("https://")
        built = self.make(label="https://")
        self.assertEqual((w.label_text, w.label_width()), ("https://", built.label_width()))
        self.assertGreater(w.label_width(), 64.0)
        self.assertEqual(w.field_rect().x(), w.label_width())
        self.assertEqual(w.sizeHint(), built.sizeHint())

    def test_a_label_can_be_added_and_removed(self):
        w = self.make()
        before = self.picture(w)
        self.assertEqual(w.style_now().field.radius, 4.0)
        w.set_label("http://")
        self.assertTrue(w.has_label())
        self.assertEqual((w.field_rect().x(), w.style_now().field.radius), (64.0, (0.0, 4.0, 4.0, 0.0)))
        w.set_label(None)
        self.assertEqual((w.has_label(), w.field_rect().x(), w.sizeHint().width()), (False, 0.0, 201))
        w.resize(w.sizeHint())
        self.assertEqual(self.picture(w), before)
        w.set_label("")
        self.assertFalse(w.has_label())

    def test_set_label_replaces_an_icon_and_set_label_icon_a_text(self):
        w = self.make(label_icon="search")
        w.set_label("kg")
        self.assertEqual((w.label_icon, w.label_text), (None, "kg"))
        w.set_label_icon("search")
        self.assertEqual((w.label_icon, w.label_text, w.label_width()), ("search", None, 37.0))

    def test_set_label_icon_takes_a_name_a_qicon_and_a_qpixmap(self):
        w = self.make(label="http://")
        pm = QPixmap(14, 14)
        pm.fill(QColor("#ff0000"))
        w.set_label_icon(QIcon(pm))
        self.assertEqual(w.label_width(), 37.0)
        w.resize(w.sizeHint())
        self.assertEqual(self.picture(w).pixelColor(18, 19).name(), "#ff0000")
        w.set_label_icon(pm)
        self.assertTrue(isinstance(w.label_icon, QIcon))
        w.set_label_icon("search")
        self.assertEqual(w.label_icon, "search")
        w.set_label_icon(None)
        self.assertFalse(w.has_label())

    def test_a_wrong_icon_name_raises_and_changes_nothing(self):
        w = self.make(label="http://")
        with self.assertRaises(ValueError):
            w.set_label_icon("no-such-icon")
        self.assertEqual((w.label_text, w.label_icon), ("http://", None))

    def test_set_right_label(self):
        w = self.make(label_icon="search")
        w.set_right_label("kg")
        self.assertEqual((w.has_right_label(), w.right_label_width()), (True, 37.0))
        self.assertEqual(w.sizeHint().width(), 37 + 201 + 37)
        self.assertEqual(w.style_now().field.radius, (0.0, 0.0, 0.0, 0.0))
        w.set_right_label("t")
        self.assertEqual(w.right_label_text, "t")
        w.set_right_label(None)
        self.assertEqual((w.has_right_label(), w.sizeHint().width()), (False, 37 + 201))
        self.assertEqual(w.style_now().field.radius, (0.0, 4.0, 4.0, 0.0))

    def test_a_right_label_goes_with_a_left_one(self):
        w = self.make(label="kg", label_side="right")
        with self.assertRaises(ValueError):
            w.set_right_label("x")

    def test_the_picture_follows_the_new_label(self):
        w = self.make(label="http://", right_label=".com")
        w.set_label_icon("search")
        w.set_right_label("kg")
        w.resize(w.sizeHint())
        w.parentWidget().resize(w.size())
        built = self.make(label_icon="search", right_label="kg")
        self.assertEqual(self.picture(w), self.picture(built))

    def test_a_fluid_input_keeps_its_width_and_gives_the_field_the_rest(self):
        host = QWidget()
        self.addCleanup(qt_driver.dispose, host)
        w = Input(label="http://", fluid=True, parent=host)
        w.resize(400, 38)
        w.set_right_label(".com")
        self.assertEqual((w.width(), w.field_rect().width()), (400, 400 - 64 - 53))
        w.set_label(None)
        self.assertEqual(w.field_rect().width(), 400 - 53)

    def test_the_error_border_follows_the_labels_that_come(self):
        w = self.make(error=True)
        w.set_label("http://")
        self.assertEqual(w.label_width(), 65.0)
        self.assertEqual(w.style_now().label.border_width, (1.0, 0.0, 1.0, 1.0))

    def test_the_size_hint_change_reaches_the_layout(self):
        from PySide6.QtWidgets import QVBoxLayout
        host = QWidget()
        self.addCleanup(qt_driver.dispose, host)
        lay = QVBoxLayout(host)
        w = Input(parent=host)
        lay.addWidget(w)
        host.show()
        QApplication.processEvents()
        before = lay.sizeHint().width()
        w.set_label("http://")
        QApplication.processEvents()
        self.assertEqual(lay.sizeHint().width(), before + 64)


class ApiTest(Base):
    def test_a_label_holds_text_or_an_icon(self):
        with self.assertRaises(ValueError):
            Input(label="a", label_icon=QIcon())

    def test_a_right_label_goes_with_a_left_one(self):
        with self.assertRaises(ValueError):
            Input(label="kg", label_side="right", right_label="x")


if __name__ == "__main__":
    unittest.main()

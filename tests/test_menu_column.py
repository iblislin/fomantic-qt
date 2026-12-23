# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.menu: a vertical menu as the column of tabs of an application (issue #33)."""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtCore import QRect
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from fomantic_qt import _box, menu
from fomantic_qt._box import text_width
from fomantic_qt.menu import ItemSpec, Menu
from tests.test_partial_repaint import SCALES, Base, regions, render

VERTICAL = ("vertical", "vertical-tabular")


def column(items=("General", "Audio", "Advanced"), variant="vertical-tabular", active=1, **kw):
    m = Menu(items, variant, active, **kw)
    m.resize(m.sizeHint())
    return m


def scenes() -> dict:
    """name -> a function that makes a menu at its size, one for each thing an item can hold."""
    icons = (ItemSpec("General", "home"), ItemSpec("Audio gjpqy", "inbox"), "Advanced")
    return {
        "icons": lambda: column(icons),
        "icons left": lambda: column(icons, "vertical", icon_side="left"),
        "content width": lambda: column(icons, "vertical", width="content"),
        "layout width": lambda: column(icons, width=None),
    }


class IconTest(Base):
    ITEMS = (ItemSpec("General", "home"), "Audio")

    def test_the_icon_floats_right_as_in_menu_css(self):
        for variant, left, right in (("vertical", 16.0, 16.0), ("vertical-tabular", 21.0, 20.0)):
            m = self.track(column(self.ITEMS, variant))
            it, plain = m.layout().items
            self.assertEqual((it.icon.right(), it.icon.width()),
                             (it.rect.right() - right, 16.515625), variant)
            self.assertEqual((it.icon.top(), it.icon.height()), (it.text_top, 14.0))
            self.assertEqual(it.text_x, it.rect.x() + left)
            self.assertIsNone(plain.icon)
            self.assertEqual(it.rect.height(), plain.rect.height())

    def test_the_icon_can_be_before_the_text(self):
        for variant in VERTICAL:
            m = self.track(column(self.ITEMS, variant, icon_side="left"))
            with_icon, plain = m.layout().items
            self.assertEqual(with_icon.icon.x(), plain.text_x)
            self.assertEqual(with_icon.text_x, plain.text_x + 16.515625 + 7.0)

    def test_an_unknown_side_is_refused(self):
        with self.assertRaises(ValueError):
            Menu(self.ITEMS, "vertical", icon_side="top")


class WidthTest(Base):
    ITEMS = ("A", "All illi illi illi", "Middle")

    def test_the_default_is_menu_css(self):
        for variant in VERTICAL:
            m = self.track(column(self.ITEMS, variant))
            m.resize(500, 300)
            self.assertEqual(m.layout().box.width(), 210.0)
            self.assertEqual(m.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Preferred)

    def test_content_is_the_widest_item_and_does_not_move_with_the_selection(self):
        bold = text_width("All illi illi illi", 14, 700)
        plain = text_width("All illi illi illi", 14, 400)
        self.assertGreater(bold, plain + 1)
        for variant, width in (("vertical", 1 + 16 + plain + 16 + 1),
                               ("vertical-tabular", 1 + 20 + bold + 20 - 1 + 1)):
            m = self.track(column(self.ITEMS, variant, None, width="content"))
            for active in (None, 0, 1, 2):
                m.set_active_index(active)
                self.assertAlmostEqual(m.layout().box.width(), width, 6, (variant, active))
                self.assertEqual(m.sizeHint().width(), round(width + 2 * m.margins[1]))

    def test_an_icon_counts(self):
        a = self.track(column(("Text",), width="content", active=0))
        b = self.track(column((ItemSpec("Text", "home"),), width="content", active=0))
        self.assertAlmostEqual(b.natural_width() - a.natural_width(), 16.515625 + 7.0, 6)

    def test_none_follows_the_layout_and_never_cuts_an_item(self):
        host = self.track(QWidget())
        m = Menu(self.ITEMS, "vertical-tabular", 1, width=None)
        row = QVBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(m)
        for width in (320, 260):
            host.resize(width, 300)
            host.show()
            self.spin()
            self.assertEqual((m.width(), m.layout().box.width()), (width, float(width)))
            self.assertEqual(m.item_rect(1).right(), float(width))
        self.assertEqual(m.minimumSizeHint().width(), round(m.natural_width()))
        self.assertLess(m.natural_width(), 200.0)

    def test_a_number_is_the_width(self):
        m = self.track(column(self.ITEMS, width=180))
        self.assertEqual((m.sizeHint().width(), m.layout().box.width()), (180, 180.0))

    def test_the_last_item_of_a_compact_menu_has_the_corners_of_menu_css(self):
        m = self.track(column(self.ITEMS, "vertical", 0, width="content"))
        self.assertEqual(m.item_style(2).radius, (0.0, 4.0, 4.0, 0.0))
        self.assertEqual(m.item_style(0).radius, (4.0, 4.0, 0.0, 0.0))
        t = self.track(column(self.ITEMS, active=2, width="content"))
        self.assertEqual(t.item_style(2).radius, (4.0, 0.0, 0.0, 4.0))

    def test_what_is_no_width_is_refused(self):
        for variant, width in (("vertical", "wide"), ("menu", "content"), ("tabular", None)):
            with self.assertRaises(ValueError):
                Menu(self.ITEMS, variant, width=width)


class PaintCostTest(Base):
    def test_a_part_shows_the_same_pixels(self):
        for name, make in scenes().items():
            m = self.track(make())
            for scale in SCALES:
                for region in regions(m, 24):
                    part = render(m, scale, region)
                    with mock.patch.object(_box.Exposed, "meets", lambda *a: True), \
                            mock.patch.object(_box.Exposed, "within", lambda *a: False):
                        everything = render(m, scale, region)
                    with self.subTest(scene=name, scale=scale, part=[r.getRect() for r in region]):
                        self.assertTrue(part == everything)

    def test_only_the_items_under_the_part_are_drawn(self):
        m = self.track(column([f"Item {i}" for i in range(40)]))
        with mock.patch.object(menu, "draw_text", wraps=menu.draw_text) as drawn:
            render(m, 1.0)
            self.assertEqual(drawn.call_count, 40)          # the control
            drawn.reset_mock()
            c = m.item_rect(20).center().toPoint()
            render(m, 1.0, QRegion(QRect(c.x() - 20, c.y() - 3, 40, 7)))
            self.assertEqual(drawn.call_count, 1)


class LayoutCostTest(Base):
    def test_the_second_question_costs_nothing(self):
        for name, make in scenes().items():
            m = self.track(make())

            def ask():
                return m.sizeHint(), m.minimumSizeHint(), m.item_rect(1)
            first = ask()
            with mock.patch.object(menu, "colour") as colour, \
                    mock.patch.object(_box, "font_text_width") as measured:
                self.assertEqual(ask(), first, name)
                self.assertEqual((colour.call_count, measured.call_count), (0, 0), name)


if __name__ == "__main__":
    unittest.main()

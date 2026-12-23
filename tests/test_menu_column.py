# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.menu: a vertical menu as the column of tabs of an application (issue #33)."""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QRegion
from PySide6.QtTest import QTest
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
        "groups": lambda: column(GROUPS, "vertical", 2),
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


GROUPS = ("Status", ItemSpec("Settings", header=True), "Audio", "Model",
          ItemSpec("About", header=True), "Licence")


class GroupTest(Base):
    def test_a_header_is_a_bold_item_that_no_click_reaches(self):
        for variant in VERTICAL:
            m = self.track(column(GROUPS, variant, 0))
            self.assertEqual([m.item_style(i).weight for i in (1, 2)], [700, 400])
            self.assertEqual([it.rect.height() for it in m.layout().items],
                             [m.item_rect(0).height()] * 6)
            clicks = []
            m.itemClicked.connect(clicks.append)
            m.clicked.connect(clicks.append)
            for i in (1, 2):
                QTest.mouseClick(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                                 m.item_rect(i).center().toPoint())
            self.assertEqual(clicks, [2, 2])            # item 2 on both signals, the header never

    def test_only_a_tabular_header_has_a_hover_style(self):
        for variant, changes in (("vertical", False), ("vertical-tabular", True)):
            rest, hover = (menu.resolve_item(variant, 1, 3, state=s, header=True)
                           for s in ("default", "hover"))
            self.assertEqual(rest != hover, changes, variant)

    def test_a_header_is_never_active(self):
        m = self.track(column(GROUPS, active=0))
        with self.assertRaises(ValueError):
            m.set_active_index(1)
        self.assertEqual(m.active_index(), 0)
        with self.assertRaises(ValueError):
            Menu(GROUPS, "vertical", 1)
        with self.assertRaises(ValueError):
            Menu(GROUPS)                                # a horizontal menu

    def test_a_hidden_item_is_as_if_it_was_not_there(self):
        for variant in (*VERTICAL, "menu", "tabular", "secondary-pointing"):
            for gone in range(3):
                names = ["One", "Two", "Three"]
                m = self.track(column(names, variant, None))
                m.set_item_hidden(gone)
                rest = self.track(column([n for i, n in enumerate(names) if i != gone], variant,
                                         None))
                self.assertEqual(m.sizeHint(), rest.sizeHint(), (variant, gone))
                m.resize(m.sizeHint())
                self.assertTrue(render(m, 1.25) == render(rest, 1.25), (variant, gone))
                self.assertTrue(m.item_rect(gone).isEmpty())
                self.assertNotIn(f"m{gone + 1}", menu.measure(m)["parts"])
                m.set_item_hidden(gone, False)
                self.assertFalse(m.is_item_hidden(gone))
                self.assertEqual(m.item_rect(gone),
                                 self.track(column(names, variant, None)).item_rect(gone))

    def test_a_header_goes_with_the_last_item_of_its_group(self):
        m = self.track(column(GROUPS, active=0))
        m.set_item_hidden(2)
        self.assertFalse(m.is_item_hidden(1))
        m.set_item_hidden(3)
        self.assertEqual([m.is_item_hidden(i) for i in range(6)],
                         [False, True, True, True, False, False])
        m.set_item_hidden(3, False)
        self.assertFalse(m.is_item_hidden(1))
        lone = self.track(column(("One", ItemSpec("Nothing under it", header=True)), active=0))
        self.assertFalse(lone.is_item_hidden(1))

    def test_all_items_can_be_hidden(self):
        for variant in ("vertical", "menu"):
            m = self.track(column(("One", "Two"), variant, None))
            m.set_item_hidden(0)
            m.set_item_hidden(1)
            render(m, 1.0)
            self.assertEqual(m.sizeHint().height(), round(40 + m.margins[0] + m.margins[2]))

    def test_the_pointer_leaves_an_item_that_is_hidden(self):
        m = self.track(column(("One", "Two")))
        QTest.mousePress(m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         m.item_rect(0).center().toPoint())
        self.assertEqual(m.state(), "pressed-1")
        m.set_item_hidden(0)
        self.assertEqual((m.state(), m.hover_index()), ("default", -1))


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

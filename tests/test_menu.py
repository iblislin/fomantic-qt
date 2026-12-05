# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.menu: the cascade, the layout and the behaviour of `.ui.menu`.

The numbers in LayoutTest are what Chromium lays out for the harness's menu
markup (read from the reference gallery); the harness compares the widget with
the browser, these pin the model without a browser.
"""

import unittest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fomantic_qt import menu
from fomantic_qt.menu import ItemSpec, Menu, resolve_item, resolve_root
from harness import qt_driver

ITEMS = [ItemSpec("Home", "home"), "Messages", "Friends"]
PLAIN = ["One", "Two", "Three"]
QColorFormat = QColor.NameFormat.HexArgb


def _alpha(c):
    return round(c.alphaF(), 2)


class CascadeTest(unittest.TestCase):
    def test_horizontal_item_states(self):
        base = resolve_item("menu", 0, 3)
        self.assertEqual(base.radius, (4.0, 0.0, 0.0, 4.0))   # only the first item
        self.assertEqual(resolve_item("menu", 1, 3).radius, (0.0,) * 4)
        self.assertEqual(base.divider, "right")
        self.assertEqual(_alpha(base.background), 0.0)
        hover = resolve_item("menu", 0, 3, state="hover")
        self.assertEqual((_alpha(hover.background), _alpha(hover.color)), (0.03, 0.95))
        active = resolve_item("menu", 1, 3, active=True)
        self.assertEqual((_alpha(active.background), _alpha(active.color)), (0.05, 0.95))
        # an active item stays active under the pointer (`.active.item:hover`)
        both = resolve_item("menu", 1, 3, active=True, state="hover")
        self.assertEqual(_alpha(both.background), 0.05)

    def test_vertical_item_corners_and_dividers(self):
        radii = [resolve_item("vertical", i, 3).radius for i in range(3)]
        self.assertEqual(radii, [(4.0, 4.0, 0.0, 0.0), (0.0,) * 4, (0.0, 0.0, 4.0, 4.0)])
        self.assertEqual([resolve_item("vertical", i, 3).divider for i in range(3)],
                         [None, "top", "top"])
        # `.active.item { border-radius: 0 }` is undone for the first and last item
        self.assertEqual(resolve_item("vertical", 0, 3, active=True).radius,
                         (4.0, 4.0, 0.0, 0.0))

    def test_tabular_active_tab(self):
        tab = resolve_item("tabular", 1, 3)
        active = resolve_item("tabular", 1, 3, active=True)
        self.assertEqual(tab.border, (2.0, 1.0, 0.0, 1.0))
        self.assertEqual(active.border, (1.0, 1.0, 0.0, 1.0))
        self.assertEqual(active.margin, (0.0, 0.0, -1.0, 0.0))      # overlaps the menu's rule
        self.assertEqual(active.radius, (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(active.weight, 700)
        self.assertEqual(active.background.name(), "#ffffff")
        self.assertEqual({c.name() for c in active.border_colors}, {"#d4d4d5"})
        # a resting tab's borders are transparent, but for `border-bottom: none`,
        # whose colour is currentColor (None)
        self.assertEqual([c is None for c in tab.border_colors], [False, False, True, False])
        self.assertEqual(_alpha(tab.border_colors[0]), 0.0)
        self.assertEqual(_alpha(resolve_item("tabular", 1, 3, state="hover").color), 0.8)

    def test_vertical_tabular_active_tab_reaches_over_the_menu_border(self):
        active = resolve_item("vertical-tabular", 1, 3, active=True)
        self.assertEqual(active.margin, (0.0, -1.0, 0.0, 0.0))
        self.assertEqual(active.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual(resolve_item("vertical-tabular", 0, 3).radius, (4.0, 4.0, 0.0, 0.0))
        self.assertEqual(resolve_root("vertical-tabular").border, (0.0, 1.0, 0.0, 0.0))

    def test_secondary_pointing_states(self):
        pressed = resolve_item("secondary-pointing", 0, 3, state="pressed")
        # `a.item:active { border-color: ... }` sets every side
        self.assertEqual({c.name(QColorFormat) for c in pressed.border_colors},
                         {"#26222426"})
        active = resolve_item("secondary-pointing", 1, 3, active=True)
        self.assertEqual(active.border_colors, (None,) * 4)           # currentColor
        self.assertEqual((active.weight, active.margin), (700, (0.0, 0.0, -2.0, 0.0)))
        self.assertEqual(resolve_root("secondary-pointing").border, (0.0, 0.0, 2.0, 0.0))

    def test_unknown_variant_and_state(self):
        with self.assertRaises(ValueError):
            resolve_item("nope", 0, 1)
        with self.assertRaises(ValueError):
            resolve_item("menu", 0, 1, state="focus")


class LayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def layout(self, variant, items, active=1, width=368):
        specs = [i if isinstance(i, ItemSpec) else ItemSpec(i) for i in items]
        return menu.layout(variant, specs, active, width, (0.0,) * 4)

    def test_horizontal_menu_with_an_icon_item(self):
        lay = self.layout("menu", ITEMS)
        self.assertEqual((lay.box.width(), lay.box.height()), (368.0, 42.0))
        first = lay.items[0].rect
        self.assertEqual((first.x(), first.y(), first.width(), first.height()),
                         (1.0, 1.0, 91.515625, 40.0))
        self.assertEqual(menu.icon_box_width(), 16.515625)
        self.assertEqual(lay.items[0].icon.height(), 14.0)

    def test_tabular_menu_is_one_pixel_taller_than_its_tabs(self):
        lay = self.layout("tabular", ["Tab One", "Tab Two", "Tab Three"])
        self.assertEqual(lay.box.height(), 43.0)
        # the active tab's `margin-bottom: -1px` makes it stretch one pixel further
        self.assertEqual([it.rect.height() for it in lay.items], [42.0, 43.0, 42.0])

    def test_secondary_pointing_menu_underlines_over_the_menu_border(self):
        lay = self.layout("secondary-pointing", ["Home", "Messages", "Friends"])
        self.assertEqual(lay.box.height(), 40.0)
        self.assertEqual([(it.rect.y(), it.rect.height()) for it in lay.items],
                         [(0.0, 40.0)] * 3)

    def test_vertical_tabular_menu(self):
        lay = self.layout("vertical-tabular", ["General", "Audio", "Advanced"])
        self.assertEqual((lay.box.width(), lay.box.height()), (210.0, 126.0))
        self.assertEqual([it.rect.width() for it in lay.items], [209.0, 210.0, 209.0])
        self.assertEqual([it.rect.height() for it in lay.items], [42.0] * 3)

    def test_vertical_menu_is_fifteen_rem_wide(self):
        lay = self.layout("vertical", PLAIN)
        self.assertEqual((lay.box.width(), lay.box.height()), (210.0, 122.0))

    def test_an_active_tab_is_measured_in_bold(self):
        from fomantic_qt._box import text_width
        plain = self.layout("tabular", ["Tab Two"], active=None).items[0].rect.width()
        bold = self.layout("tabular", ["Tab Two"], active=0).items[0].rect.width()
        # 20 px padding and a 1 px border on each side, around the text
        self.assertEqual(plain, 42.0 + text_width("Tab Two", 14, 400))
        self.assertEqual(bold, 42.0 + text_width("Tab Two", 14, 700))


class WidgetTest(unittest.TestCase):
    def setUp(self):
        self.app = qt_driver.app()
        self.m = Menu(PLAIN, "vertical-tabular", active=1)
        self.m.resize(self.m.sizeHint())
        self.m.show()
        self.app.processEvents()
        self.clicks = []
        self.m.itemClicked.connect(self.clicks.append)

    def tearDown(self):
        QTest.mouseMove(self.m, QPoint(self.m.width() - 1, self.m.height() - 1))
        self.m.close()
        self.m.deleteLater()

    def centre(self, i):
        c = self.m.item_rect(i).center()
        return QPoint(round(c.x()), round(c.y()))

    def test_starts_at_rest_and_is_not_focusable(self):
        self.assertEqual(self.m.state(), "default")
        self.assertEqual(self.m.focusPolicy(), Qt.FocusPolicy.NoFocus)
        QTest.mouseClick(self.m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         self.centre(0))
        self.assertIsNone(QApplication.focusWidget())

    def test_hover_follows_the_pointer_over_items(self):
        QTest.mouseMove(self.m, self.centre(2))
        self.app.processEvents()
        self.assertEqual((self.m.state(), self.m.hover_index()), ("hover-3", 2))
        QTest.mouseMove(self.m, self.centre(0))
        self.app.processEvents()
        self.assertEqual(self.m.state(), "hover-1")

    def test_a_click_is_reported_but_does_not_activate(self):
        QTest.mouseMove(self.m, self.centre(2))
        QTest.mouseClick(self.m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         self.centre(2))
        self.assertEqual(self.clicks, [2])
        self.assertEqual(self.m.active_index(), 1)  # Fomantic's menu is CSS only

    def test_a_press_released_on_another_item_is_not_a_click(self):
        QTest.mouseMove(self.m, self.centre(0))
        QTest.mousePress(self.m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         self.centre(0))
        self.assertEqual(self.m.state(), "pressed-1")
        QTest.mouseRelease(self.m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           self.centre(2))
        self.assertEqual(self.clicks, [])

    def test_set_active_index_restyles_and_relayouts(self):
        before = self.m.item_rect(0).height()
        self.m.set_active_index(0)
        self.assertEqual(self.m.active_index(), 0)
        self.assertEqual(self.m.item_style(0).weight, 700)
        self.assertEqual(self.m.item_style(1).weight, 400)
        self.assertEqual(self.m.item_rect(0).height(), before)
        # no transition is started by changing the active item itself
        self.assertEqual(self.m.item_style(0).background.name(), "#ffffff")
        self.assertEqual(self.m._bg[0].value.name(), "#ffffff")

    def test_leave_clears_the_hover(self):
        QTest.mouseMove(self.m, self.centre(1))
        self.app.processEvents()
        QApplication.sendEvent(self.m, QEvent(QEvent.Type.Leave))
        self.assertEqual(self.m.state(), "default")

    def test_synthetic_move_sets_hover(self):
        pos = QPointF(self.m.item_rect(1).center())
        QApplication.sendEvent(self.m, QMouseEvent(
            QEvent.Type.MouseMove, pos, self.m.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        self.assertEqual(self.m.hover_index(), 1)


class ConstructionTest(unittest.TestCase):
    def setUp(self):
        qt_driver.app()

    def test_icon_needs_a_mapped_phosphor_glyph(self):
        with self.assertRaises(ValueError):
            Menu([ItemSpec("x", "no-such-icon")])

    def test_icon_items_are_only_ported_for_horizontal_menus(self):
        m = Menu([ItemSpec("Home", "home")], "vertical")
        with self.assertRaises(ValueError):
            m.layout()

    def test_needs_an_item_and_a_known_variant(self):
        with self.assertRaises(ValueError):
            Menu([])
        with self.assertRaises(ValueError):
            Menu(PLAIN, "nope")


if __name__ == "__main__":
    unittest.main()

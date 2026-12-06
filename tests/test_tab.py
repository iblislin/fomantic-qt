# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.tab and the menu's `attached` tabular variant."""

import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from fomantic_qt import menu, tab
from harness import qt_driver
from tests.qt_cleanup import QtCleanup

TABS = (("One", "first pane"), ("Two", "second pane"), ("Three", "third pane"))


def make():
    qt_driver.app()
    w = tab.Tab(TABS, width=368)
    w.resize(w.sizeHint())
    return w


class AttachedMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_attached_tabular_root_has_top_radii_only(self):
        self.assertEqual(menu.resolve_root("tabular").radius, 0.0)
        self.assertEqual(menu.resolve_root("tabular", attached=True).radius,
                         (4.0, 4.0, 0.0, 0.0))

    def test_attached_first_item_loses_its_bottom_left_radius(self):
        plain = menu.resolve_item("tabular", 0, 3)
        attached = menu.resolve_item("tabular", 0, 3, attached=True)
        self.assertEqual(plain.radius, (4.0, 0.0, 0.0, 4.0))
        self.assertEqual(attached.radius, (4.0, 0.0, 0.0, 0.0))
        # `.tabular.menu .active.item { border-radius: r r 0 0 !important }` wins either way
        self.assertEqual(menu.resolve_item("tabular", 0, 3, True, attached=True).radius,
                         (4.0, 4.0, 0.0, 0.0))

    def test_only_a_tabular_menu_can_be_attached(self):
        with self.assertRaises(ValueError):
            menu.resolve_root("menu", attached=True)
        with self.assertRaises(ValueError):
            menu.resolve_item("vertical", 0, 3, attached=True)

    def test_a_plain_menu_is_unchanged_by_the_new_argument(self):
        w = menu.Menu(["a", "b"], "tabular", active=0)
        self.assertFalse(w.attached)
        self.assertEqual(w.root_style().radius, 0.0)

    def test_active_index_jumps_by_default_and_fades_when_asked(self):
        w = menu.Menu(["a", "b"], "tabular", active=0)
        w.set_active_index(1)
        self.assertEqual(w._bg[1].value.alpha(), 255)             # snapped to white
        self.assertEqual(w._bg[1].anim.state().name, "Stopped")
        w2 = menu.Menu(["a", "b"], "tabular", active=0)
        w2.set_active_index(1, animate=True)
        self.assertEqual(w2._bg[1].anim.state().name, "Running")  # fading in
        self.assertEqual(w2._bg[1].value.alpha(), 0)              # not yet


class TabWidget(QtCleanup):
    def build(self):
        return self.shown(make())

    def test_a_click_on_an_item_shows_its_pane_and_activates_it(self):
        w = self.build()
        c = w.menu.item_rect(2).center()
        QTest.mouseClick(w.menu, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(c.x()), round(c.y())))
        self.assertEqual((w.active_index(), w.menu.active_index()), (2, 2))
        self.assertEqual(w.state(), "tab-3-hover-3")

    def test_clicks_on_the_menu_and_on_the_pane_are_both_counted_once(self):
        w = self.build()
        seen = []
        w.clicked.connect(lambda: seen.append(1))
        c = w.menu.item_rect(1).center()
        QTest.mouseClick(w.menu, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(c.x()), round(c.y())))
        p = w.pane_rect().center()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(p.x()), round(p.y())))
        self.assertEqual(len(seen), 2)
        self.assertEqual(w.active_index(), 1)   # the pane click changed nothing

    def test_not_focusable(self):
        w = self.build()
        self.assertEqual(w.focusPolicy(), Qt.FocusPolicy.NoFocus)
        self.assertEqual(w.menu.focusPolicy(), Qt.FocusPolicy.NoFocus)

    def test_pane_is_a_bottom_attached_segment(self):
        b = tab.pane_box()
        self.assertEqual(b.border_width, (0.0, 1.0, 1.0, 1.0))   # no top border
        self.assertEqual(b.radius, (0.0, 0.0, 4.0, 4.0))
        self.assertEqual(tab.pane_height(), 14 + 20 + 14 + 1)
        self.assertEqual(len(b.shadows), 1)
        self.assertEqual((b.shadows[0].y, b.shadows[0].blur, b.shadows[0].spread), (2, 1, -1))

    def test_pane_sits_under_the_menu(self):
        menu_rect, pane_rect, box = tab.layout(43.0, 368.0)
        self.assertEqual(pane_rect.top(), menu_rect.bottom())
        self.assertEqual(box.height(), 43.0 + tab.pane_height())

    def test_state_names(self):
        w = self.build()
        self.assertEqual(w.state(), "default")
        w.set_active(1)
        self.assertEqual(w.state(), "tab-2")


if __name__ == "__main__":
    unittest.main()

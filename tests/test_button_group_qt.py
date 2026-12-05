# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button_group: the Qt-side behaviour Fomantic does not define.

Fomantic's `.ui.buttons` is CSS only: no module selects a member. The
selection model here (one active member; a click selects; Left/Right move the
selection, wrapping like Fomantic's radio keydown; the group is ONE tab stop)
is the project's decision (deviations.yaml `button-group-selection`), so tier 4
skips the `active` key and these tests are what pin it down.
"""

import unittest

from harness import qt_driver


def _group(active=1):
    from fomantic_qt.button_group import ButtonGroup
    qt_driver.app()
    g = ButtonGroup(["One", "Two", "Three"], active=active)
    g.resize(g.sizeHint())
    g.show()
    qt_driver.app().processEvents()
    return g


def _press(w, key):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.keyClick(w, getattr(Qt.Key, f"Key_{key}"))
    qt_driver.app().processEvents()


class ActiveStyleTest(unittest.TestCase):
    def test_active_member_style(self):
        from fomantic_qt.button import resolve_style
        for state in ("default", "hover", "focus"):
            with self.subTest(state=state):
                s = resolve_style("default", state, active=True)
                self.assertEqual(s.background.name(), "#c0c1c2")
                self.assertAlmostEqual(s.color.alphaF(), 0.95, places=2)
        pressed = resolve_style("default", "active", active=True)
        self.assertEqual(pressed.background.name(), "#c0c1c2")
        self.assertAlmostEqual(pressed.color.alphaF(), 0.9, places=2)

    def test_inactive_is_unchanged(self):
        from fomantic_qt.button import resolve_style
        self.assertEqual(resolve_style("default", "default").background.name(), "#e0e1e2")


class GroupTest(unittest.TestCase):
    def setUp(self):
        self.g = _group()
        self.clicks, self.changes = [], []
        self.g.clicked.connect(self.clicks.append)
        self.g.activeChanged.connect(self.changes.append)

    def tearDown(self):
        self.g.close()
        self.g.deleteLater()

    def test_segmented_corners(self):
        self.assertEqual([m.corners for m in self.g.members()],
                         [(True, False, False, True), (False, False, False, False),
                          (False, True, True, False)])

    def test_one_tab_stop(self):
        from PySide6.QtCore import Qt
        self.assertTrue(self.g.focusPolicy() & Qt.FocusPolicy.TabFocus)
        self.assertEqual({m.focusPolicy() for m in self.g.members()},
                         {Qt.FocusPolicy.NoFocus})

    def test_left_right_move_and_wrap_without_a_click(self):
        self.g.setFocus()
        _press(self.g, "Right")
        self.assertEqual(self.g.active_index(), 2)
        _press(self.g, "Right")
        self.assertEqual(self.g.active_index(), 0)
        _press(self.g, "Left")
        self.assertEqual(self.g.active_index(), 2)
        self.assertEqual(self.changes, [2, 0, 2])
        self.assertEqual(self.clicks, [])
        self.assertEqual([m.active for m in self.g.members()], [False, False, True])

    def test_click_selects_and_focuses_the_group(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        m0 = self.g.members()[0]
        QTest.mouseClick(m0, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(5, m0.height() // 2))
        qt_driver.app().processEvents()
        self.assertEqual(self.g.active_index(), 0)
        self.assertEqual(self.clicks, [0])
        self.assertTrue(self.g.hasFocus())

    def test_space_and_enter_activate_the_active_member(self):
        self.g.setFocus()
        _press(self.g, "Space")
        _press(self.g, "Return")
        self.assertEqual(self.clicks, [1, 1])
        self.assertEqual(self.g.active_index(), 1)


if __name__ == "__main__":
    unittest.main()

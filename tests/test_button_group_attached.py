# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.button_group: `attached="top"` (`ui N top attached buttons`, button.css 2.9.4) and
members keyed by a value rather than an index. The index API (``active``, ``activeChanged``,
``clicked``, ``set_active_index``) keeps working."""

import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QSizePolicy

from fomantic_qt.button_group import ButtonGroup
from harness import qt_driver


def _group(*args, **kw):
    qt_driver.app()
    g = ButtonGroup(*args, **kw)
    g.resize(g.sizeHint())
    return g


class ValueKeyedTest(unittest.TestCase):
    OPTIONS = [("a", "Alpha"), ("b", "Beta"), ("g", "Gamma")]

    def test_members_are_labelled_by_the_pair_and_keyed_by_its_value(self):
        g = _group(self.OPTIONS, value="b")
        self.assertEqual([m.text() for m in g.members()], ["Alpha", "Beta", "Gamma"])
        self.assertEqual(g.values(), ["a", "b", "g"])
        self.assertEqual(g.value(), "b")
        self.assertEqual(g.active_index(), 1)

    def test_the_first_member_is_active_without_a_value(self):
        self.assertEqual(_group(self.OPTIONS).value(), "a")

    def test_set_value_moves_the_selection_and_emits_both_signals(self):
        g = _group(self.OPTIONS)
        by_value, by_index = [], []
        g.valueChanged.connect(by_value.append)
        g.activeChanged.connect(by_index.append)
        g.set_value("g")
        self.assertEqual((g.value(), g.active_index()), ("g", 2))
        self.assertEqual((by_value, by_index), (["g"], [2]))
        g.set_value("g")                       # no change, no signal
        self.assertEqual(by_value, ["g"])

    def test_the_index_api_moves_the_value(self):
        g = _group(self.OPTIONS)
        seen = []
        g.valueChanged.connect(seen.append)
        g.set_active_index(1)
        self.assertEqual((g.value(), seen), ("b", ["b"]))

    def test_an_unknown_value_is_ignored(self):
        g = _group(self.OPTIONS, value="b")
        g.set_value("nope")
        self.assertEqual(g.value(), "b")

    def test_plain_labels_are_keyed_by_their_index(self):
        g = _group(["One", "Two"], active=1)
        self.assertEqual((g.values(), g.value()), ([0, 1], 1))

    def test_a_click_emits_clicked_with_the_index_and_valueChanged_with_the_value(self):
        g = _group(self.OPTIONS)
        g.show()
        clicks, values = [], []
        g.clicked.connect(clicks.append)
        g.valueChanged.connect(values.append)
        m = g.members()[2]
        QTest.mouseClick(m, Qt.MouseButton.LeftButton, pos=m.rect().center())
        g.close()
        self.assertEqual((clicks, values), ([2], ["g"]))

    def test_keys_must_be_unique_and_value_must_be_known_at_construction(self):
        with self.assertRaises(ValueError):
            ButtonGroup([("a", "A"), ("a", "B")])
        with self.assertRaises(ValueError):
            ButtonGroup([("a", "A"), ("b", "B")], value="zzz")


class AttachedTest(unittest.TestCase):
    def test_top_attached_rounds_only_the_outer_top_corners(self):
        g = _group(["One", "Two", "Three"], attached="top")
        self.assertEqual([m.corners for m in g.members()],
                         [(True, False, False, False), (False, False, False, False),
                          (False, True, False, False)])

    def test_a_single_member_rounds_both_top_corners(self):
        g = _group(["Only"], attached="top")
        self.assertEqual(g.members()[0].corners, (True, True, False, False))

    def test_the_group_takes_the_width_it_is_given_in_equal_shares(self):
        g = _group(["One", "Two", "Three"], attached="top")
        g.resize(300, 36)
        g.show()
        qt_driver.app().processEvents()
        widths = [m.width() for m in g.members()]
        g.close()
        self.assertEqual(sum(widths), 300)
        self.assertLessEqual(max(widths) - min(widths), 1)

    def test_the_policy_expands_horizontally_and_the_height_is_a_button(self):
        g = _group(["One", "Two"], attached="top")
        self.assertEqual(g.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Expanding)
        self.assertEqual(g.sizeHint().height(), 36)

    def test_the_default_group_is_unchanged(self):
        g = _group(["One", "Two", "Three"])
        self.assertEqual([m.corners for m in g.members()],
                         [(True, False, False, True), (False, False, False, False),
                          (False, True, True, False)])
        self.assertNotEqual(g.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Expanding)

    def test_other_attachments_are_refused(self):
        for bad in ("bottom", "left", "sideways"):
            with self.subTest(attached=bad), self.assertRaises(ValueError):
                ButtonGroup(["a"], attached=bad)

    def test_selection_and_keys_work_when_attached(self):
        g = _group([("a", "A"), ("b", "B")], attached="top")
        g.show()
        g.setFocus()
        QTest.keyClick(g, Qt.Key.Key_Right)
        g.close()
        self.assertEqual(g.value(), "b")


if __name__ == "__main__":
    unittest.main()

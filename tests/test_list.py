# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt.list: `.ui.list` variants flattened from list.css 2.9.4."""

import unittest

from PySide6.QtCore import QPointF

from fomantic_qt import list as lst
from fomantic_qt._css import css_colour as rgba


class ListStyleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_plain_items_pad_between_items_only(self):
        pads = [lst.resolve_item("plain", i, 3).padding for i in range(3)]
        self.assertEqual(pads, [(0.0, 0.0, 3.0, 0.0), (3.0, 0.0, 3.0, 0.0),
                                (3.0, 0.0, 0.0, 0.0)])
        self.assertEqual(lst.resolve_item("plain", 0, 3).line_height, 16.0)

    def test_relaxed_doubles_the_padding_between_items(self):
        pads = [lst.resolve_item("relaxed", i, 3).padding for i in range(3)]
        self.assertEqual([(p[0], p[2]) for p in pads], [(0.0, 6.0), (6.0, 6.0), (6.0, 0.0)])

    def test_divided_rules_start_at_the_second_item(self):
        rules = [lst.resolve_item("divided", i, 3).border_top for i in range(3)]
        self.assertEqual(rules, [0.0, 1.0, 1.0])
        self.assertEqual(rgba(lst.resolve_item("divided", 1, 3).border_colour),
                         "rgba(34, 36, 38, 0.15)")

    def test_selection_items_are_padded_rounded_and_stateful(self):
        base = lst.resolve_item("selection", 0, 3)
        self.assertEqual((base.padding, base.radius), ((7.0, 7.0, 7.0, 7.0), 7.0))
        self.assertEqual((base.background.alpha(), rgba(base.color)), (0, "rgba(0, 0, 0, 0.4)"))
        hover = lst.resolve_item("selection", 0, 3, state="hover")
        self.assertEqual((rgba(hover.background), rgba(hover.color)),
                         ("rgba(0, 0, 0, 0.03)", "rgba(0, 0, 0, 0.8)"))
        pressed = lst.resolve_item("selection", 0, 3, state="pressed")
        self.assertEqual(rgba(pressed.background), "rgba(0, 0, 0, 0.05)")
        # `.item.active` comes after `:hover` and `:active` with equal specificity
        both = lst.resolve_item("selection", 1, 3, active=True, state="hover")
        self.assertEqual((rgba(both.background), rgba(both.color)),
                         ("rgba(0, 0, 0, 0.05)", "rgba(0, 0, 0, 0.95)"))

    def test_only_a_selection_list_reacts_to_state(self):
        plain = lst.resolve_item("plain", 0, 3, state="hover")
        self.assertEqual(plain.background.alpha(), 0)

    def test_bulleted_and_ordered_lists_have_a_margin_for_their_markers(self):
        self.assertEqual(lst.resolve_root("bulleted").margin_left, 17.5)
        self.assertEqual((lst.resolve_root("ordered").margin_left,
                          lst.resolve_root("ordered").marker), (17.5, "number"))
        self.assertEqual(lst.resolve_root("plain").margin_left, 0.0)

    def test_unknown_variant_and_bad_items_are_refused(self):
        with self.assertRaises(ValueError):
            lst.resolve_root("horizontal")
        with self.assertRaises(ValueError):
            lst.ItemSpec("text", header="header")
        with self.assertRaises(ValueError):
            lst.ItemSpec(header="header")       # a header item needs an icon


class ListLayoutTest(unittest.TestCase):
    """Numbers measured in Chromium on the pinned reference (list.css + icon.css)."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    TEXT = [lst.ItemSpec(t) for t in ("Apples", "Pears", "Oranges")]

    def heights(self, variant, **kw):
        lay = lst.layout(variant, self.TEXT, 368.0, **kw)
        return [r.rect.height() for r in lay.items], lay.height

    def test_item_and_list_heights(self):
        self.assertEqual(self.heights("plain"), ([19.0, 22.0, 19.0], 60.0))
        self.assertEqual(self.heights("divided"), ([19.0, 23.0, 20.0], 62.0))
        self.assertEqual(self.heights("relaxed"), ([22.0, 28.0, 22.0], 72.0))
        self.assertEqual(self.heights("selection"), ([30.0, 30.0, 30.0], 90.0))

    def test_icon_item_is_a_two_cell_table(self):
        specs = [lst.ItemSpec(icon="folder", header="src", description="Source files"),
                 lst.ItemSpec(icon="file", header="README", description="Docs")]
        lay = lst.layout("plain", specs, 368.0)
        first = lay.items[0]
        self.assertEqual(first.rect.height(), 35.0)          # 32 + 3 below
        self.assertEqual((first.icon.width(), first.icon.height()), (21.6875, 32.0))
        self.assertEqual(first.content.x(), 21.6875)
        self.assertEqual((first.header.x(), first.header.width()), (28.6875, 339.3125))
        self.assertEqual((first.description.y() - first.header.y()), 16.0)
        self.assertEqual(lay.items[1].icon.y(), 38.0)        # 35 + 3 above

    def test_widget_keeps_the_marker_margin_and_hits_items(self):
        w = lst.List(["a", "b", "c"], "bulleted", width=368.0)
        self.assertEqual(w.box_dict()["x"], 17.5)
        self.assertEqual(w.box_dict()["width"], 350.5)
        s = lst.List(["a", "b", "c"], "selection", active=1, width=368.0)
        self.assertEqual(s.item_at(QPointF(10, 5)), 0)
        self.assertEqual(s.item_at(QPointF(10, 35)), 1)
        self.assertEqual(s.item_at(QPointF(10, 95)), -1)


if __name__ == "__main__":
    unittest.main()

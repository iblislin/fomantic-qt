# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The tier 4 `drag` step (parsing and ordering), the PageUp / PageDown keys and
the percentage radius comparison, all added for the slider component.

Pure logic: no browser, no Qt. The step on the real drivers is covered by the
slider's own tests (tests/test_slider.py).
"""

import unittest

from harness import compare
from harness import tier4_scenarios as t4
from tests import fake_component


def steps(*raw):
    comp = fake_component.make()
    sc = {"fixture": {"c": {"specimen": "fake-check"}, "t": {"specimen": "fake-text"}},
          "steps": list(raw)}
    return t4.prepare(comp, sc, "drag.yaml")


class ParseDrag(unittest.TestCase):
    def test_a_drag_names_a_member_a_part_and_the_travel(self):
        (s,) = steps({"drag": {"target": "c", "part": "box", "by": [40, -3.5]}})
        self.assertEqual((s.op, s.arg, s.part, s.by), ("drag", "c", "box", (40.0, -3.5)))

    def test_every_malformed_drag_is_an_error_before_anything_runs(self):
        bad = [
            {"target": "c", "part": "box"},                          # no travel
            {"target": "c", "part": "box", "by": 40},                # not a pair
            {"target": "c", "part": "box", "by": [1, 2, 3]},
            {"target": "c", "part": "box", "by": ["1", 2]},
            {"target": "c", "part": "box", "by": [True, 2]},
            {"target": "c", "part": "box", "by": [1, 2], "extra": 1},
            {"target": "c", "part": None, "by": [1, 2]},             # nothing to grab
            {"target": "nobody", "part": "box", "by": [1, 2]},       # not a fixture member
            {"target": "c", "part": "no-such-part", "by": [1, 2]},
            "c",                                                     # a bare name
        ]
        for arg in bad:
            with self.subTest(arg=arg), self.assertRaises(t4.ScenarioError):
                steps({"drag": arg})

    def test_a_drag_in_order_reaches_the_driver_with_its_numbers(self):
        class Recorder:
            def __init__(self):
                self.calls = []

            def hover(self, *a):
                self.calls.append(("hover", *a))

            def drag(self, *a):
                self.calls.append(("drag", *a))

            def observe(self, want):
                self.calls.append(("observe",))
                return {}

        rec = Recorder()
        t4.run_steps(rec, steps({"hover": {"target": "c", "part": "box"}},
                                {"drag": {"target": "c", "part": "box", "by": [10, 0]}},
                                {"expect": {"focused": None}}))
        self.assertEqual(rec.calls, [("hover", "c", "box"), ("drag", "c", "box", 10.0, 0.0),
                                     ("observe",)])


class Keys(unittest.TestCase):
    def test_page_keys_exist_on_both_sides(self):
        from harness import qt_driver
        for key in ("PageUp", "PageDown"):
            self.assertIn(key, t4.KEYS)
            self.assertIn(key, qt_driver.QT_KEYS)
        self.assertEqual(set(qt_driver.QT_KEYS), set(t4.KEYS))


class PercentageRadius(unittest.TestCase):
    def eq(self, b, q):
        return compare._part_prop_equal("borderTopLeftRadius", {"borderTopLeftRadius": b},
                                        {"borderTopLeftRadius": q})

    def test_equal_percentages_agree(self):
        self.assertTrue(self.eq("100%", "100%"))

    def test_different_percentages_or_a_percentage_against_px_disagree(self):
        self.assertFalse(self.eq("100%", "50%"))
        self.assertFalse(self.eq("100%", "10.5px"))
        self.assertFalse(self.eq("4px", "100%"))

    def test_px_radii_are_still_compared_as_lengths(self):
        self.assertTrue(self.eq("4px", "4.0004px"))
        self.assertFalse(self.eq("4px", "4.01px"))


if __name__ == "__main__":
    unittest.main()

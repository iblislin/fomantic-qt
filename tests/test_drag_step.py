# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The tier 4 `drag` and `act` steps (parsing and ordering), the PageUp / PageDown
keys and the percentage radius comparison, added for the slider and toast components.

The parsing tests are pure logic. `drag` on the real drivers is covered by the
slider's own tests (tests/test_slider.py); `act` on both real drivers by
``ActOnTheRealDrivers`` below.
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


ACT = {"tick": "el.querySelector('input').checked = true;"}


class ParseAct(unittest.TestCase):
    def steps(self, *raw):
        comp = fake_component.make(actions=ACT)
        sc = {"fixture": {"c": {"specimen": "fake-check"}}, "steps": list(raw)}
        return t4.prepare(comp, sc, "act.yaml")

    def test_an_act_names_a_member_and_one_of_the_components_actions(self):
        (s,) = self.steps({"act": {"target": "c", "name": "tick"}})
        self.assertEqual((s.op, s.arg, s.action), ("act", "c", "tick"))

    def test_every_malformed_act_is_an_error_before_anything_runs(self):
        for arg in ({"target": "c", "name": "nope"},          # not declared
                    {"target": "nobody", "name": "tick"},     # not a member
                    {"target": "c"}, {"name": "tick"},
                    {"target": "c", "name": 3},
                    {"target": "c", "name": "tick", "extra": 1},
                    "tick"):
            with self.subTest(arg=arg), self.assertRaises(t4.ScenarioError):
                self.steps({"act": arg})

    def test_a_component_without_actions_refuses_every_act(self):
        comp = fake_component.make()
        with self.assertRaises(t4.ScenarioError):
            t4.prepare(comp, {"fixture": {"c": {"specimen": "fake-check"}},
                              "steps": [{"act": {"target": "c", "name": "tick"}}]}, "a.yaml")

    def test_an_act_reaches_the_driver_in_order(self):
        class Recorder:
            def __init__(self):
                self.calls = []

            def act(self, *a):
                self.calls.append(("act", *a))

            def wait(self, ms):
                self.calls.append(("wait", ms))

        rec = Recorder()
        t4.run_steps(rec, self.steps({"act": {"target": "c", "name": "tick"}}, {"wait": 5}))
        self.assertEqual(rec.calls, [("act", "c", "tick"), ("wait", 5)])


class ActOnTheRealDrivers(unittest.TestCase):
    """The browser runs the action's JavaScript over the member's element; the Qt side
    runs the component's ``qt_act``. Both flip the fake checkbox."""

    def test_both_sides_do_the_action(self):
        from harness import browser_driver, qt_driver
        from tests import fake_component

        class Comp(fake_component.FakeComponent):
            def qt_act(self, widget, name):
                widget.setChecked(True)

        comp = Comp(**{**fake_component.make().__dict__, "actions": ACT})
        step = t4.prepare(comp, {"fixture": {"c": {"specimen": "fake-check"}},
                                 "steps": [{"act": {"target": "c", "name": "tick"}}]}, "a.yaml")
        with browser_driver.open_gallery(comp) as drv:
            adapter = t4._BrowserAdapter(drv, {"c": {"specimen": "fake-check"}}, comp)
            t4.run_steps(adapter, step)
            self.assertTrue(adapter.observe({"checked": ("c",)})["checked"]["c"])
        page = qt_driver.ScenarioPage(comp, {"c": {"specimen": "fake-check"}})
        try:
            self.assertFalse(page.observe({"checked": ("c",)})["checked"]["c"])
            t4.run_steps(page, step)
            self.assertTrue(page.observe({"checked": ("c",)})["checked"]["c"])
        finally:
            page.close()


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

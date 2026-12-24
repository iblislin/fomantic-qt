# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 4 step vocabulary and component-declared observables (fake drivers)."""

import unittest

from harness import tier4_scenarios as t4
from harness.component import Component, Observable, Part, validate
from tests import fake_component

FIX2 = {"c": {"specimen": "fake-check"}, "t": {"specimen": "fake-text"}}
FIX1 = {"c": {"specimen": "fake-check"}}


def _prep(steps, fixture=FIX2, comp=None):
    return t4.prepare(comp or fake_component.make(), {"fixture": fixture, "steps": steps}, "x")


class FakeDriver:
    """Records every call; observe() answers from a scripted state."""

    def __init__(self, state=None):
        self.calls = []
        self.state = state or {}

    def press(self, key):
        self.calls.append(("press", key))

    def type(self, text):
        self.calls.append(("type", text))

    def click(self, name, part=None):
        self.calls.append(("click", name, part))

    def hover(self, name, part=None):
        self.calls.append(("hover", name, part))

    def wait_animation(self):
        self.calls.append(("wait_animation",))

    def wait(self, ms):
        self.calls.append(("wait", ms))

    def observe(self, wants):
        self.calls.append(("observe", dict(wants)))
        return {k: v for k, v in self.state.items() if k in wants}


class PressTest(unittest.TestCase):
    def test_every_documented_key(self):
        for key in ("Tab", "Shift+Tab", "Space", "Enter", "Escape", "Up", "Down", "Left",
                    "Right", "Home", "End", "Backspace"):
            with self.subTest(key=key):
                step, = _prep([{"press": key}])
                self.assertEqual((step.op, step.arg), ("press", key))

    def test_aliases_become_canonical(self):
        for alias, canon in (("ArrowDown", "Down"), ("ArrowUp", "Up"), ("ArrowLeft", "Left"),
                             ("ArrowRight", "Right"), ("Esc", "Escape"), ("Return", "Enter")):
            with self.subTest(alias=alias):
                self.assertEqual(_prep([{"press": alias}])[0].arg, canon)

    def test_unknown_key_is_an_error(self):
        with self.assertRaises(t4.ScenarioError):
            _prep([{"press": "F13"}])

    def test_both_drivers_know_the_same_keys(self):
        from harness import qt_driver
        self.assertEqual(set(qt_driver.QT_KEYS), set(t4.KEYS))


class InputStepTest(unittest.TestCase):
    def test_type_needs_a_string(self):
        self.assertEqual(_prep([{"type": "ab"}])[0].arg, "ab")
        for bad in (12, None, ["a"]):
            with self.subTest(bad=bad), self.assertRaises(t4.ScenarioError):
                _prep([{"type": bad}])

    def test_wait_animation_bare_or_mapping(self):
        for raw in ("wait_animation", {"wait_animation": None}, {"wait_animation": True}):
            with self.subTest(raw=raw):
                self.assertEqual(_prep([raw])[0].op, "wait_animation")

    def test_wait_takes_milliseconds(self):
        step, = _prep([{"wait": 80}])
        self.assertEqual((step.op, step.arg), ("wait", 80))
        self.assertEqual(_prep([{"wait": 12.5}])[0].arg, 12.5)
        for bad in (0, -5, 6000, "80", None, True):
            with self.subTest(bad=bad), self.assertRaises(t4.ScenarioError):
                _prep([{"wait": bad}])

    def test_click_and_hover_on_member_or_named_part(self):
        for op in ("click", "hover"):
            with self.subTest(op=op):
                a, b = _prep([{op: "c"}, {op: {"target": "c", "part": "box"}}])
                self.assertEqual((a.op, a.arg, a.part), (op, "c", None))
                self.assertEqual((b.op, b.arg, b.part), (op, "c", "box"))

    def test_tier2_parts_are_clickable_too(self):
        comp = fake_component.make(parts=(Part("label", "label"),))
        self.assertEqual(_prep([{"click": {"target": "c", "part": "label"}}],
                               comp=comp)[0].part, "label")

    def test_unknown_target_or_part_is_an_error(self):
        for raw in ({"click": "zz"}, {"hover": "zz"}, {"click": {"target": "c", "part": "zz"}},
                    {"hover": {"part": "box"}}, {"click": {"target": "c", "bogus": 1}}):
            with self.subTest(raw=raw), self.assertRaises(t4.ScenarioError):
                _prep([raw])

    def test_unknown_step_is_an_error(self):
        for raw in ({"drag": "c"}, {"press": "Tab", "type": "a"}, "wait", 3):
            with self.subTest(raw=raw), self.assertRaises(t4.ScenarioError):
                _prep([raw])


class ExpectTest(unittest.TestCase):
    def test_unknown_observation_key_is_an_error(self):
        # The guard against an ignored observable: a key nobody reads would
        # otherwise project to None on both sides and pass vacuously.
        with self.assertRaises(t4.ScenarioError) as cm:
            _prep([{"expect": {"open": False}}])
        self.assertIn("open", str(cm.exception))

    def test_builtin_and_declared_keys(self):
        step, = _prep([{"expect": {"focused": "c", "hovered": None, "clicks": {"c": 0},
                                   "checked": {"c": True}, "value": {"t": "ab"}}}])
        self.assertEqual(step.arg, {"focused": "c", "hovered": None, "clicks": {"c": 0},
                                    "checked": {"c": True}, "value": {"t": "ab"}})

    def test_scalar_shorthand_with_one_member(self):
        step, = _prep([{"expect": {"checked": True, "clicks": 2}}], fixture=FIX1)
        self.assertEqual(step.arg, {"checked": {"c": True}, "clicks": {"c": 2}})

    def test_scalar_shorthand_needs_one_member(self):
        with self.assertRaises(t4.ScenarioError):
            _prep([{"expect": {"checked": True}}])

    def test_per_member_keys_must_be_fixture_names(self):
        with self.assertRaises(t4.ScenarioError):
            _prep([{"expect": {"value": {"zz": ""}}}])

    def test_focused_and_hovered_name_a_member_or_null(self):
        with self.assertRaises(t4.ScenarioError):
            _prep([{"expect": {"focused": "zz"}}])
        with self.assertRaises(t4.ScenarioError):
            _prep([{"expect": {"hovered": "zz"}}])

    def test_empty_expect_is_an_error(self):
        with self.assertRaises(t4.ScenarioError):
            _prep([{"expect": {}}])

    def test_wants_lists_only_the_checkpoint_keys(self):
        step, = _prep([{"expect": {"focused": "c", "value": {"t": "a"}}}])
        self.assertEqual(t4.wants(step.arg), {"focused": None, "value": ("t",)})


class RunStepsTest(unittest.TestCase):
    def test_driver_receives_each_step_in_order(self):
        steps = _prep([{"hover": "c"}, {"click": {"target": "c", "part": "box"}},
                       {"press": "ArrowDown"}, {"type": "ab"}, "wait_animation",
                       {"wait": 30}, {"expect": {"checked": {"c": True}}}])
        drv = FakeDriver({"checked": {"c": True}})
        obs = t4.run_steps(drv, steps)
        self.assertEqual(drv.calls, [("hover", "c", None), ("click", "c", "box"),
                                     ("press", "Down"), ("type", "ab"), ("wait_animation",),
                                     ("wait", 30), ("observe", {"checked": ("c",)})])
        self.assertEqual(obs, [{"step": 6, "state": {"checked": {"c": True}}}])


class StoppedTest(unittest.TestCase):
    """A step that raises on the Qt side."""

    def _run(self, value):
        class Gone(FakeDriver):
            def click(self, name, part=None):
                raise IndexError("the toast is gone")
        steps = _prep([{"expect": {"value": {"t": "ab"}}}, {"click": "c"}, {"expect": {"value": {"t": "ab"}}}])
        browser = t4.run_steps(FakeDriver({"value": {"t": "ab"}}), steps)
        return t4.run_qt("f.yaml", False, steps, {}, browser, Gone({"value": {"t": value}}))

    def test_after_a_difference_the_scenario_has_failed(self):
        r = self._run("a")
        self.assertFalse(r["pass"])
        self.assertEqual((len(r["rows"]), r["stopped"]), (1, "IndexError('the toast is gone')"))

    def test_without_a_difference_it_is_an_error(self):
        with self.assertRaises(IndexError):
            self._run("ab")


class EvaluateTest(unittest.TestCase):
    """prepare -> run_steps on both fake drivers -> evaluate, as run_file does."""

    def _run(self, b_state, q_state, expect):
        steps = _prep([{"press": "Tab"}, {"expect": expect}])
        b = t4.run_steps(FakeDriver(b_state), steps)
        q = t4.run_steps(FakeDriver(q_state), steps)
        return t4.evaluate("f.yaml", False, steps, {}, b, q)

    def test_declared_observable_equal_passes(self):
        r = self._run({"value": {"t": "ab"}}, {"value": {"t": "ab"}}, {"value": {"t": "ab"}})
        self.assertTrue(r["pass"])

    def test_declared_observable_qt_differs_fails(self):
        r = self._run({"value": {"t": "ab"}}, {"value": {"t": "a"}}, {"value": {"t": "ab"}})
        self.assertFalse(r["pass"])
        self.assertEqual(r["rows"][0]["qt"], {"value": {"t": "a"}})

    def test_declared_observable_both_wrong_fails(self):
        r = self._run({"checked": {"c": False}}, {"checked": {"c": False}},
                      {"checked": {"c": True}})
        self.assertFalse(r["pass"])

    def test_observable_missing_from_one_side_fails(self):
        r = self._run({"checked": {"c": True}}, {}, {"checked": {"c": True}})
        self.assertFalse(r["pass"])

    def test_hovered_differs_fails(self):
        r = self._run({"hovered": "c"}, {"hovered": None}, {"hovered": "c"})
        self.assertFalse(r["pass"])

    def test_deviation_skip_still_applies(self):
        steps = _prep([{"expect": {"focused": "c", "value": {"t": "ab"}}}])
        b = t4.run_steps(FakeDriver({"focused": "c", "value": {"t": "ab"}}), steps)
        q = t4.run_steps(FakeDriver({"focused": None, "value": {"t": "ab"}}), steps)
        r = t4.evaluate("f.yaml", False, steps, {0: frozenset({"focused"})}, b, q)
        self.assertTrue(r["pass"])
        self.assertEqual(r["skipped"], 1)


class ObservableContractTest(unittest.TestCase):
    def _comp(self, observables, **kw):
        class C(Component):
            def qt_x(self, w):
                return 1
        return C(name="x", fomantic_type="module", fomantic_name="x",
                 observables=observables, **kw)

    def _problems(self, comp):
        return [p for p in validate(comp, lambda t: "n/a: test") if "mutation" not in p]

    def test_declared_qt_method_must_exist(self):
        self.assertEqual(self._problems(self._comp((Observable("x", "1", "qt_x"),))), [])
        problems = self._problems(self._comp((Observable("y", "1", "qt_missing"),)))
        self.assertEqual(len(problems), 1)
        self.assertIn("qt_missing", problems[0])

    def test_may_not_shadow_a_builtin(self):
        for name in ("focused", "hovered", "clicks"):
            with self.subTest(name=name):
                self.assertTrue(self._problems(self._comp((Observable(name, "1", "qt_x"),))))

    def test_names_unique(self):
        obs = (Observable("x", "1", "qt_x"), Observable("x", "2", "qt_x"))
        self.assertTrue(self._problems(self._comp(obs)))

    def test_one_markup_source(self):
        comp = self._comp((), example="examples/components/button.html", markup="<b></b>")
        self.assertTrue(any("markup" in p for p in self._problems(comp)))

    def test_fake_component_is_valid(self):
        self.assertEqual(self._problems(fake_component.make()), [])


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Runner logic: tier decisions, the per-component line, mutation verdicts."""

import unittest

from harness import coverage, registry, run
from harness.component import Component, Mutation, validate


def _row(**over):
    raw = {"fomantic": "elements/x", "status": "in-progress"}
    raw.update(over)
    return coverage.parse({"components": {"x": raw}}).rows["x"]


class DecideTierTest(unittest.TestCase):
    def test_runs_when_declared(self):
        self.assertEqual(run.decide_tier(3, _row(), declared=True), ("run", None))

    def test_na_only_with_recorded_reason(self):
        row = _row(tiers={3: "n/a: Fomantic declares no transition"})
        self.assertEqual(run.decide_tier(3, row, declared=False),
                         ("n/a", "Fomantic declares no transition"))

    def test_nothing_declared_without_reason_fails(self):
        verdict, why = run.decide_tier(3, _row(), declared=False)
        self.assertEqual(verdict, "fail")
        self.assertIn("coverage.yaml", why)

    def test_declared_but_marked_na_is_a_contradiction(self):
        row = _row(tiers={3: "n/a: x"})
        verdict, why = run.decide_tier(3, row, declared=True)
        self.assertEqual(verdict, "fail")


class LineTest(unittest.TestCase):
    def test_format(self):
        line = run.format_line("button", {1: "PASS", 2: "FAIL", 3: "n/a", 4: "PASS"})
        self.assertEqual(line, "button  TIER 1: PASS  TIER 2: FAIL  TIER 3: n/a  TIER 4: PASS")

    def test_error_prints_as_fail(self):
        line = run.format_line("x", {1: "ERROR", 2: "PASS", 3: "PASS", 4: "PASS"})
        self.assertTrue(line.startswith("x  TIER 1: FAIL  "))

    def test_component_status(self):
        self.assertTrue(run.component_passes({1: "PASS", 2: "PASS", 3: "n/a", 4: "PASS"}))
        self.assertFalse(run.component_passes({1: "PASS", 2: "FAIL", 3: "n/a", 4: "PASS"}))
        self.assertFalse(run.component_passes({1: "ERROR", 2: "PASS", 3: "PASS", 4: "PASS"}))

    def test_error_is_not_a_catch(self):
        self.assertFalse(run.caught(1, {1: "ERROR", 2: "PASS", 3: "PASS", 4: "PASS"}))


class MutationVerdictTest(unittest.TestCase):
    def test_caught_iff_target_tier_fails(self):
        self.assertTrue(run.caught(2, {1: "PASS", 2: "FAIL", 3: "PASS", 4: "PASS"}))
        self.assertFalse(run.caught(2, {1: "FAIL", 2: "PASS", 3: "PASS", 4: "PASS"}))
        self.assertFalse(run.caught(3, {1: "PASS", 2: "PASS", 3: "n/a", 4: "PASS"}))

    def test_crash_is_not_a_catch(self):
        self.assertFalse(run.caught(2, None))

    def test_mutation_line(self):
        self.assertEqual(run.mutation_line("button", "padding", 2, True, "FAIL"),
                         "caught    button/padding (tier 2): TIER 2: FAIL")

    def test_a_mutation_that_stops_with_an_error_is_broken(self):
        old = ("Error calling Python override of QWidget::paintEvent(): Traceback (most recent call last):\n"
               '  File "fomantic_qt/message.py", line 1058, in paintEvent\n'
               "TypeError: _ring.<locals>.paint() takes 2 positional arguments but 3 were given\n")
        # the tier failed, but only because nothing was painted
        error = run.own_error("FAIL", "message  TIER 2: FAIL\n" + old)
        self.assertIn("takes 2 positional arguments but 3", error)
        line = run.mutation_line("message", "ring", 2, False, "FAIL", error)
        self.assertTrue(line.startswith("BROKEN    message/ring (tier 2): the mutation stopped with an error"))
        self.assertIn(error, line)
        index = 'Traceback (most recent call last):\n  File "harness/run.py", line 1, in _guard\nIndexError: list\n'
        self.assertEqual(run.own_error("ERROR", index), "IndexError: list")
        self.assertEqual(run.own_error(None, "killed"), "no result (the process ended)")

    def test_a_fault_of_the_component_is_no_error_of_the_mutation(self):
        self.assertIsNone(run.own_error("FAIL", "message  TIER 2: FAIL\n"))
        other = 'Traceback (most recent call last):\n  File "fomantic_qt/x.py", line 1, in f\nKeyError: 1\n'
        self.assertIsNone(run.own_error("PASS", other))


class ContractTest(unittest.TestCase):
    def _comp(self, tiers):
        return Component(name="x", fomantic_type="element", fomantic_name="x",
                         example="", wanted={},
                         mutations=tuple(Mutation(f"m{t}", t, lambda: "") for t in tiers))

    def test_needs_one_mutation_per_applicable_tier(self):
        self.assertEqual(validate(self._comp([1, 2, 3, 4]), lambda t: None), [])
        problems = validate(self._comp([1, 2, 4]), lambda t: None)
        self.assertEqual(problems, ["x: no mutation registered for tier 3"])
        self.assertEqual(validate(self._comp([1, 2, 4]),
                                  lambda t: "no transitions" if t == 3 else None), [])


class RegistryTest(unittest.TestCase):
    def test_button_discovered_and_consistent(self):
        comps = registry.discover()
        self.assertIn("button", comps)
        cov = coverage.load()
        self.assertEqual(coverage.registry_problems(cov, set(comps)), [])
        for name, comp in comps.items():
            with self.subTest(component=name):
                self.assertEqual(validate(comp, cov.rows[name].tier_na), [])


if __name__ == "__main__":
    unittest.main()


class ProbePointsForTest(unittest.TestCase):
    """A component may place probes per specimen; the default ignores the id."""

    def test_default_delegates_to_probe_points(self):
        from harness.component import Component

        class C(Component):
            def probe_points(self, img, style):
                return {"p": (img, style["k"])}

        c = C(name="x", fomantic_type="element", fomantic_name="button")
        self.assertEqual(c.probe_points_for("any-id", "IMG", {"k": 3}), {"p": ("IMG", 3)})

    def test_run_binds_the_specimen_id(self):
        from harness import run
        from harness.component import Component

        class C(Component):
            def probe_points_for(self, specimen_id, img, style):
                return {specimen_id: (1, 2)}

        c = C(name="x", fomantic_type="element", fomantic_name="button")
        self.assertEqual(run._probes(c, "spec-7")(None, {}), {"spec-7": (1, 2)})

    def test_frames_use_the_static_probes_unless_overridden(self):
        from harness import run
        from harness.component import Component

        class Plain(Component):
            def probe_points_for(self, specimen_id, img, style):
                return {"static": (1, 1)}

        class Split(Plain):
            def frame_probe_points_for(self, specimen_id, img, style):
                return {"frame": (2, 2)}

        a = Plain(name="x", fomantic_type="element", fomantic_name="button")
        b = Split(name="x", fomantic_type="element", fomantic_name="button")
        self.assertEqual(run._probes(a, "s", frames=True)(None, {}), {"static": (1, 1)})
        self.assertEqual(run._probes(b, "s", frames=True)(None, {}), {"frame": (2, 2)})
        self.assertEqual(run._probes(b, "s")(None, {}), {"static": (1, 1)})

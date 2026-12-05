# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""coverage.yaml loading and validation."""

import unittest

from harness import coverage, paths


def _data(**rows):
    return {"fomantic": "2.9.4", "components": rows}


class ParseTest(unittest.TestCase):
    def test_statuses(self):
        cov = coverage.parse(_data(
            a={"fomantic": "elements/a", "status": "pending"},
            b={"fomantic": "elements/b", "status": "n/a: browser only"},
            c={"fomantic": "elements/c", "status": "in-progress", "milestone": 1}))
        self.assertEqual(cov.rows["a"].status, "pending")
        self.assertTrue(cov.rows["b"].is_na)
        self.assertEqual(cov.rows["b"].na_reason, "browser only")
        self.assertEqual(cov.rows["c"].milestone, 1)

    def test_unknown_status_rejected(self):
        with self.assertRaises(coverage.CoverageError):
            coverage.parse(_data(a={"fomantic": "elements/a", "status": "maybe"}))

    def test_na_without_reason_rejected(self):
        for bad in ("n/a", "n/a:", "n/a:   "):
            with self.subTest(bad=bad), self.assertRaises(coverage.CoverageError):
                coverage.parse(_data(a={"fomantic": "elements/a", "status": bad}))

    def test_done_requires_reviewed(self):
        with self.assertRaises(coverage.CoverageError):
            coverage.parse(_data(a={"fomantic": "elements/a", "status": "done"}))
        cov = coverage.parse(_data(a={"fomantic": "elements/a", "status": "done",
                                      "reviewed": "2026-12-06"}))
        self.assertEqual(cov.rows["a"].status, "done")

    def test_tier_na_needs_reason(self):
        cov = coverage.parse(_data(a={"fomantic": "elements/a", "status": "pending",
                                      "tiers": {3: "n/a: no transitions in Fomantic"}}))
        self.assertEqual(cov.rows["a"].tier_na(3), "no transitions in Fomantic")
        self.assertIsNone(cov.rows["a"].tier_na(2))
        with self.assertRaises(coverage.CoverageError):
            coverage.parse(_data(a={"fomantic": "elements/a", "status": "pending",
                                    "tiers": {3: "skip"}}))
        with self.assertRaises(coverage.CoverageError):
            coverage.parse(_data(a={"fomantic": "elements/a", "status": "pending",
                                    "tiers": {5: "n/a: x"}}))

    def test_fomantic_field_required(self):
        with self.assertRaises(coverage.CoverageError):
            coverage.parse(_data(a={"status": "pending"}))


class ConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.cov = coverage.parse(_data(
            a={"fomantic": "elements/a", "status": "in-progress"},
            b={"fomantic": "elements/b", "status": "pending"},
            c={"fomantic": "modules/c", "status": "n/a: x"}))

    def test_missing_definitions(self):
        self.assertEqual(coverage.missing_definitions(
            self.cov, {"elements/a", "elements/b", "modules/c", "views/d"}), ["views/d"])

    def test_registry_mismatch(self):
        # a is in-progress but has no module; z has a module but no row.
        problems = coverage.registry_problems(self.cov, {"b", "z"})
        self.assertTrue(any("'a'" in p for p in problems), problems)
        self.assertTrue(any("'z'" in p for p in problems), problems)
        self.assertEqual(coverage.registry_problems(self.cov, {"a"}), [])

    def test_na_row_with_module_is_a_problem(self):
        self.assertTrue(coverage.registry_problems(self.cov, {"a", "c"}))


class RepositoryCoverageTest(unittest.TestCase):
    """The committed coverage.yaml against the pinned package."""

    def test_loads(self):
        cov = coverage.load()
        self.assertEqual(cov.version, paths.pinned_version())

    def test_first_milestone_has_twelve_rows(self):
        cov = coverage.load()
        ms = sorted(n for n, r in cov.rows.items() if r.milestone == 1)
        self.assertEqual(ms, sorted([
            "button", "input", "checkbox", "button-group", "dropdown", "form-field",
            "label", "segment", "menu", "popup", "modal", "progress"]))

    @unittest.skipUnless(paths.FOMANTIC.exists(), "reference/node_modules not installed")
    def test_every_definition_claimed(self):
        defs = coverage.definitions_in(paths.FOMANTIC)
        self.assertIn("elements/button", defs)  # control: the scan finds something
        self.assertGreater(len(defs), 50)
        self.assertEqual(coverage.missing_definitions(coverage.load(), defs), [])


if __name__ == "__main__":
    unittest.main()

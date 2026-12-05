# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""deviations.yaml and the tier 4 skip mechanism."""

import unittest

from harness import deviations
from harness.tier4_scenarios import compare_checkpoint


def _dev(**over):
    raw = {"decided": "2026-12-05", "tiers": [4], "components": ["all"],
           "checks": ["focused", "clicks"], "applies_when": {"fixture_has_disabled": True},
           "decision": "x"}
    raw.update(over)
    return {"deviations": {"d": raw}}


class LoadTest(unittest.TestCase):
    def test_valid(self):
        devs = deviations.parse(_dev())
        self.assertEqual(devs["d"].checks, frozenset({"focused", "clicks"}))

    def test_only_tier_4(self):
        for tiers in ([2], [1, 4], [3, 4], []):
            with self.subTest(tiers=tiers), self.assertRaises(deviations.DeviationError):
                deviations.parse(_dev(tiers=tiers))

    def test_requires_checks_and_decision_date(self):
        with self.assertRaises(deviations.DeviationError):
            deviations.parse(_dev(checks=[]))
        with self.assertRaises(deviations.DeviationError):
            deviations.parse(_dev(decided=None))

    def test_repository_file_has_the_decided_entry(self):
        devs = deviations.load()
        d = devs["disabled-follows-qt"]
        self.assertEqual(d.tiers, (4,))
        self.assertEqual(d.checks, frozenset({"focused", "clicks"}))


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.devs = deviations.parse(_dev())

    def test_skipped_keys_in_scope(self):
        keys = deviations.skipped_keys("d", self.devs, "button", fixture_disabled=[False, True])
        self.assertEqual(keys, frozenset({"focused", "clicks"}))

    def test_unknown_id(self):
        with self.assertRaises(deviations.DeviationError):
            deviations.skipped_keys("nope", self.devs, "button", fixture_disabled=[True])

    def test_condition_not_met(self):
        with self.assertRaises(deviations.DeviationError):
            deviations.skipped_keys("d", self.devs, "button", fixture_disabled=[False])

    def test_component_not_listed(self):
        devs = deviations.parse(_dev(components=["input"]))
        with self.assertRaises(deviations.DeviationError):
            deviations.skipped_keys("d", devs, "button", fixture_disabled=[True])


class CheckpointTest(unittest.TestCase):
    def test_equal_passes(self):
        row = compare_checkpoint({"focused": "a"}, {"focused": "a"}, {"focused": "a"})
        self.assertTrue(row["pass"])

    def test_qt_differs_fails(self):
        row = compare_checkpoint({"focused": "a"}, {"focused": "a"}, {"focused": None})
        self.assertFalse(row["pass"])

    def test_both_differ_from_expect_fails(self):
        row = compare_checkpoint({"clicks": {"a": 1}}, {"clicks": {"a": 2}}, {"clicks": {"a": 2}})
        self.assertFalse(row["pass"])

    def test_skip_exactly_the_listed_keys(self):
        # focused is skipped, clicks is still compared and still fails.
        row = compare_checkpoint({"focused": "b", "clicks": {"b": 1}},
                                 {"focused": "b", "clicks": {"b": 1}},
                                 {"focused": "a", "clicks": {"b": 0}},
                                 skip=frozenset({"focused"}))
        self.assertFalse(row["pass"])
        self.assertEqual(row["skipped"], ["focused"])
        row = compare_checkpoint({"focused": "b", "clicks": {"b": 1}},
                                 {"focused": "b", "clicks": {"b": 1}},
                                 {"focused": "a", "clicks": {"b": 1}},
                                 skip=frozenset({"focused"}))
        self.assertTrue(row["pass"])

    def test_skip_set_wider_than_checkpoint_is_harmless(self):
        row = compare_checkpoint({"focused": "b"}, {"focused": "b"}, {"focused": "a"},
                                 skip=frozenset({"focused", "clicks"}))
        self.assertTrue(row["pass"])
        self.assertEqual(row["skipped"], ["focused"])

    def test_untagged_checkpoint_never_skips(self):
        row = compare_checkpoint({"focused": "b"}, {"focused": "b"}, {"focused": "a"})
        self.assertFalse(row["pass"])
        self.assertEqual(row["skipped"], [])


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 1 comparison of resolved LESS values with a Qt token table."""

import unittest

from harness.component import TokenSpec
from harness.tier1_tokens import compare_tokens

SPECS = (TokenSpec("primaryColor", "colour"), TokenSpec("verticalPadding", "length"),
         TokenSpec("defaultDuration", "duration"), TokenSpec("defaultEasing", "easing"))
RESOLVED = {"primaryColor": "#2185d0", "verticalPadding": "0.78571429em",
            "defaultDuration": "0.1s", "defaultEasing": "ease"}
QT = {"primaryColor": "#2185d0", "verticalPadding": "11px", "defaultDuration": "100ms",
      "defaultEasing": "cubic-bezier(0.25, 0.1, 0.25, 1)"}


def _failed(r):
    return sorted(x["name"] for x in r["rows"] if not x["pass"])


class CompareTokensTest(unittest.TestCase):
    def test_equal_after_normalisation(self):
        r = compare_tokens(SPECS, RESOLVED, QT)
        self.assertTrue(r["pass"], r["rows"])
        self.assertEqual(r["summary"], "4/4 tokens equal")

    def test_off_by_one_colour_fails(self):
        r = compare_tokens(SPECS, RESOLVED, {**QT, "primaryColor": "#2185d1"})
        self.assertEqual(_failed(r), ["primaryColor"])

    def test_em_resolves_against_the_component_font(self):
        self.assertEqual(_failed(compare_tokens(SPECS, RESOLVED, QT, font_px=16.0)),
                         ["verticalPadding"])

    def test_missing_and_extra_tokens_fail(self):
        qt = dict(QT)
        del qt["defaultEasing"]
        qt["stray"] = "1px"
        r = compare_tokens(SPECS, RESOLVED, qt)
        self.assertEqual(_failed(r), ["defaultEasing", "stray"])


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 1 comparison of resolved LESS values with a Qt token table."""

import unittest

from harness.component import OwnToken, TokenSpec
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

    def test_an_own_token_is_held_to_its_value(self):
        own = (OwnToken("ringColor", "#96c8da", 29, "ours"),)
        self.assertTrue(compare_tokens(SPECS, RESOLVED, {**QT, "ringColor": "#96c8da"},
                                       own=own)["pass"])
        for tokens in ({**QT, "ringColor": "#96c8db"}, QT):         # another value, none
            r = compare_tokens(SPECS, RESOLVED, tokens, own=own)
            self.assertFalse(r["pass"])
            self.assertEqual(_failed(r), ["ringColor"])
        undeclared = {**QT, "ringColor": "#96c8da", "other": "1px"}
        self.assertEqual(_failed(compare_tokens(SPECS, RESOLVED, undeclared, own=own)), ["other"])
        with self.assertRaises(ValueError):
            compare_tokens(SPECS, RESOLVED, QT, own=(OwnToken("primaryColor", "x", 29, "ours"),))

    def test_em_resolves_against_the_component_font(self):
        self.assertEqual(_failed(compare_tokens(SPECS, RESOLVED, QT, font_px=16.0)),
                         ["verticalPadding"])

    def test_shadow_kind_compares_every_shadow(self):
        specs = (TokenSpec("raisedBoxShadow", "shadow"),)
        less = {"raisedBoxShadow": "0 2px 4px 0 rgba(34, 36, 38, 0.12), "
                                   "0 2px 10px 0 rgba(34, 36, 38, 0.15)"}
        same = {"raisedBoxShadow": "0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                                   "0px 2px 10px 0px rgba(34, 36, 38, 0.15)"}
        self.assertTrue(compare_tokens(specs, less, same)["pass"])
        blur = {"raisedBoxShadow": same["raisedBoxShadow"].replace("10px", "11px")}
        self.assertEqual(_failed(compare_tokens(specs, less, blur)), ["raisedBoxShadow"])

    def test_percent_kind_takes_a_percentage_or_a_bare_zero(self):
        specs = (TokenSpec("outdent", "percent"), TokenSpec("none", "percent"))
        self.assertTrue(compare_tokens(specs, {"outdent": "20%", "none": "0"},
                                       {"outdent": "20%", "none": "0%"})["pass"])
        self.assertEqual(_failed(compare_tokens(specs, {"outdent": "20%", "none": "0"},
                                                {"outdent": "21%", "none": "0"})), ["outdent"])

    def test_text_kind_folds_whitespace_and_compares_the_rest_as_written(self):
        specs = (TokenSpec("gradient", "text"),)
        less = {"gradient": "linear-gradient(to right, rgba(0, 0, 0, 0.08) 0, rgba(0, 0, 0, 0.15) 15%)"}
        spaced = {"gradient": "linear-gradient(to right,  rgba(0, 0, 0, 0.08) 0,\n rgba(0, 0, 0, 0.15) 15%)"}
        self.assertTrue(compare_tokens(specs, less, spaced)["pass"])
        wrong = {"gradient": less["gradient"].replace("0.15", "0.16")}
        self.assertEqual(_failed(compare_tokens(specs, less, wrong)), ["gradient"])

    def test_missing_and_extra_tokens_fail(self):
        qt = dict(QT)
        del qt["defaultEasing"]
        qt["stray"] = "1px"
        r = compare_tokens(SPECS, RESOLVED, qt)
        self.assertEqual(_failed(r), ["defaultEasing", "stray"])


if __name__ == "__main__":
    unittest.main()

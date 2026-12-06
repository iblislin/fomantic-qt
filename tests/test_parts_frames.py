# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Declared part styles (tier 2), per-part timing and frame values (tier 3)."""

import unittest

from PIL import Image

from harness import compare
from harness.component import Component, FrameValue, Part

BOX_STYLE = {
    "color": "rgba(0, 0, 0, 0.87)", "backgroundColor": "rgb(255, 255, 255)",
    "backgroundImage": "none", "borderTopWidth": "1px",
    "borderTopColor": "rgb(212, 212, 213)", "borderTopLeftRadius": "3px",
    "borderTopRightRadius": "3px",
    "boxShadow": "none", "opacity": "1",
}


def _side(style=None):
    return {"rect": {"x": 16, "y": 16, "width": 80, "height": 17},
            "parts": {"box": {"rect": {"x": 16, "y": 16, "width": 17, "height": 17},
                              "style": dict(style or BOX_STYLE)}}}


def _failed(rows):
    return sorted(r["metric"] for r in rows if not r["pass"])


class DeclaredPartStyleTest(unittest.TestCase):
    parts = (Part("box", "label::before"),)

    def check(self, **q_style):
        q = _side({**BOX_STYLE, **q_style})
        return _failed(compare.compare_parts(_side(), q, self.parts))

    def test_identical_passes_and_every_declared_prop_is_a_row(self):
        rows = compare.compare_parts(_side(), _side(), self.parts)
        self.assertEqual(_failed(rows), [])
        metrics = {r["metric"] for r in rows}
        for prop in compare.PART_DECLARED:
            self.assertIn(f"box declared {prop}", metrics)

    def test_each_prop_is_exact(self):
        for prop, val in (("borderTopColor", "rgba(34, 36, 38, 0.35)"),
                          ("borderTopWidth", "2px"), ("borderTopLeftRadius", "4px"),
                          ("borderTopRightRadius", "4px"),
                          ("opacity", "0.5"), ("backgroundColor", "rgb(249, 250, 251)"),
                          ("boxShadow", "rgba(34, 36, 38, 0.15) 0px 1px 2px 0px"),
                          ("backgroundImage",
                           "linear-gradient(rgba(0, 0, 0, 0), rgba(0, 0, 0, 0.05))")):
            with self.subTest(prop=prop):
                self.assertEqual(self.check(**{prop: val}), [f"box declared {prop}"])

    def test_border_colour_of_a_zero_width_border_paints_nothing(self):
        b = _side({**BOX_STYLE, "borderTopWidth": "0px"})
        q = _side({**BOX_STYLE, "borderTopWidth": "0px", "borderTopColor": "rgb(1, 2, 3)"})
        self.assertEqual(_failed(compare.compare_parts(b, q, self.parts)), [])

    def test_background_image_whitespace_is_not_a_difference(self):
        b = _side({**BOX_STYLE, "backgroundImage": "linear-gradient(rgba(0, 0, 0, 0), red)"})
        q = _side({**BOX_STYLE, "backgroundImage": "linear-gradient(rgba(0,  0, 0, 0),  red)"})
        self.assertEqual(_failed(compare.compare_parts(b, q, self.parts)), [])

    def test_absent_on_both_sides_agrees_one_side_fails(self):
        b, q = _side(), _side()
        del b["parts"]["box"], q["parts"]["box"]
        self.assertEqual(_failed(compare.compare_parts(b, q, self.parts)), [])
        self.assertEqual(_failed(compare.compare_parts(_side(), q, self.parts)),
                         ["box present"])
        self.assertEqual(_failed(compare.compare_parts(b, _side(), self.parts)),
                         ["box present"])

    def test_a_prop_the_qt_side_omits_fails(self):
        q = _side()
        del q["parts"]["box"]["style"]["borderTopColor"]
        self.assertEqual(_failed(compare.compare_parts(_side(), q, self.parts)),
                         ["box declared borderTopColor"])


class TimingTest(unittest.TestCase):
    def test_zero_duration_zero_delay_is_no_transition(self):
        style = {"transitionProperty": "all", "transitionDuration": "0s",
                 "transitionTimingFunction": "ease", "transitionDelay": "0s"}
        self.assertEqual(compare.browser_transitions(style), {})
        self.assertTrue(all(r["pass"] for r in compare.compare_declared_timing(style, [])))

    def test_a_real_transition_is_still_required(self):
        style = {"transitionProperty": "left", "transitionDuration": "0.3s",
                 "transitionTimingFunction": "ease", "transitionDelay": "0s"}
        self.assertEqual(_failed(compare.compare_declared_timing(style, [])),
                         ["animated property set"])


def _frame(style, parts=None, values=None):
    return {"image": Image.new("RGB", (40, 20), (255, 255, 255)), "style": style,
            "parts": parts or {}, "values": values or {}}


def _no_probes(img, style):
    return {}


class FrameValueTest(unittest.TestCase):
    knob = (FrameValue("knob-left", "knob", "left", "px"),)

    def rows(self, b_left, q_left, fvs=None):
        b = _frame({}, {"knob": {"style": {"left": b_left}}})
        q = _frame({}, values={"knob-left": q_left})
        return compare.compare_frame(b, q, _no_probes, fvs or self.knob)

    def test_px_within_tolerance(self):
        self.assertEqual(_failed(self.rows("15.2px", 15.3)), [])

    def test_px_outside_tolerance(self):
        self.assertEqual(_failed(self.rows("15.2px", 16.2)), ["interpolated knob-left (px)"])

    def test_missing_qt_value_fails(self):
        b = _frame({}, {"knob": {"style": {"left": "1px"}}})
        self.assertEqual(_failed(compare.compare_frame(b, _frame({}), _no_probes, self.knob)),
                         ["interpolated knob-left (px)"])

    def test_part_absent_on_both_sides_passes_but_one_sided_fails(self):
        b = _frame({}, {})
        self.assertEqual(_failed(compare.compare_frame(b, _frame({}), _no_probes, self.knob)),
                         [])
        q = _frame({}, values={"knob-left": 3.0})
        self.assertEqual(_failed(compare.compare_frame(b, q, _no_probes, self.knob)),
                         ["interpolated knob-left (px)"])

    def test_root_alpha_and_colour(self):
        fvs = (FrameValue("color", None, "color", "alpha"),
               FrameValue("fill", None, "backgroundColor", "colour"))
        b = _frame({"color": "rgba(0, 0, 0, 0.7)", "backgroundColor": "rgb(200, 200, 200)"})
        q = _frame({}, values={"color": "#B3000000", "fill": "#FFC8C8C9"})
        self.assertEqual(_failed(compare.compare_frame(b, q, _no_probes, fvs)), [])
        q["values"] = {"color": "#CC000000", "fill": "#FFC8C8FF"}
        self.assertEqual(_failed(compare.compare_frame(b, q, _no_probes, fvs)),
                         ["interpolated color (alpha)", "interpolated fill (colour)"])

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            FrameValue("x", None, "left", "furlongs")


def _ease(prop, dur="0.3s"):
    return {"transitionProperty": prop, "transitionDuration": dur,
            "transitionTimingFunction": "ease", "transitionDelay": "0s"}


def _qdecl(prop, part=None, ms=300.0):
    d = {"property": prop, "duration_ms": ms, "delay_ms": 0.0, "easing_type": "BezierSpline",
         "bezier": (0.25, 0.1, 0.25, 1.0)}
    return {**d, "part": part} if part else d


class DeclaredTimingPerPartTest(unittest.TestCase):
    comp = Component(name="x", fomantic_type="module", fomantic_name="checkbox",
                     timing_parts=("knob",))
    none = {"transitionProperty": "all", "transitionDuration": "0s",
            "transitionTimingFunction": "ease", "transitionDelay": "0s"}

    def rows(self, timing, q):
        from harness.run import declared_timing_rows
        return declared_timing_rows(self.comp, compare, timing, q)

    def test_root_and_part_both_compared(self):
        timing = {"s": {None: self.none, "knob": _ease("left")}}
        self.assertEqual(_failed(self.rows(timing, {"s": [_qdecl("left", "knob")]})), [])
        self.assertIn("s knob: left duration_ms",
                      _failed(self.rows(timing, {"s": [_qdecl("left", "knob", 100.0)]})))

    def test_a_part_declaration_on_the_root_fails(self):
        timing = {"s": {None: self.none, "knob": _ease("left")}}
        failed = _failed(self.rows(timing, {"s": [_qdecl("left")]}))
        self.assertIn("s root: animated property set", failed)
        self.assertIn("s knob: animated property set", failed)

    def test_unknown_part_and_unrendered_part_fail(self):
        timing = {"s": {None: self.none}}
        self.assertEqual(len(_failed(self.rows(timing, {"s": [_qdecl("left", "knob")]}))), 1)
        self.assertEqual(len(_failed(self.rows(timing, {"s": [_qdecl("left", "nope")]}))), 1)


class TimingTargetsTest(unittest.TestCase):
    def test_every_transition_specimen_and_the_timing_specimen(self):
        from harness.component import TransitionSample
        c = Component(name="x", fomantic_type="module", fomantic_name="checkbox",
                      transitions=(TransitionSample("a", "hover"), TransitionSample("b", "x"),
                                   TransitionSample("a", "focus")),
                      timing_specimen="c")
        self.assertEqual(c.timing_targets(), ["c", "a", "b"])


class SampleFractionsTest(unittest.TestCase):
    def test_default_five_steps_and_a_sample_that_stops_short_of_the_end(self):
        from harness import run
        from harness.component import TransitionSample
        c = Component(name="x", fomantic_type="module", fomantic_name="checkbox",
                      transitions=(TransitionSample("a", "hover"),
                                   TransitionSample("a", "dismiss", (0.0, 0.5)),))
        self.assertEqual(run.sample_fractions(c),
                         {("a", "hover"): [0.0, 0.25, 0.5, 0.75, 1.0],
                          ("a", "dismiss"): [0.0, 0.5]})


if __name__ == "__main__":
    unittest.main()

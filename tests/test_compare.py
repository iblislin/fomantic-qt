# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 2/3 comparator: tolerances as tightened after the spike (spec section 4)."""

import copy
import unittest

from PIL import Image

from harness import compare
from harness.component import KnownDifference


def _probes(img, style):
    w, h = img.size
    return {"background": (5, h // 2), "edge-top": (w // 2, 0)}


def _side(width=80, height=36, fill=(224, 225, 226)):
    return {
        "rect": {"x": 16, "y": 16, "width": width, "height": height},
        "image": Image.new("RGB", (width, height), fill),
        "style": {
            "backgroundColor": "rgb(224, 225, 226)", "color": "rgba(0, 0, 0, 0.6)",
            "boxShadow": "none", "borderTopLeftRadius": "4px",
            "paddingTop": "11px", "paddingRight": "21px", "paddingBottom": "11px",
            "paddingLeft": "21px", "fontSize": "14px", "fontWeight": "700",
            "opacity": "1",
        },
        "parts": {},
    }


def _failed(rows):
    return sorted(r["metric"] for r in rows if not r["pass"])


class StaticTest(unittest.TestCase):
    def check(self, mutate_q):
        b, q = _side(), _side()
        mutate_q(q)
        return _failed(compare.compare_static(b, q, _probes))

    def test_identical_passes(self):
        self.assertEqual(self.check(lambda q: None), [])

    def test_declared_colour_is_exact(self):
        # One unit in one channel: dE2000 well under 1, still a failure.
        def m(q):
            q["style"]["backgroundColor"] = "rgb(224, 225, 227)"
        self.assertEqual(self.check(m), ["declared backgroundColor"])

    def test_declared_alpha_is_exact(self):
        def m(q):
            q["style"]["color"] = "rgba(0, 0, 0, 0.61)"
        self.assertEqual(self.check(m), ["declared color"])

    def test_transparent_colours_equal_regardless_of_rgb(self):
        b, q = _side(), _side()
        b["style"]["backgroundColor"] = "rgba(0, 0, 0, 0)"
        q["style"]["backgroundColor"] = "rgba(255, 255, 255, 0)"
        self.assertEqual(_failed(compare.compare_static(b, q, _probes)), [])

    def test_declared_padding_is_exact(self):
        def m(q):
            q["style"]["paddingLeft"] = "22px"
        self.assertEqual(self.check(m), ["paddingLeft"])

    def test_measured_geometry_has_one_px(self):
        def plus1(q):
            q["rect"]["width"] += 1
            q["image"] = Image.new("RGB", (81, 36), (224, 225, 226))
        self.assertEqual(self.check(plus1), [])

        def plus2(q):
            q["rect"]["width"] += 2
            q["image"] = Image.new("RGB", (82, 36), (224, 225, 226))
        self.assertEqual(self.check(plus2), ["outer width"])

    def test_pixel_probe_uses_delta_e(self):
        def slight(q):
            q["image"] = Image.new("RGB", (80, 36), (224, 225, 227))
        self.assertEqual(self.check(slight), [])

        def wrong(q):
            q["image"] = Image.new("RGB", (80, 36), (200, 225, 226))
        self.assertEqual(self.check(wrong), ["pixel background", "pixel edge-top"])

    def test_visible_shadow_list_compared(self):
        def m(q):
            q["style"]["boxShadow"] = "rgba(34, 36, 38, 0.15) 0px 0px 0px 1px inset"
        self.assertEqual(self.check(m), ["box-shadow (visible, declared)"])

    def test_invisible_shadows_ignored(self):
        def m(q):
            q["style"]["boxShadow"] = "rgba(0, 0, 0, 0) 0px 0px 0px 1px inset"
        self.assertEqual(self.check(m), [])

    def test_radius_font_weight_opacity_exact(self):
        for prop, val in (("borderTopLeftRadius", "5px"), ("fontSize", "15px"),
                          ("fontWeight", "400"), ("opacity", "0.45")):
            with self.subTest(prop=prop):
                def m(q, prop=prop, val=val):
                    q["style"][prop] = val
                self.assertEqual(len(self.check(m)), 1)


def _icon_side(x=10, y=10, w=14, h=14, color="rgba(0, 0, 0, 0.6)"):
    s = _side()
    s["parts"] = {"icon": {"rect": {"x": 16 + x, "y": 16 + y, "width": w, "height": h},
                           "style": {"color": color}}}
    return s


class KnownDifferenceTest(unittest.TestCase):
    KNOWN = (KnownDifference(("a",), "outer width", 80, 82, 36, "wanted"),)

    def failed(self, qt_width, browser_width=80, specimen="a", known=KNOWN):
        rows = compare.compare_static(_side(browser_width), _side(qt_width), lambda img, s: {})
        return _failed(compare.apply_known(rows, specimen, known))

    def test_only_the_exact_values_pass(self):
        self.assertEqual(self.failed(82), [])
        self.assertEqual(self.failed(83), ["outer width"])
        self.assertEqual(self.failed(81), ["outer width"], "within 1 px, but another value")
        self.assertEqual(self.failed(80), ["outer width"], "equal now: the entry must go")
        self.assertEqual(self.failed(83, 81), ["outer width"], "the same 2 px, other values")

    def test_it_is_for_its_specimen_and_its_row_only(self):
        self.assertEqual(self.failed(82, specimen="b"), ["outer width"])
        gone = (KnownDifference(("a",), "no such row", 80, 82, 36, "wanted"),)
        self.assertEqual(self.failed(80, known=gone), ["no such row"])


class PartTest(unittest.TestCase):
    parts = (compare.Part("icon", "i.icon", "icon"),)

    def rows(self, b, q):
        return compare.compare_parts(b, q, self.parts)

    def test_icon_glyph_is_na_and_box_colour_alignment_compared(self):
        rows = self.rows(_icon_side(), _icon_side())
        self.assertTrue(all(r["pass"] for r in rows))
        glyph = [r for r in rows if r["metric"] == "icon glyph shape"]
        self.assertEqual(len(glyph), 1)
        self.assertTrue(glyph[0]["na"])
        metrics = {r["metric"] for r in rows}
        self.assertTrue({"icon width", "icon height", "icon declared color",
                         "icon vertical centre"} <= metrics, metrics)

    def test_glyph_shape_row_names_the_sets_of_the_part(self):
        default = [r for r in self.rows(_icon_side(), _icon_side())
                   if r["metric"] == "icon glyph shape"][0]
        self.assertEqual((default["browser"], default["qt"], default["detail"]),
                         ("Font Awesome", "Phosphor", "n/a: different icon set"))
        parts = (compare.Part("icon", "i.icon", "icon",
                              shape_na=("Twemoji", "Noto Emoji", "different emoji set")),)
        row = [r for r in compare.compare_parts(_icon_side(), _icon_side(), parts)
               if r["metric"] == "icon glyph shape"][0]
        self.assertEqual((row["browser"], row["qt"], row["detail"], row["na"], row["pass"]),
                         ("Twemoji", "Noto Emoji", "n/a: different emoji set", True, True))

    def test_icon_colour_exact(self):
        rows = self.rows(_icon_side(), _icon_side(color="rgba(0, 0, 0, 0.61)"))
        self.assertEqual(_failed(rows), ["icon declared color"])

    def test_icon_misaligned(self):
        rows = self.rows(_icon_side(), _icon_side(y=12))
        self.assertIn("icon vertical centre", _failed(rows))

    def test_icon_box_size(self):
        rows = self.rows(_icon_side(), _icon_side(w=16))
        self.assertIn("icon width", _failed(rows))

    def test_missing_part_fails(self):
        q = _side()
        rows = self.rows(_icon_side(), q)
        self.assertEqual(_failed(rows), ["icon present"])

    def test_part_absent_on_both_sides_passes_visibly(self):
        # e.g. a label without `pointing` has no arrow in either rendering
        rows = self.rows(_side(), _side())
        self.assertEqual([(r["metric"], r["pass"]) for r in rows], [("icon present", True)])
        self.assertIn("absent on both sides", rows[0]["detail"])

    def test_part_only_on_qt_fails(self):
        self.assertEqual(_failed(self.rows(_side(), _icon_side())), ["icon present"])

    def test_mask_removes_icon_area(self):
        a = Image.new("RGB", (40, 20), (255, 255, 255))
        b = a.copy()
        b.paste((0, 0, 0), (10, 5, 20, 15))  # a different "glyph"
        rect = {"x": 10, "y": 5, "width": 10, "height": 10}
        ma, mb = compare.mask_rects(a, [rect]), compare.mask_rects(b, [rect])
        self.assertEqual(ma.tobytes(), mb.tobytes())
        self.assertNotEqual(a.tobytes(), b.tobytes())  # control

    def test_icon_rects_relative_to_image(self):
        side = _icon_side()
        self.assertEqual(compare.icon_rects(side, self.parts),
                         [{"x": 10, "y": 10, "width": 14, "height": 14}])


class DeclaredExtraTest(unittest.TestCase):
    """Component.declared_extra: extra root properties, compared exactly."""

    extra = ("borderTopColor", "borderTopWidth")

    def sides(self):
        b, q = _side(), _side()
        for s in (b, q):
            s["style"].update({"borderTopColor": "rgba(34, 36, 38, 0.15)",
                               "borderTopWidth": "1px"})
        return b, q

    def rows(self, b, q):
        return compare.compare_static(b, q, _probes, declared_extra=self.extra)

    def test_equal_passes_and_is_reported(self):
        b, q = self.sides()
        rows = self.rows(b, q)
        self.assertEqual(_failed(rows), [])
        metrics = {r["metric"] for r in rows}
        self.assertTrue({"declared borderTopColor", "declared borderTopWidth"} <= metrics)

    def test_colour_exact(self):
        b, q = self.sides()
        q["style"]["borderTopColor"] = "rgba(34, 36, 38, 0.16)"
        self.assertEqual(_failed(self.rows(b, q)), ["declared borderTopColor"])

    def test_length_exact(self):
        b, q = self.sides()
        q["style"]["borderTopWidth"] = "2px"
        self.assertEqual(_failed(self.rows(b, q)), ["declared borderTopWidth"])

    def test_missing_on_qt_fails(self):
        b, q = self.sides()
        del q["style"]["borderTopWidth"]
        self.assertEqual(_failed(self.rows(b, q)), ["declared borderTopWidth"])

    def test_text_values_compared_as_text(self):
        b, q = self.sides()
        for s in (b, q):
            s["style"]["borderTopStyle"] = "solid"
        q["style"]["borderTopStyle"] = "dashed"
        rows = compare.compare_static(b, q, _probes, declared_extra=("borderTopStyle",))
        self.assertEqual(_failed(rows), ["declared borderTopStyle"])


class PseudoPartTest(unittest.TestCase):
    """A pseudo-element part: no rect; declared exact, measured +-1 px."""

    parts = (compare.Part("arrow", "", pseudo="::before",
                          declared=("borderTopWidth",), measured=("width",)),)

    def side(self, **style):
        s = _side()
        st = {"color": "rgba(0, 0, 0, 0.6)", "backgroundColor": "rgb(232, 232, 232)",
              "borderTopWidth": "1px", "width": "7.98438px"}
        st.update(style)
        s["parts"] = {"arrow": {"style": st}}
        return s

    def rows(self, b, q):
        return compare.compare_parts(b, q, self.parts)

    def test_equal_passes_without_rect(self):
        rows = self.rows(self.side(), self.side(width="7.9992px"))
        self.assertEqual(_failed(rows), [])
        na = [r for r in rows if r["na"]]
        self.assertEqual([r["metric"] for r in na], ["arrow rect"])
        metrics = {r["metric"] for r in rows}
        self.assertTrue({"arrow declared borderTopWidth", "arrow width",
                         "arrow declared backgroundColor"} <= metrics, metrics)

    def test_measured_tolerance(self):
        self.assertEqual(_failed(self.rows(self.side(), self.side(width="9.5px"))),
                         ["arrow width"])

    def test_declared_exact(self):
        self.assertEqual(_failed(self.rows(self.side(), self.side(borderTopWidth="0px"))),
                         ["arrow declared borderTopWidth"])

    def test_background_exact(self):
        q = self.side(backgroundColor="rgb(232, 232, 233)")
        self.assertEqual(_failed(self.rows(self.side(), q)),
                         ["arrow declared backgroundColor"])

    def test_missing_measured_on_qt_fails(self):
        q = self.side()
        del q["parts"]["arrow"]["style"]["width"]
        self.assertEqual(_failed(self.rows(self.side(), q)), ["arrow width"])


class OutsetTest(unittest.TestCase):
    def test_icon_rects_shift_by_outset(self):
        side = _icon_side()
        parts = (compare.Part("icon", "i.icon", "icon"),)
        self.assertEqual(compare.icon_rects(side, parts, outset=8),
                         [{"x": 18, "y": 18, "width": 14, "height": 14}])


class FramePartsTest(unittest.TestCase):
    """qt_frame_parts: interpolated part values against the browser's."""

    parts = (compare.Part("sheen", ".bar", pseudo="::after",
                          declared=("opacity",), measured=("width",)),)

    def sides(self, q_vals):
        b, q = _side(), _side()
        b["parts"] = {"sheen": {"style": {"opacity": "0.15", "width": "40px",
                                          "color": "x", "backgroundColor": "x"}}}
        q["values"] = {"color": "#99000000"}
        q["frame_parts"] = {"sheen": q_vals}
        return b, q

    def test_within_tolerance(self):
        b, q = self.sides({"opacity": "0.155", "width": "40.4px"})
        self.assertEqual(_failed(compare.compare_frame(b, q, _probes, parts=self.parts)), [])

    def test_out_of_tolerance(self):
        b, q = self.sides({"opacity": "0.2", "width": "42px"})
        self.assertEqual(_failed(compare.compare_frame(b, q, _probes, parts=self.parts)),
                         ["sheen interpolated opacity", "sheen interpolated width"])

    def test_transform_matrix_within_tolerance(self):
        parts = (compare.Part("sheen", ".bar", pseudo="::after", declared=("transform",)),)
        b, q = self.sides({"transform": "matrix(0.254, 0, 0, 1, 0, 0)"})
        b["parts"]["sheen"]["style"]["transform"] = "matrix(0.25, 0, 0, 1, 0, 0)"
        self.assertEqual(_failed(compare.compare_frame(b, q, _probes, parts=parts)), [])
        q["frame_parts"]["sheen"]["transform"] = "matrix(0.3, 0, 0, 1, 0, 0)"
        self.assertEqual(_failed(compare.compare_frame(b, q, _probes, parts=parts)),
                         ["sheen interpolated transform"])

    def test_transform_none_is_the_identity_matrix(self):
        """A finished animation computes `transform: none`; a frame at progress 1
        may be written as the identity matrix by the other side."""
        parts = (compare.Part("menu", ".menu", declared=("transform",)),)
        for bv, qv, expected in (("none", "none", []),
                                 ("none", "matrix(1, 0, 0, 1.000000, 0, 0)", []),
                                 ("matrix(1, 0, 0, 1, 0, 0)", "none", []),
                                 ("none", "matrix(1, 0, 0, 0.5, 0, 0)",
                                  ["menu interpolated transform"])):
            with self.subTest(browser=bv, qt=qv):
                b, q = self.sides({"transform": qv})
                b["parts"] = {"menu": {"style": {"transform": bv}}}
                q["frame_parts"] = {"menu": {"transform": qv}}
                self.assertEqual(_failed(compare.compare_frame(b, q, _probes, parts=parts)),
                                 expected)

    def test_a_part_only_qt_reports_is_a_failing_row_not_an_error(self):
        """A menu that finished sliding out is not rendered in the browser; Qt, on a
        slower animation, still reports it."""
        b, q = self.sides({"opacity": "0.15"})
        b["parts"] = {}
        rows = compare.compare_frame(b, q, _probes, parts=self.parts)
        self.assertEqual(_failed(rows), ["sheen present in frame"])

    def test_none_is_the_identity_transform(self):
        parts = (compare.Part("sheen", ".bar", pseudo="::after", declared=("transform",)),)
        for browser, qt, ok in (("none", "matrix(1, 0, 0, 1, 0, 0)", True),
                                ("matrix(1, 0, 0, 1, 0, 0)", "none", True),
                                ("none", "none", True),
                                ("none", "matrix(0.9, 0, 0, 0.9, 0, 0)", False)):
            with self.subTest(browser=browser, qt=qt):
                b, q = self.sides({"transform": qt})
                b["parts"]["sheen"]["style"]["transform"] = browser
                failed = _failed(compare.compare_frame(b, q, _probes, parts=parts))
                self.assertEqual(failed, [] if ok else ["sheen interpolated transform"])

    def test_unknown_part_or_prop_is_an_error(self):
        b, q = self.sides({"height": "1px"})
        with self.assertRaises(KeyError):
            compare.compare_frame(b, q, _probes, parts=self.parts)


class FrameTest(unittest.TestCase):
    def test_interpolated_alpha(self):
        b, q = _side(), _side()
        b["style"]["color"] = "rgba(0, 0, 0, 0.7)"
        q["values"] = {"color": "#B3000000"}  # 179/255 = 0.702
        fvs = (compare.FrameValue("color", None, "color", "alpha"),)
        rows = compare.compare_frame(b, q, _probes, fvs)
        self.assertEqual(_failed(rows), [])
        q2 = copy.deepcopy(q)
        q2["values"] = {"color": "#CC000000"}  # 0.8
        self.assertEqual(_failed(compare.compare_frame(b, q2, _probes, fvs)),
                         ["interpolated color (alpha)"])


class PixelProbeOutsideCapture(unittest.TestCase):
    """A probe outside a capture is a failing row, not an exception (which would make the
    tier ERROR and a mutation uncountable as caught)."""

    def test_probe_outside_either_capture_fails_without_raising(self):
        img = Image.new("RGB", (10, 10), (255, 255, 255))
        rows = compare._pixel_rows(img, img, {"a": (2, 2), "b": (12, 3), "c": (3, 3)},
                                   {"a": (2, 2), "b": (2, 2), "c": (3, 40)})
        by = {r["metric"]: r for r in rows}
        self.assertTrue(by["pixel a"]["pass"])
        self.assertFalse(by["pixel b"]["pass"])
        self.assertFalse(by["pixel c"]["pass"])
        self.assertEqual(by["pixel b"]["detail"], "probe outside the capture")

    def test_probe_missing_on_the_qt_side_fails(self):
        img = Image.new("RGB", (10, 10), (255, 255, 255))
        rows = compare._pixel_rows(img, img, {"a": (2, 2)}, {})
        self.assertFalse(rows[0]["pass"])


class RegionProbe(unittest.TestCase):
    """A probe of four numbers is the mean colour of a region, half-open."""

    @staticmethod
    def stripe(row: int) -> Image.Image:
        img = Image.new("RGB", (10, 10), (255, 255, 255))
        for x in range(2, 8):
            img.putpixel((x, row), (0, 0, 0))     # one dark row, as a letter's foot
        return img

    def test_the_mean_of_a_region_is_compared(self):
        a = self.stripe(4)
        rows = compare._pixel_rows(a, a, {"s": (2, 3, 8, 5)}, {"s": (2, 3, 8, 5)})
        self.assertTrue(rows[0]["pass"])
        self.assertEqual(rows[0]["browser"], "(127.5, 127.5, 127.5)")

    def test_a_pixel_of_movement_changes_the_mean(self):
        rows = compare._pixel_rows(self.stripe(4), self.stripe(5), {"s": (2, 4, 8, 6)},
                                   {"s": (2, 4, 8, 6)})
        self.assertTrue(rows[0]["pass"])        # still inside the region: the same mean
        rows = compare._pixel_rows(self.stripe(4), self.stripe(5), {"s": (2, 3, 8, 5)},
                                   {"s": (2, 3, 8, 5)})
        self.assertFalse(rows[0]["pass"])       # the dark row left it

    def test_a_region_outside_a_capture_fails_without_raising(self):
        img = self.stripe(4)
        for region in ((2, 3, 8, 11), (-1, 3, 8, 5), (5, 3, 5, 5)):
            rows = compare._pixel_rows(img, img, {"s": region}, {"s": region})
            self.assertFalse(rows[0]["pass"], region)
            self.assertEqual(rows[0]["detail"], "probe outside the capture")


if __name__ == "__main__":
    unittest.main()

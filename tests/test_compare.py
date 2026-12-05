# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 2/3 comparator: tolerances as tightened after the spike (spec section 4)."""

import copy
import unittest

from PIL import Image

from harness import compare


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


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Small-text probes at a larger device pixel ratio (spec, decided 2026-12-07): the plan,
the comparison, both drivers' scaled captures and the text probes of ``_ink``."""

import os
import unittest

from PIL import Image

from harness import compare, run
from harness.component import Component

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class _Scaled(Component):
    def __init__(self, scales):
        super().__init__(name="x", fomantic_type="element", fomantic_name="x")
        self._scales = scales

    def probe_scales_for(self, specimen_id):
        return self._scales.get(specimen_id, ())


class ScaledPlanTest(unittest.TestCase):
    def test_groups_keys_by_scale_in_plan_order(self):
        comp = _Scaled({"a": (4,), "b": (3, 4)})
        plan = [("a", "default"), ("c", "default"), ("b", "default"), ("a", "hover")]
        self.assertEqual(run.scaled_plan(comp, plan),
                         {3: [("b", "default")],
                          4: [("a", "default"), ("b", "default"), ("a", "hover")]})

    def test_nothing_scaled_by_default(self):
        comp = Component(name="x", fomantic_type="element", fomantic_name="x")
        self.assertEqual(comp.probe_scales_for("a"), ())
        self.assertEqual(run.scaled_plan(comp, [("a", "default")]), {})

    def test_a_scale_must_be_an_integer_above_one(self):
        for bad in (1, 2.5, 0):
            with self.assertRaises(ValueError, msg=bad):
                run.scaled_plan(_Scaled({"a": (bad,)}), [("a", "default")])

    def test_the_default_scaled_probes_refuse_loudly(self):
        comp = Component(name="x", fomantic_type="element", fomantic_name="x")
        with self.assertRaises(NotImplementedError):
            comp.scaled_probe_points_for("a", 4, None, {})


def _side(scaled):
    return {"style": {}, "scaled": scaled}


class CompareScaledTest(unittest.TestCase):
    """Same dE2000 as any probe; a missing capture or an empty probe set fails."""

    @staticmethod
    def probes(scale, img, style):
        return {"ink": (scale, scale)}

    def test_equal_pixels_pass_with_the_scale_in_the_label(self):
        img = Image.new("RGB", (8, 8), (33, 33, 33))
        rows = compare.compare_scaled(_side({4: img}), _side({4: img}), (4,), self.probes)
        self.assertEqual([(r["metric"], r["pass"]) for r in rows], [("pixel @4x ink", True)])

    def test_the_tolerance_is_de_max(self):
        b = Image.new("RGB", (8, 8), (33, 33, 33))
        q = Image.new("RGB", (8, 8), (40, 40, 40))   # dE2000 ~2.7
        rows = compare.compare_scaled(_side({4: b}), _side({4: q}), (4,), self.probes)
        self.assertFalse(rows[0]["pass"])
        self.assertIn("dE2000=", rows[0]["detail"])

    def test_each_side_is_probed_on_its_own_image(self):
        seen = []

        def probes(scale, img, style):
            seen.append(img.getpixel((0, 0)))
            return {"p": (0, 0)}
        b, q = Image.new("RGB", (2, 2), (1, 1, 1)), Image.new("RGB", (2, 2), (2, 2, 2))
        compare.compare_scaled(_side({3: b}), _side({3: q}), (3,), probes)
        self.assertEqual(seen, [(1, 1, 1), (2, 2, 2)])

    def test_a_capture_missing_on_a_side_fails(self):
        img = Image.new("RGB", (8, 8))
        for b, q in ((_side({4: img}), _side({})), (_side({}), _side({4: img}))):
            rows = compare.compare_scaled(b, q, (4,), self.probes)
            self.assertEqual([r["pass"] for r in rows], [False])
            self.assertEqual(rows[0]["metric"], "capture @4x")

    def test_a_scale_without_probes_fails(self):
        img = Image.new("RGB", (8, 8))
        rows = compare.compare_scaled(_side({4: img}), _side({4: img}), (4,),
                                      lambda s, i, st: {})
        self.assertEqual([(r["metric"], r["pass"]) for r in rows], [("probes @4x", False)])

    def test_region_probes_are_means(self):
        b = Image.new("RGB", (8, 8), (255, 255, 255))
        q = b.copy()
        q.paste((0, 0, 0), (0, 0, 8, 2))              # a quarter of the region inked
        rows = compare.compare_scaled(_side({2: b}), _side({2: q}), (2,),
                                      lambda s, i, st: {"cover": (0, 0, 8, 8)})
        self.assertFalse(rows[0]["pass"])
        self.assertEqual(rows[0]["qt"], "(191.25, 191.25, 191.25)")


class BrowserScaledCaptureTest(unittest.TestCase):
    """At a deviceScaleFactor above 1 the capture is a clip of the 1x area; at 1x the
    viewport screenshot is cropped as before."""

    def _driver(self, scale, outset=0):
        from harness import browser_driver
        drv = object.__new__(browser_driver.BrowserDriver)
        drv.component = Component(name="x", fomantic_type="element", fomantic_name="x",
                                  capture_outset=outset)
        drv.scale = scale
        return drv

    def test_capture_area_truncates_the_origin_rounds_the_size_and_adds_the_outset(self):
        drv = self._driver(4, outset=2)
        self.assertEqual(drv.capture_area({"x": 40.0, "y": 402.875, "width": 136.125,
                                           "height": 17.140625}),
                         {"x": 38, "y": 400, "width": 140, "height": 21})

    def test_scaled_capture_is_a_clip_of_the_area(self):
        drv = self._driver(4)
        calls = []
        drv.stable_screenshot = lambda **kw: calls.append(kw) or "img"
        drv.crop = lambda *a: self.fail("a scaled capture is not cut from the viewport")
        self.assertEqual(drv._settled_image({"x": 3.5, "y": 7, "width": 10, "height": 5}),
                         "img")
        self.assertEqual(calls, [{"clip": {"x": 3, "y": 7, "width": 10, "height": 5}}])

    def test_1x_capture_crops_the_viewport(self):
        drv = self._driver(1)
        shot = Image.new("RGB", (40, 40))
        shot.putpixel((3, 7), (9, 9, 9))
        drv.stable_screenshot = lambda **kw: self.assertEqual(kw, {}) or shot
        img = drv._settled_image({"x": 3.5, "y": 7, "width": 10, "height": 5})
        self.assertEqual(img.size, (10, 5))
        self.assertEqual(img.getpixel((0, 0)), (9, 9, 9))


class QtScaledGrabTest(unittest.TestCase):
    """grab_widget(scale=s) is the same page area rendered at device pixel ratio s."""

    def test_the_scaled_grab_is_the_area_magnified(self):
        from PySide6.QtGui import QColor, QPainter
        from PySide6.QtWidgets import QWidget

        from harness import qt_driver
        qt_driver.app()

        class Block(QWidget):
            def paintEvent(self, _):
                p = QPainter(self)
                p.fillRect(2, 1, 3, 2, QColor(200, 0, 0))   # logical px
                p.end()

        class Comp(Component):
            def specimens(self):
                from harness.component import Specimen
                return [Specimen("blk", "v", "div", "", "", "", ("default",))]

            def qt_build(self, specimen, parent):
                w = Block(parent)
                w.resize(8, 4)
                return w

        comp = Comp(name="x", fomantic_type="element", fomantic_name="x", viewport=(40, 40))
        page = qt_driver.Page(comp, comp.specimens())
        try:
            one = page.grab_widget("blk")
            four = page.grab_widget("blk", scale=4)
        finally:
            qt_driver.dispose(page)
        self.assertEqual(one.size, (8, 4))
        self.assertEqual(four.size, (32, 16))
        for x in range(32):
            for y in range(16):
                self.assertEqual(four.getpixel((x, y)), one.getpixel((x // 4, y // 4)), (x, y))


class InkTest(unittest.TestCase):
    def test_solid_ink_is_a_flat_interior_pixel_not_an_overlap_seam(self):
        from harness.components._ink import solid_ink
        img = Image.new("RGB", (20, 12), (255, 255, 255))
        img.paste((33, 33, 33), (2, 2, 14, 10))      # a stroke 12 x 8
        img.paste((22, 22, 22), (8, 2, 9, 10))       # a 1 px seam where two glyphs overlap
        x, y = solid_ink(img, (0, 0, 20, 12), (255, 255, 255))
        self.assertEqual(img.getpixel((x, y)), (33, 33, 33))

    def test_solid_ink_without_a_flat_pixel_is_the_darkest(self):
        from harness.components._ink import solid_ink
        img = Image.new("RGB", (10, 10), (255, 255, 255))
        img.putpixel((4, 4), (60, 60, 60))           # a hairline: nothing flat
        self.assertEqual(solid_ink(img, (0, 0, 10, 10), (255, 255, 255)), (4, 4))

    def test_scaled_run_probes_box_and_select(self):
        from harness.components._ink import (SCALED_PAD_X, SCALED_PAD_Y,
                                             scaled_run_probes)
        img = Image.new("RGB", (400, 120), (255, 255, 255))
        runs = [(10.0, 20.0, 5.0, 12.0, ""), (12.0, 30.0, 40.0, 14.0, "i")]
        pts = scaled_run_probes(img, runs, 4, select={0})
        self.assertEqual(sorted(pts), ["cover-0", "ink-0"])
        x0, y0, x1, y1 = pts["cover-0"]
        self.assertEqual((x0, y0), (int((5 - SCALED_PAD_X) * 4),
                                    int((12 - 8 - SCALED_PAD_Y) * 4)))
        self.assertEqual((x1, y1), (int((25 + SCALED_PAD_X) * 4) + 1,
                                    int((12 + 2.5 + SCALED_PAD_Y) * 4) + 1))
        self.assertEqual(sorted(scaled_run_probes(img, runs, 4)),
                         ["cover-0", "cover-1", "ink-0", "ink-1"])


class PaintTextMutationTest(unittest.TestCase):
    """The shared paint mutation lightens or embolden the selected runs only, through the
    module's ``font`` and QPainter's pen, and leaves the declared colour alone."""

    def _ink(self, widget):
        from harness import qt_driver
        import numpy as np
        a = np.asarray(qt_driver.to_pil(widget.grab().toImage()).convert("L"), dtype=int)
        return int(a.min()), int((255 - a).sum())

    def test_lighter_and_bolder_on_selected_runs_only(self):
        from PySide6.QtGui import QPainter

        from fomantic_qt import text
        from harness import qt_driver
        from harness.components._ink import paint_text_mutation
        qt_driver.app()
        saved = (text.font, QPainter.setPen, QPainter.drawText)

        def restore():
            text.font, QPainter.setPen, QPainter.drawText = saved
        self.addCleanup(restore)
        w = text.Text("Text", size="huge")
        w.resize(w.sizeHint())
        dark, ink = self._ink(w)
        declared = w.style_now().color.name()

        paint_text_mutation("text", select=lambda px_, wt: px_ < 20, lighter=40)()
        self.assertEqual(self._ink(w)[0], dark, "a 42 px run is not selected")
        restore()
        paint_text_mutation("text", select=lambda px_, wt: True, lighter=40)()
        self.assertGreater(self._ink(w)[0], dark + 25)   # 40 levels under the text's alpha
        self.assertEqual(w.style_now().color.name(), declared)
        restore()
        paint_text_mutation("text", select=lambda px_, wt: True, weight=700)()
        self.assertGreater(self._ink(w)[1], ink * 1.1)


if __name__ == "__main__":
    unittest.main()

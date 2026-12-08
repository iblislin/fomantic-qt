# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Ring probes (GitHub issue 5): the circumference of a loader's ring is read at every angle,
so a track painted as four fragments fails where the compass-point probes still agree. The
border painter's per-side regions of a circle are checked on rendered pixels too."""

import math
import os
import unittest

from PIL import Image, ImageDraw
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter

from fomantic_qt._box import Box, paint_box
from harness import compare
from harness.component import Component, RingProbe

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TRACK, ARC = "rgba(0, 0, 0, 0.1)", "rgba(0, 0, 0, 0.87)"
CX = CY = 30.0
R, BW = 20.0, 2.0
TRACK_RGB, ARC_RGB = (230, 230, 230), (33, 33, 33)


def ring_image(track_degrees=((0, 360),), arc_degrees=((225, 315),), size=60) -> Image.Image:
    """White image with the track over the given angle ranges (PIL degrees: 0 = right, clockwise)
    and the arc over its own; the default is a whole track with a 90 degree arc at the top."""
    img = Image.new("RGB", (size, size), (255, 255, 255))
    d = ImageDraw.Draw(img)
    box = [CX - R - BW / 2, CY - R - BW / 2, CX + R + BW / 2, CY + R + BW / 2]
    for a0, a1 in track_degrees:
        d.arc(box, a0, a1, fill=TRACK_RGB, width=int(BW))
    for a0, a1 in arc_degrees:
        d.arc(box, a0, a1, fill=ARC_RGB, width=int(BW))
    return img


def probe(**over) -> RingProbe:
    return RingProbe(**{"name": "r", "cx": CX, "cy": CY, "radius": R, "track": TRACK, "arc": ARC,
                        **over})


class RingScanTest(unittest.TestCase):
    def test_a_whole_track_with_a_quarter_arc_reads_as_both(self):
        s = compare.ring_scan(ring_image(), probe())
        self.assertEqual(s["n"], compare.RING_SAMPLES)
        self.assertGreaterEqual(s["track_share"], compare.RING_MIN_TRACK)
        self.assertAlmostEqual(s["arc_share"], 0.25, delta=0.03)

    def test_the_arc_is_not_counted_against_the_track(self):
        # a half-turn arc leaves half the circle: the track on that half is still complete
        s = compare.ring_scan(ring_image(arc_degrees=((180, 360),)), probe(arc_share=0.5))
        self.assertGreaterEqual(s["track_share"], compare.RING_MIN_TRACK)
        self.assertAlmostEqual(s["arc_share"], 0.5, delta=0.03)

    def test_half_a_track_is_not_a_circle(self):
        s = compare.ring_scan(ring_image(track_degrees=((0, 180),)), probe())
        self.assertLess(s["track_share"], 0.7)

    def test_four_fragments_round_the_compass_points_are_not_a_circle(self):
        frags = tuple((c - 12, c + 12) for c in (0, 90, 180, 270))
        s = compare.ring_scan(ring_image(track_degrees=frags, arc_degrees=()), probe())
        self.assertLess(s["track_share"], 0.5)

    def test_a_ring_outside_the_image_reads_nothing(self):
        s = compare.ring_scan(ring_image(), probe(cx=500.0))
        self.assertEqual(s["n"], 0)

    def test_an_arc_no_stronger_than_the_track_is_refused(self):
        with self.assertRaises(ValueError):
            compare.ring_scan(ring_image(), probe(arc=TRACK))


class CompareRingsTest(unittest.TestCase):
    def rows(self, b_img, q_img, bp=None, qp=None):
        return compare.compare_rings(b_img, q_img, bp if bp is not None else (probe(),),
                                     qp if qp is not None else (probe(),))

    def test_two_whole_rings_pass(self):
        rows = self.rows(ring_image(), ring_image())
        self.assertEqual([r["metric"] for r in rows], ["ring r track", "ring r arc"])
        self.assertTrue(all(r["pass"] for r in rows), rows)

    def test_a_half_track_on_the_qt_side_fails_and_names_the_side(self):
        rows = self.rows(ring_image(), ring_image(track_degrees=((0, 180),)))
        track = next(r for r in rows if r["metric"] == "ring r track")
        self.assertFalse(track["pass"])
        self.assertGreaterEqual(float(track["browser"]), 0.9)
        self.assertLess(float(track["qt"]), 0.9)

    def test_a_half_track_on_the_browser_side_fails_too(self):
        rows = self.rows(ring_image(track_degrees=((0, 180),)), ring_image())
        self.assertFalse(next(r for r in rows if r["metric"] == "ring r track")["pass"])

    def test_a_missing_or_short_arc_fails(self):
        rows = self.rows(ring_image(), ring_image(arc_degrees=((250, 290),)))
        self.assertFalse(next(r for r in rows if r["metric"] == "ring r arc")["pass"])
        rows = self.rows(ring_image(), ring_image(arc_degrees=()))
        self.assertFalse(next(r for r in rows if r["metric"] == "ring r arc")["pass"])

    def test_a_ring_outside_either_capture_is_a_failing_row_not_a_pass(self):
        rows = self.rows(ring_image(), ring_image(), qp=(probe(cx=500.0),))
        self.assertEqual([r["metric"] for r in rows], ["ring r read"])
        self.assertFalse(rows[0]["pass"])

    def test_a_probe_declared_on_one_side_only_fails(self):
        rows = self.rows(ring_image(), ring_image(), qp=(probe(name="other"),))
        self.assertEqual(len(rows), 2)
        self.assertFalse(any(r["pass"] for r in rows))
        rows = self.rows(ring_image(), ring_image(), qp=())
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["pass"])

    def test_no_ring_on_either_side_compares_nothing(self):
        self.assertEqual(self.rows(ring_image(), ring_image(), bp=(), qp=()), [])

    def test_the_component_default_declares_no_ring(self):
        comp = Component(name="x", fomantic_type="element", fomantic_name="x")
        self.assertEqual(comp.ring_probes_for("a", 1, None, {}), ())

    def test_compare_static_carries_the_ring_rows(self):
        img = ring_image()
        side = {"image": img, "style": {"backgroundColor": "rgba(0, 0, 0, 0)",
                                        "color": "rgb(0, 0, 0)", "boxShadow": "none",
                                        "borderTopLeftRadius": "0px", "paddingTop": "0px",
                                        "paddingRight": "0px", "paddingBottom": "0px",
                                        "paddingLeft": "0px", "fontSize": "14px",
                                        "fontWeight": "400", "opacity": "1"},
                "rect": {"width": 60, "height": 60}}
        rows = compare.compare_static(side, side, lambda i, s: {}, ring_fn=lambda i, s: (probe(),))
        self.assertTrue([r for r in rows if r["metric"] == "ring r track" and r["pass"]])


class CircleBorderSidesTest(unittest.TestCase):
    """`_box._side_region` on a circle (`border-radius: 500rem`): four 90 degree sectors."""

    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    @staticmethod
    def render(radius, sides=None, w=42, h=42, bw=2.0) -> QImage:
        clear = QColor(0, 0, 0, 0)
        top, right, bottom, left = sides or (QColor(255, 0, 0), QColor(0, 160, 0),
                                             QColor(0, 0, 255), QColor(200, 200, 0))
        box = Box(background=clear, color=top, border_width=(bw,) * 4, border_color=top,
                  side_colors=(top, right, bottom, left), radius=radius)
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(QColor("#ffffff"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_box(p, QRectF(0, 0, w, h), box)
        p.end()
        return img

    @staticmethod
    def colour_at(img, cx, cy, r, deg):
        a = math.radians(deg)      # 0 = top, clockwise
        c = img.pixelColor(int(cx + r * math.sin(a)), int(cy - r * math.cos(a)))
        return (c.red(), c.green(), c.blue())

    def test_every_angle_of_the_ring_is_owned_by_the_side_its_diagonals_give(self):
        img = self.render(21.0)
        want = {"top": (255, 0, 0), "right": (0, 160, 0), "bottom": (0, 0, 255),
                "left": (200, 200, 0)}
        for side, centre in (("top", 0), ("right", 90), ("bottom", 180), ("left", 270)):
            for off in (-35, -20, 0, 20, 35):     # inside the sector, clear of the diagonals
                got = self.colour_at(img, 21, 21, 20, centre + off)
                # a pixel on the curve is part coverage: within a few levels of the side's colour
                self.assertTrue(all(abs(g - w) <= 10 for g, w in zip(got, want[side])),
                                (side, off, got))

    def test_nothing_is_missing_round_the_ring(self):
        img = self.render(21.0)
        for deg in range(0, 360, 5):
            if deg % 90 in (43, 44, 45, 46, 47):
                continue
            self.assertNotEqual(self.colour_at(img, 21, 21, 20, deg), (255, 255, 255), deg)

    def test_a_pill_splits_at_the_centres_of_its_end_arcs(self):
        img = self.render(1000.0, w=80, h=20)       # radius clamps to 10
        self.assertEqual(self.colour_at(img, 40, 10, 9, 0), (255, 0, 0))
        self.assertEqual(self.colour_at(img, 40, 10, 9, 180), (0, 0, 255))
        self.assertEqual(img.pixelColor(1, 10).getRgb()[:3], (200, 200, 0))   # left end
        self.assertEqual(img.pixelColor(78, 10).getRgb()[:3], (0, 160, 0))   # right end

    def test_a_square_box_keeps_its_mitred_corners(self):
        img = self.render(0.0, w=20, h=20)
        self.assertEqual(img.pixelColor(10, 0).getRgb()[:3], (255, 0, 0))
        self.assertEqual(img.pixelColor(19, 10).getRgb()[:3], (0, 160, 0))
        self.assertEqual(img.pixelColor(10, 19).getRgb()[:3], (0, 0, 255))
        self.assertEqual(img.pixelColor(0, 10).getRgb()[:3], (200, 200, 0))
        # the corner pixel on the diagonal: top owns above it, left below it
        self.assertEqual(img.pixelColor(5, 0).getRgb()[:3], (255, 0, 0))
        self.assertEqual(img.pixelColor(0, 5).getRgb()[:3], (200, 200, 0))

    def test_sides_sharing_a_colour_leave_no_seam(self):
        grey = QColor(100, 100, 100)
        split = self.render(21.0, sides=(QColor(0, 0, 0), grey, grey, grey))
        whole = self.render(21.0, sides=(grey, grey, grey, grey))
        # below the arc's sector the three grey sides meet along the diagonals. Two opaque fills
        # that each half cover a pixel leave a quarter of the page showing through (a pale seam
        # of ~40 levels); merged into one fill, the picture equals a ring painted in one colour
        # up to the curve's own anti-aliasing (a level or two).
        worst = max(abs(split.pixelColor(x, y).red() - whole.pixelColor(x, y).red())
                    for y in range(24, 42) for x in range(42))
        self.assertLessEqual(worst, 3)


if __name__ == "__main__":
    unittest.main()

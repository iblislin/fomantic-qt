# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``_box.outer_shadow``: a large box has the pixels of the whole render, but not its cost (#82).

The whole render (``outer_shadow_full``) blurs every pixel. ``outer_shadow`` blurs a small box and
repeats its middle column and row. The image has one pixel for each logical pixel, at each device
pixel ratio; the lengths here are also multiplied by the scales, as for a larger root size.
"""

from __future__ import annotations

import random
import unittest
from unittest import mock

import numpy as np
from PySide6.QtGui import QColor

from fomantic_qt import _box
from fomantic_qt._box import Shadow, outer_extent, outer_shadow, outer_shadow_full
from tests.qt_cleanup import QtCleanup

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)
# (x, y, blur, spread, colour, radius): like the shadows of the components, then odd ones
CASES = {
    "segment": (0, 1, 2, 0, (34, 36, 38, 38), 4.0),
    "raised": (0, 2, 4, 0, (34, 36, 38, 31), 4.0),
    "raised, far": (0, 2, 10, 0, (34, 36, 38, 38), 4.0),
    "dropdown": (0, 2, 3, 0, (34, 36, 38, 38), (0.0, 0.0, 4.0, 4.0)),
    "upward": (0, -2, 3, 0, (0, 0, 0, 20), (4.0, 4.0, 0.0, 0.0)),
    "card": (0, 1, 3, 0, (212, 212, 213, 255), 4.0),
    "ring": (0, 0, 0, 1, (34, 36, 38, 38), 4.0),
    "modal": (1, 3, 3, 0, (0, 0, 0, 51), 4.0),
    "modal, far": (1, 3, 15, 2, (0, 0, 0, 51), 4.0),
    "hard edge": (0, 2, 0, 0, (33, 133, 208, 255), 0.0),
    "side": (-3, 0, 5, -2, (255, 1, 128, 200), 6.0),
    "shrunk": (0, 8, 6, -7, (0, 0, 0, 255), 3.0),
    "four corners": (2, 1, 4, 1, (10, 200, 30, 99), (0.0, 3.0, 11.0, 7.5)),
}


def pixels(img) -> bytes:
    return bytes(img.constBits())


class OuterShadowTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def setUp(self):
        _box._SHADOW_CACHE.clear()
        self.addCleanup(_box._SHADOW_CACHE.clear)

    def same(self, w, h, radius, sh):
        got, want = outer_shadow(w, h, radius, sh)[0], outer_shadow_full(w, h, radius, sh)
        self.assertEqual((got.size(), got.format()), (want.size(), want.format()))
        self.assertTrue(pixels(got) == pixels(want), f"{w} x {h}, {radius}, {sh.css()}")

    def test_the_pixels_are_those_of_the_whole_render(self):
        for name, (x, y, blur, spread, colour, radius) in CASES.items():
            for scale in SCALES:
                sh = Shadow(x * scale, y * scale, blur * scale, spread * scale, QColor(*colour))
                r = (tuple(v * scale for v in radius) if isinstance(radius, tuple)
                     else radius * scale)
                n = 2 * outer_extent(r, sh) + 1
                for w, h in ((n + 1, n + 1), (n, n + 1), (n + 90, n), (n + 211, n + 160),
                             (n + 60, 9), (7, n + 60), (n + 60, 0), (n - 1, n - 1)):
                    with self.subTest(shadow=name, scale=scale, size=(w, h)):
                        self.same(w, h, r, sh)

    def test_the_shadows_of_a_transition(self):
        numbers = random.Random(82)
        for _ in range(150):
            t = numbers.random()
            sh = Shadow(numbers.uniform(-3, 3) * t, 4 * t, 12 * t, numbers.uniform(-2, 3) * t,
                        QColor.fromRgbF(0.13, 0.5 * t, 0.9, t))
            self.same(numbers.randrange(0, 260), numbers.randrange(0, 260),
                      numbers.choice((0.0, 4.0, 5.3, 20.0)), sh)

    def test_the_blurred_pixels_do_not_grow_with_the_area(self):
        def blurred(width, heights) -> int:
            count = 0
            convolve = np.convolve

            def counting(line, *args, **kwargs):
                nonlocal count
                count += len(line)
                return convolve(line, *args, **kwargs)
            _box._SHADOW_CACHE.clear()
            with mock.patch.object(np, "convolve", counting):
                for h in heights:
                    outer_shadow(width, h, 4.0, Shadow(0, 2, 4, 0, QColor(34, 36, 38, 31)))
            return count
        one = blurred(100, [100])
        self.assertGreater(one, 0)
        self.assertEqual(blurred(400, range(300, 340)), one)


if __name__ == "__main__":
    unittest.main()

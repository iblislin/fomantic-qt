# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``_box.inset_shadow``: the nine-slice inset shadow has the pixels of the whole render.

The whole render (``inset_shadow_full``) blurs every pixel; ``inset_shadow`` blurs one small box
once and builds a box of any size from its corners and edges. Every image is compared byte for
byte with the whole render, at odd and even sizes, at a device pixel ratio of 1 and of 1.5 (the
shadow's lengths and the box are then 1.5 times as large), for several shadows, and at the
smallest box that is built from tiles and one pixel short of it (where the whole render stays).
"""

from __future__ import annotations

import unittest

from PySide6.QtGui import QColor

from fomantic_qt import _box
from fomantic_qt._box import Shadow, inset_extent, inset_shadow, inset_shadow_full


def shadow(y=2.0, blur=25.0, spread=0.0, x=0.0, scale=1.0, colour=(34, 36, 38, 13)) -> Shadow:
    """An inset shadow as a ``scale`` device pixel ratio makes it."""
    return Shadow(x * scale, y * scale, blur * scale, spread * scale, QColor(*colour), inset=True)


# (name, shadow, radius, the sizes to try at ratio 1): the placeholder segment's own, a
# button-like one, an offset and spread one with a larger radius, an odd blur
CASES = {
    "placeholder": (shadow(), 3.0),
    "no radius": (shadow(), 0.0),
    "button": (shadow(y=0.0, blur=6.0), 4.0),
    "spread and offset": (shadow(y=-2.0, x=3.0, blur=10.0, spread=2.0, colour=(0, 0, 0, 120)), 6.0),
    "odd blur": (shadow(blur=9.0), 3.0),
    "unblurred": (shadow(y=0.0, blur=0.0, spread=1.0), 4.0),
}
SIZES = ((120, 200), (121, 199), (364, 252), (365, 253), (700, 252), (701, 251), (333, 1000))


def pixels(img) -> bytes:
    return bytes(img.constBits())[:img.sizeInBytes()]


class InsetShadowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def same(self, w, h, radius, sh, label=""):
        got, want = inset_shadow(w, h, radius, sh), inset_shadow_full(w, h, radius, sh)
        self.assertEqual((got.width(), got.height()), (w, h), label)
        self.assertEqual(got.format(), want.format(), label)
        self.assertTrue(pixels(got) == pixels(want), f"{label}: {w} x {h} differs")

    def test_every_size_has_the_pixels_of_the_whole_render(self):
        for name, (sh, radius) in CASES.items():
            e = inset_extent(radius, sh)
            for w, h in SIZES:
                if w >= 2 * e + 1 and h >= 2 * e + 1:
                    with self.subTest(case=name, size=(w, h)):
                        self.same(w, h, radius, sh, name)

    def test_a_device_pixel_ratio_of_one_and_a_half(self):
        for name, (sh, radius) in CASES.items():
            scaled = Shadow(sh.x * 1.5, sh.y * 1.5, sh.blur * 1.5, sh.spread * 1.5, sh.colour)
            e = inset_extent(radius * 1.5, scaled)
            for w, h in ((e * 2 + 40, e * 2 + 61), (546, 378), (547, 379), (1050, 378)):
                if w >= 2 * e + 1 and h >= 2 * e + 1:
                    with self.subTest(case=name, size=(w, h)):
                        self.same(w, h, radius * 1.5, scaled, f"{name} x1.5")

    def test_the_smallest_box_made_of_tiles_and_the_one_below_it(self):
        for name, (sh, radius) in CASES.items():
            e = inset_extent(radius, sh)
            for w, h in ((2 * e + 1, 2 * e + 1), (2 * e + 2, 2 * e + 1), (2 * e + 1, 3 * e),
                         (2 * e, 2 * e + 5), (2 * e + 5, 2 * e), (e, e), (1, 1), (2 * e + 5, 1)):
                with self.subTest(case=name, size=(w, h)):
                    self.same(w, h, radius, sh, name)

    def test_a_box_smaller_than_two_tiles_is_the_whole_render(self):
        sh, radius = CASES["placeholder"]
        e = inset_extent(radius, sh)
        self.assertEqual(e, 45)
        small = inset_shadow(2 * e, 300, radius, sh)
        self.assertTrue(small is inset_shadow_full(2 * e, 300, radius, sh))

    def test_the_corner_tile_is_the_reach_of_the_blur(self):
        # 25 px blur: sigma 12.5, 3 sigma = 38 px, a 3 px radius, 2 px offset, 2 px of margin
        self.assertEqual(inset_extent(3.0, shadow()), 38 + 3 + 2 + 2)
        # the middle of a big box is empty: the blur does not reach it
        img = inset_shadow(500, 400, 3.0, shadow())
        self.assertEqual(img.pixelColor(250, 200).alpha(), 0)
        self.assertGreater(img.pixelColor(250, 1).alpha(), 0)

    def test_one_small_render_serves_every_size(self):
        sh, radius = shadow(blur=21.0, colour=(1, 2, 3, 77)), 3.0
        key = _box._inset_key(radius, sh)
        _box._inset_tiles.pop(key, None)
        calls = []
        original = _box.inset_shadow_full

        def counting(*args):
            calls.append(args[:2])
            return original(*args)
        _box.inset_shadow_full = counting
        try:
            for w in range(400, 460):
                inset_shadow(w, 300, radius, sh)
        finally:
            _box.inset_shadow_full = original
        e = inset_extent(radius, sh)
        self.assertEqual(calls, [(2 * e + 1, 2 * e + 1)])

    def test_a_kept_picture_is_not_given_to_a_colour_with_another_alpha(self):
        """CSS 0.05 (a placeholder segment's) and ``QColor(..., 13)`` have the same 8-bit alpha,
        but not the same picture. The one that is painted first must not decide the other."""
        from fomantic_qt.segment import shadows
        css = shadows("0px 2px 25px 0px rgba(34, 36, 38, 0.05) inset")[0]
        ints = shadow()
        self.assertEqual(css.colour.rgba(), ints.colour.rgba())
        caches = (_box._inset_full_cache, _box._inset_tiles, _box._inset_boxes)

        def alone(sh, w, h):
            for cache in caches:
                cache.clear()
            return pixels(inset_shadow_full(w, h, 3.0, sh))
        for w, h in ((364, 252), (60, 40)):    # made from tiles, and a whole render
            want = {id(sh): alone(sh, w, h) for sh in (css, ints)}
            self.assertNotEqual(want[id(css)], want[id(ints)])
            for first, second in ((css, ints), (ints, css)):
                for cache in caches:
                    cache.clear()
                inset_shadow(w, h, 3.0, first)
                with self.subTest(size=(w, h), second=second.css()):
                    self.assertTrue(pixels(inset_shadow(w, h, 3.0, second)) == want[id(second)])

    def test_the_caches_are_bounded(self):
        sh, radius = shadow(blur=7.0, colour=(5, 6, 7, 99)), 2.0
        for w in range(300, 300 + 2 * _box._INSET_BOX_CACHE_SIZE + 3):
            inset_shadow(w, 100, radius, sh)
        self.assertLessEqual(len(_box._inset_boxes), _box._INSET_BOX_CACHE_SIZE)
        for w in range(1, _box._INSET_CACHE_SIZE + 6):
            inset_shadow(w, 9, radius, sh)
        self.assertLessEqual(len(_box._inset_full_cache), _box._INSET_CACHE_SIZE)

    def test_the_button_draws_with_it(self):
        from fomantic_qt import button
        self.assertIs(button._inset_shadow, inset_shadow)


if __name__ == "__main__":
    unittest.main()

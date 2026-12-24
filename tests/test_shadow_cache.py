# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``_box.outer_shadow``: the kept images have a limit in bytes (whisper-nib #268).

A transition mixes a shadow for each frame and the size of the box is in the key, so an application
that stays open made new images with no end. A shadow that is painted again and again must still be
blurred only one time.
"""

from __future__ import annotations

import unittest
from unittest import mock

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from fomantic_qt import _box
from fomantic_qt.dropdown import Dropdown
from tests.qt_cleanup import QtCleanup

_APP = QApplication.instance() or QApplication([])
LIMIT = 300_000


def held() -> int:
    return sum(img.sizeInBytes() for img, _pad in _box._SHADOW_CACHE.values())


def resting() -> _box.Shadow:
    return _box.Shadow(0.0, 2.0, 3.0, 0.0, QColor(34, 36, 38, 38))


class ShadowCacheTest(QtCleanup):
    def setUp(self):
        _box._SHADOW_CACHE.clear()
        self.addCleanup(_box._SHADOW_CACHE.clear)
        patch = mock.patch.object(_box, "_SHADOW_CACHE_BYTES", LIMIT, create=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_frames_of_many_openings_stay_under_the_limit(self):
        widget = self.track(Dropdown(["one", "two"], value="one"))
        widget.resize(widget.sizeHint())
        made = set()
        for opening in range(30):
            for frame in range(1, 9):
                # the values of a transition: they are different in each opening
                widget._shadow.value = (frame + opening / 40) / 9
                widget.grab()
                made.update(_box._SHADOW_CACHE)
                self.assertLessEqual(held(), LIMIT)
        self.assertGreater(len(made), 100, "the frames made no new images: the test tests nothing")

    def test_a_box_that_changes_its_width_stays_under_the_limit(self):
        for width in range(100, 400):
            _box.outer_shadow(width, 40, 4.0, resting())
            self.assertLessEqual(held(), LIMIT)

    def test_a_shadow_at_rest_is_blurred_one_time(self):
        first, _pad = _box.outer_shadow(200, 40, 4.0, resting())
        for width in range(100, 300):
            _box.outer_shadow(width, 30, 4.0, resting())
            self.assertIs(_box.outer_shadow(200, 40, 4.0, resting())[0], first)

    def test_two_large_shadows_of_one_window_are_blurred_one_time(self):
        first, _pad = _box.outer_shadow(600, 300, 4.0, resting())
        self.assertGreater(first.sizeInBytes(), LIMIT)
        second, _pad = _box.outer_shadow(600, 310, 4.0, resting())
        for height in range(20, 60):
            _box.outer_shadow(100, height, 4.0, resting())
            self.assertIs(_box.outer_shadow(600, 300, 4.0, resting())[0], first)
            self.assertIs(_box.outer_shadow(600, 310, 4.0, resting())[0], second)

    def test_large_shadows_of_many_widths_stay_under_three_of_them(self):
        for width in range(600, 640):
            img, _pad = _box.outer_shadow(width, 300, 4.0, resting())
            self.assertLessEqual(held(), max(LIMIT, 3 * img.sizeInBytes()))


if __name__ == "__main__":
    unittest.main()

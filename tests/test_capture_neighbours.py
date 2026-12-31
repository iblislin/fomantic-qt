# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A picture of one specimen on Qt's side: the other specimens that it shows are at rest (#105).

The box of `nag-massive` is taller than its cell, so its picture holds the top of the next nag,
`nag-fade`. That nag fades in from its construction on. The picture had the level that the fade
had reached by then.
"""

import unittest

from harness import paths, qt_driver, registry

HAVE_REFERENCE = (paths.FOMANTIC / "dist").exists()
TALL = "nag-massive"
TIMES = 20


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class CaptureNeighboursTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()
        cls.comp = registry.discover()["nag"]

    def assert_one_picture(self, capture) -> None:
        pictures = {capture().tobytes() for _ in range(TIMES)}
        self.assertEqual(len(pictures), 1, f"{len(pictures)} pictures in {TIMES} captures")

    def test_a_state_has_one_picture(self):
        self.assert_one_picture(lambda: qt_driver.capture_states(
            self.comp, [(TALL, "default")])[(TALL, "default")]["image"])

    def test_a_frame_has_one_picture(self):
        self.assert_one_picture(
            lambda: qt_driver.capture_transition(self.comp, TALL, "hiding", [0.0])[0]["image"])

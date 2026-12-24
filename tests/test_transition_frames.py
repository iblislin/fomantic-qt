# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 3 on Qt's side: a thread that stands still ends no animation before the seek (#78)."""

import time
import unittest
from unittest import mock

from PySide6.QtCore import QTimer

from harness import paths, qt_driver, registry

HAVE_REFERENCE = (paths.FOMANTIC / "dist").exists()
NAG = "nag-default"


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class TransitionFramesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.comp = registry.discover()["nag"]

    def frame(self, state: str, t_ms: float, stop_s: float = 0) -> dict:
        """One frame; the thread stops for ``stop_s`` when the events of the state are handled."""
        app = qt_driver.app()

        def held_up():
            app.processEvents()
            time.sleep(stop_s)
            app.processEvents()
        with mock.patch.object(qt_driver, "app",
                               lambda: mock.Mock(processEvents=held_up) if stop_s else app):
            m = qt_driver.capture_transition(self.comp, NAG, state, [t_ms])[0]
        return {k: m[k] for k in ("state", "values", "frame_parts", "parts", "image")}

    def test_a_busy_machine_changes_no_frame(self):
        # `hiding` (500 ms) raised: the nag was gone. `close-hover` (200 ms) said nothing: the
        # state was right, and the icon had its last opacity, 1.0 and not 0.88.
        for state, t_ms in (("hiding", 125), ("close-hover", 100)):
            with self.subTest(state):
                self.assertEqual(self.frame(state, t_ms, stop_s=0.6), self.frame(state, t_ms))

    def test_the_frames_of_two_times_differ(self):
        self.assertNotEqual(self.frame("close-hover", 100), self.frame("close-hover", 200))

    def test_an_animation_that_an_event_starts_later_is_an_error(self):
        def later(_self, widget, _state):
            QTimer.singleShot(0, widget.hide_nag)
        with mock.patch.object(type(self.comp), "qt_set_state", later), \
                self.assertRaisesRegex(RuntimeError, "started after the state change to 'hiding'"):
            self.addCleanup(self.close_all)
            qt_driver.capture_transition(self.comp, NAG, "hiding", [0.0])

    def test_an_animation_that_the_seek_starts_is_none(self):
        """The end of a toast's scale out starts its collapse: the seek did that, not an event."""
        toast = registry.discover()["toast"]
        frame = qt_driver.capture_transition(toast, "ts-anim-bottom", "hiding", [10_000.0])[0]
        self.assertEqual(frame["state"], "default")     # both are over, and nothing raised

    @staticmethod
    def close_all():
        for w in qt_driver.app().topLevelWidgets():
            if w.isVisible():
                qt_driver.dispose(w)


if __name__ == "__main__":
    unittest.main()

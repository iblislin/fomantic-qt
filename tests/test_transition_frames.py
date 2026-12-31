# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Tier 3: a computer that stands still ends no animation before the seek (#78, #80)."""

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


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class BrowserTransitionFramesTest(unittest.TestCase):
    """The browser side: a module that starts its animation after enter_js returned (#80)."""

    STALL_S = 0.7  # longer than each animation sampled here

    def frames(self, name: str, specimen: str, state: str, stall_s: float) -> list:
        """The frames at 0 % and 25 %, with a stall after the entry's JavaScript returned
        and before the next round trip, wherever the driver holds its timeline."""
        from harness import browser_driver
        with browser_driver.open_gallery(registry.discover()[name]) as drv:
            hold, enter = drv._hold_timeline, drv.enter

            def late_hold():
                time.sleep(stall_s)
                hold()

            def late_enter(*args, **kwargs):
                enter(*args, **kwargs)
                time.sleep(stall_s)

            drv._hold_timeline, drv.enter = late_hold, late_enter
            frames = drv.capture_transition(specimen, state, [0.0, 0.25])
        return [(len(f["animations"]), f["style"], f.get("parts"), f["image"].tobytes())
                for f in frames]

    def test_a_stall_after_the_entry_changes_no_frame(self):
        for name, specimen, state in (("flyout", "fl-right", "sliding"),
                                      ("popup-content", "pc-list", "visible")):
            with self.subTest(name):
                control = self.frames(name, specimen, state, 0)
                self.assertTrue(all(n for n, *_ in control))  # the control samples
                stalled = self.frames(name, specimen, state, self.STALL_S)
                self.assertEqual([f[0] for f in stalled], [f[0] for f in control])
                self.assertTrue(stalled == control, "a frame differs from the control")

    def test_a_frame_does_not_depend_on_what_the_page_showed_before(self):
        # Chromium repaints a damaged part of a tile only. One pixel beside the knob of the
        # toggle then kept the colour that an earlier state gave it.
        from harness import browser_driver
        comp = registry.discover()["checkbox"]

        def hover(*before):
            with browser_driver.open_gallery(comp) as drv:
                for specimen, state in before:
                    drv.capture_transition(specimen, state, [0.0, 0.5, 1.0])
                f = drv.capture_transition("cb-toggle", "hover", [0.0])[0]
            return f["image"].tobytes()
        others = (("cb-checkbox", "hover"), ("cb-checkbox", "checked"), ("cb-toggle", "checked"))
        self.assertTrue(hover(*others) == hover(), "the frame shows what was there before")

    def test_a_frame_does_not_depend_on_how_long_ago_a_layer_moved(self):
        # The pusher of one sidebar moved; for some seconds Chromium painted the edge of the
        # next one with another coverage than on a fresh page.
        from harness import browser_driver
        comp = registry.discover()["sidebar"]

        def frame(*before):
            with browser_driver.open_gallery(comp) as drv:
                for specimen in before:
                    drv.capture_transition(specimen, "visible", [0.0, 0.25])
                f = drv.capture_transition("sb-right-uncover", "visible", [0.25])[0]
            return f["image"].tobytes()
        self.assertTrue(frame("sb-left-push", "sb-left-uncover") == frame(),
                        "the frame shows that a layer moved before")

    def end_frame(self, name: str, specimen: str, state: str, stall_s: float) -> tuple:
        """The frame at 100 %, with a stall between the release of the timeline and the
        measurement."""
        from harness import browser_driver
        with browser_driver.open_gallery(registry.discover()[name]) as drv:
            release = drv.release

            def late_release():
                release()
                time.sleep(stall_s)

            drv.release = late_release
            f = drv.capture_transition(specimen, state, [1.0])[0]
        return (len(f["animations"]), f["style"], f.get("parts"), f["image"].tobytes())

    def test_what_the_end_of_an_animation_starts_does_not_run_in_real_time(self):
        # flyout and modal: the button that gets the focus fades for 100 ms. toast: the module
        # collapses the closed toast with a jQuery effect.
        for name, specimen, state in (("flyout", "fl-left", "sliding"),
                                      ("modal", "modal-tiny", "open"),
                                      ("toast", "ts-anim-bottom", "hiding")):
            with self.subTest(name):
                control = self.end_frame(name, specimen, state, 0)
                stalled = self.end_frame(name, specimen, state, self.STALL_S)
                self.assertEqual(stalled[:3], control[:3])
                self.assertTrue(stalled[3] == control[3], "the picture differs from the control")


if __name__ == "__main__":
    unittest.main()

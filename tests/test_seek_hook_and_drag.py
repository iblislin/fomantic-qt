# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness additions made for the accordion and slider components.

- ``window.__fqtSeek(ms)``: a page's own seek hook, called by the reference
  driver's tier 3 seek with the absolute time the Web Animations were seeked
  to (a jQuery ``animate`` is not a Web Animation);
- the tier 4 ``drag`` step (see ``tests/test_drag_step.py`` for the parser).

Slower than the pure-logic tests: each case launches Chromium.
"""

import unittest

from harness import paths

HAVE_REFERENCE = paths.FOMANTIC.exists()

HOOK_INIT = """
const s = document.createElement('style');
s.textContent = '#fake-check { transition: opacity 400ms linear; } '
              + '#fake-check:hover { opacity: 0.5; }';
document.head.appendChild(s);
window.__seeks = [];
window.__fqtSeek = (ms) => window.__seeks.push(ms);
"""


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class SeekHook(unittest.TestCase):
    def _seeks(self, init_js: str, fractions):
        from harness import browser_driver
        from tests import fake_component
        comp = fake_component.make(scripts=("checkbox",), init_js=init_js)
        with browser_driver.open_gallery(comp) as drv:
            drv.capture_transition("fake-check", "hover", fractions)
            return drv.page.evaluate("() => window.__seeks || null")

    def test_the_hook_gets_the_absolute_seek_time_of_every_frame(self):
        self.assertEqual(self._seeks(HOOK_INIT, [0.0, 0.5, 1.0]), [0, 200, 400])

    def test_a_page_without_the_hook_is_seeked_as_before(self):
        # control: the same transition and frames, no hook defined
        no_hook = HOOK_INIT.replace("window.__fqtSeek =", "window.__notTheHook =")
        self.assertEqual(self._seeks(no_hook, [0.0, 0.5, 1.0]), [])


@unittest.skipUnless(HAVE_REFERENCE, "reference/node_modules not installed")
class ForcedStateOnAnElementTheStateCreates(unittest.TestCase):
    """A state whose enter_js creates the element a pseudo-class is forced on (a toast's
    close icon): leaving before it exists, and entering again after leave_js removed it,
    must not use a stale node id."""

    def comp(self):
        from harness.component import BrowserState
        from tests import fake_component

        class Comp(fake_component.FakeComponent):
            def browser_state(self, state):
                return BrowserState(
                    force=(("b.made", ("hover",)),),
                    enter_js="const b = document.createElement('b'); b.className = 'made'; "
                             "b.textContent = 'x'; el.appendChild(b);",
                    leave_js="el.querySelectorAll('b.made').forEach(b => b.remove());")

        return Comp(**fake_component.make().__dict__)

    def test_leave_before_enter_and_enter_leave_enter_all_work(self):
        from harness import browser_driver
        comp = self.comp()
        with browser_driver.open_gallery(comp) as drv:
            drv.leave("fake-check", "x")    # nothing there yet: nothing to clear
            for _ in range(2):
                drv.enter("fake-check", "x")
                self.assertTrue(drv.page.evaluate(
                    "() => document.querySelector('#fake-check b.made').matches(':hover')"))
                drv.leave("fake-check", "x")
                self.assertIsNone(drv.page.evaluate(
                    "() => document.querySelector('#fake-check b.made')"))

    def test_only_clearing_is_tolerant_forcing_a_missing_element_is_an_error(self):
        from harness import browser_driver
        comp = self.comp()
        with browser_driver.open_gallery(comp) as drv:
            drv.force("fake-check", [], "b.made")           # absent: nothing to clear
            with self.assertRaises(RuntimeError):
                drv.force("fake-check", ["hover"], "b.made")  # absent: forcing it is a bug


if __name__ == "__main__":
    unittest.main()

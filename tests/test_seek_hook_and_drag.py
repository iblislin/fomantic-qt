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


if __name__ == "__main__":
    unittest.main()

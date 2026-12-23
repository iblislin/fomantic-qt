# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A closed capture page is destroyed at once, not at some later event-loop spin.

``deleteLater`` alone left every page of a run alive until a later tier 4
scenario's first ``wait``, which then paid for tearing them all down inside a
timed step (a modal's 100 ms wait took 561 ms; its 500 ms animation ran out).
"""

import unittest

from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from harness import qt_clock, qt_driver


class DisposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def _page(self):
        page = QWidget()
        QWidget(page)
        page.resize(40, 40)
        page.show()
        self.assertTrue(isValid(page))
        return page

    def test_dispose_destroys_the_page_and_its_children(self):
        page = self._page()
        child = page.children()[0]
        qt_driver.dispose(page)
        self.assertFalse(isValid(page))
        self.assertFalse(isValid(child))

    def test_a_discarded_capture_page_is_gone(self):
        page = self._page()
        qt_driver._discard(page)
        self.assertFalse(isValid(page))

    def test_the_scenario_page_is_destroyed_on_close(self):
        # ScenarioPage.close calls dispose; build it without a component by borrowing
        # the bound method on a stand-in that has the attributes close() reads.
        page = self._page()

        class Stand:
            pass
        s = Stand()
        s.page, s._corner = page, page.rect().bottomRight()
        s.clock = qt_clock.Clock()      # not installed
        qt_driver.ScenarioPage.close(s)
        self.assertFalse(isValid(page))


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A component goes with its last reference (#77): see ``tests/last_reference.py``."""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest

SCRIPT = pathlib.Path(__file__).with_name("last_reference.py")
ENV = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165"}


class LastReferenceTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        done = subprocess.run([sys.executable, str(SCRIPT)], env=ENV, capture_output=True, text=True, timeout=600)
        if done.returncode:
            raise AssertionError(f"exit status {done.returncode}: {done.stderr[-3000:]}")
        cls.errors = [line for line in done.stderr.splitlines() if "Error" in line]
        cls.found = json.loads(done.stdout.splitlines()[-1])

    def of(self, kind: str) -> tuple[list[str], list[str]]:
        """(the components, the controls)."""
        names = self.found[kind]
        return ([n for n in names if not n.startswith("control")], [n for n in names if n.startswith("control")])

    def test_no_component_leaks(self):
        self.assertGreater(self.found["scenes"], 120)
        leaks, controls = self.of("leak")
        self.assertEqual(set(controls), {"control: a leak, alone", "control: a leak, in a window"})
        self.assertEqual(leaks, [])

    def test_nothing_raises_while_it_goes(self):
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()

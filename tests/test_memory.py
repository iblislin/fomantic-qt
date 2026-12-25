# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""No component leaves anything behind when it is destroyed (#69).

Each component is made, shown, animated and destroyed 12 times, in three ways: ``deleteLater``, its
last reference dropped, and the garbage collector while Qt's animation timer runs. The living
QObjects of the process (Qt's own hooks count them) and Python's container objects must be the same
in number after it. Both counts are exact, so this needs no slope: tools/soak has that, and memory in
bytes. Each way runs in a process of its own, because a use after free ends the process.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest

from harness import paths

SOAK = paths.ROOT / "tools" / "soak"
REPEATS = 4             # in each of the two rounds that count

SCRIPT = """
import faulthandler, json, sys
faulthandler.enable()
sys.path[:0] = [SOAK, ROOT]
import measure
live = measure.LiveQObjects()
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
import components

class Program:
    loop = measure.Loop()

class Leaky(QWidget):
    pass

def leak(_program):
    def once(_i):
        widget = Leaky()
        app.aboutToQuit.connect(lambda: widget.hide())      # the application keeps the slot
    return once

import gc
components.components()                         # imports every module
cached = [o for o in gc.get_objects() if type(o).__name__ in ("Memo", "_lru_cache_wrapper")]
gc.collect()
gc.freeze()             # what is here now is left out of each pass and each count: ten times as fast

def count():
    Program.loop(30)
    for cache in cached:
        if type(cache).__name__ == "Memo":
            cache._values.clear()
        elif cache.cache_parameters()["maxsize"] is not None:
            cache.cache_clear()
    measure.empty_caches()
    for _ in range(3):
        gc.collect()
    return live.count(), len(gc.get_objects())

actions = {name: make for name, (make, _n) in components.ACTIONS.items() if name.endswith(": " + WAY)}
actions["control: a leak"] = leak
found = {}
for name, make in actions.items():
    once = make(Program)
    counts = []
    for repeats in (4, REPEATS, REPEATS):       # the first four fill caches and load classes
        for i in range(repeats):
            once(i)
        counts.append(count())
    found[name] = [[b - a for a, b in zip(*pair)] for pair in zip(counts, counts[1:])]
    print(name, file=sys.stderr, flush=True)    # the last one is where it died
    del once
print(json.dumps(found), flush=True)
import os
os._exit(0)
"""


class EmptyCachesTest(unittest.TestCase):
    def test_the_images_of_the_shadows_are_not_counted(self):
        """The height of a nag that slides in is another one in each frame, and each is a key of the shadow
        cache. How many new ones a round had depended on the time of the frames: "nag: drop" failed at
        times with an image and its key more for each round (#85)."""
        code = ("import sys; sys.path[:0] = [%r, %r]\n" % (str(SOAK), str(paths.ROOT)) +
                "import measure\nfrom PySide6.QtGui import QColor, QGuiApplication\nfrom fomantic_qt import _box\n"
                "app = QGuiApplication([])\n"
                "stores = _box._SHADOW_CACHE, _box._inset_full_cache, _box._inset_boxes\n"
                "for inset, draw in ((False, _box.outer_shadow), (True, _box.inset_shadow)):\n"
                "    for size in (9, 90):\n"
                "        draw(size, size, 4.0, _box.Shadow(0, 1, 2, 0, QColor(0, 0, 0, 99), inset))\n"
                "before = [len(s) for s in stores]\nmeasure.empty_caches()\n"
                "print(min(before) > 0, [len(s) for s in stores])")
        done = subprocess.run([sys.executable, "-c", code], env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.stdout.strip(), "True [0, 0, 0]", done.stderr[-2000:])


@unittest.skipUnless(sys.platform.startswith("linux"), "the hooks are built for Linux")
class DestroyedTest(unittest.TestCase):
    def check(self, way: str) -> None:
        self.assertIsNotNone(shutil.which(os.environ.get("CC", "cc")),
                             "needs a C compiler (gcc, libc6-dev): tools/soak builds its hooks with it")
        code = (f"SOAK, ROOT = {str(SOAK)!r}, {str(paths.ROOT)!r}\nWAY, REPEATS = {way!r}, {REPEATS}\n"
                + SCRIPT)
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165"}
        done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                              timeout=600)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        self.assertNotIn("already deleted", done.stderr)
        found = json.loads(done.stdout.splitlines()[-1])
        control = found.pop("control: a leak")
        for qobjects, objects in control:
            self.assertEqual(qobjects, REPEATS, "the control leaks one QObject each time")
            self.assertGreaterEqual(objects, REPEATS)
        self.assertGreaterEqual(len(found), 48)
        # one round may load something late; what leaks, if only every other time, grows in both
        some = REPEATS // 2
        leaks = {name: rounds for name, rounds in found.items()
                 if all(q >= some for q, _ in rounds) or all(o >= some for _, o in rounds)}
        self.assertEqual(leaks, {}, "more QObjects, or Python objects, after each round")

    def test_deleted(self):
        self.check("delete")

    def test_its_last_reference_dropped(self):
        self.check("drop")

    def test_collected_while_the_animation_timer_runs(self):
        self.check("collect")


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Which components go when their last reference goes, with Python's collector off (#77).

    python tests/last_reference.py                  # all scenes of tests/dropping.py, twice: see WAYS
    python tests/last_reference.py <component> ...  # some of them
    python tests/last_reference.py part 0 6         # the first of six parts

``tests/test_last_reference.py`` runs it. The last line is JSON: ``stay`` are the scenes that are still
there after the event loop ran (a reference cycle keeps them, and the collector deletes them later, perhaps
inside an event), ``leak`` those that the collector does not free either. The controls are one of each.
"""

from __future__ import annotations

import gc
import json
import sys
import weakref

import dropping     # (it sets the import path)
from PySide6.QtCore import QAbstractAnimation, QCoreApplication, QEvent, QObject, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

WAYS = ("alone", "in a window")


class Cycle(QWidget):
    def __init__(self):
        super().__init__()
        self.part = QObject(self)
        self.part.owner = self


class Leak(QWidget):
    def __init__(self):
        super().__init__()
        QApplication.instance().aboutToQuit.connect(lambda: self.hide())    # the application keeps it


CONTROLS = {"control: none": QWidget, "control: a cycle": Cycle, "control: a leak": Leak}


def move(widget: QWidget) -> None:
    """Make and start each animation: a track makes its own at its first use."""
    for part in dropping.parts(widget):
        track = None
        for name in ("tracks", "animations"):
            for track in getattr(part, name, tuple)():
                getattr(track, "anim", None)
        for animation in getattr(part, "_fqt_stage", QObject()).children():
            if isinstance(animation, QAbstractAnimation) and animation.group() is None:
                animation.start()


def shown(name: str, way: str) -> list:
    """Weak references to the window and to the component, after nobody else refers to them."""
    make = CONTROLS.get(name)
    if make is not None:
        window = component = make()
    else:
        window, component = dropping.build(name, way == "alone")
    window.resize(window.sizeHint().expandedTo(QSize(*dropping.SIZE.get(name, (420, 260)))))
    window.show()
    QTest.qWait(2)
    if name in dropping.START:
        dropping.START[name](component)
    QTest.qWait(20)
    if name not in ("shape", "transition"):     # (their queue is what START filled)
        move(component)
    QTest.qWait(20)
    kept = getattr(component, "kept", None)     # the host of a popup or a modal, made by the scene
    if kept is not None:
        component.kept = None
        return [weakref.ref(window), weakref.ref(kept)]
    return [weakref.ref(window), weakref.ref(component)]


def still(refs: list) -> bool:
    QTest.qWait(2)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return any(ref() is not None for ref in refs)


def main() -> None:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    names = sys.argv[1:] or [*CONTROLS, *dropping.makers()]
    if names[0] == "part":
        names = [*CONTROLS, *dropping.makers()][int(names[1])::int(names[2])]
    found = {"scenes": 0, "stay": [], "leak": []}
    for name in names:
        for way in WAYS:
            gc.collect()
            gc.disable()
            refs = shown(name, way)
            found["scenes"] += 1
            if still(refs):
                found["stay"].append(f"{name}, {way}")
                gc.enable()
                gc.collect()
                if still(refs):
                    found["leak"].append(f"{name}, {way}")
            print(name, way, file=sys.stderr, flush=True)       # (the last one is where it died)
    print(json.dumps(found), flush=True)


if __name__ == "__main__":
    main()
    import os
    os._exit(0)

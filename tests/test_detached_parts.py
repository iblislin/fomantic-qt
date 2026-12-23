# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A part that a component takes or gives back is never a window, not even for a moment.

``setParent(None)`` makes a widget a top-level widget. Qt shows a widget that a layout has just got with a
queued call. If the widget has no parent when that call runs, it opens as a window of its own, for one
frame, with a title bar on Windows. ``hide()`` before ``setParent(None)`` prevents it: Qt does not show a
widget that was hidden on purpose.

Each place in the library that calls ``setParent(None)`` has a scene here, and a scan compares the
places with the scenes. Run as a program, the module prints the counts:

    python -m tests.test_detached_parts
"""

import ast
import pathlib
import unittest

from PySide6.QtCore import QCoreApplication, QEvent, QObject
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from shiboken6 import isValid

from fomantic_qt import button, form, message, modal, popup, segment, table
from fomantic_qt import input as input_
from tests.qt_cleanup import QtCleanup

LIBRARY = pathlib.Path(form.__file__).parent


def settle():
    for _ in range(4):
        QApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


class Windows(QObject):
    """Counts the show events of top-level widgets, and the platform windows that are made."""

    def __init__(self):
        super().__init__()
        self.shown, self.platform = [], 0

    def eventFilter(self, obj, event):  # noqa: N802
        kind = event.type()
        if kind == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.shown.append(type(obj).__name__)
        elif kind == QEvent.Type.PlatformSurface and isinstance(obj, QWindow):
            if event.surfaceEventType() == event.SurfaceEventType.SurfaceCreated:
                self.platform += 1
        return False

    def during(self, action):
        QApplication.instance().installEventFilter(self)
        try:
            action()
            settle()
        finally:
            QApplication.instance().removeEventFilter(self)
        return len(self.shown), self.platform


class Part(QLabel):
    """A widget that an application gives to a component. ``stubborn``: hide() does nothing, which
    shows what the library would do without its call of it."""

    stubborn = False

    def __init__(self):
        super().__init__("part")

    def hide(self):
        if not self.stubborn:
            super().hide()


# -- the scenes: each gives the window, how the part goes in, and how it comes out ------------------------
def in_layout():
    window = QWidget()
    return window, QVBoxLayout(window)


def table_scene(part):
    window, box = in_layout()
    t = table.Table(("a", "b"), [("1", "2")], width=300)
    box.addWidget(t)
    return window, lambda: t.set_rows([("1", part)]), lambda: t.set_rows([("1", "2")])


def table_group_scene(part):
    """The part is in a group: the clip of the group is thrown away as well."""
    window, box = in_layout()
    t = table.Table(("a", "b"), [("1", "2")], width=300)
    box.addWidget(t)
    rows = [table.RowSpec((table.Span("Older", 2),), collapsible=True, expanded=True), table.RowSpec(("1", part))]
    return window, lambda: t.set_rows(rows), lambda: t.set_rows([("1", "2")])


def popup_scene(part):
    window, _box = in_layout()
    target = QWidget(window)
    target.setGeometry(200, 200, 60, 30)
    p = popup.Popup(target, "tip", parent=window)

    def put():
        p.set_widget(part)
        p.show_popup()
        for a in p.animations():
            a.setCurrentTime(a.duration())
    return window, put, lambda: p.set_widget(None)


def segment_scene(part):
    window, box = in_layout()
    s = segment.Segment(variant="placeholder", width=None)
    box.addWidget(s)
    return window, lambda: s.add_content(part), lambda: s.remove_widget(part)


def message_scene(part):
    window, box = in_layout()
    m = message.Message("Head", "text", width=300)
    box.addWidget(m)
    return window, lambda: m.set_content(part), lambda: m.set_content(None)


def modal_scene(part):
    window, _box = in_layout()
    m = modal.Modal(window, "Head", "text", duration=0)

    def put():
        m.set_content(part)
        m.show_modal()
    return window, put, lambda: m.set_content(None)


def open_modal_scene(part):
    """The part goes into a modal that is open: its layout shows it with the queued call."""
    window, _box = in_layout()
    m = modal.Modal(window, "Head", "text", duration=0)
    window.show()
    m.show_modal()
    return window, lambda: m.set_content(part), lambda: m.set_content(None)


def form_scene(part):
    window, box = in_layout()
    f = form.FormField("label", width=300)
    box.addWidget(f)
    return window, lambda: f.add_label_widget(part), lambda: f.remove_label_widget(part)


class ButtonPart(button.Button):
    """The same for a place that takes a ``Button`` only."""

    stubborn = False

    def __init__(self):
        super().__init__("part")

    def hide(self):
        if not self.stubborn:
            super().hide()


def input_scene(part):
    window, box = in_layout()
    w = input_.Input()
    box.addWidget(w)
    return window, lambda: w.set_action(part), lambda: w.set_action(None)


PARTS = {input_scene: ButtonPart}       # (the other scenes take any widget)

SCENES = {
    ("input.py", "Input.set_action"): (input_scene,),
    ("table.py", "Table._adopt_widgets"): (table_scene, table_group_scene),
    ("popup.py", "Popup.set_widget"): (popup_scene,),
    ("segment.py", "Segment._release"): (segment_scene,),
    ("message.py", "Message.set_content"): (message_scene,),
    ("modal.py", "Modal.set_content"): (modal_scene, open_modal_scene),
    ("form.py", "FormField.remove_label_widget"): (form_scene,),
}


def layout_control(part):
    """The fault on purpose: the part of a layout loses its parent, and nobody hides it."""
    window, box = in_layout()

    def out():
        box.removeWidget(part)
        part.setParent(None)
    return window, lambda: box.addWidget(part), out


def hiding_control(part):
    window, put, out = layout_control(part)
    return window, put, lambda: (part.hide(), out())


def measure(case, scene, at_once, stubborn=False):
    """(show events of top-level widgets, platform windows made) while the part leaves. ``at_once``:
    it leaves before the event loop runs again, else after it was seen in its place."""
    part = PARTS.get(scene, Part)()
    part.stubborn = stubborn
    window, put, out = scene(part)
    window.resize(500, 500)
    case.shown(window)
    settle()
    put()
    if not at_once:
        settle()
        case.assertTrue(part.isVisible(), "control: the part was there")
        case.assertFalse(part.isWindow())
    counts = Windows().during(out)
    if isValid(part):       # (a table deletes it)
        case.assertIsNone(part.parentWidget(), "control: it was given back")
        part.stubborn = False
        case.track(part)
    return counts


def measure_arrival(case, scene):
    """The same counts while the part goes in."""
    part = PARTS.get(scene, Part)()
    window, put, _out = scene(part)
    window.resize(500, 500)
    case.shown(window)
    settle()
    counts = Windows().during(put)
    case.assertTrue(part.isVisible(), "control: the part is there")
    case.track(part)
    return counts


def shown_too_early(part):
    """The fault on purpose: show() comes before the parent."""
    window, box = in_layout()
    return window, lambda: (part.show(), box.addWidget(part)), None


def names_of_scenes():
    return [(f"{file} {scene.__name__}", scene) for (file, _), scenes in SCENES.items() for scene in scenes]


class DetachedPartsTest(QtCleanup):
    @classmethod
    def setUpClass(cls):
        from harness import qt_driver
        qt_driver.app()

    def test_the_recorder_sees_a_part_that_is_not_hidden(self):
        self.assertEqual(measure(self, layout_control, at_once=True), (1, 1))

    def test_hide_is_the_remedy(self):
        self.assertEqual(measure(self, hiding_control, at_once=True), (0, 0))

    def test_no_component_opens_a_window_for_a_part_that_leaves(self):
        for name, scene in names_of_scenes():
            for at_once in (False, True):
                with self.subTest(scene=name, at_once=at_once):
                    self.assertEqual(measure(self, scene, at_once), (0, 0))


    def test_no_component_shows_a_part_before_it_has_a_parent(self):
        self.assertEqual(measure_arrival(self, shown_too_early), (1, 1), "control")
        for name, scene in names_of_scenes():
            with self.subTest(scene=name):
                self.assertEqual(measure_arrival(self, scene), (0, 0))


def detachments(source):
    """[(qualified name of the function, line, hidden before)] for each ``x.setParent(None)``."""
    found = []

    def walk(body, name):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                walk(node.body, f"{name}.{node.name}" if name else node.name)
                continue
            blocks = [b for field in ("body", "orelse", "finalbody") if (b := getattr(node, field, None))]
            for block in blocks:
                walk(block, name)
            call = getattr(node, "value", None)
            if (not blocks and isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "setParent" and call.args
                    and isinstance(call.args[0], ast.Constant) and call.args[0].value is None):
                hide = f"{ast.unparse(call.func.value)}.hide()"
                before = body[:body.index(node)]
                found.append((name, node.lineno, any(ast.unparse(b) == hide for b in before)))
    walk(ast.parse(source).body, "")
    return found


class DetachScanTest(unittest.TestCase):
    """The places that call ``setParent(None)``, read from the source."""

    def places(self):
        return [(path.relative_to(LIBRARY).as_posix(), *place) for path in sorted(LIBRARY.rglob("*.py"))
                for place in detachments(path.read_text(encoding="utf-8"))]

    def test_the_scan_finds_a_planted_call(self):
        planted = "class A:\n    def f(self, w):\n        if w:\n            w.setParent(None)\n"
        self.assertEqual(detachments(planted), [("A.f", 4, False)])
        hidden = planted.replace("            w.set", "            w.hide()\n            w.set")
        self.assertEqual(detachments(hidden), [("A.f", 5, True)])

    def test_each_part_is_hidden_first(self):
        places = self.places()
        self.assertTrue(places)
        self.assertEqual([p for p in places if not p[3]], [])

    def test_each_place_has_a_scene(self):
        self.assertEqual({p[:2] for p in self.places()}, set(SCENES))

    def test_the_scan_misses_no_call(self):
        text = sum(path.read_text(encoding="utf-8").count(".setParent(None)") for path in LIBRARY.rglob("*.py"))
        self.assertEqual(len(self.places()), text)


def report():
    """The numbers, for each scene as it is and with a part whose hide() does nothing."""
    from harness import qt_driver
    qt_driver.app()
    case = DetachedPartsTest("test_hide_is_the_remedy")
    print(f"{'show events of windows, platform windows':44} settled   at once   the same two when hide() does nothing")
    for name, scene in [("control: not hidden", layout_control), ("control: hidden first", hiding_control),
                        *names_of_scenes()]:
        counts = [measure(case, scene, at_once, stubborn)
                  for at_once, stubborn in ((False, False), (True, False), (False, True), (True, True))]
        print(f"{name:44} {'   '.join(map(str, counts))}")
        case.tearDown()


if __name__ == "__main__":
    report()

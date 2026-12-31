# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic_qt._painting: a paintEvent that raises leaves no open painter (#61)."""

import ast
import os
import subprocess
import sys
import unittest
import weakref
from unittest import mock

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

from fomantic_qt import _painting, message
from fomantic_qt._painting import open_painter, paints
from harness import paths, qt_driver

SOURCES = sorted((paths.ROOT / "fomantic_qt").rglob("*.py"))

# Each component of the harness, shown in a window. Its painting raises at the first painter and,
# where it paints on a layer too, at the second one. What Qt says about it goes to stderr.
RAISE = """
import resource, sys
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
from PySide6.QtCore import QCoreApplication, qInstallMessageHandler
from PySide6.QtWidgets import QWidget
from fomantic_qt import _painting
from harness import qt_driver, registry

said, reached = [], {}
qInstallMessageHandler(lambda kind, context, text: said.append(text))
app = qt_driver.app()
real = _painting.QPainter
state = {"at": 0, "made": 0, "keep": []}

class Failing(real):
    def __init__(self, device):
        super().__init__(device)
        state["made"] += 1
        self.fails = state["at"] and state["made"] == state["at"]
    def _check(self):
        if self.fails:
            self.fails = False
            raise RuntimeError("a fault in the painting")
    def setRenderHint(self, *args):
        self._check()
        super().setRenderHint(*args)
    def save(self):
        self._check()
        super().save()
    def fillRect(self, *args):
        self._check()
        super().fillRect(*args)
    def drawImage(self, *args):
        self._check()
        super().drawImage(*args)
    def setOpacity(self, *args):
        self._check()
        super().setOpacity(*args)

_painting.QPainter = Failing
for name, component in sorted(registry.discover().items()):
    seen = set()
    for spec in component.specimens():
        if spec.variant in seen or len(seen) == 4:
            continue
        seen.add(spec.variant)
        window = QWidget()
        window.resize(900, 700)
        widget = component.qt_build(spec, window)
        state["at"] = 0
        window.show()
        app.processEvents()
        for at in (1, 2):
            state.update(at=at, made=0)
            try:
                widget.repaint()
            except RuntimeError as error:
                if "a fault in the painting" not in str(error):
                    raise
                state["keep"].append(error)         # (its traceback holds the painter)
                reached[name] = reached.get(name, 0) + 1
            state["at"] = 0
        try:
            app.processEvents()
        except RuntimeError as error:
            state["keep"].append(error)
        qt_driver.dispose(window)
print("REACHED", len(reached), sorted(reached))
# (a painter that is ended between save() and restore() says so; that is all it does)
print("SAID", sorted({t for t in said if ("ainter" in t or "aint device" in t)
                      and "saved states" not in t}))
"""


class HelperTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def test_the_painters_are_ended_and_the_exception_goes_on(self):
        ended, image, layer = [], *(QImage(9, 9, QImage.Format.Format_ARGB32) for _ in range(2))

        class W(QWidget):
            @paints
            def paintEvent(self, event):
                self.mine = [open_painter(image), open_painter(layer)]
                for p, name in zip(self.mine, ("widget", "layer")):
                    end = p.end
                    p.end = lambda end=end, name=name: (ended.append(name), end())
                raise KeyError("x")

        w = W()
        with self.assertRaises(KeyError):
            w.paintEvent(None)
        self.assertEqual(ended, ["layer", "widget"])
        self.assertEqual([p.isActive() for p in w.mine], [False, False])
        self.assertEqual(_painting._open, [])

    def test_a_painter_of_the_caller_stays_open(self):
        image, inner, other = (QImage(9, 9, QImage.Format.Format_ARGB32) for _ in range(3))
        p = open_painter(image)                 # not in a paintEvent: nobody else ends it

        class W(QWidget):
            @paints
            def paintEvent(self, event):
                outer = open_painter(inner if event == "outer" else other)
                if event == "outer":
                    try:
                        self.paintEvent("inner_fails")      # one that paints another widget
                    except KeyError:
                        self.outer_active = outer.isActive()
                    outer.end()
                    return
                self.failed = outer
                raise KeyError("x")

        w = W()
        w.paintEvent("outer")
        self.assertTrue(w.outer_active)
        self.assertFalse(w.failed.isActive())
        self.assertTrue(p.isActive())
        p.end()


class LayerWidgetTest(unittest.TestCase):
    """A fading message paints through a widget of its own (#117): an exception there is an exception of the
    message's paintEvent, as at rest."""

    @classmethod
    def setUpClass(cls):
        qt_driver.app()

    def outcome(self, phase: str):
        """What reaches the caller, and what Python's hook hears, when the painting of a message raises."""
        m = message.Message("Header", "Text", width=200)
        m.resize(m.sizeHint())
        m._phase, m._fade_value = phase, 0.5
        painters, heard = [], []

        def fails(p, exposed):
            painters.append(p)
            raise KeyError(phase)

        image = QImage(m.size(), QImage.Format.Format_ARGB32_Premultiplied)
        drawn = []
        with mock.patch.object(m, "_paint_message", fails), \
                mock.patch.object(_painting.Layer, "draw", lambda layer: drawn.append(layer)), \
                mock.patch.object(sys, "excepthook", lambda kind, error, trace: heard.append(kind)):
            try:
                m.render(image)
                reached = None
            except KeyError as error:
                reached = type(error)
        self.assertEqual(len(painters), 1)
        self.assertFalse(painters[0].isActive())
        self.assertEqual(_painting._open, [])
        self.assertEqual(drawn, [], "the paintEvent went on after the exception")
        m.deleteLater()
        return reached, heard

    def test_an_exception_of_a_fading_message_is_as_one_at_rest(self):
        at_rest = self.outcome("visible")
        self.assertNotEqual(at_rest, (None, []))        # (it is seen somewhere)
        self.assertEqual(self.outcome("out"), at_rest)
        self.assertEqual(self.outcome("out"), at_rest)  # (and the next frame is as the first)

    def test_a_message_keeps_one_widget_for_its_frames_and_dies_with_it(self):
        m = message.Message("Header", "Text", width=200)
        m.resize(m.sizeHint())
        image = QImage(m.size(), QImage.Format.Format_ARGB32_Premultiplied)
        kept = []
        for value in (0.2, 0.5, 0.8):
            m._phase, m._fade_value = "out", value
            m.render(image)
            kept.append(m._layer_widget)
        self.assertEqual(len(set(map(id, kept))), 1)
        self.assertEqual(m.findChildren(QWidget), [])   # (not a child: the pictures change)
        self.assertFalse(kept[0].isVisible())
        self.assertIsNone(kept[0].draw)                 # (else the message keeps itself)
        message_gone, widget_gone = weakref.ref(m), weakref.ref(kept[0])
        del m, kept
        self.assertEqual((message_gone(), widget_gone()), (None, None))


class EveryModuleTest(unittest.TestCase):
    def test_each_painter_and_each_paint_event_uses_it(self):
        events, painters = 0, 0
        for path in SOURCES:
            if path.name == "_painting.py":
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                where = f"{path.name}:{getattr(node, 'lineno', 0)}"
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                    self.assertNotEqual(name, "QPainter", f"{where}: use open_painter()")
                    painters += name in ("open_painter", "Layer")       # (a Layer opens one)
                if isinstance(node, ast.FunctionDef) and node.name == "paintEvent":
                    events += 1
                    self.assertIn("paints", [getattr(d, "id", "") for d in node.decorator_list],
                                  f"{where}: @paints")
        self.assertGreater(events, 50)          # (the control: it read the library)
        self.assertGreater(painters, 80)

    def test_no_component_leaves_a_painter_open(self):
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(paths.ROOT)}
        done = subprocess.run([sys.executable, "-c", RAISE], env=env, cwd=paths.ROOT, timeout=300,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-3000:])
        reached, said = done.stdout.strip().split("\n")[-2:]
        self.assertGreater(int(reached.split()[1]), 55, reached)    # components whose paint raised
        self.assertEqual(said, "SAID []")


if __name__ == "__main__":
    unittest.main()

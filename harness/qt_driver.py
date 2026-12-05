# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Qt driver: offscreen PySide6, a component's specimens laid out like its gallery.

Everything component-specific goes through the component's ``qt_*`` adapter
methods (see harness.component); this module only places widgets, grabs
images and seeks animations.
"""

from __future__ import annotations

import os

# Rendering configuration only (never read back or printed).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_FONT_DPI", "96")
os.environ.setdefault("QT_SCALE_FACTOR", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QEnterEvent, QImage, QPalette  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

_app: QApplication | None = None


def app() -> QApplication:
    global _app
    if _app is None:
        _app = QApplication.instance() or QApplication([])
    return _app


def environment() -> dict:
    a = app()
    scr = a.primaryScreen()
    return {"platform": a.platformName(), "logicalDpi": scr.logicalDotsPerInch(),
            "devicePixelRatio": scr.devicePixelRatio(),
            "qt": __import__("PySide6").__version__}


def to_pil(img: QImage) -> Image.Image:
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    return Image.frombuffer("RGB", (w, h), bytes(img.constBits()), "raw", "RGB", bpl, 1).copy()


# -- input helpers a component's qt_set_state may use ------------------------

def enter(widget) -> None:
    c = QPointF(widget.width() / 2, widget.height() / 2)
    QApplication.sendEvent(widget, QEnterEvent(c, c, QPointF(widget.mapToGlobal(c.toPoint()))))


def leave(widget) -> None:
    QApplication.sendEvent(widget, QEvent(QEvent.Type.Leave))


def focus(widget) -> None:
    widget.setFocus(Qt.FocusReason.OtherFocusReason)


def press(widget, at: QPoint | None = None) -> None:
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     at if at is not None else QPoint(10, widget.height() // 2))


class Page(QWidget):
    """White page with the component's widgets at the gallery's cell positions."""

    def __init__(self, component, specs):
        super().__init__()
        self.component = component
        w, h = component.viewport
        self.setFixedSize(w, h)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.widgets: dict[str, QWidget] = {}
        for i, s in enumerate(specs):
            wdg = component.qt_build(s, self)
            wdg.setObjectName(s.id)
            wdg.move(component.page_pad_px, component.page_pad_px + i * component.cell_px)
            self.widgets[s.id] = wdg
        self.show()
        self.activateWindow()
        app().processEvents()
        # Qt focuses the first child when the window activates; a freshly
        # loaded web page has nothing focused, so match that.
        fw = QApplication.focusWidget()
        if fw is not None:
            fw.clearFocus()
            app().processEvents()

    def grab_widget(self, element_id: str) -> Image.Image:
        return to_pil(self.grab(self.widgets[element_id].geometry()).toImage())


def settle(component, widget) -> None:
    """Jump every running animation to its end value."""
    for a in component.qt_animations(widget):
        a.setCurrentTime(a.duration())
        a.stop()


def _set_state(component, widget, state: str) -> None:
    component.qt_set_state(widget, state)
    app().processEvents()
    got = component.qt_state(widget)
    if got != state:
        raise RuntimeError(f"Qt could not enter state {state!r}: got {got!r}")


def measure(component, widget) -> dict:
    g = widget.geometry()
    m = component.qt_measure(widget)
    m["rect"] = {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()}
    m.setdefault("parts", {})
    m["state"] = component.qt_state(widget)
    return m


def capture_states(component, plan: list[tuple[str, str]]) -> dict:
    """plan = [(specimen_id, state)] -> {(id, state): metrics + image}."""
    specs = component.specimens()
    out = {}
    for element_id, state in plan:
        page = Page(component, specs)
        w = page.widgets[element_id]
        settle(component, w)
        _set_state(component, w, state)
        settle(component, w)
        m = measure(component, w)
        m["image"] = page.grab_widget(element_id)
        out[(element_id, state)] = m
        page.close()
        page.deleteLater()
    return out


def capture_transition(component, element_id: str, to_state: str,
                       times_ms: list[float]) -> list[dict]:
    """Seek every animation to the same ABSOLUTE times the reference used.

    Seeking each side to a percentage of its own duration would make the
    frames blind to a wrong duration (measured: a 150 ms mutation passed all
    15 frames that way).
    """
    specs = component.specimens()
    frames = []
    for t_ms in times_ms:
        page = Page(component, specs)
        w = page.widgets[element_id]
        settle(component, w)
        _set_state(component, w, to_state)  # starts the animations
        for a in component.qt_animations(w):
            if a.state() == QAbstractAnimation.State.Running:
                a.pause()
                a.setCurrentTime(min(round(t_ms), a.duration()))
        m = measure(component, w)
        m["image"] = page.grab_widget(element_id)
        m["time_ms"] = t_ms
        m["declared"] = component.qt_declared_transitions(w)
        m["values"] = component.qt_frame_values(w)
        frames.append(m)
        page.close()
        page.deleteLater()
    return frames


def declared_transitions(component, element_id: str) -> list[dict]:
    page = Page(component, [s for s in component.specimens() if s.id == element_id])
    try:
        return component.qt_declared_transitions(page.widgets[element_id])
    finally:
        page.close()
        page.deleteLater()


# -- behaviour (Tier 4) -----------------------------------------------------

KEYS = {"Tab": Qt.Key.Key_Tab, "Space": Qt.Key.Key_Space, "Enter": Qt.Key.Key_Return}


class ScenarioPage:
    """Fixture of named widgets for a scenario, counting activations."""

    def __init__(self, component, fixture: dict[str, dict]):
        specs = {s.id: s for s in component.specimens()}
        chosen = [specs[v["specimen"]] for v in fixture.values()]
        self.page = Page(component, chosen)
        self.ids = {k: v["specimen"] for k, v in fixture.items()}
        self.names = {v: k for k, v in self.ids.items()}
        self.clicks = {k: 0 for k in fixture}
        for spec_id, w in self.page.widgets.items():
            name = self.names[spec_id]
            component.qt_activated(w).connect(lambda *_, n=name: self._count(n))
        fw = QApplication.focusWidget()
        if fw is not None:  # model "page loaded, nothing focused"
            fw.clearFocus()
        app().processEvents()

    def _count(self, name: str) -> None:
        self.clicks[name] += 1

    def press(self, key: str) -> None:
        target = QApplication.focusWidget() or self.page
        QTest.keyClick(target, KEYS[key])
        app().processEvents()

    def click(self, name: str) -> None:
        w = self.page.widgets[self.ids[name]]
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(w.width() // 2, w.height() // 2))
        app().processEvents()

    def observe(self) -> dict:
        fw = QApplication.focusWidget()
        focused = self.names.get(fw.objectName()) if fw is not None else None
        return {"focused": focused, "clicks": dict(self.clicks)}

    def close(self) -> None:
        self.page.close()
        self.page.deleteLater()

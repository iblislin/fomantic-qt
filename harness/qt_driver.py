# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Qt driver: offscreen PySide6, the same specimens laid out like the gallery."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_FONT_DPI", "96")
os.environ.setdefault("QT_SCALE_FACTOR", "1")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QEnterEvent, QImage, QPalette  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from harness import gallery  # noqa: E402
from harness.browser_driver import VIEWPORT  # noqa: E402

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


class Page(QWidget):
    """White page with buttons placed at the gallery's cell positions."""

    def __init__(self, specs: list[dict]):
        super().__init__()
        from fomantic_qt.button import Button  # after mutations are applied
        self.setFixedSize(VIEWPORT["width"], VIEWPORT["height"])
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.buttons: dict[str, "Button"] = {}
        for i, s in enumerate(specs):
            b = Button(s["text"], s["variant"], self)
            b.setObjectName(s["id"])
            b.setEnabled(not s["disabled"])
            b.resize(b.sizeHint())
            b.move(gallery.PAGE_PAD_PX, gallery.PAGE_PAD_PX + i * gallery.CELL_PX)
            self.buttons[s["id"]] = b
        self.show()
        self.activateWindow()
        app().processEvents()
        # Qt focuses the first child when the window activates; a freshly
        # loaded web page has nothing focused, so match that.
        fw = QApplication.focusWidget()
        if fw is not None:
            fw.clearFocus()
            app().processEvents()

    def grab_button(self, element_id: str) -> Image.Image:
        b = self.buttons[element_id]
        return to_pil(self.grab(b.geometry()).toImage())


def settle(button) -> None:
    """Jump every running animation to its end value."""
    for t in button.tracks():
        t.anim.setCurrentTime(t.anim.duration())
        t.anim.stop()


def enter(button) -> None:
    c = QPointF(button.width() / 2, button.height() / 2)
    QApplication.sendEvent(button, QEnterEvent(c, c, QPointF(button.mapToGlobal(c.toPoint()))))


def leave(button) -> None:
    from PySide6.QtCore import QEvent
    QApplication.sendEvent(button, QEvent(QEvent.Type.Leave))


def set_state(page: Page, button, state: str) -> None:
    if state == "hover":
        enter(button)
    elif state == "focus":
        button.setFocus(Qt.FocusReason.OtherFocusReason)
    elif state == "active":
        QTest.mousePress(button, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, QPoint(10, button.height() // 2))
    app().processEvents()
    if state not in ("default", "disabled") and button.state() != state:
        raise RuntimeError(f"Qt could not enter state {state!r}: got {button.state()!r}")


def measure(button) -> dict:
    s = button.style_now()
    g = button.geometry()
    top, right, bottom, left = s.padding
    f = button._text_font()

    def css(c: QColor) -> str:
        return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"

    from fomantic_qt.button import _px
    return {
        "rect": {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()},
        "style": {
            "backgroundColor": css(s.background), "color": css(s.color),
            "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
            "borderTopLeftRadius": f"{_px('borderRadius'):g}px",
            "paddingTop": f"{top:g}px", "paddingRight": f"{right:g}px",
            "paddingBottom": f"{bottom:g}px", "paddingLeft": f"{left:g}px",
            "fontSize": f"{f.pixelSize()}px", "fontWeight": str(int(f.weight())),
            "fontFamily": f.family(), "opacity": f"{s.opacity:g}",
        },
        "state": button.state(),
    }


def capture_states(plan: list[tuple[str, str]]) -> dict:
    """plan = [(specimen_id, state)] -> {(id, state): metrics + image}."""
    specs = gallery.specimens()
    out = {}
    for element_id, state in plan:
        page = Page(specs)
        b = page.buttons[element_id]
        settle(b)
        set_state(page, b, state)
        settle(b)
        m = measure(b)
        m["image"] = page.grab_button(element_id)
        out[(element_id, state)] = m
        page.close()
        page.deleteLater()
    return out


def capture_transition(element_id: str, to_state: str, times_ms: list[float]) -> list[dict]:
    """Seek every animation to the same ABSOLUTE times the reference used.

    Seeking each side to a percentage of its own duration would make the
    frames blind to a wrong duration (measured: a 150 ms mutation passed all
    15 frames that way).
    """
    from fomantic_qt.button import declared_transitions
    specs = gallery.specimens()
    frames = []
    for t_ms in times_ms:
        page = Page(specs)
        b = page.buttons[element_id]
        settle(b)
        set_state(page, b, to_state)  # starts the animations
        from PySide6.QtCore import QAbstractAnimation
        for t in b.tracks():
            if t.anim.state() == QAbstractAnimation.State.Running:
                t.anim.pause()
                t.anim.setCurrentTime(min(round(t_ms), t.anim.duration()))
        m = measure(b)
        m["image"] = page.grab_button(element_id)
        m["time_ms"] = t_ms
        m["declared"] = declared_transitions(b)
        m["values"] = {t.prop: (t.value.name(QColor.NameFormat.HexArgb)
                                if isinstance(t.value, QColor) else t.value)
                       for t in b.tracks()}
        frames.append(m)
        page.close()
        page.deleteLater()
    return frames


# -- behaviour (Tier 4) -----------------------------------------------------

class ScenarioPage:
    """Fixture of named buttons for a scenario, with click counters."""

    def __init__(self, fixture: dict[str, dict]):
        specs = {s["id"]: s for s in gallery.specimens()}
        chosen = [specs[v["specimen"]] for v in fixture.values()]
        self.page = Page(chosen)
        self.names = {v["specimen"]: k for k, v in fixture.items()}
        self.clicks = {k: 0 for k in fixture}
        for spec_id, b in self.page.buttons.items():
            name = self.names[spec_id]
            b.clicked.connect(lambda _=False, n=name: self._count(n))
        fw = QApplication.focusWidget()
        if fw is not None:  # model "page loaded, nothing focused"
            fw.clearFocus()
        app().processEvents()

    def _count(self, name: str) -> None:
        self.clicks[name] += 1

    def press(self, key: str) -> None:
        qt_key = {"Tab": Qt.Key.Key_Tab, "Space": Qt.Key.Key_Space,
                  "Enter": Qt.Key.Key_Return}[key]
        target = QApplication.focusWidget() or self.page
        QTest.keyClick(target, qt_key)
        app().processEvents()

    def click(self, name: str) -> None:
        spec_id = next(k for k, v in self.names.items() if v == name)
        b = self.page.buttons[spec_id]
        QTest.mouseClick(b, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(b.width() // 2, b.height() // 2))
        app().processEvents()

    def observe(self) -> dict:
        fw = QApplication.focusWidget()
        focused = self.names.get(fw.objectName()) if fw is not None else None
        return {"focused": focused, "clicks": dict(self.clicks)}

    def close(self) -> None:
        self.page.close()
        self.page.deleteLater()

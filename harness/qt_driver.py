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
from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QEvent, QPoint,  # noqa: E402
                            QPointF, QRect, Qt)
from PySide6.QtGui import (QColor, QCursor, QEnterEvent, QGuiApplication, QImage,  # noqa: E402
                           QPalette, QPixmap, QRegion)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from harness import qt_clock  # noqa: E402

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

    def __init__(self, component, specs, only: str | None = None):
        """``only``: build just that specimen (at the position it has among ``specs``), for a
        component whose specimens are independent and numerous (``Component.lazy_page``)."""
        super().__init__()
        self.component = component
        w, h = component.viewport
        if only is not None:
            # a page of one specimen reaches no further than its own cell
            spec = next(s for s in specs if s.id == only)
            top = component.cell_tops(specs)[specs.index(spec)]
            h = top + component.cell_for(spec) + component.page_pad_px
            w = component.viewport_for(spec)[0]
        self.setFixedSize(w, h)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)
        self.widgets: dict[str, QWidget] = {}
        for s, top in zip(specs, component.cell_tops(specs), strict=True):
            if only is not None and s.id != only:
                continue
            wdg = component.qt_build(s, self)
            wdg.setObjectName(s.id)
            wdg.move(component.page_pad_px, top)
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
        # The offscreen pointer outlives a page: one left over from an earlier
        # page can sit over a widget of this one, which then got an Enter when
        # it was shown and starts `hover`ed (moving the pointer away does not
        # undo it: measured). A freshly loaded page has the pointer over
        # nothing, so every widget the pointer is "over" is sent its Leave.
        for child in self.findChildren(QWidget):
            if child.underMouse():
                QApplication.sendEvent(child, QEvent(QEvent.Type.Leave))
        app().processEvents()

    def grab_widget(self, element_id: str, rect: dict | None = None,
                    scale: int = 1) -> Image.Image:
        """The page area of ``rect`` (default: the widget) plus the outset.

        ``scale`` > 1 renders the same area into a pixmap of that device pixel ratio (what
        ``QWidget.grab`` does with the widget's own ratio): the widgets paint in logical px
        and Qt rasterises them ``scale`` x finer, as a high-DPI screen would.

        The area can hold a part of another specimen. That one is brought to rest first: its own
        animation from its construction runs in real time, and the reference page is settled (#105).
        The specimen ``element_id`` stays as it is."""
        o = self.component.capture_outset
        if rect is None:
            g = self.widgets[element_id].geometry()
            rect = {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()}
        area = QRect(round(rect["x"]) - o, round(rect["y"]) - o,
                     round(rect["width"]) + 2 * o, round(rect["height"]) + 2 * o)
        for other_id, other in self.widgets.items():
            if other_id != element_id and other.geometry().intersects(area):
                settle(self.component, other)
        if scale == 1:
            return to_pil(self.grab(area).toImage())
        pm = QPixmap(area.size() * scale)
        pm.setDevicePixelRatio(scale)
        pm.fill(Qt.GlobalColor.transparent)
        self.render(pm, QPoint(), QRegion(area),
                    QWidget.RenderFlag.DrawWindowBackground | QWidget.RenderFlag.DrawChildren)
        return to_pil(pm.toImage())


def settle(component, widget) -> None:
    """Jump every running animation to its end value.

    An infinite animation has no end: it is held paused at time 0, as the
    browser driver holds its infinite CSS animations.
    """
    for a in component.qt_animations(widget):
        if a.loopCount() < 0:
            if a.state() == QAbstractAnimation.State.Running:
                a.pause()
            a.setCurrentTime(0)
            continue
        a.setCurrentTime(a.duration())
        a.stop()


def _set_state(component, widget, state: str) -> None:
    """Enter ``state``; the animations this starts are paused at their start.

    They are paused before any event is handled, as the browser side holds its timeline: a thread
    that got no CPU in processEvents() let them end in real time (#78). The state was wrong then
    (`hiding` was over), or it was right and tier 3 did not seek what had ended.
    """
    component.qt_set_state(widget, state)
    for a in component.qt_animations(widget):
        if a.state() == QAbstractAnimation.State.Running:
            a.pause()
    app().processEvents()
    got = component.qt_state(widget)
    if got != state:
        raise RuntimeError(f"Qt could not enter state {state!r}: got {got!r}")


def _to_page(widget, r: dict) -> dict:
    g = widget.geometry()
    return {"x": g.x() + r["x"], "y": g.y() + r["y"], "width": r["width"],
            "height": r["height"]}


def measure(component, widget) -> dict:
    """qt_measure() with its widget-local rects mapped to page coordinates."""
    g = widget.geometry()
    m = component.qt_measure(widget)
    box = m.pop("box", None) or {"x": 0, "y": 0, "width": g.width(), "height": g.height()}
    m["rect"] = _to_page(widget, box)
    m.setdefault("parts", {})
    for part in m["parts"].values():
        if "rect" in part:
            part["rect"] = _to_page(widget, part["rect"])
    m["state"] = component.qt_state(widget)
    return m


def _discard(page) -> None:
    """Close a capture page, first releasing a mouse button a state pressed.

    A press (the `active` state) left held keeps Qt's implicit mouse grab on
    a widget of the closed page, and every later pointer move is then a drag
    that delivers no Enter / Leave anywhere (measured: tier 4 `hover` failed
    after tier 2 had captured a pressed state). Released outside every
    widget, so nothing is clicked.
    """
    if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
        QTest.mouseRelease(page, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           QPoint(page.width() - 1, page.height() - 1))
        app().processEvents()
    dispose(page)


def dispose(page) -> None:
    """Close a page and destroy it now, not at the next event-loop spin.

    ``deleteLater`` alone leaves every page of the run alive until the first
    event processing of a later tier 4 scenario, whose ``wait`` step then pays
    for tearing them all down (measured: a 100 ms wait took 561 ms once a
    dozen components' pages had piled up, so a modal's 500 ms animation ran
    out inside it). Flushing the deferred deletes here puts that cost in the
    capture, where nothing is timed.
    """
    page.close()
    page.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def capture_states(component, plan: list[tuple[str, str]]) -> dict:
    """plan = [(specimen_id, state)] -> {(id, state): metrics + image}; a specimen with
    ``probe_scales_for`` also gets ``scaled`` = {scale: image of the same area at that
    device pixel ratio}, rendered from the same page in the same state."""
    specs = component.specimens()
    out = {}
    for element_id, state in plan:
        page = Page(component, specs, only=element_id if component.lazy_page else None)
        w = page.widgets[element_id]
        settle(component, w)
        _set_state(component, w, state)
        settle(component, w)
        m = measure(component, w)
        m["image"] = page.grab_widget(element_id, m["rect"])
        scales = component.probe_scales_for(element_id)
        if scales:
            m["scaled"] = {s: page.grab_widget(element_id, m["rect"], s) for s in scales}
        out[(element_id, state)] = m
        _discard(page)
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
        page = Page(component, specs, only=element_id if component.lazy_page else None)
        w = page.widgets[element_id]
        settle(component, w)
        _set_state(component, w, to_state)  # starts the animations and pauses them
        if any(a.state() == QAbstractAnimation.State.Running for a in component.qt_animations(w)):
            raise RuntimeError(f"{component.name}: an animation of {element_id!r} started "
                               f"after the state change to {to_state!r}; real time moves it")
        for a in component.qt_animations(w):
            # Paused: started by the state change, or an infinite animation settle() holds at 0,
            # sought like the browser's. Running: the end of one before it in this loop started it
            # (a toast collapses when it has scaled out).
            if a.state() != QAbstractAnimation.State.Stopped:
                if a.state() == QAbstractAnimation.State.Running:
                    a.pause()
                a.setCurrentTime(min(round(t_ms), a.duration()))
        m = measure(component, w)
        m["image"] = page.grab_widget(element_id, m["rect"])
        m["time_ms"] = t_ms
        m["declared"] = component.qt_declared_transitions(w)
        m["values"] = component.qt_frame_values(w)
        m["frame_parts"] = component.qt_frame_parts(w)
        frames.append(m)
        _discard(page)
    return frames


def declared_transitions(component, element_id: str) -> list[dict]:
    page = Page(component, [s for s in component.specimens() if s.id == element_id])
    try:
        return component.qt_declared_transitions(page.widgets[element_id])
    finally:
        dispose(page)


# -- behaviour (Tier 4) -----------------------------------------------------

_NO = Qt.KeyboardModifier.NoModifier
# Canonical key name (harness.tier4_scenarios.KEYS) -> (Qt key, modifiers).
QT_KEYS = {"Tab": (Qt.Key.Key_Tab, _NO),
           "Shift+Tab": (Qt.Key.Key_Tab, Qt.KeyboardModifier.ShiftModifier),
           "Space": (Qt.Key.Key_Space, _NO), "Enter": (Qt.Key.Key_Return, _NO),
           "Escape": (Qt.Key.Key_Escape, _NO), "Up": (Qt.Key.Key_Up, _NO),
           "Down": (Qt.Key.Key_Down, _NO), "Left": (Qt.Key.Key_Left, _NO),
           "Right": (Qt.Key.Key_Right, _NO), "Home": (Qt.Key.Key_Home, _NO),
           "End": (Qt.Key.Key_End, _NO), "Backspace": (Qt.Key.Key_Backspace, _NO),
           "PageUp": (Qt.Key.Key_PageUp, _NO), "PageDown": (Qt.Key.Key_PageDown, _NO)}
_SETTLE_ROUNDS = 20


class ScenarioPage:
    """Fixture of named widgets for a scenario, counting activations.

    From here to ``close()`` the timers and the animations of the whole process stand still between
    two steps (``harness.qt_clock``)."""

    def __init__(self, component, fixture: dict[str, dict]):
        app()  # tier 4 may run without tiers 2/3 having created it
        self.clock = qt_clock.Clock()
        self.clock.install()
        try:
            self._open(component, fixture)
        except BaseException:
            self.clock.uninstall()
            raise

    def _open(self, component, fixture: dict[str, dict]) -> None:
        specs = {s.id: s for s in component.specimens()}
        chosen = [specs[v["specimen"]] for v in fixture.values()]
        self.component = component
        # Every window is at the same place on the offscreen screen, so one that somebody left
        # open lies over the page and takes its pointer: a `hover` step then reads null in Qt,
        # which looks like a fault of the component (it was a "known failure" for weeks).
        left = [f"{type(w).__name__} {w.objectName()!r}" for w in QApplication.topLevelWidgets()
                if w.isVisible()]
        if left:
            raise RuntimeError(f"windows that are still shown would take the pointer: {left}; "
                               f"end them with qt_driver.dispose()")
        # The previous page left the pointer where its last step put it; a page
        # large enough to cover that spot (a 900 px scene) would be shown under it
        # and take an Enter that no later move undoes (measured: "start hovered"
        # on the third component of a run). Park the pointer first, at the screen's
        # far corner, which a page placed at the screen's origin rarely covers.
        screen = QGuiApplication.primaryScreen().geometry()
        QCursor.setPos(screen.right(), screen.bottom())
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
        # Model "page loaded, pointer over nothing". The offscreen cursor
        # outlives a page, and a page opened under it gets an Enter that a
        # later move never undoes (measured), so close() parks the pointer in
        # an empty corner and this checks the new page starts un-hovered.
        # A page taller or wider than the (800 x 600) offscreen screen has a corner
        # no pointer can reach: a move there is ignored and the pointer stays over
        # the previous page's last target. So the corner is the page's, clamped
        # to the screen.
        screen, origin = self.page.screen().geometry(), self.page.mapToGlobal(QPoint(0, 0))
        self._corner = QPoint(min(self.page.width(), screen.right() - origin.x() + 1) - 1,
                              min(self.page.height(), screen.bottom() - origin.y() + 1) - 1)
        if self.page.childAt(self._corner) is not None:
            raise RuntimeError("the page's bottom-right corner (or the screen's, for a page "
                               "larger than the screen) is covered by a widget; enlarge the "
                               "component's viewport or move the fixture's widgets")
        QTest.mouseMove(self.page, self._corner)
        app().processEvents()
        stale = [n for n, i in self.ids.items() if self.page.widgets[i].underMouse()]
        if stale:
            raise RuntimeError(f"fixture members {stale} start hovered; a previous page "
                               f"was not closed through ScenarioPage.close()")

    def _count(self, name: str) -> None:
        self.clicks[name] += 1

    def press(self, key: str) -> None:
        target = QApplication.focusWidget() or self.page
        qt_key, mods = QT_KEYS[key]
        QTest.keyClick(target, qt_key, mods)
        app().processEvents()

    def type(self, text: str) -> None:
        QTest.keyClicks(QApplication.focusWidget() or self.page, text)
        app().processEvents()

    def _at(self, name: str, part: str | None):
        w = self.page.widgets[self.ids[name]]
        if part is None:
            return w, QPoint(w.width() // 2, w.height() // 2)
        return self.component.qt_part_at(w, part)

    def click(self, name: str, part: str | None = None) -> None:
        # The pointer travels to the target first, as Playwright's mouse
        # does: QTest.mouseClick alone would leave hover on the old widget.
        w, at = self._at(name, part)
        QTest.mouseMove(w, at)
        app().processEvents()
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, _NO, at)
        app().processEvents()

    def hover(self, name: str, part: str | None = None) -> None:
        # A real pointer move: Qt delivers Leave to the old and Enter to the
        # new widget, so underMouse() and hover styling follow it.
        w, at = self._at(name, part)
        QTest.mouseMove(w, at)
        app().processEvents()

    def act(self, name: str, action: str) -> None:
        """The component's own implementation of one of its ``actions``."""
        self.component.qt_act(self.page.widgets[self.ids[name]], action)
        app().processEvents()

    def drag(self, name: str, part: str, dx: float, dy: float) -> None:
        """Press on the part, move (dx, dy) px in the browser driver's number of moves, release.

        The moves are real pointer moves with the button held (Qt's implicit grab keeps
        delivering them to the pressed widget, as the document-level listeners of a
        browser page keep receiving them).
        """
        from harness.browser_driver import BrowserDriver
        w, at = self._at(name, part)
        QTest.mouseMove(w, at)
        app().processEvents()
        QTest.mousePress(w, Qt.MouseButton.LeftButton, _NO, at)
        app().processEvents()
        n = BrowserDriver.DRAG_STEPS
        for i in range(1, n + 1):
            QTest.mouseMove(w, QPoint(round(at.x() + dx * i / n), round(at.y() + dy * i / n)))
            app().processEvents()
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton, _NO,
                           QPoint(round(at.x() + dx), round(at.y() + dy)))
        app().processEvents()

    def wait_animation(self) -> None:
        """Jump every running animation of every fixture widget to its end."""
        for _ in range(_SETTLE_ROUNDS):
            running = [a for w in self.page.widgets.values()
                       for a in self.component.qt_animations(w)
                       if a.state() == QAbstractAnimation.State.Running]
            if not running:
                return
            for a in running:
                a.setCurrentTime(a.totalDuration() if a.totalDuration() >= 0 else a.duration())
            app().processEvents()
        raise RuntimeError("Qt animations still running after settling "
                           "(an infinite animation cannot be waited for)")

    def wait(self, ms: float) -> None:
        """Let ``ms`` pass (QTimer delays, running animations) on the clock that only the steps
        move, as the browser driver does. It takes less real time than that."""
        self.clock.advance(ms)

    def _member_of(self, w) -> str | None:
        """The fixture member that is ``w`` or contains it."""
        while w is not None:
            if w.objectName() in self.names and self.page.widgets.get(w.objectName()) is w:
                return self.names[w.objectName()]
            w = w.parentWidget()
        return None

    def observe(self, want: dict) -> dict:
        out = {}
        for k, members in want.items():
            if k == "focused":
                out[k] = self._member_of(QApplication.focusWidget())
            elif k == "hovered":
                out[k] = next((n for n, i in self.ids.items()
                               if self.page.widgets[i].underMouse()), None)
            elif k == "clicks":
                out[k] = {m: self.clicks[m] for m in members}
            else:
                read = getattr(self.component, self.component.observable(k).qt)
                out[k] = {m: read(self.page.widgets[self.ids[m]]) for m in members}
        return out

    def close(self) -> None:
        try:
            QTest.mouseMove(self.page, self._corner)  # leave every widget (see __init__)
            app().processEvents()
            dispose(self.page)
        finally:
            self.clock.uninstall()

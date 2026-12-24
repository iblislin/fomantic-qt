# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Drop the last reference to a window inside a signal of a component in it (#79).

    python tests/dropping.py list                          # JSON: component -> its signals
    python tests/dropping.py <component> <signal> [alone]  # one of them: exit status 0 when nothing broke

``tests/test_drop_in_event.py`` runs each in a process of its own: a use of a deleted widget ends the
process, or PySide prints an exception that left an override. The component is in the layout of a plain
window (``alone``: it is the window itself). The program gives it the events of a user, through
the window as the pointer and the keyboard do, until the signal comes; the slot then drops the window.
The collector is off, so nothing but that decides when the window goes.

A signal is ``Class.name``: a signal that a class of this library declares, or one of ``QT_SIGNALS`` on an
editor or a button.
"""

from __future__ import annotations

import gc
import json
import pathlib
import sys
import weakref

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "soak")]

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt, Signal  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QApplication, QLineEdit,  # noqa: E402
                               QVBoxLayout, QWidget)
from shiboken6 import isValid  # noqa: E402

import components as soak  # noqa: E402

QT_SIGNALS = {
    QLineEdit: ("textEdited", "textChanged", "returnPressed", "editingFinished", "selectionChanged",
                "cursorPositionChanged"),
    QAbstractSpinBox: ("valueChanged", "editingFinished"),
    QAbstractButton: ("clicked", "pressed", "released", "toggled"),
}
KEYS = (Qt.Key.Key_Space, Qt.Key.Key_A, Qt.Key.Key_1, Qt.Key.Key_Return, Qt.Key.Key_Down, Qt.Key.Key_Return,
        Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_End, Qt.Key.Key_Home, Qt.Key.Key_Backspace,
        Qt.Key.Key_Tab, Qt.Key.Key_Escape)
NONE = Qt.KeyboardModifier.NoModifier
LEFT = Qt.MouseButton.LeftButton


def makers() -> dict:
    """The components of the memory test, with a filled one where an empty one has no signal."""
    from fomantic_qt import card, comment, feed, item, step
    from fomantic_qt.breadcrumb import Breadcrumb, Divider, Section
    from fomantic_qt.button import Button
    from fomantic_qt.button_group import ButtonGroup
    from fomantic_qt.contrib.file_path import FilePathField
    from fomantic_qt.dimmer import DimmableSegment
    from fomantic_qt.dropdown import Dropdown
    from fomantic_qt.form import FormField
    from fomantic_qt.input import Input
    from fomantic_qt.label import Label
    from fomantic_qt.message import Message
    from fomantic_qt.number_input import NumberInput
    from fomantic_qt.search import Search
    spec = comment.CommentSpec("A name", text="a text", actions=("Reply",))
    return {
        **soak.components(),
        "breadcrumb": lambda: Breadcrumb([Section("Home", link=True), Divider(), Section("Here")]),
        "button group": lambda: ButtonGroup(["One", "Two"], active=0),
        "cards": lambda: card.Cards([card.CardSpec(header="A card")], link=True),
        "comments": lambda: comment.Comments([spec, spec]),
        "dimmable segment": lambda: DimmableSegment("A title", "a text"),
        "feed": lambda: feed.Feed([feed.EventSpec(like="4 Likes", date="today")]),
        "file path": lambda: FilePathField(value="/a", default_text=lambda: "b", picker=lambda *_: "/c"),
        "form field": lambda: FormField("Name"),
        "input": Input,
        "input action": lambda: Input(action=Button("Add")),
        "items": lambda: item.Items([item.ItemSpec("A header", header_link=True)]),
        "label": lambda: Label("A label", delete=True),
        "message": lambda: Message("A header", "a text", closable=True),
        "number input": lambda: NumberInput(0, 100, 1),
        "search": lambda: Search([{"title": "a1 apple"}, {"title": "a1 pear"}], search_delay=0),
        "search dropdown": lambda: Dropdown(["apple", "pear"], search=True),
        "steps": lambda: step.Steps([step.StepSpec("a", link=True), step.StepSpec("b", link=True)]),
    }


def parts(window: QWidget) -> list[QWidget]:
    return [w for w in (window, *window.findChildren(QWidget)) if isValid(w)]


def signals_of(widget: QWidget) -> dict[str, tuple]:
    """``Class.name`` -> (part, name) for each signal in the component."""
    found = {}
    for part in parts(widget):
        cls = type(part)
        for base in cls.__mro__:
            if base.__module__.startswith("fomantic_qt"):
                for name, value in vars(base).items():
                    if isinstance(value, Signal):
                        found.setdefault(f"{cls.__name__}.{name}", (part, name))
        for qt, names in QT_SIGNALS.items():
            if isinstance(part, qt):
                for name in names:
                    if hasattr(part, name) and (name != "toggled" or part.isCheckable()):
                        found.setdefault(f"{qt.__name__ if qt is QLineEdit else cls.__name__}.{name}", (part, name))
    return found


def build(name: str, alone: bool) -> tuple[QWidget, QWidget]:
    """(the window, the component)."""
    component = makers()[name]()
    if alone:
        return component, component
    window = QWidget()
    QVBoxLayout(window).addWidget(component)
    return window, component


def user(window_of, stop) -> None:
    """The events of a user, until ``stop()``. ``window_of()`` gives the window, or None when it has
    gone; no reference to it is kept over an event."""
    handle = window_of().windowHandle()
    size = window_of().size()

    def places():
        """The middle and the ends of each visible part, the smallest part first."""
        window, out = window_of(), []
        for part in parts(window):
            if part.isVisible() and part.window() is window and part.width() > 2 and part.height() > 2:
                w, h = part.width(), part.height()
                for x, y in ((w // 2, h // 2), (8, h // 2), (w - 8, h // 2), (w // 2, 8), (w - 14, 14),
                             (w // 2, h - 8)):
                    at = part.mapTo(window, QPoint(x, y))
                    if window.rect().contains(at):
                        out.append((w * h, at.x(), at.y()))
        return [QPoint(x, y) for _, x, y in sorted(set(out))]

    def step(act) -> bool:
        act()
        if not stop():
            QTest.qWait(1)
        return stop()

    for turn in range(3):
        for at in places():
            if step(lambda: QTest.mouseMove(handle, at)) or \
                    step(lambda: QTest.mousePress(handle, LEFT, NONE, at)) or \
                    step(lambda: QTest.mouseMove(handle, at + QPoint(3, 0))) or \
                    step(lambda: QTest.mouseRelease(handle, LEFT, NONE, at)):
                return
            if turn and any(step(lambda k=k: QTest.keyClick(handle, k)) for k in KEYS):
                return
        for _ in range(12):
            if any(step(lambda k=k: QTest.keyClick(handle, k)) for k in KEYS):
                return
        for at in places():
            def wheel():
                target = window_of().childAt(at) or window_of()
                where = target.mapFrom(window_of(), at)
                event = QWheelEvent(QPointF(where), QPointF(target.mapToGlobal(where)), QPoint(0, 0), QPoint(0, 120),
                                    Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False)
                QApplication.sendEvent(target, event)
            if step(wheel):
                return
        for _ in range(60):             # what an animation or a timer sends
            if step(lambda: QTest.qWait(10)):
                return
    del size


def drop(name: str, signal: str, alone: bool) -> int:
    window, component = build(name, alone)
    part, which = signals_of(component)[signal]
    window.resize(max(window.sizeHint().width(), 420), max(window.sizeHint().height(), 260))
    window.show()
    window.activateWindow()
    QTest.qWait(5)
    holder, came = [window], []

    def slot(*_args) -> None:
        came.append(1)
        holder.clear()
    getattr(part, which).connect(slot)
    gone = weakref.ref(window)
    del window, component, part
    user(lambda: holder[0] if holder else None, lambda: bool(came))
    if not came:
        print("NEVER")
        return 3
    QTest.qWait(5)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    print("GONE" if gone() is None else "STAYS")
    return 0


def main() -> int:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if sys.argv[1] == "list":
        print(json.dumps({name: sorted(signals_of(make())) for name, make in makers().items()}))
        return 0
    gc.disable()
    return drop(sys.argv[1], sys.argv[2], "alone" in sys.argv[3:])


if __name__ == "__main__":
    status = main()
    sys.stdout.flush()
    sys.stderr.flush()
    import os
    os._exit(status)

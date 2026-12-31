# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Drop the last reference to a window inside a signal of a component in it (#79).

    python tests/dropping.py list                          # JSON: component -> its signals
    python tests/dropping.py <component> <signal> [alone]  # one of them: exit status 0 when nothing broke
    python tests/dropping.py <component> <signal> keys     # the same, with the keyboard only
    python tests/dropping.py <component> <signal> space    # with Tab and Space only
    python tests/dropping.py <component> <signal> reader   # a screen reader presses its buttons
    python tests/dropping.py <component> <signal> asks     # the slot runs an event loop first, as a dialog does
    python tests/dropping.py <component> each <way> <signal> ...    # one after the other, <way> as above or ""

``tests/test_drop_in_event.py`` runs the signals of one component in one process, and each in a process of
its own when that one fails: a use of a deleted widget ends the process, or PySide prints an exception
that left an override. The component is in the layout of a plain
window (``alone``: it is the window itself). The program gives it the events of a user, through
the window as the pointer and the keyboard do, until the signal comes; the slot then drops the window.
The collector is off, so nothing but that decides when the window goes.

A signal is ``Class.name``: a signal that a class of this library declares, or one of ``QT_SIGNALS`` on an
editor or a button.
"""

from __future__ import annotations

import functools
import gc
import json
import pathlib
import sys
import weakref

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "soak")]

from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QEvent, QEventLoop, QObject,  # noqa: E402
                            QPoint, QPointF, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import QAccessible, QAccessibleActionInterface, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QApplication, QLineEdit,  # noqa: E402
                               QPushButton, QVBoxLayout, QWidget)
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
    from fomantic_qt import card, comment, feed, form_ui, item, nag, step
    from fomantic_qt.breadcrumb import Breadcrumb, Divider, Section
    from fomantic_qt.button import Button
    from fomantic_qt.button_group import ButtonGroup
    from fomantic_qt.calendar import Calendar, CalendarField
    from fomantic_qt.contrib.download import DownloadRow
    from fomantic_qt.contrib.file_path import FilePathField
    from fomantic_qt.dimmer import DimmableSegment
    from fomantic_qt.dropdown import Dropdown
    from fomantic_qt.flyout import FlyoutContext
    from fomantic_qt.form import FormField
    from fomantic_qt.input import Input
    from fomantic_qt.label import Label
    from fomantic_qt.menu import Menu
    from fomantic_qt.message import Message
    from fomantic_qt.modal import Modal
    from fomantic_qt.number_input import NumberInput
    from fomantic_qt.popup import Popup
    from fomantic_qt.search import Search
    from fomantic_qt.sidebar import Pushable
    from fomantic_qt.state import State
    from fomantic_qt.toast import Toast, ToastAction
    spec = comment.CommentSpec("A name", text="a text", actions=("Reply",))
    link = "<a href='#here'>a link in a text that is long</a>"

    def toast():
        toast = Toast()
        toast.show_toast("A message", "A title", display_time=0, actions=(ToastAction("Undo"),))
        return toast

    def state():
        button = Button("Save")
        State(button, {"inactive": "Save", "active": "Saved", "hover": "Do it"})
        return button

    def popup():
        target = Button("Target")
        target.kept = Popup(target, "Tip", on="click")
        return target

    return {
        **soak.components(),
        # (the same component again, open before the user acts: see START)
        "calendar open": CalendarField,
        "calendar page": Calendar,
        "download failed": DownloadRow,
        "flyout open": lambda: FlyoutContext(None, "left", "A title", "a text", close_icon=True),
        "form with rules": lambda: form_ui.Form((form_ui.Field("a", "A"), form_ui.Submit()), rules={"a": ["notEmpty"]}),
        "menu to select": lambda: Menu(("a", "b", "c"), "vertical", active=0, selectable=True),
        "message with a link": lambda: Message("A header", link, text_format="rich", open_links=False, closable=True,
                                               focusable_close=True),
        "modal open": lambda: soak.hosted(lambda host: Modal(host, "A title", "a text", (("OK", "primary"),))),
        "modal with a link": lambda: soak.hosted(
            lambda host: Modal(host, "A title", link, (("OK", "primary"),), text_format="rich", open_links=False)),
        "nag open": nag.Nag,
        "popup on click": popup,
        "search with results": lambda: Search([{"title": "a1 apple"}, {"title": "a1 pear"}], search_delay=0),
        "sidebar open": Pushable,
        "state": state,
        "toast with an action": toast,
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
        "items": lambda: item.Items([item.ItemSpec("A header", header_link=True)], link=True),
        "label": lambda: Label("A label", delete=True),
        "message": lambda: Message("A header", "a text", closable=True),
        "number input": lambda: NumberInput(0, 100, 1),
        "search": lambda: Search([{"title": "a1 apple"}, {"title": "a1 pear"}], search_delay=0),
        "search dropdown": lambda: Dropdown(["apple", "pear"], search=True),
        "steps": lambda: step.Steps([step.StepSpec("a", link=True), step.StepSpec("b", link=True)]),
    }


def _results(search) -> None:
    search.field.setFocus()
    search.set_value("a1")
    search.query()
    search.show_results()


def _fade_twice(box) -> None:
    box.transition.animate("fade out")
    box.transition.animate("fade in")       # it starts when the first ends


def _flip_twice(shape) -> None:
    shape.flip("up")
    shape.flip("up")            # it waits for the first: a timer starts it


def _prompt_goes(field) -> None:
    field.set_error(True, "Wrong")
    field.hide_prompt()


# What the program does before the user acts. The signal then comes from the animation or the timer. For a
# scene in OPENED the animation is over first, and the signal comes from the event of the user that closes it.
START = {
    "calendar open": lambda c: c.show_popup(),
    "dimmer": lambda c: c.kept.show_dimmer(),
    "download": lambda c: c.set_waiting(),
    "download failed": lambda c: c.set_failed("no network"),
    "file path": _prompt_goes,
    "flyout": lambda c: c.show_flyout(),
    "flyout open": lambda c: c.show_flyout(),
    "form": lambda c: _prompt_goes(c.field("a")),
    "form field": _prompt_goes,
    "form field wrapped": _prompt_goes,
    "modal": lambda c: c.kept.show_modal(),
    "modal open": lambda c: c.kept.show_modal(),
    "modal with a link": lambda c: c.kept.show_modal(),
    "nag": lambda c: (c.show_nag(), c.hide_nag()),
    "nag open": lambda c: c.show_nag(),
    "popup": lambda c: c.kept.show_popup(),
    "search with results": _results,
    "shape": _flip_twice,
    "sidebar": lambda c: c.show_sidebar(),
    "sidebar open": lambda c: c.show_sidebar(),
    "transition": _fade_twice,
}
OPENED = {"calendar open", "flyout open", "modal open", "modal with a link", "nag open", "search with results",
          "sidebar open"}


def settle(window: QWidget) -> None:
    """Take each animation that has an end to it, and wait until none runs."""
    for _ in range(100):
        stages = [o.__dict__["_fqt_stage"] for o in (window, *window.findChildren(QObject))
                  if "_fqt_stage" in getattr(o, "__dict__", ())]
        running = [a for stage in stages for a in stage.children() if isinstance(a, QAbstractAnimation)
                   and a.totalDuration() > 0 and a.state() == QAbstractAnimation.State.Running]
        if not running:
            return
        for animation in running:
            if isValid(animation):          # (the end of one can delete another)
                animation.setCurrentTime(animation.totalDuration())
        QTest.qWait(1)
    raise RuntimeError("the animations do not come to an end")


def _open_calendar(window: QWidget) -> None:
    settle(window)
    next(p for p in parts(window) if type(p).__name__ == "CalendarField").show_popup()
    settle(window)


def _show_message(window: QWidget) -> None:
    next(p for p in parts(window) if type(p).__name__ == "Message").show_now()


def _open_flyout(window: QWidget) -> None:
    settle(window)
    next(p for p in parts(window) if type(p).__name__ == "FlyoutContext").show_flyout()
    settle(window)


def _show_nag(window: QWidget) -> None:
    next(p for p in parts(window) if type(p).__name__ == "Nag").show_nag()      # (nothing while it shows)


# What is so before each event of the pointer and the keyboard. A click on a day selects it only while the
# popup is open, and a click next to the popup closes it: without this, the speed of the computer decided
# whether a later click found it open. The first click of all closes the message. Escape closes the flyout,
# also when no widget has the focus (#92). The nag of "nag" goes away at once: a click had to come before it
# was gone, and as a window of its own it mostly came too late (#115).
BEFORE = {("calendar open", "CalendarField.changed"): _open_calendar,
          ("nag", "Nag.clicked"): _show_nag,
          ("flyout open", "Flyout.closeRequested"): _open_flyout,
          **{("message with a link", signal): _show_message for signal in (
              "Message.linkActivated", "_CloseButton.clicked", "_CloseButton.pressed", "_CloseButton.released")}}
SIZE = {"calendar open": (460, 520)}        # (the popup needs room below its field)


class NoHold(QWidget):
    """A control: it reads itself after its signal and does not hold its window."""

    clicked = Signal()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, 100)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit()
        self.update()


CONTROLS = {"control editor": QLineEdit, "control handler": NoHold}


def parts(window: QWidget) -> list[QWidget]:
    return [w for w in (window, *window.findChildren(QWidget)) if isValid(w)]


def signals_of(widget: QWidget) -> dict[str, tuple]:
    """``Class.name`` -> (part, name) for each signal in the component."""
    found = {}
    inside = parts(widget)
    inside += [getattr(p, name) for p in inside for name in ("state_module", "transition")
               if isinstance(getattr(p, name, None), QObject)]
    for part in inside:
        cls = type(part)
        for base in cls.__mro__:
            if base.__module__.startswith("fomantic_qt") or base is NoHold:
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
    component = {**makers(), **CONTROLS}[name]()
    if alone:
        return component, component
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addWidget(component)
    layout.addWidget(QPushButton("Another widget"))     # (the focus can go to it)
    return window, component


def typist(window_of, stop) -> None:
    """Keys only, as the pointer comes first in ``user``: the same signal can have two ways."""
    handle = window_of().windowHandle()
    for key in (*KEYS[4:], *KEYS, *KEYS[4:], *KEYS) * 2:
        QTest.keyClick(handle, key)
        if not stop():
            QTest.qWait(1)
        if stop():                  # (a timer can send it, too)
            return


def spacer(window_of, stop) -> None:
    """Tab and Space only: a button sends its signal when Space goes up, in another handler than Enter's."""
    handle = window_of().windowHandle()
    for key in (Qt.Key.Key_Space, Qt.Key.Key_Tab) * 6:
        QTest.keyClick(handle, key)
        if not stop():
            QTest.qWait(1)
        if stop():
            return


def reader(window_of, stop) -> None:
    """A screen reader presses each button of the component: Qt sends the signal from a timer, in no event."""
    buttons = [weakref.ref(b) for b in window_of().findChildren(QAbstractButton) if type(b) is not QPushButton]
    for button in buttons:
        QAccessible.queryAccessibleInterface(button()).actionInterface().doAction(
            QAccessibleActionInterface.pressAction())
        for _ in range(50):
            if stop():
                return
            QTest.qWait(10)


def user(window_of, stop, before=None) -> None:
    """The events of a user, until ``stop()``. ``window_of()`` gives the window, or None when it has
    gone; no reference to it is kept over an event. ``before(window)`` runs before each event."""
    handle = window_of().windowHandle()
    size = window_of().size()
    grid = [QPoint(x, y) for y in range(8, size.height(), 14) for x in range(8, size.width(), 14)]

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
        if before:
            before(window_of())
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
        for at in grid if turn == 0 else ():            # (a link, a small cross)
            if step(lambda: QTest.mouseMove(handle, at)) or \
                    step(lambda: QTest.mousePress(handle, LEFT, NONE, at)) or \
                    step(lambda: QTest.mouseRelease(handle, LEFT, NONE, at)):
                return


def drop(name: str, signal: str, way: str) -> str:
    """GONE, STAYS (something refers to the window still), or NEVER: the signal did not come."""
    keys = way == "keys"
    window, component = build(name, way == "alone")
    part, which = signals_of(component)[signal]
    window.resize(window.sizeHint().expandedTo(QSize(*SIZE.get(name, (420, 260)))))
    window.show()
    window.activateWindow()
    QTest.qWait(5)
    if name in START:
        START[name](component)
        if name in OPENED:
            settle(window)
    if keys and QApplication.focusWidget() in (None, window):
        component.setFocus(Qt.FocusReason.TabFocusReason)
    holder, came = [window], []

    def slot(*_args) -> None:
        came.append(1)
        if way == "asks":
            loop = QEventLoop()
            QTimer.singleShot(5, loop.quit)
            loop.exec()
        holder.clear()
    getattr(part, which).connect(slot)
    gone = weakref.ref(window)
    del window, component, part
    events = {"keys": typist, "space": spacer, "reader": reader}.get(
        way, functools.partial(user, before=BEFORE.get((name, signal))))
    events(lambda: holder[0] if holder else None, lambda: bool(came))
    if not came:
        return "NEVER"
    QTest.qWait(5)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return "GONE" if gone() is None else "STAYS"


def each(name: str, way: str, signals: list[str]) -> None:
    """All of them in this process. Between two, what a dropped window leaves behind goes: a button that is
    still down (the window went in the press), and a window that a reference cycle keeps."""
    rest = QWidget()
    rest.show()
    for signal in signals:
        print(signal, drop(name, signal, way), flush=True)
        QTest.mouseRelease(rest.windowHandle(), LEFT)
        gc.collect()
        QTest.qWait(1)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def main() -> int:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if sys.argv[1] == "list":
        print(json.dumps({name: sorted(signals_of(make())) for name, make in makers().items()}))
        return 0
    gc.disable()
    name, signal, *more = sys.argv[1:]
    done = []

    def work() -> None:
        if signal == "each":
            each(name, more[0], more[1:])
            done.append(0)
        else:
            word = drop(name, signal, more[0] if more else "")
            print(word)
            done.append(3 if word == "NEVER" else 0)
        app.quit()
    if "asks" in more[:1]:      # (in the loop of a program: without it, the loop of the slot is the outermost
        QTimer.singleShot(0, work)      # one, and Qt deletes in that what waits for the end of an event)
        app.exec()
    else:
        work()
    return done[0] if done else 4       # (4: ``work`` raised)


if __name__ == "__main__":
    status = main()
    sys.stdout.flush()
    sys.stderr.flush()
    import os
    os._exit(status)

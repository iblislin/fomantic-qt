# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Events that Qt sends to a widget while the widget is destroyed (#60).

A shown window that is destroyed still sends events: each widget in it gets a hide event, and the
focused one a focus-out event. The Python half of a widget can be gone by then, in two ways:

- **The garbage collector destroys it.** It empties the ``__dict__`` of each object of a reference
  cycle first and deletes the widgets then, so a handler finds none of its attributes.
- **Qt destroys it** (``deleteLater``, a parent that goes). The C++ object behind the wrapper is gone,
  and each call on it is a ``RuntimeError``.

There is nothing left to restyle in either case, so such an event is ignored. Every other exception
goes its normal way: ``while_alive`` looks only at an empty ``__dict__``, which no widget of this
library has while it lives.

The third case is not an exception but a crash. A window that only a reference cycle refers to can be
collected **inside** a handler of one of its children, and Qt then goes on with deleted objects. A
``Watch`` keeps the window for the time of its handler. The other handlers cannot do that at no
cost: an application must hold a reference to each window that it shows (docs/api.md).

**A signal (#79).** An application can drop its last reference to a window inside a signal of a
component in it. ``holds_window`` is for a handler that can send a signal, ``let_go_after_event`` for
an event filter that can (the slot can run an event loop first, #86). ``tests/test_drop_in_event.py`` finds one that has neither.

**Animations and timers.** Such a collection can also run at the first instruction of a Python slot
that the animation timer of Qt called, so before any line of that slot can keep the window. An
animation that is a child of its widget then dies inside its own tick, and Qt goes on with the deleted
object: a segmentation fault. Three functions prevent it, for each animation of the library:

- ``animation(owner)`` makes a ``frames.FrameAnimation`` that is no child of the widget. Its parent is
  ``stage(owner)``, an object of the application that Qt deletes with ``deleteLater`` when the widget
  is destroyed: at a later time, never inside a tick.
- ``guard(owner, function, sender=animation)`` is the slot to connect. It does nothing for a widget
  that is destroyed, keeps the window for the time of the call, and ignores a part that is destroyed
  (an editor). A ``QTimer`` can stay a child of its widget: Qt does not use it again after its
  signal. Its slot is ``guard(owner, function)``.

``LateAnimation``, the base of the tracks and of ``LateRun``, makes such an animation at its first use.

``tests/test_animation_teardown.py`` finds an animation or a timer that does not use them.
"""

from __future__ import annotations

import functools
import weakref

from PySide6.QtCore import (QAbstractAnimation, QCoreApplication, QEvent, QObject, QTimer,
                            QVariantAnimation)
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from fomantic_qt.frames import FrameAnimation


class Weak:
    """An attribute for a QObject that this object must not keep, for example the widget that owns it
    (#77). It gives None when that is gone. ``owner = Weak()`` in the class, then as each attribute."""

    def __set_name__(self, _cls, name: str) -> None:
        self._key = f"_weak_{name}"

    def __set__(self, obj, value) -> None:
        obj.__dict__[self._key] = weakref.ref(value)

    def __get__(self, obj, _cls=None):
        if obj is None:
            raise AttributeError(self._key)     # (a dataclass: a field without a default)
        of = obj.__dict__.get(self._key)
        return of and of()


def weakly(function):
    """A method of a QObject, or a ``partial`` of one, as a function that does not keep the object: it does
    nothing when that is gone. Any other function comes back as it is."""
    if isinstance(function, functools.partial):
        return functools.partial(weakly(function.func), *function.args, **function.keywords)
    me = getattr(function, "__self__", None)
    if not isinstance(me, QObject):
        return function
    of, method, name = weakref.ref(me), getattr(function, "__func__", None), function.__name__

    def call(*args):
        this = of()
        if this is not None:
            return getattr(this, name)(*args) if method is None else method(this, *args)
    return call


def alive(obj: QObject) -> bool:
    """Whether both halves of ``obj`` are there: its Python attributes and its C++ object."""
    return bool(obj.__dict__) and isValid(obj)


def while_alive(handler):
    """For an event handler or ``eventFilter`` that Qt can call while the collector destroys the
    widget: do nothing then (a filter answers False)."""
    ignored = False if handler.__name__ == "eventFilter" else None

    @functools.wraps(handler)
    def guarded(self, *args):
        return handler(self, *args) if self.__dict__ else ignored
    return guarded


def holds_window(handler):
    """For an event handler that emits a signal, itself or through Qt's own handler: a slot of the
    application can drop the last reference to the window (#79). The window lives until the handler is
    over, so the lines after the signal still have their widget; it goes then. Qt gives an event that the
    handler ignores to the parent of the widget, so the window lives until the event loop runs again."""
    @functools.wraps(handler)
    def holding(self, event):
        window = _top(self)
        try:
            return handler(self, event)
        finally:
            if not event.isAccepted():
                let_go_later(window)
    return holding


def _top(widget: QWidget) -> QWidget:
    """The window of ``widget``; for a window that has a parent (a popup), the window of that."""
    window = widget.window()
    while (parent := window.parentWidget()) is not None:
        window = parent.window()
    return window


def let_go_later(widget: QWidget) -> None:
    """Keep the window of ``widget`` until the event loop runs again, which can be the loop of a slot. So
    this is only for the time after the last signal: ``holds_window`` uses it when its handler is over."""
    window = _top(widget)
    QTimer.singleShot(0, guard(window, len, (window,)))


def let_go_after_event(widget: QWidget) -> None:
    """Keep the window of ``widget`` until Qt has handled the event that it sends now, also when a slot
    runs an event loop meanwhile (a dialog that asks a question): Qt does what ``deleteLater`` asks for
    only after the event in which it was called. A timer ends in the loop of the slot (#86).

    For a signal in an event filter: Qt gives the event to the filtered widget after the filter. And for a
    widget that a component takes out and hands back with ``setParent(None)`` (call it after that): Python
    owns the widget then, so without another reference it dies at once, also inside its own signal (#77).
    After ``deleteLater`` there is no need: the widget lives until the event loop deletes it.

    (In a script that does not run ``exec()``, a loop of the slot is the outermost one and ends this too.)"""
    hold = QObject(QCoreApplication.instance())     # (its parent keeps the Python half until Qt deletes it)
    hold.window = _top(widget)
    hold.deleteLater()


def stage(owner: QObject) -> QObject:
    """The parent of the animations of ``owner`` (see the module text). No child of it may refer to
    the owner with a strong reference: the application keeps the stage, so it would keep the owner."""
    made = owner.__dict__.get("_fqt_stage")
    if made is None:
        made = owner._fqt_stage = QObject(QCoreApplication.instance())
        owner.destroyed.connect(made.deleteLater)
    return made


def animation(owner: QObject) -> FrameAnimation:
    """A new animation for ``owner``, at the rate of its screen; connect only a ``guard`` to it."""
    return FrameAnimation(owner, stage(owner))


class _Nothing(QVariantAnimation):
    """What a track of a destroyed owner gets: it never runs."""

    def start(self, *_args) -> None:
        pass


class LateAnimation:
    """The base of a track: ``anim`` runs 0..1 and calls ``_step`` for each frame. It is made at its
    first use, so a widget that never moves has no animation (the four of each button were most of
    the time to delete it)."""

    _anim: QVariantAnimation | None = None
    done = None             # what to call when the animation ends: ``weakly(...)``, before the first use

    def _plan(self, owner: QObject, timing) -> None:
        self._planned = weakref.ref(owner), timing      # (weak: a track keeps no owner)

    @property
    def owner(self) -> QObject | None:
        return self._planned[0]()

    @property
    def anim(self) -> QVariantAnimation:
        if self._anim is None:
            self._anim = self._made()
        return self._anim

    def halt(self) -> None:
        """Stop the animation, if there is one."""
        if self._anim is not None:
            self._anim.stop()

    def drop(self) -> None:
        """Stop and delete the animation, if there is one: nobody uses this track again."""
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()

    def _made(self) -> QVariantAnimation:
        of, timing = self._planned
        owner = of()
        if owner is None or not alive(owner):
            return _Nothing()
        try:
            made = animation(owner)
            made.setStartValue(0.0)
            made.setEndValue(1.0)
            timing.apply(made)
            made.valueChanged.connect(guard(owner, self._step, sender=made))
            if self.done is not None:
                made.finished.connect(guard(owner, self.done, sender=made))
        except RuntimeError:                # (the collector can destroy the owner at any line)
            if isValid(owner):
                raise
        if isValid(owner):
            return made
        # The owner can be destroyed before its stage was connected to that: nothing deletes it then.
        home = owner.__dict__.get("_fqt_stage")
        if home is not None and isValid(home):
            home.deleteLater()
        return _Nothing()


class LateRun(LateAnimation):
    """The late animation of a widget that keeps its own values (a prompt, a fade): ``step`` gets 0..1
    for each frame. Both functions are methods of the owner."""

    def __init__(self, owner: QObject, timing, step, done):
        self._step, self.done = weakly(step), weakly(done)
        self._plan(owner, timing)


class _Receiver(QObject):
    """What an animation is connected to: a child of it, so it goes with it, and never in a tick.

    PySide keeps the connections to all plain functions of the process in one table, and reads the
    whole table for each sender that is deleted. The method of a ``QObject`` is not in that table."""

    def __init__(self, sender: QAbstractAnimation, call):
        super().__init__(sender)
        self._call = call

    def slot(self, *args) -> None:
        self._call(*args)


def guard(owner: QObject, function, *first, sender: QAbstractAnimation | None = None):
    """The slot that calls ``function(*first, *arguments of the signal)`` for ``owner`` as long as it
    is alive. A bound method is referred to weakly, as PySide does it for a direct connection, also the
    one in a ``partial``. A lambda is kept: one that refers to the owner keeps the owner for ever (#77).
    ``sender`` is the animation that it is connected to. A timer gives none: it is a child of its
    widget, so a receiver below it could be deleted while its own slot runs."""
    home, widget = owner.__dict__.get("_fqt_stage"), owner
    while not isinstance(widget, QWidget) and widget.parent() is not None:
        widget = widget.parent()                    # (a Transition or a State: that of its widget)
    window_of = QWidget.window if isinstance(widget, QWidget) else QObject.parent
    of = weakref.ref(widget)
    if isinstance(function, functools.partial):
        first, function = (*function.args, *first), function.func
    if hasattr(function, "__func__") and getattr(function, "__self__", None) is not None:
        me, function = weakref.ref(function.__self__), function.__func__
    else:
        me = None

    def slot(*args) -> None:
        held = of()
        if held is None or not held.__dict__:
            return _still(home)
        try:           # (no isValid() before the call: the collector can run between the two)
            window = window_of(held)        # noqa: F841 - (held until the end)
        except RuntimeError:
            return _still(home)
        try:
            if me is None:
                function(*first, *args)
            elif (this := me()) is not None:
                function(this, *first, *args)
        except RuntimeError as error:
            if "already deleted" not in str(error):
                raise
    return slot if sender is None else _Receiver(sender, slot).slot


def _still(home: QObject | None) -> None:
    """Stop the animations of a destroyed owner: Qt deletes them only in its event loop."""
    if home is not None and isValid(home):
        for child in home.children():
            if isinstance(child, QAbstractAnimation):
                child.stop()


class Watch(QObject):
    """An event filter that acts for ``owner``, its parent: ``act(owner, obj, event)`` gets the
    events of ``TYPES`` as long as the owner and its ``field`` (if it has one) are alive."""

    TYPES: frozenset = frozenset()
    owner = Weak()

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() not in self.TYPES:
            return False
        owner = self.owner
        if owner is None or not alive(owner):
            return False
        field = owner.__dict__.get("field")
        if field is not None and not isValid(field):
            return False
        window = owner.window()     # noqa: F841 - (held: see the module text)
        return bool(self.act(owner, obj, event))

    def act(self, owner, obj, event) -> bool | None:
        raise NotImplementedError


FOCUS = frozenset({QEvent.Type.FocusIn, QEvent.Type.FocusOut})

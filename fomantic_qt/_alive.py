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
"""

from __future__ import annotations

import functools

from PySide6.QtCore import QEvent, QObject
from shiboken6 import isValid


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


class Watch(QObject):
    """An event filter that acts for ``owner``, its parent: ``act(owner, obj, event)`` gets the
    events of ``TYPES`` as long as the owner and its ``field`` (if it has one) are alive."""

    TYPES: frozenset = frozenset()

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() not in self.TYPES:
            return False
        owner = self.__dict__.get("owner")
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

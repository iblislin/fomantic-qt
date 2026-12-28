# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The keys that reach the window of an open modal or flyout (#92).

In Fomantic both modules listen to ``keydown`` on the document, so it is of no importance which element
has the focus. In Qt a key goes to the widget with the focus, or to the window when no widget has it, for
example after a click on the title. So the overlay is an event filter of its window while it is open, and
takes there what the window would get: a key press, a key release, and the question before a shortcut
(``ShortcutOverride``: who accepts it gets a key press in place of the shortcut).

The newest filter of a widget is the first that Qt calls: of two open modals the front one has the keys."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from fomantic_qt._alive import let_go_after_event

KEYS = frozenset({QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride})
_NO_TAB = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier


def listen(overlay: QWidget) -> None:
    """``overlay`` opens: its ``eventFilter`` gets the events of its window, before older filters."""
    window = overlay.window()
    if window is not overlay:       # (a window gets its keys itself)
        window.installEventFilter(overlay)


def stop_listening(overlay: QWidget) -> None:
    """``overlay`` is closed. (It stays the filter of its parent, if that is one.)"""
    window = overlay.window()
    if window is not overlay and window is not overlay.parentWidget():
        window.removeEventFilter(overlay)


def _has_shortcut(overlay: QWidget, event) -> bool:
    """Whether something in ``overlay`` has a shortcut with this key: Qt then finds it."""
    keys = [k for s in overlay.findChildren(QShortcut) for k in s.keys()]
    keys += [b.shortcut() for b in overlay.findChildren(QAbstractButton)]
    keys += [k for w in overlay.findChildren(QWidget) for a in w.actions() for k in a.shortcuts()]
    # (Shift and the keypad are left out: `?` is a key with Shift on many keyboards.)
    loose = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.KeypadModifier
    pressed = event.key(), event.modifiers() & ~loose
    return any((k[i].key(), k[i].keyboardModifiers() & ~loose) == pressed
               for k in keys for i in range(k.count()))


def window_key(overlay: QWidget, event, page: QWidget, shown: bool, tab) -> bool:
    """What the window of ``overlay`` gets, as an answer of its event filter. ``page`` is what the overlay
    covers, ``shown`` whether its animation is over, and ``tab(next)`` moves the focus into it."""
    focus = QApplication.focusWidget()
    key, kind = event.key(), event.type()
    if focus is not None and focus is not page and not page.isAncestorOf(focus) \
            and not (key == Qt.Key.Key_Escape and shown):
        return False                # the focus is beside the page: the keyboard is not the overlay's
    if kind == QEvent.Type.ShortcutOverride:
        if _has_shortcut(overlay, event):
            return False
        event.accept()
        return True
    if kind == QEvent.Type.KeyRelease or focus is not None and (focus is overlay or overlay.isAncestorOf(focus)):
        return True                 # (a press from inside comes from the overlay, which had it)
    let_go_after_event(overlay)
    if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and not event.modifiers() & _NO_TAB:
        if shown:
            tab(key == Qt.Key.Key_Tab and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
    else:
        overlay.keyPressEvent(event)
    return True

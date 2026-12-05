# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Deliberate breakage of the Qt side, for mutation-testing each tier.

Each mutation edits the live library objects (token table, transition table,
widget class) before any widget is built, so the change reaches the rendered
widget and the declared tables exactly as a real bug in the library would.
"""

from __future__ import annotations

from typing import Callable


def _token(name: str, value: str) -> Callable[[], str]:
    def apply() -> str:
        from fomantic_qt import tokens
        old = tokens.TOKENS[name]
        tokens.TOKENS[name] = value
        return f"TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _transition(prop: str, key: str, value: str) -> Callable[[], str]:
    def apply() -> str:
        from fomantic_qt import button
        entry = next(t for t in button.TRANSITIONS if t["property"] == prop)
        old = entry[key]
        entry[key] = value
        return f"TRANSITIONS[{prop}][{key}]: {old} -> {value}"
    return apply


def _no_enter() -> str:
    from PySide6.QtWidgets import QAbstractButton

    from fomantic_qt import button
    button.Button.keyPressEvent = QAbstractButton.keyPressEvent
    return "Button.keyPressEvent: Enter/Return no longer activates (Qt default)"


MUTATIONS: dict[str, tuple[int, Callable[[], str]]] = {
    # name: (tier it is meant to break, apply)
    "token-colour": (1, _token("primaryColor", "#2185d1")),
    "padding": (2, _token("horizontalPadding", "24px")),
    "padding-1px": (2, _token("horizontalPadding", "22px")),  # tolerance probe
    "duration": (3, _transition("background-color", "duration", "150ms")),
    "easing": (3, _transition("background-color", "easing", "linear")),
    "behaviour": (4, _no_enter),
}


def apply(name: str | None) -> str | None:
    if not name:
        return None
    if name not in MUTATIONS:
        raise SystemExit(f"unknown mutation {name!r}; choose from {sorted(MUTATIONS)}")
    return MUTATIONS[name][1]()

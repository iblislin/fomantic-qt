# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and behaviour (MIT);
# see NOTICE.
"""Fomantic's `state` behaviour (state.js) on buttons, and the toggle button.

State is a jQuery module that makes an element stateful: a click toggles its
`active` class, and the element's text can follow its state. :class:`State`
ports that module for a :class:`fomantic_qt.button.Button` (the button widget
is not changed): the same rules, in the same order, including the ones that
look like accidents but are what the browser does (see the notes on
``reset_text`` and on the ``changed`` signal).

Port of state.js, setting by setting:

====================  =======================================================
``text``              ``disabled hover active inactive activate deactivate
                      flash`` as in ``$.fn.state.settings.text``; each is
                      ``False`` (unset) or a string. ``disabled`` is kept for
                      parity but is unreachable, as in state.js: the text
                      handlers do nothing on a disabled element.
``activate_test``     ``activateTest`` / ``deactivateTest``: a callable
``deactivate_test``   returning False vetoes the change.
``sync``              ``sync``: a toggle also activates / deactivates every
                      other member of the group built by :func:`sync`.
``flash_duration``    ``flashDuration`` (1000 ms).
``stored_text``       jQuery's ``.data("stored-text")`` before the module has
                      set a text: the element's ``data-stored-text`` attribute.
signals               ``activated`` / ``deactivated`` / ``changed`` are
                      ``onActivate`` / ``onDeactivate`` / ``onChange``.
====================  =======================================================

Not ported, listed in coverage.yaml: the `loading`, `error`, `success` and
`warning` classes (the Qt button has no looks for them), ``selector.text`` (a
button has a single text), ``context``, and the ``$.fn.api`` integration.
``$module.html()`` is plain text here: the button's text is a string.

``.ui.toggle.button`` (button.css "Toggle"; `StateButton` with ``toggle=True``)
is the one button variant whose `active` look is not the plain selected
look: green, and a darker green while hovered.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QTimer, Signal

from fomantic_qt._alive import guard, let_go_after_event, while_alive
from fomantic_qt._renamed import renamed
from fomantic_qt import tokens as _tokens
from fomantic_qt.button import Button, Style, colour

# LESS variables of button.variables that only the toggle button reads,
# resolved in the button's scope (@toggleColor is the button scope's @white
# through @invertedTextColor, @toggleBackgroundColor the @positiveColor).
TOKENS: dict[str, str] = {
    "toggleColor": "#ffffff",
    "toggleBackgroundColor": "#21ba45",
    "toggleHoverColor": "#ffffff",
    "toggleHoverBackgroundColor": "#16ab39",
}

# Button tokens the state looks read (through the button's own tables).
BUTTON_TOKENS = ("emSize", "defaultDuration", "defaultEasing", "disabledOpacity",
                 "backgroundColor", "textColor", "hoverBackgroundColor", "hoverColor",
                 "focusBackgroundColor", "focusColor", "downBackgroundColor", "downColor",
                 "activeBackgroundColor", "activeColor")


def all_tokens() -> dict[str, str]:
    """Every token the state looks depend on: the button's, then the toggle's own."""
    return {**{k: _tokens.TOKENS[k] for k in BUTTON_TOKENS}, **TOKENS}


# The text settings of $.fn.state.settings, every one unset.
TEXT_KEYS = ("disabled", "flash", "hover", "active", "inactive", "activate", "deactivate")
FLASH_DURATION_MS = 1000
# The states state.js knows: each is a class it adds / removes. Only `active` and
# `disabled` have a look in the Qt button (the others are pending, see coverage.yaml).
KNOWN_STATES = ("active", "disabled", "error", "loading", "success", "warning")


class State(QObject):
    """state.js on one button. Created with the button as its parent."""

    activated = Signal()      # onActivate
    deactivated = Signal()    # onDeactivate
    changed = Signal()        # onChange: after EVERY toggle, even a vetoed one
    textChanged = Signal(str)  # the button's text was replaced (a layout-less parent resizes)

    def __init__(self, button: Button, text: dict | None = None, *,
                 activate_test=None, deactivate_test=None, sync: bool = False,
                 flash_duration: int = FLASH_DURATION_MS, stored_text: str | None = None):
        super().__init__(button)
        unknown = sorted(set(text or {}) - set(TEXT_KEYS))
        if unknown:
            raise ValueError(f"unknown text settings {unknown}; known: {list(TEXT_KEYS)}")
        self.button = button
        self.text = {k: False for k in TEXT_KEYS}
        self.text.update(text or {})
        self.activate_test = activate_test or (lambda: True)
        self.deactivate_test = deactivate_test or (lambda: True)
        self.sync = sync
        self.flash_duration = flash_duration
        self._group: list[State] = [self]
        # jQuery's data("stored-text"): the element's data-stored-text attribute at first
        self._stored_text: str | None = stored_text
        self._allowed = {"active": True, "disabled": True}
        button.state_module = self
        button.clicked.connect(guard(self, self._on_clicked))      # (it sends up to three signals)
        button.installEventFilter(self)

    # -- events (initialize(): mouseenter / mouseleave / click) ---------------
    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.button:
            if event.type() == QEvent.Type.Enter:
                let_go_after_event(obj)
                self.change_text()
            elif event.type() == QEvent.Type.Leave:
                let_go_after_event(obj)
                self.reset_text()
        return False

    def _on_clicked(self, *_checked) -> None:
        self.toggle_state()

    # -- is / allows -----------------------------------------------------------
    def is_active(self) -> bool:
        return self.button.active

    def is_inactive(self) -> bool:
        return not self.button.active

    def is_enabled(self) -> bool:
        return self.button.isEnabled()

    def is_disabled(self) -> bool:
        return not self.button.isEnabled()

    def is_text_enabled(self) -> bool:
        """``:not(.loading, .disabled)``; there is no loading look, so: enabled."""
        return self.button.isEnabled()

    def allow(self, state: str) -> None:
        self._allowed[self._known(state)] = True

    def disallow(self, state: str) -> None:
        self._allowed[self._known(state)] = False

    def allows(self, state: str) -> bool:
        return self._allowed.get(self._known(state), True)

    @staticmethod
    def _known(state: str) -> str:
        if state not in KNOWN_STATES:
            raise ValueError(f"unknown state {state!r}; known: {list(KNOWN_STATES)}")
        return state

    # -- enable / disable / setState ---------------------------------------------
    def enable(self) -> None:
        self.button.setEnabled(True)

    def disable(self) -> None:
        self.button.setEnabled(False)

    def set_state(self, state: str) -> None:
        """Add the state's class if the state is allowed (`setState`)."""
        self._implemented(state)
        if self.allows(state):
            if state == "active":
                self.button.set_active(True)
            else:
                self.disable()

    def remove_state(self, state: str) -> None:
        self._implemented(state)
        if self.allows(state):
            if state == "active":
                self.button.set_active(False)
            else:
                self.enable()

    def _implemented(self, state: str) -> None:
        self._known(state)
        if state not in ("active", "disabled"):
            raise NotImplementedError(f"the {state!r} state has no look in the Qt button yet")

    # -- toggling ----------------------------------------------------------------
    def toggle_state(self) -> None:
        """What a click does (`toggle.state`): only when active is allowed and the
        element is enabled. (state.js also defers to a pending `$.fn.api` request.)"""
        if self.allows("active") and self.is_enabled():
            self.change_state()

    def change_state(self) -> None:
        if self.is_inactive():
            self.activate()
        else:
            self.deactivate()
        if self.sync:
            self._sync()
        # onChange runs whether or not a test vetoed the change.
        self.changed.emit()

    def activate(self) -> None:
        if self.activate_test():
            self.button.set_active(True)
            self.update_text(self.text["active"])
            self.activated.emit()

    def deactivate(self) -> None:
        if self.deactivate_test():
            self.button.set_active(False)
            self.update_text(self.text["inactive"])
            self.deactivated.emit()

    def _sync(self) -> None:
        for other in self._group:
            if other is self:
                continue
            if self.is_active():
                other.activate()
            else:
                other.deactivate()

    # -- text ---------------------------------------------------------------------
    def get_text(self) -> str:
        return self.button.text()

    def update_text(self, text) -> None:
        """Set the text if it is a non-empty string different from the current one."""
        if text and text != self.get_text():
            self._stored_text = text
            self.button.setText(text)
            self.button.updateGeometry()
            self.button.update()
            self.textChanged.emit(text)

    def change_text(self) -> None:
        """mouseenter: the hover text, or the text of the change a click would make."""
        if not self.is_text_enabled():
            return
        t = self.text
        if self.is_disabled():
            self.update_text(t["disabled"])
        elif self.is_active():
            if t["hover"]:
                self.update_text(t["hover"])
            elif t["deactivate"]:
                self.update_text(t["deactivate"])
        else:
            if t["hover"]:
                self.update_text(t["hover"])
            elif t["activate"]:
                self.update_text(t["activate"])

    def reset_text(self) -> None:
        """mouseleave: back to the state's text.

        As in state.js, the text to restore falls back to the LAST text this module set
        (``stored``) when the setting is unset, and an active element with neither falls
        through to the INACTIVE text, which is why a button that has only a `hover` text
        keeps showing it after the pointer leaves.
        """
        active_text = self.text["active"] or self._stored_text
        inactive_text = self.text["inactive"] or self._stored_text
        if self.is_text_enabled():
            if self.is_active() and active_text:
                self.update_text(active_text)
            elif inactive_text:
                self.update_text(inactive_text)

    def flash_text(self, text: str | None = None, duration: int | None = None,
                   callback=None) -> None:
        """Show ``text`` (default ``text['flash']``) for ``duration`` ms, then put the
        previous text back."""
        previous = self.get_text()
        text = text or self.text["flash"]
        duration = duration or self.flash_duration
        self.update_text(text)

        def restore() -> None:
            self.update_text(previous)
            if callback is not None:
                callback()
        QTimer.singleShot(duration, self, guard(self, restore))


def sync(*states: State) -> None:
    """Make ``states`` one sync group (state.js ``sync: true`` on one jQuery set)."""
    for s in states:
        s.sync = True
        s._group = list(states)


@renamed("toggle", "toggle_look")
class StateButton(Button):
    """A default `.ui.button` for :class:`State`; ``toggle`` makes it `.ui.toggle.button`. The attribute
    ``toggle_look`` says so."""

    def __init__(self, text: str = "", toggle: bool = False, parent=None):
        super().__init__(text, "default", parent)
        self.toggle_look = toggle

    def style_now(self) -> Style:
        s = super().style_now()
        if not (self.toggle_look and self.active):
            return s
        # `.ui.button.toggle.active` beats `.ui.active.button`, :hover, :focus and
        # :active on the same selector count; only its own :hover is more specific.
        # A press is a hover when it is a real pointer's (`_hovered`).
        hovered = self._hovered
        toggle = Style(colour(TOKENS["toggleHoverBackgroundColor" if hovered
                                     else "toggleBackgroundColor"]),
                       colour(TOKENS["toggleHoverColor" if hovered else "toggleColor"]),
                       font_weight=s.font_weight)
        if not self.isEnabled():
            toggle.opacity = float(_tokens.TOKENS["disabledOpacity"])
        return toggle


__all__ = ["State", "StateButton", "TOKENS", "all_tokens", "sync"]

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for Fomantic's `state` behaviour on buttons (state.js).

Markup is this module's own: the pinned package's button example page has no
`toggle` button, and state.js is a behaviour, not markup. The elements are
`<button class="ui button">` and `<button class="ui toggle button">`; the
reference behaviour is Fomantic's own state module (``scripts=("state",)``),
initialised per specimen with the settings in ``SPECIMENS`` (the same table
builds the Qt side, so the two cannot drift).

The component is an addition alongside `button` (which it does not change): the
looks it adds are the button's `active` class, reached by a click, and the
toggle button's green `active` look; the behaviour is the module's.

Tier 2 states are ``[on-]<interaction>`` where ``on`` means the module has
activated the button (class and text) and interaction is default, hover, focus
or active (pressed); a bare ``on`` is that with no interaction. The browser
forces the pseudo-classes as button's states do and enters ``on`` by a real
click on the element, so the module's own click handler is what is rendered.
"""

from __future__ import annotations

import json

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               Specimen, TokenSpec, TransitionSample)

MARKUP = """
<button class="ui button">Follow</button>
<button class="ui toggle button">Off</button>
"""

INTERACTIONS = ("default", "hover", "focus", "active")
STATES = (*INTERACTIONS, "on", "on-hover", "on-focus", "on-active")

# id -> how the specimen is built: markup variant, its initial text, the module's `text`
# settings, whether it starts disabled, the states tier 2 captures, a module hook
# ("guard" = activateTest false, "sticky" = deactivateTest false) and its sync group.
SPECIMENS: dict[str, dict] = {
    "st-button": dict(kind="button", text="Follow",
                      settings={"inactive": "Follow", "active": "Following"}, states=STATES),
    "st-toggle": dict(kind="toggle", text="Off",
                      settings={"inactive": "Off", "active": "On"}, states=STATES),
    # Hover and activate / deactivate texts: pointer behaviour, so tier 4 only (the browser
    # forces :hover without a mouseenter, so a tier 2 hover would not run the module).
    "st-hover": dict(kind="button", text="Follow",
                     settings={"hover": "Hover", "inactive": "Follow", "active": "Following"},
                     states=()),
    "st-activate": dict(kind="button", text="Follow",
                        settings={"activate": "Follow?", "deactivate": "Unfollow?",
                                  "inactive": "Follow", "active": "Following"}, states=()),
    "st-disabled": dict(kind="button", text="Locked", disabled=True,
                        settings={"hover": "Hover", "inactive": "Locked", "active": "Unlocked"},
                        states=("disabled",)),
    "st-a": dict(kind="button", text="Off", settings={"inactive": "Off", "active": "On"},
                 group="pair", states=()),
    "st-b": dict(kind="toggle", text="Off", settings={"inactive": "Off", "active": "On"},
                 group="pair", states=()),
    "st-guard": dict(kind="button", text="Guarded", settings={"active": "Never"},
                     hook="guard", states=()),
    "st-sticky": dict(kind="button", text="Sticky",
                      settings={"active": "Stuck", "inactive": "Sticky"},
                      hook="sticky", states=()),
    "st-plain": dict(kind="button", text="Save", settings={}, states=()),
    # A `hover` text with no `inactive` / `active` one: mouseleave restores the LAST text the
    # module set, which is the hover text (state.js's quirk, ported as it is).
    "st-hoveronly": dict(kind="button", text="Follow", settings={"hover": "Hover"}, states=()),
    # data-stored-text is jQuery's `.data("stored-text")` initial value: what mouseleave
    # restores while the module has not set a text itself.
    "st-stored": dict(kind="button", text="Follow", settings={},
                      stored="Remembered", states=()),
}
# Every module counts its onChange calls in data-changes (the Qt side counts `changed`).
HOOKS_JS = {"guard": "activateTest: function () { return false; },",
            "sticky": "deactivateTest: function () { return false; },"}
COUNT_JS = ("onChange: function () { "
            "this.dataset.changes = String(Number(this.dataset.changes || 0) + 1); }")


def _init_js() -> str:
    lines = []
    groups: dict[str, list[str]] = {}
    for sid, cfg in SPECIMENS.items():
        if "group" in cfg:
            groups.setdefault(cfg["group"], []).append(sid)
            continue
        lines.append(f"$('#{sid}').state({{ {HOOKS_JS.get(cfg.get('hook'), '')} "
                     f"text: {json.dumps(cfg['settings'])}, {COUNT_JS} }});")
    for ids in groups.values():  # one jQuery set: `sync` acts on its other members
        cfg = SPECIMENS[ids[0]]
        lines.append(f"$('{', '.join('#' + i for i in ids)}').state({{ sync: true, "
                     f"text: {json.dumps(cfg['settings'])}, {COUNT_JS} }});")
    return "\n".join(lines)


TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("textColor", "colour"),
    TokenSpec("hoverBackgroundColor", "colour"),
    TokenSpec("hoverColor", "colour"),
    TokenSpec("focusBackgroundColor", "colour"),
    TokenSpec("focusColor", "colour"),
    TokenSpec("downBackgroundColor", "colour"),
    TokenSpec("downColor", "colour"),
    TokenSpec("activeBackgroundColor", "colour"),
    TokenSpec("activeColor", "colour"),
    TokenSpec("toggleColor", "colour"),
    TokenSpec("toggleBackgroundColor", "colour"),
    TokenSpec("toggleHoverColor", "colour"),
    TokenSpec("toggleHoverBackgroundColor", "colour"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import state
        old = state.TOKENS[name]
        state.TOKENS[name] = value
        return f"state.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _toggle_hover_lost() -> str:
    """A hovered active toggle keeps its resting green."""
    from fomantic_qt import state
    original = state.StateButton.style_now

    def style_now(self):
        hovered, self._hovered = self._hovered, False
        try:
            return original(self)
        finally:
            self._hovered = hovered
    state.StateButton.style_now = style_now
    return "StateButton.style_now: a hovered active toggle is painted un-hovered"


def _toggle_focus_wins() -> str:
    """A focused active toggle takes the button's focus look (a cascade bug no token shows)."""
    from fomantic_qt import state
    from fomantic_qt.button import Button
    original = state.StateButton.style_now

    def style_now(self):
        if self.toggle_look and self.active and self.state() == "focus":
            return Button.style_now(self)
        return original(self)
    state.StateButton.style_now = style_now
    return "StateButton.style_now: a focused active toggle loses its toggle colours"


def _plain_active_look_lost() -> str:
    """A plain (not toggle) active button is painted like an inactive one."""
    from fomantic_qt import state
    from fomantic_qt.button import resolve_style
    original = state.StateButton.style_now

    def style_now(self):
        if self.active and not self.toggle_look:
            return resolve_style(self.variant, self.state(), False)
        return original(self)
    state.StateButton.style_now = style_now
    return "StateButton.style_now: a plain active button loses `.ui.active.button`'s look"


def _text_not_swapped() -> str:
    """activate() marks the button active but leaves its text alone."""
    from fomantic_qt import state

    def activate(self):
        if self.activate_test():
            self.button.set_active(True)
            self.activated.emit()
    state.State.activate = activate
    return "State.activate: the active look is set, the text is not swapped"


def _transition(prop: str, key: str, value: str):
    def apply() -> str:
        from fomantic_qt import button
        entry = next(t for t in button.TRANSITIONS if t["property"] == prop)
        old = entry[key]
        entry[key] = value
        return f"button.TRANSITIONS[{prop}][{key}]: {old} -> {value}"
    return apply


def _patch(name: str, replacement, what: str):
    def apply() -> str:
        from fomantic_qt import state
        setattr(state.State, name, replacement)
        return f"State.{name}: {what}"
    return apply


def _flash_never_restores(self, text=None, duration=None, callback=None):
    self.update_text(text or self.text["flash"])


def _activate_ignores_test(self):
    self.button.set_active(True)
    self.update_text(self.text["active"])
    self.activated.emit()


def _change_only_when_changed(self):
    before = self.is_active()
    if self.is_inactive():
        self.activate()
    else:
        self.deactivate()
    if self.sync:
        self._sync()
    if self.is_active() != before:
        self.changed.emit()


MUTATIONS = (
    Mutation("token-toggle", 1, _token("toggleBackgroundColor", "#21ba46"),
             "off-by-one toggle background in the token table"),
    Mutation("toggle-hover", 2, _toggle_hover_lost,
             "a cascade bug no token reveals: the hovered toggle keeps its resting green"),
    Mutation("toggle-focus", 2, _toggle_focus_wins,
             "a cascade bug no token reveals: focus beats the toggle look"),
    Mutation("plain-active-look", 2, _plain_active_look_lost,
             "the selected look of a plain active button is lost (the module's class is set)"),
    Mutation("text-not-swapped", 2, _text_not_swapped,
             "the module sets the active look but leaves the text: the box width differs"),
    Mutation("duration", 3, _transition("background-color", "duration", "150ms")),
    Mutation("easing", 3, _transition("background-color", "easing", "linear")),
    Mutation("hover-text", 4, _patch("change_text", lambda self: None,
                                     "mouseenter no longer changes the text")),
    Mutation("reset-text", 4, _patch("reset_text", lambda self: None,
                                     "mouseleave no longer restores the text")),
    Mutation("sync", 4, _patch("_sync", lambda self: None, "a toggle no longer syncs the group")),
    Mutation("veto", 4, _patch("activate", _activate_ignores_test,
                               "activateTest no longer vetoes")),
    Mutation("on-change", 4, _patch("change_state", _change_only_when_changed,
                                    "onChange only when the state actually changed")),
    Mutation("flash", 4, _patch("flash_text", _flash_never_restores,
                                "the flashed text is never put back")),
)


class StateComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for sid, cfg in SPECIMENS.items():
            el = found[cfg["kind"]]
            disabled = cfg.get("disabled", False)
            base = self.wanted[cfg["kind"]].split()
            classes = base[:-1] + (["disabled"] if disabled else []) + base[-1:]
            out.append(Specimen(id=sid, variant=cfg["kind"], tag=el.tag,
                                classes=" ".join(classes), inner_html=cfg["text"],
                                text=cfg["text"], states=cfg["states"], disabled=disabled,
                                attrs=({"data-stored-text": cfg["stored"]}
                                       if "stored" in cfg else {})))
        return out

    def browser_state(self, state: str) -> BrowserState:
        on, interaction = split_state(state)
        force = (((None, (interaction,)),) if interaction not in ("default", "disabled")
                 else ())
        # A real click, so the module's own handler runs; idempotent, because a transition
        # capture leaves a state it never entered.
        enter = "if (!el.classList.contains('active')) el.click();" if on else ""
        leave = "if (el.classList.contains('active')) el.click();" if on else ""
        return BrowserState(force=force, enter_js=enter, leave_js=leave)

    def probe_points(self, img, style):
        """Padding-area background and two edge midpoints; never the text."""
        from harness.values import parse_px
        w, h = img.size
        return {"background": (max(int(parse_px(style["paddingLeft"]) // 2), 2), h // 2),
                "edge-top": (w // 2, 0), "edge-left": (0, h // 2)}

    def qt_tokens(self):
        from fomantic_qt.state import all_tokens
        return all_tokens()

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.state import State, StateButton, sync
        cfg = SPECIMENS[specimen.id]
        b = StateButton(specimen.text, toggle=cfg["kind"] == "toggle", parent=parent)
        kwargs = {}
        if cfg.get("hook") == "guard":
            kwargs["activate_test"] = lambda: False
        elif cfg.get("hook") == "sticky":
            kwargs["deactivate_test"] = lambda: False
        s = State(b, dict(cfg["settings"]), stored_text=cfg.get("stored"), **kwargs)
        b.changes = 0
        s.changed.connect(lambda: setattr(b, "changes", b.changes + 1))
        # A layout would resize the button to its new text; this page has none.
        s.textChanged.connect(lambda _t: b.resize(b.sizeHint()))
        if "group" in cfg:
            members = parent.__dict__.setdefault("_fqt_sync", {}).setdefault(cfg["group"], [])
            members.append(s)
            sync(*members)
        b.setEnabled(not specimen.disabled)
        b.resize(b.sizeHint())
        return b

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        on, interaction = split_state(state)
        if on and not widget.active:
            widget.click()
        if interaction == "hover":
            qt_driver.enter(widget)
        elif interaction == "focus":
            qt_driver.focus(widget)
        elif interaction == "active":
            qt_driver.press(widget)

    def qt_state(self, widget):
        s = widget.state()
        if not widget.active or s == "disabled":
            return s
        return "on" if s == "default" else f"on-{s}"

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt.button import _px
        s = widget.style_now()
        top, right, bottom, left = s.padding
        f = widget._text_font()

        def css(c: QColor) -> str:
            return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"

        return {"style": {
            "backgroundColor": css(s.background), "color": css(s.color),
            "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
            "borderTopLeftRadius": f"{_px('borderRadius'):g}px",
            "paddingTop": f"{top:g}px", "paddingRight": f"{right:g}px",
            "paddingBottom": f"{bottom:g}px", "paddingLeft": f"{left:g}px",
            "fontSize": f"{f.pixelSize()}px", "fontWeight": str(int(f.weight())),
            "fontFamily": f.family(), "opacity": f"{s.opacity:g}",
        }}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.button import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        by_prop = {t.prop: t.value for t in widget.tracks()}
        return {"color": by_prop["color"].name(QColor.NameFormat.HexArgb),
                "background": by_prop["background-color"].name(QColor.NameFormat.HexArgb)}

    def qt_activated(self, widget):
        return widget.clicked

    # -- tier 4 -------------------------------------------------------------
    def qt_act(self, widget, name):
        s = widget.state_module
        {"activate": s.activate, "deactivate": s.deactivate, "toggle": s.toggle_state,
         "enable": s.enable, "disable": s.disable,
         "flash": lambda: s.flash_text("Saved!")}[name]()

    def qt_active(self, widget):
        return widget.active

    def qt_text(self, widget):
        return widget.text()

    def qt_changes(self, widget):
        return widget.changes

    def qt_disabled(self, widget):
        return not widget.isEnabled()


def split_state(state: str) -> tuple[bool, str]:
    """'on-hover' -> (True, 'hover'); 'on' -> (True, 'default'); 'hover' -> (False, 'hover')."""
    if state == "on":
        return True, "default"
    if state.startswith("on-"):
        return True, state[3:]
    return False, state


def _api(call: str) -> str:
    return f"window.jQuery(el).state({call});"


COMPONENT = StateComponent(
    name="state",
    fomantic_type="element",
    fomantic_name="button",   # state.js has no LESS: its looks are the button's
    markup=MARKUP,
    wanted={"button": "ui button", "toggle": "ui toggle button"},
    css=("reset", "site", "button"),
    scripts=("state",),
    init_js=_init_js(),
    viewport=(300, 560),
    cell_px=44,
    token_specs=TOKEN_SPECS,
    transitions=(TransitionSample("st-button", "on"), TransitionSample("st-toggle", "on"),
                 TransitionSample("st-toggle", "on-hover")),
    timing_specimen="st-button",
    frame_values=(FrameValue("color", None, "color", "alpha"),
                  FrameValue("background", None, "backgroundColor", "colour")),
    observables=(
        Observable("active", js="el.classList.contains('active')", qt="qt_active"),
        Observable("text", js="el.textContent", qt="qt_text"),
        Observable("changes", js="Number(el.dataset.changes || 0)", qt="qt_changes"),
        Observable("disabled", js="el.classList.contains('disabled')", qt="qt_disabled"),
    ),
    actions={"activate": _api("'activate'"), "deactivate": _api("'deactivate'"),
             "toggle": _api("'toggle state'"), "enable": _api("'enable'"),
             "disable": _api("'disable'"), "flash": _api("'flash text', 'Saved!'")},
    mutations=MUTATIONS,
)

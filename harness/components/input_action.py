# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.action.input`: an <input> with a button joined to its right side or
(`left action`) its left one.

It reuses the `input` component's tokens, parts and measurement (input.css) and adds the button
(button.css, with input.css's `.ui.action.input > .button` rules). The page has the two
stylesheets of the button too (loader.css has its spinner's keyframes), so these specimens are a
component of their own and the page of `input` stays as it was.
"""

from __future__ import annotations

from harness.component import FrameValue, Mutation, Observable, Part, Specimen, TransitionSample
from harness.components import input as _input
from harness.components._ink import probe_flags, run_probes, scaled_run_probes

FIELD = _input.PLACEHOLDER_ATTR
ICON = '<i class="search icon"></i>'
HTTP = '<div class="ui label">http://</div>'


def _button(classes: str = "", inner: str = "Add") -> str:
    return f'<button class="{" ".join(("ui", *classes.split(), "button"))}">{inner}</button>'


# variant: (classes, inner HTML, the Input's arguments, the Button's arguments)
VARIANTS = {
    "right": ("ui action input", FIELD + _button(), {}, {"text": "Add"}),
    "left": ("ui left action input", _button() + FIELD, {"action_side": "left"}, {"text": "Add"}),
    "error": ("ui action error input", FIELD + _button(), {"error": True}, {"text": "Add"}),
    "left-error": ("ui left action error input", _button() + FIELD,
                   {"action_side": "left", "error": True}, {"text": "Add"}),
    "disabled": ("ui disabled action input", FIELD + _button(), {"disabled": True},
                 {"text": "Add"}),
    "primary": ("ui action input", FIELD + _button("primary"), {},
                {"text": "Add", "variant": "primary"}),
    "red-left": ("ui left action input", _button("red") + FIELD, {"action_side": "left"},
                 {"text": "Add", "variant": "red"}),
    "basic": ("ui action input", FIELD + _button("basic"), {}, {"text": "Add", "variant": "basic"}),
    "basic-error": ("ui action error input", FIELD + _button("basic"), {"error": True},
                    {"text": "Add", "variant": "basic"}),
    "icon-button": ("ui action input", FIELD + _button("icon", ICON), {}, {"icon": "search"}),
    "labeled-icon": ("ui action input", FIELD + _button("primary labeled icon", ICON + "Add"), {},
                     {"text": "Add", "variant": "primary", "icon": "search", "labeled": True}),
    "right-labeled-icon": ("ui action input",
                           FIELD + _button("right labeled icon", ICON + "Add"), {},
                           {"text": "Add", "icon": "search", "labeled": True,
                            "icon_side": "right"}),
    "loading": ("ui action input", FIELD + _button("loading"), {}, {"text": "Add"}),
    "left-icon": ("ui left icon action input", FIELD + ICON + _button(),
                  {"icon": "search", "icon_side": "left"}, {"text": "Add"}),
    "left-icon-right": ("ui icon left action input", _button() + FIELD + ICON,
                        {"icon": "search", "action_side": "left"}, {"text": "Add"}),
    "labeled": ("ui labeled action input", HTTP + FIELD + _button(), {"label": "http://"},
                {"text": "Add"}),
    "fluid": ("ui fluid action input", FIELD + _button(), {"fluid": True}, {"text": "Add"}),
    "cjk": ("ui action input", FIELD + _button("", "新增"), {}, {"text": "新增"}),
}
BOTH = ("default", "focus")
STATES = {v: BOTH for v in VARIANTS}
STATES.update({"right": ("default", "focus", "action-hover", "action-focus"),
               "disabled": ("disabled",), "loading": ("default",), "cjk": ("default",)})
MARKUP = "\n".join(f'<div class="{cls}">{inner}</div>' for cls, inner, _, _ in VARIANTS.values())
VIEWPORT_W = 460
# Chromium's <input size=20>, the same with an icon (37.4 px of padding, not 14), the `http://` label
FIELD_W, ICON_FIELD_W, LABEL_W = 201, 224, 64
INK_SCALE = 4
INK = ("right", "left", "error", "basic", "fluid")      # whose button text is probed at 4x

BUTTON_PROPS = (_input.PADDING + _input.RADII + tuple(f"border{s}Width" for s in _input.SIDES)
                + ("fontSize", "fontWeight"))


def _joint_lost() -> str:
    """The button keeps the round corners of a free button."""
    from fomantic_qt.button import Button
    Button.set_corners = lambda self, corners: None
    return "Button.set_corners: an attached button stays round where it touches the input"


def _button_not_stretched() -> str:
    from fomantic_qt.input import Input
    original = Input._place_actions

    def place(self):
        original(self)
        for b in self.actions():
            b.resize(b.width(), b.sizeHint().height())
    Input._place_actions = place
    return "Input._place_actions: the button keeps its own height"


def _text_not_lowered() -> str:
    from fomantic_qt.button import Button
    Button._lower = lambda self: 0.0
    return "Button._lower: the text of a stretched button is not in the middle"


def _faded_twice() -> str:
    """A disabled input fades its button, and the button fades itself once more."""
    from dataclasses import replace
    from fomantic_qt import button
    original = button.Button.style_now

    def style_now(self):        # (not ``state``: the harness reads that to know what it looks at)
        s = original(self)
        return s if self.isEnabled() else replace(s, opacity=float(button.T["disabledOpacity"]))
    button.Button.style_now = style_now
    return "Button.style_now: the button of a disabled input has the opacity of a disabled one, too"


def _no_error_border() -> str:
    from fomantic_qt.button import Button
    from fomantic_qt.button import Joint
    original = Button._join
    Button._join = lambda self, joint: original(self, joint and Joint())
    return "Button._join: no border in the error state"


def _seam_without_focus() -> str:
    from fomantic_qt import input as fin
    original = fin.resolve

    def resolve(state="default", *a, **kw):
        s = original(state, *a, **kw)
        if kw.get("action") and state == "focus":
            s.field.side_colors = original("default", *a, **kw).field.side_colors
        return s
    fin.resolve = resolve
    return "resolve: the side at the button has no focus colour"


def _click_reaches_the_input() -> str:
    from fomantic_qt.button import Button
    original = Button.mouseReleaseEvent

    def release(self, event):
        original(self, event)
        self.parentWidget().field.setFocus()
    Button.mouseReleaseEvent = release
    return "Button.mouseReleaseEvent: a click on the button gives the focus to the text"


MUTATIONS = (
    Mutation("token-colour", 1, _input._token("focusBorderColor", "#85b7da")),
    Mutation("corners", 2, _joint_lost),
    Mutation("height", 2, _button_not_stretched),
    Mutation("text-middle", 2, _text_not_lowered, "1 px: seen by the text's probes at 1x"),
    Mutation("faded-twice", 2, _faded_twice),
    Mutation("error-border", 2, _no_error_border),
    Mutation("focus-seam", 2, _seam_without_focus),
    Mutation("duration", 3, _input._token("defaultDuration", "150ms")),
    Mutation("focus-after-click", 4, _click_reaches_the_input),
)


class InputActionComponent(_input.InputComponent):
    def specimens(self) -> list[Specimen]:
        return [Specimen(id=f"action-{v}", variant=v, tag="div", classes=cls, inner_html=inner,
                         text="", states=STATES[v], disabled=v == "disabled")
                for v, (cls, inner, _, _) in VARIANTS.items()]

    def pseudo_for(self, state):
        return super().pseudo_for(state.removeprefix("action-"))

    @staticmethod
    def field_x(variant: str, w: int) -> tuple[int, int]:
        """The first and the last column of the <input> in a specimen ``w`` px wide."""
        if variant == "fluid":
            return 0, w - _button_width() - 1
        kwargs = VARIANTS[variant][2]
        width = ICON_FIELD_W if "icon" in kwargs else FIELD_W
        if kwargs.get("action_side") == "left":
            return w - width, w - 1
        x = LABEL_W if variant == "labeled" else 0
        return x, x + width - 1

    def probe_points_for(self, specimen_id, img, style):
        """The seam (the <input>'s border column at the button), the button's fill, its edges and
        its square corners at the seam, and the outer edge of the whole."""
        w, h = img.size
        variant = specimen_id.removeprefix("action-")
        first, last = self.field_x(variant, w)
        left = VARIANTS[variant][2].get("action_side") == "left"
        seam, joint = (first, first - 1) if left else (last, last + 1)
        out = 0 if left else w - 1          # the outer edge of the button
        mid = (joint + out) // 2
        text = {}
        if variant in INK and variant != "basic":       # (bold: a text a pixel too high shows)
            run = self.text_run(variant, w)
            text = run_probes(img, [(*run, probe_flags(14.0, 700))],
                              ref=img.getpixel((int(run[2]) - 8, 6)))
        return {**text, "seam": (seam, h // 2), "field": ((first + last) // 2 + 60, 4),
                "field-top": ((first + last) // 2, 0), "field-outer": (last if left else first, h // 2),
                "button": (joint - 4 if left else joint + 4, 5), "button-top": (mid, 0),
                "button-bottom": (mid, h - 1), "button-outer": (out, h // 2),
                "joint-top": (joint, 0), "joint-bottom": (joint, h - 1), "joint": (joint, h // 2)}

    def frame_probe_points_for(self, specimen_id, img, style):
        # (the text's probes are picked on each side's own image: tier 2 only)
        return {k: v for k, v in self.probe_points_for(specimen_id, img, style).items()
                if not k.startswith(("ink-", "foot-", "below-"))}

    def text_run(self, variant: str, w: int) -> tuple[float, float, float, int]:
        """(font px, width, x, baseline) of the button's text, which starts at its padding edge
        (21 px) on a 14 px line 12 px below the top."""
        from fomantic_qt._box import baseline, text_width
        weight = 400 if variant == "basic" else 700
        first, last = self.field_x(variant, w)
        x = (0 if first > 0 else last + 1) + 21
        return (14.0, text_width("Add", 14.0, weight), float(x),
                round(baseline(12.0, 14.0, 14.0, weight)))

    def probe_scales_for(self, specimen_id):
        return (INK_SCALE,) if specimen_id.removeprefix("action-") in INK else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        """Ink and coverage of the button's text."""
        run = self.text_run(specimen_id.removeprefix("action-"), img.size[0] // scale)
        ref = img.getpixel(((int(run[2]) - 8) * scale, 6 * scale))
        return scaled_run_probes(img, [run], scale, ref=ref)

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import Button
        from fomantic_qt.input import Input
        _, _, kwargs, button = VARIANTS[specimen.variant]
        action = Button(**button)
        w = Input(parent=parent, placeholder=_input.PLACEHOLDER, action=action, **kwargs)
        if specimen.variant == "loading":
            action.set_loading(True)
            action.spinner_jump(0.0)
        size = w.sizeHint()
        if w.fluid:
            size.setWidth(VIEWPORT_W - 2 * self.page_pad_px)
        w.resize(size)
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "action-hover":
            qt_driver.enter(widget.action())
        elif state == "action-focus":
            qt_driver.focus(widget.action())
        else:
            super().qt_set_state(widget, state)

    def qt_state(self, widget):
        inner = widget.action().state()
        return f"action-{inner}" if inner != "default" else widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        out = super().qt_measure(widget)
        if widget.icon_side == "left":      # `border-radius: R 0 0 R` on the icon's (unpainted) box
            icon = out["parts"]["icon"]["style"]
            icon["borderTopLeftRadius"], icon["borderTopRightRadius"] = \
                icon["borderTopRightRadius"], icon["borderTopLeftRadius"]
        b = widget.action()
        s, g, joint = b.style_now(), b.geometry(), b._joint
        t, r, bo, left = joint.border
        lost = b.is_loading()       # `.loading.button { color: transparent }`
        colour = "rgba(0, 0, 0, 0)" if lost else css_colour(s.color)
        padding = dict(zip(_input.PADDING, map(fmt_px, b.padding())))
        borders = {f"border{side}Width": fmt_px(v)
                   for side, v in zip(_input.SIDES, joint.border)}
        out["parts"]["button"] = {
            "rect": {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()},
            "style": plain_part({
                "backgroundColor": css_colour(s.background), "color": colour,
                "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
                "opacity": f"{s.opacity:g}", **padding, **borders,
                **{k: fmt_px(b.corner_radius(i)) for i, k in enumerate(_input.RADII)},
                "borderTopColor": css_colour(joint.colour) if t else colour,
                "fontSize": f"{b._text_font().pixelSize()}px",
                "fontWeight": str(int(b._text_font().weight()))})}
        return out

    def qt_animations(self, widget):
        return super().qt_animations(widget) + [t.anim for t in widget.action().tracks()]

    def qt_action_focused(self, widget):
        return widget.action().hasFocus()

    def qt_field_focused(self, widget):
        return widget.field.hasFocus()

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "button":
            b = widget.action()
            return b, QPoint(b.width() // 2, b.height() // 2)
        return super().qt_part_at(widget, part)


def _button_width() -> int:
    """The width of the "Add" button: its text and 21 px on each side."""
    from fomantic_qt._box import text_width
    return round(text_width("Add", 14.0, 700) + 42)


COMPONENT = InputActionComponent(
    name="input-action",
    fomantic_type="element",
    fomantic_name="input",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _, _, _) in VARIANTS.items()},
    css=("reset", "site", "button", "input", "icon", "label", "loader"),
    viewport=(VIEWPORT_W, 32 + 60 * len(VARIANTS)),
    token_specs=_input.TOKEN_SPECS,
    parts=(Part("field", "input", declared=_input.FIELD_PROPS),
           Part("button", ".button", declared=BUTTON_PROPS),
           Part("icon", ".input > i.icon", kind="icon", declared=("opacity",)),
           Part("label", ".label", declared=_input.LABEL_PROPS)),
    state_selector={"focus": "input", "action-hover": ".button", "action-focus": ".button"},
    timing_parts=("field",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    transitions=(TransitionSample("action-right", "focus"),
                 TransitionSample("action-left", "focus")),
    timing_specimen="action-right",
    observables=(
        Observable("value", js="el.querySelector('input').value", qt="qt_value"),
        Observable("field-focused", js="el.querySelector('input') === document.activeElement",
                   qt="qt_field_focused"),
        Observable("button-focused", js="el.querySelector('button') === document.activeElement",
                   qt="qt_action_focused")),
    scenario_parts={"field": "input", "button": ".button", "label": ".label"},
    mutations=MUTATIONS,
)

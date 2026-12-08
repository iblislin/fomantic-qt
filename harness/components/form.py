# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.form`: stacked, `two fields` and `inline fields` layouts, the
`loading` / `success` / `error` / `warning` states with their messages, and the validation
module (form.js): submit, blur and change validation, inline prompts and the error message
list.

Own markup (harness.component's markup policy), generated from the same item specs the Qt
widget is built from (``fomantic_qt.form_ui``): a spec cannot say one thing to the browser and
another to Qt, but the geometry on each side is computed independently and compared. Ten
specimens: seven static (``stacked``, ``two-fields``, ``inline-fields``, ``loading``,
``success``, ``error``, ``warning``) and three `<form class="ui form">` wired to form.js with
different settings (``validate``: on submit, a message list; ``inline``: prompts under the
fields; ``change``: on change). A `<form>` is used so that the submit button and Enter in an
input reach the module the way a page's own form does; ``onSuccess`` / ``onFailure`` count the
call and return false (the callbacks an application supplies), so nothing navigates.

The page is 800 px wide: form.css stacks every `.fields` row in a viewport narrower than 768 px
(`@media (max-width: 767.98px)`), which is a responsive rule the Qt window has no counterpart
for; each form is given a 368 px width of its own.

The module's inline prompt appears and disappears with the transition module's `scale`
(200 ms). Tier 3 samples the scale-in (the ``prompts`` state: an application's own
``validate form``); tier 4 waits out the scale-out in real time (a ``wait`` step), because the
gallery page also holds the `loading` form's infinite ring animation, which ``wait_animation``
cannot settle.

The loading ring is form.css's ``::after`` as a full page renders it, with loader.css loaded:
loader.css's ``border-color: currentColor`` and `.loading.form` track turn it into a 90 degree
arc on a faint ring, and loader.css owns the ``loader`` keyframes.
"""

from __future__ import annotations

import json

from harness.component import (Component, FrameValue, Mutation, Observable, Part, RingProbe,
                               Specimen, TokenSpec, TransitionSample)

FORM_W = 368
PAGE_PAD = 16
VIEWPORT_W = 800
CELL = 300

SIDES = ("Top", "Right", "Bottom", "Left")
CORNERS = ("TopLeft", "TopRight", "BottomRight", "BottomLeft")
PADDING = tuple(f"padding{s}" for s in SIDES)
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color") for s in SIDES)
RADII = tuple(f"border{c}Radius" for c in CORNERS)
INPUT_PROPS = PADDING + BORDERS + RADII + ("lineHeight", "fontSize", "fontWeight")
LABEL_PROPS = ("fontSize", "fontWeight", "lineHeight", "marginBottom")
BODY_COLOUR = "rgba(0, 0, 0, 0.87)"
SPIN_RADIUS = "7000px"      # `border-radius: 500rem`
# The loading ring: 3em (42 px) square, its 2 px border band centred on a radius of 21 - 1 px,
# the track `@loaderFillColor` and the arc the form's text colour.
RING_RADIUS = 20.0
RING_TRACK = "rgba(0, 0, 0, 0.1)"

NUMBERS = {8: "eight"}
COUNTS = {2: "two", 3: "three"}


# -- the specimens: item specs shared by the markup and the Qt widget ------------------------

def _items():
    from fomantic_qt.form_ui import Field, Fields, MessageItem, Submit
    return Field, Fields, MessageItem, Submit


RULES_BASIC = {"name": ["notEmpty"], "email": ["email"]}
RULES_INLINE = {"name": {"rules": [{"type": "notEmpty", "prompt": "Please enter your name"}]},
                "email": ["email"]}
SUCCESS_MESSAGE = ("Form Completed", "You are all signed up.")


def variants() -> dict[str, dict]:
    """variant -> {classes, tag, items, state, states, rules, settings}."""
    Field, Fields, MessageItem, Submit = _items()
    one = (Field("name", "Name"),)
    two = (Field("name", "Name"), Field("email", "Email"))
    ok = MessageItem("success", *SUCCESS_MESSAGE)
    return {
        "stacked": dict(classes="ui form", tag="div", state="", states=("default", "focus"),
                        items=(Field("first", "First name"),
                               Field("last", "Last name", required=True))),
        "two-fields": dict(classes="ui form", tag="div", state="", states=("default",),
                           items=(Fields((Field("first", "First name"),
                                          Field("last", "Last name")), count=2),)),
        "inline-fields": dict(classes="ui form", tag="div", state="", states=("default",),
                              items=(Fields((Field("first", "First", wide=8),
                                             Field("last", "Last", wide=8)), inline=True),)),
        "loading": dict(classes="ui loading form", tag="div", state="loading",
                        states=("default",), items=one),
        "success": dict(classes="ui success form", tag="div", state="success",
                        states=("default",),
                        items=(*one, ok, MessageItem("error", "Action Forbidden",
                                                     "You can only sign up once."))),
        "error": dict(classes="ui error form", tag="div", state="error", states=("default",),
                      items=(Field("name", "Name", error=True),
                             MessageItem("error", items=("Name must have a value",
                                                         "Email must be a valid e-mail")))),
        "warning": dict(classes="ui warning form", tag="div", state="warning",
                        states=("default",),
                        items=(*one, MessageItem("warning", "Could you check something?",
                                                 "Please check your name."))),
        "validate": dict(classes="ui form", tag="form", state="", states=("default",),
                         items=(*two, MessageItem("error"), ok, Submit()),
                         rules=RULES_BASIC, settings={}),
        "inline": dict(classes="ui form", tag="form", state="", states=("default",),
                       items=(*two, ok, Submit()), rules=RULES_INLINE,
                       settings={"inline": True}),
        "change": dict(classes="ui form", tag="form", state="", states=("default",),
                       items=(*two, MessageItem("error"), ok, Submit()),
                       rules=RULES_BASIC, settings={"on": "change"}),
    }


VARIANTS = variants()


def _html(items) -> str:
    Field, Fields, MessageItem, Submit = _items()

    def field(f) -> str:
        cls = " ".join(c for c in (NUMBERS.get(f.wide) and f"{NUMBERS[f.wide]} wide",
                                   "required" if f.required else None, "field",
                                   "error" if f.error else None) if c)
        return (f'<div class="{cls}"><label>{f.label}</label>'
                f'<input type="text" name="{f.name}"></div>')

    out = []
    for it in items:
        if isinstance(it, Field):
            out.append(field(it))
        elif isinstance(it, Fields):
            cls = " ".join(c for c in (COUNTS.get(it.count), "inline" if it.inline else None,
                                       "fields") if c)
            out.append(f'<div class="{cls}">{"".join(field(f) for f in it.fields)}</div>')
        elif isinstance(it, MessageItem):
            body = (f'<div class="header">{it.header}</div>' if it.header else "")
            body += f"<p>{it.text}</p>" if it.text else ""
            if it.items:
                body += ('<ul class="list">' + "".join(f"<li>{t}</li>" for t in it.items)
                         + "</ul>")
            out.append(f'<div class="ui {it.kind} message">{body}</div>')
        else:
            out.append(f'<button class="ui button" type="submit">{it.text}</button>')
    return "".join(out)


def _root(v: dict, vid: str) -> str:
    return f'<{v["tag"]} class="{v["classes"]}">{_html(v["items"])}</{v["tag"]}>'


MARKUP = "\n".join(_root(v, vid) for vid, v in VARIANTS.items())


def _init_js() -> str:
    cb = ("onSuccess: function () { this.__fqtSubmits = (this.__fqtSubmits || 0) + 1; "
          "return false; }, "
          "onFailure: function () { this.__fqtFailures = (this.__fqtFailures || 0) + 1; "
          "return false; }")
    lines = ["$.fn.transition.settings.useFailSafe = false;"]
    for vid, v in VARIANTS.items():
        if "rules" in v:
            opts = json.dumps({"fields": v["rules"], **v["settings"]})[:-1]
            lines.append(f"$('#form-{vid}').form({opts}, {cb}}});")
    return "\n".join(lines)


TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("rowDistance", "length"),
    TokenSpec("gutterWidth", "length"),
    TokenSpec("inlineLabelDistance", "length"),
    TokenSpec("inlineLabelFontSize", "length"),
    TokenSpec("loaderDimmerColor", "colour"),
    TokenSpec("loaderSize", "length"),
    TokenSpec("loaderLineWidth", "length"),
    TokenSpec("loaderSpeed", "duration"),
)


# -- mutations: each edits the live library before any widget is built ------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import form_ui
        old = form_ui.TOKENS[name]
        form_ui.TOKENS[name] = value
        return f"form_ui.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _field_token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import form
        old = form.TOKENS[name]
        form.TOKENS[name] = value
        return f"form.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _margins_add() -> str:
    """The 1em margins of a field and the message below it add up instead of collapsing."""
    from fomantic_qt import form_ui
    original = form_ui.layout_blocks

    def layout_blocks(items, heights, width, row=None):
        blocks, total = original(items, heights, width, row)
        shift = 0.0
        for prev, b in zip(blocks, blocks[1:]):
            if min(prev.bottom, b.top) > 0:
                shift += min(prev.bottom, b.top)
            b.rect.translate(0, shift)
        return blocks, total + shift
    form_ui.layout_blocks = layout_blocks
    return "layout_blocks: adjacent margins add instead of collapsing"


def _spinner_unfloored() -> str:
    """The ring's border is painted and declared 0.2em (2.8 px), where Chromium floors it."""
    from fomantic_qt import form_ui
    form_ui.spinner_border = lambda: form_ui.px(form_ui.TOKENS["loaderLineWidth"])
    return "form_ui.spinner_border: 0.2em unfloored"


def _spinner_counter_clockwise() -> str:
    from fomantic_qt import form_ui
    form_ui.rotation = lambda t: -360.0 * t
    return "form_ui.rotation: anticlockwise"


def _ring_half_track() -> str:
    """Only half of the ring's track is drawn: the left and bottom border sides paint nothing,
    where the compass points (the middle of each side) would still show them if drawn."""
    from fomantic_qt import _box
    original = _box._side_region

    def side_region(rect, widths, side, radius=0.0):
        if side in (2, 3):
            from PySide6.QtGui import QPainterPath
            return QPainterPath()
        return original(rect, widths, side, radius)
    _box._side_region = side_region
    return "_box._side_region: the bottom and left border sides are empty"


def _ring_fragments() -> str:
    """The regression behind GitHub issue 5: a border side stops at the inner corner, so a
    circle's four sides are four thin strips round the compass points."""
    from fomantic_qt import _box
    original = _box._side_region
    _box._side_region = lambda rect, widths, side, radius=0.0: original(rect, widths, side, 0.0)
    return "_box._side_region: the corner split ignores the radius"


def _prompt_scale() -> str:
    """The inline prompt scales in from 0.9, not the transition module's 0.8."""
    from fomantic_qt import form
    form.PROMPT_TRANSITION["scale_in"] = 0.9
    return "form.PROMPT_TRANSITION['scale_in']: 0.8 -> 0.9"


def _no_revalidate() -> str:
    """Fields are never checked again after the first submit (blur and change)."""
    from fomantic_qt import form_ui
    form_ui.Form._revalidates = lambda self: False
    return "Form._revalidates: always False"


def _no_error_focus() -> str:
    from fomantic_qt import form_ui
    form_ui.Form._focus_first_error = lambda self: None
    return "Form._focus_first_error: does nothing"


def _any_email() -> str:
    """The email rule accepts anything."""
    from fomantic_qt import form_rules
    form_rules.RULES["email"] = lambda v, a, c: True
    return "form_rules.RULES['email']: accepts every value"


def _no_inline_prompt() -> str:
    """An inline field is flagged but its prompt label is never shown."""
    from fomantic_qt import form_ui
    original = form_ui.Form._show_prompt
    form_ui.Form._show_prompt = lambda self, name, found: self._fields[name].set_error(True)
    del original
    return "Form._show_prompt: the prompt label is not shown"


MUTATIONS = (
    Mutation("token-dimmer", 1, _token("loaderDimmerColor", "rgba(255, 255, 255, 0.81)")),
    Mutation("row-distance", 2, _token("rowDistance", "15px"),
             "the stacked fields and messages sit a pixel further apart"),
    Mutation("margins-add", 2, _margins_add, "a layout bug no token reveals"),
    Mutation("inline-gap", 2, _token("inlineLabelDistance", "14px"),
             "an inline field's input starts 2 px further right"),
    Mutation("spinner-border", 2, _spinner_unfloored,
             "declared border width 2.8 px where Chromium paints (and reports) 2 px"),
    Mutation("ring-half-track", 2, _ring_half_track,
             "half of the loading ring's track is missing; every compass-point probe still agrees"),
    Mutation("ring-fragments", 2, _ring_fragments,
             "the track and arc are strips round the compass points (GitHub issue 5)"),
    Mutation("duration", 3, _field_token("defaultDuration", "150ms"),
             "the input's colour fades take 150 ms instead of 100 ms"),
    Mutation("speed", 3, _token("loaderSpeed", "500ms"),
             "a turn of the ring takes 0.5 s, not 0.6 s"),
    Mutation("direction", 3, _spinner_counter_clockwise, "the ring turns the wrong way"),
    Mutation("prompt-scale", 3, _prompt_scale, "the prompt starts at 0.9 of its size"),
    Mutation("revalidate", 4, _no_revalidate,
             "fields are not rechecked on blur / change after the first submit"),
    Mutation("error-focus", 4, _no_error_focus, "a failed submit leaves focus where it was"),
    Mutation("email-rule", 4, _any_email, "the email rule accepts anything"),
    Mutation("inline-prompt", 4, _no_inline_prompt, "the inline prompt label is never shown"),
)


# -- probes -----------------------------------------------------------------------------------

def _input_points(name: str, x0: int, x1: int, top: int) -> dict[str, tuple[int, int]]:
    """Background (right padding), right edge and top edge of an input at (x0..x1, top..top+38)."""
    return {f"{name}-bg": (x1 - 8, top + 4), f"{name}-edge": (x1 - 1, top + 19),
            f"{name}-top": (x1 - 30, top)}


def _message_points(top: int) -> dict[str, tuple[int, int]]:
    """A message of FORM_W x ~71 starting at ``top``: padding, ring on three sides, corner."""
    return {"msg-pad": (6, top + 34), "msg-left": (0, top + 34), "msg-top": (FORM_W // 2, top),
            "msg-right": (FORM_W - 1, top + 34), "msg-corner": (0, top)}


PROBES: dict[str, dict[str, tuple[int, int]]] = {
    "stacked": {**_input_points("a", 0, FORM_W, 24), **_input_points("b", 0, FORM_W, 100)},
    "two-fields": {**_input_points("a", 0, 177, 24), **_input_points("b", 191, FORM_W, 24),
                   "gap": (184, 40)},
    "inline-fields": {**_input_points("a", 37, 170, 0), **_input_points("b", 221, 354, 0)},
    # the ring's 2 px band at the four compass points: the pixel on its inner side (the outer pixel
    # of a rotated arc is anti-aliased differently by Skia and Qt: 46 against 36 on 33)
    "loading": {**_input_points("a", 0, FORM_W, 24), "ring-top": (184, 11), "ring-left": (164, 31),
                "ring-right": (203, 31), "ring-bottom": (184, 50), "centre": (184, 31),
                "dim-corner": (0, 0)},
    "success": {**_input_points("a", 0, FORM_W, 24), **_message_points(76)},
    "error": {**_input_points("a", 0, FORM_W, 24), **_message_points(76)},
    "warning": {**_input_points("a", 0, FORM_W, 24), **_message_points(76)},
}
_BUTTON_POINTS = {"btn-bg": (4, 170), "btn-top": (43, 152)}
for _v in ("validate", "inline", "change"):
    PROBES[_v] = {**_input_points("a", 0, FORM_W, 24), **_input_points("b", 0, FORM_W, 100),
                  **_BUTTON_POINTS}


# The inline form with both prompts shown: field 1 is 100 px tall (62 + the pointing label's
# 12 px margin and 26 px), field 2 starts at 114, so its input and the button below move. The
# prompts themselves are not probed: a label is white on a white page, so only its 1 px border
# and its text show, and the border of a label that is scaling in sits on a fractional pixel
# that Skia and Qt anti-alias differently (a probe on the top border: 255 against 253, dE2000
# 2.2, at one frame, and 4.7 on the left border at another). Their scale and opacity are
# compared as numbers (``qt_frame_parts``), and the label at rest is probed by form-field.
PROMPT_PROBES = {**_input_points("a", 0, FORM_W, 24), **_input_points("b", 0, FORM_W, 138),
                 "btn-top": (43, 228)}


def _scale_matrix(s: float) -> str:
    def n(v: float) -> str:
        return f"{round(v, 6) + 0.0:g}"
    return f"matrix({n(s)}, 0, 0, {n(s)}, 0, 0)"


def _matrix(deg: float) -> str:
    import math
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)

    def n(v: float) -> str:
        return f"{round(v, 6) + 0.0:g}"
    return f"matrix({n(c)}, {n(s)}, {n(-s)}, {n(c)}, 0, 0)"


def _parts() -> tuple[Part, ...]:
    parts = [Part("row", ".fields", declared=("marginLeft", "marginBottom"))]
    for i in (1, 2):
        parts += [
            Part(f"field{i}", f".field:nth-child({i})",
                 declared=("marginBottom", "paddingLeft", "paddingRight")),
            Part(f"label{i}", f".field:nth-child({i}) > label", declared=LABEL_PROPS),
            Part(f"required{i}", f".field:nth-child({i}) > label", pseudo="::after",
                 declared=("content", "marginTop", "marginLeft")),
            Part(f"input{i}", f".field:nth-child({i}) > input", declared=INPUT_PROPS + ("color",)),
        ]
    for kind in ("error", "success", "warning"):
        parts.append(Part(f"message-{kind}", f".{kind}.form .{kind}.message:not(:empty)",
                          declared=("marginTop", "marginBottom")))
    parts += [
        Part("prompt", ".field > .prompt.label", declared=("opacity", "transform")),
        Part("button", "button", declared=PADDING + ("fontSize", "fontWeight")),
        Part("overlay", "", pseudo="::before", measured=("width", "height")),
        Part("spinner", "", pseudo="::after",
             declared=("transform", "borderRightColor", "borderBottomColor", "borderLeftColor"),
             measured=("width", "height")),
    ]
    return tuple(parts)


class FormComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()      # validates every class of MARKUP against the component's css
        return [Specimen(id=f"form-{vid}", variant=vid, tag=v["tag"], classes=v["classes"],
                         inner_html=_html(v["items"]), text="", states=v["states"],
                         attrs={"style": f"width:{FORM_W}px"})
                for vid, v in VARIANTS.items()]

    def probe_points(self, img, style):
        raise NotImplementedError("form probes depend on the specimen: probe_points_for")

    def probe_points_for(self, specimen_id, img, style):
        variant = specimen_id.removeprefix("form-")
        if variant == "inline" and img.size[1] > 200:       # the prompts are shown
            return PROMPT_PROBES
        return PROBES[variant]

    def probe_scales_for(self, specimen_id):
        return (2,) if specimen_id == "form-loading" else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        return {"dim-corner": (0, 0), "centre": (184 * scale, 31 * scale)}

    def ring_probes_for(self, specimen_id, scale, img, style, state="default"):
        """The loading ring's whole circumference: the compass-point probes above sit where a
        ring painted as four fragments is still right (the middle of each border side), so the
        track and the arc are also read at every angle."""
        if specimen_id != "form-loading":
            return ()
        cx, cy, r = (184.0 * scale, 31.0 * scale, RING_RADIUS * scale)
        return (RingProbe("loading", cx, cy, r, track=RING_TRACK, arc=BODY_COLOUR),)

    def qt_tokens(self):
        from fomantic_qt.form_ui import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.form_rules import Settings
        from fomantic_qt.form_ui import Form
        v = VARIANTS[specimen.variant]
        settings = Settings(**v["settings"]) if "rules" in v else None
        w = Form(v["items"], width=FORM_W, state=v["state"], rules=v.get("rules"),
                 settings=settings, parent=parent)
        w.resize(w.sizeHint())
        return w

    def browser_state(self, state):
        from harness.component import BrowserState
        if state == "prompts":
            # an application's own `validate form`: both prompts scale in, the first field is
            # focused; leaving puts the DOM back the way the module found it
            return BrowserState(
                enter_js="$(el).form('validate form');",
                leave_js="const $f = $(el); $f.find('.prompt.label').each(function () { "
                         "$(this).transition('stop all').remove(); }); "
                         "$f.find('.field.error').removeClass('error'); "
                         "$f.removeClass('error success').addClass('initial'); "
                         "if (el.contains(document.activeElement)) document.activeElement.blur();")
        return super().browser_state(state)

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "focus":
            qt_driver.focus(widget.field_widgets()[0].field)
        elif state == "prompts":
            widget.submit()

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt import message as M
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px
        from harness.components import button as button_component
        from harness.components import form_field

        info = widget.layout_info()

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        parts = {}
        for idx, w in enumerate(widget.field_widgets(), 1):
            name = w.objectName().removeprefix("field-")
            off = w.geometry().topLeft()
            sub = form_field.COMPONENT.qt_measure(w)["parts"]
            for key in ("label", "input"):
                r = sub[key]["rect"]
                parts[f"{key}{idx}"] = {"rect": {**r, "x": r["x"] + off.x(),
                                                 "y": r["y"] + off.y()},
                                        "style": dict(sub[key]["style"])}
            parts[f"label{idx}"]["rect"] = rect(w.label_rect().translated(off.x(), off.y()))
            parts[f"label{idx}"]["style"]["marginBottom"] = fmt_px(widget.label_margin(name))
            if "required" in sub:
                parts[f"required{idx}"] = {"style": sub["required"]["style"]}
            css = widget.field_css(name)
            parts[f"field{idx}"] = {"rect": rect(info["fields"][name]), "style": plain_part({
                "color": BODY_COLOUR, "marginBottom": fmt_px(css["marginBottom"]),
                "paddingLeft": fmt_px(css["paddingLeft"]),
                "paddingRight": fmt_px(css["paddingRight"])})}
        for i, r in info["rows"].items():
            row = widget.items[i]
            parts["row"] = {"rect": rect(r), "style": plain_part({
                "color": BODY_COLOUR,
                "marginLeft": "0px" if row.inline else fmt_px(-widget.gutter() / 2),
                "marginBottom": fmt_px(widget.row_distance())})}
        for kind, (r, top, bottom) in info["messages"].items():
            mw = widget.message_widget(kind)
            box = M.box_for(mw.style_now(), mw.size_name)
            parts[f"message-{kind}"] = {"rect": rect(r), "style": {
                **box.part_css(), "color": css_colour(box.color),
                "marginTop": fmt_px(top), "marginBottom": fmt_px(bottom)}}
        if info["button"] is not None:
            btn = widget.button()
            style = button_component.COMPONENT.qt_measure(btn)["style"]
            parts["button"] = {"rect": rect(info["button"]), "style": plain_part({
                **{k: style[k] for k in (*PADDING, "fontSize", "fontWeight", "color",
                                         "backgroundColor", "boxShadow", "opacity",
                                         "borderTopLeftRadius")},
                "borderTopRightRadius": style["borderTopLeftRadius"]})}
        shown = next((w for w in widget.field_widgets() if w.prompt_text is not None), None)
        if shown is not None:
            off = shown.geometry().topLeft()
            parts["prompt"] = {"rect": rect(shown.prompt_rect().translated(off.x(), off.y())),
                               "style": plain_part({
                                   "color": css_colour(shown.style_now().prompt.box.color),
                                   "opacity": f"{shown.prompt_opacity():g}",
                                   "transform": _scale_matrix(shown.prompt_scale())})}
        if widget.has_state("loading"):
            from fomantic_qt import form_ui as F
            d = fmt_px(F.px(F.TOKENS["loaderSize"]))
            arc, track = F.spinner_colours()
            parts["overlay"] = {"style": plain_part({
                "color": BODY_COLOUR, "width": fmt_px(widget.width()),
                "height": fmt_px(widget.box_height()),
                "backgroundColor": css_colour(F.colour(F.TOKENS["loaderDimmerColor"]))})}
            parts["spinner"] = {"style": plain_part({
                "color": BODY_COLOUR, "width": d, "height": d,
                "borderTopWidth": fmt_px(F.spinner_border()),
                "borderTopColor": css_colour(arc), "borderRightColor": css_colour(track),
                "borderBottomColor": css_colour(track), "borderLeftColor": css_colour(track),
                "borderTopLeftRadius": SPIN_RADIUS, "borderTopRightRadius": SPIN_RADIUS,
                "transform": _matrix(widget.rotation())})}
        root = Box(background=QColor(0, 0, 0, 0), color=QColor(0, 0, 0, round(0.87 * 255)),
                   font_px=14.0, font_weight=400).css()
        root["color"] = BODY_COLOUR
        return {"style": root, "parts": parts}

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.form import declared_transitions
        first = widget.field_widgets()[0]
        return [{**d, "part": "input1"} for d in declared_transitions(first)]

    def qt_frame_values(self, widget):
        return {"color": "#DE000000"}   # the form's inherited colour, rgba(0, 0, 0, .87)

    def qt_frame_parts(self, widget):
        from fomantic_qt._css import css_colour
        out = {}
        if widget.has_state("loading"):
            out["spinner"] = {"transform": _matrix(widget.rotation())}
        else:
            first = widget.field_widgets()[0]
            out["input1"] = {"borderTopColor": css_colour(first.tracks()[1].value),
                             "color": css_colour(first.tracks()[0].value)}
        shown = next((w for w in widget.field_widgets() if w.prompt_text is not None), None)
        if shown is not None:
            out["prompt"] = {"opacity": f"{shown.prompt_opacity():.4f}",
                             "transform": _scale_matrix(shown.prompt_scale())}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part in ("name", "email"):
            f = widget.field(part).field
            return f, QPoint(f.width() // 2, f.height() // 2)
        if part == "submit":
            b = widget.button()
            return b, QPoint(b.width() // 2, b.height() // 2)
        return super().qt_part_at(widget, part)

    # observables: one string per fact, the same one from the DOM and from the widget
    def qt_classes(self, widget):
        return widget.classes()

    def qt_errors(self, widget):
        return ",".join(widget.error_fields())

    def qt_prompts(self, widget):
        return widget.prompt_texts()

    def qt_messages(self, widget):
        return widget.message_texts()

    def qt_values(self, widget):
        return widget.values()

    def qt_focus(self, widget):
        return widget.focus_name()

    def qt_submits(self, widget):
        return widget.submits

    def qt_failures(self, widget):
        return widget.failures


_VISIBLE = "getComputedStyle(m).display !== 'none'"
COMPONENT = FormComponent(
    name="form",
    fomantic_type="collection",
    fomantic_name="form",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "form", "label", "button", "message", "loader", "transition"),
    scripts=("transition", "form"),
    init_js=_init_js(),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=_parts(),
    state_selector={"focus": "input"},
    timing_parts=("input1",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    transitions=(TransitionSample("form-stacked", "focus"),
                 TransitionSample("form-loading", "default"),
                 TransitionSample("form-inline", "prompts")),
    timing_specimen="form-stacked",
    scenario_parts={"name": "input[name='name']", "email": "input[name='email']",
                    "submit": "button"},
    observables=(
        Observable("classes", qt="qt_classes", js="['initial', 'loading', 'success', 'error', "
                   "'warning'].filter(c => el.classList.contains(c)).join(' ')"),
        Observable("errors", qt="qt_errors", js="Array.from(el.querySelectorAll("
                   "'.field.error input')).map(i => i.name).join(',')"),
        Observable("prompts", qt="qt_prompts", js="""Array.from(el.querySelectorAll(
          '.field > .prompt.label')).map(p => {
            const li = p.querySelectorAll('li');
            const text = li.length ? Array.from(li).map(x => x.textContent).join(';')
                                   : p.textContent;
            return p.parentElement.querySelector('input').name + ':' + text;
          }).join('|')"""),
        Observable("messages", qt="qt_messages", js=f"""Array.from(el.querySelectorAll(
          ':scope > .message')).filter(m => {_VISIBLE}).map(m => {{
            const kind = ['error', 'success', 'warning'].find(k => m.classList.contains(k));
            const li = m.querySelectorAll('li');
            const header = m.querySelector('.header');
            const body = li.length ? Array.from(li).map(x => x.textContent).join(';')
                       : (header ? header.textContent : m.textContent.trim());
            return kind + ':' + body;
          }}).join('|')"""),
        Observable("values", qt="qt_values", js="Object.fromEntries(Array.from("
                   "el.querySelectorAll('input')).map(i => [i.name, i.value]))"),
        Observable("focus", qt="qt_focus", js="(() => { const a = document.activeElement; "
                   "return el.contains(a) ? (a.name || a.tagName.toLowerCase()) : null; })()"),
        Observable("submits", qt="qt_submits", js="el.__fqtSubmits || 0"),
        Observable("failures", qt="qt_failures", js="el.__fqtFailures || 0"),
    ),
    mutations=MUTATIONS,
)

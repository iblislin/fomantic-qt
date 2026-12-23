# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.form .field`: plain, required and error (with its
prompt label) fields, each holding a label and a text input.

Own markup (harness.component's markup policy) from form.css / label.css
class names. form.css styles a field only inside `.ui.form`, so each
specimen root is a `div.ui.form` holding one field: ``wanted`` picks the
field out of the markup by its class set and ``specimens()`` wraps it.
"""

from __future__ import annotations

from harness.component import (Component, FrameValue, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

PROMPT = "Please enter a value"
FIELDS = {
    "default": ("field", "<label>Name</label><input type=\"text\">"),
    "required": ("required field", "<label>Name</label><input type=\"text\">"),
    "error": ("field error", "<label>Name</label><input type=\"text\">"
                             f'<div class="ui basic red pointing prompt label">{PROMPT}</div>'),
}
# Fields that wrap a control (`FormField(label, control=...)`): the same field around a
# `.ui.input` instead of a bare <input>. They follow the three above in the markup, so
# ``wanted`` (the first element with a class set) still finds those; ``specimens()`` builds
# these from here.
CONTROL = '<input type="text">'
CONTROL_NUMBER = '<input type="number" value="30" min="0" max="100" step="1">'
CONTROL_FIELDS = {
    "control": ("field", f'<label>Name</label><div class="ui input">{CONTROL}</div>'),
    "control-error": ("field error", f'<label>Name</label><div class="ui input">{CONTROL}</div>'
                                     f'<div class="ui basic red pointing prompt label">'
                                     f'{PROMPT}</div>'),
    "control-unit": ("field", '<label>Name</label><div class="ui right labeled input">'
                              f'{CONTROL}<div class="ui label">sec</div></div>'),
    "control-number": ("field", '<label>Name</label><div class="ui right labeled input">'
                                f'{CONTROL_NUMBER}<div class="ui label">sec</div></div>'),
}
MARKUP = "\n".join(f'<div class="ui form"><div class="{cls}">{inner}</div></div>'
                   for cls, inner in (*FIELDS.values(), *CONTROL_FIELDS.values()))
STATES = {"default": ("default", "focus"), "required": ("default",),
          "error": ("default", "focus"), "control": ("default", "focus"),
          "control-error": ("default", "focus"), "control-unit": ("default", "focus"),
          "control-number": ("default", "focus")}
QT_KWARGS = {"default": {}, "required": {"required": True},
             "error": {"error": True, "prompt": PROMPT}}
VIEWPORT_W, PAGE_PAD = 400, 16
FIELD_COUNT = len(FIELDS) + len(CONTROL_FIELDS)

SIDES = ("Top", "Right", "Bottom", "Left")
CORNERS = ("TopLeft", "TopRight", "BottomRight", "BottomLeft")
PADDING = tuple(f"padding{s}" for s in SIDES)
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color") for s in SIDES)
RADII = tuple(f"border{c}Radius" for c in CORNERS)
INPUT_PROPS = PADDING + BORDERS + RADII + ("lineHeight", "fontSize", "fontWeight")
LABEL_PROPS = ("fontSize", "fontWeight", "lineHeight", "marginBottom")
PROMPT_PROPS = PADDING + BORDERS + ("fontSize", "fontWeight", "marginTop", "marginLeft")

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("labelDistance", "length"),
    TokenSpec("labelFontSize", "length"),
    TokenSpec("labelFontWeight", "weight"),
    TokenSpec("labelColor", "colour"),
    TokenSpec("inputVerticalPadding", "length"),
    TokenSpec("inputHorizontalPadding", "length"),
    TokenSpec("inputLineHeight", "length"),
    TokenSpec("inputBackground", "colour"),
    TokenSpec("inputBorderRadius", "length"),
    TokenSpec("inputColor", "colour"),
    TokenSpec("inputBoxShadow", "shadow"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("inputFocusBackground", "colour"),
    TokenSpec("inputFocusBorderColor", "colour"),
    TokenSpec("inputFocusColor", "colour"),
    TokenSpec("inputFocusBoxShadow", "shadow"),
    TokenSpec("formErrorColor", "colour"),
    TokenSpec("formErrorBorder", "colour"),
    TokenSpec("formErrorBackground", "colour"),
    TokenSpec("promptBackground", "colour"),
    TokenSpec("promptBorderColor", "colour"),
    TokenSpec("promptTextColor", "colour"),
    TokenSpec("requiredColor", "colour"),
    TokenSpec("requiredVerticalOffset", "length"),
    TokenSpec("requiredDistance", "length"),
)


# -- mutations ---------------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import form
        old = form.TOKENS[name]
        form.TOKENS[name] = value
        return f"form.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _prompt_keeps_label_red() -> str:
    """The prompt keeps `.ui.basic.red.label`'s colours: form.css's
    !important override is lost (a cascade bug no token reveals)."""
    from fomantic_qt import form
    original = form.resolve

    def resolve(state="default", error=False, required=False, prompt=False):
        s = original(state, error, required, prompt)
        if s.prompt is not None:
            red = form._label.colour(form._label.TOKENS["red"])
            s.prompt.box.border_color = red
            s.prompt.box.color = red
            s.prompt.arrow.border_color = red
        return s
    form.resolve = resolve
    return "resolve: the error prompt keeps the basic red label colours"


def _label_line(value: str):
    def apply() -> str:
        from fomantic_qt import form
        old = form.TOKENS["lineHeight"]
        form.TOKENS["lineHeight"] = value
        return f"form.TOKENS['lineHeight']: {old} -> {value} (the input moves down)"
    return apply


def _label_click_focuses() -> str:
    from PySide6.QtCore import Qt

    from fomantic_qt import form

    def mousePressEvent(self, event):
        self.field.setFocus(Qt.FocusReason.MouseFocusReason)
    form.FormField.mousePressEvent = mousePressEvent
    return "FormField.mousePressEvent: a click on the label focuses the input (no `for`)"


def _control_keeps_its_width() -> str:
    """A wrapped control no longer stretches to the field's width (form.css gives
    `.ui.form .field .ui.input` `width: 100%`)."""
    from fomantic_qt import form
    form.FormField._control_stretches = lambda self: False
    return "FormField._control_stretches: the control keeps its size hint width"


def _control_not_in_form() -> str:
    """A wrapped Input is not told it sits in a form: its focused text keeps input.css's
    colour and it transitions box-shadow, not color."""
    from fomantic_qt import input as fin
    fin.Input.set_in_form = lambda self, in_form=True: None
    return "Input.set_in_form: a no-op (focused text .8 not .95, no colour transition)"


def _control_error_not_forwarded() -> str:
    from fomantic_qt import form
    form.FormField._forward_error = lambda self: None
    return "FormField._forward_error: the control never learns the field is in error"


MUTATIONS = (
    Mutation("token-colour", 1, _token("formErrorBorder", "#e0b4b5")),
    Mutation("padding", 2, _token("inputHorizontalPadding", "15px")),
    Mutation("cascade", 2, _prompt_keeps_label_red),
    Mutation("label-line", 2, _label_line("24px")),
    Mutation("control-width", 2, _control_keeps_its_width),
    Mutation("control-error", 2, _control_error_not_forwarded),
    Mutation("control-form", 2, _control_not_in_form),
    Mutation("duration", 3, _token("defaultDuration", "150ms")),
    Mutation("easing", 3, _token("defaultEasing", "linear")),
    Mutation("behaviour", 4, _label_click_focuses),
)


class FormFieldComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = [Specimen(id=f"field-{v}", variant=v, tag="div", classes="ui form",
                        inner_html=f'<{el.tag} class="{self.wanted[v]}">{el.inner_html}'
                                   f"</{el.tag}>",
                        text=el.text, states=STATES[v])
               for v, el in found.items()]
        out += [Specimen(id=f"field-{v}", variant=v, tag="div", classes="ui form",
                         inner_html=f'<div class="{cls}">{inner}</div>', text="",
                         states=STATES[v])
                for v, (cls, inner) in CONTROL_FIELDS.items()]
        return out

    def probe_points(self, img, style):
        """Input background (top-right padding) and right edge, at the input's
        place under the 20 px label line + 4 px gap; the prompt's left border
        when the field is tall enough to have one."""
        w, h = img.size
        top = 24
        pts = {"input-bg": (w - 8, top + 4), "input-edge": (w - 1, top + 19),
               "input-top": (w - 30, top)}
        if h > 70:
            pts["prompt-edge"] = (2, top + 38 + 12 + 13)
        return pts

    def qt_tokens(self):
        from fomantic_qt.form import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.form import FormField
        from fomantic_qt.input import Input
        from fomantic_qt.number_input import NumberInput
        control = {"control": lambda: Input(),
                   "control-error": lambda: Input(),
                   "control-unit": lambda: Input(label="sec", label_side="right"),
                   "control-number": lambda: NumberInput(0, 100, 1, 30, unit="sec"),
                   }.get(specimen.variant)
        if control is not None:
            kwargs = {"error": True, "prompt": PROMPT} if specimen.variant == "control-error" \
                else {}
            w = FormField("Name", width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent,
                          control=control(), **kwargs)
        else:
            w = FormField("Name", width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent,
                          **QT_KWARGS[specimen.variant])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "focus":
            qt_driver.focus(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt._box import Box, plain_part, radii
        from fomantic_qt._css import css_colour, fmt_px

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        s = widget.style_now()
        i = s.input
        input_rect, input_line = widget.input_rect(), s.input_line
        if widget.control is not None:
            # a wrapped Input: its <input> box is the control's own
            cs = widget.control.style_now()
            i, input_line = cs.field, cs.line_height
            input_rect = widget.control.field_rect().translated(widget.control.pos().x(),
                                                                widget.control.pos().y())
        lb = s.label
        root = Box(background=QColor(0, 0, 0, 0), color=QColor(0, 0, 0, round(0.87 * 255)),
                   font_px=14.0, font_weight=400)
        root_style = root.css()
        root_style["color"] = "rgba(0, 0, 0, 0.87)"  # inherited body colour, exact
        parts = {
            "input": {"rect": rect(input_rect), "style": plain_part({
                **i.css(), **i.border_css(),
                **{k: fmt_px(v) for k, v in zip(RADII, radii(i.radius))},
                "lineHeight": fmt_px(input_line)})},
            "label": {"rect": {"x": 0.0, "y": 0.0, "width": float(widget.width()),
                               "height": float(round(s.line_height))},
                      "style": plain_part({"color": css_colour(lb.color),
                                           "fontSize": fmt_px(lb.font_px),
                                           "fontWeight": str(lb.font_weight),
                                           "lineHeight": fmt_px(s.line_height),
                                           "marginBottom": fmt_px(s.label_gap)})},
        }
        if widget.control is not None and widget.control.label_rect() is not None:
            # a wrapped Input's adjacent label (the unit): its box and fill
            cs = widget.control.style_now()
            lr = widget.control.label_rect().translated(widget.control.pos().x(),
                                                        widget.control.pos().y())
            parts["unit"] = {"rect": rect(lr), "style": plain_part(cs.label.part_css())}
        if s.required:
            r = s.required
            parts["required"] = {"style": plain_part({
                "color": css_colour(r.color), "content": f'"{r.text}"',
                "marginTop": fmt_px(r.margin_top), "marginLeft": fmt_px(r.margin_left)})}
        pr = widget.prompt_rect()
        if pr is not None:
            p = s.prompt
            b = p.box
            parts["prompt"] = {"rect": rect(pr), "style": {
                **b.part_css(), "marginTop": fmt_px(p.margins[0]),
                "marginLeft": fmt_px(0.14285714 * b.font_px)}}
            a = p.arrow
            ast = {"color": css_colour(b.color), "backgroundColor": css_colour(a.background),
                   "width": fmt_px(a.size), "height": fmt_px(a.size)}
            for side, bw in zip(SIDES, a.border_width):
                ast[f"border{side}Width"] = fmt_px(bw)
                ast[f"border{side}Color"] = css_colour(a.border_color)
            parts["arrow"] = {"style": plain_part(ast)}
        return {"style": root_style, "parts": parts}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.form import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        return {"color": "#DE000000"}  # the .ui.form root's colour, rgba(0,0,0,.87)

    def qt_frame_parts(self, widget):
        from fomantic_qt._css import css_colour
        if widget.control is not None:
            control = widget.control        # (its colour has no track when a mutation keeps it out)
            return {"input": {
                "borderTopColor": css_colour(control._track("border-color").value),
                "color": css_colour(control._text_colour(control.style_now()))}}
        return {"input": {"borderTopColor": css_colour(widget.tracks()[1].value),
                          "color": css_colour(widget.tracks()[0].value)}}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "input":
            field = widget.control.field if widget.control is not None else widget.field
            return field, QPoint(field.width() // 2, field.height() // 2)
        if part == "label":
            return widget, QPoint(10, 10)  # on the label text "Name"
        return super().qt_part_at(widget, part)

    def qt_value(self, widget):
        value = widget.value()      # an <input>'s value is a string, a number control's is not
        return value if isinstance(value, str) else str(value)


COMPONENT = FormFieldComponent(
    name="form-field",
    fomantic_type="collection",
    fomantic_name="form",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in FIELDS.items()},
    css=("reset", "site", "form", "input", "label"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 120 * FIELD_COUNT),
    cell_px=120,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("label", "label", declared=LABEL_PROPS),
           Part("required", "label", pseudo="::after",
                declared=("content", "marginTop", "marginLeft")),
           Part("input", "input", declared=INPUT_PROPS + ("color",)),
           Part("unit", ".input > .label", declared=("backgroundColor", "color") + PADDING),
           Part("prompt", ".prompt", declared=PROMPT_PROPS),
           Part("arrow", ".prompt", pseudo="::before", declared=BORDERS,
                measured=("width", "height"))),
    state_selector={"focus": "input"},
    timing_parts=("input",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    transitions=(TransitionSample("field-default", "focus"),
                 TransitionSample("field-control", "focus")),
    timing_specimen="field-default",
    observables=(Observable("value", js="el.querySelector('input').value", qt="qt_value"),),
    scenario_parts={"label": "label", "input": "input"},
    mutations=MUTATIONS,
)

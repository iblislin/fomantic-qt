# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.input`: default, error, disabled, icon input
(Phosphor `search` glyph) and labeled input.

Own markup (harness.component's markup policy) from input.css / label.css /
icon.css class names. The specimen root is the `.ui.input` wrapper; the
`<input>` is the part ``field``, and focus is forced on it
(``state_selector``), as are its transitions read (``timing_parts``).
"""

from __future__ import annotations

from harness.component import (Component, FrameValue, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)
from harness.components._ink import scaled_run_probes

PLACEHOLDER = "you@example.com"
PLACEHOLDER_ATTR = f'<input type="text" placeholder="{PLACEHOLDER}">'
VARIANTS = {
    "default": ("ui input", PLACEHOLDER_ATTR),
    "error": ("ui error input", PLACEHOLDER_ATTR),
    "disabled": ("ui disabled input", PLACEHOLDER_ATTR),
    "icon": ("ui icon input", PLACEHOLDER_ATTR + '<i class="search icon"></i>'),
    "labeled": ("ui labeled input", '<div class="ui label">http://</div>' + PLACEHOLDER_ATTR),
    "right-labeled": ("ui right labeled input",
                      PLACEHOLDER_ATTR + '<div class="ui label">sec</div>'),
    "icon-labeled": ("ui labeled input",
                     '<div class="ui icon label"><i class="search icon"></i></div>'
                     + PLACEHOLDER_ATTR),
}
MARKUP = "\n".join(f'<div class="{cls}">{inner}</div>' for cls, inner in VARIANTS.values())
STATES = {"default": ("default", "focus"), "error": ("default", "focus"),
          "disabled": ("disabled",), "icon": ("default", "focus"),
          "labeled": ("default", "focus"), "right-labeled": ("default", "focus"),
          "icon-labeled": ("default", "focus")}
PLACEHOLDER_SPECIMENS = ("input-default", "input-error", "input-disabled")
PLACEHOLDER_SCALE = 4
# x of the <input>'s border column that touches the label (the probe "seam"): the label's
# width for a left label, the <input>'s last column for the right one.
SEAM_X = {"left": 64, "icon": 37, "right": 200}
QT_KWARGS = {"default": {}, "error": {"error": True}, "disabled": {"disabled": True},
             "icon": {"icon": "search"}, "labeled": {"label": "http://"},
             "right-labeled": {"label": "sec", "label_side": "right"},
             "icon-labeled": {"label_icon": "search"}}

SIDES = ("Top", "Right", "Bottom", "Left")
CORNERS = ("TopLeft", "TopRight", "BottomRight", "BottomLeft")
PADDING = tuple(f"padding{s}" for s in SIDES)
RADII = tuple(f"border{c}Radius" for c in CORNERS)
FIELD_PROPS = (PADDING + tuple(f"border{s}Width" for s in SIDES)
               + tuple(f"border{s}Color" for s in SIDES) + RADII
               + ("lineHeight", "fontSize", "fontWeight", "boxShadow"))
LABEL_PROPS = PADDING + RADII + ("fontSize", "fontWeight")

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("background", "colour"),
    TokenSpec("borderWidth", "length"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("iconWidth", "length"),
    TokenSpec("iconOpacity", "number"),
    TokenSpec("iconFocusOpacity", "number"),
    TokenSpec("focusBorderColor", "colour"),
    TokenSpec("focusBackground", "colour"),
    TokenSpec("focusColor", "colour"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("negativeBackgroundColor", "colour"),
    TokenSpec("negativeBorderColor", "colour"),
    TokenSpec("negativeTextColor", "colour"),
    TokenSpec("placeholderColor", "colour"),
    TokenSpec("placeholderFocusColor", "colour"),
    TokenSpec("inputErrorPlaceholderColor", "colour"),
    TokenSpec("inputErrorPlaceholderFocusColor", "colour"),
)


# -- mutations ---------------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import input as fin
        old = fin.TOKENS[name]
        fin.TOKENS[name] = value
        return f"input.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _focus_beats_error() -> str:
    """The cascade inverted: focus overrides the error look."""
    from fomantic_qt import input as fin
    original = fin.resolve

    def resolve(state="default", error=False, icon=None, label=False, label_side="left", **kw):
        return original(state, error and state != "focus", icon, label, label_side, **kw)
    fin.resolve = resolve
    return "resolve: a focused error input loses its error colours"


def _labeled_left_border_kept() -> str:
    from fomantic_qt import input as fin
    original = fin.resolve

    def resolve(state="default", error=False, icon=None, label=False, label_side="left", **kw):
        s = original(state, error, icon, label, label_side, **kw)
        s.field.side_colors = None
        return s
    fin.resolve = resolve
    return "resolve: the labeled input keeps its left border colour"


def _right_seam_on_the_left() -> str:
    """A right labeled input takes the left labeled one's seam: the transparent border is on
    the wrong side."""
    from fomantic_qt import input as fin
    original = fin.resolve

    def resolve(state="default", error=False, icon=None, label=False, label_side="left", **kw):
        s = original(state, error, icon, label, label_side, **kw)
        if label_side == "right":
            t, r, b, left = s.field.side_colors
            s.field.side_colors = (t, left, b, r)
        return s
    fin.resolve = resolve
    return "resolve: a right labeled input's transparent border moves to its left side"


def _icon_label_off_centre() -> str:
    from fomantic_qt import input as fin
    original = fin.Input.label_icon_rect

    def label_icon_rect(self):
        r = original(self)
        return None if r is None else r.translated(2.0, 0.0)
    fin.Input.label_icon_rect = label_icon_rect
    return "Input.label_icon_rect: the icon sits 2 px right of its place in the label"


def _icon_duration() -> str:
    from fomantic_qt import input as fin
    fin.ICON_TRANSITION["duration"] = "200ms"
    return "ICON_TRANSITION['duration']: 300ms -> 200ms (only the frames can see it)"


def _no_click_focus() -> str:
    from PySide6.QtWidgets import QWidget

    from fomantic_qt import input as fin
    fin.Input.mousePressEvent = QWidget.mousePressEvent
    return "Input.mousePressEvent: a click on the field's padding no longer focuses it"


def _placeholder_ignores_state() -> str:
    """The placeholder keeps its default grey whatever the state: no darker focused one, no
    error pair."""
    from fomantic_qt import input as fin
    original = fin.resolve

    def resolve(*args, **kw):
        s = original(*args, **kw)
        s.placeholder = original().placeholder
        return s
    fin.resolve = resolve
    return "resolve: the placeholder colour is the default one in every state"


def _placeholder_dropped() -> str:
    from fomantic_qt import input as fin
    fin.Input.set_placeholder = lambda self, text: None
    return "Input.set_placeholder: the text never reaches the editor"


MUTATIONS = (
    Mutation("token-colour", 1, _token("focusBorderColor", "#85b7da")),
    Mutation("token-placeholder", 1, _token("placeholderFocusColor", "rgba(115, 115, 115, 0.9)")),
    Mutation("padding", 2, _token("horizontalPadding", "15px")),
    Mutation("cascade", 2, _focus_beats_error, "error x focus specificity"),
    Mutation("labeled-border", 2, _labeled_left_border_kept),
    Mutation("right-seam", 2, _right_seam_on_the_left),
    Mutation("label-icon-place", 2, _icon_label_off_centre),
    Mutation("placeholder-state", 2, _placeholder_ignores_state,
             "focused and error placeholder colours"),
    Mutation("duration", 3, _token("defaultDuration", "150ms")),
    Mutation("icon-duration", 3, _icon_duration,
             "the icon fade's duration is in no declared-timing row"),
    Mutation("behaviour", 4, _no_click_focus),
    Mutation("placeholder-text", 4, _placeholder_dropped),
)


class InputComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"input-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=STATES[v],
                         disabled=v == "disabled")
                for v, el in found.items()]

    def probe_points(self, img, style):
        """Field background (top-right padding), right and top border edges,
        and a top-left point (the label of a labeled input, else the field's
        padding)."""
        w, h = img.size
        return {"background": (w - 8, 4), "edge-right": (w - 1, h // 2),
                "edge-top": (w - 30, 0), "left": (4, 4)}

    def probe_points_for(self, specimen_id, img, style):
        """The base points, plus the seam between a label and the <input>: the `<input>`'s
        border column next to the label (transparent, or the focus colour while focused)."""
        pts = dict(self.probe_points(img, style))
        _, h = img.size
        if specimen_id == "input-right-labeled":
            pts["seam"] = (SEAM_X["right"], h // 2)
        elif specimen_id == "input-icon-labeled":
            pts["seam"] = (SEAM_X["icon"], h // 2)
        elif specimen_id == "input-labeled":
            pts["seam"] = (SEAM_X["left"], h // 2)
        return pts

    def probe_scales_for(self, specimen_id):
        return (PLACEHOLDER_SCALE,) if specimen_id in PLACEHOLDER_SPECIMENS else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        """Ink and coverage probes (``_ink.scaled_run_probes``) on the placeholder's last
        glyph: 14 px regular text, whose pixels Chromium and Qt only agree on at a finer grid.
        The text starts at the field's padding edge (15 px) on the 17 px line box 10.5 px below
        the top. The first glyph is left out: the reference forces `:focus` through CDP and so
        has no caret, while Qt's real focus draws one at the start of the text."""
        from fomantic_qt._box import baseline, text_width
        head, last = PLACEHOLDER[:-1], PLACEHOLDER[-1]
        run = (14.0, text_width(last, 14.0, 400), 15.0 + text_width(head, 14.0, 400),
               baseline(10.5, 17.0, 14.0, 400))
        w, _ = img.size
        return scaled_run_probes(img, [run], scale, ref=img.getpixel((w - 8 * scale, 4 * scale)))

    def qt_tokens(self):
        from fomantic_qt.input import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.input import Input
        w = Input(parent=parent, placeholder=PLACEHOLDER, **QT_KWARGS[specimen.variant])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "focus":
            qt_driver.focus(widget)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QPalette

        from fomantic_qt._box import plain_part, radii
        from fomantic_qt._css import css_colour, fmt_px, px
        from fomantic_qt.input import _t

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        def corners(box):
            return {k: fmt_px(v) for k, v in zip(RADII, radii(box.radius))}

        s = widget.style_now()
        f = s.field
        field_style = {**f.css(), **f.border_css(), **corners(f),
                       "lineHeight": fmt_px(s.line_height), "boxShadow": "none"}
        # Read back from the editor, never from the style alone: a stylesheet can change it (#66).
        # The editor holds 8 bits of alpha, so a colour that is the style's in those bits is
        # reported as the style declares it.
        shown = widget._line_edit().palette().color(QPalette.ColorGroup.Active,
                                                    QPalette.ColorRole.PlaceholderText)
        placeholder = s.placeholder if shown.rgba() == s.placeholder.rgba() else shown
        parts = {"field": {"rect": rect(widget.field_rect()), "style": plain_part(field_style)},
                 "placeholder": {"style": plain_part({"color": css_colour(placeholder)})}}
        if s.icon_opacity is not None:
            # input.css: `.ui.icon.input > i.icon { border-radius: 0 R R 0 }`.
            # The glyph has no background or border, so the radius paints
            # nothing; it is the declared shape of the icon's box.
            parts["icon"] = {"rect": rect(widget.icon_rect()),
                             "style": plain_part({
                                 "color": css_colour(s.root.color),
                                 "opacity": f"{s.icon_opacity:g}",
                                 "borderTopRightRadius": fmt_px(px(_t("borderRadius")))})}
        if s.label is not None:
            parts["label"] = {"rect": rect(widget.label_rect()),
                              "style": plain_part({**s.label.css(), **s.label.border_css(),
                                                   **corners(s.label)})}
        if widget.label_icon is not None:
            parts["label-icon"] = {"rect": rect(widget.label_icon_rect()),
                                   "style": plain_part({"color": css_colour(s.label.color),
                                                        "opacity": "1"})}
        return {"style": s.root.css(), "parts": parts, "box": widget.box_dict()}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.input import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {"color": widget.style_now().root.color.name(QColor.NameFormat.HexArgb)}

    def qt_frame_parts(self, widget):
        from fomantic_qt._css import css_colour
        out = {"field": {"borderTopColor": css_colour(widget._track("border-color").value)}}
        if widget.icon:
            out["icon"] = {"opacity": f"{widget._track('opacity').value:.4f}"}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "field":
            return widget.field, QPoint(widget.field.width() // 2, widget.field.height() // 2)
        if part == "label" and widget.label_rect() is not None:
            c = widget.label_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_value(self, widget):
        return widget.value()

    def qt_placeholder_shown(self, widget):
        return bool(widget.placeholder()) and not widget._line_edit().text()


COMPONENT = InputComponent(
    name="input",
    fomantic_type="element",
    fomantic_name="input",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in VARIANTS.items()},
    css=("reset", "site", "input", "icon", "label"),
    viewport=(400, 32 + 60 * len(VARIANTS)),
    token_specs=TOKEN_SPECS,
    parts=(Part("field", "input", declared=FIELD_PROPS),
           Part("placeholder", "input", pseudo="::placeholder"),
           Part("icon", ".input > i.icon", kind="icon", declared=("opacity",)),
           Part("label", ".label", declared=LABEL_PROPS),
           Part("label-icon", ".label > i.icon", kind="icon", declared=("opacity",))),
    state_selector={"focus": "input"},
    timing_parts=("field",),
    frame_values=(FrameValue("color", None, "color", "alpha"),),
    transitions=(TransitionSample("input-default", "focus"),
                 TransitionSample("input-icon", "focus")),
    timing_specimen="input-default",
    observables=(Observable("value", js="el.querySelector('input').value", qt="qt_value"),
                 Observable("placeholder-shown",
                            js="el.querySelector('input').matches(':placeholder-shown')",
                            qt="qt_placeholder_shown")),
    scenario_parts={"field": "input", "label": ".label"},
    mutations=MUTATIONS,
)

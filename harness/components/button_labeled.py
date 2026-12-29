# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `ui labeled button`: a `ui button` followed by a `ui basic label`
(button.css `.ui.labeled.button`), default and primary, and `ui left labeled button` with the
label first.

Own markup (the markup policy in harness.component): the example in Fomantic's documentation,
written from the class names. Both specimens share the class set `ui labeled button`, which the
extractor cannot tell apart, so ``specimens()`` builds the inner HTML from this module's own
constants; ``extract()`` still validates the whole of ``MARKUP`` against the stylesheets.

The wrapper is the specimen root; the button and the label are parts. The label is an
inline-flex item as tall as the button with its text centred, it overlaps the button's last
pixel column (``margin: 0 0 0 -1px``), and the two square their joined corners. Hover, focus
and pressed states belong to the button (the label is not a link here).

On the left, the label has the same margin of -1 px, so it starts 1 px outside of the wrapper and
overlaps nothing (measured). The Qt widget holds the label, so its box starts at 1 px of it, and the
capture has an outset of that pixel.

The sizes (#116): `ui mini labeled button` with a `ui mini button` in it, on each side, `mini` to
`massive`. The label has no size: it takes 1em of the pair.

Tier 4: a click on the button or on the label is a click on the pair, Tab reaches only the
button, and Enter activates it.
"""

from __future__ import annotations

from harness.component import (BrowserState, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)
from harness.components import button as _button

TEXT, LABEL = "Like", "2,048"
VARIANTS = {"default": "ui button", "primary": "ui primary button"}
COLOUR = "orange"       # a coloured label, for a notice (#114)
SIDES = {"right": "ui labeled button", "left": "ui left labeled button"}
OUTSET = 1


def _inner(side: str, cls: str, colour: str = "") -> str:
    label = f"ui basic {colour} label" if colour else "ui basic label"
    kids = [f'<button class="{cls}">{TEXT}</button>', f'<div class="{label}">{LABEL}</div>']
    return "".join(kids if side == "right" else reversed(kids))


def sized(cls: str, size: str) -> str:
    """The classes with the size after `ui`, as a page writes them (none for the usual size). The size
    goes on the pair, for the label, and on the button in it, whose own rule is in rem."""
    return cls if size == "medium" else cls.replace("ui ", f"ui {size} ", 1)


SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
MARKUP = "\n".join([*(f'<div class="{pair}">{_inner(side, cls, colour)}</div>'
                      for side, pair in SIDES.items() for cls in VARIANTS.values() for colour in ("", COLOUR)),
                    *(f'<div class="{sized(pair, size)}">{_inner(side, sized("ui button", size))}</div>'
                      for side, pair in SIDES.items() for size in SIZES)])
STATES = ("default", "hover", "focus", "active")
FORCED = {"hover": ("hover",), "focus": ("focus",), "active": ("hover", "active")}

# The label's own tokens are resolved in the label's scope, by the `label` row.
TOKEN_SPECS: tuple[TokenSpec, ...] = _button.TOKEN_SPECS


# -- mutations ---------------------------------------------------------------

def _overlap(px: int):
    def apply() -> str:
        from fomantic_qt import button
        old = button.LABEL_OVERLAP_PX
        button.LABEL_OVERLAP_PX = px
        return f"button.LABEL_OVERLAP_PX: {old} -> {px}"
    return apply


def _label_bigger() -> str:
    """The label has a font size of its own (18 px) instead of that of the button."""
    from fomantic_qt import label
    original = label.Label._set_font_size
    label.Label._set_font_size = lambda self, value: original(self, "18px")
    return "Label._set_font_size: the joined label has 18 px, not the font size of the button"


def _label_medium() -> str:
    from fomantic_qt import label
    original = label.Label._set_font_size
    label.Label._set_font_size = lambda self, value: original(self, "14px")
    return "Label._set_font_size: the label of each size has the usual 14 px"


def _all_corners_round() -> str:
    from fomantic_qt import button
    original = button.Button.set_corners
    button.Button.set_corners = lambda self, corners: original(self, (True,) * 4)
    return "Button.set_corners: the joined side of the button is round"


def _left_overlap() -> str:
    from fomantic_qt import button
    button.LabeledButton._overlap = lambda self: button.LABEL_OVERLAP_PX
    rects = button.LabeledButton._rects

    def moved(self):
        b, lab = rects(self)
        return (b.translated(-1, 0), lab) if self.label_side() == "left" else (b, lab)
    button.LabeledButton._rects = moved
    return "LabeledButton._rects: the left label overlaps the button by a pixel"


def _left_corners() -> str:
    from fomantic_qt import label
    original = label.Label.set_corners
    label.Label.set_corners = lambda self, corners: original(self, (False, True, True, False))
    return "Label.set_corners: the outer corners of a left label are square"


def _no_colour() -> str:
    from fomantic_qt import label
    original = label.Label.__init__
    label.Label.__init__ = lambda self, text="", colour=None, *a, **kw: original(self, text, None, *a, **kw)
    return "Label.__init__: the label of the pair has no colour"


def _label_clicks_ignored() -> str:
    from fomantic_qt import button
    button.LabeledButton.eventFilter = lambda self, obj, event: False
    return "LabeledButton.eventFilter: a click on the label does nothing"


MUTATIONS = (
    Mutation("token-colour", 1, _button.MUTATIONS[0].apply, "off-by-one colour"),
    Mutation("overlap", 2, _overlap(3), "the label overlaps the button by 3 px, not 1"),
    Mutation("label-size", 2, _label_bigger, "the label is a bigger label"),
    Mutation("label-one-size", 2, _label_medium, "the label does not follow the size of the pair"),
    Mutation("corners", 2, _all_corners_round, "the joined corners are round"),
    Mutation("left-overlap", 2, _left_overlap, "the left label overlaps the button too"),
    Mutation("left-corners", 2, _left_corners, "the left label has the corners of a right one"),
    Mutation("label-colour", 2, _no_colour, "the coloured label has the usual colours"),
    Mutation("duration", 3, _button._transition("background-color", "duration", "150ms")),
    Mutation("label-click", 4, _label_clicks_ignored),
)


def _rect(widget) -> dict:
    r = widget.geometry()
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def button_part(b) -> dict:
    """What a button of a pair declares, and its place in the pair."""
    from fomantic_qt._css import css_colour, fmt_px
    s = b.style_now()
    return {"rect": _rect(b), "style": {
        "color": css_colour(s.color), "backgroundColor": css_colour(s.background),
        "backgroundImage": "none", "borderTopWidth": "0px",
        "borderTopColor": css_colour(s.color),
        "borderTopLeftRadius": fmt_px(b.corner_radius(0)),
        "borderTopRightRadius": fmt_px(b.corner_radius(1)),
        "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
        "opacity": f"{s.opacity:g}"}}


class ButtonLabeledComponent(_button.ButtonComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        def spec(side: str, v: str, colour: str, states, size="medium") -> Specimen:
            name = "-".join(filter(None, ("lb", "left" if side == "left" else "", v, colour,
                                          "" if size == "medium" else size)))
            return Specimen(id=name, variant=f"{side}:{v}:{colour}:{size}", tag="div",
                            classes=sized(SIDES[side], size),
                            inner_html=_inner(side, sized(VARIANTS[v], size), colour), text=TEXT, states=states,
                            cell_px=80 if size == "massive" else None)
        return [*(spec(side, v, "", STATES) for side in SIDES for v in VARIANTS),
                *(spec(side, "default", COLOUR, ("default",)) for side in SIDES),
                *(spec(side, "default", "", STATES if size == "mini" else ("default",), size)
                  for side in SIDES for size in SIZES)]

    def browser_state(self, state: str) -> BrowserState:
        if state not in FORCED:
            return BrowserState()
        return BrowserState(force=((".button", FORCED[state]),))

    def probe_points_for(self, specimen_id, img, style):
        """The button's and the label's padding rows, the four corners (the joined ones are
        square), and the bottom edge of the label; never text. On both sides of the joint too."""
        left = "left" in specimen_id
        a, b = 0 if left else OUTSET, img.size[0] - 1 - OUTSET      # the first and the last column
        top, bottom = OUTSET, img.size[1] - 1 - OUTSET
        ends = {"label": a, "button": b} if left else {"label": b, "button": a}
        inward = 1 if left else -1
        usual = style["fontSize"] == "14px"
        joint = {f"joint-{x}": (x, 3 + OUTSET) for x in range(56, 60)} if left and usual else {}
        return {"button-bg": (ends["button"] - 4 * inward, 3 + OUTSET),
                "label-bg": (ends["label"] + 3 * inward, 3 + OUTSET), "corner-tl": (a, top),
                "corner-tr": (b, top), "corner-bl": (a, bottom), "corner-br": (b, bottom),
                "label-bottom": (ends["label"] + 7 * inward, bottom), **joint}

    def qt_tokens(self):
        from fomantic_qt.tokens import TOKENS
        return {t.name: TOKENS[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import LabeledButton
        side, variant, colour, size = specimen.variant.split(":")
        w = LabeledButton(TEXT, LABEL, variant, parent, label_side=side, label_colour=colour or None, size=size)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        super().qt_set_state(widget.button, state)

    def qt_state(self, widget):
        return widget.button.state()

    def qt_measure(self, widget):
        from fomantic_qt._css import css_colour, fmt_px
        from fomantic_qt.button import colour
        from fomantic_qt.tokens import TOKENS as T
        out = super().qt_measure(widget.button)
        # The wrapper itself: `.ui.labeled.button:not(.icon)` strips its background, padding and
        # shadow, and it keeps the button class's text colour and font.
        # (the wrapper is not the element a state is forced on, so its colour stays the button
        # class's resting one)
        out["style"].update(backgroundColor="rgba(0, 0, 0, 0)", boxShadow="none",
                            color=css_colour(colour(T["textColor"])),
                            paddingTop="0px", paddingRight="0px", paddingBottom="0px",
                            paddingLeft="0px", opacity="1")
        lb = widget.label_widget.style_now().box
        corners = widget.label_widget.corners
        if widget.label_rect().x() == 0:        # the pixel of the label's margin is outside of the wrapper
            out["box"] = {"x": OUTSET, "y": 0, "width": widget.width() - OUTSET, "height": widget.height()}

        out["parts"] = {
            "button": button_part(widget.button),
            "label": {"rect": _rect(widget.label_widget), "style": {
                "color": css_colour(lb.color), "backgroundColor": css_colour(lb.background),
                "backgroundImage": "none", "borderTopWidth": fmt_px(lb.border_width[0]),
                "borderTopColor": css_colour(lb.border_color),
                "borderTopLeftRadius": fmt_px(lb.radius) if corners[0] else "0px",
                "borderTopRightRadius": fmt_px(lb.radius) if corners[1] else "0px",
                "boxShadow": "none", "opacity": "1"}},
        }
        return out

    def qt_animations(self, widget):
        return super().qt_animations(widget.button)

    def qt_declared_transitions(self, widget):
        # the wrapper and the button inside it both carry `.ui.button`'s transition list
        own = super().qt_declared_transitions(widget.button)
        return [*own, *({**d, "part": "button"} for d in own)]

    def qt_frame_values(self, widget):
        return super().qt_frame_values(widget.button)

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        child = widget.button if part == "button" else widget.label_widget
        return child, child.rect().center()


COMPONENT = ButtonLabeledComponent(
    name="button-labeled",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted=SIDES,
    css=("reset", "site", "button", "label"),
    viewport=(400, 16 * 2 + (60 * (len(VARIANTS) + 1 + len(SIZES)) + 20) * len(SIDES)),
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=(Part("button", ".button"), Part("label", ".label")),
    scenario_parts={"button": ".button", "label": ".label"},
    transitions=(TransitionSample("lb-default", "hover"),),
    timing_specimen="lb-default",
    timing_parts=("button",),
    frame_values=(),
    mutations=MUTATIONS,
)

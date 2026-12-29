# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for a label between two buttons (#116): `ui labeled button` with a second
`ui button` after the label (``LabeledButton.add_button``).

Own markup (the markup policy in harness.component). Neither Fomantic's documentation nor its example
pages have two buttons in a labeled button. What button.css does with this markup is the reference: the
label's margin of -1 px at its left, no margin at its right, no gap. It squares the right corners of
**each** button and the left corners of the label. The page has to turn the corners of the second button
and to square the right corners of the label. These two inline styles are all that is not button.css.

`mini` and the usual size, with an icon alone and with a text, in the states default, hover, active
and disabled of each of the two buttons; the other sizes at rest. The icons' shapes are n/a.

Tier 4: each button counts its own clicks, and Tab goes from the left to the right.
"""

from __future__ import annotations

from harness.component import (BrowserState, Mutation, Observable, Part, Specimen, TokenSpec,
                               TransitionSample)
from harness.components import button as _button
from harness.components import button_labeled as _labeled

LABEL = "1/3"
KINDS = {"icon": ("ui icon button", '<i class="chevron left icon"></i>', '<i class="chevron right icon"></i>'),
         "text": ("ui button", "Back", "Next"), "primary": ("ui primary button", "Back", "Next")}
SIZES = ("mini", "medium", "tiny", "small", "large", "big", "huge", "massive")
R = "0.28571429rem"         # `.ui.button { border-radius }`
FORCED = {"hover": ("hover",), "active": ("hover", "active")}
STATES = ("default", *(f"{state}-{which}" for which in ("first", "second") for state in (*FORCED, "disabled")))
SELECTORS = {"first": ".button:first-child", "second": ".label + .button"}


def _inner(kind: str, size: str) -> str:
    cls, first, second = KINDS[kind]
    cls = _labeled.sized(cls, size)
    return (f'<button class="{cls}">{first}</button>'
            f'<div class="ui basic label" style="border-radius: 0">{LABEL}</div>'
            f'<button class="{cls}" style="border-radius: 0 {R} {R} 0">{second}</button>')


ROWS = [*((kind, size, STATES) for size in ("mini", "medium") for kind in ("icon", "text")),
        ("primary", "mini", ("default",)), *(("icon", size, ("default",)) for size in SIZES[2:])]
MARKUP = "\n".join(f'<div class="{_labeled.sized("ui labeled button", size)}">{_inner(kind, size)}</div>'
                   for kind, size, _states in ROWS)
TOKEN_SPECS: tuple[TokenSpec, ...] = _button.TOKEN_SPECS


# -- mutations ---------------------------------------------------------------

def _second_apart() -> str:
    from fomantic_qt import button
    rects = button.LabeledButton._rects

    def moved(self):
        b, lab, *second = rects(self)
        return (b, lab, *(r.translated(-2, 0) for r in second))
    button.LabeledButton._rects = moved
    return "LabeledButton._rects: the label covers two pixels of the second button"


def _same_corners() -> str:
    from fomantic_qt import button
    original = button.LabeledButton.add_button

    def add(self, *a, **kw):
        new = original(self, *a, **kw)
        new.set_corners(self.button.corners)
        return new
    button.LabeledButton.add_button = add
    return "LabeledButton.add_button: the second button has the corners of the first"


def _label_keeps_corners() -> str:
    from fomantic_qt import button
    original = button.LabeledButton.add_button

    def add(self, *a, **kw):
        before = self.label_widget.corners
        new = original(self, *a, **kw)
        self.label_widget.set_corners(before)
        return new
    button.LabeledButton.add_button = add
    return "LabeledButton.add_button: the label keeps its round corners"


def _second_is_medium() -> str:
    from fomantic_qt import button
    original = button.LabeledButton.add_button

    def add(self, *a, **kw):
        size, self.size_name = self.size_name, "medium"
        try:
            return original(self, *a, **kw)
        finally:
            self.size_name = size
    button.LabeledButton.add_button = add
    return "LabeledButton.add_button: the second button has the usual size"


def _one_signal() -> str:
    from fomantic_qt import button
    original = button.LabeledButton.add_button

    def add(self, *a, **kw):
        new = original(self, *a, **kw)
        new.clicked.connect(self.clicked)
        return new
    button.LabeledButton.add_button = add
    return "LabeledButton.add_button: a click on the second button is one on the first too"


MUTATIONS = (
    Mutation("token-colour", 1, _button.MUTATIONS[0].apply, "off-by-one colour"),
    Mutation("second-join", 2, _second_apart, "the join at the right is not that of the CSS"),
    Mutation("second-corners", 2, _same_corners, "the second button is round at the label"),
    Mutation("label-corners", 2, _label_keeps_corners, "the label is round between the buttons"),
    Mutation("second-size", 2, _second_is_medium, "the size does not reach the second button"),
    Mutation("duration", 3, _button._transition("background-color", "duration", "150ms")),
    Mutation("one-signal", 4, _one_signal),
)


class ButtonLabeledTwoComponent(_labeled.ButtonLabeledComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(id=f"lb2-{kind}-{size}", variant=f"{kind}:{size}", tag="div",
                         classes=_labeled.sized("ui labeled button", size), inner_html=_inner(kind, size),
                         text=LABEL, states=states, cell_px=80 if size == "massive" else None)
                for kind, size, states in ROWS]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        name, which = state.split("-")
        selector = SELECTORS[which]
        if name == "disabled":
            button = f"el.querySelector('{selector}').classList"
            return BrowserState(enter_js=f"{button}.add('disabled');", leave_js=f"{button}.remove('disabled');")
        return BrowserState(force=((selector, FORCED[name]),))

    def probe_points_for(self, specimen_id, img, style):
        """The padding row of each part, the four outer corners, and each pixel round the two joins; never
        text. The joins are looked for in the image: the outermost pixels of the label's white in that
        row."""
        w, h = img.size
        y, a, b, bottom = 3 + _labeled.OUTSET, _labeled.OUTSET, w - 1 - _labeled.OUTSET, h - 1 - _labeled.OUTSET
        white = [x for x in range(a + 4, b - 3) if min(img.getpixel((x, y))[:3]) >= 254]
        pts = {"first-bg": (a + 4, y), "second-bg": (b - 4, y), "corner-tl": (a, a), "corner-tr": (b, a),
               "corner-bl": (a, bottom), "corner-br": (b, bottom)}
        if white:       # (without a label the rows of the browser's joins have no partner, and fail)
            left, right = white[0], white[-1]
            pts.update({"label-bg": (left + 2, y), "label-top": (left + 2, a), "label-bottom": (left + 2, bottom),
                        "join-left-line": (left - 1, y), "join-left-button": (left - 2, y),
                        "join-right-line": (right + 1, y), "join-right-button": (right + 2, y)})
        return pts

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import LabeledButton
        kind, size = specimen.variant.split(":")
        alone, variant = kind == "icon", "primary" if kind == "primary" else "default"
        w = LabeledButton("" if alone else "Back", LABEL, variant, parent, size=size,
                          icon="chevron left" if alone else None)
        w.add_button("" if alone else "Next", variant, icon="chevron right" if alone else None)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        if state == "default":
            return
        name, which = state.split("-")
        target = widget.button if which == "first" else widget.second_button
        if name == "disabled":
            target.setEnabled(False)
        else:
            _button.ButtonComponent.qt_set_state(self, target, name)

    def qt_state(self, widget):
        for which, b in (("first", widget.button), ("second", widget.second_button)):
            if b.state() in (*FORCED, "disabled"):
                return f"{b.state()}-{which}"
        return "default"

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        out = super().qt_measure(widget)
        out["parts"]["second"] = _labeled.button_part(widget.second_button)
        for name, b in (("first-icon", widget.button), ("second-icon", widget.second_button)):
            if b.icon_name() is None:
                continue
            r, at = b.icon_rect(), b.geometry()
            out["parts"][name] = {
                "rect": {"x": at.x() + r.x(), "y": r.y(), "width": r.width(), "height": r.height()},
                "style": plain_part({"color": css_colour(b.style_now().color), "opacity": f"{b.icon_opacity():g}",
                                     "fontSize": fmt_px(b._em("medium"))})}
        return out

    def qt_animations(self, widget):
        return [t.anim for b in (widget.button, widget.second_button) for t in b.tracks()]

    def qt_part_at(self, widget, part):
        child = {"button": widget.button, "label": widget.label_widget, "second": widget.second_button}[part]
        return child, child.rect().center()

    def qt_activated(self, widget):
        """Each click on one of the three parts, as the browser counts them on the pair: the first
        button and the label have the signal of the pair, the second button has its own."""
        return _Both(widget)

    def qt_focused_part(self, widget):
        for name, b in (("first", widget.button), ("second", widget.second_button)):
            if b.hasFocus():
                return name
        return None


class _Both:
    def __init__(self, widget):
        self._signals = widget.clicked, widget.second_button.clicked

    def connect(self, slot):
        for signal in self._signals:
            signal.connect(slot)


ICON = dict(kind="icon", declared=("fontSize",))
COMPONENT = ButtonLabeledTwoComponent(
    name="button-labeled-two",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted={"pair": "ui labeled button"},
    css=("reset", "site", "button", "label", "icon"),
    viewport=(400, 16 * 2 + 60 * len(ROWS) + 20),
    capture_outset=_labeled.OUTSET,
    token_specs=TOKEN_SPECS,
    parts=(Part("button", SELECTORS["first"]), Part("label", ".label"), Part("second", SELECTORS["second"]),
           # (`i`: a button with an icon alone has the class `icon` too)
           Part("first-icon", f"{SELECTORS['first']} > i.icon", **ICON),
           Part("second-icon", f"{SELECTORS['second']} > i.icon", **ICON)),
    scenario_parts={"button": SELECTORS["first"], "label": ".label", "second": SELECTORS["second"]},
    transitions=(TransitionSample("lb2-text-mini", "hover-first"),),
    timing_specimen="lb2-text-mini",
    timing_parts=("button",),
    frame_values=(),
    observables=(Observable(
        "focused_part", qt="qt_focused_part",
        js="el.querySelector('.button:first-child') === document.activeElement ? 'first'"
           " : el.querySelector('.label + .button') === document.activeElement ? 'second' : null"),),
    mutations=MUTATIONS,
)

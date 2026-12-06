# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.dimmer` on a `.ui.segment` (Fomantic's dimmer and
transition modules).

Every specimen is a segment with a line of text and a dimmer (black, and
inverted) holding a `.content` line; the dimmer module is initialised on it with
``on: 'hover'`` (the module's documented hover trigger). The segment is the
specimen root; the dimmer and its content are parts. States: ``inactive`` (the
dimmer is `display: none`) and ``active`` (``dimmer('show')`` and the fade
finished). Tier 3 samples the 500 ms fade in, tier 4 the hover trigger and the
module's rule that a new fade first completes the one in flight.

The page dimmer behind a modal is the modal component's (harness.components.modal
compares its colour, padding and 500 ms fade); this component owns `dimmer.variables`.

Markup is this module's own (the markup policy in harness.component). While the
dimmer is `display: none` the browser reports zero rects for its parts at the
page origin (``getBoundingClientRect`` of a hidden element); the Qt side reports
the same.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

OUTSET = 4
PAGE_PAD = 16
VIEWPORT_W = 400
TEXT = "Dimmable content"
CONTENT = "Loading"
VARIANTS = {  # variant -> (segment classes, dimmer classes, Qt kwargs)
    "default": ("ui segment", "ui dimmer", {"inverted": False}),
    "inverted": ("ui dimmable segment", "ui inverted dimmer", {"inverted": True}),
}
MARKUP = "\n".join(
    f'<div class="{seg}">{TEXT}<div class="{dim}"><div class="content">{CONTENT}</div></div></div>'
    for seg, dim, _ in VARIANTS.values())

PADDING = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("backgroundColor", "colour"),
    TokenSpec("invertedBackgroundColor", "colour"),
    TokenSpec("lineHeight", "number"),
    TokenSpec("padding", "length"),
    TokenSpec("duration", "duration"),
    TokenSpec("textColor", "colour"),
    TokenSpec("invertedTextColor", "colour"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import dimmer
        old = dimmer.TOKENS[name]
        dimmer.TOKENS[name] = value
        return f"dimmer.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _setting(key: str, value):
    def apply() -> str:
        from fomantic_qt import dimmer
        old, dimmer.SETTINGS[key] = dimmer.SETTINGS[key], value
        return f"dimmer.SETTINGS[{key!r}]: {old} -> {value}"
    return apply


def _inverted_content_stays_white() -> str:
    """A cascade bug no token reveals: `.inverted.dimmer > .content` keeps its white."""
    from fomantic_qt import dimmer
    dimmer.Dimmer.content_colour = lambda self: dimmer.colour(dimmer.TOKENS["textColor"])
    return "Dimmer.content_colour: an inverted dimmer's content is white"


def _covers_the_border() -> str:
    """Declared values right, painting wrong: the dimmer covers the border, not the padding box."""
    from fomantic_qt import dimmer

    def place(self):
        self.dimmer.set_area(self.box_rect())
    dimmer.DimmableSegment._place = place
    return "DimmableSegment._place: the dimmer covers the border box"


def _fade_out_ignored_while_in() -> str:
    """The dimmer module's `complete previous early`, dropped: a hide during the fade in is lost."""
    from fomantic_qt import dimmer
    original = dimmer.Dimmer.hide_dimmer

    def hide(self):
        if self._phase == "in":
            return
        original(self)
    dimmer.Dimmer.hide_dimmer = hide
    return "Dimmer.hide_dimmer: ignored while the fade in is running"


def _hover_never_hides() -> str:
    from fomantic_qt import dimmer
    dimmer.Dimmer.hide_dimmer = lambda self: None
    return "Dimmer.hide_dimmer: does nothing (the pointer leaving keeps it dimmed)"


MUTATIONS = (
    Mutation("token-inverted-colour", 1, _token("invertedBackgroundColor",
                                                "rgba(255, 255, 255, 0.86)"),
             "off-by-one alpha in the token table"),
    Mutation("padding", 2, _token("padding", "15px"),
             "the dimmer's declared padding (and the content's centring box)"),
    Mutation("inverted-content", 2, _inverted_content_stays_white,
             "a cascade bug no token reveals"),
    Mutation("covers-border", 2, _covers_the_border,
             "declared values right, painting wrong: the 1 px border pixel is dimmed"),
    Mutation("duration", 3, _token("duration", "400ms"),
             "the fade runs 400 ms instead of 500 ms"),
    Mutation("easing", 3, _setting("easing", "linear"),
             "the fade is linear between its keyframes instead of `ease`"),
    Mutation("complete-first", 4, _fade_out_ignored_while_in,
             "a hide during the fade in is lost instead of completing it first"),
    Mutation("hover-hide", 4, _hover_never_hides, "leaving the segment never fades the dimmer out"),
)


class DimmerComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"dimmer-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=TEXT, states=("inactive", "active"))
                for v, el in found.items()]

    def browser_state(self, state):
        if state != "active":
            return BrowserState()
        return BrowserState(
            enter_js="$(el).dimmer('show');",
            # Hide, then complete the fade out at once, so the next show finds the dimmer
            # hidden (not mid-way out, where it would complete it first).
            leave_js="$(el).dimmer('hide'); $(el).find('> .ui.dimmer').transition('complete');")

    def probe_points(self, img, style):
        """Flat colours only: the padding strip left of the text and above it, on the right,
        and the border pixel (which the dimmer must not cover); never text."""
        o = OUTSET
        w, h = img.size[0] - 2 * o, img.size[1] - 2 * o
        return {"pad-left": (o + 8, o + h // 2), "pad-top": (o + w // 3, o + 3),
                "pad-right": (o + w - 8, o + h // 2), "pad-bottom": (o + w // 3, o + h - 4),
                "border-left": (o, o + h // 2), "border-top": (o + w // 2, o),
                "outside": (o - 2, o + h // 2)}

    def qt_tokens(self):
        from fomantic_qt.dimmer import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.dimmer import DimmableSegment
        _, _, kw = VARIANTS[specimen.variant]
        w = DimmableSegment(TEXT, CONTENT, width=VIEWPORT_W - 2 * PAGE_PAD, on="hover",
                            parent=parent, **kw)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        if state == "active":
            widget.dimmer.show_dimmer()

    def qt_state(self, widget):
        return widget.dimmer.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        s = widget.style_now()
        d = widget.dimmer
        g = widget.geometry()
        # display: none: the browser's rect is all zeros, i.e. the page origin, which relative
        # to the root is (-root.x, -root.y); the root sits at the widget's position in the page
        # in the browser (the Qt border box is offset by the segment's outset margin).
        box = widget.box_rect()
        zero = {"x": box.x() - g.x(), "y": box.y() - g.y(), "width": 0, "height": 0}
        shown = d.phase() != "hidden"
        dr = widget.dimmer_rect()
        cr = d.content_rect()
        pad = fmt_px(d.padding())
        r = fmt_px(s.box.radius)
        parts = {
            "dimmer": {"rect": ({"x": dr.x(), "y": dr.y(), "width": dr.width(),
                                 "height": dr.height()} if shown else zero),
                       "style": plain_part({
                           "color": css_colour(s.box.color),
                           "backgroundColor": css_colour(d.background()),
                           "borderTopLeftRadius": r, "borderTopRightRadius": r,
                           "opacity": f"{d.opacity():g}", **{k: pad for k in PADDING}})},
            "content": {"rect": ({"x": dr.x() + cr.x(), "y": dr.y() + cr.y(),
                                  "width": cr.width(), "height": cr.height()} if shown else zero),
                        "style": plain_part({
                            "color": css_colour(d.content_colour()), "fontSize": "14px",
                            "lineHeight": fmt_px(d.line_height())})},
        }
        return {"style": {**s.box.css(), **s.box.border_css()}, "parts": parts,
                "box": widget.box_dict()}

    def qt_animations(self, widget):
        return widget.dimmer.animations()

    def qt_declared_transitions(self, widget):
        # The dimmer's own `transition: all 0.5s linear` is not what fades it (the transition
        # module's keyframes are, sampled in tier 3) and the port has no counterpart for it.
        return []

    def qt_frame_parts(self, widget):
        return widget.dimmer.frame_parts()

    def qt_activated(self, widget):
        return widget.clicked

    def qt_phase(self, widget):
        return widget.dimmer.phase()

    def qt_dimmed(self, widget):
        return widget.dimmer.dimmed()


COMPONENT = DimmerComponent(
    name="dimmer",
    fomantic_type="module",
    fomantic_name="dimmer",
    markup=MARKUP,
    wanted={v: seg for v, (seg, _, _) in VARIANTS.items()},
    css=("reset", "site", "segment", "dimmer", "transition"),
    scripts=("transition", "dimmer"),
    init_js="$.fn.transition.settings.useFailSafe = false;\n" + "\n".join(
        f"$('#dimmer-{v}').dimmer({{on: 'hover'}});" for v in VARIANTS),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 90 * len(VARIANTS)),
    cell_px=90,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("dimmer", ".ui.dimmer", declared=(*PADDING, "opacity")),
        Part("content", ".ui.dimmer > .content", declared=("fontSize", "lineHeight")),
    ),
    declared_extra=BORDERS,
    capture_outset=OUTSET,
    transitions=tuple(TransitionSample(f"dimmer-{v}", "active") for v in VARIANTS),
    timing_specimen="dimmer-default",
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const d = el.querySelector(':scope > .ui.dimmer');
          if (getComputedStyle(d).display === 'none') return 'hidden';
          if (d.classList.contains('in')) return 'in';
          if (d.classList.contains('out')) return 'out';
          return 'shown'; })()"""),
        Observable("dimmed", qt="qt_dimmed", js="el.classList.contains('dimmed')"),
    ),
    mutations=MUTATIONS,
)

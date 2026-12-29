# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.loading.button`: the default, primary and basic buttons while they
load: the text goes transparent and a ring (`::before`, 1.28571429em, a 0.2em border) with a quarter
arc (`::after`) turning once every 0.6 s takes its place.

Own markup (the markup policy in harness.component): the example page's `ui loading button`
plus the primary and basic ones. The reference page loads loader.css too, which owns the
`loader` keyframes the arc uses. The arc turns forever, so static captures hold it at time 0 (the
same on both sides) and tier 3 seeks it to absolute times; tier 2 reads both rings at 720 angles.

Tier 4: Fomantic's loading button is still a native <button> (`pointer-events: auto`, not
disabled): clicks and Space still activate it, and the page decides what to do.
"""

from __future__ import annotations

from harness.component import (Mutation, Part, RingProbe, Specimen, TokenSpec,
                               TransitionSample)
from harness.components import button as _button
from harness.components.loader import _matrix

TEXT = "Loading"
# variant -> class list
VARIANTS = {"default": "ui loading button", "primary": "ui primary loading button",
            "basic": "ui basic loading button",
            # the ends of the sizes (#116); the ring needs a dark background to be read all round
            "mini": "ui mini primary loading button", "massive": "ui massive primary loading button"}
MARKUP = "\n".join(f'<button class="{cls}">{TEXT}</button>' for cls in VARIANTS.values())
STATES = ("default", "hover")
CIRCULAR = "7000px"        # @circularRadius (500rem), clamped to a circle

_EXTRA = (
    TokenSpec("loaderSize", "length"),
    TokenSpec("loaderLineWidth", "length"),
    TokenSpec("loaderSpeed", "duration"),
    TokenSpec("invertedLoaderFillColor", "colour"),
    TokenSpec("invertedLoaderLineColor", "colour"),
    TokenSpec("loaderFillColor", "colour"),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = (*_button.TOKEN_SPECS, *_EXTRA)


# -- mutations ---------------------------------------------------------------

def _extra(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import button
        old = button.EXTRA_TOKENS[name]
        button.EXTRA_TOKENS[name] = value
        return f"button.EXTRA_TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _arc_wider() -> str:
    from fomantic_qt import button
    button.ARC_SPAN_DEGREES = 130.0
    return "button.ARC_SPAN_DEGREES: 90 -> 130"


def _basic_keeps_default_ring() -> str:
    """A cascade bug no token reveals: `.ui.basic.loading.button` keeps the default's darker ring."""
    from fomantic_qt import button
    original = button.Button.loading_colours

    def loading_colours(self):
        variant, self.variant = self.variant, "default"
        try:
            return original(self)
        finally:
            self.variant = variant
    button.Button.loading_colours = loading_colours
    return "Button.loading_colours: a basic button's ring is the default's"


def _unfloored_border() -> str:
    from fomantic_qt import button
    button.Button.loader_border = lambda self: button._ex("loaderLineWidth")
    return "Button.loader_border: the 0.2em border is painted 2.8 px, Chromium floors it to 2 px"


def _text_still_painted() -> str:
    from fomantic_qt import button
    original = button.Button.paintEvent

    def paint(self, event):
        was, self._loading = self._loading, False
        try:
            original(self, event)
        finally:
            self._loading = was
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        self._paint_spinner(p)
        p.end()
    button.Button.paintEvent = paint
    return "Button.paintEvent: the text is painted under the spinner"


def _counter_clockwise() -> str:
    from fomantic_qt import button
    button.Button.spinner_rotation = lambda self: -360.0 * self.spinner_turn()
    return "Button.spinner_rotation: anticlockwise"


def _loading_swallows_clicks() -> str:
    from fomantic_qt import button
    button.Button.hitButton = lambda self, pos: not self.is_loading()
    return "Button.hitButton: a loading button ignores the pointer"


MUTATIONS = (
    Mutation("token-ring", 1, _extra("invertedLoaderFillColor", "rgba(0, 0, 0, 0.16)"),
             "off-by-one alpha in the token table"),
    Mutation("ring-size", 2, _extra("loaderSize", "22px"), "a 22 px ring, not 18 px"),
    Mutation("basic-ring", 2, _basic_keeps_default_ring),
    Mutation("border-floor", 2, _unfloored_border,
             "declared and painted 0.2em (2.8 px) where Chromium paints 2 px"),
    Mutation("arc-extent", 2, _arc_wider, "the arc spans 130 degrees, not the top border's 90"),
    Mutation("text", 2, _text_still_painted, "the text shows through the spinner"),
    Mutation("speed", 3, _extra("loaderSpeed", "500ms"), "a turn takes 0.5 s, not 0.6 s"),
    Mutation("direction", 3, _counter_clockwise, "the arc turns the wrong way"),
    Mutation("pointer", 4, _loading_swallows_clicks),
)


class ButtonLoadingComponent(_button.ButtonComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(id=f"btnl-{v}", variant=v, tag="button", classes=cls, inner_html=TEXT,
                         text=TEXT, states=STATES, cell_px=80 if v == "massive" else None)
                for v, cls in VARIANTS.items()]

    def probe_points(self, img, style):
        """Padding-area background, two edge midpoints, and the compass points of the band: the
        pixel on its inner side, where Chromium and Qt both paint it fully (at time 0 the arc
        is centred on the top)."""
        pts = super().probe_points(img, style)
        w, h = img.size
        cx, cy, radius, band = _ring(w, h, style)
        if style["fontSize"] != "14px":     # not on whole pixels: `ring_probes_for` reads these all round
            return pts
        r_in = radius - band
        pts.update({"ring-top": (int(cx), int(cy - r_in) - 1), "ring-bottom": (int(cx), int(cy + r_in)),
                    "ring-left": (int(cx - r_in) - 1, int(cy)), "ring-right": (int(cx + r_in), int(cy))})
        return pts

    def ring_probes_for(self, specimen_id, scale, img, style, state="default"):
        """The ring read all round: the track over what the arc leaves, the arc over a quarter."""
        v = specimen_id.removeprefix("btnl-")
        basic = v == "basic"
        if basic or (v == "default" and state == "default"):
            # The scan needs the arc to be farther from the background than the track is. On a
            # basic button the white arc IS the background; over the resting grey it is closer
            # than the track. The compass-point probes of `probe_points` read these.
            return ()
        w, h = img.size[0] / scale, img.size[1] / scale
        cx, cy, radius, band = _ring(w, h, style)
        return (RingProbe("loading", cx * scale, cy * scale, (radius - band / 2) * scale,
                          track="rgba(0, 0, 0, 0.15)",
                          arc="rgb(255, 255, 255)"),)

    def qt_tokens(self):
        from fomantic_qt.button import EXTRA_TOKENS
        from fomantic_qt.tokens import TOKENS
        merged = {**TOKENS, **EXTRA_TOKENS}
        return {t.name: merged[t.name] for t in TOKEN_SPECS}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.button import Button
        v = specimen.variant
        b = Button(specimen.text, "primary", parent, size=v) if v in ("mini", "massive") else \
            Button(specimen.text, v, parent)
        b.set_loading(True)
        b.resize(b.sizeHint())
        return b

    def qt_animations(self, widget):
        return [*super().qt_animations(widget), widget.spinner_animation()]

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        out = super().qt_measure(widget)
        track, arc = widget.loading_colours()
        bw = fmt_px(widget.loader_border())
        size = fmt_px(widget.spinner_ring().width())
        sheet = {"borderTopLeftRadius": CIRCULAR, "borderTopRightRadius": CIRCULAR,
                 "borderTopWidth": bw, "width": size, "height": size}
        out["style"]["color"] = "rgba(0, 0, 0, 0)"        # `color: transparent`
        out["parts"] = {
            "track": {"style": plain_part({**sheet, "color": "rgba(0, 0, 0, 0)",
                                           "borderTopColor": css_colour(track)})},
            "arc": {"style": plain_part({**sheet, "color": css_colour(arc),
                                         "borderTopColor": css_colour(arc),
                                         "transform": _matrix(widget.spinner_rotation())})},
        }
        return out

    def qt_declared_transitions(self, widget):
        from fomantic_qt.button import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        return {}

    def qt_frame_parts(self, widget):
        return {"arc": {"transform": _matrix(widget.spinner_rotation())}}


def _ring(w: float, h: float, style) -> tuple[float, float, float, float]:
    """The ring in the capture: its centre, which is the middle of the button (`top: 50%; left: 50%`), its
    outer radius (half of 1.28571429em) and the width of its band (0.2em, which Chromium floors)."""
    from fomantic_qt._snap import snap_edge
    from harness.values import parse_px
    em = parse_px(style["fontSize"])
    size = round(1.28571429 * em, 4)
    left, top = (w - size) / 2, (h - size) / 2
    x0, y0 = snap_edge(left), snap_edge(top)
    x1, y1 = snap_edge(left + size), snap_edge(top + size)
    return x0 + (x1 - x0) / 2, y0 + (y1 - y0) / 2, (x1 - x0) / 2, float(int(0.2 * em))


COMPONENT = ButtonLoadingComponent(
    name="button-loading",
    fomantic_type="element",
    fomantic_name="button",
    markup=MARKUP,
    wanted=VARIANTS,
    css=("reset", "site", "button", "loader"),
    viewport=(400, 16 * 2 + 60 * len(VARIANTS) + 20),
    token_specs=TOKEN_SPECS,
    parts=(
        Part("track", "", pseudo="::before", declared=("borderTopWidth",),
             measured=("width", "height")),
        Part("arc", "", pseudo="::after", declared=("transform",),
             measured=("width", "height")),
    ),
    transitions=(TransitionSample("btnl-default", "default"),
                 TransitionSample("btnl-default", "hover")),
    timing_specimen="btnl-default",
    frame_values=(),
    mutations=MUTATIONS,
)

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.loader`: the default loader, a text loader, an inline
loader, seven more sizes, and a loader inside a black and an inverted dimmer.

Every specimen is a 100 x 100 px `position: relative` wrapper (the loader is
absolutely positioned at `top: 50%; left: 50%` of its container) holding the
loader, or, for the two dimmer specimens, an `.ui.active.dimmer` holding it; the
wrapper is the specimen root and the loader, its ring (`::before`), its arc
(`::after`) and the dimmer are parts.

The loader rotates forever, so static captures hold it at time 0 (the same on both
sides) and tier 3 seeks the rotation to five absolute times of the 0.6 s turn
(0, 150, 300, 450, 600 ms: the arc at the top, right, bottom, left and the top
again); pixel probes sit on the ring's centre line at the four compass points
and at 30, 60 and -60 degrees, so the arc's angle, its extent and its direction
are all seen. A loader has no CSS transition, so declared timing has nothing to
compare (the rotation is compared through its sampled frames).

Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

import math

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from harness.component import (Component, Mutation, Part, RingProbe, Specimen, TokenSpec,
                               TransitionSample)

SCENE = 100          # the wrapper's width and height
CELL = 110
PAGE_PAD = 16
VIEWPORT_W = 2 * PAGE_PAD + SCENE
# A text loader sits on whole pixels only when its width and height are even (it is centred
# with `translate(-50%, -50%)`, and Chromium resamples an element moved by half a pixel: its
# edges blur, which no specification states). "Saving" is 40 px wide (a shrink-to-fit width
# is capped at the 50 px left of `left: 50%`, so a longer text would wrap), and the wrapper's
# `line-height: 21px` makes the loader 43 + 21 = 64 px tall (the default 20 px line gives 63).
TEXT = "Saving"
TEXT_LINE_HEIGHT = 21.0
SIZE_NAMES = ("mini", "tiny", "small", "large", "big", "huge", "massive")

# variant -> (class list of the extracted element, Qt kwargs)
VARIANTS: dict[str, tuple[str, dict]] = {
    "default": ("ui active loader", {}),
    "text": ("ui active text loader", {"text": TEXT, "line_height": TEXT_LINE_HEIGHT}),
    "inline": ("ui active inline loader", {"inline": True}),
    **{s: (f"ui active {s} loader", {"size": s}) for s in SIZE_NAMES},
    "dimmer": ("ui active dimmer", {"dimmer": "dimmer"}),
    "inverted-dimmer": ("ui active inverted dimmer", {"dimmer": "inverted-dimmer"}),
}


def _element(variant: str) -> str:
    cls = VARIANTS[variant][0]
    if variant == "text":
        return f'<div class="{cls}">{TEXT}</div>'
    if variant.endswith("dimmer"):
        return f'<div class="{cls}"><div class="ui loader"></div></div>'
    return f'<div class="{cls}"></div>'


MARKUP = "\n".join(_element(v) for v in VARIANTS)

PADDING = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("loaderSpeed", "duration"),
    TokenSpec("loaderLineWidth", "length"),
    TokenSpec("loaderFillColor", "colour"),
    TokenSpec("invertedLoaderFillColor", "colour"),
    TokenSpec("loaderTextColor", "colour"),
    TokenSpec("invertedLoaderTextColor", "colour"),
    TokenSpec("circularRadius", "length"),
    TokenSpec("textDistance", "length"),
    *(TokenSpec(s, "length") for s in ("mini", "tiny", "small", "medium", "large", "big",
                                       "huge", "massive")),
    *(TokenSpec(f"{s}FontSize", "length") for s in ("mini", "tiny", "small", "medium", "large",
                                                    "big", "huge", "massive")),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import loader
        old = loader.TOKENS[name]
        loader.TOKENS[name] = value
        return f"loader.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _arc_wider() -> str:
    """Declared values right, painting wrong: the arc spans 120 degrees, not the top border's 90."""
    from fomantic_qt import loader
    loader.ARC_SPAN_DEGREES = 120.0
    return "loader.ARC_SPAN_DEGREES: 90 -> 120"


def _counter_clockwise() -> str:
    from fomantic_qt import loader
    loader.rotation = lambda t: -360.0 * t
    return "loader.rotation: anticlockwise"


def _unfloored_border() -> str:
    """The border is painted 0.2em (2.8 px) wide, where Chromium floors it to 2 px."""
    from fomantic_qt import loader
    loader.border_width = lambda size: loader.px(loader.TOKENS["loaderLineWidth"]) \
        / loader.px(loader.TOKENS["emSize"]) * loader.px(loader.TOKENS[f"{size}FontSize"])
    return "loader.border_width: 0.2em unfloored"


def _inverted_dimmer_keeps_white() -> str:
    """A cascade bug no token reveals: `.ui.inverted.dimmer > .ui.loader` keeps the black dimmer's colour."""
    from fomantic_qt import loader
    original = loader.colours

    def colours(context):
        return original("dimmer" if context == "inverted-dimmer" else context)
    loader.colours = colours
    return "loader.colours: an inverted dimmer's loader is white"


def _text_gap() -> str:
    return _token("textDistance", "12px")()


MUTATIONS = (
    Mutation("token-fill", 1, _token("loaderFillColor", "rgba(0, 0, 0, 0.11)"),
             "off-by-one alpha in the token table"),
    Mutation("size", 2, _token("medium", "34px"), "the default loader is 34 px, not 32 px"),
    Mutation("text-gap", 2, _text_gap, "the text sits a pixel lower"),
    Mutation("border-floor", 2, _unfloored_border,
             "declared border width 2.8 px where Chromium paints (and reports) 2 px"),
    Mutation("inverted-colour", 2, _inverted_dimmer_keeps_white,
             "a cascade bug no token reveals"),
    Mutation("arc-extent", 2, _arc_wider, "only the pixels at 60 degrees can see it"),
    Mutation("speed", 3, _token("loaderSpeed", "500ms"), "a turn takes 0.5 s, not 0.6 s"),
    Mutation("direction", 3, _counter_clockwise, "the arc turns the wrong way"),
)


def scene_size(variant: str) -> tuple[int, int]:
    return (SCENE, SCENE)


def scene_style(variant: str) -> str:
    w, h = scene_size(variant)
    extra = f";line-height:{TEXT_LINE_HEIGHT:g}px" if variant == "text" else ""
    return f"position:relative;width:{w}px;height:{h}px{extra}"


def geometry(variant: str):
    """(centre x, centre y, outer radius, border width) of the ring in the wrapper's px, from the
    library's layout."""
    from fomantic_qt import loader
    kw = VARIANTS[variant][1]
    size = kw.get("size", "medium")
    lay = loader.layout(size, kw.get("text", ""), kw.get("line_height"))
    w, h = scene_size(variant)
    inline = bool(kw.get("inline"))
    _, (x0, y0) = loader.origin(lay, w, h, inline)
    r = loader.ring_box(lay, x0, y0, inline)
    return (r.center().x(), r.center().y(), r.width() / 2, loader.border_width(size))


class LoaderComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for v, el in found.items():
            inner = f'<{el.tag} class="{self.wanted[v]}">{el.inner_html}</{el.tag}>'
            out.append(Specimen(
                id=f"loader-{v}", variant=v, tag="div", classes="", inner_html=inner, text="",
                states=("default",),
                attrs={"style": scene_style(v)}))
        return out

    def probe_points_for(self, specimen_id, img, style):
        v = specimen_id.removeprefix("loader-")
        cx, cy, radius, bw = geometry(v)
        # At the compass points, the first pixel cell lying wholly inside the ring (a cell that
        # touches an edge differs by how Skia and Qt anti-alias a curve, which no specification
        # states); on the centre line at 30, 60 and -60 degrees, for rings big enough that the
        # curve's anti-aliasing stays a small part of the cell.
        pts = {"top": (math.floor(cx), math.floor(cy - radius + bw) - 1),
               "bottom": (math.floor(cx), math.ceil(cy + radius - bw)),
               "left": (math.floor(cx - radius + bw) - 1, math.floor(cy)),
               "right": (math.ceil(cx + radius - bw), math.floor(cy))}
        if radius >= 12:
            r = radius - bw / 2
            for name, deg in (("a30", 30), ("a60", 60), ("a-60", -60)):
                a = math.radians(deg)
                pts[name] = (math.floor(cx + r * math.sin(a)), math.floor(cy - r * math.cos(a)))
        pts["centre"] = (math.floor(cx), math.floor(cy))
        pts["outside"] = (math.floor(cx + radius + 3), math.floor(cy))
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("loader probes depend on the specimen: probe_points_for")

    def ring_probes_for(self, specimen_id, scale, img, style, state="default"):
        """The ring read at every angle (the points above are the compass points and three
        more): the track over the whole circumference the arc leaves, the arc over a quarter."""
        v = specimen_id.removeprefix("loader-")
        cx, cy, radius, bw = geometry(v)
        light = v == "dimmer"      # a black dimmer: the white loader of `.dimmer > .loader`
        track = "rgba(255, 255, 255, 0.15)" if light else "rgba(0, 0, 0, 0.1)"
        arc = "rgba(255, 255, 255, 0.9)" if light else "rgba(0, 0, 0, 0.87)"
        return (RingProbe("loader", cx * scale, cy * scale, (radius - bw / 2) * scale,
                          track=track, arc=arc),)

    def qt_tokens(self):
        from fomantic_qt.loader import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(specimen.variant, parent)

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        from fomantic_qt import loader as _loader
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px
        from PySide6.QtGui import QColor
        ld = widget.loader
        s = _loader
        lay = ld.layout()
        arc, ring = ld.colours()
        bw = fmt_px(s.border_width(ld.size_name))
        radius = fmt_px(s.px(s.TOKENS["circularRadius"]))
        b = ld.box()
        host = ld.parentWidget()
        off = host.geometry().topLeft() if host is not widget else None
        ox, oy = (off.x(), off.y()) if off is not None else (0, 0)
        text_pad = fmt_px(lay.text_top)
        fpx = fmt_px(s.px(s.TOKENS[f"{ld.size_name}FontSize"]))
        sheet = {"color": css_colour(arc), "borderTopLeftRadius": radius,
                 "borderTopRightRadius": radius, "borderTopWidth": bw, "width": fmt_px(lay.ring),
                 "height": fmt_px(lay.ring)}
        parts = {
            "loader": {"rect": {"x": b.x() + ox, "y": b.y() + oy, "width": b.width(),
                                "height": b.height()},
                       "style": plain_part({"color": css_colour(arc), "fontSize": fpx,
                                            "paddingTop": text_pad if lay.text_top else "0px"})},
            "track": {"style": plain_part({**sheet, "borderTopColor": css_colour(ring)})},
            "arc": {"style": plain_part({**sheet, "borderTopColor": css_colour(arc),
                                         "transform": _matrix(ld.rotation())})},
        }
        if widget.dimmer is not None:
            d = widget.dimmer
            parts["dimmer"] = {"rect": {"x": 0, "y": 0, "width": SCENE, "height": SCENE},
                               "style": plain_part({
                                   "color": "rgba(0, 0, 0, 0.87)",
                                   "backgroundColor": css_colour(d.background()),
                                   "opacity": f"{d.opacity():g}"})}
        root = Box(background=QColor(0, 0, 0, 0), color=_loader.colour(s.TOKENS["textColor"]),
                   font_px=14.0).css()
        return {"style": root, "parts": parts}

    def qt_animations(self, widget):
        out = list(widget.loader.animations())
        if widget.dimmer is not None:
            out += widget.dimmer.animations()
        return out

    def qt_declared_transitions(self, widget):
        return []   # loader.css declares no transition: the rotation is an animation

    def qt_frame_parts(self, widget):
        return {"arc": {"transform": _matrix(widget.loader.rotation())}}

    def qt_activated(self, widget):
        return widget.activated


def _matrix(deg: float) -> str:
    """CSS `rotate(deg)` as the matrix a browser reports (rounded so 0 is `0`, not `-0`)."""
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)

    def n(v: float) -> str:
        return f"{round(v, 6) + 0.0:g}"
    return f"matrix({n(c)}, {n(s)}, {n(-s)}, {n(c)}, 0, 0)"


class _Scene(QWidget):
    """The Qt scene: a 100 x 100 wrapper with the loader (or a dimmer holding it)."""

    activated = Signal()   # a loader has no activation; never emitted (tier 4 is n/a)

    def __init__(self, variant: str, parent):
        super().__init__(parent)
        from fomantic_qt.dimmer import Dimmer
        from fomantic_qt.loader import Loader
        self.setFixedSize(*scene_size(variant))
        kw = dict(VARIANTS[variant][1])
        self.dimmer = None
        if "dimmer" in kw:
            kind = kw.pop("dimmer")
            self.dimmer = Dimmer(self, "", inverted=kind == "inverted-dimmer")
            self.dimmer.setGeometry(0, 0, SCENE, SCENE)
            self.dimmer.show_dimmer()    # `.active` in the markup; settled by the driver
            self.loader = Loader(self.dimmer, context=kind, line_height=14.0)
        else:
            self.loader = Loader(self, **kw)
            if kw.get("inline"):
                self.loader.place(0.0, 0.0)


COMPONENT = LoaderComponent(
    name="loader",
    fomantic_type="element",
    fomantic_name="loader",
    markup=MARKUP,
    wanted={v: cls for v, (cls, _) in VARIANTS.items()},
    css=("reset", "site", "loader", "dimmer"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("loader", ".ui.loader", declared=("fontSize", "paddingTop")),
        Part("track", ".ui.loader", pseudo="::before", measured=("width", "height")),
        Part("arc", ".ui.loader", pseudo="::after", declared=("transform",),
             measured=("width", "height")),
        Part("dimmer", ".ui.dimmer"),
    ),
    transitions=(TransitionSample("loader-default", "default"),
                 TransitionSample("loader-text", "default"),
                 TransitionSample("loader-inverted-dimmer", "default")),
    timing_specimen="loader-default",
    mutations=MUTATIONS,
)

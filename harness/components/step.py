# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.steps`: steps with an icon, a title and a description, the
`completed`, `active` and `disabled` states, link steps (`a.step`) under the pointer, plain text
steps, `ordered`, `vertical`, `fluid` and `attached` steps and the sizes mini to massive.

Own markup (the markup policy in harness.component): one `div.ui.steps` per specimen, its HTML
generated from the same ``StepSpec`` list the Qt widget is built from. The page is 1000 px wide:
steps' media queries (`max-width: 767.98px`) stack them below that. The capture takes in 16 px
around the root, for a vertical step's arrow, which points out of the box.

Compared: the root's box, display, direction, margins, border radius; every step's rect and
padding, rule, background and colour; its icon (the box; the glyph is Phosphor, not Font
Awesome), content, title and description boxes and fonts; the `::after` arrow (declared size,
transform, background and rules) and the `::before` counter of an ordered step (declared font,
measured size); and pixel probes on the steps' backgrounds, rules, the root's border, the
arrows' interior and every run of text that both rasterisers paint a fully covered pixel of;
the smaller runs and each arrow's point are probed at 3x (``probe_scales_for``). The point
probe found the corner where the two rules overlap left out (an odd-even union in
``fomantic_qt.step.arrow_shape``, now winding); the ``paint-arrow-point`` mutation brings it back.
Tier 3: the declared timing of every step and arrow and every frame of the hover fade.
"""

from __future__ import annotations

import math

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)
from harness.components._ink import probe_flags, run_probes, scaled_run_probes

VIEWPORT_W = 1000
PAGE_PAD = 40
CELL = 250
OUTSET = 16
AVAIL = VIEWPORT_W - 2 * PAGE_PAD
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
MAX_STEPS = 4


def _spec(**kw):
    from fomantic_qt.step import StepSpec
    return StepSpec(**kw)


def _steps(name: str):
    """(StepSpec list, options of fomantic_qt.step.layout / Steps, root classes)."""
    if name == "default":
        return ([_spec(icon="truck", title="Shipping", description="Choose your shipping options"),
                 _spec(icon="credit card", title="Billing", description="Enter billing information"),
                 _spec(icon="info", title="Confirm Order")], {}, "ui steps")
    if name == "states":
        return ([_spec(icon="truck", title="Shipping", description="Choose your shipping options",
                       completed=True),
                 _spec(icon="credit card", title="Billing", description="Enter billing information",
                       active=True),
                 _spec(icon="info", title="Confirm Order", description="Verify your order",
                       disabled=True),
                 _spec(icon="truck", title="Done", active=True, disabled=True)], {}, "ui steps")
    if name in ("links", "fade"):
        return ([_spec(icon="truck", title="Shipping", link=True),
                 _spec(icon="credit card", title="Billing", active=True, link=True),
                 _spec(icon="info", title="Confirm Order", link=True),
                 _spec(title="Done", disabled=True, link=True)], {}, "ui steps")
    if name == "plain":
        return ([_spec(text="Shipping"), _spec(text="Billing"), _spec(text="Confirm Order")],
                {}, "ui steps")
    if name == "ordered":
        return ([_spec(title="Shipping", description="Choose your shipping options"),
                 _spec(title="Billing", description="Enter billing information", active=True),
                 _spec(title="Confirm Order")], {"ordered": True}, "ui ordered steps")
    if name == "vertical":
        return ([_spec(icon="truck", title="Shipping", description="Choose your shipping options"),
                 _spec(icon="credit card", title="Billing", description="Enter billing information",
                       active=True),
                 _spec(icon="info", title="Confirm Order")], {"vertical": True},
                "ui vertical steps")
    if name == "fluid":
        return ([_spec(title="Shipping", description="Choose your shipping options"),
                 _spec(title="Billing"), _spec(title="Confirm Order", active=True)],
                {"fluid": True}, "ui fluid steps")
    if name == "attached":
        return ([_spec(title="Shipping"), _spec(title="Billing", active=True),
                 _spec(title="Confirm Order")], {"attached": "top"}, "ui attached steps")
    if name == "bottom-attached":
        return ([_spec(title="Shipping"), _spec(title="Billing", active=True),
                 _spec(title="Confirm Order")], {"attached": "bottom"},
                "ui bottom attached steps")
    if name in SIZES:
        return ([_spec(icon="truck", title="Shipping"), _spec(icon="credit card", title="Billing",
                                                              active=True)],
                {"size": name}, f"ui {name} steps")
    raise KeyError(name)


# variant -> states
VARIANTS: dict[str, tuple[str, ...]] = {
    "default": ("default",), "states": ("default",),
    "links": ("default", "hover", "hover-active"),
    # the same steps for tier 3: a frame's probes are the browser's own points on BOTH images,
    # and the darkest pixel of a text in Chromium (darker, with Skia's gamma) is not the darkest
    # in Qt at that point, so this specimen has no text probes
    "fade": ("default",),
    "plain": ("default",), "ordered": ("default",), "vertical": ("default",),
    "fluid": ("default",), "attached": ("default",), "bottom-attached": ("default",),
    **{s: ("default",) for s in SIZES},
}


def inner_html(name: str, specs: list | None = None) -> str:
    """The steps' markup (``specs``: those of another table than ``_steps``)."""
    if specs is None:
        specs, _, _ = _steps(name)
    out = []
    for s in specs:
        words = [w for w, on in (("completed", s.completed), ("active", s.active),
                                 ("disabled", s.disabled)) if on]
        body = ""
        if s.icon is not None:
            body += f'<i class="{s.icon} icon"></i>'
        if s.text is not None:
            body += s.text
        elif s.title is not None or s.description is not None:
            body += '<div class="content">'
            if s.title is not None:
                body += f'<div class="title">{s.title}</div>'
            if s.description is not None:
                body += f'<div class="description">{s.description}</div>'
            body += "</div>"
        tag = "a" if s.link else "div"
        out.append(f'<{tag} class="{" ".join([*words, "step"])}">{body}</{tag}>')
    return "".join(out)


MARKUP = "\n".join(f'<div class="{_steps(v)[2]}">{inner_html(v)}</div>' for v in VARIANTS)


def _token_specs() -> tuple[TokenSpec, ...]:
    from fomantic_qt.step import TOKENS
    text = {"stepsBoxShadow", "stepsBorder", "boxShadow", "divider", "arrowBorderWidth",
            "titleFontWeight", "descriptionFontWeight", "orderedFontWeight", "stepMargin",
            "verticalMargin", "horizontalMargin"}
    out = []
    for name in TOKENS:
        if name in text:
            kind = "text"
        elif name == "defaultDuration":
            kind = "duration"
        elif name == "defaultEasing":
            kind = "easing"
        elif name.endswith("Color") or name.endswith("Background") or name in ("white",):
            kind = "colour"
        elif name == "attachedHorizontalOffset":
            kind = "length"
        else:
            kind = "length"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

STEP_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderRightWidth",
                 "borderBottomWidth", "display", "fontSize", "lineHeight", "backgroundColor",
                 "color", "opacity")
ARROW_DECLARED = ("width", "height", "transform", "borderRightWidth", "borderBottomWidth",
                  "borderRightColor", "borderBottomColor", "position", "backgroundColor", "color",
                  "opacity")
ICON_DECLARED = ("fontSize", "width", "height", "marginRight", "lineHeight", "display")
TEXT_DECLARED = ("fontSize", "fontWeight", "lineHeight", "marginTop")
NUMBER_DECLARED = ("fontSize", "fontWeight", "lineHeight", "marginRight", "display")
ROOT_EXTRA = ("display", "flexDirection", "alignItems", "marginTop", "marginBottom",
              "marginLeft", "marginRight", "lineHeight", "borderTopWidth", "borderBottomWidth",
              "borderLeftWidth", "borderRightWidth", "borderTopColor", "borderRightColor")


def _parts() -> tuple[Part, ...]:
    out = []
    for k in range(1, MAX_STEPS + 1):
        sel = f":scope > .step:nth-child({k})"
        out.append(Part(f"s{k}", sel, declared=STEP_DECLARED))
        out.append(Part(f"arrow{k}", sel, pseudo="::after", declared=ARROW_DECLARED,
                        measured=()))
        out.append(Part(f"num{k}", sel, pseudo="::before", declared=NUMBER_DECLARED,
                        measured=("width", "height")))
        out.append(Part(f"icon{k}", f"{sel} > i.icon", kind="icon", declared=ICON_DECLARED))
        out.append(Part(f"glyph{k}", f"{sel} > i.icon", pseudo="::before"))
        out.append(Part(f"content{k}", f"{sel} > .content", declared=("display",)))
        out.append(Part(f"title{k}", f"{sel} .title", declared=TEXT_DECLARED))
        out.append(Part(f"desc{k}", f"{sel} .description", declared=TEXT_DECLARED))
    return tuple(out)


PARTS = _parts()
TIMING_PARTS = tuple(f"s{k}" for k in range(1, MAX_STEPS + 1)) + \
    tuple(f"arrow{k}" for k in range(1, MAX_STEPS + 1))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import step
        old = step.TOKENS[name]
        step.TOKENS[name] = value
        return f"step.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _active_loses_to_disabled() -> str:
    """A cascade bug no token reveals: a disabled step that is also active keeps the active
    background and title colour (the disabled rules come last and win)."""
    from fomantic_qt import step
    original = step.resolve_colours

    def resolve(spec, hover=False):
        import dataclasses
        if spec.disabled and spec.active:
            return original(dataclasses.replace(spec, disabled=False), hover)
        return original(spec, hover)
    step.resolve_colours = resolve
    return "resolve_colours: `disabled` loses to `active`"


def _hover_loses_to_active() -> str:
    """A cascade bug no token reveals: an active link under the pointer keeps its active
    background (the `a.active.step:hover` rule is lost)."""
    from fomantic_qt import step
    original = step.resolve_colours

    def resolve(spec, hover=False):
        c = original(spec, hover)
        if spec.active and hover:
            c.background = step.colour(step.TOKENS["activeBackground"])
        return c
    step.resolve_colours = resolve
    return "resolve_colours: an active link under the pointer keeps the active background"


def _arrow_on_the_edge() -> str:
    """A layout bug no token reveals: the arrow's centre is on the border box's edge, not the
    padding box's (the rule is forgotten)."""
    from PySide6.QtCore import QPointF

    from fomantic_qt import step
    original = step.layout

    def layout(*a, **kw):
        lay = original(*a, **kw)
        for st in lay.steps:
            if st.arrow is not None:
                st.arrow.centre = QPointF(st.arrow.centre.x() + 1.0, st.arrow.centre.y())
        return lay
    step.layout = layout
    return "layout: the arrow is a pixel to the right"


def _title_low() -> str:
    """Paint-only bug: every text is drawn 1 px low; declared values, boxes and the probes'
    layout are unchanged."""
    from fomantic_qt import step
    original = step.paint_steps

    def paint(p, lay, specs, origin, widget=None):
        p.translate(0, 1)
        original(p, lay, specs, origin, widget)
        p.translate(0, -1)
    step.paint_steps = paint
    return "paint_steps: everything is painted 1 px low"


def _arrow_dark() -> str:
    """Paint-only bug: the arrow is filled with the white of a default step, whatever its step."""
    from PySide6.QtGui import QColor

    from fomantic_qt import step
    original = step.paint_arrow
    step.paint_arrow = lambda p, a, background, rule: original(p, a, QColor("#ffffff"), rule)
    return "paint_arrow: the arrow is always white"


def _small_paint(lighter=0, weight=None):
    """Paint-only bug on regular text under 14 px (the runs only the scaled probes see): the pen
    is ``lighter`` levels lighter, or the weight is ``weight``; declared values stay right."""
    def apply() -> str:
        from PySide6.QtGui import QColor

        from fomantic_qt import step
        original_font, original_paint = step.font, step.paint_steps
        last = {"small": False}

        def font(px_, w, *a, **k):
            last["small"] = px_ < 14 and w < 700
            if last["small"] and weight:
                w = weight
            return original_font(px_, w, *a, **k)

        class Pen:   # the painter, with the pen of a small run lightened
            def __init__(self, p):
                self._p = p

            def __getattr__(self, name):
                return getattr(self._p, name)

            def setPen(self, c):
                if lighter and last["small"] and isinstance(c, QColor):
                    c = QColor(c)
                    c.setRgb(*(min(255, v + lighter) for v in (c.red(), c.green(), c.blue())),
                             c.alpha())
                self._p.setPen(c)

        def paint(p, lay, specs, origin, widget=None):
            original_paint(Pen(p), lay, specs, origin, widget)
        step.font, step.paint_steps = font, paint
        what = f"pen +{lighter} levels" if lighter else f"weight {weight}"
        return f"paint_steps: regular text under 14 px is painted with {what}"
    return apply


def _arrow_notch() -> str:
    """Paint-only bug: the square where the arrow's two rules overlap at its point is left out
    (an odd-even union of the two rule rectangles); the 1x probes beside the rules cannot see
    it. The library had exactly this bug until the 3x point probe found it (QPainterPath's
    default OddEvenFill in fomantic_qt.step.arrow_shape)."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainterPath

    from fomantic_qt import step

    def arrow_shape(a):
        hw, hh = a.width / 2, a.height / 2
        fill = QPainterPath()
        fill.addRect(QRectF(-hw, -hh, a.width, a.height))
        _, r, b, _ = a.border
        ring = QPainterPath()   # OddEvenFill: the overlap is a hole
        ring.addRect(QRectF(hw - r, -hh, r, a.height))
        ring.addRect(QRectF(-hw, hh - b, a.width, b))
        return fill, ring.simplified()
    step.arrow_shape = arrow_shape
    return "arrow_shape: the corner where the two rules meet is a hole"


def _no_hover() -> str:
    from fomantic_qt import step
    step.Steps.mouseMoveEvent = lambda self, event: None
    return "Steps.mouseMoveEvent: the pointer no longer hovers a step"


def _disabled_hover() -> str:
    from fomantic_qt import step
    original = step.Steps.set_hover

    def set_hover(self, index):
        if index is not None and not self.specs[index].link:
            index = None
        if index != self._hover:
            self._hover = index
            self._retarget()
    step.Steps.set_hover = set_hover
    step.Steps._step_at = lambda self, pos: next(
        (i for i, st in enumerate(self._layout.steps)
         if st.rect.contains(pos.x() - self.margins[3], pos.y() - self.margins[3])), None)
    del original
    return "Steps: a disabled link step takes the pointer"


def _slow_fade() -> str:
    from fomantic_qt import step
    step.TOKENS["defaultDuration"] = "200ms"
    return "step.TOKENS['defaultDuration']: 100ms -> 200ms"


MUTATIONS = (
    Mutation("token-colour", 1, _token("hoverBackground", "#f9fafc")),
    Mutation("token-padding", 1, _token("horizontalPadding", "2.1em")),
    Mutation("token-duration", 1, _token("defaultDuration", "150ms")),
    Mutation("padding-h", 2, _token("horizontalPadding", "2.5em"),
             "every step is 14 px wider"),
    Mutation("padding-v", 2, _token("verticalPadding", "1.25em"), "every step is 3 px higher"),
    Mutation("icon-distance", 2, _token("iconDistance", "1.2rem"),
             "the content is 2.8 px further from the icon"),
    Mutation("icon-size", 2, _token("iconSize", "2.4em"), "the icon is 34 px, not 35"),
    Mutation("description-gap", 2, _token("descriptionDistance", "0.35em"),
             "the description is 1.3 px lower"),
    Mutation("arrow-size", 2, _token("arrowSize", "1.2em"), "the arrow is 17 px"),
    Mutation("active-colour", 2, _token("activeBackground", "#f3f4f6")),
    Mutation("line-height", 2, _token("lineHeight", "1.2em"),
             "a plain text step and the counter are 1 px higher"),
    Mutation("disabled-active", 2, _active_loses_to_disabled,
             "a cascade bug no token reveals"),
    Mutation("active-hover", 2, _hover_loses_to_active, "a cascade bug no token reveals"),
    Mutation("arrow-position", 2, _arrow_on_the_edge,
             "the arrow's centre is a pixel to the right of the padding box's edge"),
    Mutation("paint-baseline", 2, _title_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-arrow", 2, _arrow_dark,
             "boxes are right: only the pixels in an arrow over a coloured step see it"),
    Mutation("paint-small-colour", 2, _small_paint(lighter=12),
             "small regular text painted 12 levels lighter: only the @3x probes see it"),
    Mutation("paint-small-weight", 2, _small_paint(weight=700),
             "small regular text painted bold: only the @3x probes see it"),
    Mutation("paint-arrow-point", 2, _arrow_notch,
             "the rules' corner at the point is a hole: only the @3x point probe sees it"),
    Mutation("duration", 3, _slow_fade, "the fade is 0.2 s, not 0.1 s"),
    Mutation("easing", 3, _token("defaultEasing", "linear")),
    Mutation("hover-ignored", 4, _no_hover, "a link step never takes the hover colours"),
    Mutation("disabled-hovered", 4, _disabled_hover,
             "a disabled link step reacts to the pointer"),
)


def _opts(v: str) -> dict:
    return _steps(v)[1]


def _layout(v: str):
    from fomantic_qt import step
    return step.layout(_steps(v)[0], available_width=float(AVAIL), **_opts(v))


def _snap(r):
    from fomantic_qt._snap import snap
    return snap(r)


class StepComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for v, states in VARIANTS.items():
            out.append(Specimen(id=f"steps-{v}", variant=v, tag="div", classes=_steps(v)[2],
                                inner_html=inner_html(v), text="", states=states))
        return out

    def layout_of(self, specimen_id: str):
        """(variant, the Qt layout of the specimen, its StepSpecs): where the probes are placed
        from. The responsive component lays them out at the specimen's own width."""
        v = specimen_id.removeprefix("steps-")
        return v, _layout(v), _steps(v)[0]

    def pseudo_for(self, state):
        return [] if state == "default" else ["hover"]

    def browser_state(self, state):
        if state == "hover":
            return BrowserState(force=(("a.step:not(.active)", ("hover",)),))
        if state == "hover-active":
            return BrowserState(force=(("a.active.step", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """Two blank corners, the root's border, each step's background, rule and (below it)
        the root's, each arrow's interior and the page beyond its tip, and every text run."""
        v, lay, specs = self.layout_of(specimen_id)
        o = OUTSET
        w, h = img.size
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        box = _snap(lay.box)
        pts["root-top"] = (o + int(box.center().x()), o)
        pts["root-bottom"] = (o + int(box.center().x()), o + int(box.bottom()) - 1)
        pts["root-left"] = (o, o + int(box.center().y()))
        runs = []
        for k, (st, spec) in enumerate(zip(lay.steps, specs, strict=True)):
            r = _snap(st.rect)
            pts[f"bg-{k}"] = (o + int(r.left()) + 6, o + int(r.top()) + 6)
            if st.border_right:
                pts[f"rule-{k}"] = (o + int(r.right()) - 1, o + int(r.top()) + 4)
            if st.border_bottom:
                pts[f"rule-{k}"] = (o + int(r.left()) + 6, o + int(r.bottom()) - 1)
            if st.arrow is not None:
                cx, cy = o + st.arrow.centre.x(), o + st.arrow.centre.y()
                tip = st.arrow.size * math.sqrt(0.5)
                # well inside the diamond (a pixel's distance from a rule is > 2), a pixel
                # either side of each of the two rules (1.9 px from their centre lines: flat
                # colour on both rasterisers, but the line itself is there if the arrow moves
                # a pixel; the line's own pixel differs by a level or two between them) and
                # beyond the point, where the two rules meet (a rasteriser's pixel, not the
                # geometry's: Qt covers a sharp point less than Chromium)
                ua = 0.7071 * (st.arrow.width / 2 - 0.5)
                da = 0.7071 * (st.arrow.height / 2 - 0.5)
                n = 1.9 * 0.7071
                for name, dx, dy in (("in", 0.2 * tip, 0), ("mid", 0.55 * tip, 0),
                                     ("up", 0, -0.5 * tip), ("down", 0, 0.5 * tip),
                                     ("up-in", ua - n, -ua + n), ("up-out", ua + n, -ua - n),
                                     ("down-in", da - n, da - n), ("down-out", da + n, da + n),
                                     ("out", tip + 2.5, 0)):
                    x, y = math.floor(cx + dx), math.floor(cy + dy)
                    if 0 <= x < w and 0 <= y < h:
                        pts[f"arrow-{k}-{name}"] = (x, y)
            for run in (st.runs if v != "fade" else ()):
                from fomantic_qt._box import text_width
                tw = text_width(run.text, run.px, run.weight)
                flags = probe_flags(run.px, run.weight)
                if run.role == "number":       # a digit's foot is round or has no flat stem
                    flags = flags.replace("b", "")
                runs.append((run.px, tw, o + run.x, o + _round(run.baseline), flags))
        pts.update(run_probes(img, runs))
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("step probes depend on the specimen: probe_points_for")

    # Small-text pixels (spec, decided 2026-12-07): what has no pixel both rasterisers agree on
    # at 1x is probed at SMALL_TEXT_SCALE x instead: every text run the 1x ink probes skip
    # (regular text under 14 px: the 13 px descriptions) and each arrow's point, where its two
    # rules meet. 3 is the smallest that agrees (measured at 3x and 4x): every run's box holds
    # a flat inked pixel on both sides, text probes within dE2000 1, and the point probe within
    # 0.89 (the arrow's corner painted; what "Qt covers a sharp vertex less" was at 1x turned
    # out to be that corner left out, see the paint-arrow-point mutation).
    SMALL_TEXT_SCALE = 3

    def _small(self, specimen_id: str):
        """(text runs [(px, width, x, baseline)] whose 1x flags have no ink probe, arrows
        [(k, centre x, centre y, tip distance)]), in the 1x capture's coordinates."""
        from fomantic_qt._box import text_width
        v, lay, _ = self.layout_of(specimen_id)
        o, runs, arrows = OUTSET, [], []
        for k, st in enumerate(lay.steps):
            if st.arrow is not None:
                arrows.append((k, o + st.arrow.centre.x(), o + st.arrow.centre.y(),
                               st.arrow.size * math.sqrt(0.5)))
            for run in (st.runs if v != "fade" else ()):
                if "i" not in probe_flags(run.px, run.weight):
                    runs.append((run.px, text_width(run.text, run.px, run.weight),
                                 o + run.x, o + _round(run.baseline)))
        return runs, arrows

    def probe_scales_for(self, specimen_id):
        runs, arrows = self._small(specimen_id)
        return (self.SMALL_TEXT_SCALE,) if runs or arrows else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        """``_ink.scaled_run_probes`` on the small runs, and on each arrow the centre of the
        square where its two 1 px rules overlap at the point: 0.7 px inside the tip on the
        axis, solid rule colour on both sides at 3x, background if the point is blunt."""
        runs, arrows = self._small(specimen_id)
        pts = scaled_run_probes(img, runs, scale, ref=img.getpixel((0, 0)))
        for k, cx, cy, tip in arrows:
            pts[f"arrow-{k}-point"] = (math.floor((cx + tip - 0.7071) * scale),
                                       math.floor(cy * scale))
        return pts

    def qt_tokens(self):
        from fomantic_qt.step import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.step import Steps
        specs, opts, _ = _steps(specimen.variant)
        return Steps(specs, available_width=float(AVAIL), parent=parent, **opts)

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover":
            widget.set_hover(next(i for i, s in enumerate(widget.specs)
                                  if s.link and not s.active and not s.disabled))
        elif state == "hover-active":
            widget.set_hover(next(i for i, s in enumerate(widget.specs) if s.link and s.active))
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.step import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        from fomantic_qt._css import css_colour
        out = {}
        for i, (st, per) in enumerate(zip(widget.layout_now().steps, widget._tracks,
                                          strict=True), start=1):
            out[f"s{i}"] = {"backgroundColor": css_colour(per["step"]["background-color"].value),
                            "color": css_colour(per["step"]["color"].value)}
            if st.arrow is not None:
                out[f"arrow{i}"] = {
                    "backgroundColor": css_colour(per["arrow"]["background-color"].value),
                    "color": css_colour(per["arrow"]["color"].value)}
        return out

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        k = int(part[1:]) - 1
        c = widget.layout_now().steps[k].rect.center()
        o = widget.margins[3]
        return widget, QPoint(round(c.x() + o), round(c.y() + o))

    def qt_hover_step(self, widget):
        return widget.hover_index()

    def qt_step_colours(self, widget):
        out = []
        for i in range(len(widget.specs)):
            c = widget.background_of(i)
            out.append(f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}")
        return "|".join(out)


def _round(v: float) -> int:
    return math.floor(v + 0.5)


def _rect(r, o: float = 0.0) -> dict:
    """``r`` (in the box's coordinates) in the widget's: the box sits ``o`` px in."""
    return {"x": r.x() + o, "y": r.y() + o, "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import step as S
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import css_colour
    from fomantic_qt._len import computed

    T = S.TOKENS
    lay = widget.layout_now()
    o = widget.opts
    off = widget.margins[3]
    em = computed(T[o["size"] or "medium"])
    page = S.colour(T["textColor"])
    line = _px(computed(T["lineHeight"], computed(T["emSize"])))      # the steps' own, 16 px
    parts = {}
    for k, (st, spec) in enumerate(zip(lay.steps, widget.specs, strict=True), start=1):
        i = k - 1
        cols = widget.colours(i)
        col = widget.colour_of(i)
        bg = widget.background_of(i)
        f = st.font_px
        r = st.radii
        parts[f"s{k}"] = {"rect": _rect(st.rect, off), "style": plain_part({
            "color": css_colour(col), "backgroundColor": css_colour(bg),
            "borderTopLeftRadius": _px(r[0]), "borderTopRightRadius": _px(r[1]),
            "paddingTop": _px(computed(T["verticalPadding"], st.font_px)),
            "paddingRight": _px(computed(T["horizontalPadding"], st.font_px)),
            "paddingBottom": _px(computed(T["verticalPadding"], st.font_px)),
            "paddingLeft": _px(computed(T["horizontalPadding"], st.font_px)),
            "borderRightWidth": _px(st.border_right), "borderBottomWidth": _px(st.border_bottom),
            "display": "flex", "fontSize": _px(computed(T[o["size"] or "medium"])),
            "lineHeight": line, "opacity": "1"})}
        if st.arrow is not None:
            a = st.arrow
            rule = css_colour(S.colour(T["borderColor"]))
            parts[f"arrow{k}"] = {"style": plain_part({
                "color": css_colour(widget.colour_of(i, "arrow")),
                "backgroundColor": css_colour(widget.background_of(i, "arrow")),
                "width": _px(a.size), "height": _px(a.size),
                "transform": S.arrow_matrix(a.size, a.angle), "position": "absolute",
                "borderTopWidth": "0px", "borderRightWidth": _px(a.border[1]),
                "borderBottomWidth": _px(a.border[2]), "borderRightColor": rule,
                "borderBottomColor": rule, "opacity": "1"})}
        if st.number is not None:
            npx = computed(T["iconSize"], computed(T[o["size"] or "medium"]))
            parts[f"num{k}"] = {"style": plain_part({
                "color": css_colour(cols.number if cols.number != cols.colour else col),
                "fontSize": _px(npx), "fontWeight": "700", "lineHeight": line,
                "marginRight": "0px" if lay.stacked else _px(computed(T["iconDistance"])),
                "display": "block",
                "width": _px(st.number.width()), "height": _px(st.number.height())})}
        if st.icon is not None:
            ipx = computed(T["iconSize"], computed(T[o["size"] or "medium"]))
            parts[f"icon{k}"] = {"rect": _rect(st.icon, off), "style": plain_part({
                "color": css_colour(col if cols.icon == cols.colour else cols.icon),
                "fontSize": _px(ipx), "width": _px(st.icon.width()),
                "height": _px(st.icon.height()),
                "marginRight": "0px" if lay.stacked else _px(computed(T["iconDistance"])),
                "lineHeight": _px(ipx), "display": "block"})}
            parts[f"glyph{k}"] = {"style": plain_part({
                "color": css_colour(cols.glyph if spec.completed else
                                    (col if cols.icon == cols.colour else cols.icon))})}
        if st.content is not None and spec.text is None:
            parts[f"content{k}"] = {"rect": _rect(st.content, off), "style": plain_part({
                "color": css_colour(col), "display": "block"})}
        tpx = computed(T["titleFontSize"], f)
        dpx = computed(T["descriptionFontSize"], f)
        if st.title is not None:
            parts[f"title{k}"] = {"rect": _rect(st.title, off), "style": plain_part({
                "color": css_colour(cols.title if cols.title != cols.colour else col),
                "fontSize": _px(tpx), "fontWeight": "700",
                "lineHeight": _px(computed(T["lineHeight"], tpx)), "marginTop": "0px"})}
        if st.description is not None:
            parts[f"desc{k}"] = {"rect": _rect(st.description, off), "style": plain_part({
                "color": css_colour(cols.description), "fontSize": _px(dpx),
                "fontWeight": "400", "lineHeight": _px(computed(T["lineHeight"], dpx)),
                "marginTop": _px(computed(T["descriptionDistance"], dpx)
                                 if st.title is not None else 0.0)})}
    attached = o["attached"]
    side = _px(computed(T["attachedHorizontalOffset"]) if attached else 0.0)
    style = {**Box(background=QColor(0, 0, 0, 0), color=page, font_px=14.0,
                   radius=lay.radius).css(),
             "display": "flex" if o["fluid"] else "inline-flex",
             "flexDirection": "column" if o["vertical"] or lay.stacked else "row",
             "alignItems": "stretch", "marginTop": "0px", "marginBottom": "0px",
             "marginLeft": side, "marginRight": side, "lineHeight": line,
             "borderTopWidth": "1px", "borderBottomWidth": "1px", "borderLeftWidth": "1px",
             "borderRightWidth": "1px", "borderTopColor": css_colour(S.colour(T["borderColor"])),
             "borderRightColor": css_colour(S.colour(T["borderColor"]))}
    del em
    return {"style": style, "parts": parts, "box": widget.box_dict()}


COMPONENT = StepComponent(
    name="step",
    fomantic_type="element",
    fomantic_name="step",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "step", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    state_selector={"hover": "a.step:not(.active)", "hover-active": "a.active.step"},
    transitions=(TransitionSample("steps-fade", "hover"),
                 TransitionSample("steps-fade", "hover-active")),
    timing_specimen="steps-fade",
    timing_parts=TIMING_PARTS,
    scenario_parts={},
    observables=(
        Observable("hover-step",
                   "[...el.querySelectorAll(':scope > .step')].findIndex(s => s.matches(':hover'))",
                   "qt_hover_step"),
        Observable("step-colours",
                   "[...el.querySelectorAll(':scope > .step')].map(h => { const m = "
                   "getComputedStyle(h).backgroundColor.match(/[\\d.]+/g); return m[0] + ',' + "
                   "m[1] + ',' + m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_step_colours"),
    ),
    mutations=MUTATIONS,
)

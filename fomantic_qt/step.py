# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.steps` and `.step`: a bordered row (or, `vertical`, a column) of steps, each
with an optional icon (or, `ordered`, a counter), a `.content` of `.title` and `.description`
(or plain text), the arrow that points from one step to the next, the `active`, `completed`
and `disabled` states, link steps (`a.step`) that react to the pointer, `fluid` and `attached`
steps and the sizes mini to massive.

Every value comes from ``TOKENS`` (the step's LESS scope: site.variables then step.variables);
``resolve_colours`` flattens step.css's cascade of colours for one step and ``layout`` its boxes.
Every `.step` and its `::after` arrow transition `background-color`, `opacity`, `color` and
`box-shadow` over 0.1 s (``TRANSITIONS``); ``declared_transitions`` reads it back.

Layout, as a browser does it. The steps are an `inline-flex` row (a `fluid` or `attached` one is
`flex` and as wide as its container) of flex items `flex: 1 0 auto`, so each is as wide as its
content plus `1.14285714em 2em` of padding (and a 1 px rule on its right, but for the last),
and any space a wider container leaves is shared equally; the items stretch to the highest. In
a step the icon (`2.5em`, a block as wide as its glyph's advance rounded to whole pixels) with
`1rem` after it and the content (the widest of the title and the description) sit in a row,
centred on both axes. The step's `line-height` is the steps' own `1.14285714em` of the page's
14 px: an absolute 16 px that plain text and the counter inherit whatever the size. The arrow is
a square of `1.14285714em` with a rule on its right and bottom sides, turned `-45deg` about a
centre on the step's padding-box edge, half way down: its right half points into the next step.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import BoxWidget, draw_text, exposed_now, font, rounded, text_width
from fomantic_qt._css import Track, bezier_of, colour, ms, mark_px
from fomantic_qt.config import root_px
from fomantic_qt._len import length
from fomantic_qt._snap import snap, snap_edge
from fomantic_qt._textflow import lu_floor, lu_round
from fomantic_qt.text import inline_box

__all__ = ["Steps", "StepSpec", "TOKENS", "SIZES", "TRANSITIONS", "resolve_colours", "layout",
           "declared_transitions", "OUTSET"]

SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")
OUTSET = 16           # px of paint outside the border box (a vertical step's arrow reaches 11)

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "white": "#ffffff",
    "stepMargin": "1em 0",
    "stepsBorderRadius": "0.28571429rem",
    "stepsBoxShadow": "none",
    "stepsBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "verticalMargin": "0",
    "horizontalMargin": "0",
    "arrowSize": "1.14285714em",
    "verticalPadding": "1.14285714em",
    "horizontalPadding": "2em",
    "lineHeight": "1.14285714em",
    "backgroundColor": "#ffffff",
    "borderRadius": "0",
    "borderWidth": "1px",
    "boxShadow": "none",
    "divider": "1px solid rgba(34, 36, 38, 0.15)",
    "iconDistance": "1rem",
    "iconSize": "2.5em",
    "titleFontWeight": "bold",
    "titleFontSize": "1.14285714em",
    "descriptionDistance": "0.25em",
    "descriptionFontSize": "0.92857143em",
    "descriptionFontWeight": "normal",
    "descriptionColor": "rgba(0, 0, 0, 0.87)",
    "arrowBackgroundColor": "#ffffff",
    "arrowBorderWidth": "0 1px 1px 0",
    "orderedFontWeight": "bold",
    "completedColor": "#21ba45",
    "hoverBackground": "#f9fafb",
    "hoverColor": "rgba(0, 0, 0, 0.8)",
    "downBackground": "#f3f4f5",
    "downColor": "rgba(0, 0, 0, 0.9)",
    "activeBackground": "#f3f4f5",
    "activeColor": "#4183c4",
    "activeIconColor": "rgba(0, 0, 0, 0.85)",
    "activeHoverBackground": "#dcddde",
    "activeHoverColor": "rgba(0, 0, 0, 0.87)",
    "disabledBackground": "#ffffff",
    "disabledColor": "rgba(40, 40, 40, 0.3)",
    "attachedHorizontalOffset": "-1px",
    "mini": "0.78571429rem",
    "tiny": "0.85714286rem",
    "small": "0.92857143rem",
    # the media query that stacks the steps (site.variables' @largestMobileScreen)
    "largestMobileScreen": "767.98px",
    "medium": "1rem",
    "large": "1.14285714rem",
    "big": "1.28571429rem",
    "huge": "1.42857143rem",
    "massive": "1.71428571rem",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "arrowBorderWidth", "attachedHorizontalOffset", "borderWidth", "divider",
        "largestMobileScreen", "stepsBorder")

# Machine-readable animation table (tier 3): `.step` and its `::after`, one 0.1 s transition
# per property (step.variables' `@transition`).
TRANSITION_PROPS = ("background-color", "opacity", "color", "box-shadow")
TRANSITIONS: list[dict] = [
    {"part": part, "property": prop, "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0} for part in ("step", "arrow") for prop in TRANSITION_PROPS]

# The Step font's check mark (a completed step's icon) is a glyph one em wide; Phosphor's `check`
# draws it.
COMPLETED_ICON = "check"


@dataclass(frozen=True)
class StepSpec:
    """One `.step`. ``title`` / ``description`` make a `.content`; ``text`` is a step that is
    just text; ``icon`` is a Fomantic icon name. ``link`` is `a.step` (it reacts to the
    pointer)."""
    title: str | None = None
    description: str | None = None
    icon: str | None = None
    text: str | None = None
    active: bool = False
    completed: bool = False
    disabled: bool = False
    link: bool = False

    def __post_init__(self):
        if self.icon is not None:
            _icon.require(self.icon)
        if self.text is not None and (self.title or self.description):
            raise ValueError("a step is plain text or a content, not both")


# -- colours --------------------------------------------------------------------------------

@dataclass
class Colours:
    background: QColor         # the step's and its arrow's
    colour: QColor             # the step's `color`: the title and the counter inherit it
    title: QColor
    description: QColor
    icon: QColor               # the `i.icon` element's `color`
    glyph: QColor              # the colour the glyph is drawn in (a completed one: green)
    number: QColor             # the counter's `color`


def resolve_colours(spec: StepSpec, hover: bool = False) -> Colours:
    """step.css's cascade of colours for one step, in the order the rules are written: the
    link hover, `active`, `disabled` (which comes last and wins); an active link under the
    pointer has a rule of its own."""
    T = TOKENS
    bg, col = colour(T["backgroundColor"]), colour(T["textColor"])
    title, desc = col, colour(T["descriptionColor"])
    icon = col
    number = col
    if hover and spec.link and not spec.disabled:
        bg, col = colour(T["hoverBackground"]), colour(T["hoverColor"])
        title = icon = number = col
    if spec.active:
        if not (hover and spec.link and not spec.disabled):
            bg = colour(T["activeBackground"])
        title = colour(T["activeColor"])
        icon = number = colour(T["activeIconColor"])
        if hover and spec.link and not spec.disabled:
            bg, col = colour(T["activeHoverBackground"]), colour(T["activeHoverColor"])
            title = colour(T["activeColor"])
    if spec.disabled:
        # the disabled rules set the step's, the title's and the description's colour; the
        # icon and the counter keep the colour the active rule gave them, or inherit the step's
        bg = colour(T["disabledBackground"])
        col = title = desc = colour(T["disabledColor"])
        if not spec.active:
            icon = number = col
    glyph = colour(T["completedColor"]) if spec.completed else icon
    return Colours(bg, col, title, desc, icon, glyph, number)


# -- layout ---------------------------------------------------------------------------------

@dataclass
class Run:
    text: str
    x: float
    baseline: float
    px: float
    weight: int
    role: str                  # title | description | text | number


@dataclass
class Arrow:
    centre: QPointF            # where the painted box ends up, after the transform
    size: float                # the layout size (`1.14285714em`)
    border: tuple[float, float, float, float]   # t r b l of the square, before it turns
    width: float = 0.0         # the painted box: the layout box snapped to whole pixels
    height: float = 0.0
    angle: float = -45.0       # the turn, in degrees: -45 points right, 45 (a stacked step) down


@dataclass
class StepLayout:
    rect: QRectF               # the border box, in the steps' border box coordinates
    padding: tuple[float, float, float, float]
    border_right: float
    border_bottom: float
    radii: tuple[float, float, float, float]
    runs: list[Run] = field(default_factory=list)
    icon: QRectF | None = None
    number: QRectF | None = None
    content: QRectF | None = None
    title: QRectF | None = None
    description: QRectF | None = None
    font_px: float = field(default_factory=lambda: root_px())
    arrow: Arrow | None = None


@dataclass
class StepsLayout:
    box: QRectF                # the steps' border box (origin at its own top-left)
    steps: list[StepLayout]
    radius: tuple[float, float, float, float]
    line_height: float
    stacked: bool = False      # a mobile screen: one step above the other, content centred


def _round(v: float) -> int:
    return math.floor(v + 0.5)


def baseline_of(font_px: float, line_height: float, weight: int) -> int:
    """The baseline of a line box of ``line_height``, from its top."""
    a, d = inline_box(font_px, weight)
    return math.floor((line_height - (a + d)) / 2) + a


def icon_width(name: str, font_px: float, completed: bool, vertical: bool = False) -> float:
    """`.ui.steps:not(.vertical) .step > i.icon { width: auto }` is the glyph's advance rounded
    to whole pixels (a completed step's glyph, the Step font's check, is one em wide); a
    vertical step keeps the icon's own `width: 1.18em`."""
    if vertical:
        return lu_floor(_icon.width_em() * font_px)
    if completed:
        return lu_round(font_px)
    return float(_round(_icon.advance_em(name) * font_px))


def _center(outer: float, inner: float) -> float:
    return math.floor((outer - inner) / 2 * 64 + 1e-6) / 64


@dataclass
class _Natural:
    """A step's contents laid out on their own, in its content box."""
    items: list[tuple[str, float, float, float]]   # (kind, x, width, height) in a row
    width: float
    height: float
    parts: dict


def _content(spec: StepSpec, fpx: float, line_h: float, number: int | None,
             vertical: bool = False):
    """Sizes of the pieces of one step: (lead, content) where each is (width, height) or
    None, plus the data layout needs to place runs."""
    T = TOKENS
    out = {"lead": None, "content": None}
    gap = length(T["iconDistance"])
    if spec.icon is not None:
        ipx = length(T["iconSize"], fpx)
        out["lead"] = ("icon", icon_width(spec.icon, ipx, spec.completed, vertical) + gap, ipx,
                       ipx)
    elif number is not None:
        npx = length(T["iconSize"], fpx)
        w = lu_round(text_width(str(number), npx, 700))
        out["lead"] = ("number", w + gap, line_h, npx)
    if spec.text is not None:
        w = lu_round(text_width(spec.text, fpx, 400))
        out["content"] = ("text", w, line_h, fpx)
    elif spec.title is not None or spec.description is not None:
        tpx = length(T["titleFontSize"], fpx)
        dpx = length(T["descriptionFontSize"], fpx)
        lh_t = lu_round(float(T["lineHeight"][:-2]) * tpx)
        lh_d = lu_round(float(T["lineHeight"][:-2]) * dpx)
        tw = lu_round(text_width(spec.title, tpx, 700)) if spec.title else 0.0
        dw = lu_round(text_width(spec.description, dpx, 400)) if spec.description else 0.0
        h = (lh_t if spec.title else 0.0) + (lh_d if spec.description else 0.0)
        if spec.title and spec.description:
            h += length(T["descriptionDistance"], dpx)
        out["content"] = ("content", max(tw, dw), h, (tpx, dpx, lh_t, lh_d, tw, dw))
    return out


def _radii(first: bool, last: bool, vertical: bool, attached: str | None, r: float):
    """A step's `border-radius`: the first and last carry the steps' corners; an `only` step
    all four; an attached row has square corners on the side it is attached to."""
    if vertical:
        tl = tr = r if first else 0.0
        bl = br = r if last else 0.0
        return tl, tr, br, bl
    tl = bl = r if first else 0.0
    tr = br = r if last else 0.0
    if attached == "top":
        bl = br = 0.0
    elif attached == "bottom":
        tl = tr = 0.0
    return tl, tr, br, bl


def is_stacked(viewport_width: float, unstackable: bool = False) -> bool:
    """Whether step.css's mobile block applies: `max-width: 767.98px`, unless the steps are
    `unstackable`."""
    return not unstackable and viewport_width <= length(TOKENS["largestMobileScreen"])


def _layout_stacked(specs: list[StepSpec], size: str | None, ordered: bool) -> StepsLayout:
    """The steps on a mobile screen (step.css's "Mobile (Default)" block): an `inline-flex`
    column as wide as its widest step, every step as wide as the column, with its icon (or
    counter) over its content, both centred, and the arrow at the bottom edge's middle, turned
    +45 degrees, to point at the step below."""
    T = TOKENS
    fpx = length(T[size or "medium"])
    line_h = lu_round(float(T["lineHeight"][:-2]) * length(T["emSize"]))
    pad_v, pad_h = length(T["verticalPadding"], fpx), length(T["horizontalPadding"], fpx)
    rule = length(T["borderWidth"])
    radius = length(T["stepsBorderRadius"])
    arrow_size = length(T["arrowSize"], fpx)
    gap = length(T["iconDistance"])            # `margin: 0 0 1rem 0` of the icon and the counter
    n = len(specs)
    if n < 2:
        raise ValueError("a stacked row of one step is not ported (first and last child at once)")
    nat = []
    for i, spec in enumerate(specs):
        c = _content(spec, fpx, line_h, i + 1 if ordered else None, False)
        lead = c["lead"]                       # (kind, width + gap, height, extra) or None
        lead_w = lead[1] - gap if lead else 0.0
        body = c["content"]
        body_w = body[1] if body else 0.0
        h = (lead[2] + gap if lead else 0.0) + (body[2] if body else 0.0)
        nat.append((c, lead_w, body_w, h))
    inner_w = max(max(lw, bw) for _, lw, bw, _ in nat) + 2 * pad_h
    last = n - 1
    heights = [pad_v * 2 + h + (rule if i != last else 0.0) for i, (_, _, _, h) in enumerate(nat)]
    box_w, box_h = inner_w + 2 * rule, sum(heights) + 2 * rule
    steps: list[StepLayout] = []
    y = rule
    for i, ((c, lead_w, body_w, h), spec) in enumerate(zip(nat, specs, strict=True)):
        rect = QRectF(rule, y, inner_w, heights[i])
        st = StepLayout(rect, (pad_v, pad_h, pad_v, pad_h), 0.0, rule if i != last else 0.0,
                        _radii(i == 0, i == last, True, None, radius), font_px=fpx)
        cx0, cw = rule + pad_h, inner_w - 2 * pad_h
        top = y + pad_v
        lead, body = c["lead"], c["content"]
        if lead:
            kind, _, ih, extra = lead
            x = cx0 + _center(cw, lead_w)
            if kind == "icon":
                st.icon = QRectF(x, top, lead_w, ih)
            else:
                st.number = QRectF(x, top, lead_w, ih)
                st.runs.append(Run(str(i + 1), x, top + baseline_of(extra, line_h, 700), extra,
                                   700, "number"))
            top += ih + gap
        if body:
            kind, bw, bh, extra = body
            x = cx0 + _center(cw, bw)
            st.content = QRectF(x, top, bw, bh)
            if kind == "text":
                st.runs.append(Run(spec.text, x, top + baseline_of(fpx, line_h, 400), fpx, 400,
                                   "text"))
            else:
                tpx, dpx, lh_t, lh_d, tw, dw = extra
                ty = top
                if spec.title:        # `.content { text-align: center }`
                    st.title = QRectF(x, ty, bw, lh_t)
                    st.runs.append(Run(spec.title, x + _center(bw, tw), ty + baseline_of(
                        tpx, lh_t, 700), tpx, 700, "title"))
                    ty += lh_t
                if spec.description:
                    if spec.title:
                        ty += length(T["descriptionDistance"], dpx)
                    st.description = QRectF(x, ty, bw, lh_d)
                    st.runs.append(Run(spec.description, x + _center(bw, dw), ty + baseline_of(
                        dpx, lh_d, 400), dpx, 400, "description"))
        if i != last:
            # `bottom: -1.14285714em; right: 50%`, then `translateY(-50%) translateX(50%)
            # rotate(45deg)`: the box's top edge is the padding box's bottom edge and its right
            # edge the padding box's middle, so the turned square is centred on the rule
            right = rule + inner_w / 2
            top_a = y + heights[i] - st.border_bottom
            left_edge, top_edge = snap_edge(right - arrow_size), snap_edge(top_a)
            pw = snap_edge(right) - left_edge
            st.arrow = Arrow(QPointF(left_edge + pw / 2 + arrow_size / 2,
                                     top_edge + pw / 2 - arrow_size / 2), arrow_size,
                             (0.0, rule, rule, 0.0), float(pw), float(pw), angle=45.0)
        steps.append(st)
        y += heights[i]
    return StepsLayout(QRectF(0.0, 0.0, box_w, box_h), steps,
                       _radii(True, True, False, None, radius), line_h, stacked=True)


def layout(specs: list[StepSpec], size: str | None = None, ordered: bool = False,
           vertical: bool = False, fluid: bool = False, attached: str | None = None,
           available_width: float = 920.0, viewport_width: float = 1000.0,
           unstackable: bool = False) -> StepsLayout:
    """The boxes of one row (or column) of steps. On a mobile screen (``viewport_width``) the
    steps are stacked (see ``_layout_stacked``) unless they are ``unstackable``; the
    combinations of that with `vertical`, `fluid` and `attached` are not ported."""
    if is_stacked(viewport_width, unstackable):
        if vertical or fluid or attached:
            raise ValueError("stacked steps are not ported together with vertical, fluid or "
                             "attached steps")
        return _layout_stacked(specs, size, ordered)
    T = TOKENS
    fpx = length(T[size or "medium"])                     # a `.step`'s own font size
    line_h = lu_round(float(T["lineHeight"][:-2]) * length(T["emSize"]))   # the steps' 16 px
    pad_v, pad_h = length(T["verticalPadding"], fpx), length(T["horizontalPadding"], fpx)
    rule = length(T["borderWidth"])
    radius = length(T["stepsBorderRadius"])
    arrow_size = length(T["arrowSize"], fpx)
    n = len(specs)
    nat = []
    for i, spec in enumerate(specs):
        c = _content(spec, fpx, line_h, i + 1 if ordered else None, vertical)
        items = [v for v in (c["lead"], c["content"]) if v is not None]
        w = sum(v[1] for v in items)
        h = max((v[2] for v in items), default=0.0)
        nat.append((c, items, w, h))
    last = n - 1
    # widths: padding + items (+ the rule on the right of every step but the last, in a row)
    widths = [pad_h * 2 + w + (rule if (not vertical and i != last) else 0.0)
              for i, (_, _, w, _) in enumerate(nat)]
    heights = [pad_v * 2 + h + (rule if (vertical and i != last) else 0.0)
               for i, (_, _, _, h) in enumerate(nat)]
    if vertical:
        inner_w = max(widths)
        widths = [inner_w] * n
        box_w = inner_w + 2 * rule
        if fluid or attached:
            box_w = available_width
    else:
        inner_h = max(heights)
        heights = [inner_h] * n
        inner_w = sum(widths)
        box_w = inner_w + 2 * rule
        if fluid or attached:
            box_w = available_width + (2 * rule if attached else 0.0)
            extra = (box_w - 2 * rule) - inner_w
            share = math.floor(extra / n * 64) / 64
            widths = [w + share for w in widths]
    box_h = (sum(heights) if vertical else heights[0]) + 2 * rule
    steps: list[StepLayout] = []
    x, y = rule, rule
    for i, ((c, items, nat_w, nat_h), spec) in enumerate(zip(nat, specs, strict=True)):
        w, h = widths[i], heights[i]
        rect = QRectF(x, y, w, h)
        pad = (pad_v, pad_h, pad_v, pad_h)
        radii = _radii(i == 0, i == last, vertical, attached, radius)
        st = StepLayout(rect, pad, rule if (not vertical and i != last) else 0.0,
                        rule if (vertical and i != last) else 0.0, radii, font_px=fpx)
        inner_x = x + pad_h
        inner_w_step = w - pad_h * 2 - st.border_right
        if vertical:
            cx = inner_x
        else:
            cx = inner_x + _center(inner_w_step, nat_w)
        content_h = h - pad_v * 2 - st.border_bottom
        cy0 = y + pad_v
        for kind, iw, ih, extra in items:
            top = cy0 + _center(content_h, ih)
            if kind == "icon":
                gap = length(T["iconDistance"])
                st.icon = QRectF(cx, top, iw - gap, ih)
            elif kind == "number":
                gap = length(T["iconDistance"])
                st.number = QRectF(cx, top, iw - gap, ih)
                npx = extra
                st.runs.append(Run(str(i + 1), cx, top + baseline_of(npx, line_h, 700), npx,
                                   700, "number"))
            elif kind == "text":
                st.content = QRectF(cx, top, iw, ih)
                st.runs.append(Run(spec.text, cx, top + baseline_of(fpx, line_h, 400), fpx, 400,
                                   "text"))
            else:
                tpx, dpx, lh_t, lh_d, tw, dw = extra
                st.content = QRectF(cx, top, iw, ih)
                ty = top
                if spec.title:
                    st.title = QRectF(cx, ty, iw, lh_t)
                    st.runs.append(Run(spec.title, cx, ty + baseline_of(tpx, lh_t, 700), tpx,
                                       700, "title"))
                    ty += lh_t
                if spec.description:
                    if spec.title:
                        ty += length(T["descriptionDistance"], dpx)
                    st.description = QRectF(cx, ty, iw, lh_d)
                    st.runs.append(Run(spec.description, cx, ty + baseline_of(dpx, lh_d, 400),
                                       dpx, 400, "description"))
            cx += iw
        # the arrow: `top: 50%; right: 0` of the padding box, then translated and turned about
        # the box's own centre, which ends up on the padding box's edge, half way down
        shown = (i != last) if not vertical else spec.active
        if shown:
            # Blink snaps the paint offset of a transformed box (its top-left corner) to whole
            # pixels, and the transform's fractional translation does not survive: so the
            # centre is a whole pixel down and a whole pixel plus the size across
            # (a box is painted between its snapped edges, so a 12.56 px one is 13 px)
            right = x + w - st.border_right
            top = y + (h - st.border_bottom) / 2
            left_edge, top_edge = snap_edge(right - arrow_size), snap_edge(top)
            pw = snap_edge(right) - left_edge
            ph = pw
            st.arrow = Arrow(QPointF(left_edge + pw / 2 + arrow_size / 2,
                                     top_edge + ph / 2 - arrow_size / 2), arrow_size,
                             (0.0, rule, rule, 0.0), float(pw), float(ph))
        steps.append(st)
        if vertical:
            y += h
        else:
            x += w
    return StepsLayout(QRectF(0.0, 0.0, box_w, box_h), steps, _radii(True, True, False,
                                                                     attached, radius), line_h)


def arrow_matrix(size: float, angle: float = -45.0) -> str:
    """The arrow's computed `transform`: `translateY(-50%) translateX(50%) rotate(-45deg)`
    (`rotate(45deg)` of a stacked step's)."""
    c = math.cos(math.radians(angle))
    s = math.sin(math.radians(angle))

    def n(v: float) -> str:
        return f"{round(v, 6) + 0.0:g}"
    return f"matrix({n(c)}, {n(s)}, {n(-s)}, {n(c)}, {n(size / 2)}, {n(-size / 2)})"


# -- widget ---------------------------------------------------------------------------------

class Steps(BoxWidget):
    """`.ui.steps`: ``specs`` in a row (``vertical``: a column). ``ordered`` numbers them,
    ``fluid`` makes the row as wide as ``available_width`` (so does ``attached``, "top" or
    "bottom", plus the two pixels it overhangs). A link step under the pointer takes the hover
    colours (a 0.1 s fade); a click anywhere is an activation, with the index of the step."""

    activated = Signal(int)

    def __init__(self, specs: list[StepSpec], size: str | None = None, ordered: bool = False,
                 vertical: bool = False, fluid: bool = False, attached: str | None = None,
                 available_width: float = 920.0, viewport_width: float = 1000.0,
                 unstackable: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        if size is not None and size not in SIZES:
            raise ValueError(f"unknown steps size {size!r}")
        if attached not in (None, "top", "bottom"):
            raise ValueError(f"unknown attached side {attached!r}")
        self.specs = list(specs)
        if not self.specs:
            raise ValueError("steps need at least one step")
        self.opts = dict(size=size, ordered=ordered, vertical=vertical, fluid=fluid,
                         attached=attached, available_width=available_width,
                         viewport_width=viewport_width, unstackable=unstackable)
        self._hover: int | None = None
        self._layout = layout(self.specs, **self.opts)
        self.margins = (float(OUTSET),) * 4
        self._tracks: list[dict] = []
        dur = ms(TOKENS["defaultDuration"])
        for i, spec in enumerate(self.specs):
            cols = resolve_colours(spec)
            per = {}
            for part in ("step", "arrow"):
                per[part] = {
                    "background-color": Track(self, "background-color", cols.background, dur,
                                              TOKENS["defaultEasing"], self.update),
                    "color": Track(self, "color", cols.colour, dur, TOKENS["defaultEasing"],
                                   self.update),
                    "opacity": Track(self, "opacity", 1.0, dur, TOKENS["defaultEasing"],
                                     self.update),
                    "box-shadow": Track(self, "box-shadow", 0.0, dur, TOKENS["defaultEasing"],
                                        self.update)}
            self._tracks.append(per)
        self.setMouseTracking(True)
        b = self._layout.box
        self.resize(round(b.width() + 2 * OUTSET), round(b.height() + 2 * OUTSET))

    # -- state ---------------------------------------------------------------------------
    def layout_now(self) -> StepsLayout:
        return self._layout

    def box_dict(self) -> dict:
        b = self._layout.box
        return {"x": self.margins[3], "y": self.margins[0], "width": b.width(),
                "height": b.height()}

    def state(self) -> str:
        if self._hover is None:
            return "default"
        return "hover-active" if self.specs[self._hover].active else "hover"

    def hover_index(self) -> int:
        """The index of the step under the pointer (a disabled one lets the pointer through), or -1."""
        return -1 if self._hover is None else self._hover

    def tracks(self) -> list[Track]:
        return [t for per in self._tracks for part in per.values() for t in part.values()]

    def colours(self, i: int) -> Colours:
        return resolve_colours(self.specs[i], self._hover == i)

    def _retarget(self) -> None:
        for i, per in enumerate(self._tracks):
            cols = self.colours(i)
            for part in per.values():
                part["background-color"].retarget(cols.background)
                part["color"].retarget(cols.colour)
        self.update()

    def set_hover(self, index: int | None) -> None:
        if index is not None and (self.specs[index].disabled or not self.specs[index].link):
            index = None
        if index != self._hover:
            self._hover = index
            self._retarget()

    def background_of(self, i: int, part: str = "step") -> QColor:
        """The background now (a fade in flight included)."""
        return self._tracks[i][part]["background-color"].value

    def colour_of(self, i: int, part: str = "step") -> QColor:
        return self._tracks[i][part]["color"].value

    def _step_at(self, pos: QPointF) -> int | None:
        o = self.margins[3]
        p = QPointF(pos.x() - o, pos.y() - o)
        for i, st in enumerate(self._layout.steps):
            if st.rect.contains(p) and not self.specs[i].disabled:
                return i
        return None

    # -- events --------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(self._step_at(event.position()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._step_at(event.position())
        self.activated.emit(-1 if i is None else i)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        paint_steps(p, self._layout, self.specs, self.margins[3], self)
        p.end()


def paint_steps(p: QPainter, lay: StepsLayout, specs, origin: float,
                widget: "Steps | None" = None) -> None:
    """Paint the steps with their border box's top-left at (origin, origin)."""
    T = TOKENS
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(origin, origin)
    rule = colour(T["borderColor"])
    # the steps' own border: a ring, its radius 4 px outside and 3 px inside
    outer = rounded(snap(lay.box), lay.radius)
    bw = length(T["borderWidth"])
    inner = rounded(snap(lay.box).adjusted(bw, bw, -bw, -bw),
                    tuple(max(r - bw, 0.0) for r in lay.radius))
    p.fillPath(outer.subtracted(inner), rule)
    exposed = exposed_now()             # (in the widget's coordinates: ``origin`` off the steps')
    for i, (st, spec) in enumerate(zip(lay.steps, specs, strict=True)):
        if not (exposed.meets(st.rect.translated(origin, origin), st.font_px)
                or any(exposed.meets_text(origin + run.x, origin + run.baseline, run.text, run.px,
                                          run.weight) for run in st.runs)):
            continue
        cols = widget.colours(i) if widget is not None else resolve_colours(spec)
        bg = widget.background_of(i) if widget is not None else cols.background
        col = widget.colour_of(i) if widget is not None else cols.colour
        r = snap(st.rect)
        p.fillPath(rounded(r, st.radii), bg)
        if st.border_right:
            p.fillRect(QRectF(r.right() - st.border_right, r.top(), st.border_right, r.height()),
                       rule)
        if st.border_bottom:
            p.fillRect(QRectF(r.left(), r.bottom() - st.border_bottom, r.width(),
                              st.border_bottom), rule)
        live = {"title": cols.title, "description": cols.description, "text": col,
                "number": cols.number}
        for role in ("title", "number"):          # inherited from the step: follow its fade
            if live[role] == cols.colour:
                live[role] = col
        for run in st.runs:
            p.setFont(font(run.px, run.weight))
            p.setPen(live[run.role])
            draw_text(p, QPointF(run.x, run.baseline), run.text)
        if st.icon is not None:
            size = max(round(st.icon.height()), 1)
            glyph = col if (not spec.completed and cols.glyph == cols.colour) else cols.glyph
            img = _icon.render(COMPLETED_ICON if spec.completed else spec.icon, size, glyph)
            p.drawImage(QPointF(st.icon.center().x() - size / 2, st.icon.y()), img)
    # the arrows (z-index 2) over every step
    for i, (st, spec) in enumerate(zip(lay.steps, specs, strict=True)):
        if st.arrow is None:
            continue
        reach = st.arrow.width + st.arrow.height        # (more than half its diagonal)
        if not exposed.meets(QRectF(st.arrow.centre, QSizeF(0.0, 0.0)).translated(origin, origin),
                             reach):
            continue
        bg = widget.background_of(i, "arrow") if widget is not None else \
            resolve_colours(spec).background
        paint_arrow(p, st.arrow, bg, rule)
    p.translate(-origin, -origin)


def arrow_shape(a: Arrow) -> tuple[QPainterPath, QPainterPath]:
    """The arrow's fill and its two rules, in the box's own coordinates (centred on the
    origin), before the transform."""
    hw, hh = a.width / 2, a.height / 2
    fill = QPainterPath()
    fill.addRect(QRectF(-hw, -hh, a.width, a.height))
    t, r, b, left = a.border
    ring = QPainterPath()
    # The two rules overlap in the corner at the arrow's point: with the default odd-even
    # rule that square is a hole (the point looked blunt next to Chromium's), so the union
    # takes the winding rule.
    ring.setFillRule(Qt.FillRule.WindingFill)
    ring.addRect(QRectF(hw - r, -hh, r, a.height))         # the right rule
    ring.addRect(QRectF(-hw, hh - b, a.width, b))          # the bottom rule
    return fill, ring.simplified()


def paint_arrow(p: QPainter, a: Arrow, background: QColor, rule: QColor) -> None:
    p.save()
    t = QTransform()
    t.translate(a.centre.x(), a.centre.y())
    t.rotate(a.angle)
    p.setTransform(t, True)
    fill, ring = arrow_shape(a)
    p.fillPath(fill, background)
    p.fillPath(ring, rule)
    p.restore()


def declared_transitions(widget: Steps) -> list[dict]:
    """Read the timing back from the live animations (tier 3), for every step (part ``s<n>``)
    and every arrow that is shown (part ``arrow<n>``)."""
    out = []
    for i, (per, st) in enumerate(zip(widget._tracks, widget.layout_now().steps, strict=True),
                                  start=1):
        for part, tracks in per.items():
            if part == "arrow" and st.arrow is None:
                continue
            for prop in TRANSITION_PROPS:
                track = tracks[prop]
                curve = track.anim.easingCurve()
                spec = next(s for s in TRANSITIONS if s["part"] == part and s["property"] == prop)
                out.append({"part": f"{'s' if part == 'step' else 'arrow'}{i}", "property": prop,
                            "duration_ms": float(track.anim.duration()),
                            "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                            "bezier": bezier_of(curve)})
    return out

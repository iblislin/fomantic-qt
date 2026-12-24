# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.card` and `.ui.cards`: an `.image`, a `.content` (a `.header`, a `.meta` of spans,
a `.description`) and an `.extra.content` line; `fluid`, `centered`, `raised`, `basic`, `inverted`,
the 15 colours (a 2 px coloured line under the card), `link` cards (the pointer lifts a card 3 px
and darkens its shadow) and `ui N cards` groups of one to ten columns.

Every value comes from ``TOKENS`` (the card's LESS scope: site.variables then card.variables);
``resolve`` and ``layout_card`` flatten card.css's cascade. The viewport rules take the
viewport's width (``viewport_width``): `ui <count> doubling cards` (fewer, wider cards per line
on a tablet and on a mobile screen) and `ui stackable cards` (below 768 px the group is a block
and every card is as wide as it, 1em from each side). `horizontal` puts the image (150 px wide)
beside the content on a first flex line and the extra content on a second; its `width: 400px` is
held to `max-width: 100%` of its container, so a narrow viewport makes it narrower. Not ported:
a horizontal card stretched to a taller row (its flex lines share the extra height), a
horizontal card with a count, `doubling`, `stackable`, `fluid` or `centered`, sizes, `disabled`
and `loading`, buttons and dimmers inside a card, and the rules that combine `basic` or
`inverted` with a colour or `link`.

A card is a column flex container: the image (`flex: 0 0 auto`), the content (`flex-grow: 1`, so
a card in a row of taller ones grows there) and the extra content. The content is a block holding,
in order, the `.header` block (a negative top margin of -0.21425em of its own font size), the
`.meta` line, and the `.description` (0.5em below either). Lengths in `em` are float32 products
truncated to 1/64 px, as Chromium stores them.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import (Box, Exposed, Shadow, draw_text, font, paint_box, rounded, shadow_pad,
                              text_width)
from fomantic_qt._css import Track, bezier_of, colour, mix, ms, px, mark_px, px_unit
from fomantic_qt._timing import timing
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_round
from fomantic_qt.text import inline_box

__all__ = ["Cards", "CardSpec", "CardStyle", "TOKENS", "COUNTS", "COLOURS", "TRANSITIONS",
           "PAINT_OUTSET", "arrange", "layout_card", "resolve", "declared_transitions"]

TOKENS: dict[str, str] = {
    "shadowDistance": "1px",
    "shadowBoxShadow": "0 1px 3px 0 #d4d4d5",
    "display": "flex",
    "background": "#fff",
    "borderRadius": "0.28571429rem",
    "margin": "1em 0",
    "minHeight": "0",
    "padding": "0",
    "width": "290px",
    "borderWidth": "1px",
    "borderShadow": "0 0 0 1px #d4d4d5",
    "boxShadow": "0 1px 3px 0 #d4d4d5, 0 0 0 1px #d4d4d5",
    "border": "none",
    "transition": "box-shadow 0.1s ease, transform 0.1s ease",
    "horizontalSpacing": "1em",
    "rowSpacing": "1.75em",
    "groupMargin": "-0.875em -0.5em",
    "groupDisplay": "flex",
    "groupCardFloat": "none",
    "groupCardDisplay": "flex",
    "groupCardMargin": "0.875em 0.5em",
    "consecutiveGroupDistance": "0.875em",
    "imageBackground": "rgba(0, 0, 0, 0.05)",
    "imagePadding": "0",
    "imageBorder": "none",
    "imageBoxShadow": "none",
    "contentDivider": "1px solid rgba(34, 36, 38, 0.1)",
    "contentMargin": "0",
    "contentBackground": "none",
    "contentPadding": "1em",
    "contentFontSize": "1em",
    "contentBorderRadius": "0",
    "contentBoxShadow": "none",
    "contentBorder": "none",
    "headerFontWeight": "bold",
    "headerFontSize": "1.28571429em",
    "headerLineHeightOffset": "-0.21425em",
    "headerColor": "rgba(0, 0, 0, 0.85)",
    "metaFontSize": "1em",
    "metaSpacing": "0.3em",
    "metaColor": "rgba(0, 0, 0, 0.4)",
    "headerLinkColor": "rgba(0, 0, 0, 0.85)",
    "headerLinkHoverColor": "#1e70bf",
    "metaLinkColor": "rgba(0, 0, 0, 0.4)",
    "metaLinkHoverColor": "rgba(0, 0, 0, 0.87)",
    "descriptionDistance": "0.5em",
    "descriptionColor": "rgba(0, 0, 0, 0.68)",
    "paragraphDistance": "0.5em",
    "extraDivider": "1px solid rgba(0, 0, 0, 0.05)",
    "extraBackground": "none",
    "extraPosition": "static",
    "extraWidth": "auto",
    "extraTop": "0",
    "extraLeft": "0",
    "extraMargin": "0",
    "extraPadding": "0.75em 1em",
    "extraBoxShadow": "none",
    "extraColor": "rgba(0, 0, 0, 0.4)",
    "extraTransition": "color 0.1s ease",
    "extraLinkColor": "rgba(0, 0, 0, 0.4)",
    "extraLinkHoverColor": "#1e70bf",
    "linkHoverBackground": "#fff",
    "linkHoverBorder": "none",
    "linkHoverRaiseDistance": "3px",
    "linkHoverTransform": "translateY(-3px)",
    "shadowHoverBoxShadow": "0 1px 3px 0 #bcbdbd",
    "linkHoverBoxShadow": "0 1px 3px 0 #bcbdbd, 0 0 0 1px #d4d4d5",
    "raisedShadow": "0 0 0 1px #d4d4d5, 0 2px 4px 0 rgba(34, 36, 38, 0.12), "
                    "0 2px 10px 0 rgba(34, 36, 38, 0.15)",
    "raisedShadowHover": "0 0 0 1px #d4d4d5, 0 2px 4px 0 rgba(34, 36, 38, 0.15), "
                         "0 2px 10px 0 rgba(34, 36, 38, 0.25)",
    "basicRaisedShadow": "0 2px 4px 0 rgba(34, 36, 38, 0.12), 0 2px 10px 0 rgba(34, 36, 38, 0.15)",
    "basicRaisedShadowHover": "0 2px 4px 0 rgba(34, 36, 38, 0.15), "
                              "0 2px 10px 0 rgba(34, 36, 38, 0.25)",
    "wideCardSpacing": "1em",
    "cardSpacing": "0.75em",
    "smallCardSpacing": "0.5em",
    "oneCardSpacing": "0",
    "twoCardSpacing": "1em",
    "threeCardSpacing": "1em",
    "fourCardSpacing": "0.75em",
    "fiveCardSpacing": "0.75em",
    "sixCardSpacing": "0.75em",
    "sevenCardSpacing": "0.5em",
    "eightCardSpacing": "0.5em",
    "nineCardSpacing": "0.5em",
    "tenCardSpacing": "0.5em",
    "oneCard": "100%",
    "oneCardOffset": "0",
    "twoCard": "calc(50% - 2em)",
    "twoCardOffset": "-1em",
    "threeCard": "calc(33.33333333333333% - 2em)",
    "threeCardOffset": "-1em",
    "fourCard": "calc(25% - 1.5em)",
    "fourCardOffset": "-0.75em",
    "fiveCard": "calc(20% - 1.5em)",
    "fiveCardOffset": "-0.75em",
    "sixCard": "calc(16.666666666666664% - 1.5em)",
    "sixCardOffset": "-0.75em",
    "sevenCard": "calc(14.285714285714285% - 1em)",
    "sevenCardOffset": "-0.5em",
    "eightCard": "calc(12.5% - 1em)",
    "eightCardOffset": "-0.5em",
    "nineCard": "calc(11.11111111111111% - 1em)",
    "nineCardOffset": "-0.5em",
    "tenCard": "calc(10% - 1em)",
    "tenCardOffset": "-0.5em",
    "coloredShadowDistance": "2px",
    "invertedBackground": "#1b1c1d",
    "invertedContentDivider": "1px solid rgba(255, 255, 255, 0.15)",
    "invertedHeaderColor": "rgba(255, 255, 255, 0.9)",
    "invertedHeaderLinkColor": "rgba(255, 255, 255, 0.9)",
    "invertedHeaderLinkHoverColor": "#1e70bf",
    "invertedDescriptionColor": "rgba(255, 255, 255, 0.8)",
    "invertedMetaColor": "rgba(255, 255, 255, 0.7)",
    "invertedMetaLinkColor": "rgba(255, 255, 255, 0.7)",
    "invertedMetaLinkHoverColor": "#ffffff",
    "invertedExtraColor": "rgba(255, 255, 255, 0.7)",
    "invertedExtraLinkColor": "rgba(255, 255, 255, 0.5)",
    "invertedExtraDivider": "1px solid rgba(255, 255, 255, 0.15)",
    "invertedLinkHoverBackground": "#1b1c1d",
    "invertedBoxShadow": "0 1px 3px 0 #555, 0 0 0 1px #555",
    "emSize": "14px",
    "lineHeight": "1.4285em",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "horizontalMinWidth": "270px",
    "horizontalWidth": "400px",
    "horizontalImageWidth": "150px",
    # the media queries of `doubling` and `stackable` (site.variables): a mobile screen is up
    # to 767.98 px, a tablet from 768 to 991.98 px
    "tabletBreakpoint": "768px",
    "largestMobileScreen": "767.98px",
    "largestTabletScreen": "991.98px",
    "defaultDuration": "0.1s",
    "defaultEasing": "ease",
    "primaryColor": "#2185d0",
    "primaryColorHover": "#1678c2",
    "secondaryColor": "#1b1c1d",
    "secondaryColorHover": "#27292a",
    "red": "#db2828",
    "redHover": "#d01919",
    "orange": "#f2711c",
    "orangeHover": "#f26202",
    "yellow": "#fbbd08",
    "yellowHover": "#eaae00",
    "olive": "#b5cc18",
    "oliveHover": "#a7bd0d",
    "green": "#21ba45",
    "greenHover": "#16ab39",
    "teal": "#00b5ad",
    "tealHover": "#009c95",
    "blue": "#2185d0",
    "blueHover": "#1678c2",
    "violet": "#6435c9",
    "violetHover": "#5829bb",
    "purple": "#a333c8",
    "purpleHover": "#9627ba",
    "pink": "#e03997",
    "pinkHover": "#e61a8d",
    "brown": "#a5673f",
    "brownHover": "#975b33",
    "grey": "#767676",
    "greyHover": "#838383",
    "black": "#1b1c1d",
    "blackHover": "#27292a",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "basicRaisedShadow", "basicRaisedShadowHover", "borderShadow", "borderWidth",
        "boxShadow", "coloredShadowDistance", "contentDivider", "extraDivider",
        "horizontalImageWidth", "horizontalMinWidth", "horizontalWidth", "invertedBoxShadow",
        "invertedContentDivider", "invertedExtraDivider", "largestMobileScreen",
        "largestTabletScreen", "linkHoverBoxShadow", "linkHoverRaiseDistance",
        "linkHoverTransform", "raisedShadow", "raisedShadowHover", "shadowBoxShadow",
        "shadowDistance", "shadowHoverBoxShadow", "tabletBreakpoint", "width")

COUNTS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")
# `.ui.eight.cards > .card` and `.ui.nine.cards > .card` carry a font size of their own: literals
# in card.less, not variables.
COUNT_FONT_PX = {"eight": 11.0, "nine": 10.0}
PAINT_OUTSET = 18   # px: raised's 10 px blur (3 sigma) and 2 px offset, rounded up

# `Doubling` in card.css: what `ui <count> doubling cards` sets on a mobile screen and on a
# tablet, (the group's side margin, a card's `width`, a card's side margin). The last rule
# written for a count wins (the tablet block writes `eight` twice), and the tablet block has no
# `seven`: seven doubling cards stay seven on a tablet.
DOUBLING_MOBILE: dict[str, tuple[str, str, str]] = {
    "two": ("0", "100%", "0"),
    **{c: ("-1em", "calc(50% - 2em)", "1em") for c in ("three", "four", "five", "six")},
    **{c: ("-1em", "calc(33.33333333333333% - 2em)", "1em")
       for c in ("seven", "eight", "nine", "ten")},
}
DOUBLING_TABLET: dict[str, tuple[str, str, str]] = {
    "two": ("0", "100%", "0"),
    **{c: ("-1em", "calc(50% - 2em)", "1em") for c in ("three", "four")},
    **{c: ("-1em", "calc(33.33333333333333% - 2em)", "1em") for c in ("five", "six")},
    **{c: ("-0.75em", "calc(25% - 1.5em)", "0.75em") for c in ("eight", "nine")},
    "ten": ("-0.75em", "calc(20% - 1.5em)", "0.75em"),
}


def device(viewport_width: float) -> str:
    """`mobile` (up to 767.98 px), `tablet` (768 to 991.98 px) or `computer` (above): the media
    queries of card.css's `doubling` and `stackable` rules."""
    if viewport_width <= px(TOKENS["largestMobileScreen"]):
        return "mobile"
    if viewport_width <= px(TOKENS["largestTabletScreen"]):
        return "tablet"
    return "computer"

# Machine-readable animation table (tier 3): every card transitions `box-shadow` and `transform`
# (`transition: box-shadow 0.1s ease, transform 0.1s ease`); an `a.header` fades its colour
# (`.content a:not(.ui) { transition: color 0.1s ease }`). Durations and easings are the
# `defaultDuration` / `defaultEasing` tokens.
TRANSITIONS: list[dict] = [
    {"part": "card", "property": "box-shadow", "delay_ms": 0.0},
    {"part": "card", "property": "transform", "delay_ms": 0.0},
    {"part": "header", "property": "color", "delay_ms": 0.0},
]


# -- lengths --------------------------------------------------------------------------------

def _lu(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, truncated toward zero
    (-0.21425em of 18 px is -3.84375, not -3.859375)."""
    return math.trunc(v * 64) / 64


def f32(v: float) -> float:
    return float(np.float32(v))


def length(value: str, em: float | None = None, root: float | None = None) -> float:
    """A token length in px: `px`, `em` (of ``em``), `rem` (of the page's ``root`` px). An `em` or
    `rem` is a float32 product truncated to a LayoutUnit."""
    em = root_px() if em is None else em
    root = root_px() if root is None else root
    v = value.strip()
    if v in ("0", "0px"):
        return 0.0
    if v.endswith("rem"):
        return _lu(f32(f32(float(v[:-3])) * f32(root)))
    if v.endswith("em"):
        return _lu(f32(f32(float(v[:-2])) * f32(em)))
    if v.endswith("px"):
        return float(v[:-2]) * px_unit(v)
    raise ValueError(f"not a length: {value!r}")


def box4(value: str, em: float | None = None) -> tuple[float, float, float, float]:
    """A `margin` / `padding` shorthand as top, right, bottom, left."""
    v = [length(p, em) for p in value.split()]
    if len(v) == 1:
        return (v[0],) * 4
    if len(v) == 2:
        return v[0], v[1], v[0], v[1]
    if len(v) == 3:
        return v[0], v[1], v[2], v[1]
    return v[0], v[1], v[2], v[3]


_CALC = re.compile(r"calc\(([\d.]+)% - ([\d.]+)em\)")


def width_of(value: str, base: float, em: float) -> float:
    """A card `width` token (`100%`, `calc(33.33333333333333% - 2em)`, `290px`) in px; ``base`` is
    the percentage's base, the group's content width."""
    v = value.strip()
    if v.endswith("px"):
        return float(v[:-2]) * px_unit(v)
    if v.endswith("%") and "calc" not in v:
        return _lu(float(v[:-1]) / 100.0 * base)
    m = _CALC.fullmatch(v)
    if not m:
        raise ValueError(f"not a card width: {value!r}")
    # a calc() sums in double precision: 33.33333333333333% of 828 is 275.99999999999994,
    # which truncates to 275.984375, where a float32 product would give 276
    return _lu(float(m.group(1)) / 100.0 * base - length(f"{m.group(2)}em", em))


def _split_commas(value: str) -> list[str]:
    out, depth, cur = [], 0, []
    for ch in value:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def shadows(value: str) -> list[Shadow]:
    """'x y blur spread colour, ...' (px lengths, no inset; `none`: no shadow) -> [Shadow]."""
    if value.strip() == "none":
        return []
    out, unit = [], px_unit(value)     # taken before _split_commas drops the CssPx mark
    for part in _split_commas(value):
        x, y, blur, spread, rest = part.split(None, 4)
        out.append(Shadow(*(float(v[:-2]) * unit if v.endswith("px") else float(v)
                            for v in (x, y, blur, spread)), colour(rest)))
    return out


def lerp_shadows(a: list[Shadow], b: list[Shadow], t: float) -> list[Shadow]:
    """CSS interpolates two `box-shadow` lists of equal length shadow by shadow."""
    if len(a) != len(b):
        raise ValueError("box-shadow lists of different length are not interpolated here")
    return [Shadow(s.x + (e.x - s.x) * t, s.y + (e.y - s.y) * t, s.blur + (e.blur - s.blur) * t,
                   s.spread + (e.spread - s.spread) * t, mix(s.colour, e.colour, t), s.inset)
            for s, e in zip(a, b, strict=True)]


# -- a card's style ------------------------------------------------------------------------------

def colour_tokens(name: str) -> tuple[str, str]:
    """The tokens holding a card colour's value and its hover value."""
    if name not in COLOURS:
        raise ValueError(f"unknown card colour {name!r}")
    base = {"primary": "primaryColor", "secondary": "secondaryColor"}.get(name, name)
    return base, base + "Hover"


@dataclass
class CardStyle:
    """What card.css's cascade gives one card, flattened (lengths in px)."""
    font_px: float
    background: QColor
    hover_background: QColor
    shadows: list[Shadow]
    hover_shadows: list[Shadow]
    radius: float
    divider: QColor                # the content's border-top
    extra_divider: QColor
    header: QColor
    header_hover: QColor
    meta: QColor
    description: QColor
    extra: QColor                  # the extra content's own colour
    extra_link: QColor
    lift: float                    # the hover transform's translateY (negative: up)
    link: bool


def resolve(font_px: float | None = None, *, raised: bool = False, basic: bool = False,
            inverted: bool = False, colour_name: str | None = None,
            link: bool = False) -> CardStyle:
    """card.css's cascade for one card. `raised`, `basic`, a colour and `inverted` are each
    ported alone (the rules that combine them are not), and an inverted link card is not ported:
    its hover shadow comes from a rule more specific than `inverted`'s."""
    font_px = root_px() if font_px is None else font_px
    T = TOKENS
    if sum(map(bool, (raised, basic, colour_name, inverted))) > 1:
        raise ValueError("raised, basic, coloured and inverted cards are not combined")
    if inverted and link:
        raise ValueError("an inverted link card is not ported")
    shadow, hover = T["boxShadow"], T["linkHoverBoxShadow"]
    bg = hover_bg = colour(T["background"])
    divider = colour(T["contentDivider"].split(None, 2)[2])
    extra_divider = colour(T["extraDivider"].split(None, 2)[2])
    header, header_hover = colour(T["headerColor"]), colour(T["headerLinkHoverColor"])
    meta, desc = colour(T["metaColor"]), colour(T["descriptionColor"])
    extra, extra_link = colour(T["extraColor"]), colour(T["extraLinkColor"])
    if raised:
        shadow, hover = T["raisedShadow"], T["raisedShadowHover"]
    elif basic:
        shadow = hover = "none"
    elif colour_name:
        own, own_hover = colour_tokens(colour_name)
        d = T["coloredShadowDistance"]
        shadow = f"{T['borderShadow']}, 0 {d} 0 0 {T[own]}, {T['shadowBoxShadow']}"
        hover = f"{T['borderShadow']}, 0 {d} 0 0 {T[own_hover]}, {T['shadowHoverBoxShadow']}"
    elif inverted:
        shadow = hover = T["invertedBoxShadow"]
        bg = hover_bg = colour(T["invertedBackground"])
        divider = colour(T["invertedContentDivider"].split(None, 2)[2])
        extra_divider = colour(T["invertedExtraDivider"].split(None, 2)[2])
        header, header_hover = colour(T["invertedHeaderColor"]), colour(
            T["invertedHeaderLinkHoverColor"])
        meta, desc = colour(T["invertedMetaColor"]), colour(T["invertedDescriptionColor"])
        extra, extra_link = colour(T["invertedExtraColor"]), colour(T["invertedExtraLinkColor"])
    return CardStyle(
        font_px=font_px, background=bg, hover_background=hover_bg, shadows=shadows(shadow),
        hover_shadows=shadows(hover), radius=length(T["borderRadius"]), divider=divider,
        extra_divider=extra_divider, header=header, header_hover=header_hover, meta=meta,
        description=desc, extra=extra, extra_link=extra_link,
        lift=-px(T["linkHoverRaiseDistance"]) if link else 0.0, link=link)


# -- the content -----------------------------------------------------------------------------

@dataclass
class CardSpec:
    """One card: an optional ``image``, a ``header`` (a link when ``header_link``), ``meta``
    spans, ``description`` paragraphs and ``extra`` links; ``colour`` / ``raised`` for a
    `ui cards > .red.card`."""
    header: str | None = None
    image: QImage | None = None
    header_link: bool = False
    meta: tuple[str, ...] = ()
    description: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()
    colour: str | None = None
    raised: bool = False


@dataclass
class Run:
    """One piece of text (its left edge and baseline) and the colour role it paints in."""
    text: str
    x: float
    baseline: float
    px: float
    weight: int
    role: str          # header | meta | description | extra


@dataclass
class CardLayout:
    """One card's boxes, in CSS px from the top-left of its border box."""
    width: float
    height: float
    image: QRectF | None                  # border box of `.image`
    content: QRectF | None                # border box of `.content` (its border-top included)
    content_border: float
    img: QRectF | None = None             # the `<img>` inside `.image` (None: the whole of it)
    horizontal: bool = False              # `ui horizontal card`: the image beside the content
    header: QRectF | None = None          # the block `.header`
    meta: QRectF | None = None
    meta_spans: list[QRectF] = field(default_factory=list)
    description: QRectF | None = None
    paragraphs: list[QRectF] = field(default_factory=list)
    extra: QRectF | None = None
    extra_links: list[QRectF] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)


def text_baseline(font_px: float, line_height: float, weight: int) -> int:
    """The baseline of a line, from its top: the font's rounded ascent plus the half-leading,
    floored (Chromium)."""
    a, d = inline_box(font_px, weight)
    return math.floor((line_height - (a + d)) / 2) + a


def wrap_break(text: str, width: float, px_size: float, weight: int) -> list[str]:
    """Break ``text`` into lines no wider than ``width``, as `word-wrap: break-word` (a card's)
    does: at spaces first, and a word that does not fit a line of its own is cut where the line
    is full."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}" if cur else word
        if text_width(cand, px_size, weight) <= width + 1e-6:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        while text_width(word, px_size, weight) > width + 1e-6 and len(word) > 1:
            n = 1
            while n < len(word) - 1 and text_width(word[:n + 1], px_size, weight) <= width + 1e-6:
                n += 1
            lines.append(word[:n])
            word = word[n:]
        cur = word
    if cur:
        lines.append(cur)
    return lines


def page_line_height() -> float:
    """The page's `line-height: 1.4285em`, inherited as the computed 19.999 px: a 20 px line."""
    return lu_round(float(TOKENS["lineHeight"][:-2]) * length(TOKENS["emSize"]))


def _shift(lay: CardLayout, dx: float, dy: float) -> None:
    """Move every box and run of ``lay`` by (dx, dy)."""
    def move(r):
        return r.translated(dx, dy) if r is not None else None
    lay.image, lay.content, lay.header = move(lay.image), move(lay.content), move(lay.header)
    lay.meta, lay.description, lay.extra = move(lay.meta), move(lay.description), move(lay.extra)
    lay.meta_spans = [r.translated(dx, dy) for r in lay.meta_spans]
    lay.paragraphs = [r.translated(dx, dy) for r in lay.paragraphs]
    lay.extra_links = [r.translated(dx, dy) for r in lay.extra_links]
    for run in lay.runs:
        run.x += dx
        run.baseline += dy


def _layout_horizontal(spec: CardSpec, font_px: float, width: float, grow: float) -> CardLayout:
    """A `horizontal` card: a `flex-flow: row wrap` container. The first line holds the image
    (150 px wide, its `<img>` as tall as the picture's aspect says) and the content (`flex-basis:
    1px`, so it takes the rest of the line, with no divider above it); the extra content has a
    line of its own (`flex-basis: 100%`). Both items of the first line are as tall as the line."""
    T = TOKENS
    if grow:
        raise ValueError("a horizontal card stretched to a taller row is not ported (its flex "
                         "lines would share the extra height)")
    img_w = length(T["horizontalImageWidth"])
    lay = CardLayout(width, 0.0, None, None, 0.0, horizontal=True)
    has_body = bool(spec.header or spec.meta or spec.description)
    content_w = width - img_w if spec.image is not None else width
    body = layout_card(CardSpec(header=spec.header, header_link=spec.header_link, meta=spec.meta,
                                description=spec.description), font_px, content_w) \
        if has_body else None
    img_h = _lu(spec.image.height() * img_w / spec.image.width()) if spec.image else 0.0
    line_h = max(img_h, body.height if body else 0.0)
    if body is not None and line_h > body.height:            # the content stretches to the line
        body = layout_card(CardSpec(header=spec.header, header_link=spec.header_link,
                                    meta=spec.meta, description=spec.description), font_px,
                           content_w, grow=line_h - body.height)
    if spec.image is not None:
        lay.image = QRectF(0.0, 0.0, img_w, line_h)
        lay.img = QRectF(0.0, 0.0, img_w, img_h)
    if body is not None:
        _shift(body, img_w if spec.image is not None else 0.0, 0.0)
        for name in ("content", "header", "meta", "description"):
            setattr(lay, name, getattr(body, name))
        lay.meta_spans, lay.paragraphs, lay.runs = body.meta_spans, body.paragraphs, body.runs
        lay.content_border = body.content_border
    y = line_h
    if spec.extra:
        tail = layout_card(CardSpec(extra=spec.extra), font_px, width)
        _shift(tail, 0.0, y)
        lay.extra, lay.extra_links = tail.extra, tail.extra_links
        lay.runs += tail.runs
        y += tail.height
    lay.height = y
    return lay


def layout_card(spec: CardSpec, font_px: float, width: float, grow: float = 0.0,
                horizontal: bool = False) -> CardLayout:
    """Lay out one card ``width`` wide. ``grow``: extra height the `.content` takes up (a card
    stretched to its row; `flex-grow: 1`). ``horizontal``: a `ui horizontal card`."""
    if horizontal:
        return _layout_horizontal(spec, font_px, width, grow)
    T = TOKENS
    em = font_px
    line_h = page_line_height()
    img_h = 0.0
    lay = CardLayout(width, 0.0, None, None, 0.0)
    if spec.image is not None:
        img_h = _lu(spec.image.height() * width / spec.image.width())
        lay.image = QRectF(0.0, 0.0, width, img_h)
    y = img_h
    pad = box4(T["contentPadding"], em)
    if spec.header or spec.meta or spec.description:
        border = px(T["contentDivider"].split()[0]) if y > 0 else 0.0
        top = y + border + pad[0]
        cx, cw = pad[3], width - pad[3] - pad[1]
        cursor = 0.0
        prev = False
        if spec.header:
            hpx = f32(f32(1.28571429) * f32(em))
            hlh = lu_round(f32(f32(1.28571429) * f32(hpx)))
            cursor += _lu(f32(f32(-0.21425) * f32(hpx)))
            lines = wrap_break(spec.header, cw, hpx, 700)
            b_head = text_baseline(hpx, hlh, 700)
            for j, line in enumerate(lines):
                lay.runs.append(Run(line, cx, top + cursor + j * hlh + b_head, hpx, 700,
                                    "header"))
            lay.header = QRectF(cx, top + cursor, cw, len(lines) * hlh)
            cursor += len(lines) * hlh
            prev = True
        if spec.meta:
            lay.meta = QRectF(cx, top + cursor, cw, line_h)
            base = top + cursor + text_baseline(em, line_h, 400)
            a, d = inline_box(em, 400)
            x, gap = cx, length(T["metaSpacing"], em)
            for i, text in enumerate(spec.meta):
                w = lu_round(text_width(text, em, 400))
                lay.meta_spans.append(QRectF(x, base - a, w, a + d))
                lay.runs.append(Run(text, x, base, em, 400, "meta"))
                x += w + (gap if i < len(spec.meta) - 1 else 0.0)
            cursor += line_h
            prev = True
        if spec.description:
            cursor += length(T["descriptionDistance"], em) if prev else 0.0
            dtop = cursor
            b_line = text_baseline(em, line_h, 400)
            p_gap = length(T["paragraphDistance"], em)
            for i, para in enumerate(spec.description):
                lines = wrap_break(para, cw, em, 400)
                ptop = cursor
                for j, line in enumerate(lines):
                    lay.runs.append(Run(line, cx, top + ptop + j * line_h + b_line, em, 400,
                                        "description"))
                lay.paragraphs.append(QRectF(cx, top + ptop, cw, len(lines) * line_h))
                cursor = ptop + len(lines) * line_h + (
                    p_gap if i < len(spec.description) - 1 else 0.0)
            lay.description = QRectF(cx, top + dtop, cw, cursor - dtop)
        content_h = border + pad[0] + cursor + pad[2] + grow
        lay.content = QRectF(0.0, y, width, content_h)
        lay.content_border = border
        y += content_h
    elif grow:
        raise ValueError("a card without content has nothing to stretch")
    if spec.extra:
        ep = box4(T["extraPadding"], em)
        border = px(T["extraDivider"].split()[0])
        lay.extra = QRectF(0.0, y, width, border + ep[0] + line_h + ep[2])
        base = y + border + ep[0] + text_baseline(em, line_h, 400)
        a, d = inline_box(em, 400)
        x = ep[3]
        for text in spec.extra:
            w = lu_round(text_width(text, em, 400))
            lay.extra_links.append(QRectF(x, base - a, w, a + d))
            lay.runs.append(Run(text, x, base, em, 400, "extra"))
            x += w
        y += lay.extra.height()
    lay.height = y
    return lay


# -- placing the cards ---------------------------------------------------------------------

@dataclass
class Placed:
    """A card in the root box's coordinates."""
    spec: CardSpec
    style: CardStyle
    rect: QRectF
    layout: CardLayout
    margin: tuple[float, float, float, float]


@dataclass
class Arrangement:
    box: QRectF                       # the root's border box (a group: its container)
    cards: list[Placed]
    group: QRectF | None = None       # a group's own border box (the negative margins applied)
    group_margin: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    avail: float = 0.0


def card_flags(spec: CardSpec, raised: bool, basic: bool, inverted: bool) -> dict:
    return {"raised": raised or spec.raised, "basic": basic, "inverted": inverted,
            "colour_name": spec.colour}


def _shrink(line: list[tuple], group_w: float, floor: float = 0.0) -> list[tuple]:
    """A flex line that overflows shrinks its items (`flex-shrink: 1`) in proportion to their
    widths: `ui one cards` is 100% wide plus the cards' own 0.5em margins. The items' own
    `width` caps their minimum size (`min-width: auto`), which is not modelled; ``floor`` is an
    explicit `min-width` (a horizontal card's 270 px)."""
    over = sum(w + m[1] + m[3] for _, _, m, w in line) - group_w
    if over <= 1e-6:
        return line
    base = sum(w for _, _, _, w in line)
    return [(s, st, m, max(_lu(w - over * w / base), floor)) for s, st, m, w in line]


def horizontal_width(container: float) -> float:
    """A horizontal card's `width: 400px`, held to its `max-width: 100%` of the container and
    then to its `min-width: 270px` (which wins over the maximum)."""
    return max(min(px(TOKENS["horizontalWidth"]), container), px(TOKENS["horizontalMinWidth"]))


def _arrange_stacked(specs: list[CardSpec], avail: float, gm: tuple, gml: float, group_w: float,
                     font_px: float, link: bool, flags: tuple) -> Arrangement:
    """`ui stackable cards` on a mobile screen: the group is `display: block !important` and each
    card a block `calc(100% - 2em)` wide with `margin: 1em 1em` (the first has no top margin),
    one above the other. Vertical margins collapse: two between cards make one, and the first
    card's zero top margin goes into the group's own (negative) top margin, so the first card
    sits above the root box."""
    raised, basic, inverted = flags
    placed: list[Placed] = []
    m = length("1em", font_px)
    top = gm[0]                                       # the group's top edge, negative
    y = top
    for i, spec in enumerate(specs):
        st = resolve(font_px, link=link, **card_flags(spec, raised, basic, inverted))
        w = width_of("calc(100% - 2em)", group_w, font_px)
        lay = layout_card(spec, font_px, w)
        mt = 0.0 if i == 0 else m
        if i:
            y += m                                    # collapsed with the one above's bottom
        rect = QRectF(gml + m, y, w, lay.height)
        placed.append(Placed(spec, st, rect, lay, (mt, m, m, m)))
        y += lay.height
    # The group's clearfix (`.ui.cards::after`, a zero-height block) is its last child, so the
    # last card's bottom margin stays inside the group instead of collapsing into its own:
    # the group is that margin taller than the cards.
    group_h = y - top + m
    box = QRectF(0.0, 0.0, avail, group_h + gm[0] + gm[2])
    return Arrangement(box, placed, QRectF(gml, top, group_w, group_h),
                       (gm[0], gml, gm[2], gml), avail)


def arrange(specs: list[CardSpec], *, avail: float, group: bool = True, count: str | None = None,
            fluid: bool = False, centered: bool = False, raised: bool = False,
            basic: bool = False, inverted: bool = False, link: bool = False,
            doubling: bool = False, stackable: bool = False, horizontal: bool = False,
            viewport_width: float = 1000.0) -> Arrangement:
    """Lay the cards out as a `ui card` (one, ``group=False``) or a `ui cards` group in a
    container ``avail`` wide.

    A single card is the root: its margin is 0 (it is its cell's only child), `centered` gives
    it auto margins, `fluid` makes it as wide as the container. A group is a wrapping flex row
    of cards whose margins the group's own negative margins take back; the root is the container
    around it, so its box is the cards' extent (the negative margins cancel the first row's and
    column's margins), and a card that is shorter than its row is stretched to the row.

    ``doubling`` (a counted group) and ``stackable`` are viewport rules: ``viewport_width`` is
    what their media queries are evaluated at."""
    T = TOKENS
    if count is not None and count not in COUNTS:
        raise ValueError(f"unknown card count {count!r}")
    if doubling and (not group or count is None):
        raise ValueError("`doubling` is a rule of `ui <count> doubling cards`")
    if stackable and (not group or doubling):
        raise ValueError("`stackable` is a rule of `ui stackable cards`, alone")
    if horizontal and (count is not None or doubling or stackable or fluid or centered):
        raise ValueError("`horizontal` is ported alone, not with a count, `doubling`, "
                         "`stackable`, `fluid` or `centered`")
    if not group:
        if len(specs) != 1:
            raise ValueError("a `ui card` is one card")
        spec = specs[0]
        st = resolve(root_px(), link=link, **card_flags(spec, raised, basic, inverted))
        w = avail if fluid else horizontal_width(avail) if horizontal else float(px(T["width"]))
        lay = layout_card(spec, root_px(), w, horizontal=horizontal)
        x = _lu((avail - w) / 2) if centered else 0.0
        rect = QRectF(x, 0.0, w, lay.height)
        return Arrangement(QRectF(rect), [Placed(spec, st, rect, lay, (0.0, 0.0, 0.0, 0.0))],
                           avail=avail)
    gm = box4(T["groupMargin"])                       # -0.875em -0.5em, of the page's 14 px
    dev = device(viewport_width)
    # `ui <count> doubling cards` on a tablet and a mobile screen: its own margins and widths
    dbl = {"mobile": DOUBLING_MOBILE, "tablet": DOUBLING_TABLET}.get(dev, {}).get(count) \
        if doubling else None
    gml = length(dbl[0]) if dbl else length(T[f"{count}CardOffset"]) if count else gm[3]
    gmr = gml
    group_w = avail - gml - gmr
    font_px = COUNT_FONT_PX.get(count, root_px()) if count else root_px()
    if stackable and dev == "mobile":
        return _arrange_stacked(specs, avail, gm, gml, group_w, font_px, link,
                                (raised, basic, inverted))
    items = []
    for spec in specs:
        st = resolve(font_px, link=link, **card_flags(spec, raised, basic, inverted))
        cm = box4(T["groupCardMargin"], font_px)
        # `ui one cards` sets a width only: its cards keep the group's 0.5em margins
        spacing = length(T[f"{count}CardSpacing"], font_px) if count not in (None, "one") \
            else cm[1]
        w = width_of(T[f"{count}Card"], group_w, font_px) if count else float(px(T["width"]))
        if horizontal:
            w = horizontal_width(group_w)
        if dbl:
            spacing, w = length(dbl[2], font_px), width_of(dbl[1], group_w, font_px)
        margin = (cm[0], spacing, cm[2], spacing)
        items.append((spec, st, margin, w))
    lines: list[list[tuple]] = []
    cur: list[tuple] = []
    used = 0.0
    for it in items:
        outer = it[3] + it[2][1] + it[2][3]
        if cur and used + outer > group_w + 1e-6:
            lines.append(cur)
            cur, used = [], 0.0
        cur.append(it)
        used += outer
    if cur:
        lines.append(cur)
    placed: list[Placed] = []
    top = gm[0]                                       # the group's top edge, negative
    row_top = top
    for line in lines:
        line = _shrink(line, group_w, px(T["horizontalMinWidth"]) if horizontal else 0.0)
        lays = [layout_card(s, st.font_px, w, horizontal=horizontal) for s, st, _, w in line]
        outer_h = [lay.height + m[0] + m[2] for lay, (_, _, m, _) in zip(lays, line, strict=True)]
        row_h = max(outer_h)
        free = group_w - sum(w + m[1] + m[3] for _, _, m, w in line)
        x = gml + (free / 2 if centered else 0.0)
        for (spec, st, m, w), lay in zip(line, lays, strict=True):
            height = row_h - m[0] - m[2]
            if height > lay.height:
                lay = layout_card(spec, st.font_px, w, grow=height - lay.height,
                                  horizontal=horizontal)
            rect = QRectF(x + m[3], row_top + m[0], w, lay.height)
            placed.append(Placed(spec, st, rect, lay, m))
            x += w + m[1] + m[3]
        row_top += row_h
    group_h = row_top - top
    box = QRectF(0.0, 0.0, avail, group_h + 2 * gm[0])
    return Arrangement(box, placed, QRectF(gml, top, group_w, group_h),
                       (gm[0], gmr, gm[2], gml), avail)


# -- the widget ------------------------------------------------------------------------------

def _snap(v: float) -> int:
    """Chromium paints a box on whole pixels: each edge rounds half up."""
    return math.floor(v + 0.5)


def snapped(r: QRectF) -> QRectF:
    x0, y0, x1, y1 = _snap(r.left()), _snap(r.top()), _snap(r.right()), _snap(r.bottom())
    return QRectF(x0, y0, x1 - x0, y1 - y0)


class Cards(QWidget):
    """`.ui.card` (``group=False``: one card) or `.ui.cards`: ``specs`` laid out in a container
    ``avail`` wide. ``link`` makes them `ui link` cards: the pointer lifts a card 3 px and darkens
    its shadow in 0.1 s, and a click is an activation (``activated`` carries its index).

    The widget is ``PAINT_OUTSET`` larger than the root's border box on every side, for the
    shadows and the lift."""

    activated = Signal(int)

    def __init__(self, specs: list[CardSpec], *, avail: float = 800.0, group: bool = True,
                 count: str | None = None, fluid: bool = False, centered: bool = False,
                 raised: bool = False, basic: bool = False, inverted: bool = False,
                 link: bool = False, doubling: bool = False, stackable: bool = False,
                 horizontal: bool = False, viewport_width: float = 1000.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.specs, self.group, self.link = specs, group, link
        self._opts = dict(avail=avail, group=group, count=count, fluid=fluid, centered=centered,
                          raised=raised, basic=basic, inverted=inverted, link=link,
                          doubling=doubling, stackable=stackable, horizontal=horizontal,
                          viewport_width=viewport_width)
        self._arr = arrange(specs, **self._opts)
        self._hover: int | None = None
        self._hover_header: int | None = None
        self._lift: list[Track] = []
        self._header: list[Track | None] = []
        duration, easing = ms(TOKENS["defaultDuration"]), TOKENS["defaultEasing"]
        lift = timing("card.lift", duration, easing)
        header = timing("card.header", duration, easing)
        for p in self._arr.cards:
            self._lift.append(Track(self, "lift", 0.0, lift, self.update))
            self._header.append(Track(self, "header-colour", p.style.header, header, self.update)
                                if p.spec.header_link else None)
        self.setMouseTracking(True)
        o = PAINT_OUTSET
        self.resize(round(avail) + 2 * o, round(self._arr.box.height()) + 2 * o)

    # -- state ---------------------------------------------------------------------------
    def arrangement(self) -> Arrangement:
        return self._arr

    def tracks(self) -> list[Track]:
        return [*self._lift, *(t for t in self._header if t is not None)]

    def state(self) -> str:
        if self._hover_header is not None:
            return "hover-header"
        return "hover" if self._hover is not None and self.link else "default"

    def hover_card(self) -> int:
        """The index of the card under the pointer, or -1."""
        return -1 if self._hover is None else self._hover

    def _lift_target(self, i: int) -> float:
        return 1.0 if self.link and self._hover == i else 0.0

    def header_target(self, i: int) -> QColor:
        st = self._arr.cards[i].style
        return st.header_hover if self._hover_header == i else st.header

    def lift_progress(self, i: int) -> float:
        return self._lift[i].value

    def lift_px(self, i: int) -> float:
        return self._arr.cards[i].style.lift * self._lift[i].value + 0.0   # never -0.0

    def header_colour(self, i: int) -> QColor:
        t = self._header[i]
        return t.value if t is not None else self._arr.cards[i].style.header

    def shadows_now(self, i: int) -> list[Shadow]:
        st = self._arr.cards[i].style
        return lerp_shadows(st.shadows, st.hover_shadows, self._lift[i].value)

    def _retarget(self) -> None:
        for i, t in enumerate(self._lift):
            t.retarget(self._lift_target(i))
        for i, t in enumerate(self._header):
            if t is not None:
                t.retarget(self.header_target(i))
        self.update()

    def set_hover(self, card: int | None, header: bool = False) -> None:
        self._hover = card
        self._hover_header = card if header and card is not None else None
        self._retarget()

    def box_dict(self) -> dict:
        b, o = self._arr.box, float(PAINT_OUTSET)
        return {"x": o + b.x(), "y": o + b.y(), "width": b.width(), "height": b.height()}

    def card_rect_now(self, i: int) -> QRectF:
        """Card ``i``'s border box in widget coordinates, the lift applied."""
        r = self._arr.cards[i].rect
        o = float(PAINT_OUTSET)
        return QRectF(o + r.x(), o + r.y() + self.lift_px(i), r.width(), r.height())

    # -- events --------------------------------------------------------------------------
    def _card_at(self, pos: QPointF) -> int | None:
        for i in reversed(range(len(self._arr.cards))):
            if self.card_rect_now(i).contains(pos):
                return i
        return None

    def _header_at(self, pos: QPointF, i: int | None) -> bool:
        if i is None or not self._arr.cards[i].spec.header_link:
            return False
        lay = self._arr.cards[i].layout
        r = self.card_rect_now(i)
        return lay.header is not None and lay.header.translated(r.topLeft()).contains(pos)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        i = self._card_at(pos)
        self.set_hover(i, self._header_at(pos, i))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._card_at(event.position())
        if self.link and i is not None:
            self.activated.emit(i)

    def sizeHint(self) -> QSize:  # noqa: N802
        o = 2 * PAINT_OUTSET
        return QSize(round(self._opts["avail"]) + o, round(self._arr.box.height()) + o)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- painting ------------------------------------------------------------------------
    def _role_colour(self, st: CardStyle, role: str, i: int) -> QColor:
        if role == "header":
            return self.header_colour(i)
        return {"meta": st.meta, "description": st.description, "extra": st.extra_link}[role]

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        o = float(PAINT_OUTSET)
        extra_border = px(TOKENS["extraDivider"].split()[0])
        exposed = Exposed(event.region())
        for i, pl in enumerate(self._arr.cards):
            st, lay = pl.style, pl.layout
            t = self._lift[i].value
            origin = QPointF(o + pl.rect.x(), o + pl.rect.y() + st.lift * t)
            card = snapped(QRectF(origin, pl.rect.size()))
            shadows = self.shadows_now(i)
            if exposed.meets(card, max(map(shadow_pad, shadows), default=1)):
                bg = mix(st.background, st.hover_background, t)
                paint_box(p, card, Box(background=bg, color=colour(TOKENS["textColor"]),
                                       radius=st.radius, shadows=shadows), exposed=exposed)
            if (lay.image is not None and pl.spec.image is not None
                    and exposed.meets(lay.image.translated(origin), 2.0)):
                img = snapped(lay.image.translated(origin))
                radii = (st.radius, st.radius, 0.0, 0.0)
                if lay.img is not None:    # the box is taller than the picture: its tint shows
                    tint = QPainterPath()
                    tint.addPath(rounded(img, radii))
                    p.fillPath(tint, colour(TOKENS["imageBackground"]))
                    img = snapped(lay.img.translated(origin))
                    radii = (st.radius, 0.0, 0.0, st.radius)    # the `<img>`'s own: its left side
                clip = QPainterPath()
                clip.addPath(rounded(img, radii))
                p.save()
                p.setClipPath(clip)
                p.drawImage(img, pl.spec.image)
                p.restore()
            for r, c, border in ((lay.content, st.divider, lay.content_border),
                                 (lay.extra, st.extra_divider, extra_border)):
                if r is not None and border:
                    ry = _snap(r.translated(origin).y())
                    line = QRectF(card.x(), ry, card.width(), border)
                    if exposed.meets(line):
                        p.fillRect(line, c)
            for run in lay.runs:
                if not exposed.meets_text(origin.x() + run.x, origin.y() + run.baseline, run.text,
                                          run.px, run.weight):
                    continue
                p.setFont(font(run.px, run.weight))
                p.setPen(self._role_colour(st, run.role, i))
                draw_text(p, QPointF(origin.x() + run.x,
                                     math.floor(origin.y() + run.baseline + 0.5)), run.text)
        p.end()


def declared_transitions(widget: Cards) -> list[dict]:
    """The timing the live widget animates with: a card's `box-shadow` and `transform` (read back
    from its lift track) and an `a.header`'s colour (from its own track). ``part`` is None for
    the root of a single card, ``card<k>`` for a group's k-th card, ``header<k>`` for a header."""
    out = []
    for i in range(1, len(widget.arrangement().cards) + 1):
        track = widget._lift[i - 1]
        curve = track.anim.easingCurve()
        for spec in TRANSITIONS:
            if spec["part"] == "card":
                out.append({"part": f"card{i}" if widget.group else None,
                            "property": spec["property"],
                            "duration_ms": float(track.anim.duration()),
                            "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                            "bezier": bezier_of(curve)})
        h = widget._header[i - 1]
        if h is not None:
            curve = h.anim.easingCurve()
            out.append({"part": f"header{i}", "property": "color",
                        "duration_ms": float(h.anim.duration()), "delay_ms": 0.0,
                        "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out

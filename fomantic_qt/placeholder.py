# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.placeholder`: a block of white "lines" over a shimmering grey gradient.

What a reader sees is the gradient (`background-image`, 1200 px wide, slid across the
root by the `placeholderShimmer` animation) through the gaps between white boxes: every
`.line` is white and so are the blocks its `::after` / `::before` lay in the gap below it
(an `::after` as wide as the line's *outdent*, which is what shortens a bar), the
`.image.header::after` block and the spacer `::before` of a later `.image`, `.header` or
`.paragraph`. `ui placeholder` holds `.image`, `.header` (optionally `.image.header`),
`.paragraph` and bare `.line` elements; `fluid` lifts the 30rem `max-width`; `inverted`
swaps the colours.

Every value comes from ``TOKENS`` (the placeholder's LESS scope: site.variables then
placeholder.variables). ``layout`` is a small block layout engine that does what
Chromium does for these rules: vertical margins of adjacent blocks collapse (and
collapse through an empty block such as a paragraph's first line, `height: 0.01px`),
`overflow: hidden` (the root, `.header`, a `square` or `rectangular` image) makes a block
formatting context, a percentage width is floored to 1/64 px, an `em` length is a float32
product floored to 1/64 px, and a background is painted on pixel-snapped edges.

The animation is ``Placeholder.animations()``: 0 -> 1 in 2 s, linear, forever; the
background position is -1200 px at 0 and +1200 px at 1. `animation-delay` (a later
placeholder next to another one starts 0.15 s after the one before it) is a leading wait
before the animation starts.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QRectF, QSize, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import guard, while_alive
from fomantic_qt._box import Exposed
from fomantic_qt._css import colour, ms, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt._endless import Endless
from fomantic_qt.config import root_px

__all__ = ["Placeholder", "Node", "line", "paragraph", "header", "image", "TOKENS", "layout",
           "Layout", "lu", "snap", "LENGTH_OUTDENT", "GRADIENT"]

TOKENS: dict[str, str] = {
    "white": "#ffffff",
    "black": "#1b1c1d",
    "placeholderMaxWidth": "30rem",
    "placeholderLineMargin": "0.85714286em",
    "placeholderHeaderLineHeight": "0.64285714em",
    "placeholderLineHeight": "0.5em",
    "placeholderParagraphLineHeight": "0.5em",
    "placeholderSpacing": "1.42857143em",
    "placeholderAnimationInterval": "0.15s",
    "consecutivePlaceholderSpacing": "2rem",
    "placeholderImageHeight": "100px",
    "placeholderImageWidth": "3em",
    "placeholderImageTextIndent": "0.71428571rem",
    "placeholderHeaderLineOneOutdent": "20%",
    "placeholderHeaderLineTwoOutdent": "60%",
    "placeholderLineOneOutdent": "0",
    "placeholderLineTwoOutdent": "50%",
    "placeholderLineThreeOutdent": "10%",
    "placeholderLineFourOutdent": "35%",
    "placeholderLineFiveOutdent": "65%",
    "placeholderLoadingAnimationDuration": "2s",
    "placeholderLoadingGradientWidth": "1200px",
    "placeholderLoadingGradient": "linear-gradient(to right, rgba(0, 0, 0, 0.08) 0, "
                                  "rgba(0, 0, 0, 0.15) 15%, rgba(0, 0, 0, 0.08) 30%)",
    "placeholderInvertedLoadingGradient": "linear-gradient(to right, rgba(255, 255, 255, 0.08) 0, "
                                          "rgba(255, 255, 255, 0.14) 15%, "
                                          "rgba(255, 255, 255, 0.08) 30%)",
    "placeholderFullLineOutdent": "0",
    "placeholderVeryLongLineOutdent": "10%",
    "placeholderLongLineOutdent": "35%",
    "placeholderMediumLineOutdent": "50%",
    "placeholderShortLineOutdent": "65%",
    "placeholderVeryShortLineOutdent": "80%",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "placeholderImageHeight", "placeholderLoadingGradientWidth")

GRADIENT = ("linear-gradient(to right, rgba(0, 0, 0, 0.08) 0px, rgba(0, 0, 0, 0.15) 15%, "
            "rgba(0, 0, 0, 0.08) 30%)")   # as a browser serialises the computed value
INVERTED_GRADIENT = ("linear-gradient(to right, rgba(255, 255, 255, 0.08) 0px, "
                     "rgba(255, 255, 255, 0.14) 15%, rgba(255, 255, 255, 0.08) 30%)")

# `.<size words> .line::after`'s width, from placeholder.css's "Sizes" rules.
LENGTH_OUTDENT = {("full",): "placeholderFullLineOutdent",
                  ("very", "long"): "placeholderVeryLongLineOutdent",
                  ("long",): "placeholderLongLineOutdent",
                  ("medium",): "placeholderMediumLineOutdent",
                  ("short",): "placeholderShortLineOutdent",
                  ("very", "short"): "placeholderVeryShortLineOutdent"}
_NTH_OUTDENT = ("placeholderLineOneOutdent", "placeholderLineTwoOutdent",
                "placeholderLineThreeOutdent", "placeholderLineFourOutdent",
                "placeholderLineFiveOutdent")


# -- lengths --------------------------------------------------------------------------------

def lu(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, truncated."""
    return math.floor(v * 64 + 1e-6) / 64


def em_len(token: str, context_px: float | None = None) -> float:
    """A token length in px. An `em` / `rem` is a float32 product (Chromium computes lengths
    in single precision: 0.64285714em of 14 px is exactly 9, not 8.99999996), then floored to
    a LayoutUnit."""
    context_px = root_px() if context_px is None else context_px
    v = TOKENS[token].strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return lu(float(np.float32(v[:-3]) * np.float32(root_px())))
    if v.endswith("em"):
        return lu(float(np.float32(v[:-2]) * np.float32(context_px)))
    return px(v)


def percent(token: str) -> float:
    v = TOKENS[token].strip()
    return 0.0 if v == "0" else float(v.removesuffix("%"))


def of(pct: float, base: float) -> float:
    """``pct`` percent of ``base``, as a LayoutUnit (multiply first: 35% of 420 is 147)."""
    return lu(base * pct / 100.0)


def snap(x: float, w: float) -> tuple[int, int]:
    """The pixel edges Chromium paints a background on: each edge rounds (half up)."""
    return math.floor(x + 0.5), math.floor(x + w + 0.5)


# -- markup tree ----------------------------------------------------------------------------

@dataclass
class Node:
    """An element of a placeholder's content: its class list and its child elements."""
    classes: tuple[str, ...]
    children: list[Node] = field(default_factory=list)

    def has(self, *names: str) -> bool:
        return all(n in self.classes for n in names)


def line(*words: str) -> Node:
    """`<div class="[words] line">`; ``words`` are `full`, `very long`, `long`, `medium`, `short`,
    `very short` spelt as separate words."""
    return Node((*words, "line"))


def paragraph(lines: int = 5, *line_words: tuple[str, ...]) -> Node:
    return Node(("paragraph",), [line(*(line_words[i] if i < len(line_words) else ()))
                                 for i in range(lines)])


def header(lines: int = 2, with_image: bool = False) -> Node:
    return Node(("image", "header") if with_image else ("header",),
                [line() for _ in range(lines)])


def image(*words: str) -> Node:
    """`<div class="[square|rectangular] image">`."""
    return Node((*words, "image"))


# -- the block layout -----------------------------------------------------------------------

@dataclass
class _Box:
    kind: str                          # root | element | before | after
    node: Node | None
    mt: float = 0.0
    mb: float = 0.0
    ml: float = 0.0
    height: float | None = None        # a specified height; None: auto
    pad_top: float = 0.0
    bfc: bool = False                  # `overflow: hidden`
    paint: bool = False                # a white (or dark, inverted) background
    parent: _Box | None = None
    kids: list[_Box] = field(default_factory=list)
    outdent: float = 0.0               # a line's `::after` width, percent of the line
    before_w: float = 0.0              # a line's `::before` width, px
    pseudo_h: float = 0.0              # the height of a line's absolutely placed pseudos
    # results, relative to the parent's content box
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    top_leak: float = 0.0
    bottom_leak: float = 0.0
    empty: bool = False
    ax: float = 0.0                    # absolute, from the root's border box
    ay: float = 0.0


def _ancestor_has(node_path: list[Node], *names: str) -> bool:
    return any(n.has(*names) for n in node_path)


def _line_outdent(node: Node, nth: int, in_header: bool) -> float:
    """The `width` of a line's `::after`, after the cascade: nth-child, then `.header .line`,
    then the `full` ... `very short` words (which outrank both)."""
    classes = set(node.classes)
    for words in (("very", "long"), ("very", "short"), ("full",), ("long",), ("medium",),
                  ("short",)):   # the `very` forms first: `very long` is also a `long`
        if classes >= set(words):
            return percent(LENGTH_OUTDENT[words])
    if in_header:
        return percent("placeholderHeaderLineTwoOutdent" if nth == 2
                       else "placeholderHeaderLineOneOutdent")
    return percent(_NTH_OUTDENT[nth - 1]) if 1 <= nth <= len(_NTH_OUTDENT) else 0.0


def _build_line(node: Node, index: int, path: list[Node], parent: _Box,
                root_width: float) -> _Box:
    in_header = _ancestor_has(path, "header")
    in_image_header = _ancestor_has(path, "image", "header")
    h_margin = em_len("placeholderHeaderLineHeight" if in_header else "placeholderLineHeight")
    b = _Box("element", node, mb=h_margin, mt=h_margin if index > 0 else 0.0,
             height=em_len("placeholderLineMargin"), paint=True, parent=parent)
    if in_image_header:
        b.ml = em_len("placeholderImageWidth")
        b.before_w = em_len("placeholderImageTextIndent")
    b.pseudo_h = h_margin
    b.outdent = _line_outdent(node, index + 1, in_header)
    # `.image .line:first-child`, `.paragraph ...`, `.header ...`: `height: 0.01px`, which a
    # LayoutUnit truncates to nothing
    if index == 0 and (_ancestor_has(path, "image") or _ancestor_has(path, "paragraph")
                       or _ancestor_has(path, "header")):
        b.height = 0.0
    return b


def _build(node: Node, index: int, path: list[Node], parent: _Box, root_width: float) -> _Box:
    if node.has("line"):
        return _build_line(node, index, path, parent, root_width)
    b = _Box("element", node, parent=parent)
    if node.has("header"):
        b.bfc = True                                    # `position: relative; overflow: hidden`
    if node.has("image") and not node.has("header"):
        if node.has("square") or node.has("rectangular"):
            b.height, b.bfc = 0.0, True
            b.pad_top = of(100.0 if node.has("square") else 75.0, root_width)
        else:
            b.height = em_len("placeholderImageHeight")
    spacer = index > 0 and (node.has("image") or node.has("paragraph") or node.has("header"))
    kids: list[_Box] = []
    if spacer:                                          # `:not(:first-child)::before`
        kids.append(_Box("before", node, height=em_len("placeholderSpacing"),
                         paint=parent.kind == "root", parent=b))
    for i, child in enumerate(node.children):
        kids.append(_build(child, i, [*path, node], b, root_width))
    if node.has("image", "header"):                     # `.image.header::after`
        kids.append(_Box("after", node, height=em_len("placeholderLineMargin"),
                         ml=em_len("placeholderImageWidth"), paint=True, parent=b))
    b.kids = kids
    return b


def _measure(b: _Box, w: float) -> None:
    """Lay out ``b``'s in-flow children for a border-box width ``w`` (CSS 2 section 8.3.1)."""
    b.w = w
    if b.height is not None:                            # a specified height: content is moot
        b.h = b.height + b.pad_top
        b.empty = b.h == 0
        b.top_leak, b.bottom_leak = b.mt, b.mb
        for c in b.kids:            # a spacer block inside the box (an image's `::before`)
            _measure(c, w - c.ml)
            c.x, c.y = c.ml, 0.0
        return
    top_leak, started, cursor, pending = b.mt, False, 0.0, 0.0
    for c in b.kids:
        _measure(c, w - c.ml)
        c.x = c.ml
        if c.empty:   # an empty block's margins collapse with each other and its neighbours'
            c.y = cursor + max(pending, c.top_leak)
            pending = max(pending, c.top_leak, c.bottom_leak)
            continue
        m = max(pending, c.top_leak)
        if not started and not b.bfc:                   # leaks out through b's top edge
            top_leak = max(top_leak, m)
            c.y = cursor
        else:
            c.y = cursor + m
        started = True
        cursor = c.y + c.h
        pending = c.bottom_leak
    if not started:
        b.h, b.empty = 0.0, True
        b.top_leak, b.bottom_leak = max(b.mt, pending), max(b.mb, pending)
    elif b.bfc:
        b.h, b.empty = cursor + pending, False
        b.top_leak, b.bottom_leak = b.mt, b.mb
    else:
        b.h, b.empty = cursor, False
        b.top_leak, b.bottom_leak = top_leak, max(b.mb, pending)


def _place(b: _Box, ox: float, oy: float) -> None:
    b.ax, b.ay = ox + b.x, oy + b.y
    for c in b.kids:
        _place(c, b.ax, b.ay + b.pad_top)


@dataclass
class PaintRect:
    rect: QRectF            # pixel-snapped, from the root's top-left
    kind: str               # line | line-before | line-after | spacer | image-header-after


@dataclass
class Layout:
    width: float
    height: float
    rects: list[PaintRect]
    elements: dict[tuple[int, str | None], QRectF]   # (id(node), pseudo) -> border box


def layout(nodes: list[Node], available_width: float, fluid: bool = False,
           max_width: float | None = None) -> Layout:
    """Lay out a ``ui placeholder`` holding ``nodes`` in a block ``available_width`` wide."""
    limit = None if fluid else (em_len("placeholderMaxWidth") if max_width is None else max_width)
    width = available_width if limit is None else min(available_width, limit)
    root = _Box("root", None, bfc=True)
    root.kids = [_build(n, i, [], root, width) for i, n in enumerate(nodes)]
    for c in root.kids:
        c.parent = root
    _measure(root, width)
    _place(root, 0.0, 0.0)
    rects: list[PaintRect] = []
    elements: dict[tuple[int, str | None], QRectF] = {}
    clip_root = QRectF(0.0, 0.0, width, root.h)

    def clipped(r: QRectF, ancestors: list[_Box]) -> QRectF:
        out = r.intersected(clip_root)
        for a in ancestors:
            if a.bfc and a.kind != "root":
                out = out.intersected(QRectF(a.ax, a.ay, a.w, a.h))
        return out

    def add(kind: str, r: QRectF, ancestors: list[_Box]) -> None:
        r = clipped(r, ancestors)
        if r.width() <= 0 or r.height() <= 0:
            return
        x0, x1 = snap(r.x(), r.width())
        y0, y1 = snap(r.y(), r.height())
        if x1 > x0 and y1 > y0:
            rects.append(PaintRect(QRectF(x0, y0, x1 - x0, y1 - y0), kind))

    def walk(b: _Box, ancestors: list[_Box]) -> None:
        for c in b.kids:
            r = QRectF(c.ax, c.ay, c.w, c.h)
            if c.node is not None:
                pseudo = {"element": None, "before": "before", "after": "after"}[c.kind]
                elements[(id(c.node), pseudo)] = r
            if c.kind == "before":
                if c.paint:
                    add("spacer", r, [*ancestors, b])
            elif c.kind == "after":
                add("image-header-after", r, [*ancestors, b])
            elif c.node is not None and c.node.has("line"):
                add("line", r, [*ancestors, b])
                top = c.ay + c.h
                before = QRectF(c.ax, top, c.before_w, c.pseudo_h)
                aw = of(c.outdent, c.w)
                after = QRectF(c.ax + c.w - aw, top, aw, c.pseudo_h)
                elements[(id(c.node), "line-before")] = before
                elements[(id(c.node), "line-after")] = after
                add("line-before", before, [*ancestors, b])
                add("line-after", after, [*ancestors, b])
            walk(c, [*ancestors, b])

    walk(root, [root])
    return Layout(width, root.h, rects, elements)


# -- style and animation --------------------------------------------------------------------

def surface(inverted: bool) -> QColor:
    return colour(TOKENS["black" if inverted else "white"])


def gradient_stops(inverted: bool) -> list[tuple[float, QColor]]:
    """The glow gradient's colour stops (`to right`: 0, 15 %, 30 % of the 1200 px tile)."""
    if inverted:
        a = ((0.0, 0.08), (0.15, 0.14), (0.30, 0.08))
        rgb = (255, 255, 255)
    else:
        a = ((0.0, 0.08), (0.15, 0.15), (0.30, 0.08))
        rgb = (0, 0, 0)
    out = []
    for at, alpha in a:
        c = QColor(*rgb)
        c.setAlphaF(alpha)
        out.append((at, c))
    return out


# `linear`: the exact identity curve (a cubic Bezier with the keyword's control points only
# approximates it).
SHIMMER_EASING = "straight"


def background_position(progress: float) -> float:
    """`placeholderShimmer`: -1200px at 0%, +1200px at 100%, linear."""
    w = px(TOKENS["placeholderLoadingGradientWidth"])
    return -w + 2.0 * w * progress


class Placeholder(QWidget):
    """`div.ui.placeholder` holding ``nodes``."""

    def __init__(self, nodes: list[Node], fluid: bool = False, inverted: bool = False,
                 available_width: float = 488.0, max_width: float | None = None,
                 delay_ms: float = 0.0, parent: QWidget | None = None):
        super().__init__(parent)
        self.nodes, self.fluid, self.inverted = nodes, fluid, inverted
        self.available_width, self.max_width, self.delay_ms = available_width, max_width, delay_ms
        self._layout = layout(nodes, available_width, fluid, max_width)
        self._shimmer = Endless(self, timing("placeholder.shimmer",
                                             ms(TOKENS["placeholderLoadingAnimationDuration"]),
                                             SHIMMER_EASING), self.update)
        self._waiting = delay_ms > 0
        if self._waiting:
            QTimer.singleShot(round(delay_ms), guard(self, self._begin))
        else:
            self._shimmer.start()
        self.resize(self.sizeHint())

    def _begin(self) -> None:
        self._waiting = False
        if self._shimmer.state() == QVariantAnimation.State.Stopped:
            self._shimmer.start()

    def showEvent(self, event) -> None:  # noqa: N802
        self._shimmer.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._shimmer.off_screen(True)
        super().hideEvent(event)

    # -- state ---------------------------------------------------------------------------
    def state(self) -> str:
        return "default"

    def animations(self) -> list[QVariantAnimation]:
        return [self._shimmer]

    def layout_now(self) -> Layout:
        return self._layout

    def progress(self) -> float:
        v = self._shimmer.currentValue()
        return float(v) if v is not None else 0.0

    def position_x(self) -> float | None:
        """The computed `background-position-x` in px, or None while the animation has not
        started (its delay is running: the browser then reports the unanimated `0%`)."""
        return None if self._waiting else background_position(self.progress())

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(round(self._layout.width), round(self._layout.height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        lay = self._layout
        p = open_painter(self)
        paint_background(p, lay.width, lay.height, self.inverted, self.position_x() or 0.0)
        exposed = Exposed(event.region())
        for pr in lay.rects:
            if exposed.meets(pr.rect):
                p.fillRect(pr.rect, surface(self.inverted))
        p.end()


def gradient_levels(width: int, inverted: bool, pos_x: float) -> np.ndarray:
    """The root's colour at each pixel column, per channel, before rounding (``width`` x 3).

    The glow gradient is a 1200 px tile repeated from ``pos_x`` and sampled at pixel centres.
    Its stops are 8-bit colours (an alpha of 0.08 is 20 of 255: measured against Chromium, whose
    first pixels are 20 steps dark, not 20.4) and the overlay is blended onto the surface in
    floating point."""
    tile = px(TOKENS["placeholderLoadingGradientWidth"])
    stops = gradient_stops(inverted)
    at = np.array([s[0] for s in stops])
    alpha = np.array([round(s[1].alphaF() * 255) for s in stops], dtype=np.float64)
    fg = 255.0 if inverted else 0.0
    bg = np.array(surface(inverted).getRgb()[:3], dtype=np.float64)
    u = np.mod(np.arange(width) + 0.5 - pos_x, tile) / tile
    a = np.interp(u, at, alpha)                      # beyond the last stop: the last colour
    return bg[None, :] * (1.0 - a[:, None] / 255.0) + (fg * a / 255.0)[:, None]


def dither_safe(width: int, inverted: bool, pos_x: float, margin: float = 0.12) -> np.ndarray:
    """Which pixel columns of the gradient a browser paints the same whatever its dithering does.

    Chromium dithers gradients (Skia's 8x8 ordered dither, applied to the overlay's premultiplied
    colour and clamped to its alpha), so a gradient pixel is one level off in some channels
    depending on its position: a black overlay can only gain (up to just under half a level)
    and a white one only lose. A column is safe when no such nudge can change a channel's
    rounded value, with ``margin`` to spare for the model's own error. Qt paints no dither; a
    pixel comparison on a column that is not safe would compare noise."""
    g = gradient_levels(width, inverted, pos_x) + 0.5
    frac = g - np.floor(g)
    ok = (frac >= 0.5 + margin) & (frac <= 1.0 - margin) if inverted \
        else (frac >= margin) & (frac <= 0.5 - margin)
    return ok.all(axis=1)


def background_image(width: int, height: int, inverted: bool, pos_x: float) -> QImage:
    """The root's background: its colour with the gradient laid from ``pos_x``."""
    col = np.floor(gradient_levels(width, inverted, pos_x) + 0.5).astype(np.uint8)
    rows = np.ascontiguousarray(np.broadcast_to(col[None, :, :], (height, width, 3)))
    img = QImage(rows.data, width, height, 3 * width, QImage.Format.Format_RGB888)
    return img.copy()


def paint_background(p: QPainter, width: float, height: float, inverted: bool,
                     pos_x: float) -> None:
    p.drawImage(0, 0, background_image(round(width), round(height), inverted, pos_x))

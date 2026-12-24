# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.items`: a stack of `.item`s, each an `.image` (175 px wide) and a `.content` with
a `.header`, a `.meta` of spans, a `.description` of paragraphs and an `.extra` line; `divided`,
`relaxed` / `very relaxed` and `link` items (a header that turns blue under the pointer), and a
header that is itself a link (`a.header`, whose colour fades in 0.1 s).

Every value comes from ``TOKENS`` (the item's LESS scope: site.variables then item.variables);
``resolve_item`` and ``layout_items`` flatten item.css's cascade. The responsive rules are not
ported: the harness runs on a wide viewport (the desktop image width, 175 px); the tablet and
mobile breakpoints change the image width and stack the item.

An item is a flex row: the image (`align-self: start`) and the content (`flex: 1 1 auto`,
`padding-left: 1.5em` after an image). The content is a block formatting context holding, in
order, an anonymous line holding the inline-block header (whose negative top margin lets the
line stay the height of its strut), then `.meta`, `.description` and `.extra` blocks. Vertical
margins of adjacent blocks collapse (the meta's 0.5em bottom margin and the description's 0.6em
top one leave 0.6em); lengths in `em` are float32 products floored to 1/64 px.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Exposed, draw_text, font, text_width
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._timing import easing_curve, timing
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_round, wrap
from fomantic_qt.text import inline_box

__all__ = ["Items", "ItemSpec", "TOKENS", "TRANSITIONS", "layout_items", "resolve_item",
           "declared_transitions", "RELAXED"]

RELAXED = (None, "relaxed", "very relaxed")

TOKENS: dict[str, str] = {
    "groupMargin": "1.5em 0",
    "display": "flex",
    "background": "transparent",
    "borderRadius": "0",
    "minHeight": "0",
    "padding": "0",
    "width": "100%",
    "boxShadow": "none",
    "border": "none",
    "zIndex": "\"\"",
    "transition": "box-shadow 0.1s ease",
    "itemSpacing": "1em",
    "imageWidth": "175px",
    "contentImageDistance": "1.5em",
    "tabletItemSpacing": "1em",
    "tabletImageWidth": "150px",
    "tabletContentImageDistance": "1em",
    "mobileItemSpacing": "2em",
    "mobileImageWidth": "auto",
    "mobileImageMaxHeight": "250px",
    "mobileContentImageDistance": "1.5em",
    "imageDisplay": "block",
    "imageFloat": "none",
    "imageMaxHeight": "\"\"",
    "imageVerticalAlign": "start",
    "imageMargin": "0",
    "imagePadding": "0",
    "imageBorder": "none",
    "imageBorderRadius": "0.125rem",
    "imageBoxShadow": "none",
    "contentDisplay": "block",
    "contentVerticalAlign": "start",
    "contentWidth": "auto",
    "contentOffset": "0",
    "contentBackground": "none",
    "contentMargin": "0",
    "contentPadding": "0",
    "contentFontSize": "1em",
    "contentBorder": "none",
    "contentBorderRadius": "0",
    "contentBoxShadow": "none",
    "contentColor": "rgba(0, 0, 0, 0.87)",
    "headerMargin": "-0.21425em 0 0",
    "headerFontWeight": "bold",
    "headerFontSize": "1.28571429em",
    "headerColor": "rgba(0, 0, 0, 0.85)",
    "metaMargin": "0.5em 0 0.5em",
    "metaFontSize": "1em",
    "metaLineHeight": "1em",
    "metaSpacing": "0.3em",
    "metaColor": "rgba(0, 0, 0, 0.6)",
    "actionOpacity": "0.75",
    "actionHoverOpacity": "1",
    "actionTransition": "color 0.1s ease",
    "favoriteColor": "#ffb70a",
    "favoriteActiveColor": "#ffe623",
    "likeColor": "#ff2733",
    "likeActiveColor": "#ff2733",
    "headerLinkColor": "rgba(0, 0, 0, 0.85)",
    "headerLinkHoverColor": "#1e70bf",
    "metaLinkColor": "rgba(0, 0, 0, 0.4)",
    "metaLinkHoverColor": "rgba(0, 0, 0, 0.87)",
    "contentLinkColor": "\"\"",
    "contentLinkHoverColor": "\"\"",
    "contentLinkTransition": "color 0.1s ease",
    "descriptionDistance": "0.6em",
    "descriptionMaxWidth": "none",
    "descriptionFontSize": "1em",
    "descriptionLineHeight": "1.4285em",
    "descriptionColor": "rgba(0, 0, 0, 0.87)",
    "contentImageWidth": "\"\"",
    "contentImageVerticalAlign": "center",
    "avatarSize": "\"\"",
    "avatarBorderRadius": "500rem",
    "paragraphDistance": "0.5em",
    "extraDivider": "none",
    "extraHorizontalSpacing": "0.5rem",
    "extraRowSpacing": "0.5rem",
    "extraBackground": "none",
    "extraDisplay": "block",
    "extraPosition": "relative",
    "extraMargin": "0.5rem 0 0",
    "extraTop": "0",
    "extraLeft": "0",
    "extraWidth": "100%",
    "extraPadding": "0",
    "extraBoxShadow": "none",
    "extraColor": "rgba(0, 0, 0, 0.4)",
    "extraTransition": "color 0.1s ease",
    "relaxedItemSpacing": "1.5em",
    "veryRelaxedItemSpacing": "2em",
    "dividedBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "dividedMargin": "0",
    "dividedPadding": "1em 0",
    "dividedFirstLastMargin": "0",
    "dividedFirstLastPadding": "0",
    "unstackableMobileImageWidth": "125px",
    "invertedBackground": "transparent",
    "invertedContentBackground": "none",
    "invertedExtraBackground": "none",
    "invertedHeaderColor": "rgba(255, 255, 255, 0.9)",
    "invertedHeaderLinkColor": "rgba(255, 255, 255, 0.9)",
    "invertedHeaderLinkHoverColor": "#ffffff",
    "invertedMetaLinkColor": "rgba(255, 255, 255, 0.7)",
    "invertedMetaLinkHoverColor": "rgba(255, 255, 255, 0.9)",
    "invertedContentColor": "rgba(255, 255, 255, 0.9)",
    "invertedContentLinkColor": "#57a4ef",
    "invertedContentLinkHoverColor": "#4183c4",
    "invertedExtraColor": "rgba(255, 255, 255, 0.7)",
    "invertedDescriptionColor": "rgba(255, 255, 255, 0.9)",
    "invertedMetaColor": "rgba(255, 255, 255, 0.8)",
    "invertedLikeColor": "#ff5a63",
    "invertedLikeActiveColor": "#ff5a63",
    "invertedFavoriteColor": "#ffc63d",
    "invertedFavoriteActiveColor": "#ffec56",
    "invertedDividedBorder": "1px solid rgba(255, 255, 255, 0.1)",
    "miniItemSize": "0.78571429em",
    "tinyItemSize": "0.85714286em",
    "smallItemSize": "0.92857143em",
    "largeItemSize": "1.14285714em",
    "bigItemSize": "1.28571429em",
    "hugeItemSize": "1.42857143em",
    "massiveItemSize": "1.71428571em",
    "emSize": "14px",
    "lineHeight": "1.4285em",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "defaultDuration": "0.1s",
    "defaultEasing": "ease",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "lineHeightOffset": "0.21425em",
    "darkTextColor": "rgba(0, 0, 0, 0.85)",
    "lightTextColor": "rgba(0, 0, 0, 0.4)",
    "linkHoverColor": "#1e70bf",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "dividedBorder", "imageWidth", "invertedDividedBorder", "mobileImageMaxHeight",
        "tabletImageWidth", "unstackableMobileImageWidth")

# Machine-readable animation table (tier 3): `.ui.items > .item { transition: box-shadow }`,
# `.extra { transition: color }`, and `a:not(.ui)` in the content (`a.header`) `color`; each
# @defaultDuration @defaultEasing.
TRANSITIONS: list[dict] = [
    {"part": "item", "property": "box-shadow", "duration": "defaultDuration",
     "easing": "defaultEasing", "delay_ms": 0.0},
    {"part": "extra", "property": "color", "duration": "defaultDuration",
     "easing": "defaultEasing", "delay_ms": 0.0},
    {"part": "header", "property": "color", "duration": "defaultDuration",
     "easing": "defaultEasing", "delay_ms": 0.0},
]


# -- lengths --------------------------------------------------------------------------------

def _lu(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, floored."""
    return math.floor(v * 64 + 1e-6) / 64


def length(value: str, em: float | None = None) -> float:
    """A token length in px: `px`, `em` (of ``em``), `rem` (of the page's 14 px); an `em` or `rem`
    is a float32 product floored to a LayoutUnit."""
    em = root_px() if em is None else em
    v = value.strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return _lu(float(np.float32(v[:-3]) * np.float32(px(TOKENS["emSize"]))))
    if v.endswith("em"):
        return _lu(float(np.float32(v[:-2]) * np.float32(em)))
    return px(v)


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


def text_baseline(font_px: float, line_height: float, weight: int) -> int:
    """The baseline of a line, from its top: the font's rounded ascent plus the half-leading,
    floored (Chromium)."""
    a, d = inline_box(font_px, weight)
    return math.floor((line_height - (a + d)) / 2) + a


# -- an item's style -------------------------------------------------------------------------

@dataclass
class ItemStyle:
    margin: tuple[float, float]       # top, bottom
    padding: tuple[float, float]      # top, bottom
    border_top: float


def resolve_item(index: int, count: int, divided: bool = False,
                 relaxed: str | None = None) -> ItemStyle:
    """item.css's margin, padding and border for the ``index``th of ``count`` items.

    `.ui.items > .item` has `margin: 1em 0` (1.5em `relaxed`, 2em `very relaxed`); `divided`
    makes the margin 0 and pads the item `1em 0` (the relaxed forms 1.5em / 2em), with a rule
    above every item but the first; the first item has no top margin or padding, the last no
    bottom one. A `relaxed` item (not divided) keeps its margin even first and last: the rule
    has the same specificity as `:first-child` and comes after it."""
    if relaxed not in RELAXED:
        raise ValueError(f"unknown relaxed form {relaxed!r}")
    T = TOKENS
    spacing = length({None: T["itemSpacing"], "relaxed": T["relaxedItemSpacing"],
                      "very relaxed": T["veryRelaxedItemSpacing"]}[relaxed])
    first, last = index == 0, index == count - 1
    if relaxed and not divided:       # `.ui.relaxed.items > .item` is declared after `:first-child`
        return ItemStyle((spacing, spacing), (0.0, 0.0), 0.0)
    if divided:
        pad = spacing if relaxed else box4(T["dividedPadding"])[0]
        margin = (0.0, 0.0)
        padding = (0.0 if first else pad, 0.0 if last else pad)
        border = 0.0 if first else px(T["dividedBorder"].split()[0])
        return ItemStyle(margin, padding, border)
    return ItemStyle((0.0 if first else spacing, 0.0 if last else spacing), (0.0, 0.0), 0.0)


# -- the content -----------------------------------------------------------------------------

@dataclass
class ItemSpec:
    """One item: an optional ``image``, a ``header`` (a link when ``header_link``), ``meta``
    spans, ``description`` paragraphs and ``extra`` spans."""
    header: str
    image: QImage | None = None
    header_link: bool = False
    meta: tuple[str, ...] = ()
    description: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()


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
class ItemLayout:
    """One item's boxes, in CSS px from the top-left of the items' box."""
    rect: QRectF                          # the item's border box
    border_top: float
    image: QRectF | None
    content: QRectF
    header: QRectF                        # the inline-block header
    meta: QRectF | None = None
    meta_spans: list[QRectF] = field(default_factory=list)
    description: QRectF | None = None
    paragraphs: list[QRectF] = field(default_factory=list)
    extra: QRectF | None = None
    extra_spans: list[QRectF] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)


def _collapsed(prev_bottom: float, top: float) -> float:
    """Vertical margins of adjacent blocks collapse to the larger."""
    return max(prev_bottom, top)


def _image_box(image: QImage) -> tuple[float, float]:
    """`.image` is 175 px wide; its `img` is `width: 100%; height: auto`."""
    w = length(TOKENS["imageWidth"])
    return w, _lu(image.height() * w / image.width())


def layout_item(spec: ItemSpec, width: float, y: float, style: ItemStyle) -> ItemLayout:
    """Lay out one item whose border box starts at ``y``."""
    T = TOKENS
    em = length(T["emSize"])
    top = y + style.border_top + style.padding[0]
    img_w = img_h = 0.0
    if spec.image is not None:
        img_w, img_h = _image_box(spec.image)
    pad_left = length(T["contentImageDistance"]) if spec.image is not None else 0.0
    cx = img_w + pad_left                         # the content text's left edge
    cw = width - cx
    line_h = lu_round(float(T["lineHeight"][:-2]) * em)          # the page's 19.999 px: 20
    runs: list[Run] = []

    # the header: an inline-block in an anonymous line of the content's strut
    hpx = length(T["headerFontSize"], em)
    hw = lu_round(text_width(spec.header, hpx, 700))
    b_strut = text_baseline(em, line_h, 400)
    b_head = text_baseline(hpx, line_h, 700)
    head_mt = length(T["headerMargin"].split()[0], hpx)       # -0.21425em: a negative margin
    above = max(float(b_strut), b_head + head_mt)
    below = max(line_h - b_strut, line_h - b_head)
    first_line_h = above + below
    header = QRectF(cx, top + above - b_head, hw, line_h)
    runs.append(Run(spec.header, cx, top + above, hpx, 700, "header"))
    cursor, prev_bottom = first_line_h, 0.0

    lay = ItemLayout(QRectF(0.0, y, width, 0.0), style.border_top,
                     QRectF(0.0, top, img_w, img_h) if spec.image is not None else None,
                     QRectF(img_w, top, width - img_w, 0.0), header)

    meta_m = box4(T["metaMargin"], em)
    if spec.meta:
        cursor += _collapsed(prev_bottom, meta_m[0])
        mh = length(T["metaLineHeight"], em)
        lay.meta = QRectF(cx, top + cursor, cw, mh)
        base = top + cursor + text_baseline(em, mh, 400)
        a, d = inline_box(em, 400)
        x = cx
        for i, text in enumerate(spec.meta):
            w = lu_round(text_width(text, em, 400))
            lay.meta_spans.append(QRectF(x, base - a, w, a + d))
            runs.append(Run(text, x, base, em, 400, "meta"))
            x += w + (length(T["metaSpacing"], em) if i < len(spec.meta) - 1 else 0.0)
        cursor += mh
        prev_bottom = meta_m[2]

    if spec.description:
        cursor += _collapsed(prev_bottom, length(T["descriptionDistance"], em))
        dtop = cursor
        dlh = lu_round(float(T["descriptionLineHeight"][:-2]) * em)
        b_line = text_baseline(em, dlh, 400)
        p_gap = length(T["paragraphDistance"], em)
        for i, para in enumerate(spec.description):
            lines = wrap(para, cw, em, 400)
            ptop = cursor
            for j, line in enumerate(lines):
                runs.append(Run(line, cx, top + ptop + j * dlh + b_line, em, 400, "description"))
            lay.paragraphs.append(QRectF(cx, top + ptop, cw, len(lines) * dlh))
            cursor = ptop + len(lines) * dlh + (p_gap if i < len(spec.description) - 1 else 0.0)
        lay.description = QRectF(cx, top + dtop, cw, cursor - dtop)
        prev_bottom = 0.0

    if spec.extra:
        em_ = box4(T["extraMargin"], em)
        cursor += _collapsed(prev_bottom, em_[0])
        lay.extra = QRectF(cx, top + cursor, cw, line_h)
        base = top + cursor + text_baseline(em, line_h, 400)
        a, d = inline_box(em, 400)
        x = cx
        gap = length(T["extraHorizontalSpacing"], em)
        for text in spec.extra:
            w = lu_round(text_width(text, em, 400))
            lay.extra_spans.append(QRectF(x, base - a, w, a + d))
            runs.append(Run(text, x, base, em, 400, "extra"))
            x += w + gap
        cursor += line_h
        prev_bottom = 0.0

    content_h = cursor + prev_bottom
    lay.content.setHeight(content_h)
    inner = max(content_h, img_h)
    lay.rect.setHeight(style.border_top + style.padding[0] + inner + style.padding[1])
    lay.runs = runs
    return lay


def layout_items(specs: list[ItemSpec], width: float, divided: bool = False,
                 relaxed: str | None = None) -> tuple[list[ItemLayout], float, float]:
    """Stack the items: adjacent vertical margins collapse. Returns the layouts, the bottom of the
    last item and the leading margin: the first item's top margin collapses through the
    `ui items` block, so the block's own box starts that far down (and a relaxed last item's
    bottom margin hangs below it)."""
    styles = [resolve_item(i, len(specs), divided, relaxed) for i in range(len(specs))]
    lead = styles[0].margin[0]
    out: list[ItemLayout] = []
    y = lead
    for i, (spec, s) in enumerate(zip(specs, styles, strict=True)):
        if i:
            y += _collapsed(styles[i - 1].margin[1], s.margin[0])
        lay = layout_item(spec, width, y, s)
        out.append(lay)
        y += lay.rect.height()
    return out, y, lead


# -- the widget ------------------------------------------------------------------------------

def _role_colour(role: str) -> QColor:
    T = TOKENS
    return colour(T[{"header": "headerColor", "meta": "metaColor", "description": "descriptionColor",
                     "extra": "extraColor"}[role]])


class Items(QWidget):
    """`.ui.items`: ``specs`` as items ``width`` wide. ``link`` makes them `ui link items`: a hover
    turns the header blue and a click on one is an activation (``activated`` carries its index)."""

    activated = Signal(int)

    def __init__(self, specs: list[ItemSpec], divided: bool = False, relaxed: str | None = None,
                 link: bool = False, width: float = 500.0, parent: QWidget | None = None):
        super().__init__(parent)
        resolve_item(0, 1, divided, relaxed)   # validate early
        if not specs:
            raise ValueError("items need at least one item")
        self.specs, self.divided, self.relaxed, self.link = specs, divided, relaxed, link
        self._width = width
        self._layouts, self._height, self._lead = layout_items(specs, width, divided, relaxed)
        self._hover_item: int | None = None
        self._hover_header: int | None = None
        self._tracks: list[Track | None] = []
        fade = timing("item.header", ms(TOKENS["defaultDuration"]), TOKENS["defaultEasing"])
        for i, s in enumerate(specs):
            self._tracks.append(Track(self, "header-colour", self._header_target(i), fade,
                                      self.update) if s.header_link else None)
        self.setMouseTracking(True)
        self.resize(round(width), round(self._height))

    # -- state ---------------------------------------------------------------------------
    def state(self) -> str:
        if self._hover_header is not None:
            return "hover-header"
        return "hover-item" if self._hover_item is not None else "default"

    def hover_item(self) -> int:
        """The index of the item under the pointer, or -1."""
        return -1 if self._hover_item is None else self._hover_item

    def layout_now(self) -> list[ItemLayout]:
        return self._layouts

    def height_now(self) -> float:
        """The items' height (the block's border box; it starts ``lead`` down)."""
        return self._height - self._lead

    def lead(self) -> float:
        return self._lead

    def tracks(self) -> list[Track]:
        return [t for t in self._tracks if t is not None]

    def _header_target(self, i: int) -> QColor:
        """The colour the header of item ``i`` is heading for. A `link items` header turns
        `linkHoverColor` while its item is hovered, an `a.header` while it is."""
        hovered = (self.link and self._hover_item == i) or self._hover_header == i
        return colour(TOKENS["headerLinkHoverColor" if hovered else "headerColor"])

    def header_colour(self, i: int) -> QColor:
        t = self._tracks[i]
        return t.value if t is not None else self._header_target(i)

    def _retarget(self) -> None:
        for i, t in enumerate(self._tracks):
            if t is not None:
                t.retarget(self._header_target(i))
        self.update()

    def set_hover(self, item: int | None, header: bool = False) -> None:
        self._hover_item = item
        self._hover_header = item if header else None
        self._retarget()

    def _item_at(self, pos: QPointF) -> int | None:
        for i, lay in enumerate(self._layouts):
            if lay.rect.contains(pos):
                return i
        return None

    def _header_at(self, pos: QPointF, i: int | None) -> bool:
        return i is not None and self.specs[i].header_link and self._layouts[i].header.contains(
            pos)

    # -- events --------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        i = self._item_at(pos)
        self.set_hover(i, self._header_at(pos, i))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._item_at(event.position())
        if self.link and i is not None:
            self.activated.emit(i)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(round(self._width), round(self._height))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        T = TOKENS
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rule = colour(T["dividedBorder"].split(None, 2)[2])
        exposed = Exposed(event.region())
        for i, lay in enumerate(self._layouts):
            if lay.border_top and exposed.meets(QRectF(0.0, lay.rect.y(), lay.rect.width(),
                                                       lay.border_top), 2.0):
                ry = math.floor(lay.rect.y() + 0.5)             # a border sits on a whole pixel
                p.fillRect(QRectF(0.0, ry, lay.rect.width(), lay.border_top), rule)
            if (lay.image is not None and self.specs[i].image is not None
                    and exposed.meets(lay.image, 2.0)):
                clip = QPainterPath()
                r = length(T["imageBorderRadius"])        # not 0: the image has a content
                snapped = QRectF(lay.image.x(), math.floor(lay.image.y() + 0.5),
                                 lay.image.width(), lay.image.height())   # an image is snapped
                clip.addRoundedRect(snapped, r, r)
                p.save()
                p.setClipPath(clip)
                p.drawImage(snapped, self.specs[i].image)
                p.restore()
            for run in lay.runs:
                if not exposed.meets_text(run.x, run.baseline, run.text, run.px, run.weight):
                    continue
                p.setFont(font(run.px, run.weight))
                if run.role == "header":
                    p.setPen(self.header_colour(i))
                else:
                    p.setPen(_role_colour(run.role))
                draw_text(p, QPointF(run.x, math.floor(run.baseline + 0.5)), run.text)
        p.end()


def declared_transitions(widget: Items) -> list[dict]:
    """The timing the live widget animates with, per part: the header's colour track is read
    back from its animation; the item's box-shadow and the extra line's colour (static: nothing
    in a specimen changes them) from the table."""
    out = []
    for i in range(len(widget.specs)):
        track = widget._tracks[i]
        for spec in TRANSITIONS:
            if spec["part"] == "header":
                if track is None:
                    continue
                curve = track.anim.easingCurve()
                out.append({"part": f"header{i + 1}", "property": "color",
                            "duration_ms": float(track.anim.duration()),
                            "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                            "bezier": bezier_of(curve)})
                continue
            if spec["part"] == "extra" and not widget.specs[i].extra:
                continue
            curve = easing_curve(TOKENS[spec["easing"]])
            out.append({"part": f"{spec['part']}{i + 1}", "property": spec["property"],
                        "duration_ms": ms(TOKENS[spec["duration"]]),
                        "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                        "bezier": bezier_of(curve)})
    return out

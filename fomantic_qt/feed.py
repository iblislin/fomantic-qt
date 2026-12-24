# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.feed`: a stack of `.event`s, each a `.label` (an image or an icon, 2.5em wide)
beside a `.content` of an optional `.date`, a `.summary` (text, links, a `.user` and an inline
`.date`), `.extra` text or images and a `.meta` line holding a `.like` link and its heart; the
sizes mini to massive and the like link under the pointer.

Every value comes from ``TOKENS`` (the feed's LESS scope: site.variables then feed.variables);
``layout_feed`` flattens feed.css's cascade. Not ported: `connected`, `divided`, `ordered` and
coloured labels, `inverted`, `disabled`, text labels (`data-text`), `.ui.label` in a label, a
summary or an extra line that wraps, a meta of more than the like link and the `.user img`
rules (an image that is 10em tall).

An event is a flex row: the label (`flex: 0 0 auto`, `align-self: stretch`) and the content
(`flex: 1 1 auto`; after a label it has margins of 0.5em and 0.35714286em above and below and
1.14285714em to its left). The content is a block (a flex item, so margins inside it do not
collapse out): the `.date` (its negative top margin pulls it up), the summary's line, the
extra blocks (0.5em apart) and the line of the `.meta` inline-block. The lines are 20 px (the
page's inherited 19.999 px) whatever the size, and a line holding an inline-block is as tall as
its tallest baseline-aligned part.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._renamed import renamed
from fomantic_qt import icon as _icon
from fomantic_qt._box import Exposed, draw_text, font, rounded, text_width
from fomantic_qt._css import Track, bezier_of, colour, mark_px, px_unit
from fomantic_qt._timing import timing
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_round
from fomantic_qt.statistic import icon_baseline
from fomantic_qt.text import inline_box

__all__ = ["Feed", "EventSpec", "Piece", "TOKENS", "SIZES", "TRANSITIONS", "layout_feed",
           "declared_transitions"]

SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
LINK_COLOUR = "#4183c4"       # site.css: `a { color: #4183c4 }`

TOKENS: dict[str, str] = {
    "margin": "1em 0",
    "eventWidth": "100%",
    "eventPadding": "0.21428571rem 0",
    "eventMargin": "0",
    "eventBackground": "none",
    "eventDivider": "none",
    "labelWidth": "2.5em",
    "labelHeight": "auto",
    "labelAlignSelf": "stretch",
    "labelTextAlign": "left",
    "iconLabelOpacity": "1",
    "iconLabelWidth": "100%",
    "iconLabelSize": "1.5em",
    "iconLabelPadding": "0.25em",
    "iconLabelBackground": "none",
    "iconLabelBorderRadius": "0",
    "iconLabelBorder": "none",
    "iconLabelColor": "rgba(0, 0, 0, 0.6)",
    "imageLabelWidth": "100%",
    "imageLabelHeight": "auto",
    "imageLabelBorderRadius": "500rem",
    "labeledContentMargin": "0.5em 0 0.35714286em 1.14285714em",
    "lastLabeledContentPadding": "0",
    "contentAlignSelf": "stretch",
    "contentTextAlign": "left",
    "contentWordWrap": "break-word",
    "dateMargin": "-0.5rem 0 0",
    "datePadding": "0",
    "dateColor": "rgba(0, 0, 0, 0.4)",
    "dateFontSize": "1em",
    "dateFontWeight": "normal",
    "dateFontStyle": "normal",
    "summaryMargin": "0",
    "summaryFontSize": "1em",
    "summaryFontWeight": "bold",
    "summaryColor": "rgba(0, 0, 0, 0.87)",
    "summaryDateDisplay": "inline-block",
    "summaryDateFloat": "none",
    "summaryDateMargin": "0 0 0 0.5em",
    "summaryDatePadding": "0",
    "summaryDateFontSize": "0.85714286em",
    "summaryDateFontWeight": "normal",
    "summaryDateFontStyle": "normal",
    "summaryDateColor": "rgba(0, 0, 0, 0.4)",
    "userFontWeight": "bold",
    "userDistance": "0",
    "extraMargin": "0.5em 0 0",
    "extraBackground": "none",
    "extraPadding": "0",
    "extraColor": "rgba(0, 0, 0, 0.87)",
    "extraImageMargin": "0 0.25em 0 0",
    "extraImageWidth": "6em",
    "extraTextPadding": "0",
    "extraTextPointer": "none",
    "extraTextFontSize": "1em",
    "extraTextLineHeight": "1.4285em",
    "extraTextMaxWidth": "500px",
    "metadataDisplay": "inline-block",
    "metadataFontSize": "0.85714286em",
    "metadataMargin": "0.5em 0 0",
    "metadataBackground": "none",
    "metadataBorder": "none",
    "metadataBorderRadius": "0",
    "metadataBoxShadow": "none",
    "metadataPadding": "0",
    "metadataColor": "rgba(0, 0, 0, 0.6)",
    "metadataElementSpacing": "0.75em",
    "likeColor": "\"\"",
    "likeHoverColor": "#ff2733",
    "likeActiveColor": "#ef404a",
    "likeTransition": "0.2s color ease",
    "metadataDivider": "\"\"",
    "metadataDividerColor": "rgba(0, 0, 0, 0.2)",
    "metadataDividerOffset": "-1em",
    "metadataActionCursor": "pointer",
    "metadataActionOpacity": "1",
    "metadataActionColor": "rgba(0, 0, 0, 0.5)",
    "metadataActionTransition": "color 0.1s ease",
    "metadataActionHoverColor": "rgba(0, 0, 0, 0.95)",
    "emSize": "14px",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "lineHeight": "1.4285em",
    "mini": "0.78571429rem",
    "tiny": "0.85714286rem",
    "small": "0.92857143rem",
    "medium": "1rem",
    "large": "1.14285714rem",
    "big": "1.28571429rem",
    "huge": "1.42857143rem",
    "massive": "1.71428571rem",
    "defaultDuration": "0.1s",
    "defaultEasing": "ease",
    "disabledOpacity": "0.45",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "extraTextMaxWidth")

# Machine-readable animation table (tier 3): the `.like` link fades its colour in 0.2 s
# (`.meta .like { transition: 0.2s color ease }`, more specific than the 0.1 s of `.meta a`).
TRANSITIONS: list[dict] = [
    {"part": "like", "property": "color", "duration": 0.2, "easing": "ease", "delay_ms": 0.0},
]


# -- lengths --------------------------------------------------------------------------------

def _lu(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it: a multiple of 1/64 px, truncated toward zero."""
    return math.trunc(v * 64) / 64


def f32(v: float) -> float:
    return float(np.float32(v))


def length(value: str, em: float | None = None, root: float | None = None) -> float:
    """A token length in px: `px`, `em` (of ``em``), `rem` (of ``root``), a float32 product
    truncated to a LayoutUnit."""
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


def font_size(size: str | None) -> float:
    """The `font-size` a size class gives `.ui.feed`."""
    if size is None:
        return length(TOKENS["emSize"])
    if size not in SIZES:
        raise ValueError(f"unknown feed size {size!r}")
    return f32(f32(float(TOKENS[size][:-3])) * f32(length(TOKENS["emSize"])))


def page_line_height() -> float:
    """The page's `line-height: 1.4285em`, inherited as the computed 19.999 px: a 20 px line."""
    return lu_round(float(TOKENS["lineHeight"][:-2]) * length(TOKENS["emSize"]))


def text_baseline(font_px: float, lh: float, weight: int) -> int:
    """The baseline of a line, from its top: the font's rounded ascent plus the half-leading,
    floored (Chromium)."""
    a, d = inline_box(font_px, weight)
    return math.floor((lh - (a + d)) / 2) + a


def wrap_break(text: str, width: float, px_size: float, weight: int) -> list[str]:
    """Break ``text`` into lines no wider than ``width`` as `word-wrap: break-word` does."""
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


# -- the content -----------------------------------------------------------------------------

@dataclass
class Piece:
    """One piece of a summary: `text`, a `link` (an `a`), a `user` (an inline-block link) or a
    `date` (an inline-block of 0.857em, 0.5em after the text before it)."""
    kind: str
    text: str

    def __post_init__(self):
        if self.kind not in ("text", "link", "user", "date"):
            raise ValueError(f"unknown summary piece {self.kind!r}")


@dataclass
class EventSpec:
    """One event. ``label``: a QImage (an `img`, drawn round) or a Fomantic icon name; ``date``:
    a block `.date` above the summary; ``extra_text`` / ``extra_images``: the `.extra` blocks;
    ``like``: the text of a `.meta` holding a `.like` link with the like icon (`4 Likes`)."""
    label: QImage | str | None = None
    date: str | None = None
    summary: tuple[Piece, ...] = ()
    extra_text: str | None = None
    extra_images: tuple[QImage, ...] = ()
    like: str | None = None

    def __post_init__(self):
        if isinstance(self.label, str):
            _icon.require(self.label)


@dataclass
class Run:
    """One piece of text (its left edge and baseline) and the colour role it paints in."""
    text: str
    x: float
    baseline: float
    px: float
    weight: int
    role: str          # text | link | date | extra | like


@dataclass
class EventLayout:
    """One event's boxes, in CSS px from the top-left of the feed's box."""
    spec: EventSpec
    rect: QRectF
    pad_top: float
    pad_bottom: float
    label: QRectF | None = None
    label_img: QRectF | None = None        # an image label's `img`
    label_icon: QRectF | None = None       # an icon label's `i.icon` (its border box)
    icon_glyph: QRectF | None = None       # where the glyph is drawn
    icon_px: float = 0.0
    content: QRectF | None = None
    date: QRectF | None = None
    summary: QRectF | None = None
    user: QRectF | None = None             # the `a.user` inline-block
    summary_date: QRectF | None = None
    extra_text: QRectF | None = None
    extra_images: QRectF | None = None
    images: list[QRectF] = field(default_factory=list)
    meta: QRectF | None = None
    like: QRectF | None = None             # the `a.like` inline box
    like_icon: QRectF | None = None
    like_icon_px: float = 0.0
    runs: list[Run] = field(default_factory=list)


def layout_event(spec: EventSpec, index: int, count: int, width: float, y: float,
                 em: float) -> EventLayout:
    """Lay out one event whose border box starts at ``y``."""
    T = TOKENS
    L = page_line_height()
    b_s = text_baseline(em, L, 400)
    pad = box4(T["eventPadding"], em)
    pad_top = 0.0 if index == 0 else pad[0]
    pad_bottom = 0.0 if index == count - 1 else pad[2]
    top = y + pad_top
    lay = EventLayout(spec, QRectF(0.0, y, width, 0.0), pad_top, pad_bottom)
    runs: list[Run] = []

    # the label: an image or an icon in a block of 2.5em, its height a line holding it
    label_w = label_h = 0.0
    if spec.label is not None:
        label_w = length(T["labelWidth"], em)
        if isinstance(spec.label, QImage):
            ih = _lu(spec.label.height() * label_w / spec.label.width())
            above, below = max(float(b_s), ih), L - b_s
            label_h = above + below
            lay.label_img = QRectF(0.0, top + above - ih, label_w, ih)
        else:
            f = f32(f32(float(T["iconLabelSize"][:-2])) * f32(em))
            p = length(T["iconLabelPadding"], f)
            ib = p + icon_baseline(f)                 # the icon's baseline, from its top
            above, below = max(float(b_s), ib), max(L - b_s, f - ib)
            label_h = above + below
            it = top + above - ib
            lay.label_icon = QRectF(0.0, it, label_w, f)
            lay.icon_glyph = QRectF(p + (label_w - 2 * p - f) / 2, it + p, f, f)
            lay.icon_px = f
        lay.label = QRectF(0.0, top, label_w, label_h)

    # the content
    if spec.label is not None:
        cm = box4(T["labeledContentMargin"], em)
    else:
        cm = (0.0, 0.0, 0.0, 0.0)
    cx = label_w + cm[3]
    cw = width - cx
    ct = top + cm[0]
    cursor = 0.0
    if spec.date is not None:
        dm = length(T["dateMargin"].split()[0], em)
        lay.date = QRectF(cx, ct + cursor + dm, cw, L)
        runs.append(Run(spec.date, cx, ct + cursor + dm + text_baseline(em, L, 400), em, 400,
                        "date"))
        cursor += dm + L
    if spec.summary:
        cursor = _summary(lay, spec.summary, cx, ct + cursor, em, L, runs) - ct
    em_top = length(T["extraMargin"].split()[0], em)
    if spec.extra_text is not None:
        cursor += em_top
        lh = lu_round(float(T["extraTextLineHeight"][:-2]) * em)
        mw = min(cw, float(T["extraTextMaxWidth"][:-2]))
        lines = wrap_break(spec.extra_text, mw, em, 400)
        b_t = text_baseline(em, lh, 400)
        for j, ln in enumerate(lines):
            runs.append(Run(ln, cx, ct + cursor + j * lh + b_t, em, 400, "extra"))
        lay.extra_text = QRectF(cx, ct + cursor, mw, len(lines) * lh)
        cursor += len(lines) * lh
    if spec.extra_images:
        cursor += em_top
        iw = length(T["extraImageWidth"], em)
        gap = length(T["extraImageMargin"].split()[1], em)
        hs = [_lu(i.height() * iw / i.width()) for i in spec.extra_images]
        above, below = max(float(b_s), max(hs)), L - b_s
        x = cx
        for h in hs:
            lay.images.append(QRectF(x, ct + cursor + above - h, iw, h))
            x += iw + gap
        lay.extra_images = QRectF(cx, ct + cursor, cw, above + below)
        cursor += above + below
    if spec.like is not None:
        cursor = _meta(lay, spec.like, cx, ct + cursor, em, L, b_s, runs) - ct
    lay.runs = runs
    content_h = cursor
    inner = max(label_h, cm[0] + content_h + cm[2])
    if spec.label is not None:
        lay.label.setHeight(inner)
    lay.content = QRectF(cx, ct, cw, inner - cm[0] - cm[2])
    lay.rect.setHeight(pad_top + inner + pad_bottom)
    return lay


def _summary(lay: EventLayout, pieces: tuple[Piece, ...], x0: float, y: float, em: float,
             L: float, runs: list[Run]) -> float:
    """The summary's single line (text, links and inline-blocks aligned on one baseline) at
    ``y``; returns the line's bottom."""
    T = TOKENS
    b_s = text_baseline(em, L, 700)
    above, below = float(b_s), L - b_s
    dpx = f32(f32(float(T["summaryDateFontSize"][:-2])) * f32(em))
    b_d = text_baseline(dpx, L, 400)
    placed = []
    x = x0
    for pc in pieces:
        if pc.kind == "date":
            x += length(T["summaryDateMargin"].split()[3], dpx)
            w = lu_round(text_width(pc.text, dpx, 400))
            above, below = max(above, float(b_d)), max(below, L - b_d)
        else:
            w = lu_round(text_width(pc.text, em, 700))
        placed.append((pc, x, w))
        x += w
    base = y + above
    a, d = inline_box(em, 700)
    for pc, px_, w in placed:
        if pc.kind == "date":
            lay.summary_date = QRectF(px_, base - b_d, w, L)
            runs.append(Run(pc.text, px_, base, dpx, 400, "date"))
        else:
            role = "text" if pc.kind == "text" else "link"
            if pc.kind == "user":
                lay.user = QRectF(px_, base - b_s, w, L)
            runs.append(Run(pc.text, px_, base, em, 700, role))
    lay.summary = QRectF(x0, y, lay.rect.width() - x0, above + below)
    return y + above + below


def _meta(lay: EventLayout, text: str, x0: float, y: float, em: float, L: float, b_s: int,
          runs: list[Run]) -> float:
    """The `.meta` inline-block holding the `.like` link, in the line below ``y``; returns
    the line's bottom."""
    T = TOKENS
    mpx = f32(f32(float(T["metadataFontSize"][:-2])) * f32(em))
    mm = length(T["metadataMargin"].split()[0], mpx)
    b_m = text_baseline(mpx, L, 400)
    # the meta's own line: the strut and the icon (an inline-block of 1em with a 1.18em width)
    ib = icon_baseline(mpx)
    meta_h = max(b_m, ib) + max(L - b_m, mpx - ib)
    base_in = max(b_m, ib)                            # the meta's baseline, from its top
    iw = _lu(f32(f32(1.18) * f32(mpx)))
    ig = length("0.25rem")
    tw = lu_round(text_width(" " + text, mpx, 400))
    meta_w = iw + ig + tw
    above, below = max(float(b_s), mm + base_in), max(L - b_s, meta_h - base_in)
    mt = y + above - base_in
    lay.meta = QRectF(x0, mt, meta_w, meta_h)
    base = mt + base_in
    a, d = inline_box(mpx, 400)
    lay.like = QRectF(x0, base - a, meta_w, a + d)
    lay.like_icon = QRectF(x0, base - ib, iw, mpx)
    lay.like_icon_px = mpx
    runs.append(Run(" " + text, x0 + iw + ig, base, mpx, 400, "like"))
    return y + above + below


def layout_feed(specs: list[EventSpec], width: float, *, size: str | None = None) -> tuple[
        list[EventLayout], float]:
    """Lay out a `ui feed` ``width`` wide: returns the events' layouts and the feed's height."""
    em = font_size(size)
    out: list[EventLayout] = []
    y = 0.0
    for i, spec in enumerate(specs):
        lay = layout_event(spec, i, len(specs), width, y, em)
        out.append(lay)
        y += lay.rect.height()
    return out, y


# -- the widget ------------------------------------------------------------------------------

def _snap(v: float) -> int:
    """Chromium paints a box on whole pixels: each edge rounds half up."""
    return math.floor(v + 0.5)


def snapped(r: QRectF) -> QRectF:
    x0, y0, x1, y1 = _snap(r.left()), _snap(r.top()), _snap(r.right()), _snap(r.bottom())
    return QRectF(x0, y0, x1 - x0, y1 - y0)


def _glyph_ink(box: QRectF, px_size: float) -> QRectF:
    """Where a glyph of ``px_size`` can be painted that starts in, or is centred in, ``box``."""
    return box.united(QRectF(box.x(), box.y(), px_size, px_size)).adjusted(
        -px_size, -1.0, px_size, 1.0)


@renamed("size", "size_name")
class Feed(QWidget):
    """`.ui.feed`: ``specs`` laid out ``width`` wide. The `.like` link of an event fades its
    colour in 0.2 s under the pointer and its heart turns red at once; a click on a like link
    is an activation (``activated`` carries the event's index)."""

    activated = Signal(int)

    def __init__(self, specs: list[EventSpec], *, width: float = 800.0, size: str | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.specs, self.size_name = specs, size
        self._width = width
        self._events, self._height = layout_feed(specs, width, size=size)
        self._hover: int | None = None
        self._like: list[Track | None] = []
        spec = TRANSITIONS[0]       # (its duration is in seconds)
        fade = timing("feed.like", spec["duration"] * 1000.0, spec["easing"])
        for ev in self._events:
            self._like.append(Track(self, "like-colour", colour(TOKENS["metadataActionColor"]),
                                    fade, self.update)
                              if ev.spec.like is not None else None)
        self.setMouseTracking(True)
        self.resize(round(width), round(self._height))

    # -- state ---------------------------------------------------------------------------
    def events(self) -> list[EventLayout]:
        return self._events

    def height_now(self) -> float:
        return self._height

    def width_now(self) -> float:
        return self._width

    def tracks(self) -> list[Track]:
        return [t for t in self._like if t is not None]

    def state(self) -> str:
        return "default" if self._hover is None else "hover-like"

    def hover_like(self) -> int:
        """The index of the event whose like link is under the pointer, or -1."""
        return -1 if self._hover is None else self._hover

    def _like_target(self, i: int) -> QColor:
        return colour(TOKENS["metadataActionHoverColor" if self._hover == i
                             else "metadataActionColor"])

    def like_colour(self, i: int) -> QColor:
        t = self._like[i]
        return t.value if t is not None else colour(TOKENS["metadataActionColor"])

    def icon_colour(self, i: int) -> QColor:
        """The heart: red while the link is hovered, else the link's own (inherited) colour."""
        if self._hover == i:
            return colour(TOKENS["likeHoverColor"])
        return self.like_colour(i)

    def set_hover(self, event: int | None) -> None:
        self._hover = event
        for i, t in enumerate(self._like):
            if t is not None:
                t.retarget(self._like_target(i))
        self.update()

    # -- events --------------------------------------------------------------------------
    def _hit(self, pos: QPointF) -> int | None:
        for i, ev in enumerate(self._events):
            if ev.like is not None and (ev.like.contains(pos) or ev.like_icon.contains(pos)):
                return i
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(self._hit(event.position()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._hit(event.position())
        if i is not None:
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
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        exposed = Exposed(event.region())
        for i, ev in enumerate(self._events):
            if (ev.label_img is not None and isinstance(ev.spec.label, QImage)
                    and exposed.meets(ev.label_img, 2.0)):
                img = snapped(ev.label_img)
                clip = QPainterPath()
                clip.addPath(rounded(img, min(img.width(), img.height()) / 2))
                p.save()
                p.setClipPath(clip)
                p.drawImage(img, ev.spec.label)
                p.restore()
            if ev.icon_glyph is not None and exposed.meets(_glyph_ink(ev.icon_glyph, ev.icon_px)):
                size = max(round(ev.icon_px), 1)
                glyph = _icon.render(ev.spec.label, size, colour(T["iconLabelColor"]))
                p.drawImage(QPointF(ev.icon_glyph.x(), ev.icon_glyph.y()), glyph)
            for img_rect, image in zip(ev.images, ev.spec.extra_images, strict=False):
                if exposed.meets(img_rect, 2.0):
                    p.drawImage(snapped(img_rect), image)
            if ev.like_icon is not None and exposed.meets(_glyph_ink(ev.like_icon,
                                                                     ev.like_icon_px)):
                size = max(round(ev.like_icon_px), 1)
                glyph = _icon.render("like", size, self.icon_colour(i))
                p.drawImage(QPointF(ev.like_icon.x() + (ev.like_icon.width() - size) / 2,
                                    ev.like_icon.y()), glyph)
            for run in ev.runs:
                if not exposed.meets_text(run.x, run.baseline, run.text, run.px, run.weight):
                    continue
                if run.role == "text":
                    c = colour(T["summaryColor"])
                elif run.role == "link":
                    c = colour(LINK_COLOUR)
                elif run.role == "date":
                    c = colour(T["dateColor"])
                elif run.role == "extra":
                    c = colour(T["extraColor"])
                else:
                    c = self.like_colour(i)
                p.setFont(font(run.px, run.weight))
                p.setPen(c)
                draw_text(p, QPointF(run.x, math.floor(run.baseline + 0.5)), run.text)
        p.end()


def declared_transitions(widget: Feed) -> list[dict]:
    """The timing the live widget animates with: a `.like` link's colour fade, read back from its
    track. ``part`` is ``like<k>`` for the k-th event."""
    out = []
    for i, track in enumerate(widget._like, start=1):
        if track is None:
            continue
        curve = track.anim.easingCurve()
        out.append({"part": f"like{i}", "property": "color",
                    "duration_ms": float(track.anim.duration()), "delay_ms": 0.0,
                    "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out

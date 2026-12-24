# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.comments`: a stack of `.comment`s, each an `.avatar` (a 2.5em float) beside a
`.content` of an author, the metadata, the text and the actions, and `.comments` nested inside a
comment for replies; `collapsed` comments, `threaded` replies (a 1 px line down the replies'
left), `minimal` actions (hidden until the pointer is over the comment's content: opacity 0.2 s
ease after a 0.1 s delay) and the sizes mini to massive.

Every value comes from ``TOKENS`` (the comment's LESS scope: site.variables then
comment.variables); ``layout_comments`` flattens comment.css's cascade. Not ported: `inverted`,
`disabled`, the reply form and a metadata or action list that wraps onto a second line.

The line height is the number 1.2 (the text's 1.3), so a line is the font size times it,
truncated to 1/64 px (a length such as 1.4285em rounds instead); a comment's first line holds the
author (inline) and the metadata (an inline-block of 0.875em, baseline-aligned), the text is a
block between margins of 0.25em and 0.5em, and the actions a line of inline-blocks. Vertical
margins of adjacent siblings collapse (a nested block's bottom margin through its comment's).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import guard, holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt._renamed import renamed
from fomantic_qt._box import Exposed, draw_text, font, rounded, text_width
from fomantic_qt._css import Track, bezier_of, colour, ms, mark_px, px_unit
from fomantic_qt._timing import timing
from fomantic_qt.config import root_px
from fomantic_qt._textflow import lu_round
from fomantic_qt.text import inline_box

__all__ = ["Comments", "CommentSpec", "TOKENS", "SIZES", "TRANSITIONS", "layout_comments",
           "declared_transitions"]

SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")

TOKENS: dict[str, str] = {
    "maxWidth": "650px",
    "margin": "1.5em 0",
    "commentBackground": "none",
    "commentMargin": "0.5em 0 0",
    "commentPadding": "0.5em 0 0",
    "commentDivider": "none",
    "commentBorder": "none",
    "commentLineHeight": "1.2",
    "firstCommentMargin": "0",
    "firstCommentPadding": "0",
    "nestedCommentsMargin": "0 0 0.5em 0.5em",
    "nestedCommentsPadding": "1em 0 1em 1em",
    "nestedCommentDivider": "none",
    "nestedCommentBorder": "none",
    "nestedCommentBackground": "none",
    "avatarDisplay": "block",
    "avatarFloat": "left",
    "avatarWidth": "2.5em",
    "avatarHeight": "auto",
    "avatarSpacing": "1em",
    "avatarMargin": "0.2em 0 0",
    "avatarBorderRadius": "0.25rem",
    "contentMargin": "3.5em",
    "authorFontSize": "1em",
    "authorColor": "rgba(0, 0, 0, 0.87)",
    "authorHoverColor": "#1e70bf",
    "authorFontWeight": "bold",
    "metadataDisplay": "inline-block",
    "metadataFontSize": "0.875em",
    "metadataSpacing": "0.5em",
    "metadataContentSpacing": "0.5em",
    "metadataColor": "rgba(0, 0, 0, 0.4)",
    "textFontSize": "1em",
    "textMargin": "0.25em 0 0.5em",
    "textWordWrap": "break-word",
    "textLineHeight": "1.3",
    "actionFontSize": "0.875em",
    "actionContentDistance": "0.75em",
    "actionLinkColor": "rgba(0, 0, 0, 0.4)",
    "actionLinkHoverColor": "rgba(0, 0, 0, 0.8)",
    "replyDistance": "1em",
    "replyHeight": "12em",
    "replyFontSize": "1em",
    "commentReplyDistance": "1em",
    "threadedCommentMargin": "-1.5em 0 -1em 1.25em",
    "threadedCommentPadding": "3em 0 2em 2.25em",
    "threadedCommentBoxShadow": "-1px 0 0 rgba(34, 36, 38, 0.15)",
    "minimalActionPosition": "absolute",
    "minimalActionTop": "0",
    "minimalActionRight": "0",
    "minimalActionLeft": "auto",
    "minimalTransitionDelay": "0.1s",
    "minimalEasing": "ease",
    "minimalDuration": "0.2s",
    "minimalTransition": "opacity 0.2s ease",
    "emSize": "14px",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "lineHeight": "1.4285em",
    "lightTextColor": "rgba(0, 0, 0, 0.4)",
    "linkHoverColor": "#1e70bf",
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
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "hoveredTextColor": "rgba(0, 0, 0, 0.8)",
    "unselectedTextColor": "rgba(0, 0, 0, 0.4)",
    "bold": "bold",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "maxWidth", "threadedCommentBoxShadow")

# Machine-readable animation table (tier 3): a `minimal` comment's `.actions` fade their
# opacity in `minimalDuration` `minimalEasing` after `minimalTransitionDelay`. No other rule of
# comment.css transitions anything (the author and action links change colour at once).
TRANSITIONS: list[dict] = [
    {"part": "actions", "property": "opacity", "duration": "minimalDuration",
     "easing": "minimalEasing", "delay": "minimalTransitionDelay"},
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


def line_height(number: float, font_px: float) -> float:
    """A unitless `line-height` is the font size times it, truncated to a LayoutUnit."""
    return _lu(f32(f32(number) * f32(font_px)))


def font_size(size: str | None) -> float:
    """The `font-size` a size class gives `.ui.comments` (`1rem` of the page's 14 px: none)."""
    if size is None:
        return length(TOKENS["emSize"])
    if size not in SIZES:
        raise ValueError(f"unknown comments size {size!r}")
    return f32(f32(float(TOKENS[size][:-3])) * f32(length(TOKENS["emSize"])))


def collapse(a: float, b: float) -> float:
    """Adjoining vertical margins: the largest positive plus the most negative."""
    pos = max(a, b, 0.0)
    neg = min(a, b, 0.0)
    return pos + neg


# -- the content -----------------------------------------------------------------------------

@dataclass
class CommentSpec:
    """One comment: an ``author``, its ``metadata`` spans, the ``text``, ``actions`` links, an
    optional ``avatar`` image and ``replies`` nested below it. A ``collapsed`` comment is not
    shown at all."""
    author: str
    metadata: tuple[str, ...] = ()
    text: str = ""
    actions: tuple[str, ...] = ()
    avatar: QImage | None = None
    replies: list[CommentSpec] = field(default_factory=list)
    collapsed: bool = False


@dataclass
class Run:
    """One piece of text (its left edge and baseline) and the colour role it paints in."""
    text: str
    x: float
    baseline: float
    px: float
    weight: int
    role: str          # author | metadata | text | action
    index: int = 0     # the action link a run belongs to


@dataclass
class CommentLayout:
    """One comment's boxes, in CSS px from the top-left of the comments' root box."""
    spec: CommentSpec
    path: tuple[int, ...]                 # `nth-child` numbers from the root: (1, 2) is the
    #                                       second reply of the first comment (hidden ones count)
    font_px: float
    rect: QRectF                          # the `.comment` border box
    first: bool                           # `:first-child` of its parent (no margin or padding)
    avatar: QRectF | None
    content: QRectF
    author: QRectF
    metadata: QRectF | None = None
    meta_spans: list[QRectF] = field(default_factory=list)
    text: QRectF | None = None
    actions: QRectF | None = None
    action_links: list[QRectF] = field(default_factory=list)
    nested: QRectF | None = None          # the `.comments` of the replies, its padding box
    thread: QRectF | None = None          # a threaded `.comments`' 1 px line
    runs: list[Run] = field(default_factory=list)
    children: list[CommentLayout] = field(default_factory=list)   # the replies' layouts
    out_margin: float = 0.0               # the nested block's bottom margin, collapsing out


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


@dataclass
class _Flow:
    """Where a list of sibling comments ends: ``bottom`` of the last one's border box and the
    bottom margin that collapses out through it."""
    layouts: list[CommentLayout]
    bottom: float
    out_margin: float


def layout_comment(spec: CommentSpec, path: tuple[int, ...], first: bool, x: float, width: float,
                   y: float,
                   em: float, threaded: bool, minimal: bool) -> CommentLayout:
    """Lay out one comment whose border box starts at ``y``."""
    T = TOKENS
    pad_top = 0.0 if first else box4(T["commentPadding"], em)[0]
    top = y + pad_top
    lh = line_height(float(T["commentLineHeight"]), em)
    img_w = img_h = 0.0
    avatar = None
    if spec.avatar is not None:
        img_w = length(T["avatarWidth"], em)
        img_h = _lu(spec.avatar.height() * img_w / spec.avatar.width())
        avatar = QRectF(x, top + box4(T["avatarMargin"], em)[0], img_w, img_h)
    cx = x + (length(T["contentMargin"], em) if avatar is not None else 0.0)
    cw = x + width - cx
    runs: list[Run] = []

    # the first line: the author (inline), then the metadata (an inline-block of 0.875em)
    a_s = text_baseline(em, lh, 400)
    a_au, d_au = inline_box(em, 700)
    aw = lu_round(text_width(spec.author, em, 700))
    above, below = float(a_s), lh - a_s
    mpx = f32(f32(float(T["metadataFontSize"][:-2])) * f32(em))
    mlh = line_height(float(T["commentLineHeight"]), mpx)
    b_m = text_baseline(mpx, mlh, 400)
    meta_w = 0.0
    spans_w: list[float] = []
    spacing = length(T["metadataContentSpacing"], mpx)
    if spec.metadata:
        spans_w = [lu_round(text_width(t, mpx, 400)) for t in spec.metadata]
        meta_w = sum(spans_w) + spacing * (len(spans_w) - 1)
        above, below = max(above, float(b_m)), max(below, mlh - b_m)
    line1 = above + below
    base1 = top + above
    lay = CommentLayout(spec, path, em, QRectF(x, y, width, 0.0), first, avatar,
                        QRectF(cx, top, cw, 0.0), QRectF(cx, base1 - a_au, aw, a_au + d_au))
    runs.append(Run(spec.author, cx, base1, em, 700, "author"))
    if spec.metadata:
        mx = cx + aw + length(T["metadataSpacing"], mpx)
        my = base1 - b_m
        lay.metadata = QRectF(mx, my, meta_w, mlh)
        a_m, d_m = inline_box(mpx, 400)
        sx = mx
        for t, w in zip(spec.metadata, spans_w, strict=True):
            lay.meta_spans.append(QRectF(sx, my, w, mlh))
            runs.append(Run(t, sx, my + b_m, mpx, 400, "metadata"))
            sx += w + spacing
    cursor = line1

    # the text block
    tm = box4(T["textMargin"], em)
    tlh = line_height(float(T["textLineHeight"]), em)
    cursor += tm[0]
    lines = wrap_break(spec.text, cw, em, 400) if spec.text else []
    b_t = text_baseline(em, tlh, 400)
    for j, ln in enumerate(lines):
        runs.append(Run(ln, cx, top + cursor + j * tlh + b_t, em, 400, "text"))
    lay.text = QRectF(cx, top + cursor, cw, len(lines) * tlh)
    cursor += len(lines) * tlh
    # the actions: a line of inline-blocks, or (minimal) out of the flow at the comment's top
    # right. Out of the flow, the text is the content's last child: its bottom margin collapses
    # out through the content and the comment, to meet the next sibling's top margin
    in_flow = bool(spec.actions) and not minimal
    pending = 0.0 if in_flow else tm[2]
    if in_flow:
        cursor += tm[2]
    if spec.actions:
        apx = f32(f32(float(T["actionFontSize"][:-2])) * f32(em))
        alh = line_height(float(T["commentLineHeight"]), apx)
        b_a = text_baseline(apx, alh, 400)
        gap = length(T["actionContentDistance"], apx)
        widths = [lu_round(text_width(t, apx, 400)) for t in spec.actions]
        total = sum(widths) + gap * (len(widths) - 1)
        if minimal:
            ax, ay = x + width - total, y
        else:
            ax, ay = cx, top + cursor
        lay.actions = QRectF(ax, ay, total if minimal else cw, alh)
        sx = ax
        for k, (t, w) in enumerate(zip(spec.actions, widths, strict=True)):
            lay.action_links.append(QRectF(sx, ay, w, alh))
            runs.append(Run(t, sx, ay + b_a, apx, 400, "action", k))
            sx += w + gap
        if not minimal:
            cursor += alh
    content_h = cursor
    lay.content.setHeight(content_h)
    bottom = top + content_h
    lay.runs = runs
    out_margin = pending
    if any(not r.collapsed for r in spec.replies):
        nm = box4(T["threadedCommentMargin" if threaded else "nestedCommentsMargin"], em)
        npad = box4(T["threadedCommentPadding" if threaded else "nestedCommentsPadding"], em)
        ny = bottom + collapse(pending, nm[0])
        nx = x + nm[3]
        nw = width - nm[3] - nm[1]
        flow = layout_list(spec.replies, path, nx + npad[3], nw - npad[3] - npad[1],
                           ny + npad[0], em, threaded, minimal)
        nbottom = flow.bottom + flow.out_margin + npad[2]
        lay.nested = QRectF(nx, ny, nw, nbottom - ny)
        if threaded:
            lay.thread = QRectF(nx - 1.0, ny, 1.0, nbottom - ny)
        lay.children = flow.layouts
        bottom = nbottom
        out_margin = nm[2]
    lay.rect.setHeight(bottom - y)
    lay.out_margin = out_margin
    return lay


def layout_list(specs: list[CommentSpec], parent: tuple[int, ...], x: float, width: float, y: float,
                em: float, threaded: bool, minimal: bool) -> _Flow:
    """The sibling comments of one `.comments` whose content box starts at ``y``."""
    T = TOKENS
    out: list[CommentLayout] = []
    prev_bottom = y
    prev_margin = None
    mt_default = box4(T["commentMargin"], em)[0]
    for i, spec in enumerate(specs):
        if spec.collapsed:
            continue
        mt = 0.0 if i == 0 else mt_default
        if prev_margin is None:
            top = y + mt
        else:
            top = prev_bottom + collapse(prev_margin, mt)
        lay = layout_comment(spec, (*parent, i + 1), i == 0, x, width, top, em, threaded,
                             minimal)
        out.append(lay)
        prev_bottom = top + lay.rect.height()
        prev_margin = lay.out_margin
    return _Flow(out, prev_bottom, prev_margin or 0.0)


def layout_comments(specs: list[CommentSpec], width: float, *, size: str | None = None,
                    threaded: bool = False, minimal: bool = False) -> tuple[
                        list[CommentLayout], float, float]:
    """Lay out a `ui comments` root ``width`` wide (at most `maxWidth`): returns the top-level
    layouts (their ``child_layouts`` hold the replies), the root's content height and its width."""
    em = font_size(size)
    w = min(width, length(TOKENS["maxWidth"]))
    flow = layout_list(specs, (), 0.0, w, 0.0, em, threaded, minimal)
    return flow.layouts, flow.bottom, w


def flatten(layouts: list[CommentLayout]) -> list[CommentLayout]:
    """Every comment in document order: a comment, then its replies."""
    out: list[CommentLayout] = []
    for lay in layouts:
        out.append(lay)
        out += flatten(lay.children)
    return out


# -- the widget ------------------------------------------------------------------------------

def _snap(v: float) -> int:
    """Chromium paints a box on whole pixels: each edge rounds half up."""
    return math.floor(v + 0.5)


def snapped(r: QRectF) -> QRectF:
    x0, y0, x1, y1 = _snap(r.left()), _snap(r.top()), _snap(r.right()), _snap(r.bottom())
    return QRectF(x0, y0, x1 - x0, y1 - y0)


@renamed("size", "size_name")
class Comments(QWidget):
    """`.ui.comments`: ``specs`` laid out ``width`` wide (at most 650 px). ``minimal`` hides the
    actions until the pointer is over their comment's content (opacity 0.2 s after 0.1 s;
    ``set_hover(..., delay=False)`` skips the delay). The widget is the root's border box;
    ``activated`` carries the index (in document order) of the comment a click landed in, or -1."""

    activated = Signal(int)

    def __init__(self, specs: list[CommentSpec], *, width: float = 650.0, size: str | None = None,
                 threaded: bool = False, minimal: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.specs, self.threaded, self.minimal, self.size_name = specs, threaded, minimal, size
        self._tops, self._height, self._width = layout_comments(
            specs, width, size=size, threaded=threaded, minimal=minimal)
        self._flat = flatten(self._tops)
        self._hover: tuple[int, str, int] | None = None     # comment, part, action link
        self._opacity: list[Track | None] = []
        self._pending: dict[int, QTimer] = {}
        fade = timing("comment.actions", ms(TOKENS["minimalDuration"]), TOKENS["minimalEasing"])
        for lay in self._flat:
            self._opacity.append(Track(self, "opacity", 0.0, fade, self.update)
                                 if minimal and lay.spec.actions else None)
        self.setMouseTracking(True)
        self.resize(round(self._width), round(self._height))

    # -- state ---------------------------------------------------------------------------
    def flat(self) -> list[CommentLayout]:
        return self._flat

    def tops(self) -> list[CommentLayout]:
        return self._tops

    def height_now(self) -> float:
        return self._height

    def width_now(self) -> float:
        return self._width

    def tracks(self) -> list[Track]:
        return [t for t in self._opacity if t is not None]

    def state(self) -> str:
        if self._hover is None:
            return "default"
        return {"author": "hover-author", "action": "hover-action",
                "content": "hover-content"}[self._hover[1]]

    def hover_comment(self) -> int:
        """The index of the comment whose content is under the pointer, or -1."""
        return -1 if self._hover is None else self._hover[0]

    def author_colour(self, i: int) -> QColor:
        hot = self._hover is not None and self._hover[:2] == (i, "author")
        return colour(TOKENS["authorHoverColor" if hot else "authorColor"])

    def action_colour(self, i: int, k: int) -> QColor:
        hot = self._hover is not None and self._hover == (i, "action", k)
        return colour(TOKENS["actionLinkHoverColor" if hot else "actionLinkColor"])

    def actions_opacity(self, i: int) -> float:
        t = self._opacity[i]
        return 1.0 if t is None else t.value

    def _target(self, i: int) -> float:
        return 1.0 if self._hover is not None and self._hover[0] == i else 0.0

    def set_hover(self, comment: int | None, part: str = "content", link: int = 0,
                  delay: bool = True) -> None:
        """Put the pointer over ``comment``'s ``part`` (author | action | content); the
        `minimal` actions' fade starts after its delay unless ``delay`` is false."""
        self._hover = None if comment is None else (comment, part, link)
        for i, t in enumerate(self._opacity):
            if t is None:
                continue
            old = self._pending.pop(i, None)
            if old is not None:
                old.stop()
            target = self._target(i)
            if t.end == target:
                continue
            wait = round(ms(TOKENS["minimalTransitionDelay"])) if delay else 0
            if wait:
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(guard(self, t.retarget, target))
                timer.start(wait)
                self._pending[i] = timer
            else:
                t.retarget(target)
        self.update()

    # -- events --------------------------------------------------------------------------
    def _hit(self, pos: QPointF) -> tuple[int, str, int] | None:
        for i in reversed(range(len(self._flat))):
            lay = self._flat[i]
            if lay.author.contains(pos):
                return i, "author", 0
            for k, r in enumerate(lay.action_links):
                if r.contains(pos):             # an invisible (opacity 0) link is still hovered
                    return i, "action", k
            if lay.content.contains(pos) or (lay.actions is not None
                                             and lay.actions.contains(pos)):
                return i, "content", 0
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        hit = self._hit(event.position())
        self.set_hover(*(hit if hit else (None,)))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.set_hover(None)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.HoverLeave:
            self.set_hover(None)
        return super().event(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        hit = self._hit(event.position())
        self.activated.emit(-1 if hit is None else hit[0])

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
        line = colour(T["threadedCommentBoxShadow"].split(None, 3)[3])
        exposed = Exposed(event.region())
        for i, lay in enumerate(self._flat):
            if lay.thread is not None and exposed.meets(lay.thread, 2.0):
                r = snapped(lay.thread)
                p.fillRect(QRectF(r.x(), r.y(), 1.0, r.height()), line)
            if (lay.avatar is not None and lay.spec.avatar is not None
                    and exposed.meets(lay.avatar, 2.0)):
                img = snapped(lay.avatar)
                clip = QPainterPath()
                radius = length(T["avatarBorderRadius"])
                clip.addPath(rounded(img, radius))
                p.save()
                p.setClipPath(clip)
                p.drawImage(img, lay.spec.avatar)
                p.restore()
            for run in lay.runs:
                if not exposed.meets_text(run.x, run.baseline, run.text, run.px, run.weight):
                    continue
                if run.role == "author":
                    c = self.author_colour(i)
                elif run.role == "metadata":
                    c = colour(T["metadataColor"])
                elif run.role == "text":
                    c = colour(T["textColor"])
                else:
                    c = self.action_colour(i, run.index)
                    c.setAlphaF(c.alphaF() * self.actions_opacity(i))
                p.setFont(font(run.px, run.weight))
                p.setPen(c)
                draw_text(p, QPointF(run.x, math.floor(run.baseline + 0.5)), run.text)
        p.end()


def declared_transitions(widget: Comments) -> list[dict]:
    """The timing the live widget animates with: a `minimal` comment's actions fade (read back
    from its opacity track; the delay is the token the widget waits for)."""
    out = []
    for i, track in enumerate(widget._opacity, start=1):
        if track is None:
            continue
        curve = track.anim.easingCurve()
        out.append({"part": f"actions{i}", "property": "opacity",
                    "duration_ms": float(track.anim.duration()),
                    "delay_ms": ms(TOKENS["minimalTransitionDelay"]),
                    "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out

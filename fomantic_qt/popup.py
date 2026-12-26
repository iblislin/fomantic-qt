# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and the popup module's
# default settings (MIT); see NOTICE.
"""Fomantic `.ui.popup`: chrome around text or any QWidget, anchored to a target.

``Popup(target, text, header, position, size, inverted)`` is a child widget of
``parent`` (default: the target's window), anchored to ``target`` the way the
popup module anchors its element: eight positions, a pointing arrow, the
flip to another position when the popup would leave the window (module
default ``prefer: 'opposite'``), a 50 ms show delay and a 70 ms hide delay on
hover, and the module's default ``scale`` transition (200 ms, `ease`).

Content: text (``text`` / ``header``), or any QWidget (``widget=`` / ``set_widget``), as
Fomantic's popup holds any HTML. A widget is sized the way a shrink-to-fit `.ui.popup` sizes
a block: its max-content width (``preferred_width()`` if it has one, else ``sizeHint()``),
at most the max width of ``width`` (250 px; `wide` 350 px, `very wide` 550 px, `flowing`
none; the two wide ones are 250 px on a window of 767.98 px or less, as popup.css's media
query makes them), never below its min-content width, and the height it has at that width
(``height_for_width`` or Qt's ``heightForWidth``). A visible popup lays itself out again
when the widget's size hint changes (``updateGeometry()``). ``fomantic_qt.list.List(
width=None)`` answers all of these.

Behaviour: ``on='hover'`` (a tip: never takes focus, closes when the pointer leaves;
``hoverable=True`` keeps it open while the pointer is over the popup), or ``on='click'``
(interactive: a click on the target toggles it, it takes focus, Esc or a click outside
closes it; Esc is a Qt addition, Fomantic's popup has no key handling).

Placement and Wayland: by default the popup is a child widget drawn inside its target's
window, so it is placed the same way on every platform, Wayland included, but cannot extend
past that window (the position search flips it, and a popup that fits nowhere is not
shown). ``top_level=True`` makes it a window of its own (``Qt.ToolTip`` for a tip,
``Qt.Popup`` for an interactive popup), placed in screen coordinates within the screen's
available area. On Wayland a client cannot place a window at screen coordinates: those two
window types are positioned relative to their parent window by the compositor, which may
slide or flip them to keep them on screen, so the arrow can end up not pointing at the
target; prefer the default there. A close event (``close()``, the platform, or
``QApplication.quit()``) is always accepted and hides the popup at once, with no fade-out.

The text breaks lines at spaces and between CJK characters (kinsoku applied: no closing
mark starts a line, no opening one ends it), and a newline is a line break, as under CSS
``white-space: pre-line`` (popup.css itself leaves ``white-space`` alone, so Fomantic's own
popup folds a newline; its multi-line tooltip uses ``pre-line``). ``max-width: 250px`` scales
with ``configure(em_px=...)``.

Every visual value comes from ``TOKENS`` (the popup's LESS scope: site.variables
then popup.variables); the module's own JS defaults (delays, transition) are
``SETTINGS``. Not ported: the focus trigger, ``fixed`` / ``fluid`` / ``basic`` / coloured
popups, the loading state, and Fomantic's CSS-only ``data-tooltip``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import (QEvent, QPoint, QPointF, QRect, QRectF, QSizeF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import animation, guard, holds_window, let_go_after_event, while_alive
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, exposed_now, font,
                              paint_box)
from fomantic_qt._css import fmt_px, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt._css import colour as css
from fomantic_qt._textflow import (check_overflow_wrap, lu_floor, lu_round, max_content,
                                   min_content, wrap)
from fomantic_qt.config import css_px
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Popup", "TOKENS", "SETTINGS", "POSITIONS", "SIZES", "WIDTHS", "TRIGGERS", "resolve",
           "place", "layout", "next_position", "find_box", "find_position", "max_width",
           "content_widths", "content_height", "widget_layout", "arrow_metrics", "snap",
           "declared_transitions"]

POSITIONS = ("top left", "top center", "top right", "bottom left", "bottom center",
             "bottom right", "left center", "right center")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
WIDTHS = ("default", "wide", "very wide", "flowing")
TRIGGERS = ("hover", "click")

# Lengths are px at the medium size (14px); em-based variables scale with the
# popup's own font size.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "background": "#ffffff",
    "maxWidth": "250px",
    "borderColor": "#d4d4d5",
    "borderWidth": "1px",
    "boxShadow": "0px 2px 4px 0px rgba(34, 36, 38, 0.12), "
                 "0px 2px 10px 0px rgba(34, 36, 38, 0.15)",
    "color": "rgba(0, 0, 0, 0.87)",
    "verticalPadding": "11.662px",      # 0.833em
    "horizontalPadding": "14px",        # 1em
    "fontWeight": "normal",
    "borderRadius": "4px",              # 0.28571429rem
    "lineHeight": "19.999px",           # 1.4285em
    "popupDistanceAway": "10px",        # 0.71428571em
    "arrowSize": "10px",                # 0.71428571em
    "arrowOffset": "-4.3px",            # -0.30714286em
    "arrowDistanceFromEdge": "14px",    # 1em
    "arrowColor": "#bababc",
    "arrowBoxShadow": "1px 1px 0px 0px #bababc",
    "leftArrowBoxShadow": "1px -1px 0px 0px #bababc",
    "rightArrowBoxShadow": "-1px 1px 0px 0px #bababc",
    "bottomArrowBoxShadow": "-1px -1px 0px 0px #bababc",
    "headerFontWeight": "bold",
    "headerFontSize": "16px",           # 1.14285714em
    "headerDistance": "7px",            # 0.5em
    "headerLineHeight": "1.2",
    "invertedBackground": "#1b1c1d",
    "invertedColor": "#ffffff",
    "invertedBoxShadow": "none",
    "invertedArrowColor": "#1b1c1d",
    "mini": "11px", "tiny": "12px", "small": "13px", "medium": "14px", "large": "16px",
    "big": "18px", "huge": "20px", "massive": "24px",
    "wideWidth": "350px",
    "veryWideWidth": "550px",
    "largestMobileScreen": "767.98px",  # site.variables: the `wide` popups' media query
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "arrowBoxShadow", "borderWidth", "bottomArrowBoxShadow", "boxShadow",
        "leftArrowBoxShadow", "maxWidth", "rightArrowBoxShadow", "wideWidth", "veryWideWidth",
        "largestMobileScreen")

# The popup module's defaults (popup.js `$.fn.popup.settings`): `delay`, the
# `scale` transition and its `duration`, the boundary `jitter` and the
# `prefer: 'opposite'` search. The scale keyframes are transition.css's
# scaleIn (0.8 -> 1) and scaleOut (1 -> 0.9), both with opacity and `ease`.
SETTINGS: dict = {
    "delay": {"show": 50, "hide": 70},
    "duration": 200,
    "easing": "ease",
    "scale_in": 0.8,
    "scale_out": 0.9,
    "jitter": 2,
    "max_search_depth": 15,
    "arrow_pixels_from_edge": 20,
}

PAINT_OUTSET = 18  # px: the 10 px blurred shadow reaches ~17 px past the border box

# `transform-origin` per position (popup.css), as fractions of the border box.
_ORIGINS = {"top left": (0.0, 1.0), "top center": (0.5, 1.0), "top right": (1.0, 1.0),
            "bottom left": (0.0, 0.0), "bottom center": (0.5, 0.0), "bottom right": (1.0, 0.0),
            "left center": (1.0, 0.5), "right center": (0.0, 0.5)}
# The `box-shadow` of the arrow per position (token names).
_ARROW_SHADOWS = {"top": "arrowBoxShadow", "bottom": "bottomArrowBoxShadow",
                  "left": "leftArrowBoxShadow", "right": "rightArrowBoxShadow"}
_BACKUP = {"top left": "top center", "top center": "top right", "top right": "right center",
           "right center": "bottom right", "bottom right": "bottom center",
           "bottom center": "bottom left", "bottom left": "left center",
           "left center": "top left"}
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_WEIGHTS = {"bold": 700, "normal": 400}


def _shadow(value: str) -> Shadow:
    """'x y blur spread <colour>' (px lengths, hex or rgb() colour) -> Shadow."""
    *lengths, col = value.split(" ", 4) if "(" not in value else \
        (value[:value.index("rgb")].split() + [value[value.index("rgb"):]])
    x, y, blur, spread = (px(v if v.endswith("px") else v + "px") for v in lengths)
    return Shadow(x, y, blur, spread, css(col))


@dataclass
class Arrow:
    """The pointing ::before: a square rotated 45 deg about its own centre."""
    size: float
    offset: float          # the `top`/`bottom`/`left`/`right` -0.3071em of the centred arrows
    from_edge: float       # `left: 1em` / `right: 1em` of the left / right positions
    background: QColor
    shadow: Shadow | None


@dataclass
class PopupStyle:
    box: Box
    em: float                  # font size / medium
    line_height: float         # of the content (and of plain text)
    header_px: float
    header_line_height: float
    header_weight: int
    header_gap: float          # content padding-top when a header precedes it
    max_width: float
    distance: float            # margin between the popup and its target
    arrow: Arrow


def resolve(position: str = "top center", size: str = "medium",
            inverted: bool = False) -> PopupStyle:
    """popup.css's cascade for one position x size x inverted, flattened."""
    T = TOKENS
    if position not in POSITIONS:
        raise ValueError(f"unknown popup position {position!r}")
    if size not in SIZES:
        raise ValueError(f"unknown popup size {size!r}")
    font_px = px(T[size])
    em = font_px / px(T["medium"])
    vp, hp = px(T["verticalPadding"]) * em, px(T["horizontalPadding"]) * em
    bw = 0.0 if inverted else px(T["borderWidth"])
    box = Box(background=css(T["invertedBackground" if inverted else "background"]),
              color=css(T["invertedColor" if inverted else "color"]),
              padding=(vp, hp, vp, hp), border_width=(bw,) * 4,
              border_color=css(T["borderColor"]) if not inverted else QColor(0, 0, 0, 0),
              radius=px(T["borderRadius"]),  # rem-based: the same at every size
              shadows=[] if inverted else parse_shadows(T["boxShadow"]),
              font_px=font_px, font_weight=_WEIGHTS[T["fontWeight"]])
    side = position.split()[0]  # 'top' / 'bottom' / 'left' / 'right'
    shadow = None
    if not inverted:
        shadow = _shadow(T[_ARROW_SHADOWS[side]])
    arrow = Arrow(size=px(T["arrowSize"]) * em, offset=px(T["arrowOffset"]) * em,
                  from_edge=px(T["arrowDistanceFromEdge"]) * em,
                  background=css(T["invertedArrowColor" if inverted else "background"]),
                  shadow=shadow)
    return PopupStyle(box=box, em=em, line_height=px(T["lineHeight"]) * em,
                      header_px=px(T["headerFontSize"]) * em,
                      header_line_height=float(T["headerLineHeight"]) * px(T["headerFontSize"]) * em,
                      header_weight=_WEIGHTS[T["headerFontWeight"]],
                      header_gap=px(T["headerDistance"]) * em,
                      # `max-width: 250px` is a length in the 14 px design that follows the
                      # root em (the one px length of this table that does: it is a width of
                      # running text, which grows with the text), so the popup keeps the same
                      # number of characters per line at any root size.
                      max_width=css_px(float(T["maxWidth"].removesuffix("px"))),
                      distance=px(T["popupDistanceAway"]) * em,
                      arrow=arrow)


@dataclass
class Layout:
    width: float
    height: float
    header_lines: list[str]
    content_lines: list[str]


def layout(style: PopupStyle, text: str, header: str = "",
           overflow_wrap: str = "normal") -> Layout:
    """Shrink-to-fit width (max-content, at most ``max-width``) and the wrapped lines.

    Text breaks at spaces and between CJK characters (kinsoku applied), and a newline is
    a line break: the lines are those of ``white-space: pre-line`` (``_textflow.wrap``).
    A word wider than the box stays whole and is painted past it, as in a browser, unless
    ``overflow_wrap="anywhere"`` (CSS ``overflow-wrap: anywhere``) breaks it."""
    b = style.box
    t, r, bo, left = b.padding
    bw = b.border_width
    chrome_w = bw[3] + left + r + bw[1]
    c_px, c_w = b.font_px, b.font_weight
    widest = max(max_content(text, c_px, c_w, hard_breaks=True),
                 max_content(header, style.header_px, style.header_weight, hard_breaks=True))
    inner = min(widest, style.max_width - chrome_w)
    h_lines = wrap(header, inner, style.header_px, style.header_weight, hard_breaks=True,
                   overflow_wrap=overflow_wrap)
    c_lines = wrap(text, inner, c_px, c_w, hard_breaks=True, overflow_wrap=overflow_wrap)
    # Chromium stores lengths in 1/64 px units: em paddings and the product of
    # a number line-height truncate, a fixed (px) line-height rounds.
    height = bw[0] + lu_floor(t) + lu_floor(bo) + bw[2]
    height += len(h_lines) * lu_floor(style.header_line_height)
    height += len(c_lines) * lu_round(style.line_height)
    if h_lines and c_lines:
        height += lu_floor(style.header_gap)
    return Layout(inner + chrome_w, height, h_lines, c_lines)


def arrow_centre(style: PopupStyle, rect: QRectF, position: str) -> QPointF:
    """Centre of the arrow square, in the coordinates of the popup's border box ``rect``.

    popup.css positions the 0.714em square against the popup's padding box:
    `bottom: -0.307em; left: 50%; margin-left: -0.307em` for the top centre,
    and so on for each position.
    """
    bw = style.box.border_width[0]
    pb = rect.adjusted(bw, bw, -bw, -bw)
    a = style.arrow
    s, off = a.size, a.offset
    side, align = position.split()
    if side in ("top", "bottom"):
        cy = pb.bottom() - off - s / 2 if side == "top" else pb.top() + off + s / 2
        if align == "center":
            cx = pb.left() + pb.width() / 2 + off + s / 2
        elif align == "left":
            cx = pb.left() + a.from_edge + s / 2
        else:
            cx = pb.right() - a.from_edge - s / 2
    else:
        cy = pb.top() + pb.height() / 2 + off + s / 2
        cx = pb.right() - off - s / 2 if side == "left" else pb.left() + off + s / 2
    return QPointF(cx, cy)


def paint_arrow(p: QPainter, style: PopupStyle, rect: QRectF, position: str) -> None:
    a = style.arrow
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.translate(arrow_centre(style, rect, position))
    p.rotate(45.0)
    s = a.size
    if a.shadow is not None:  # box-shadow of the square, in its own (rotated) frame
        sh = a.shadow
        p.fillRect(QRectF(-s / 2 + sh.x - sh.spread, -s / 2 + sh.y - sh.spread,
                          s + 2 * sh.spread, s + 2 * sh.spread), sh.colour)
    p.fillRect(QRectF(-s / 2, -s / 2, s, s), a.background)
    p.restore()


# -- placement (popup.js `set.position`) --------------------------------------------

def place(position: str, target: QRectF, width: float, height: float, distance: float,
          offset: float = 0.0, arrow_pixels_from_edge: float | None = None) -> QRectF:
    """The popup's border box for ``position`` around ``target`` (same coordinates).

    popup.js: `top center` sets `bottom: parent.height - target.top + distanceAway`
    and `left: target.left + target.width / 2 - popup.width / 2 + offset`; the
    popup's own margin (``distance``) then keeps it that far from the target.

    ``offset`` moves the popup along its aligned axis the way popup.js's does: to the
    right for a positive value at every alignment (`left: target.left + offset`,
    `right: parent.width - target.right - offset`, which puts the popup's right edge at
    ``target.right + offset``). For a target narrower than twice
    ``arrow_pixels_from_edge`` popup.js adds ``target.width / 2 - arrowPixelsFromEdge``
    to the offset of `left` positions and subtracts it for `right` ones, so the arrow
    ends up over the target's centre.
    """
    if arrow_pixels_from_edge is None:
        arrow_pixels_from_edge = SETTINGS["arrow_pixels_from_edge"]
    if target.width() <= arrow_pixels_from_edge * 2:  # should.centerArrow
        if position in ("top left", "bottom left"):
            offset += target.width() / 2 - arrow_pixels_from_edge
        if position in ("top right", "bottom right"):
            offset -= target.width() / 2 - arrow_pixels_from_edge
    side, align = position.split()
    if side in ("top", "bottom"):
        y = target.top() - distance - height if side == "top" else target.bottom() + distance
        x = {"left": target.left() + offset,
             "center": target.left() + target.width() / 2 - width / 2 + offset,
             "right": target.right() - width + offset}[align]
    else:
        y = target.top() + target.height() / 2 - height / 2 + offset
        x = target.left() - distance - width if side == "left" else target.right() + distance
    return QRectF(x, y, width, height)


def offstage(box: QRectF, boundary: QRectF, jitter: float | None = None) -> bool:
    """popup.js `is.offstage`: any side more than ``jitter`` px past the boundary."""
    jitter = SETTINGS["jitter"] if jitter is None else jitter
    return (box.top() - boundary.top() < -jitter or box.left() - boundary.left() < -jitter
            or boundary.right() - box.right() < -jitter
            or boundary.bottom() - box.bottom() < -jitter)


def next_position(position: str, tried: set[str]) -> str:
    """popup.js `get.nextPosition` for ``prefer: 'opposite'``."""
    tried.add(position)
    side, align = position.split()
    nxt = f"{_OPPOSITE[side]} {align}"
    if nxt in tried:
        nxt = _BACKUP[position]
    return nxt


def snap(v: float) -> int:
    """Chromium's pixel snapping of a layout coordinate: round half up."""
    return math.floor(v + 0.5)


def find_box(target: QRectF, boundary: QRectF, position: str,
             measure: Callable[[str], tuple[PopupStyle, float, float]]
             ) -> tuple[str, QRectF] | None:
    """popup.js `set.position` for a popup whose ``(style, width, height)`` at a position
    is ``measure(position)``: the requested position if the popup fits inside
    ``boundary``, else the module's search (opposite side first, then the backup
    chain); None when no position fits (the popup is then not shown)."""
    tried: set[str] = set()
    for _ in range(SETTINGS["max_search_depth"] + 1):
        style, width, height = measure(position)
        box = place(position, target, width, height, style.distance)
        if not offstage(box, boundary):
            return position, box
        position = next_position(position, tried)
    return None


def find_position(target: QRectF, boundary: QRectF, position: str, size: str, inverted: bool,
                  text: str, header: str = "") -> tuple[str, QRectF] | None:
    """``find_box`` for a text popup (``layout``) at the default width."""
    def measure(pos: str) -> tuple[PopupStyle, float, float]:
        style = resolve(pos, size, inverted)
        lay = layout(style, text, header)
        return style, lay.width, lay.height
    return find_box(target, boundary, position, measure)


# -- content mode: any QWidget inside the chrome ----------------------------------------

def max_width(width: str = "default", viewport_w: float | None = None) -> float:
    """The popup's `max-width` for a width variation (``WIDTHS``): 250 px, `wide` 350 px,
    `very wide` 550 px, `flowing` none (``math.inf``). popup.css caps `wide` and `very wide`
    at 250 px on a viewport no wider than ``largestMobileScreen`` (767.98 px);
    ``viewport_w`` is that viewport's width (None: not capped)."""
    if width not in WIDTHS:
        raise ValueError(f"unknown popup width {width!r}")
    if width == "flowing":
        return math.inf
    name = {"default": "maxWidth", "wide": "wideWidth", "very wide": "veryWideWidth"}[width]
    mobile = float(TOKENS["largestMobileScreen"].removesuffix("px"))
    if viewport_w is not None and viewport_w <= mobile:
        name = "maxWidth"
    return css_px(float(TOKENS[name].removesuffix("px")))


def content_widths(widget: QWidget) -> tuple[float, float]:
    """(min-content, max-content) width of a content widget, in px.

    A widget may answer in fractional px with ``minimum_width()`` and ``preferred_width()``
    (``fomantic_qt.list.List`` does); any other QWidget answers with its
    ``minimumSizeHint()`` and ``sizeHint()``."""
    if hasattr(widget, "preferred_width"):
        preferred = float(widget.preferred_width())
    else:
        preferred = float(max(widget.sizeHint().width(), 0))
    if hasattr(widget, "minimum_width"):
        minimum = float(widget.minimum_width())
    else:
        hint = widget.minimumSizeHint()
        minimum = float(hint.width()) if hint.isValid() else 0.0
    return minimum, preferred


def content_height(widget: QWidget, width: float) -> float:
    """A content widget's height at ``width``: ``height_for_width(width)`` if it has one,
    else Qt's ``heightForWidth`` when ``hasHeightForWidth()``, else its ``sizeHint()``."""
    if hasattr(widget, "height_for_width"):
        return float(widget.height_for_width(width))
    if widget.hasHeightForWidth():
        return float(widget.heightForWidth(math.ceil(width - 1e-6)))
    return float(max(widget.sizeHint().height(), 0))


@dataclass
class WidgetLayout:
    width: float
    height: float
    header_lines: list[str]
    content: QRectF          # the widget's box, in the popup's border-box coordinates


def widget_layout(style: PopupStyle, widget: QWidget, header: str = "",
                  overflow_wrap: str = "normal") -> WidgetLayout:
    """A popup holding ``widget`` (and an optional ``header`` above it, as `.header` +
    `.content`): shrink-to-fit like `.ui.popup` -- the widget's max-content width, at most
    ``style.max_width`` less the chrome, never less than its min-content width
    (`min-width: min-content`) -- and the height the widget has at that width.
    ``overflow_wrap`` is the header's (see ``layout``)."""
    b = style.box
    t, r, bo, left = b.padding
    bw = b.border_width
    chrome_w = bw[3] + left + r + bw[1]
    w_min, w_pref = content_widths(widget)
    h_min = min_content(header, style.header_px, style.header_weight, hard_breaks=True,
                        overflow_wrap=overflow_wrap)
    h_max = max_content(header, style.header_px, style.header_weight, hard_breaks=True)
    inner = min(max(w_pref, h_max), style.max_width - chrome_w)
    inner = max(inner, w_min, h_min)
    h_lines = wrap(header, inner, style.header_px, style.header_weight, hard_breaks=True,
                   overflow_wrap=overflow_wrap)
    y = bw[0] + lu_floor(t)
    if h_lines:
        y += len(h_lines) * lu_floor(style.header_line_height) + lu_floor(style.header_gap)
    h = content_height(widget, inner)
    height = y + h + lu_floor(bo) + bw[2]
    return WidgetLayout(inner + chrome_w, height, h_lines, QRectF(bw[3] + left, y, inner, h))


def arrow_metrics(style: PopupStyle, rect: QRectF, position: str) -> dict[str, str]:
    """The arrow's computed layout (what getComputedStyle reports for the popup's
    ::before): used `top` / `right` / `bottom` / `left` against the popup's padding
    box, the centring margins, and its width and height."""
    bw = style.box.border_width[0]
    pb = rect.adjusted(bw, bw, -bw, -bw)
    c, s, off = arrow_centre(style, rect, position), style.arrow.size, style.arrow.offset
    side, align = position.split()
    ml = off if side in ("top", "bottom") and align == "center" else 0.0
    mt = off if side in ("left", "right") else 0.0
    left, top = c.x() - s / 2 - pb.left(), c.y() - s / 2 - pb.top()
    return {"top": fmt_px(top - mt), "left": fmt_px(left - ml),
            "right": fmt_px(pb.width() - (left + s)), "bottom": fmt_px(pb.height() - (top + s)),
            "marginLeft": fmt_px(ml), "marginTop": fmt_px(mt),
            "width": fmt_px(s), "height": fmt_px(s)}


class Popup(BoxWidget):
    """`.ui.popup` anchored to ``target``: the chrome (box, arrow, shadow, the scale
    transition, placement with the position search, the trigger and its delays) around
    its content, which is text (``text`` / ``header``) or any QWidget (``widget`` /
    ``set_widget``).

    ``on='hover'`` (default): a tip, shown 50 ms after the pointer enters the target and
    hidden 70 ms after it leaves; it never takes focus. ``hoverable=True`` keeps it open
    while the pointer is over the popup (popup.js binds the popup's mouseenter /
    mouseleave to the same delayed start / end as the target's).
    ``on='click'``: an interactive popup. A click on the target toggles it (no delay); it
    takes focus when shown, and Esc (focus back to the target) or a click outside it
    closes it.
    ``width``: one of ``WIDTHS`` (Fomantic's `wide`, `very wide`, `flowing`).
    ``top_level``: a window of its own instead of a child of the target's window (see the
    module docstring for placement on Wayland).
    ``accessible_text``: the popup's accessible description (a text popup describes
    itself; a widget popup should be given one).
    ``overflow_wrap``: ``"normal"`` (default, as a browser without ``overflow-wrap``) keeps
    a word wider than the popup whole, painted past its content box; ``"anywhere"``
    (CSS ``overflow-wrap: anywhere``) breaks it so that no line is wider than the box,
    after a slash, backslash, hyphen, underscore or dot where it can and otherwise between
    characters. It applies to the text and the header.
    ``hover=False`` binds no trigger at all: the app calls ``show_popup`` /
    ``hide_popup``.
    """

    phaseChanged = Signal(str)

    def __init__(self, target: QWidget, text: str = "", header: str = "",
                 position: str = "top center", size: str = "medium", inverted: bool = False,
                 parent: QWidget | None = None, hover: bool = True, *,
                 widget: QWidget | None = None, width: str = "default", on: str = "hover",
                 hoverable: bool = False, top_level: bool = False,
                 accessible_text: str | None = None, overflow_wrap: str = "normal"):
        if on not in TRIGGERS:
            raise ValueError(f"unknown popup trigger {on!r}; one of {TRIGGERS}")
        check_overflow_wrap(overflow_wrap)
        max_width(width)  # validate early
        interactive = on == "click"
        flags = Qt.WindowType.Widget
        if top_level:
            # Window types a platform positions next to their parent: Popup takes focus
            # (and the pointer grab); ToolTip never activates.
            flags = (Qt.WindowType.Popup if interactive else Qt.WindowType.ToolTip) \
                | Qt.WindowType.FramelessWindowHint
            if not interactive and not hoverable:
                flags |= Qt.WindowType.WindowTransparentForInput
        super().__init__(parent if parent is not None else target.window(), flags)
        resolve(position, size, inverted)  # validate early
        self._target, self._text, self._header = target, text, header
        self._requested, self._position = position, position
        self._size, self._inverted = size, inverted
        self._width_name, self._on, self._hoverable = width, on, hoverable
        self._top_level, self._accessible_text = top_level, accessible_text
        self._overflow_wrap = overflow_wrap
        self._content: QWidget | None = None
        self._pointer_inside = False
        self._watching_clicks = False
        self._in_press = self._in_close = False
        self._phase = "hidden"
        self._scale, self._opacity = 1.0, 1.0
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        if top_level:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if interactive
                            else Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not interactive)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,
                          not (interactive or hoverable))
        self.setMouseTracking(hoverable and not interactive)
        self.hide()
        self._anim = animation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        timing("popup.scale", SETTINGS["duration"], SETTINGS["easing"]).apply(self._anim)
        self._anim.valueChanged.connect(guard(self, self._step, sender=self._anim))
        self._anim.finished.connect(guard(self, self._finished, sender=self._anim))
        self._show_timer, self._hide_timer = QTimer(self), QTimer(self)
        for timer, fn in ((self._show_timer, self.show_popup), (self._hide_timer, self.hide_popup)):
            timer.setSingleShot(True)
            timer.timeout.connect(guard(self, fn))
        self._hover = hover
        if hover:
            target.installEventFilter(self)
        if widget is not None:
            self.set_widget(widget)
        self._update_accessible()

    # -- content ------------------------------------------------------------------
    def widget(self) -> QWidget | None:
        """The content widget, or None for a text popup."""
        return self._content

    def set_widget(self, widget: QWidget | None) -> None:
        """Make ``widget`` the popup's content (None: back to the text). The popup becomes
        its parent; a previous content widget is hidden and handed back (no parent)."""
        old = self._content
        if old is not None:
            old.removeEventFilter(self)
            old.hide()
            old.setParent(None)
            let_go_after_event(old)
        self._content = widget
        if widget is not None:
            widget.setParent(self)
            widget.installEventFilter(self)   # its LayoutRequest: a size hint changed
            widget.setVisible(self._phase == "shown")
        self._update_accessible()
        self.relayout_popup()

    def _update_accessible(self) -> None:
        text_mode = self._content is None
        name = self._header or (self._text if text_mode else "")
        desc = self._accessible_text
        if desc is None:
            desc = self._text if text_mode and self._header else ""
        self.setAccessibleName(name)
        self.setAccessibleDescription(desc)

    def relayout_popup(self) -> None:
        """Measure the content again and re-place a visible popup (its size hint changed)."""
        if self._phase == "hidden":
            return
        found = self.find_place()
        if found is not None:
            self._position, box = found
            self._set_geometry(box)
        self.update()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:   # a child's updateGeometry()
            self.relayout_popup()
        return super().event(event)

    # -- state --------------------------------------------------------------------
    def phase(self) -> str:
        """'hidden', 'in' (animating in), 'shown' or 'out' (animating out)."""
        return self._phase

    def state(self) -> str:
        return "visible" if self._phase in ("in", "shown") else "hidden"

    def position(self) -> str:
        """The position in use (after any flip), else the one requested."""
        return self._position

    def _style_at(self, position: str) -> PopupStyle:
        style = resolve(position, self._size, self._inverted)
        if self._width_name != "default":
            style.max_width = max_width(self._width_name, self._viewport_width())
        return style

    def style_now(self) -> PopupStyle:
        return self._style_at(self._position)

    def _layout_of(self, style: PopupStyle) -> Layout | WidgetLayout:
        if self._content is None:
            return layout(style, self._text, self._header, self._overflow_wrap)
        return widget_layout(style, self._content, self._header, self._overflow_wrap)

    def layout(self) -> Layout | WidgetLayout:
        """The text layout, or the ``WidgetLayout`` of a widget popup."""
        return self._layout_of(self.style_now())

    def _viewport_width(self) -> float:
        """What popup.css's media query measures: the window, or the screen of a top-level
        popup."""
        if self._top_level:
            return float(self._target.screen().geometry().width())
        return float(self.window().width())

    def animations(self) -> list[QVariantAnimation]:
        return [self._anim]

    def frame_values(self) -> dict[str, str]:
        """Interpolated opacity and transform, as the browser's computed values."""
        return {"opacity": f"{self._opacity:.6g}",
                "transform": f"matrix({self._scale:.6g}, 0, 0, {self._scale:.6g}, 0, 0)"}

    # -- show / hide ----------------------------------------------------------------
    @while_alive
    def eventFilter(self, obj, event) -> bool:
        kind = event.type()
        if obj is self._target and self._hover:
            if self._on == "hover":
                if kind == QEvent.Type.Enter:
                    self._start()
                elif kind == QEvent.Type.Leave:
                    self._end()
            elif (kind == QEvent.Type.MouseButtonRelease
                  and event.button() == Qt.MouseButton.LeftButton
                  and self._target.rect().contains(event.position().toPoint())):
                let_go_after_event(self._target)
                self.toggle()   # popup.js binds `click` on the target to `toggle`
        if obj is self._content and kind == QEvent.Type.LayoutRequest:
            self.relayout_popup()
        if self._watching_clicks and kind == QEvent.Type.MouseButtonPress:
            # popup.js `clickaway` -> `hideGracefully`: a click outside the popup hides it
            # (the target's own click toggles it).
            where = event.globalPosition().toPoint()
            if not self._box_contains(where) and not self._target_contains(where):
                let_go_after_event(self._target)
                self.hide_popup()
        return False

    def _start(self) -> None:  # popup.js event.start
        self._hide_timer.stop()
        self._show_timer.start(round(SETTINGS["delay"]["show"]))

    def _end(self) -> None:  # popup.js event.end
        self._show_timer.stop()
        self._hide_timer.start(round(SETTINGS["delay"]["hide"]))

    def toggle(self) -> None:
        """popup('toggle'): show a hidden popup, hide a visible one."""
        if self._phase == "hidden":
            self.show_popup()
        else:
            self.hide_popup()

    # -- the pointer over a hoverable popup, focus and keys of an interactive one --------
    def enterEvent(self, event) -> None:  # noqa: N802
        if self._hoverable and self._on == "hover":
            self._pointer_inside = True
            self._start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hoverable and self._on == "hover":
            self._pointer_inside = False
            self._end()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        # The widget's rect has room for the shadow round the box: only the box (or the
        # target under that margin) counts as the popup's mouseenter.
        if self._hoverable and self._on == "hover":
            where = event.globalPosition().toPoint()
            inside = self._box_contains(where) or self._target_contains(where)
            if inside != self._pointer_inside:
                self._pointer_inside = inside
                self._start() if inside else self._end()
        super().mouseMoveEvent(event)

    @holds_window
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._on == "click" and not self.box_rect().contains(event.position()):
            self.hide_popup()   # the shadow margin (over the target too): outside the box
        # Outside the widget too, QWidget closes a `Qt.Popup` window here. The phase stays "out"
        # then, so that the release of a click on the target does not toggle the popup open.
        self._in_press = True
        try:
            super().mousePressEvent(event)
        finally:
            self._in_press = False

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._on == "click" and event.key() == Qt.Key.Key_Escape \
                and self._phase in ("in", "shown"):
            self.hide_popup()
            self._target.setFocus(Qt.FocusReason.PopupFocusReason)
            event.accept()
            return
        super().keyPressEvent(event)

    @holds_window
    def closeEvent(self, event) -> None:  # noqa: N802
        # Always accepted, with no fade-out: QApplication.quit() gives up at the first window
        # that refuses (#68). The event does not tell a close of quit() from one of
        # closeAllWindows() or close(), and a platform that closes the window (``spontaneous()``)
        # can be ending the program too. Only the popup's own triggers fade (``hide_popup``).
        super().closeEvent(event)
        if self._in_press and self._phase == "out":     # a click outside: see mousePressEvent
            return
        if self._phase == "hidden":
            self._stop_timers()
            return
        self._watch_clicks(False)
        self._anim.stop()
        self._phase = "hidden"
        self._scale = self._opacity = 1.0
        if self._content is not None:
            self._content.hide()    # until the next fade-in is over
        self.hide()
        self._stop_timers()         # after hide(): the Leave it can cause starts one
        self._pointer_inside = False
        self._in_close = True       # Qt hides the window after this: a listener cannot show it
        try:
            self.phaseChanged.emit("hidden")
        finally:
            self._in_close = False

    def _stop_timers(self) -> None:
        self._show_timer.stop()
        self._hide_timer.stop()

    def _box_contains(self, global_pos: QPoint) -> bool:
        if self._phase == "hidden":
            return False
        return self.box_rect().contains(QPointF(self.mapFromGlobal(global_pos)))

    def _target_contains(self, global_pos: QPoint) -> bool:
        return self._target.rect().contains(self._target.mapFromGlobal(global_pos))

    def _watch_clicks(self, on: bool) -> None:
        if on == self._watching_clicks:
            return
        app = QApplication.instance()
        if on:
            app.installEventFilter(self)
        else:
            app.removeEventFilter(self)
        self._watching_clicks = on

    # -- placement ----------------------------------------------------------------------
    # The interface for a subclass that places the popup itself (#72): target, target_rect,
    # boundary, measure and find_place. boundary and find_place are there to be overridden. Their
    # defaults go through the private names of 0.17.0, because applications override those.
    def target(self) -> QWidget:
        """The widget the popup belongs to."""
        return self._target

    def boundary(self) -> QRectF:
        """The area the popup must stay in, in the coordinates of ``target_rect()``: the
        target's window, or the available area of its screen for a top-level popup. A
        subclass can override it; it must not raise."""
        return self._boundary()

    def measure(self, position: str) -> tuple[PopupStyle, float, float]:
        """The style, the width and the height of the border box at ``position``, whether or
        not the popup is shown there. Changes nothing."""
        style = self._style_at(position)
        lay = self._layout_of(style)
        return style, lay.width, lay.height

    def find_place(self) -> tuple[str, QRectF] | None:
        """The position and the border box (in the coordinates of ``target_rect()``) for the
        next placement: at each show, and when a visible popup is laid out again. None: there is
        no room, so the popup is not shown, or stays where it is. A subclass can override
        it; it must not raise, Qt can be the caller."""
        return self._find_position()

    def target_rect(self) -> QRectF:
        """The target's border box in this widget's parent's coordinates (in screen
        coordinates for a top-level popup)."""
        r = self._target.rect()
        if self._top_level:
            return QRectF(QPointF(self._target.mapToGlobal(r.topLeft())), QSizeF(r.size()))
        parent = self.parentWidget()
        return QRectF(self._target.mapTo(parent, r.topLeft()), r.size())

    def _boundary(self) -> QRectF:
        """The window, in the parent's coordinates (popup.js `boundary: window`); the
        screen's available area for a top-level popup."""
        if self._top_level:
            return QRectF(self._target.screen().availableGeometry())
        parent, win = self.parentWidget(), self.window()
        origin = parent.mapTo(win, parent.rect().topLeft())  # the parent's corner in the window
        return QRectF(-origin.x(), -origin.y(), win.width(), win.height())

    def _find_position(self) -> tuple[str, QRectF] | None:
        if (self._content is None and self._width_name == "default"
                and self._overflow_wrap == "normal"):
            return find_position(self.target_rect(), self.boundary(), self._requested,
                                 self._size, self._inverted, self._text, self._header)
        return find_box(self.target_rect(), self.boundary(), self._requested, self.measure)

    def show_popup(self) -> bool:
        """popup('show'): place, then animate in. False when nothing fits, and during a
        close event."""
        if self._phase != "hidden":  # popup.js `is.hidden()` gate
            return self._phase in ("in", "shown")
        if self._in_close:
            return False
        found = self.find_place()
        if found is None:
            return False
        self._position, box = found
        self._set_geometry(box)
        self.raise_()
        self.show()
        self._begin("in")
        if self._on == "click":
            self._watch_clicks(True)
            self.activateWindow() if self._top_level else None
            self.setFocus(Qt.FocusReason.PopupFocusReason)
        return True

    def hide_popup(self) -> None:
        """popup('hide'): animate out (an animation in flight completes first)."""
        if self._phase == "in":
            self._anim.stop()
            self._set_progress(1.0)
            self._phase = "shown"
        if self._phase == "shown":
            self._watch_clicks(False)
            self._begin("out")

    def _set_geometry(self, box: QRectF) -> None:
        # Chromium snaps a box's edges to whole pixels (halves up): each edge
        # is rounded, so the width can differ from the layout's.
        left, top = snap(box.left()), snap(box.top())
        right, bottom = snap(box.right()), snap(box.bottom())
        o = PAINT_OUTSET
        self.setGeometry(left - o, top - o, right - left + 2 * o, bottom - top + 2 * o)
        self._place_content()

    def _place_content(self) -> None:
        """The content widget on whole pixels at its box (a fractional top rounded to the
        nearest pixel), as wide as its fractional width rounded up so that it wraps no
        sooner than the browser does."""
        if self._content is None:
            return
        c = self.layout().content
        r = self.box_rect()
        self._content.setGeometry(QRect(snap(r.x() + c.x()), snap(r.y() + c.y()),
                                        math.ceil(c.width() - 1e-6),
                                        math.ceil(c.height() - 1e-6)))

    def _begin(self, phase: str) -> None:
        self._phase = phase
        if self._content is not None:
            self._content.hide()   # painted into the scaled, faded layer meanwhile
        self._set_progress(0.0)
        self._anim.stop()
        self._anim.setCurrentTime(0)
        self._anim.start()
        self.phaseChanged.emit(phase)

    def _set_progress(self, p: float) -> None:
        if self._phase == "in":
            self._scale = SETTINGS["scale_in"] + (1.0 - SETTINGS["scale_in"]) * p
            self._opacity = p
        elif self._phase == "out":
            self._scale = 1.0 + (SETTINGS["scale_out"] - 1.0) * p
            self._opacity = 1.0 - p
        else:
            self._scale = self._opacity = 1.0
        self.update()

    def _step(self, value) -> None:
        self._set_progress(float(value))

    def _finished(self) -> None:
        if self._phase == "in":
            self._phase = "shown"
            self._scale = self._opacity = 1.0
            if self._content is not None:
                self._content.show()
        elif self._phase == "out":
            self._phase = "hidden"
            self.hide()
        self.update()
        self.phaseChanged.emit(self._phase)

    # -- painting ---------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        if self._phase == "hidden":
            return
        p = open_painter(self)
        if self._scale == 1.0 and self._opacity == 1.0:
            self._paint_popup(p)
            p.end()
            return
        # In flight the popup is one layer, as the browser composites it: its
        # box, text and arrow are drawn at full strength first, and the layer
        # is then scaled about the transform origin and blended with the
        # opacity (per-shape opacity would show the arrow through the box).
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        self._paint_popup(lp)
        if self._content is not None:   # hidden while animating: drawn here instead
            self._content.render(lp, self._content.pos(), QRegion(),
                                 QWidget.RenderFlag.DrawChildren)
        lp.end()
        rect = self.box_rect()
        ox, oy = _ORIGINS[self._position]
        origin = QPointF(rect.x() + rect.width() * ox, rect.y() + rect.height() * oy)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setOpacity(self._opacity)
        p.translate(origin)
        p.scale(self._scale, self._scale)
        p.translate(-origin)
        p.drawImage(0, 0, layer)
        p.end()

    def _paint_popup(self, p: QPainter) -> None:
        s = self.style_now()
        lay = self.layout()
        b = s.box
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        paint_box(p, rect, b)
        t, _, _, left = b.padding
        bw = b.border_width
        x = rect.x() + bw[3] + left
        y = rect.y() + bw[0] + t
        p.setPen(b.color)
        # (in flight it is drawn on a layer that is scaled: all of it then)
        exposed = exposed_now() if self._scale == 1.0 and self._opacity == 1.0 else None

        def shows(top: float, height: float, em: float) -> bool:
            return exposed is None or exposed.meets(QRectF(0.0, top, self.width(), height), em)
        if lay.header_lines:
            p.setFont(font(s.header_px, s.header_weight))
            for line in lay.header_lines:
                if shows(y, s.header_line_height, s.header_px):
                    draw_text(p, QPointF(x, baseline(y, s.header_line_height, s.header_px,
                                                     s.header_weight)), line)
                y += s.header_line_height
            y += s.header_gap
        if self._content is not None:   # the widget paints itself (or into the layer)
            paint_arrow(p, s, rect, self._position)
            return
        p.setFont(font(b.font_px, b.font_weight))
        for line in lay.content_lines:
            if shows(y, s.line_height, b.font_px):
                draw_text(p, QPointF(x, baseline(y, s.line_height, b.font_px, b.font_weight)), line)
            y += s.line_height
        paint_arrow(p, s, rect, self._position)


def declared_transitions(widget: Popup) -> list[dict]:
    """Popup.css declares no CSS transition (the in / out motion is the transition
    module's keyframe animation), so the declared-timing list is empty."""
    return []


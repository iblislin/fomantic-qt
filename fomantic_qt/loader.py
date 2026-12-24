# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.active.loader`: a ring (``::before``) with a quarter arc
(``::after``) that rotates once every 0.6 s, optionally with a text line
under it, in nine sizes, inline or centred in its parent, and inside a
(black or inverted) dimmer.

The look follows loader.css: both shapes are ``width x height`` squares with a
``0.2em`` border (Chromium paints a border of ``0.2em`` at the nearest whole
pixel below: 2.8 px is 2 px, 4.8 px is 4 px) and a radius larger than half
their size, so they are circles; the ring's border is ``@loaderFillColor`` all
round, the arc's is the loader's text colour on its top side only, which is a
90 degree sector centred on the top (a border side owns the region between the
diagonals of the box). ``@keyframes loader`` rotates the arc 360 degrees
linearly in ``@loaderSpeed``, forever; a ``loader`` has no CSS transition.

``text`` may have several lines: a newline (``"\\n"``) starts a new line, and each line is centred under
the ring. ``set_text()`` changes it in place and does not restart the rotation.

``Loader(parent, text, size, inline, context)``: a non-inline loader centres
itself in its parent (``top: 50%; left: 50%; transform: translate(-50%, -50%)``)
and follows its resizing; an inline one is placed by its owner. ``context`` is
``"dimmer"`` or ``"inverted-dimmer"`` for the loader.css coupling
(``.ui.dimmer > .ui.loader`` and ``.ui.inverted.dimmer > .ui.loader``: the text
colour and the ring's colour).

Not ported: the `fast` / `slow` speeds, `indeterminate`, `elastic`, `double`,
`centered inline`, the colours and `inverted` colours, and the `loading` state
of other elements (buttons, segments, inputs).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import while_alive
from fomantic_qt._box import baseline, draw_text, font, text_width
from fomantic_qt._css import colour, ms, px
from fomantic_qt._timing import timing
from fomantic_qt._endless import Endless
from fomantic_qt._snap import snap_edge
from fomantic_qt._textflow import lu_round

__all__ = ["Loader", "TOKENS", "SIZES", "CONTEXTS", "layout", "origin", "ring_box",
           "border_width", "rotation"]

SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")
CONTEXTS = (None, "dimmer", "inverted-dimmer")

# loader.variables (site.variables first), resolved: every length in px at the
# page's 14 px (rem and em alike).
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "lineHeight": "19.999px",             # site @lineHeight 1.4285em, inherited by the text
    "textColor": "rgba(0, 0, 0, 0.87)",   # the colour a loader inherits
    "loaderSpeed": "600ms",
    "loaderLineWidth": "2.8px",           # 0.2em
    "loaderFillColor": "rgba(0, 0, 0, 0.1)",
    "invertedLoaderFillColor": "rgba(255, 255, 255, 0.15)",
    "loaderTextColor": "rgba(0, 0, 0, 0.87)",
    "invertedLoaderTextColor": "rgba(255, 255, 255, 0.9)",
    "circularRadius": "7000px",           # 500rem
    "textDistance": "11px",               # @relativeMini
    "mini": "14px",
    "tiny": "16px",
    "small": "24px",
    "medium": "32px",
    "large": "48px",
    "big": "52px",
    "huge": "58px",
    "massive": "64px",
    "miniFontSize": "11px",
    "tinyFontSize": "12px",
    "smallFontSize": "13px",
    "mediumFontSize": "14px",
    "largeFontSize": "16px",
    "bigFontSize": "18px",
    "hugeFontSize": "20px",
    "massiveFontSize": "24px",
}

ARC_SPAN_DEGREES = 90.0      # the top border's sector: from the top-left to the top-right diagonal


def border_width(size: str) -> float:
    """Chromium floors a computed border width to a whole number of device pixels."""
    T = TOKENS
    em = px(T[f"{size}FontSize"])
    return float(max(math.floor(px(T["loaderLineWidth"]) / px(T["emSize"]) * em + 1e-9), 1))


def rotation(t: float) -> float:
    """The arc's rotation in degrees at ``t`` (0..1) of one turn: `linear`."""
    return 360.0 * t


def colours(context: str | None) -> tuple[QColor, QColor]:
    """(text colour = the arc's colour, the ring's colour)."""
    T = TOKENS
    if context == "dimmer":
        return colour(T["invertedLoaderTextColor"]), colour(T["invertedLoaderFillColor"])
    if context == "inverted-dimmer":
        return colour(T["loaderTextColor"]), colour(T["loaderFillColor"])
    return colour(T["textColor"]), colour(T["loaderFillColor"])


@dataclass
class Layout:
    width: float          # the loader's border box
    height: float
    ring: float           # the ring's / arc's square (the loader's size)
    ring_left: float      # offsets of the ring inside the loader box (`left: 50%`, negative margin)
    text_top: float       # where the text line box starts (padding-top), or 0 with no text
    text_width: float     # the widest line
    line: float           # the text's line box
    lines: int = 0        # the number of lines of text


def layout(size: str = "medium", text: str = "", line_height: float | None = None) -> Layout:
    """The loader's box. A text loader is ``width: auto`` with ``min-width: size`` and
    ``padding-top: size + @textDistance``, the lines of the text below the ring (a newline starts
    a line; the box is as wide as the widest one)."""
    T = TOKENS
    s = px(T[size])
    if not text:
        return Layout(s, s, s, 0.0, 0.0, 0.0, 0.0)
    fpx = px(T[f"{size}FontSize"])
    lines = text.split("\n")
    tw = max(text_width(part, fpx, 400) for part in lines)
    w = max(s, tw)
    line = lu_round(px(T["lineHeight"]) if line_height is None else line_height)
    top = s + px(T["textDistance"])
    return Layout(w, top + len(lines) * line, s, (w - s) / 2, top, tw, line, len(lines))


def snap(v: float) -> int:
    return snap_edge(v)


def ring_box(lay: Layout, x: float, y: float, inline: bool) -> QRectF:
    """The ring's square for a loader whose border box is at (x, y).

    An inline loader is an untransformed box: Chromium paints it between whole pixels.
    A positioned one has `transform: translate(-50%, -50%)`, which Chromium paints at the
    exact (possibly half-pixel) position, anti-aliased, so it is not snapped.
    """
    left, top = x + lay.ring_left, y
    if not inline:
        # Inside the transformed loader the ring's local offset (`left: 50%` less half its
        # size: a half pixel for a text loader of odd width) is snapped to whole pixels.
        return QRectF(x + snap(lay.ring_left), top, lay.ring, lay.ring)
    l, t = snap(left), snap(top)
    return QRectF(l, t, snap(left + lay.ring) - l, snap(top + lay.ring) - t)


def origin(lay: Layout, parent_w: float, parent_h: float, inline: bool,
           placed: tuple[float, float] = (0.0, 0.0)):
    """(laid-out position, painted position) of a loader's border box in its parent.

    `top: 50%; left: 50%` puts the layout position at the parent's centre, which Chromium
    snaps to whole pixels before `transform: translate(-50%, -50%)` moves it by half the box
    (a fraction of a pixel for an odd size): the painted box sits at the snapped centre minus
    half the box, while ``getBoundingClientRect`` reports the unsnapped one. An inline loader
    is where its owner put it.
    """
    if inline:
        return placed, placed
    ax, ay = parent_w * 0.5, parent_h * 0.5
    return ((ax - lay.width / 2, ay - lay.height / 2),
            (snap(ax) - lay.width / 2, snap(ay) - lay.height / 2))


class Loader(QWidget):
    """`.ui.active.loader`; ``text`` makes it a `text loader`."""

    def __init__(self, parent: QWidget, text: str = "", size: str = "medium",
                 inline: bool = False, context: str | None = None,
                 line_height: float | None = None, active: bool = True):
        super().__init__(parent)
        if size not in SIZES:
            raise ValueError(f"unknown loader size {size!r}")
        if context not in CONTEXTS:
            raise ValueError(f"unknown loader context {context!r}")
        self._text, self.size_name, self.inline, self.context = text, size, inline, context
        self._line_height = line_height
        self._layout = layout(size, text, line_height)
        self._pos = (0.0, 0.0)               # the box's laid-out position in the parent, float
        self._paint = (0.0, 0.0)             # where it is painted (see ``origin``)
        self._turn = Endless(self, timing("loader.turn", ms(TOKENS["loaderSpeed"]), "linear"),
                             self.update)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._active = active
        if parent is not None:
            parent.installEventFilter(self)
        self.reposition()
        self.set_active(active)

    # -- state ---------------------------------------------------------------------
    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        """Change the text in place (a newline starts a new line; ``""`` removes the text). The
        rotation goes on. A loader that centres itself stays centred, so its ring moves when the
        number of lines changes. The same text is a no-op."""
        if text == self._text:
            return
        self._text = text
        self._layout = layout(self.size_name, text, self._line_height)
        self.reposition()
        self.updateGeometry()
        self.update()

    def state(self) -> str:
        return "default"

    def is_active(self) -> bool:
        return self._active

    def set_active(self, on: bool) -> None:
        """`.active` (shown, rotating) or not (`display: none`)."""
        self._active = on
        self.setVisible(on)
        if on:
            if self._turn.state() == QVariantAnimation.State.Stopped:
                self._turn.start()
        else:
            self._turn.stop()

    def showEvent(self, event) -> None:  # noqa: N802
        self._turn.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._turn.off_screen(True)
        super().hideEvent(event)

    def animations(self) -> list[QVariantAnimation]:
        return [self._turn]

    def turn(self) -> float:
        """The fraction of the current turn (0..1)."""
        v = self._turn.currentValue()
        return float(v) if v is not None else 0.0

    def rotation(self) -> float:
        return rotation(self.turn())

    def colours(self) -> tuple[QColor, QColor]:
        return colours(self.context)

    def layout(self) -> Layout:
        return self._layout

    # -- geometry --------------------------------------------------------------------
    def box(self) -> QRectF:
        """The loader's border box in the parent's coordinates (float, as laid out)."""
        x, y = self._pos
        return QRectF(x, y, self._layout.width, self._layout.height)

    def place(self, x: float, y: float) -> None:
        """Put an inline loader at (x, y) of its parent."""
        self._pos = self._paint = (x, y)
        self._apply()

    def reposition(self) -> None:
        """A non-inline loader: `top: 50%; left: 50%; transform: translate(-50%, -50%)`."""
        if self.inline or self.parentWidget() is None:
            self._apply()
            return
        p = self.parentWidget()
        self._pos, self._paint = origin(self._layout, p.width(), p.height(), False)
        self._apply()

    def _apply(self) -> None:
        x, y = self._paint
        lay = self._layout
        # Whole-pixel geometry holding the (fractional) box; painting works from `box()`.
        left, top = math.floor(x), math.floor(y)
        right, bottom = math.ceil(x + lay.width), math.ceil(y + lay.height)
        self.setGeometry(left, top, right - left, bottom - top)
        self.update()

    def ring_rect(self) -> QRectF:
        """The ring's square in the parent's coordinates (see ``ring_box``)."""
        return ring_box(self._layout, self._paint[0], self._paint[1], self.inline)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(math.ceil(self._layout.width), math.ceil(self._layout.height))

    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.reposition()
        return False

    # -- painting --------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        lay = self._layout
        arc_colour, ring_colour = self.colours()
        bw = border_width(self.size_name)
        origin_pt = self.geometry().topLeft()
        ring = self.ring_rect().translated(-origin_pt.x(), -origin_pt.y())
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        outer = QPainterPath()
        outer.addEllipse(ring)
        inner = QPainterPath()
        inner.addEllipse(ring.adjusted(bw, bw, -bw, -bw))
        shape = outer.subtracted(inner)
        p.fillPath(shape, ring_colour)
        # The arc: the top border's sector (between the box's diagonals), turned about the centre.
        c = ring.center()
        reach = ring.width()
        half = math.radians(ARC_SPAN_DEGREES / 2)
        # the wedge reaches past the ring, so the sector is cut by the ring alone
        wedge = QPolygonF([c, QPointF(c.x() - 2 * reach * math.sin(half), c.y() - 2 * reach * math.cos(half)),
                           QPointF(c.x() + 2 * reach * math.sin(half), c.y() - 2 * reach * math.cos(half))])
        wedge_path = QPainterPath()
        wedge_path.addPolygon(wedge)
        wedge_path.closeSubpath()
        tr = QTransform()
        tr.translate(c.x(), c.y())
        tr.rotate(self.rotation())
        tr.translate(-c.x(), -c.y())
        p.fillPath(tr.map(shape.intersected(wedge_path)), arc_colour)
        if self._text:
            fpx = px(TOKENS[f"{self.size_name}FontSize"])
            top = self._paint[1] + lay.text_top - origin_pt.y()
            p.setFont(font(fpx, 400))
            p.setPen(arc_colour)
            for i, part in enumerate(self._text.split("\n")):
                # each line is centred in the box (`text-align: center`)
                lx = self._paint[0] + (lay.width - text_width(part, fpx, 400)) / 2 - origin_pt.x()
                draw_text(p, QPointF(lx, baseline(top + i * lay.line, lay.line, fpx, 400)), part)
        p.end()

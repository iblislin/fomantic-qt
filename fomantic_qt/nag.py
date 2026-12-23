# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, nag.css and the nag module (MIT);
# see NOTICE.
"""Fomantic `.ui.nag`: a banner with a title and a close icon that slides (or fades) in, and
that remembers being dismissed.

Looks follow nag.css's cascade (default, colours, `inverted`, sizes, hover, the close icon's
hover). Every visual value comes from ``TOKENS`` (the nag's LESS scope: site.variables then
nag.variables) and every animation from ``TRANSITIONS`` / ``SLIDE``; the harness reads both.

Behaviour follows Fomantic's nag module as measured against the pinned build
(tests/test_nag.py and scenarios/nag pin it):

- creating a nag is the module's ``initialize``: it shows the nag (``show_nag``) unless the
  stored value says it was dismissed, and with ``display_time`` > 0 hides it after that long;
- showing is jQuery's ``slideDown`` (or ``fadeIn``): 500 ms, easeOutQuad. The element is
  displayed from the first frame with a height of zero and, for a slide, its vertical padding
  animates with the height; a fade animates the opacity up to the nag's own 0.95. Hiding is
  ``slideUp`` / ``fadeOut`` the same way and ends in ``display: none``. A hide asked while a
  show is running waits for it (jQuery's effects queue); a show is ignored while the nag is
  displayed, even if it is on its way out;
- a click on the close icon hides the nag AND stores ``key = value`` (``expires`` days), and
  stops the click there: it is not a click on the nag. A click anywhere else on the nag is
  one (``clicked``). A nag whose value is stored does not show again until ``clear`` (unless
  ``persist``).

Persistence goes through ``storage``, an object with ``get(key)``, ``set(key, value)`` and
``remove(key)``. The default is a private in-memory ``MemoryStorage``: nothing is written to
the user's settings, and the app decides where a nag's dismissal lives (the module's cookie,
`localStorage` and `sessionStorage` choices have no Qt counterpart).

Not ported: `overlay` and `fixed` (page-level positioning), `nags` groups, `detachable` and
`context`, the `onShow` / `onVisible` / `onHide` / `onHidden` callbacks (use ``shown`` and
``hidden``).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace

from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import _alive
from fomantic_qt._alive import guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, font, paint_box,
                              plain_part, text_width)
from fomantic_qt._css import (Track, bezier_of, colour, css_colour, easing_curve, fmt_px, ms,
                              mark_px, px_unit)
from fomantic_qt.config import root_px
from fomantic_qt._snap import snap

__all__ = ["Nag", "MemoryStorage", "TOKENS", "TRANSITIONS", "SLIDE", "COLOURS", "SIZES",
           "resolve", "declared_transitions", "measure"]

COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")
SIZES = ("mini", "tiny", "small", "medium", "large", "big", "huge", "massive")


def _site(c: str) -> tuple[str, str]:
    """(colour, light colour) variable names in site.variables."""
    if c in ("primary", "secondary"):
        return f"{c}Color", f"light{c.capitalize()}Color"
    return c, f"light{c.capitalize()}"


# Fomantic LESS variables in the nag scope (site.variables, then nag.variables), as LESS
# writes them.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "position": "relative",
    "width": "100%",
    "zIndex": "999",
    "margin": "0",
    "background": "#909090",
    "opacity": "0.95",
    "minHeight": "0",
    "padding": "0.75em 1em",
    "lineHeight": "1em",
    "boxShadow": "0 1px 2px 0 rgba(0, 0, 0, 0.2)",
    "fontSize": "1rem",
    "textAlign": "center",
    "color": "rgba(0, 0, 0, 0.87)",
    "transition": "0.2s background ease",
    "titleColor": "#fff",
    "titleMargin": "0 0.5em",
    "closeSize": "1em",
    "closeMargin": "-0.5em 0 0",
    "closeTop": "50%",
    "closeRight": "1em",
    "closeColor": "#fff",
    "closeTransition": "opacity 0.2s ease",
    "closeOpacity": "0.4",
    "nagHoverBackground": "#909090",
    "nagHoverOpacity": "1",
    "closeHoverOpacity": "1",
    "top": "0",
    "bottom": "0",
    "borderRadius": "0.28571429rem",
    "topBorderRadius": "0 0 0.28571429rem 0.28571429rem",
    "bottomBorderRadius": "0.28571429rem 0.28571429rem 0 0",
    "invertedBackground": "#f3f4f5",
    "invertedTitleColor": "rgba(0, 0, 0, 0.6)",
    "invertedCloseColor": "rgba(0, 0, 0, 0.6)",
    "groupedBorderRadius": "0",
    "mini": "0.78571429rem", "tiny": "0.85714286rem", "small": "0.92857143rem",
    "medium": "1rem", "large": "1.14285714rem", "big": "1.28571429rem",
    "huge": "1.42857143rem", "massive": "1.71428571rem",
    "miniRaw": "0.78571429", "tinyRaw": "0.85714286", "smallRaw": "0.92857143",
    "mediumRaw": "1", "largeRaw": "1.14285714", "bigRaw": "1.28571429",
    "hugeRaw": "1.42857143", "massiveRaw": "1.71428571",
    "darkTextColor": "rgba(0, 0, 0, 0.85)",
    "invertedTextColor": "rgba(255, 255, 255, 0.9)",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "white": "#fff",
    "primaryColor": "#2185d0", "lightPrimaryColor": "#54c8ff",
    "secondaryColor": "#1b1c1d", "lightSecondaryColor": "#545454",
    "red": "#db2828", "lightRed": "#ff695e", "orange": "#f2711c", "lightOrange": "#ff851b",
    "yellow": "#fbbd08", "lightYellow": "#ffe21f", "olive": "#b5cc18",
    "lightOlive": "#d9e778", "green": "#21ba45", "lightGreen": "#2ecc40",
    "teal": "#00b5ad", "lightTeal": "#6dffff", "blue": "#2185d0", "lightBlue": "#54c8ff",
    "violet": "#6435c9", "lightViolet": "#a291fb", "purple": "#a333c8",
    "lightPurple": "#dc73ff", "pink": "#e03997", "lightPink": "#ff8edf",
    "brown": "#a5673f", "lightBrown": "#d67c1c", "grey": "#767676", "lightGrey": "#dcddde",
    "black": "#1b1c1d", "lightBlack": "#545454",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "boxShadow")
T = TOKENS
# The nag scope shadows site.variables' `@lineHeight` with its own unused `@lineHeight: 1em`
# (token `lineHeight`); what the nag inherits is the page's `body { line-height: 1.4285em }`.
LINE_HEIGHT_EM = 1.4285

# Literals in nag.css that are not LESS variables.
HUGE_LINE_HEIGHT_FROM = 1.4   # `& when (@@sr > 1.4) { line-height: 1 }`
ICON_WIDTH_EM = 1.18          # `i.icon { width: 1.18em; height: 1em }`

# `.ui.nag { transition: 0.2s background ease }`, `.ui.nag > .close.icon { transition: opacity
# 0.2s ease }`. The background never changes (hover keeps it), but the declaration is compared.
TRANSITIONS: dict[str, list[dict]] = {
    "root": [{"property": "background", "duration": "0.2s", "easing": "ease", "delay_ms": 0.0}],
    "close": [{"property": "opacity", "duration": "0.2s", "easing": "ease", "delay_ms": 0.0}],
}
# jQuery's `slideDown` / `fadeIn` defaults of the module (settings.duration, settings.easing).
SLIDE = {"duration_ms": 500.0, "easing": QEasingCurve.Type.OutQuad}


def length(value: str, font_px: float | None = None) -> float:
    """'<n>px' / '<n>em' / '<n>rem' -> px; em at ``font_px`` (default: @emSize)."""
    base = root_px()
    fpx = base if font_px is None else font_px
    v = value.strip()
    if v == "0":
        return 0.0
    for unit, factor in (("rem", base), ("em", fpx), ("px", px_unit(value))):
        if v.endswith(unit):
            return round(float(v[:-len(unit)]) * factor, 4)
    raise ValueError(f"not a length: {value!r}")


def _c(name: str) -> QColor:
    return colour(T[name])


def _shadow() -> Shadow:
    x, y, blur, spread = (length(v) for v in T["boxShadow"].split()[:4])
    return Shadow(x, y, blur, spread, colour(T["boxShadow"][T["boxShadow"].index("rgb"):]))


def font_px(size: str | None = None) -> float:
    return length(T[size or "medium"])


def line_height(size: str | None = None) -> float:
    """The nag's line box. The page's `line-height: 1.4285em` computed to 19.999 px on `body`
    and every descendant inherits that length whatever its font size; the huge and massive
    sizes set the unitless `line-height: 1`, which scales."""
    if size and float(T[f"{size}Raw"]) > HUGE_LINE_HEIGHT_FROM:
        return font_px(size)
    return round(LINE_HEIGHT_EM * length(T["emSize"]) * 64) / 64   # Chromium lays out in 1/64 px


# -- the cascade -----------------------------------------------------------------

@dataclass
class NagStyle:
    background: QColor
    color: QColor
    title_color: QColor
    close_color: QColor
    close_opacity: float
    opacity: float
    radius: float


def resolve(hover: bool = False, close_hover: bool = False, colour_name: str | None = None,
            inverted: bool = False) -> NagStyle:
    """nag.css: the base rule, hover (opacity only: its background is the base one and the
    colour rules come later), inverted, then the colours; for a colour `black` (very dark)
    the root text turns light and an inverted one keeps a white title."""
    bg, color = _c("background"), _c("color")
    title, close = _c("titleColor"), _c("closeColor")
    if hover:
        bg = _c("nagHoverBackground")
    if inverted:
        bg, color = _c("invertedBackground"), _c("darkTextColor")
        close, title = _c("invertedCloseColor"), _c("invertedTitleColor")
    if colour_name:
        base, light = _site(colour_name)
        bg = _c(light) if inverted else _c(base)
        if colour_name == "black":   # `@isVeryDark`
            color = _c("invertedTextColor")   # `.ui.black.nag` comes after `.ui.inverted.nag`
            if inverted:
                title = _c("titleColor")      # `.ui.inverted.black.nag .title`
    opacity = float(T["nagHoverOpacity" if hover else "opacity"])
    return NagStyle(bg, color, title, close,
                    float(T["closeHoverOpacity" if close_hover else "closeOpacity"]), opacity,
                    length(T["borderRadius"]))


# -- storage -------------------------------------------------------------------------

class MemoryStorage:
    """A dict-backed store for a nag's dismissal; nothing leaves the process."""

    def __init__(self) -> None:
        self.items: dict[str, object] = {}

    def get(self, key: str):
        return self.items.get(key)

    def set(self, key: str, value) -> None:
        self.items[key] = value

    def remove(self, key: str) -> None:
        self.items.pop(key, None)


EXPIRATION_KEY = "ExpirationDate"   # settings.expirationKey: `<key>ExpirationDate` holds the date


# -- the widget ------------------------------------------------------------------------

class Nag(BoxWidget):
    """`.ui.nag` with a title and a close icon."""

    clicked = Signal()      # a click on the nag (not on its close icon)
    dismissed = Signal()    # a click on the close icon
    shown = Signal()        # a show animation ended (the module's onVisible)
    hidden = Signal()       # a hide animation ended (onHidden)

    def __init__(self, title: str = "We use cookies", *, colour_name: str | None = None,
                 inverted: bool = False, size: str | None = None, animation: str = "slide",
                 width: float = 368.0, persist: bool = False, display_time: int = 0,
                 storage=None, key: str = "nag", value: str = "dismiss", expires: float = 30,
                 now=time.time, parent: QWidget | None = None):
        super().__init__(parent)
        if colour_name is not None and colour_name not in COLOURS:
            raise ValueError(f"unknown colour {colour_name!r}")
        if size is not None and size not in SIZES:
            raise ValueError(f"unknown size {size!r}")
        if animation not in ("slide", "fade"):
            raise ValueError(f"unknown animation {animation!r}")
        self._title, self._colour, self._inverted, self._size = title, colour_name, inverted, size
        self._animation, self._width = animation, float(width)
        self._persist, self._key, self._value, self._expires = persist, key, str(value), expires
        self._storage = storage if storage is not None else MemoryStorage()
        self._now = now
        self._hovered = self._close_hover = False
        self._pressed_close = False
        self._displayed = False        # `display` is not `none` (also while animating)
        self._f = 0.0                  # how much of the nag is there (0..1)
        self._direction = "in"
        self._running = False
        self._queue: list[str] = []
        o = 6.0
        self.margins = (o, o, o, o)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._anim = _alive.animation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(round(SLIDE["duration_ms"]))
        self._anim.setEasingCurve(QEasingCurve(SLIDE["easing"]))
        self._anim.valueChanged.connect(guard(self, self._eased, sender=self._anim))
        self._anim.finished.connect(guard(self, self._ended, sender=self._anim))
        self._opacity_close = Track(self, "opacity", float(T["closeOpacity"]),
                                    ms(TRANSITIONS["close"][0]["duration"]),
                                    TRANSITIONS["close"][0]["easing"], self.update)
        self.resize(self.sizeHint())
        if display_time > 0:
            QTimer.singleShot(int(display_time), guard(self, self.hide_nag))
        self.show_nag()

    # -- module API -------------------------------------------------------------------
    def is_displayed(self) -> bool:
        """jQuery's `:visible`: displayed, whether settled or animating."""
        return self._displayed

    def is_animating(self) -> bool:
        return self._running or bool(self._queue)

    def stored(self):
        """The value the module stored for this nag's key (None: nothing, or expired)."""
        v = self._storage.get(self._key)
        exp = self._storage.get(self._key + EXPIRATION_KEY)
        if exp is not None and exp < self._now():
            self.clear()
            return None
        return v

    def should_show(self) -> bool:
        return self._persist or self.stored() != self._value

    def show_nag(self) -> None:
        """`show`: slide (or fade) in, unless dismissed or already displayed."""
        if self.should_show() and not self._displayed:
            self._displayed = True
            self._f = 0.0
            self._start("in")

    def hide_nag(self) -> None:
        """`hide`: slide (or fade) out; behind a running animation, after it."""
        if self._running:
            self._queue.append("out")
        elif self._displayed:
            self._start("out")
        else:
            self.hidden.emit()

    def dismiss(self) -> None:
        """`dismiss`: hide, and remember it."""
        self.hide_nag()
        self._storage.set(self._key, self._value)
        if self._expires:
            self._storage.set(self._key + EXPIRATION_KEY, self._now() + self._expires * 86400)
        self.dismissed.emit()

    def clear(self) -> None:
        """`clear`: forget the dismissal."""
        self._storage.remove(self._key)
        self._storage.remove(self._key + EXPIRATION_KEY)

    def set_display_time(self, ms_: int) -> None:
        """Re-initialising the module with a `displayTime`: hide after that long."""
        if ms_ > 0:
            QTimer.singleShot(int(ms_), guard(self, self.hide_nag))

    # -- the animation -----------------------------------------------------------------------
    def _start(self, direction: str) -> None:
        self._direction, self._running = direction, True
        self._anim.stop()
        self._anim.setCurrentTime(0)
        self._anim.start()
        self._eased(0.0)

    def _eased(self, e) -> None:
        e = float(e)
        self._f = e if self._direction == "in" else 1.0 - e
        self.update()

    def _ended(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._direction == "in":
            self._f = 1.0
            self.update()
            self.shown.emit()
        else:
            self._f, self._displayed = 0.0, False
            self.update()
            self.hidden.emit()
        if self._queue:
            op = self._queue.pop(0)
            if op == "out" and self._displayed:
                self._start("out")
            elif op == "out":
                self.hidden.emit()

    def tracks(self) -> list:
        return [self._anim, self._opacity_close.anim]

    # -- state ------------------------------------------------------------------------------
    def style_now(self) -> NagStyle:
        s = resolve(self._hovered, self._close_hover, self._colour, self._inverted)
        s.close_opacity = self._opacity_close.value
        return s

    def state(self) -> str:
        if self._running:
            return "showing" if self._direction == "in" else "hiding"
        if self._close_hover:
            return "close-hover"
        return "hover" if self._hovered else "default"

    def hover_close(self) -> None:
        self._hovered = self._close_hover = True
        self._restyle()

    def _restyle(self) -> None:
        self._opacity_close.retarget(float(T["closeHoverOpacity" if self._close_hover
                                             else "closeOpacity"]))
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = self._close_hover = False
        self._restyle()
        super().leaveEvent(event)

    # -- geometry ---------------------------------------------------------------------------------
    def font_px(self) -> float:
        return font_px(self._size)

    def padding(self) -> tuple[float, float, float, float]:
        """(top, right, bottom, left) of `padding: 0.75em 1em`."""
        f = self.font_px()
        return 0.75 * f, 1.0 * f, 0.75 * f, 1.0 * f

    def full_height(self) -> float:
        t, _, b, _ = self.padding()
        return t + line_height(self._size) + b

    def current_height(self) -> float:
        """The border box now: a slide shrinks the height (the padding goes with it)."""
        return self.full_height() * (self._f if self._animation == "slide" else 1.0)

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        return QSize(round(self._width + m[1] + m[3]), round(self.full_height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def box_rect(self) -> QRectF:
        """The border box now, in widget coordinates (zero tall while a slide starts)."""
        m = self.margins
        return QRectF(m[3], m[0], self.width() - m[1] - m[3], self.current_height())

    def _slide_fraction(self) -> float:
        return self._f if self._animation == "slide" else 1.0

    def title_rect(self) -> QRectF:
        b, f = self.box_rect(), self.font_px()
        pt, _, _, pl = self.padding()
        sf = self._slide_fraction()
        margin = 0.5 * f   # `margin: 0 0.5em`
        tw = text_width(self._title, f, 400)
        content_w = b.width() - 2 * pl
        line_w = tw + 2 * margin
        x = b.x() + pl + (content_w - line_w) / 2 + margin
        return QRectF(x, b.y() + pt * sf, tw, line_height(self._size))

    def close_rect(self) -> QRectF:
        """The close icon's border box: `position: absolute; top: 50%; right: 1em;
        margin: -0.5em 0 0`, `width: 1.18em; height: 1em`."""
        b, f = self.box_rect(), self.font_px()
        w = ICON_WIDTH_EM * f
        return QRectF(b.right() - 1.0 * f - w, b.y() + 0.5 * b.height() - 0.5 * f, w, f)

    def part_rect(self, part: str) -> QRectF:
        return {"root": self.box_rect, "title": self.title_rect,
                "close": self.close_rect}[part]()

    # -- pointer ------------------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        over = self._displayed and self.close_rect().contains(QPointF(event.position()))
        if over != self._close_hover:
            self._close_hover = over
            self._restyle()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._displayed:
            self._pressed_close = self.close_rect().contains(QPointF(event.position()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._displayed:
            pos = QPointF(event.position())
            on_close = self.close_rect().contains(pos)
            if on_close and self._pressed_close:
                self.dismiss()
            elif not on_close and self.box_rect().contains(pos) and not self._pressed_close:
                self.clicked.emit()
            self._pressed_close = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- painting -------------------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._displayed:
            return
        s = self.style_now()
        layer = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(Qt.GlobalColor.transparent)
        lp = open_painter(layer)
        self._paint(lp, s)
        lp.end()
        p = open_painter(self)
        p.setOpacity(s.opacity * (self._f if self._animation == "fade" else 1.0))
        p.drawImage(0, 0, layer)
        p.end()

    def root_box(self, s: NagStyle | None = None) -> Box:
        s = s or self.style_now()
        pt, pr, pb, pl = self.padding()
        sf = self._slide_fraction()
        return Box(background=s.background, color=s.color, padding=(pt * sf, pr, pb * sf, pl),
                   radius=s.radius, shadows=[_shadow()], opacity=s.opacity,
                   font_px=self.font_px(), font_weight=400)

    def _paint(self, p: QPainter, s: NagStyle) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        rect = self.box_rect()
        if rect.height() <= 0:
            return
        box = self.root_box(s)
        # CSS scales every radius down when a side is shorter than the radii on it (a box
        # still sliding in is a few px tall)
        painted = snap(rect)
        k = min(1.0, rect.height() / (2 * s.radius)) if s.radius > 0 else 1.0
        paint_box(p, painted, replace(box, radius=s.radius * k))
        p.save()
        p.setClipRect(rect)   # `overflow: hidden` while a slide runs
        f = self.font_px()
        tr = self.title_rect()
        y = baseline(tr.y(), line_height(self._size), f, 400)
        p.setFont(font(f, 400))
        p.setPen(s.title_color)
        draw_text(p, QPointF(tr.x(), y), self._title)
        c = self.close_rect()
        size = round(f)
        img = _icon.render("close", size, s.close_color)
        p.setOpacity(s.close_opacity)
        p.drawImage(QPointF(c.x() + (c.width() - size) / 2, c.y()), img)
        p.restore()


# -- what the harness reads ------------------------------------------------------------------------

def declared_transitions(widget: Nag) -> list[dict]:
    out = []
    live = {("close", "opacity"): widget._opacity_close}
    for part, specs in TRANSITIONS.items():
        for spec in specs:
            track = live.get((part, spec["property"]))
            if track is not None:
                curve, duration = track.anim.easingCurve(), float(track.anim.duration())
            else:
                curve = easing_curve(spec["easing"])
                duration = float(round(ms(spec["duration"])))
            d = {"property": spec["property"], "duration_ms": duration,
                 "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                 "bezier": bezier_of(curve)}
            if part != "root":
                d["part"] = part
            out.append(d)
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Nag) -> dict:
    s = widget.style_now()
    box = widget.root_box(s)
    opacity = s.opacity * (widget._f if widget._animation == "fade" else 1.0)
    root = {**box.css(), "opacity": f"{round(opacity, 4):g}", "color": css_colour(s.color)}
    parts = {"self": {"rect": _rect(widget.box_rect()),
                      "style": {**box.part_css(), "opacity": root["opacity"],
                                "height": fmt_px(widget.current_height())}}}
    if widget.is_displayed():
        f = widget.font_px()
        parts["title"] = {"rect": _rect(widget.title_rect()), "style": plain_part({
            "color": css_colour(s.title_color), "fontSize": fmt_px(f), "fontWeight": "400"})}
        parts["close"] = {"rect": _rect(widget.close_rect()), "style": plain_part({
            "color": css_colour(s.close_color), "opacity": f"{round(s.close_opacity, 4):g}"})}
    return {"style": root, "parts": parts, "box": _rect(widget.box_rect())}

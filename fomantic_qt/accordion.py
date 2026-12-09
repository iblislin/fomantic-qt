# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, accordion.css and the
# accordion module's default settings (MIT); see NOTICE.
"""Fomantic `.ui.accordion` and `.ui.styled.accordion`: titles over contents.

Looks follow accordion.css flattened per variant, item position and title
state (default, hover, active); visual values that are LESS variables are in
``TOKENS``, the animations in ``TRANSITIONS`` and ``SETTINGS``.

Behaviour follows the accordion module (not a native widget): a click on a
title toggles its content; with ``exclusive`` (the default) opening one closes
the others; the title is `.active` the moment it opens and stops being active
the moment it closes, the content gets `.active` only when the slide has ended.
The slide is jQuery's ``slideDown`` / ``slideUp`` over 350 ms with
``easeOutQuad`` on the content's height and paddings, and the content's
children fade (the transition module's `fade in` / `fade out`, 350 ms,
`ease`). The title is a `div`, so it is not focusable and no key does anything,
exactly as in the browser.

Not ported: nested accordions, `menu` / `tree` / `inverted` / `basic` /
`compact` variants, the right-aligned icon, HTML5 ``details`` accordions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import icon as _icon
from fomantic_qt._box import Box, BoxWidget, baseline, draw_text, font, paint_box, plain_part
from fomantic_qt._css import (Track, bezier_of, colour, css_colour, easing_curve, fmt_px, ms,
                              px, mark_px)
from fomantic_qt.config import css_px
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Accordion", "TOKENS", "TRANSITIONS", "SETTINGS", "VARIANTS", "layout",
           "declared_transitions", "measure"]

VARIANTS = ("accordion", "styled")

# Fomantic LESS variables in the accordion scope (site.variables, then
# accordion.variables), resolved. Same value forms as fomantic_qt.tokens.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "titleFontSize": "14px",
    "titleColor": "rgba(0, 0, 0, 0.87)",
    "titleLineHeight": "1",
    "iconOpacity": "1",
    "iconWidth": "17.5px",
    "iconHeight": "14px",
    "styledWidth": "600px",
    "styledBackground": "#ffffff",
    "styledBorderRadius": "4px",
    "styledBoxShadow": "0px 1px 2px 0px rgba(34, 36, 38, 0.15), "
                       "0px 0px 0px 1px rgba(34, 36, 38, 0.15)",
    "styledTitleFontWeight": "bold",
    "styledTitleColor": "rgba(0, 0, 0, 0.4)",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "styledTitleHoverBackground": "rgba(0, 0, 0, 0)",
    "styledTitleHoverColor": "rgba(0, 0, 0, 0.87)",
    "styledActiveTitleBackground": "rgba(0, 0, 0, 0)",
    "styledActiveTitleColor": "rgba(0, 0, 0, 0.95)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "styledBoxShadow", "styledWidth")
T = TOKENS

# The module's JS defaults: `duration: 350`, `easing: 'easeOutQuad'` for the
# jQuery slide, and the children's `fade` over the same duration
# (transition.css: `animation-timing-function: ease`).
SETTINGS: dict = {"duration": 350, "slide_easing": "OutQuad", "fade_easing": "ease"}

# Literals in accordion.css / accordion.less that are not LESS variables.
# em values at the 14 px font size.
TITLE_PADDING_EM = (0.5, 0.0)            # `.ui.accordion > .title { padding: 0.5em 0 }`
STYLED_TITLE_PADDING_EM = (0.75, 1.0)    # `.ui.styled.accordion > .title`
CONTENT_PADDING_EM = (0.5, 0.0, 1.0)     # top, sides, bottom
STYLED_CONTENT_PADDING_EM = (0.5, 1.0, 1.5)
ICON_MARGIN_RIGHT_REM = 0.25             # `margin: 0 0.25rem 0 0`
PARAGRAPH_LINE = 20.0                    # `p { line-height: 1.4285em }`: 19.999 px, a 20 px line
# The title's line box is 15 px, not its `line-height: 1` (14 px): the 14 px tall
# inline-block icon sits on the baseline and grows the line by a pixel. The text
# baseline is 13 px under the line top (measured in Chromium: glyph box at y-1).
TITLE_LINE = 15.0
TITLE_BASELINE = 13.0
PAINT_OUTSET = 4  # px: the styled shadow's 2 px blur (3 sigma) plus its 1 px ring

_ICON_TRANSITION = ("transform", "opacity")
_TITLE_TRANSITION = ("background", "color")
# Machine-readable animation table (tier 3) per part: the icon's transform and
# opacity fade (accordion.less @iconTransition) on every title, and the styled
# title's background and colour (@styledTitleTransition). The jQuery slide and
# the children's fade are JS settings (``SETTINGS``), compared by sampled frames.
TRANSITIONS: dict[str, dict[str, list[dict]]] = {
    variant: {
        "icon": [{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
                  "delay_ms": 0.0} for p in _ICON_TRANSITION],
        "title": ([{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
                    "delay_ms": 0.0} for p in _TITLE_TRANSITION] if variant == "styled" else []),
    }
    for variant in VARIANTS
}

_WEIGHTS = {"bold": 700, "normal": 400}
CLEAR = QColor(0, 0, 0, 0)
PHASES = ("closed", "opening", "open", "closing")


def _c(name: str) -> QColor:
    return colour(T[name])


def _px(name: str) -> float:
    return px(T[name])


def _em() -> float:
    return _px("emSize")


# -- the cascade -----------------------------------------------------------------

@dataclass
class TitleStyle:
    color: QColor
    background: QColor
    weight: int
    padding: tuple[float, float, float, float]  # t r b l
    border_top: float
    border_top_color: QColor


def resolve_title(variant: str, index: int, active: bool, hover: bool) -> TitleStyle:
    """accordion.css's cascade for one title (``index`` 0 is `:first-child`)."""
    em = _em()
    if variant == "accordion":
        v, h = TITLE_PADDING_EM
        return TitleStyle(_c("titleColor"), CLEAR, 400, (v * em, h * em, v * em, h * em),
                          0.0, _c("titleColor"))
    v, h = STYLED_TITLE_PADDING_EM
    colour_, background = _c("styledTitleColor"), CLEAR
    if active:  # `.styled.accordion .active.title` comes after `:hover` and wins the tie
        colour_, background = _c("styledActiveTitleColor"), _c("styledActiveTitleBackground")
    elif hover:
        colour_, background = _c("styledTitleHoverColor"), _c("styledTitleHoverBackground")
    border = 0.0 if index == 0 else 1.0
    return TitleStyle(colour_, background, _WEIGHTS[T["styledTitleFontWeight"]],
                      (v * em, h * em, v * em, h * em), border, _c("borderColor"))


def content_padding(variant: str, last: bool) -> tuple[float, float, float, float]:
    """t r b l. `:not(.styled) .title ~ .content:last-child` drops the bottom padding."""
    em = _em()
    if variant == "styled":
        v, h, b = STYLED_CONTENT_PADDING_EM
    else:
        v, h, b = CONTENT_PADDING_EM
        if last:
            b = 0.0
    return (v * em, h * em, b * em, h * em)


def root_box(variant: str) -> Box:
    if variant == "styled":
        return Box(background=_c("styledBackground"), color=_c("titleColor"),
                   radius=_px("styledBorderRadius"), shadows=parse_shadows(T["styledBoxShadow"]),
                   font_px=_px("titleFontSize"))
    return Box(background=CLEAR, color=_c("titleColor"), font_px=_px("titleFontSize"))


# -- geometry --------------------------------------------------------------------

@dataclass
class ItemGeometry:
    title: QRectF
    icon: QRectF              # the icon element's (unrotated) box
    text_x: float
    text_baseline: float
    content: QRectF | None    # None: `display: none`
    paragraph: QRectF | None
    paragraph_baseline: float


@dataclass
class AccordionGeometry:
    box: QRectF
    items: list[ItemGeometry]


def box_width(variant: str, container_width: float) -> float:
    return _px("styledWidth") if variant == "styled" else container_width


def layout(variant: str, texts: list[str], slides: list[float | None], width: float,
           margins: float = PAINT_OUTSET) -> AccordionGeometry:
    """Where accordion.css puts every title and content.

    ``slides[i]`` is the content's slide factor (1 fully open, 0 height while
    the slide starts or ends) or ``None`` when the content is `display: none`.
    """
    n = len(texts)
    x0, y = float(margins), float(margins)
    w = box_width(variant, width)
    em, fpx = _em(), _px("titleFontSize")
    icon_w, icon_h = _px("iconWidth"), _px("iconHeight")
    gap = ICON_MARGIN_RIGHT_REM * em
    items = []
    for i in range(n):
        ts = resolve_title(variant, i, False, False)
        t, r, b, left = ts.padding
        h = ts.border_top + t + css_px(TITLE_LINE) + b
        title = QRectF(x0, y, w, h)
        top = y + ts.border_top + t
        icon = QRectF(x0 + left, top, icon_w, icon_h)
        tx = x0 + left + icon_w + gap
        base = top + css_px(TITLE_BASELINE)
        y += h
        content = para = None
        pbase = 0.0
        if slides[i] is not None:
            e = slides[i]
            ct, cr, cb, cl = content_padding(variant, i == n - 1)
            natural = ct + css_px(PARAGRAPH_LINE) + cb
            content = QRectF(x0, y, w, e * natural)
            ptop = y + e * ct
            para = QRectF(x0 + cl, ptop, w - cl - cr, css_px(PARAGRAPH_LINE))
            pbase = baseline(ptop, css_px(PARAGRAPH_LINE), fpx, 400)
            y += e * natural
        items.append(ItemGeometry(title, icon, tx, base, content, para, pbase))
    return AccordionGeometry(QRectF(x0, float(margins), w, y - margins), items)


def rotated_bounds(box: QRectF, turns: float) -> QRectF:
    """The bounding box of ``box`` rotated by ``turns`` (a fraction of 90 degrees)
    about its centre, which is what getBoundingClientRect reports."""
    a = math.radians(90.0 * turns)
    c, s = abs(math.cos(a)), abs(math.sin(a))
    w, h = box.width() * c + box.height() * s, box.width() * s + box.height() * c
    cx, cy = box.center().x(), box.center().y()
    return QRectF(cx - w / 2, cy - h / 2, w, h)


def transform_css(turns: float) -> str:
    """The icon's computed ``transform`` at ``turns`` x 90 degrees."""
    if abs(turns) < 1e-9:
        return "none"
    a = math.radians(90.0 * turns)
    c, s = round(math.cos(a), 6) + 0.0, round(math.sin(a), 6) + 0.0
    return f"matrix({c:g}, {s:g}, {-s + 0.0:g}, {c:g}, 0, 0)"


# -- the widget ------------------------------------------------------------------

class Accordion(BoxWidget):
    """A `.ui.accordion`; ``items`` is a list of (title, text)."""

    clicked = Signal()          # any click inside the accordion (the harness counts it)
    titleClicked = Signal(int)

    def __init__(self, items, variant: str = "accordion", width: float = 300.0,
                 exclusive: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        if variant not in VARIANTS:
            raise ValueError(f"unknown accordion variant {variant!r}")
        if not items:
            raise ValueError("an accordion needs at least one item")
        self.variant = variant
        self._titles = [t for t, _ in items]
        self._texts = [x for _, x in items]
        self._width = width
        self.exclusive = exclusive
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        n = len(items)
        self._phase = ["closed"] * n
        self._hover = -1
        self._press = -1
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # a `div.title`: not focusable
        dur = ms(T["defaultDuration"])
        self._slide: list[QVariantAnimation] = []
        self._fade: list[Track] = []
        self._rot: list[Track] = []
        self._tcolor: list[Track] = []
        self._tbg: list[Track] = []
        for i in range(n):
            a = QVariantAnimation(self)
            a.setStartValue(0.0)
            a.setEndValue(0.0)
            a.setDuration(SETTINGS["duration"])
            a.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutQuad))
            a.valueChanged.connect(self._relayout)
            a.finished.connect(lambda i=i: self._slide_finished(i))
            self._slide.append(a)
            self._fade.append(Track(self, "opacity", 1.0, SETTINGS["duration"],
                                    SETTINGS["fade_easing"], self.update))
            self._rot.append(Track(self, "transform", 0.0, ms(T["defaultDuration"]),
                                   T["defaultEasing"], self.update))
            s = resolve_title(variant, i, False, False)
            self._tcolor.append(Track(self, "color", s.color, dur, T["defaultEasing"],
                                      self.update))
            self._tbg.append(Track(self, "background", s.background, dur, T["defaultEasing"],
                                   self.update))
        self._relayout()

    # -- state -------------------------------------------------------------------
    def count(self) -> int:
        return len(self._titles)

    def phase(self, i: int) -> str:
        return self._phase[i]

    def title_active(self, i: int) -> bool:
        """The title's `.active` class: on the moment it opens, off the moment it closes."""
        return self._phase[i] in ("opening", "open")

    def content_active(self, i: int) -> bool:
        """The content's `.active` class: on when the slide down ends, off when the slide up ends."""
        return self._phase[i] in ("open", "closing")

    def content_shown(self, i: int) -> bool:
        """The content is not `display: none` (it may be mid-slide)."""
        ph = self._phase[i]
        if ph == "closing":
            return self._slide_value(i) > 0.0
        return ph != "closed"

    def hover_index(self) -> int:
        return self._hover

    def open_titles(self) -> list[int]:
        return [i for i in range(self.count()) if self.title_active(i)]

    def shown_contents(self) -> list[int]:
        return [i for i in range(self.count()) if self.content_shown(i)]

    def active_contents(self) -> list[int]:
        return [i for i in range(self.count()) if self.content_active(i)]

    def state(self) -> str:
        ph = self._phase
        if "opening" in ph:
            return "opening" if ph[0] == "opening" else "opening-2"
        if "closing" in ph and "open" not in ph:
            return "closing" if ph[0] == "closing" else "closing-2"
        opened = [i for i in range(self.count()) if ph[i] == "open"]
        if not opened:
            return "hover" if self._hover == 0 else "default"
        if opened == [0]:
            return "open-hover" if self._hover == 0 else "open"
        if opened == [1] and self._hover == -1:
            return "open-2"
        return "other"

    # -- opening and closing (accordion.js) ----------------------------------------
    def toggle(self, i: int) -> None:
        ph = self._phase[i]
        if ph == "open" or ph == "opening":  # isOpen || isOpening
            self.close(i)
        elif ph == "closed":
            self.open(i)
        # a click while closing: "already open, skipping" (module.open's isOpen)

    def open(self, i: int) -> None:
        if self._phase[i] in ("opening", "open", "closing"):
            return
        if self.exclusive:
            for j in range(self.count()):
                if j != i and self._phase[j] in ("opening", "open"):
                    self._close_other(j)
        self._phase[i] = "opening"
        self._start_slide(i, 0.0, 1.0)
        self._fade[i].anim.stop()
        self._fade[i].start = self._fade[i].end = self._fade[i].value = 0.0
        self._fade[i].retarget(1.0)
        self._restyle()

    def close(self, i: int) -> None:
        if self._phase[i] not in ("opening", "open"):
            return
        self._finish_slide(i)  # `.stop(true, true)`: an opening slide jumps to its end first
        self._phase[i] = "closing"
        self._start_slide(i, 1.0, 0.0)
        self._fade[i].anim.stop()
        self._fade[i].start = self._fade[i].end = self._fade[i].value = 1.0
        self._fade[i].retarget(0.0)
        self._restyle()

    def _close_other(self, j: int) -> None:
        """`closeOthers`: the previously open title stops being active and its content
        slides up at once."""
        self._finish_slide(j)
        self._phase[j] = "closing"
        self._start_slide(j, 1.0, 0.0)
        self._fade[j].anim.stop()
        self._fade[j].start = self._fade[j].end = self._fade[j].value = 1.0
        self._fade[j].retarget(0.0)

    def _start_slide(self, i: int, start: float, end: float) -> None:
        a = self._slide[i]
        a.stop()
        a.setStartValue(start)
        a.setEndValue(end)
        a.setCurrentTime(0)
        a.start()
        self._relayout()

    def _finish_slide(self, i: int) -> None:
        a = self._slide[i]
        if a.state() != QVariantAnimation.State.Stopped:
            a.setCurrentTime(a.duration())
            a.stop()
            self._slide_finished(i)

    def _slide_finished(self, i: int) -> None:
        if self._phase[i] == "opening":
            self._phase[i] = "open"
        elif self._phase[i] == "closing":
            self._phase[i] = "closed"
        self._relayout()

    def _slide_value(self, i: int) -> float:
        a = self._slide[i]
        if a.state() == QVariantAnimation.State.Stopped:
            return 1.0 if self._phase[i] in ("open", "opening") else 0.0
        return float(a.currentValue())

    def _slides(self) -> list[float | None]:
        return [self._slide_value(i) if self.content_shown(i) else None
                for i in range(self.count())]

    # -- animation plumbing ------------------------------------------------------------
    def tracks(self) -> list[Track]:
        return [*self._fade, *self._rot, *self._tcolor, *self._tbg]

    def animations(self) -> list[QVariantAnimation]:
        return [*self._slide, *(t.anim for t in self.tracks())]

    def _title_style(self, i: int) -> TitleStyle:
        return resolve_title(self.variant, i, self.title_active(i), i == self._hover)

    def _restyle(self) -> None:
        for i in range(self.count()):
            s = self._title_style(i)
            self._tcolor[i].retarget(s.color)
            self._tbg[i].retarget(s.background)
            self._rot[i].retarget(1.0 if self.title_active(i) else 0.0)
        self._relayout()

    def _relayout(self, *_) -> None:
        g = self.layout()
        m = self.margins
        w, h = round(g.box.width() + m[1] + m[3]), round(g.box.height() + m[0] + m[2])
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)
        self.update()

    # -- geometry ------------------------------------------------------------------------
    def layout(self) -> AccordionGeometry:
        return layout(self.variant, self._texts, self._slides(), self._width)

    def sizeHint(self) -> QSize:  # noqa: N802
        g = self.layout()
        m = self.margins
        return QSize(round(g.box.width() + m[1] + m[3]), round(g.box.height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def title_at(self, pos) -> int:
        for i, it in enumerate(self.layout().items):
            if it.title.contains(QPointF(pos)):
                return i
        return -1

    def title_rect(self, i: int) -> QRectF:
        return self.layout().items[i].title

    # -- events --------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        i = self.title_at(event.position())
        if i != self._hover:
            self._hover = i
            self._restyle()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self._restyle()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = self.title_at(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self._press = self._press, -1
            if not self.box_rect().contains(event.position()):
                event.accept()
                return
            over = self.title_at(event.position())
            # jQuery's delegated `click` on `.title`: down and up on the same title
            if pressed >= 0 and pressed == over:
                self.titleClicked.emit(over)
                self.toggle(over)
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- painting ------------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        g = self.layout()
        fpx = _px("titleFontSize")
        paint_box(p, g.box, root_box(self.variant))
        ibox = _px("iconWidth"), _px("iconHeight")
        for i, it in enumerate(g.items):
            s = self._title_style(i)
            fg = self._tcolor[i].value
            if s.border_top > 0:
                p.fillRect(QRectF(it.title.x(), it.title.y(), it.title.width(), s.border_top),
                           s.border_top_color)
            p.setFont(font(fpx, s.weight))
            p.setPen(fg)
            draw_text(p, QPointF(it.text_x, it.text_baseline), self._titles[i])
            # the icon: a right caret, turned 90 degrees about the icon box's centre
            size = round(fpx)
            img = _icon.render("accordion-arrow", size, fg)
            p.save()
            c = it.icon.center()
            p.translate(c)
            p.rotate(90.0 * self._rot[i].value)
            p.setOpacity(float(T["iconOpacity"]))
            p.drawImage(QPointF(-size / 2, -size / 2), img)
            p.restore()
            if it.content is not None:
                p.save()
                p.setClipRect(it.content)
                p.setOpacity(self._fade[i].value)
                p.setFont(font(fpx, 400))
                p.setPen(_c("titleColor"))
                draw_text(p, QPointF(it.paragraph.x(), it.paragraph_baseline), self._texts[i])
                p.restore()
        p.end()


# -- what the harness reads ------------------------------------------------------------

def declared_transitions(widget: Accordion) -> list[dict]:
    """Per part (``t<i>`` titles, ``i<i>`` icons), timing read back from the live
    animations (so a mutated table reaches both the declaration and the motion)."""
    out = []
    for i in range(widget.count()):
        live = {("icon", "transform"): widget._rot[i], ("icon", "opacity"): None,
                ("title", "color"): widget._tcolor[i], ("title", "background"): widget._tbg[i]}
        for part, short in (("icon", f"i{i + 1}"), ("title", f"t{i + 1}")):
            for spec in TRANSITIONS[widget.variant][part]:
                track = live.get((part, spec["property"]))
                if track is not None:
                    curve = track.anim.easingCurve()
                    duration = float(track.anim.duration())
                else:  # a property with nothing to animate here (the icon's opacity)
                    curve = easing_curve(T[spec["easing"]])
                    duration = float(round(ms(T[spec["duration"]])))
                out.append({"part": short, "property": spec["property"],
                            "duration_ms": duration, "delay_ms": spec["delay_ms"],
                            "easing_type": curve.type().name, "bezier": bezier_of(curve)})
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Accordion) -> dict:
    """Root style, title / icon / content / paragraph parts and the border box."""
    g = widget.layout()
    em = _em()
    rs = {**root_box(widget.variant).css()}
    parts = {}
    n = widget.count()
    for i, it in enumerate(g.items):
        s = widget._title_style(i)
        fg, bg = widget._tcolor[i].value, widget._tbg[i].value
        t, r, b, left = s.padding
        parts[f"t{i + 1}"] = {"rect": _rect(it.title), "style": plain_part({
            "color": css_colour(fg), "backgroundColor": css_colour(bg),
            "borderTopWidth": fmt_px(s.border_top), "borderTopColor": css_colour(s.border_top_color),
            "fontWeight": str(s.weight), "fontSize": fmt_px(_px("titleFontSize")),
            "paddingTop": fmt_px(t), "paddingRight": fmt_px(r), "paddingBottom": fmt_px(b),
            "paddingLeft": fmt_px(left)})}
        turns = widget._rot[i].value
        parts[f"i{i + 1}"] = {"rect": _rect(rotated_bounds(it.icon, turns)),
                              "style": plain_part({"color": css_colour(fg),
                                                   "opacity": T["iconOpacity"],
                                                   "transform": transform_css(turns)})}
        if it.content is not None:
            e = widget._slide_value(i)
            ct, cr, cb, cl = content_padding(widget.variant, i == n - 1)
            parts[f"c{i + 1}"] = {"rect": _rect(it.content), "style": plain_part({
                "color": css_colour(_c("titleColor")), "height": fmt_px(it.content.height()),
                "paddingTop": fmt_px(e * ct), "paddingRight": fmt_px(cr),
                "paddingBottom": fmt_px(e * cb), "paddingLeft": fmt_px(cl)})}
            parts[f"p{i + 1}"] = {"rect": _rect(it.paragraph), "style": plain_part({
                "color": css_colour(_c("titleColor")),
                "opacity": f"{round(widget._fade[i].value, 4):g}"})}
    return {"style": rs, "parts": parts, "box": _rect(g.box)}

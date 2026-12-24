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

An item's content is a text, drawn as the paragraph the module's markup holds, or a
``QWidget``: Fomantic's `.content` is arbitrary HTML, so a block of widgets in it is the same
box with other children. The widget is taken over (reparented, so the accordion deletes it),
placed at the content box's padding at its natural height (its ``heightForWidth()`` at the
content width, else its ``sizeHint()``) and that height is what the slide runs to. During the
slide it sits where the paragraph would, clipped to the content box and faded with the same 350 ms
track as the text; while the content is `display: none` it is hidden, so it takes no focus and
no tab stop. While the content is shown it follows the accordion's width and its own size
hint (a row added to it grows the open accordion). ``Accordion(..., width=None)`` takes the width
its layout gives and ``open(i, animate=False)`` starts an item open with no slide.

Three options are off by default (the look and behaviour above are Fomantic's) and are extensions
of this port, not of the module:

- ``icon="name"``: another icon than the dropdown caret on every title (a Fomantic name, or one
  registered with ``icon.register``). It is the same single icon, turned 90 degrees by the same
  100 ms track; nothing is swapped.
- ``focusable_titles=True``: the titles can be reached with Tab (each one a stop), Enter and Space
  toggle the focused one, and a ring marks it. A `div.title` is not focusable in the browser; see
  ``deviations.yaml`` (``accordion-focusable-titles``).
- A third value in an item, ``(title, content, summary)``, or ``set_summary(i, text)``: a muted
  text on the title row after the title, elided when the row is too short. Fomantic has no such
  slot; it is sized and coloured as a comment's metadata (``metadataFontSize`` 0.875em,
  ``metadataColor`` rgba(0, 0, 0, 0.4), ``metadataSpacing`` 0.5em before it).

Not ported: nested accordions, `menu` / `tree` / `inverted` / `basic` /
`compact` variants, the right-aligned icon, HTML5 ``details`` accordions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import Weak, animation, guard, holds_window, while_alive
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Exposed, LayoutWidth, baseline, draw_text, font,
                              paint_box, plain_part, shared_style, text_width)
from fomantic_qt._css import (Track, bezier_of, colour, css_colour, easing_curve, fmt_px, ms,
                              px, mark_px)
from fomantic_qt._timing import timing
from fomantic_qt._len import length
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
    # The extensions (not Fomantic's accordion): the summary is a comment's metadata
    # (comment.variables) and the focus ring the blue of the dropdown's and the checkbox's
    # focus borders (`selectionFocusBorderColor`, `checkboxFocusBorderColor`).
    "summaryFontSize": "0.875em",
    "summaryColor": "rgba(0, 0, 0, 0.4)",
    "summarySpacing": "0.5em",
    "focusRingColor": "#96c8da",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "styledBoxShadow", "styledWidth")
T = TOKENS

# The module's JS defaults: `duration: 350`, `easing: 'easeOutQuad'` for the
# jQuery slide, and the children's `fade` over the same duration
# (transition.css: `animation-timing-function: ease`).
SETTINGS: dict = {"duration": 350, "slide_easing": "easeOutQuad", "fade_easing": "ease"}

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


def _title_lengths(variant: str, index: int) -> TitleStyle:
    """``resolve_title()`` to read lengths and the weight from (``_box.shared_style``). Read it only,
    and no colour: the state changes nothing but colours, the place only the first title's border."""
    return shared_style(resolve_title, (TOKENS,), variant, min(index, 1), False, False)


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
           margins: float = PAINT_OUTSET,
           heights: list[float | None] | None = None) -> AccordionGeometry:
    """Where accordion.css puts every title and content.

    ``slides[i]`` is the content's slide factor (1 fully open, 0 height while
    the slide starts or ends) or ``None`` when the content is `display: none`.
    ``heights[i]`` is the height of a widget content (the block the paddings
    surround); ``None``, or no list, is the text's one 20 px paragraph line.
    """
    n = len(texts)
    x0, y = float(margins), float(margins)
    w = box_width(variant, width)
    em, fpx = _em(), _px("titleFontSize")
    icon_w, icon_h = _px("iconWidth"), _px("iconHeight")
    gap = ICON_MARGIN_RIGHT_REM * em
    items = []
    for i in range(n):
        ts = _title_lengths(variant, i)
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
            line = css_px(PARAGRAPH_LINE) if heights is None or heights[i] is None else heights[i]
            natural = ct + line + cb
            content = QRectF(x0, y, w, e * natural)
            ptop = y + e * ct
            para = QRectF(x0 + cl, ptop, w - cl - cr, line)
            pbase = baseline(ptop, line, fpx, 400)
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


def elide(text: str, px_size: float, available: float) -> str:
    """``text`` cut to the longest prefix that, with an ellipsis, fits ``available`` px (the whole
    text when it fits; empty when not even the ellipsis does)."""
    if not text or text_width(text, px_size, 400) <= available:
        return text
    if text_width("\u2026", px_size, 400) > available:
        return ""
    lo, hi = 0, len(text)
    while lo < hi:         # the longest prefix whose width with the ellipsis fits
        mid = (lo + hi + 1) // 2
        if text_width(text[:mid].rstrip() + "\u2026", px_size, 400) <= available:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "\u2026"


def widget_height(widget: QWidget, width: float) -> float:
    """The height a widget content takes in a content box whose paragraph is ``width`` px wide:
    ``heightForWidth()`` where it has one, else ``sizeHint()`` (never under its minimum)."""
    w = max(0, round(width))
    h = widget.heightForWidth(w) if widget.hasHeightForWidth() else -1
    if h < 0:
        h = max(widget.sizeHint().height(), widget.minimumSizeHint().height())
    return float(min(max(h, widget.minimumHeight(), 0), widget.maximumHeight()))


class _Clip(QWidget):
    """The content box of a widget item: it clips the widget to the animated height, carries
    the fade, and tells the accordion when the widget's size hint changed or the pointer came
    onto the content."""

    _owner = Weak()

    def __init__(self, owner: "Accordion", widget: QWidget):
        super().__init__(owner)
        self._owner = owner
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setEnabled(False)       # on only while the fade is under way
        self.setGraphicsEffect(self.effect)
        self._widget = widget
        widget.setParent(self)
        widget.show()
        widget.installEventFilter(self)
        self.hide()                         # `display: none` until the item opens

    def event(self, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.LayoutRequest:   # the widget asked for another size
            self._owner._content_changed()
        return super().event(event)

    @while_alive
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        # the widget's own layout was invalidated (a row was added, a text changed): its hint
        # is final when this arrives, which is not so of the request its resize sends here
        if obj is self._widget and event.type() == QEvent.Type.LayoutRequest:
            self._owner._content_changed()
        return False

    def enterEvent(self, event) -> None:  # noqa: N802
        self._owner._leave_titles()
        super().enterEvent(event)


# -- the widget ------------------------------------------------------------------

class Accordion(BoxWidget):
    """A `.ui.accordion`; ``items`` is a list of (title, content), the content a text or a
    ``QWidget`` (taken over, see the module docstring).

    ``width=None``: the box takes the width its layout gives (see ``_box.LayoutWidth``) and its
    height follows from it (``heightForWidth()``); ``styled`` keeps its 600 px."""

    _width = LayoutWidth()
    _margins_are_ink = True

    clicked = Signal()          # any click inside the accordion (the harness counts it)
    titleClicked = Signal(int)

    def __init__(self, items, variant: str = "accordion", width: float | None = 300.0,
                 exclusive: bool = True, parent: QWidget | None = None, *,
                 icon: str = "accordion-arrow", focusable_titles: bool = False):
        super().__init__(parent)
        _icon.require(icon)
        self._icon = icon
        self.focusable_titles = bool(focusable_titles)
        self._focus = -1                # the title the keyboard is on (focusable_titles)
        if variant not in VARIANTS:
            raise ValueError(f"unknown accordion variant {variant!r}")
        if not items:
            raise ValueError("an accordion needs at least one item")
        self.variant = variant
        items = [tuple(it) for it in items]
        for it in items:
            if len(it) not in (2, 3):
                raise ValueError("an item is (title, content) or (title, content, summary)")
            if not isinstance(it[1], (str, QWidget)):
                raise TypeError(f"an item's content is a str or a QWidget, not {it[1]!r}")
        self._titles = [it[0] for it in items]
        self._widgets = [it[1] if isinstance(it[1], QWidget) else None for it in items]
        self._texts = [it[1] if isinstance(it[1], str) else "" for it in items]
        self._summaries = [str(it[2]) if len(it) == 3 else "" for it in items]
        self._syncing = False
        self._width = width
        if width is None:
            self.make_height_follow_width()
        self.exclusive = exclusive
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        n = len(items)
        self._phase = ["closed"] * n
        self._hover = -1
        self._press = -1
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        # a `div.title`: not focusable (opt in with `focusable_titles`; a click never focuses)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if self.focusable_titles
                            else Qt.FocusPolicy.NoFocus)
        def of(name):
            return timing(f"accordion.{name}", ms(T["defaultDuration"]), T["defaultEasing"])
        slide = timing("accordion.slide", SETTINGS["duration"], SETTINGS["slide_easing"])
        fade = timing("accordion.fade", SETTINGS["duration"], SETTINGS["fade_easing"])
        self._slide: list[QVariantAnimation] = []
        self._fade: list[Track] = []
        self._rot: list[Track] = []
        self._tcolor: list[Track] = []
        self._tbg: list[Track] = []
        for i in range(n):
            a = animation(self)
            a.setStartValue(0.0)
            a.setEndValue(0.0)
            slide.apply(a)
            a.valueChanged.connect(guard(self, self._relayout, sender=a))
            a.finished.connect(guard(self, self._slide_finished, i, sender=a))
            self._slide.append(a)
            self._fade.append(Track(self, "opacity", 1.0, fade,
                                    partial(self._fade_changed, i)))
            self._rot.append(Track(self, "transform", 0.0, of("chevron"), self.update))
            s = resolve_title(variant, i, False, False)
            self._tcolor.append(Track(self, "color", s.color, of("color"), self.update))
            self._tbg.append(Track(self, "background", s.background, of("background"), self.update))
        self._clips = [_Clip(self, x) if x is not None else None for x in self._widgets]
        self._relayout()

    # -- state -------------------------------------------------------------------
    def count(self) -> int:
        return len(self._titles)

    def summary(self, i: int) -> str:
        """The summary on title ``i``'s row (``""``: none)."""
        return self._summaries[i]

    def set_summary(self, i: int, text: str) -> None:
        """Change the summary of title ``i`` in place (``""`` removes it); it is elided to what
        the row leaves."""
        text = str(text)
        if text == self._summaries[i]:
            return
        self._summaries[i] = text
        self.updateGeometry()       # a ``width=None`` accordion's natural width counts it
        self.update()

    def focused_title(self) -> int:
        """The title the keyboard is on (-1 while the accordion has no focus)."""
        return self._focus if self.hasFocus() and self.focusable_titles else -1

    def content_widget(self, i: int) -> QWidget | None:
        """The widget item ``i`` holds (``None``: its content is a text)."""
        return self._widgets[i]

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

    def open(self, i: int, animate: bool = True) -> None:
        """Open item ``i``. ``animate=False`` opens it at once, with no slide or fade (and,
        with ``exclusive``, closes the others the same way): the state a page starts in."""
        if not animate:
            self._open_now(i)
            return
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

    def _open_now(self, i: int) -> None:
        for j in range(self.count()):
            if j != i and self.exclusive and self._phase[j] != "closed":
                self._set_now(j, "closed")
        if self._phase[i] != "open":
            self._set_now(i, "open")
        self._restyle(animate=False)

    def _set_now(self, i: int, phase: str) -> None:
        """Item ``i`` in the settled ``phase`` (``open`` / ``closed``) with every animation of
        its content at its end."""
        self._slide[i].stop()
        self._phase[i] = phase
        f = self._fade[i]
        f.halt()
        f.start = f.end = f.value = 1.0 if phase == "open" else 0.0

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

    def _restyle(self, animate: bool = True) -> None:
        for i in range(self.count()):
            s = self._title_style(i)
            turns = 1.0 if self.title_active(i) else 0.0
            if animate:
                self._tcolor[i].retarget(s.color)
                self._tbg[i].retarget(s.background)
                self._rot[i].retarget(turns)
            else:
                for track, value in ((self._tcolor[i], s.color), (self._tbg[i], s.background),
                                     (self._rot[i], turns)):
                    track.halt()
                    track.start = track.end = track.value = value
        self._relayout()

    def _relayout(self, *_) -> None:
        g = self.layout()
        m = self.margins
        self._sync_children(g)
        self.updateGeometry()
        if not self._in_a_layout():     # a layout sizes it from the hints; a free box sizes itself
            w, h = round(g.box.width() + m[1] + m[3]), round(g.box.height() + m[0] + m[2])
            if (w, h) != (self.width(), self.height()):
                self.resize(w, h)
        self.update()

    def relayout(self) -> None:
        self._relayout()    # the width changed (``width=None``): the paragraph width did too

    def _in_a_layout(self) -> bool:
        """Whether a layout of the parent window manages this widget (and so sizes it)."""
        parent = self.parentWidget()
        if parent is None or parent.layout() is None:
            return False

        def holds(lay) -> bool:
            if lay.indexOf(self) >= 0:
                return True
            return any(item.layout() is not None and holds(item.layout())
                       for item in (lay.itemAt(i) for i in range(lay.count())))
        return holds(parent.layout())

    # -- widget contents -----------------------------------------------------------------
    def _sync_children(self, g: AccordionGeometry) -> None:
        """Put every widget content where the geometry says: its clip over the (animated)
        content box, the widget at the paragraph's place inside it, shown only while the
        content is not `display: none`."""
        if self._syncing:
            return
        self._syncing = True
        try:
            for i, clip in enumerate(self._clips):
                if clip is None:
                    continue
                it = g.items[i]
                if it.content is not None:
                    c, p = it.content, it.paragraph
                    clip.setGeometry(round(c.x()), round(c.y()), round(c.width()),
                                     round(c.height()))
                    self._widgets[i].setGeometry(round(p.x() - c.x()), round(p.y() - c.y()),
                                                 round(p.width()), round(p.height()))
                self._fade_changed(i)
                clip.setVisible(it.content is not None)
        finally:
            self._syncing = False

    def _fade_changed(self, i: int) -> None:
        self.update()
        clip = self._clips[i] if hasattr(self, "_clips") else None
        if clip is not None:
            v = self._fade[i].value
            clip.effect.setEnabled(v < 1.0)
            clip.effect.setOpacity(min(max(v, 0.0), 1.0))

    def _content_changed(self) -> None:
        """A widget content's size hint changed: the open accordion takes the new height."""
        self._relayout()

    def _leave_titles(self) -> None:
        """The pointer went from a title onto a content: the title is no longer hovered."""
        if self._hover != -1:
            self._hover = -1
            self._restyle()

    def _heights(self, box_width: float) -> list[float | None]:
        """Each shown widget content's height at a box ``box_width`` wide (``None``: a text, or
        a content that is `display: none`)."""
        n = self.count()
        out: list[float | None] = []
        for i, widget in enumerate(self._widgets):
            if widget is None or not self.content_shown(i):
                out.append(None)
                continue
            _, cr, _, cl = content_padding(self.variant, i == n - 1)
            out.append(widget_height(widget, box_width - cl - cr))
        return out

    # -- geometry ------------------------------------------------------------------------
    def _layout_at(self, width: float) -> AccordionGeometry:
        """The layout when the container gives the box ``width`` px."""
        heights = self._heights(box_width(self.variant, width))
        return layout(self.variant, self._texts, self._slides(), width, heights=heights)

    def layout(self) -> AccordionGeometry:
        return self._layout_at(self._width)

    def _extent(self, minimum: bool) -> float:
        """The widest the titles and contents are: the natural (max-content) width, or with
        ``minimum`` the narrowest a widget content can be (a text does not wrap)."""
        em, fpx, n = _em(), _px("titleFontSize"), self.count()
        icon = _px("iconWidth") + ICON_MARGIN_RIGHT_REM * em
        widest = 0.0
        for i in range(n):
            ts = _title_lengths(self.variant, i)
            row = ts.padding[3] + icon + text_width(self._titles[i], fpx, ts.weight)
            if self._summaries[i]:
                row += self._summary_gap() + text_width(self._summaries[i], self._summary_px(), 400)
            widest = max(widest, row + ts.padding[1])
            _, cr, _, cl = content_padding(self.variant, i == n - 1)
            widget = self._widgets[i]
            if widget is None:
                inner = text_width(self._texts[i], fpx, 400)
            elif minimum:
                inner = max(widget.minimumSizeHint().width(), widget.minimumWidth())
            else:
                inner = max(widget.sizeHint().width(), widget.minimumWidth())
            widest = max(widest, cl + inner + cr)
        return widest

    def _summary_px(self) -> float:
        return length(T["summaryFontSize"], _px("titleFontSize"))

    def _summary_gap(self) -> float:
        return length(T["summarySpacing"], self._summary_px())

    def natural_width(self) -> float:
        return box_width(self.variant, self._extent(False))

    def min_layout_width(self) -> float:
        return box_width(self.variant, self._extent(True))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.follows_layout()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        m = self.margins
        if not self.follows_layout():
            return round(self.layout().box.height() + m[0] + m[2])
        g = self._layout_at(self.box_width_in(width - m[1] - m[3]))
        return round(g.box.height() + m[0] + m[2])

    def sizeHint(self) -> QSize:  # noqa: N802
        m = self.margins
        if self.follows_layout():
            width = self.width_hint()
            g = self._layout_at(self.box_width_in(width))
            return QSize(round(width + m[1] + m[3]), round(g.box.height() + m[0] + m[2]))
        g = self.layout()
        return QSize(round(g.box.width() + m[1] + m[3]), round(g.box.height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        if not self.follows_layout():
            return self.sizeHint()
        m = self.margins
        return QSize(round(self.min_layout_width() + m[1] + m[3]), self.sizeHint().height())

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

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pressed, self._press = self._press, -1
            if not self.box_rect().contains(event.position()):
                event.accept()
                return
            over = self.title_at(event.position())
            # jQuery's delegated `click` on `.title`: down and up on the same title
            if pressed >= 0 and pressed == over:
                if self.focusable_titles and self.hasFocus():
                    self._focus = over      # the ring follows the pointer, as a button's would
                    self.update()
                self.titleClicked.emit(over)
                self.toggle(over)
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- keyboard (focusable_titles) ----------------------------------------------------------
    def focusInEvent(self, event) -> None:  # noqa: N802
        if self.focusable_titles:
            reason = event.reason()
            if reason == Qt.FocusReason.BacktabFocusReason:
                self._focus = self.count() - 1
            elif reason == Qt.FocusReason.TabFocusReason or self._focus < 0:
                self._focus = 0
            self.update()
        super().focusInEvent(event)

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        self.update()
        super().focusOutEvent(event)

    def focusNextPrevChild(self, next_: bool) -> bool:  # noqa: N802
        """Tab and Shift+Tab visit the titles one by one before they leave the accordion."""
        if self.focusable_titles and self.hasFocus():
            i = self._focus + (1 if next_ else -1)
            if 0 <= i < self.count():
                self._focus = i
                self.update()
                return True
        return super().focusNextPrevChild(next_)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        keys = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
        if self.focusable_titles and 0 <= self._focus and event.key() in keys:
            if not event.isAutoRepeat():
                self.titleClicked.emit(self._focus)
                self.toggle(self._focus)
            event.accept()
            return
        super().keyPressEvent(event)

    # -- painting ------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        g = self.layout()
        fpx = _px("titleFontSize")
        exposed = Exposed(event.region())
        paint_box(p, g.box, root_box(self.variant), exposed=exposed)
        for i, it in enumerate(g.items):
            text_h = 0.0 if it.content is None or self._widgets[i] is not None \
                else it.content.height()
            if not exposed.meets(QRectF(0.0, it.title.y(), self.width(),
                                        it.title.height() + text_h), fpx):
                continue        # neither its title row nor its paragraph (a widget paints itself)
            s = self._title_style(i)
            fg = self._tcolor[i].value
            if s.border_top > 0:
                p.fillRect(QRectF(it.title.x(), it.title.y(), it.title.width(), s.border_top),
                           s.border_top_color)
            p.setFont(font(fpx, s.weight))
            p.setPen(fg)
            draw_text(p, QPointF(it.text_x, it.text_baseline), self._titles[i])
            shown = self.shown_summary(i, it, s)
            if shown:
                spx = self._summary_px()
                p.setFont(font(spx, 400))
                p.setPen(_c("summaryColor"))
                draw_text(p, QPointF(self.summary_x(i, it, s), it.text_baseline), shown)
            # the icon: a right caret, turned 90 degrees about the icon box's centre
            size = round(fpx)
            img = _icon.render(self._icon, size, fg)
            p.save()
            c = it.icon.center()
            p.translate(c)
            p.rotate(90.0 * self._rot[i].value)
            p.setOpacity(float(T["iconOpacity"]))
            p.drawImage(QPointF(-size / 2, -size / 2), img)
            p.restore()
            if it.content is not None and self._widgets[i] is None:
                p.save()
                p.setClipRect(it.content)
                p.setOpacity(self._fade[i].value)
                p.setFont(font(fpx, 400))
                p.setPen(_c("titleColor"))
                draw_text(p, QPointF(it.paragraph.x(), it.paragraph_baseline), self._texts[i])
                p.restore()
        if self.focused_title() >= 0:
            self._paint_focus_ring(p, g.items[self._focus])
        p.end()

    def _paint_focus_ring(self, p: QPainter, it: ItemGeometry) -> None:
        """A 1 px ring round the focused title row: outside the text on a plain title (which
        has no side padding), inside the row on a styled one (its box has the shadow's ring)."""
        r = QRectF(it.title)
        if self.variant == "styled":
            r.adjust(1.5, 1.5 + (1.0 if self._focus > 0 else 0.0), -1.5, -1.5)
        else:
            r.adjust(-2.5, 0.5, 2.5, -0.5)
        p.save()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_c("focusRingColor"), 1.0))
        p.drawRoundedRect(r, _px("styledBorderRadius"), _px("styledBorderRadius"))
        p.restore()

    # -- the summary -----------------------------------------------------------------------
    def summary_x(self, i: int, it: ItemGeometry, s: TitleStyle) -> float:
        """Where the summary of title ``i`` starts: after the title, ``summarySpacing`` apart."""
        return (it.text_x + text_width(self._titles[i], _px("titleFontSize"), s.weight)
                + self._summary_gap())

    def shown_summary(self, i: int, it: ItemGeometry, s: TitleStyle) -> str:
        """The summary as drawn: elided to what is left of the row's content box."""
        if not self._summaries[i]:
            return ""
        free = it.title.right() - s.padding[1] - self.summary_x(i, it, s)
        return elide(self._summaries[i], self._summary_px(), free)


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

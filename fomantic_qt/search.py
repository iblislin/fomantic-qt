# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, search.css and the search module
# (MIT); see NOTICE.
"""Fomantic `.ui.search`: a prompt (an `.ui.icon.input`) and a results box below it, for a
list of items held in memory.

Looks follow search.css (the prompt, the results box with its `.result`s, the `category`
layout, the empty-results `.message`, the loading ring on the icon). Every visual value
comes from ``TOKENS`` (the search LESS scope: site.variables then search.variables, plus the
input scope's icon values it builds on) and every animation from ``TRANSITIONS`` / ``SCALE``;
the harness reads both.

Behaviour follows Fomantic's search module as measured against the pinned build
(tests/test_search.py and scenarios/search pin it). The data is ``source``, a list of dicts
(``title``, ``description``, ``category``, ``price``); there is no ``apiSettings`` and nothing
leaves the process.

- typing (an edit by the user, not ``set_value``) restarts a 200 ms timer; when it ends, and
  the prompt still has focus, the module queries. Enter with the results closed queries at
  once; focusing a prompt that holds text queries too (``searchOnFocus``);
- a query shorter than ``min_characters`` (1) hides the results; otherwise it searches
  ``id`` / ``title`` / ``description`` (case-insensitively, the term anywhere in a field, the
  matches that begin a word first), keeps ``max_results`` (7), groups by ``category`` for the
  category type, renders the results again (so the active result is lost) and shows the box
  with `scale in` (200 ms), or shows the "No Results" message when nothing matches;
- Down / Up move the active result (Down from none picks the first; Up with none active does
  nothing; neither wraps); Enter on the active result selects it: ``selected`` fires, the box
  hides and the prompt takes the result's title; Escape hides the box (and keeps it hidden
  until the prompt blurs), or blurs the prompt when it is already closed; losing focus hides
  the box. A press on the box blurs the prompt (a non-focusable element took the press), a
  click on a result selects it.

Not ported: ``apiSettings``, `scrolling` / `short` / `long`, sizes, `left` / `right` aligned
results, result images and prices, the `action` row, ``highlightMatches``, ``fullTextSearch``
other than the default, the clearable `remove` icon, ``selectFirstResult``.
"""

from __future__ import annotations

import math
import re
from collections import OrderedDict
from dataclasses import dataclass, field

from PySide6.QtCore import (QEvent, QPointF, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import FOCUS, Watch, Weak, guard, holds_window, let_go_after_event, weakly, while_alive
from fomantic_qt import icon as _icon
from fomantic_qt import input as _input
from fomantic_qt import transition as _transition
from fomantic_qt._box import (Box, BoxWidget, Shadow, baseline, draw_text, exposed_now, font,
                              paint_box, plain_part, text_width)
from fomantic_qt._css import (Track, bezier_of, colour, css_colour, easing_curve, fmt_px, ms,
                              mark_px, px_unit)
from fomantic_qt._timing import timing
from fomantic_qt._editor import LineEditor, neutralise as _neutralise
from fomantic_qt._endless import Endless
from fomantic_qt.config import css_px, root_px
from fomantic_qt._snap import snap

__all__ = ["Search", "TOKENS", "TRANSITIONS", "SCALE", "search_object", "layout_results",
           "declared_transitions", "measure"]

# Fomantic LESS variables in the search scope (site.variables, then search.variables), as
# LESS writes them; the input-scope values the icon input needs come from ``input.TOKENS``.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "promptBackground": "#ffffff",
    "promptVerticalPadding": "0.78571429em",
    "promptHorizontalPadding": "1em",
    "promptLineHeight": "1.21428571em",
    "promptFontSize": "1em",
    "promptPadding": "0.67857143em 1em",
    "promptBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "promptBorderRadius": "500rem",
    "promptColor": "rgba(0, 0, 0, 0.87)",
    "promptTransition": "background-color 0.1s ease, color 0.1s ease, box-shadow 0.1s ease, "
                        "border-color 0.1s ease",
    "promptBoxShadow": "0 0 0 0 transparent inset",
    "resultsWidth": "18em",
    "resultsBackground": "#ffffff",
    "resultsDistance": "0.5em",
    "resultsBorderRadius": "0.28571429rem",
    "resultsBorder": "1px solid #d4d4d5",
    "resultsBoxShadow": "0 2px 4px 0 rgba(34, 36, 38, 0.12), 0 2px 10px 0 rgba(34, 36, 38, 0.15)",
    "resultFontSize": "1em",
    "resultVerticalPadding": "0.85714286em",
    "resultHorizontalPadding": "1.14285714em",
    "resultPadding": "0.85714286em 1.14285714em",
    "resultTextColor": "rgba(0, 0, 0, 0.87)",
    "resultLineHeight": "1.33",
    "resultDivider": "1px solid rgba(34, 36, 38, 0.1)",
    "resultLastDivider": "none",
    "resultTitleMargin": "-0.14285714em 0 0",
    "resultTitleFontWeight": "bold",
    "resultTitleFontSize": "1em",
    "resultTitleColor": "rgba(0, 0, 0, 0.85)",
    "resultDescriptionFontSize": "0.92857143em",
    "resultDescriptionDistance": "0",
    "resultDescriptionColor": "rgba(0, 0, 0, 0.4)",
    "messageVerticalPadding": "1em",
    "messageHorizontalPadding": "1em",
    "messageHeaderFontSize": "1rem",
    "messageHeaderFontWeight": "bold",
    "messageHeaderColor": "rgba(0, 0, 0, 0.87)",
    "messageDescriptionDistance": "0.25rem",
    "messageDescriptionFontSize": "1em",
    "messageDescriptionColor": "rgba(0, 0, 0, 0.87)",
    "promptFocusBackground": "#ffffff",
    "promptFocusBorderColor": "rgba(34, 36, 38, 0.35)",
    "promptFocusColor": "rgba(0, 0, 0, 0.95)",
    "resultHoverBackground": "#f9fafb",
    "invertedLoaderFillColor": "rgba(0, 0, 0, 0.15)",
    "categoryActiveBackground": "#f3f4f5",
    "categoryNameActiveColor": "rgba(0, 0, 0, 0.87)",
    "resultActiveBorderLeft": "rgba(34, 36, 38, 0.1)",
    "resultActiveBackground": "#f3f4f5",
    "resultActiveBoxShadow": "none",
    "resultActiveTitleColor": "rgba(0, 0, 0, 0.85)",
    "resultActiveDescriptionColor": "rgba(0, 0, 0, 0.85)",
    "categoryBackground": "#f3f4f5",
    "categoryBoxShadow": "none",
    "categoryDivider": "1px solid rgba(34, 36, 38, 0.1)",
    "categoryTransition": "background 0.1s ease, border-color 0.1s ease",
    "categoryResultsWidth": "28em",
    "categoryResultBackground": "#ffffff",
    "categoryResultLeftBorder": "1px solid rgba(34, 36, 38, 0.15)",
    "categoryNameWidth": "100px",
    "categoryNameBackground": "transparent",
    "categoryNameFontSize": "1em",
    "categoryNamePadding": "0.4em 1em",
    "categoryNameFontWeight": "bold",
    "categoryNameColor": "rgba(0, 0, 0, 0.4)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "categoryDivider", "categoryNameWidth", "categoryResultLeftBorder",
        "promptBorder", "resultDivider", "resultsBorder", "resultsBoxShadow")
T = TOKENS

# Literals in search.css / loader.css / transition.css that are not LESS variables.
BODY_LINE_HEIGHT = 20.0       # `line-height: 1.4285em` is 19.999 px on body and lays out as 20
EMPTY_HEADER = "No Results"                      # settings.error.noResultsHeader
EMPTY_TEXT = "Your search returned no results"   # settings.error.noResults
RING_SIZE_EM = 1.28571429     # the loading ring's width and height
RING_BORDER_EM = 0.2          # 2.8 px, which a border draws as 2 (whole device pixels)
RING_BACK = "rgba(0, 0, 0, 0.1)"
SPIN = {"duration_ms": 600.0, "easing": "linear"}   # `animation: loader 0.6s infinite linear`
RING_BACK_CSS = "rgba(0, 0, 0, 0.1)"
PAINT_OUTSET = 14             # px around the results box: the 0 2px 10px 0 shadow fits inside

# Tier 3 tables. search.css gives the prompt `transition: background-color, color, box-shadow,
# border-color` (0.1 s ease), but input.css's `.ui.input > input { transition: box-shadow,
# border-color }` has the same specificity-or-better and the computed list is the input's
# (measured), so those two are what runs. `.ui.icon.input > i.icon { transition: opacity 0.3s }`.
TRANSITIONS: dict[str, list[dict]] = {
    "prompt": [{"property": p, "duration": "defaultDuration", "easing": "defaultEasing",
                "delay_ms": 0.0} for p in ("box-shadow", "border-color")],
    "icon": [{"property": "opacity", "duration": "300ms", "easing": "defaultEasing",
              "delay_ms": 0.0}],
}
# The results box shows and hides with the transition module's `scale in` / `scale out`
# (settings.transition, settings.duration), about its top centre (`transform-origin`).
SCALE = {"animation": "scale", "duration_ms": 200.0}

_WEIGHTS = {"bold": 700, "normal": 400}
# The terms whose results a search remembers, the last asked first to stay. With no limit of results
# one term can hold the whole source.
_CACHE_TERMS = 100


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


def _len(name: str, font_px: float | None = None) -> float:
    return length(T[name], font_px)


def _c(name: str) -> QColor:
    return colour(T[name])


def _border(name: str) -> tuple[float, QColor]:
    w, _, c = T[name].split(" ", 2)
    return length(w), colour(c)


def _shadows(name: str) -> list[Shadow]:
    out = []
    for part in re.findall(r"[^,(]+(?:\([^)]*\))?[^,]*", T[name]):
        part = type(T[name])(part).strip()      # keep a CssPx mark through the regex
        lengths, col = part[:part.index("rgb")].split(), part[part.index("rgb"):]
        x, y, blur, spread = (length(v) for v in lengths)
        out.append(Shadow(x, y, blur, spread, colour(col)))
    return out


def floor64(v: float) -> float:
    """Chromium lays text lines out in 1/64 px, flooring a computed line height."""
    return math.floor(v * 64) / 64


def result_line(font_px: float) -> float:
    return floor64(float(T["resultLineHeight"]) * font_px)


# -- searching ---------------------------------------------------------------------------

def _text_of(value) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    return value if isinstance(value, str) else str(value)


def search_object(term: str, source, search_fields=("id", "title", "description"),
                  ignore_case: bool = True) -> list:
    """The module's local search with `fullTextSearch: 'exact'`: an entry whose field begins
    a word with ``term`` first, then the entries that merely contain it, each entry once."""
    flags = re.IGNORECASE if ignore_case else 0
    begins = re.compile(r"(?:\s|^)" + re.escape(term), flags)
    results: list = []
    exact: list = []

    def add(array: list, result) -> None:
        if not any(result is r for r in results) and not any(result is r for r in exact):
            array.append(result)

    needle = term.lower() if ignore_case else term
    for content in source:
        for field_name in search_fields:
            text = _text_of(content.get(field_name))
            if text is None:
                continue
            text = text.strip()
            if begins.search(text):
                add(results, content)
            elif needle in (text.lower() if ignore_case else text):
                add(exact, content)
    return results + exact


# -- the cascade -------------------------------------------------------------------------

@dataclass
class PromptStyle:
    border_color: QColor
    color: QColor
    background: QColor
    icon_opacity: float


def resolve_prompt(focus: bool = False) -> PromptStyle:
    """`.ui.search > .prompt` and its `:focus`; the icon of an icon input is dimmed until the
    input has focus (input.css). The focused prompt takes input.css's focus colours, not
    search.css's `promptFocus*` (measured: the input's `:focus` rule wins the cascade)."""
    _, border = _border("promptBorder")
    if focus:
        it = _input.TOKENS
        return PromptStyle(colour(it["focusBorderColor"]), colour(it["focusColor"]),
                           colour(it["focusBackground"]), float(it["iconFocusOpacity"]))
    return PromptStyle(border, _c("promptColor"), _c("promptBackground"),
                       float(_input.TOKENS["iconOpacity"]))


@dataclass
class ResultStyle:
    background: QColor
    title_color: QColor
    description_color: QColor


def resolve_result(hover: bool = False, active: bool = False) -> ResultStyle:
    """`.result`, `:hover` (a background), `.active` (comes later: its background and the
    darker title / description win)."""
    bg = QColor(0, 0, 0, 0)
    title, desc = _c("resultTitleColor"), _c("resultDescriptionColor")
    if hover:
        bg = _c("resultHoverBackground")
    if active:
        bg, title, desc = (_c("resultActiveBackground"), _c("resultActiveTitleColor"),
                           _c("resultActiveDescriptionColor"))
    return ResultStyle(bg, title, desc)


# -- the results layout --------------------------------------------------------------------

@dataclass
class Entry:
    """One result as the module renders it."""
    title: str
    description: str | None
    data: dict


@dataclass
class Row:
    """A laid-out block of the results box; ``rect`` is its border box in the results box's
    own coordinates (the box's border is part of the box, so content starts at 1, 1)."""
    kind: str                    # result | category | message
    rect: QRectF
    entry: Entry | None = None
    index: int = -1              # position among the `.result`s (document order)
    border_bottom: bool = False
    name: str | None = None      # category
    name_rect: QRectF | None = None
    results_rect: QRectF | None = None   # the category's results cell
    children: list["Row"] = field(default_factory=list)


@dataclass
class Layout:
    width: float
    height: float
    rows: list[Row]
    results: list[Row]           # every `.result`, document order

    def box(self) -> QRectF:
        return QRectF(0, 0, self.width, self.height)


def _result_height(entry: Entry, border: bool, fpx: float) -> float:
    title = result_line(_len("resultTitleFontSize", fpx))
    desc = result_line(_len("resultDescriptionFontSize", fpx)) if entry.description else 0.0
    margin = length(T["resultTitleMargin"].split()[0], fpx)    # the title's collapsing top margin
    pad = _len("resultVerticalPadding", fpx)
    return 2 * pad + (title + desc + margin) + (1.0 if border else 0.0)


def message_height(fpx: float) -> float:
    pad = _len("messageVerticalPadding", fpx)
    line = css_px(BODY_LINE_HEIGHT)
    return 2 * pad + line + _len("messageDescriptionDistance") + line


def layout_results(entries: list[Entry], kind: str = "standard", fluid_width: float | None = None,
                   fpx: float | None = None) -> Layout:
    """The results box for ``entries`` (empty: the "No Results" message)."""
    fpx = root_px() if fpx is None else fpx
    bw, _ = _border("resultsBorder")
    category = kind == "category"
    width = (_len("categoryResultsWidth", fpx) if category else
             (fluid_width if fluid_width is not None else _len("resultsWidth", fpx)))
    inner = width - 2 * bw
    rows: list[Row] = []
    results: list[Row] = []
    y = bw
    if not entries:
        h = message_height(fpx)
        rows.append(Row("message", QRectF(bw, y, inner, h)))
        return Layout(width, h + 2 * bw, rows, results)
    if not category:
        for i, e in enumerate(entries):
            last = i == len(entries) - 1
            h = _result_height(e, not last, fpx)
            row = Row("result", QRectF(bw, y, inner, h), e, i, border_bottom=not last)
            rows.append(row)
            results.append(row)
            y += h
        return Layout(width, y + bw, rows, results)
    # category: a table, the name column as wide as the widest name plus its padding
    names: dict[str, list[Entry]] = {}
    for e in entries:
        names.setdefault(e.data.get("category", ""), []).append(e)
    pad_x = length(T["categoryNamePadding"].split()[1], fpx)
    name_w = category_name_width(names, inner, fpx)
    left = length(T["categoryResultLeftBorder"].split()[0])
    index = 0
    for name, group in names.items():
        children = []
        cy = y
        for j, e in enumerate(group):
            last = j == len(group) - 1
            h = _result_height(e, not last, fpx)
            row = Row("result", QRectF(bw + name_w + left, cy, inner - name_w - left, h), e,
                      index, border_bottom=not last)
            children.append(row)
            results.append(row)
            cy += h
            index += 1
        row_h = cy - y + 1.0                       # the results cell's own border-bottom
        cat = Row("category", QRectF(bw, y, inner, row_h), name=name, children=children,
                  name_rect=QRectF(bw, y, name_w, row_h),
                  results_rect=QRectF(bw + name_w, y, inner - name_w, row_h))
        rows.append(cat)
        y += row_h
    return Layout(width, y + bw, rows, results)


def category_name_width(names: dict[str, list[Entry]], table_w: float, fpx: float) -> float:
    """The name column's width, which Blink's auto table layout sets: the column's minimum is the
    widest name plus its padding (`nowrap`), its maximum the 100 px `width`; the results cell's
    minimum is its widest word plus the result padding and the left border, its maximum the
    `width: 28em` the descendant rule `.ui.category.search .results` also gives it. With the
    table narrower than the sum of the maxima, each column gets its minimum plus its share of
    the room that is left, in proportion to how far its maximum is above its minimum (measured
    against Chromium for four sets of names: within 0.01 px)."""
    pad_x = length(T["categoryNamePadding"].split()[1], fpx)
    min_n = max(text_width(n, _len("categoryNameFontSize", fpx), 700) for n in names) + 2 * pad_x
    max_n = max(_len("categoryNameWidth", fpx), min_n)
    rpad = _len("resultHorizontalPadding", fpx)
    left = length(T["categoryResultLeftBorder"].split()[0])
    tfs, dfs = _len("resultTitleFontSize", fpx), _len("resultDescriptionFontSize", fpx)
    word = 0.0
    for group in names.values():
        for e in group:
            for w in e.title.split():
                word = max(word, text_width(w, tfs, 700))
            for w in (e.description or "").split():
                word = max(word, text_width(w, dfs, 400))
    min_r = left + 2 * rpad + word
    max_r = _len("categoryResultsWidth", fpx)
    room, span = table_w - min_n - min_r, max_n + max_r - min_n - min_r
    if span <= 0 or room <= 0:
        return min_n
    return min_n + (max_n - min_n) * min(1.0, room / span)


def entries_for(results: list[dict]) -> list[Entry]:
    return [Entry(str(r.get("title", "")), r.get("description"), r) for r in results]


# -- the results box --------------------------------------------------------------------------

class _Results(QWidget):
    """The `.results` box: a child of the window so it can overlap what is below, painted
    inside ``PAINT_OUTSET`` px of room for its shadow."""

    owner = Weak()

    def __init__(self, owner: "Search"):
        super().__init__(owner.window())
        self.owner = owner
        self.layout_: Layout | None = None
        self.hover = -1
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()

    def set_layout(self, layout: Layout) -> None:
        self.layout_ = layout
        self.hover = -1
        o = PAINT_OUTSET
        self.resize(round(layout.width + 2 * o), round(layout.height + 2 * o))
        self.update()

    def box(self) -> QRectF:
        o = float(PAINT_OUTSET)
        w, h = (self.layout_.width, self.layout_.height) if self.layout_ else (0, 0)
        return QRectF(o, o, w, h)

    def row_at(self, pos: QPointF) -> int:
        if self.layout_ is None:
            return -1
        p = pos - self.box().topLeft()
        for r in self.layout_.results:
            if r.rect.contains(p):
                return r.index
        return -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        i = self.row_at(event.position())
        if i != self.hover:
            self.hover = i
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.hover = -1
        self.update()
        super().leaveEvent(event)

    @holds_window
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.owner._results_pressed()
            self._pressed = self.row_at(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            i = self.row_at(event.position())
            self.owner._results_released()
            if i >= 0 and i == getattr(self, "_pressed", -2):
                self.owner._result_clicked(i)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        if self.layout_ is None or self.owner is None:
            return
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        self.owner._paint_results(p, self)
        p.end()


# -- the widget ----------------------------------------------------------------------------------

class _FocusWatch(Watch):
    """Focus, key and text events of the prompt's editor."""

    TYPES = FOCUS | {QEvent.Type.KeyPress, QEvent.Type.MouseButtonRelease}

    def act(self, owner, obj, event) -> bool | None:
        t = event.type()
        let_go_after_event(owner)             # (a focus event and a key can start a query, too)
        if t == QEvent.Type.FocusIn:
            owner._prompt_focus()
        elif t == QEvent.Type.FocusOut:
            owner._prompt_blur(event.reason())
        elif t == QEvent.Type.KeyPress:
            return owner._key(event)
        else:
            owner.clicked.emit()


class Search(BoxWidget):
    """`.ui.search`: ``source`` is a list of dicts with ``title`` and optionally
    ``description`` and ``category``."""

    selected = Signal(dict)     # onSelect: the result chosen
    clicked = Signal()          # a click on the prompt
    queried = Signal(str)       # onSearchQuery

    def __init__(self, source, kind: str = "standard", fluid: bool = False,
                 loading: bool = False, width: float = 388.0, placeholder: str = "Search...",
                 max_results: int = 7, min_characters: int = 1, search_delay: int = 200,
                 search_on_focus: bool = True, hide_delay: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        if kind not in ("standard", "category"):
            raise ValueError(f"unknown search type {kind!r}")
        self._source = list(source)
        self._kind, self._fluid, self._loading = kind, fluid, loading
        self._width = float(width)
        self._max, self._min = max_results, min_characters
        self._delay, self._on_focus, self._hide_delay = search_delay, search_on_focus, hide_delay
        self._focus = False
        self._dismissed = False       # `resultsDismissed`: Escape pressed since the last blur
        self._results_clicked = False
        self._cache: OrderedDict[str, tuple[list[Entry], bool]] = OrderedDict()
        self._entries: list[Entry] = []
        self._empty = False
        self._active = -1
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(guard(self, self._timer_fired))
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(guard(self, self.hide_results))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMouseTracking(True)
        self.field = LineEditor(self)
        self.field.setFrame(False)
        self.field.setFont(font(length(T["emSize"]), 400))
        self.field.setPlaceholderText(placeholder)
        self.field.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setFocusProxy(self.field)
        self.field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.field.installEventFilter(_FocusWatch(self))
        self.field.textEdited.connect(self._input)
        self._panel = _Results(self)
        self._scale = _transition.Transition(self._panel, "hidden", timing_name="search.results")
        self._scale._origin_override = weakly(self._results_origin)
        s = resolve_prompt()
        self._border = Track(self, "border-color", s.border_color,
                             timing("search.border-color", ms(T["defaultDuration"]),
                                    T["defaultEasing"]), self.update)
        self._icon = Track(self, "opacity", s.icon_opacity,
                           timing("search.icon", ms(TRANSITIONS["icon"][0]["duration"]),
                                  T["defaultEasing"]), self.update)
        self._spin = Endless(self, timing("search.loading", SPIN["duration_ms"], SPIN["easing"]),
                             self.update)
        if loading:
            self._spin.start()
        self._apply()
        self.resize(self.sizeHint())

    # -- API ----------------------------------------------------------------------------
    def value(self) -> str:
        return self.field.text()

    def set_value(self, value: str) -> None:
        """`$prompt.val(...)`: no `input` event, so no query."""
        self.field.setText(value)

    def underMouse(self) -> bool:  # noqa: N802 - the results box is part of the search (DOM child)
        return super().underMouse() or (self._panel.isVisible() and self._panel.underMouse())

    def set_loading(self, on: bool = True) -> None:
        """The `loading` class: the ring replaces the icon's glyph and turns."""
        self._loading = on
        if on:
            self._spin.start()
        else:
            self._spin.stop()
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        self._spin.off_screen(False)
        super().showEvent(event)

    @while_alive
    def hideEvent(self, event) -> None:  # noqa: N802
        self._spin.off_screen(True)
        super().hideEvent(event)

    def is_loading(self) -> bool:
        return self._loading

    def focus_prompt(self) -> None:
        self.field.setFocus(Qt.FocusReason.OtherFocusReason)

    def is_visible_results(self) -> bool:
        """`$results.is(':visible')`: displayed, also while it animates in or out."""
        return not self._panel.isHidden()

    def is_animating(self) -> bool:
        return self._scale.is_animating()

    def is_focused(self) -> bool:
        return self.field.hasFocus()

    def has_focus_class(self) -> bool:
        return self._focus

    def active_index(self) -> int:
        return self._active

    def result_count(self) -> int:
        return 0 if self._empty else len(self._entries)

    def category_active(self) -> list[str]:
        """The categories the module marked `.active` (those holding the active result)."""
        if self._kind != "category" or self._active < 0:
            return []
        return [self._entries[self._active].data.get("category", "")]

    def message_shown(self) -> bool:
        return self._empty

    def results_tracks(self) -> list:
        return [a for a in self._scale.animations()]

    def tracks(self) -> list:
        return [self._border.anim, self._icon.anim, *self._scale.animations()]

    # -- the module ---------------------------------------------------------------------------
    def _input(self, _text: str) -> None:
        if self._delay:
            self._timer.start(self._delay)
        else:
            self.query()

    def _timer_fired(self) -> None:
        if self.is_focused():
            self.query()

    def _has_minimum(self) -> bool:
        return len(self.value()) >= self._min

    def query(self, callback=None) -> None:
        term = self.value()
        if self._has_minimum():
            cached = self._cache.get(term)
            if cached is not None:
                self._cache.move_to_end(term)
                self._entries, self._empty = cached
            else:
                self._entries, self._empty = self._search(term)
                self._cache[term] = (self._entries, self._empty)
                if len(self._cache) > _CACHE_TERMS:
                    self._cache.popitem(last=False)
            self._add_results()
            self.queried.emit(term)
        else:
            self.hide_results()
        if callback:
            callback()

    def _search(self, term: str) -> tuple[list[Entry], bool]:
        found = search_object(term, self._source)
        if self._max > 0:
            found = found[:self._max]
        if self._kind == "category":
            found = [r for r in found if r.get("category")]
            by: dict[str, list[dict]] = {}
            for r in found:
                by.setdefault(r["category"], []).append(r)
            found = [r for rs in by.values() for r in rs]
        return entries_for(found), not found

    def _add_results(self) -> None:
        """`addResults(html)`: the box is rebuilt (the active mark is gone) and shown."""
        self._active = -1
        entries = [] if self._empty else self._entries
        self._panel.set_layout(layout_results(entries, self._kind, self._fluid_width()))
        self._place_panel()
        self.show_results()

    def _fluid_width(self) -> float | None:
        return self.box_rect().width() if self._fluid else None

    def show_results(self) -> None:
        if self._dismissed:
            return
        if not self.is_visible_results() and self._panel.layout_ is not None:
            self._scale.animate("scale in", SCALE["duration_ms"])

    def hide_results(self) -> None:
        if self.is_visible_results():
            self._scale.animate("scale out", SCALE["duration_ms"])

    def _can_show(self) -> bool:
        return self.is_focused() and not self.is_visible_results() and bool(self._panel.layout_)

    def _results_origin(self) -> tuple[float, float]:
        """`transform-origin: center top` of the box (the widget is the box plus its shadow room)."""
        b = self._panel.box()
        return b.center().x(), b.top()

    # -- focus ------------------------------------------------------------------------------------
    def _prompt_focus(self) -> None:
        self._focus = True
        self._restyle()
        if self._on_focus and self._has_minimum():
            self.query(lambda: self.show_results() if self._can_show() else None)

    def _prompt_blur(self, reason) -> None:
        if reason in (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason):
            return   # the page lost focus, not the prompt (`document.activeElement === this`)
        self._dismissed = False
        self._restyle()
        if self._results_clicked:
            return   # the click that follows decides (the result's own handler hides the box)
        self._timer.stop()
        self._focus = False
        self._hide_timer.start(self._hide_delay)

    def _results_pressed(self) -> None:
        self._results_clicked = True
        if self.is_focused():   # a press on a non-focusable element blurs the active one
            self.field.clearFocus()

    def _results_released(self) -> None:
        self._results_clicked = False

    # -- keys -------------------------------------------------------------------------------------
    def _key(self, event) -> bool:
        key = event.key()
        visible = self.is_visible_results()
        if key == Qt.Key.Key_Escape:
            if not visible:
                self.field.clearFocus()
            else:
                self.hide_results()
            self._dismissed = True
            return True
        if visible:
            n = len(self._panel.layout_.results) if (self._panel.layout_ and not self._empty) else 0
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._active >= 0:
                    self._result_clicked(self._active)
                    return True
            elif key == Qt.Key.Key_Up and self._active >= 0:
                self._active = max(self._active - 1, 0)
                self._panel.update()
                return True
            elif key == Qt.Key.Key_Down:
                self._active = self._active if self._active + 1 >= n else self._active + 1
                self._panel.update()
                return True
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.query()
        return False

    def _result_clicked(self, i: int) -> None:
        """`event.result.click`: onSelect, hide the box, put the title in the prompt."""
        if self._empty or not 0 <= i < len(self._entries):
            return
        entry = self._entries[i]
        old = self.value()
        self.selected.emit(entry.data)
        self.hide_results()
        if entry.title and self.value() == old:
            self.set_value(entry.title)

    # -- state --------------------------------------------------------------------------------------
    def state(self) -> str:
        if self._loading:
            return "loading"
        if self.is_visible_results():
            if self._panel.hover >= 0:
                return f"open-hover-{self._panel.hover + 1}"
            if self._active >= 0:
                return f"open-active-{self._active + 1}"
            return "open-focus" if self.is_focused() else "open"
        return "focus" if self.is_focused() else "default"

    def style_now(self) -> PromptStyle:
        s = resolve_prompt(self.is_focused())
        return PromptStyle(self._border.value, s.color, s.background, self._icon.value)

    def _restyle(self) -> None:
        s = resolve_prompt(self.is_focused())
        self._border.retarget(s.border_color)
        self._icon.retarget(s.icon_opacity)
        self._apply()
        self.update()

    def _apply(self) -> None:
        s = resolve_prompt(self.is_focused())
        from PySide6.QtGui import QPalette
        placeholder = QColor(191, 191, 191)
        # (a new sheet sets the palette: so before it)
        _neutralise(self.field, (resolve_prompt(False).color, placeholder),
                    (resolve_prompt(True).color, placeholder))
        pal = self.field.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                      QPalette.ColorGroup.Disabled):
            pal.setColor(group, QPalette.ColorRole.Text, s.color)
            pal.setColor(group, QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
            pal.setColor(group, QPalette.ColorRole.Window, QColor(0, 0, 0, 0))
            pal.setColor(group, QPalette.ColorRole.PlaceholderText, placeholder)
        self.field.setPalette(pal)
        self._place_field()

    # -- geometry ---------------------------------------------------------------------------------
    def font_px(self) -> float:
        return _len("emSize")

    def prompt_padding(self) -> tuple[float, float, float, float]:
        """`.ui.search > .prompt` (search.css) with the icon input's right padding (input.css,
        `!important`)."""
        t = length(T["promptPadding"].split()[0])
        return t, length(_input.TOKENS["iconWidth"]), t, length(T["promptHorizontalPadding"])

    def prompt_size(self) -> tuple[float, float]:
        t, r, b, left = self.prompt_padding()
        line = length(_input.TOKENS["lineHeight"])
        h = 2 + t + line + b
        if self._fluid:
            return self.box_rect().width(), h
        w = 2 + left + _input.intrinsic_width(self.font_px()) + r
        return w, h

    def prompt_rect(self) -> QRectF:
        b = self.box_rect()
        w, h = self.prompt_size()
        return QRectF(b.x(), b.y(), w, h)

    def icon_rect(self) -> QRectF:
        pr, iw = self.prompt_rect(), length(_input.TOKENS["iconWidth"])
        return QRectF(pr.right() - iw, pr.top(), iw, pr.height())

    def text_rect(self) -> QRectF:
        pr = self.prompt_rect()
        t, r, b, left = self.prompt_padding()
        line = length(_input.TOKENS["lineHeight"])
        return QRectF(pr.left() + 1 + left, pr.top() + 1 + t, pr.width() - 2 - left - r, line)

    def ring_rect(self, back: bool = True) -> QRectF:
        """The loading ring: `top: 50%; left: 50%; margin: -0.643em`, 1.286em square, at the icon's
        own 1em font."""
        ir, f = self.icon_rect(), self.font_px()
        s = RING_SIZE_EM * f
        return QRectF(ir.center().x() - s / 2, ir.center().y() - s / 2, s, s)

    def spin_angle(self) -> float:
        return 360.0 * self._spin.currentValue() if self._spin.currentValue() is not None else 0.0

    def spin_css(self) -> str:
        a = math.radians(self.spin_angle())
        c, s = round(math.cos(a), 6) + 0.0, round(math.sin(a), 6) + 0.0
        return f"matrix({c:g}, {s:g}, {-s + 0.0:g}, {c:g}, 0, 0)"

    def box_rect(self) -> QRectF:
        return QRectF(0.0, 0.0, self._width, self.prompt_size_height())

    def prompt_size_height(self) -> float:
        t, _, b, _ = self.prompt_padding()
        return 2 + t + length(_input.TOKENS["lineHeight"]) + b

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(round(self._width), round(self.prompt_size_height()))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_field()
        self._place_panel()

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        self._place_panel()

    def _place_field(self) -> None:
        tr = self.text_rect()
        self.field.setGeometry(round(tr.left()) - 2, round(tr.top()) - 1,
                               round(tr.width()) + 4, round(tr.height()) + 2)

    def results_box(self) -> QRectF:
        """The results box's border box in this widget's coordinates: `top: 100%` plus
        `margin-top: 0.5em`, `left: 0`."""
        b = self.box_rect()
        lay = self._panel.layout_
        w, h = (lay.width, lay.height) if lay else (0.0, 0.0)
        return QRectF(b.x(), b.bottom() + _len("resultsDistance"), w, h)

    def _place_panel(self) -> None:
        if self._panel.layout_ is None:
            return
        if self._panel.parentWidget() is not self.window():
            self._panel.setParent(self.window())
        rb, o = self.results_box(), PAINT_OUTSET
        top_left = self.mapTo(self.window(), rb.topLeft().toPoint())
        self._panel.setGeometry(top_left.x() - o, top_left.y() - o,
                                round(rb.width() + 2 * o), round(rb.height() + 2 * o))
        self._panel.raise_()

    def result_rect(self, i: int) -> QRectF:
        """Result ``i``'s border box in this widget's coordinates."""
        r = self._panel.layout_.results[i].rect
        rb = self.results_box()
        return r.translated(rb.topLeft())

    def part_rect(self, part: str) -> QRectF:
        if part == "root":
            return self.box_rect()
        if part == "results":
            return self.results_box()
        raise KeyError(part)

    # -- painting -----------------------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.style_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        pr = self.prompt_rect()
        t, r, b, left = self.prompt_padding()
        box = Box(background=s.background, color=s.color, padding=(t, r, b, left),
                  border_width=(1.0,) * 4, border_color=s.border_color,
                  radius=min(pr.height() / 2.0, pr.width() / 2.0), font_px=self.font_px())
        paint_box(p, snap(pr), box)
        ir = self.icon_rect()
        if self._loading:
            # the ring is the icon's `::before` / `::after`, so the icon's own opacity
            # (`.ui.icon.input > i.icon`: 0.5, 1 while the prompt has focus) covers it too
            p.setOpacity(self._icon.value)
            self._paint_ring(p, ir)
            p.setOpacity(1.0)
        else:
            size = round(self.font_px())
            img = _icon.render("search", size, _c("promptColor"))
            p.setOpacity(self._icon.value)
            p.drawImage(QPointF(round(ir.center().x() - size / 2), round(ir.center().y() - size / 2)),
                        img)
            p.setOpacity(1.0)
        p.end()

    def ring_width(self) -> float:
        return float(math.floor(RING_BORDER_EM * self.font_px()))

    def _paint_ring(self, p: QPainter, ir: QRectF) -> None:
        """`::before`: a faint full ring; `::after`: the same ring with only its top border
        coloured (the text colour), turning with the `loader` animation, so one 90 degree arc."""
        r, w = self.ring_rect(), self.ring_width()
        ring = QPainterPath()
        ring.addEllipse(r)
        ring.addEllipse(r.adjusted(w, w, -w, -w))
        p.fillPath(ring, colour(RING_BACK))
        c, reach = r.center(), r.width()
        a = math.radians(self.spin_angle())
        wedge = QPainterPath()
        wedge.moveTo(c)
        for deg in (-135.0, -45.0):    # the top side of the border box, between its diagonals
            ang = math.radians(deg) + a
            wedge.lineTo(c.x() + reach * math.cos(ang), c.y() + reach * math.sin(ang))
        wedge.closeSubpath()
        p.fillPath(ring.intersected(wedge), _c("promptColor"))

    def _paint_results(self, p: QPainter, panel: _Results) -> None:
        lay = panel.layout_
        o = float(PAINT_OUTSET)
        bw, bc = _border("resultsBorder")
        radius = _len("resultsBorderRadius")
        box = Box(background=_c("resultsBackground"), color=_c("resultTextColor"),
                  border_width=(bw,) * 4, border_color=bc, radius=radius,
                  shadows=_shadows("resultsBoxShadow"), font_px=self.font_px())
        outer = snap(QRectF(o, o, lay.width, lay.height))
        paint_box(p, outer, box)
        p.save()
        clip = QPainterPath()
        inner = outer.adjusted(bw, bw, -bw, -bw)
        clip.addRoundedRect(inner, radius - bw, radius - bw)
        p.setClipPath(clip)
        fpx = self.font_px()
        exposed = exposed_now()
        for row in lay.rows:
            rect = row.rect.translated(o, o)
            if not exposed.meets(QRectF(0.0, rect.y(), panel.width(), rect.height()), fpx):
                continue
            if row.kind == "message":
                self._paint_message(p, rect, fpx)
            elif row.kind == "category":
                self._paint_category(p, row, o, panel)
            else:
                self._paint_result(p, row, o, panel)
        p.restore()

    def _result_style(self, row: Row, panel: _Results) -> ResultStyle:
        return resolve_result(panel.hover == row.index, self._active == row.index)

    def _paint_result(self, p: QPainter, row: Row, o: float, panel: _Results) -> None:
        rect = row.rect.translated(o, o)
        s = self._result_style(row, panel)
        r = snap(rect)
        p.fillRect(r, s.background)
        fpx = self.font_px()
        pad_x, pad_y = _len("resultHorizontalPadding", fpx), _len("resultVerticalPadding", fpx)
        margin = length(T["resultTitleMargin"].split()[0], fpx)
        top = rect.y() + pad_y + margin
        tfs = _len("resultTitleFontSize", fpx)
        tl = result_line(tfs)
        p.setFont(font(tfs, 700))
        p.setPen(s.title_color)
        draw_text(p, QPointF(rect.x() + pad_x, baseline(top, tl, tfs, 700)), row.entry.title)
        if row.entry.description:
            dfs = _len("resultDescriptionFontSize", fpx)
            dl = result_line(dfs)
            p.setFont(font(dfs, 400))
            p.setPen(s.description_color)
            draw_text(p, QPointF(rect.x() + pad_x, baseline(top + tl, dl, dfs, 400)),
                         row.entry.description)
        if row.border_bottom:
            _, dc = _border("resultDivider")
            p.fillRect(QRectF(r.x(), r.bottom() - 1, r.width(), 1), dc)

    def _paint_category(self, p: QPainter, row: Row, o: float, panel: _Results) -> None:
        rect = row.rect.translated(o, o)
        p.fillRect(snap(rect), _c("categoryBackground"))
        rc = row.results_rect.translated(o, o)
        left = length(T["categoryResultLeftBorder"].split()[0])
        p.fillRect(snap(QRectF(rc.x(), rc.y(), rc.width(), rc.height())), _c("categoryResultBackground"))
        lc = colour(T["categoryResultLeftBorder"].split(" ", 2)[2])
        p.fillRect(QRectF(snap(rc).x(), snap(rc).y(), left, snap(rc).height()), lc)
        _, dc = _border("categoryDivider")
        for cell in (row.name_rect.translated(o, o), rc):
            c = snap(cell)
            p.fillRect(QRectF(c.x(), c.bottom() - 1, c.width(), 1), dc)
        for child in row.children:
            self._paint_result(p, child, o, panel)
        fpx = self.font_px()
        nfs = _len("categoryNameFontSize", fpx)
        active = self._active >= 0 and self._entries[self._active].data.get("category") == row.name
        first = row.children[0]
        pad_y = _len("resultVerticalPadding", fpx)
        margin = length(T["resultTitleMargin"].split()[0], fpx)
        title_top = first.rect.y() + o + pad_y + margin
        tl = result_line(_len("resultTitleFontSize", fpx))
        # the name cell's baseline is the row's: the first result's first line
        y = baseline(title_top, tl, _len("resultTitleFontSize", fpx), 700)
        p.setFont(font(nfs, 700))
        p.setPen(_c("categoryNameActiveColor") if active else _c("categoryNameColor"))
        pad_x = length(T["categoryNamePadding"].split()[1], fpx)
        draw_text(p, QPointF(row.name_rect.x() + o + pad_x, y), row.name)

    def _paint_message(self, p: QPainter, rect: QRectF, fpx: float) -> None:
        pad_x, pad_y = _len("messageHorizontalPadding", fpx), _len("messageVerticalPadding", fpx)
        hfs = _len("messageHeaderFontSize")
        p.setFont(font(hfs, 700))
        p.setPen(_c("messageHeaderColor"))
        draw_text(p, QPointF(rect.x() + pad_x,
                             baseline(rect.y() + pad_y, css_px(BODY_LINE_HEIGHT), hfs, 700)),
                  EMPTY_HEADER)
        dfs = _len("messageDescriptionFontSize", fpx)
        p.setFont(font(dfs, 400))
        p.setPen(_c("messageDescriptionColor"))
        top = rect.y() + pad_y + css_px(BODY_LINE_HEIGHT) + _len("messageDescriptionDistance")
        draw_text(p, QPointF(rect.x() + pad_x, baseline(top, css_px(BODY_LINE_HEIGHT), dfs, 400)),
                     EMPTY_TEXT)


# -- what the harness reads ---------------------------------------------------------------------------

def declared_transitions(widget: Search) -> list[dict]:
    live = {("prompt", "border-color"): widget._border, ("icon", "opacity"): widget._icon}
    out = []
    for part, specs in TRANSITIONS.items():
        for spec in specs:
            track = live.get((part, spec["property"]))
            if track is not None:
                curve, duration = track.anim.easingCurve(), float(track.anim.duration())
            else:
                curve = easing_curve(T.get(spec["easing"], spec["easing"]))
                duration = float(round(ms(T.get(spec["duration"], spec["duration"]))))
            out.append({"part": part, "property": spec["property"], "duration_ms": duration,
                        "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                        "bezier": bezier_of(curve)})
    return out


def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Search) -> dict:
    """Root style, the prompt, the icon (or the loading ring), and the results box with
    every result's box, title and description while the box is displayed."""
    s = widget.style_now()
    pr = widget.prompt_rect()
    t, r, b, left = widget.prompt_padding()
    box = Box(background=s.background, color=s.color, padding=(t, r, b, left),
              border_width=(1.0,) * 4, border_color=s.border_color, radius=7000.0,
              font_px=widget.font_px())
    root = {"backgroundColor": "rgba(0, 0, 0, 0)", "color": css_colour(_c("promptColor")),
            "boxShadow": "none", "borderTopLeftRadius": "0px", "paddingTop": "0px",
            "paddingRight": "0px", "paddingBottom": "0px", "paddingLeft": "0px",
            "fontSize": fmt_px(widget.font_px()), "fontWeight": "400", "opacity": "1"}
    parts = {"prompt": {"rect": _rect(pr), "style": {
        **box.part_css(), "boxShadow": "none",
        "borderTopLeftRadius": "7000px", "borderTopRightRadius": "7000px",
        "borderBottomWidth": "1px"}}}
    ir = widget.icon_rect()
    # `.ui.icon.input > i.icon { border-radius: 0 0.28571429rem 0.28571429rem 0 }` (input.css)
    parts["icon"] = {"rect": _rect(ir), "style": plain_part({
        "color": css_colour(_c("promptColor")), "opacity": f"{s.icon_opacity:g}",
        "borderTopRightRadius": fmt_px(_len("resultsBorderRadius"))})}
    if widget._loading:
        rr, w = widget.ring_rect(), fmt_px(widget.ring_width())
        size = fmt_px(rr.width())
        parts["ring-back"] = {"style": plain_part({
            "color": css_colour(_c("promptColor")), "borderTopWidth": w,
            "borderTopColor": RING_BACK_CSS, "borderTopLeftRadius": "7000px",
            "borderTopRightRadius": "7000px", "width": size, "height": size})}
        parts["ring"] = {"style": plain_part({
            "color": css_colour(_c("promptColor")), "borderTopWidth": w,
            "borderTopColor": css_colour(_c("promptColor")), "borderTopLeftRadius": "7000px",
            "borderTopRightRadius": "7000px", "width": size, "height": size,
            "transform": widget.spin_css()})}
    if widget.is_visible_results() and widget._panel.layout_ is not None:
        _measure_results(widget, parts)
    return {"style": root, "parts": parts, "box": _rect(widget.box_rect())}



def _measure_results(widget: Search, parts: dict) -> None:
    lay = widget._panel.layout_
    rb = widget.results_box()
    bw, bc = _border("resultsBorder")
    r = _len("resultsBorderRadius")
    category = widget._kind == "category"
    # the box's declared transform / opacity while the scale animation runs
    opacity, _ = widget._scale.values()
    parts["results"] = {"rect": _rect(rb), "style": plain_part({
        "color": css_colour(_c("resultTextColor")),
        "backgroundColor": css_colour(_c("resultsBackground")),
        "borderTopWidth": fmt_px(bw), "borderTopColor": css_colour(bc),
        "borderRightWidth": fmt_px(bw), "borderBottomWidth": fmt_px(bw),
        "borderLeftWidth": fmt_px(bw), "borderRightColor": css_colour(bc),
        "borderBottomColor": css_colour(bc), "borderLeftColor": css_colour(bc),
        "borderTopLeftRadius": fmt_px(r), "borderTopRightRadius": fmt_px(r),
        "borderBottomLeftRadius": fmt_px(r), "borderBottomRightRadius": fmt_px(r),
        "boxShadow": ", ".join(sh.css() for sh in _shadows("resultsBoxShadow")),
        "opacity": f"{round(opacity, 4):g}", "transform": widget._scale.css_transform()})}
    fpx = widget.font_px()
    pad_x, pad_y = _len("resultHorizontalPadding", fpx), _len("resultVerticalPadding", fpx)
    margin = length(T["resultTitleMargin"].split()[0], fpx)
    pads = {"paddingTop": fmt_px(pad_y), "paddingRight": fmt_px(pad_x),
            "paddingBottom": fmt_px(pad_y), "paddingLeft": fmt_px(pad_x)}
    _, dc = _border("resultDivider")
    prefix = "c" if category else ""
    # `.results > :first-child` rounds the box's own first child (a result, a category, the message)
    for row in lay.results:
        n = row.index + 1
        st = widget._result_style(row, widget._panel)
        rect = row.rect.translated(rb.topLeft())
        top_r = fmt_px(r) if row.index == 0 and len(lay.results) > 1 and not category else "0px"
        parts[f"{prefix}r{n}"] = {"rect": _rect(rect), "style": plain_part({
            "color": css_colour(_c("resultTextColor")),
            "backgroundColor": css_colour(st.background),
            "borderTopLeftRadius": top_r, "borderTopRightRadius": top_r,
            "borderBottomWidth": "1px" if row.border_bottom else "0px",
            "borderBottomColor": css_colour(dc if row.border_bottom else _c("resultTextColor")),
            **pads})}
        tfs = _len("resultTitleFontSize", fpx)
        tl = result_line(tfs)
        tr = QRectF(rect.x() + pad_x, rect.y() + pad_y + margin, rect.width() - 2 * pad_x, tl)
        parts[f"{prefix}t{n}"] = {"rect": _rect(tr), "style": plain_part({
            "color": css_colour(st.title_color), "fontSize": fmt_px(tfs), "fontWeight": "700"})}
        if row.entry.description:
            dfs = _len("resultDescriptionFontSize", fpx)
            dr = QRectF(tr.x(), tr.bottom(), tr.width(), result_line(dfs))
            parts[f"{prefix}d{n}"] = {"rect": _rect(dr), "style": plain_part({
                "color": css_colour(st.description_color), "fontSize": fmt_px(dfs),
                "fontWeight": "400"})}
    for k, row in enumerate(lay.rows):
        n = k + 1
        if row.kind == "category":
            top_r = fmt_px(r) if k == 0 and len(lay.rows) > 1 else "0px"
            parts[f"c{n}"] = {"rect": _rect(row.rect.translated(rb.topLeft())),
                              "style": plain_part({
                                  "color": css_colour(_c("resultTextColor")),
                                  "backgroundColor": css_colour(_c("categoryBackground")),
                                  "borderTopLeftRadius": top_r, "borderTopRightRadius": top_r})}
            active = (widget._active >= 0
                      and widget._entries[widget._active].data.get("category") == row.name)
            name_pad = T["categoryNamePadding"].split()
            py, px = length(name_pad[0], fpx), length(name_pad[1], fpx)
            parts[f"n{n}"] = {"rect": _rect(row.name_rect.translated(rb.topLeft())),
                              "style": plain_part({
                                  "color": css_colour(_c("categoryNameActiveColor") if active
                                                      else _c("categoryNameColor")),
                                  "fontSize": fmt_px(fpx), "fontWeight": "700",
                                  "paddingTop": fmt_px(py), "paddingRight": fmt_px(px),
                                  "paddingBottom": fmt_px(py), "paddingLeft": fmt_px(px)})}
        elif row.kind == "message":
            rect = row.rect.translated(rb.topLeft())
            parts["message"] = {"rect": _rect(rect), "style": plain_part({
                "color": css_colour(_c("messageDescriptionColor"))})}

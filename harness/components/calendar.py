# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.calendar` (Fomantic's calendar module).

Every specimen is a ``.ui.calendar``. Seven are *inline* (`inline: true`, ``type: 'date'`` or
``'datetime'``, today pinned to 6 December 2026 in both the browser and Qt, the selected date
15 December 2026): the day view, one with `minDate` / `maxDate`, the month and year views, the
hour and minute views of a `datetime` calendar and an hour view with the 24-hour
``cellTime: 'HH:mm'``. The eighth is a *popup* calendar on an `.ui.input`: ``closed`` and
``open`` (clicked: the input has the focus, so the popup is `active` and the focused cell has its
ring). The calendar is the specimen root; its table, header, weekday row, chevron icons, a few
cells, and in the popup specimen the input and the `.ui.popup`, are parts.

The reference page's ``Date`` constructor returns the pinned moment when called without
arguments (`today`, and the `new Date()` fallbacks), so the comparison is deterministic.
Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import QPoint, QPointF, QRectF, Signal

from fomantic_qt import calendar as _cal
from fomantic_qt import popup as _popup
from fomantic_qt._box import Box, plain_part
from fomantic_qt._css import css_colour, fmt_px
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)
from harness.components.input import FIELD_PROPS
from harness.components.input import COMPONENT as _INPUT

PAD = 16
CELL = 290
TODAY = datetime(2026, 12, 6, 10, 30)
SELECTED = datetime(2026, 12, 15)
POPUP_W, POPUP_H = 280, 340
INPUT_W, INPUT_H = 201, 38
POPUP_TOP = 48.0                  # the input's 38 px + the popup's 10 px distance


@dataclass(frozen=True)
class Scene:
    id: str
    kind: str                      # inline | popup
    type: str                      # the module's `type`
    mode: str                      # the mode the scene shows
    js: str = ""                   # extra settings (JavaScript object members)
    extra: dict | None = None      # the same, for the Qt Options


SCENES = (
    Scene("cal-day", "inline", "date", "day"),
    Scene("cal-limits", "inline", "date", "day",
          "minDate: new Date(2026, 11, 3), maxDate: new Date(2026, 11, 26)",
          {"min_date": datetime(2026, 12, 3), "max_date": datetime(2026, 12, 26)}),
    Scene("cal-month", "inline", "date", "month", "startMode: 'month'", {"start_mode": "month"}),
    Scene("cal-year", "inline", "date", "year", "startMode: 'year'", {"start_mode": "year"}),
    Scene("cal-hour", "inline", "datetime", "hour", "startMode: 'hour'", {"start_mode": "hour"}),
    Scene("cal-minute", "inline", "datetime", "minute", "startMode: 'minute'",
          {"start_mode": "minute"}),
    Scene("cal-hour24", "inline", "datetime", "hour",
          "startMode: 'hour', formatter: {cellTime: 'HH:mm'}",
          {"start_mode": "hour", "cell_time": "HH:mm"}),
    Scene("cal-popup", "popup", "date", "day"),
)
SELECTED_TIME = {"datetime": datetime(2026, 12, 15, 14, 30)}

MARKUP = '<div class="ui calendar"><div class="ui input"><input type="text"></div></div>'

# the grid's cells that exist in each scene: (row, col) of an active, a normal, a disabled cell
_GEO = {
    "cal-day": {"active": (2, 2), "plain": (3, 3), "today": (1, 0), "disabled": (0, 0)},
    "cal-limits": {"active": (2, 2), "plain": (3, 3), "today": (1, 0), "disabled": (0, 2)},
    "cal-month": {"active": (3, 2), "plain": (1, 1), "disabled": None},
    "cal-year": {"active": (1, 2), "plain": (0, 0), "disabled": None},
    "cal-hour": {"active": (3, 2), "plain": (0, 0), "disabled": None},
    "cal-minute": {"active": (2, 0), "plain": (0, 1), "disabled": None},
    "cal-hour24": {"active": (3, 2), "plain": (0, 0), "disabled": None},
    "cal-popup": {"active": (2, 2), "plain": (3, 3), "today": (1, 0), "disabled": (0, 0)},
}

TOKEN_NAMES = (
    ("focusBoxShadow", "shadow"), ("focusInvertedBoxShadow", "shadow"),
    ("todayFontWeight", "weight"), ("rangeBackground", "colour"), ("rangeTextColor", "colour"),
    ("rangeBoxShadow", "text"), ("rangeInvertedBackground", "colour"),
    ("rangeInvertedTextColor", "colour"), ("rangeInvertedBoxShadow", "text"),
    ("invertedArrowBackground", "colour"), ("adjacentTextColor", "colour"),
    ("adjacentBackground", "colour"), ("adjacentInvertedTextColor", "colour"),
    ("adjacentInvertedBackground", "colour"), ("multiMonthMargin", "length"),
    ("multiMonthPadding", "length"), ("cellPadding", "length"),
    ("cellLeftRightPadding", "length"), ("cellHeaderTopPadding", "length"),
    ("cellHeaderBottomPadding", "length"), ("widthPrevNext", "percent"),
    ("widthYearMonthMinute", "length"), ("widthDay", "length"), ("widthDayAndWeek", "length"),
    ("widthHour", "length"),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in TOKEN_NAMES)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        old = _cal.TOKENS[name]
        _cal.TOKENS[name] = value
        return f"calendar.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _row_height() -> str:
    _cal.ROW_NEXT = 36.0
    return "calendar.ROW_NEXT: 35 -> 36 (every body row is taller)"


def _wrong_first_day_header() -> str:
    """A cascade bug no token reveals: today's cell is not bold."""
    original = _cal.cell_style

    def cell_style(cell):
        bg, fg, w = original(cell)
        return bg, fg, 400
    _cal.cell_style = cell_style
    return "calendar.cell_style: today is not bold"


def _adjacent_selectable() -> str:
    original = _cal.CalendarModel.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        self.o.select_adjacent_days = True
    _cal.CalendarModel.__init__ = init
    return "CalendarModel: select_adjacent_days is on (the days of the other months are enabled)"


def _drop_range_check() -> str:
    _cal.CalendarModel.is_date_in_range = lambda self, d, mode: d is not None
    return "CalendarModel.is_date_in_range: minDate / maxDate are ignored"


def _click_does_not_select() -> str:
    _cal.CalendarModel.click_cell = lambda self, cell: False
    return "CalendarModel.click_cell: a click on a day selects nothing"


def _enter_ignored() -> str:
    original = _cal.CalendarModel.key

    def key(self, k):
        return None if k == "Enter" else original(self, k)
    _cal.CalendarModel.key = key
    return "CalendarModel.key: Enter selects nothing"


def _title_click_inert() -> str:
    _cal.CalendarModel.click_title = lambda self: None
    return "CalendarModel.click_title: the header no longer changes the mode"


def _popup_stays() -> str:
    _cal.CalendarField.hide_popup = lambda self: None
    return "CalendarField.hide_popup: the popup never closes"


def _duration(ms: int):
    def apply() -> str:
        old, _popup.SETTINGS["duration"] = _popup.SETTINGS["duration"], ms
        return f"popup.SETTINGS['duration']: {old} -> {ms}"
    return apply


MUTATIONS = (
    Mutation("token-focus", 1, _token("cellPadding", "8px"), "off-by-one cell padding token"),
    Mutation("row-height", 2, _row_height, "every body row but the first is 1 px taller"),
    Mutation("today-weight", 2, _wrong_first_day_header,
             "a cascade bug no token reveals: today is not bold"),
    Mutation("adjacent", 2, _adjacent_selectable,
             "the days of the other months are no longer disabled"),
    Mutation("popup-duration", 3, _duration(300), "the popup scales in for 300 ms, not 200 ms"),
    Mutation("popup-scale", 3, lambda: _scale_in(0.9), "the popup starts at scale 0.9, not 0.8"),
    Mutation("range", 4, _drop_range_check, "minDate / maxDate are ignored"),
    Mutation("select", 4, _click_does_not_select, "a click on a day selects nothing"),
    Mutation("enter", 4, _enter_ignored, "Enter does not select the focused day"),
    Mutation("title", 4, _title_click_inert, "a click on the header does nothing"),
    Mutation("popup-close", 4, _popup_stays, "the popup never closes"),
)


def _scale_in(v: float) -> str:
    _popup.SETTINGS["scale_in"] = v
    return f"popup.SETTINGS['scale_in']: 0.8 -> {v}"


# -- geometry the probes use (the harness's own, from table.css and calendar.css) ----------------

_MIN_EM = {"day": 18, "hour": 20, "month": 15, "year": 15, "minute": 15}
_COLS = {"day": 7, "hour": 4, "month": 3, "year": 3, "minute": 3}


def _table_rect(scene: Scene) -> tuple[float, float, float, float, int]:
    """x, y, w, h of the table in the root's coordinates and its column count."""
    if scene.kind == "popup":
        x, y, w = 0.0, POPUP_TOP, 252.0
        return x, y, w, 272.984375, 7
    w = _MIN_EM[scene.mode] * 14.0
    rows = {"day": 6, "hour": 6}.get(scene.mode, 4)
    head = 34.0 if scene.mode == "day" else 35.0
    days = 27.984375 if scene.mode == "day" else 0.0
    h = 1 + head + days + 34.0 + 35.0 * (rows - 1) + 1
    return 0.0, 0.0, w, h, _COLS[scene.mode]


def _cell_corner(scene: Scene, r: int, c: int) -> tuple[int, int]:
    """A point 4 px inside a body cell's top left corner (past the 1 px rules)."""
    x, y, w, h, cols = _table_rect(scene)
    head = 34.0 if scene.mode == "day" else 35.0
    top = y + 1 + head + (27.984375 if scene.mode == "day" else 0.0)
    row_y = top + (0 if r == 0 else 34.0 + 35.0 * (r - 1))
    col_w = (w - 2) / cols
    return round(x + 1 + c * col_w + 5), round(row_y + 5)


def _scene(specimen_id: str) -> Scene:
    return next(s for s in SCENES if s.id == specimen_id)


def _selected(scene: Scene) -> datetime:
    return SELECTED_TIME.get(scene.type, SELECTED)


# -- the harness component ------------------------------------------------------------------------

PIN_JS = f"""const RealDate = Date;
const pinned = new RealDate({TODAY.year}, {TODAY.month - 1}, {TODAY.day}, {TODAY.hour}, {TODAY.minute}, 0).getTime();
window.Date = class FakeDate extends RealDate {{
  constructor(...args) {{ if (args.length === 0) super(pinned); else super(...args); }}
}};
"""


def _init_js() -> str:
    # The transition module also completes a show with a fail-safe timer (duration +
    # 100 ms, wall clock) in case `animationend` never comes. Tier 3 holds the popup's
    # scale-in to sample it, and the timer completed it behind the seek (a 400 ms
    # stall: the 0 % frame was the open popup, tests/test_load_robust.py);
    # `animationend` still fires when an animation is finished, so only the timer is
    # turned off (as dropdown and toast do).
    out = ["$.fn.transition.settings.useFailSafe = false;", PIN_JS]
    for s in SCENES:
        sel = _selected(s)
        initial = (f"new Date({sel.year}, {sel.month - 1}, {sel.day}, {sel.hour}, {sel.minute})")
        parts = [f"type: '{s.type}'", f"initialDate: {initial}"]
        if s.kind == "inline":
            parts.append("inline: true")
        if s.js:
            parts.append(s.js)
        out.append(f"$('#{s.id}').calendar({{{', '.join(parts)}}});")
    return "\n".join(out)


class CalendarComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()["calendar"]
        specs = []
        for s in SCENES:
            popup = s.kind == "popup"
            specs.append(Specimen(
                id=s.id, variant=f"{s.kind} {s.mode}", tag="div", classes="ui calendar",
                inner_html=(found.inner_html + '<div data-part="backdrop" style="position:absolute;'
                            'right:0;bottom:0;width:20px;height:20px"></div>') if popup else "",
                text="",
                states=("closed", "open") if popup else ("default",),
                attrs={"style": (f"width:{POPUP_W}px;height:{POPUP_H}px;position:relative" if popup
                                 else "width:max-content")}))
        return specs

    def browser_state(self, state):
        if state != "open":
            return BrowserState()
        frames = """const frames = () => new Promise(
            r => requestAnimationFrame(() => requestAnimationFrame(r)));"""
        # Tier 3 holds the timeline before this runs (transition_hold), so it waits on
        # tasks, not frames: the transition module starts the scale-in in a
        # setTimeout(0) after `popup show`, and that task is all the entry needs.
        # Two real frames were waited here before (issue #1): at load ~40 they took
        # longer than the 200 ms animation, which ended before the hold.
        return BrowserState(
            enter_js="""return (async () => {
                $(el).find('input').trigger('focus');
                $(el).calendar('popup', 'show');
                const popup = el.querySelector('.ui.popup');
                for (let i = 0; i < 100 && !popup.classList.contains('animating'); i++) {
                  await new Promise(r => setTimeout(r, 0));
                }
                if (!popup.classList.contains('animating')) {
                  throw new Error('calendar: the popup did not start animating');
                }
              })();""",
            leave_js=f"""{frames}
              return (async () => {{
                document.getAnimations().forEach(a => a.finish());
                await frames();
                $(el).calendar('popup', 'hide');
                $(el).find('input').trigger('blur');
                await frames();
                document.getAnimations().forEach(a => a.finish());
                await frames();
              }})();""")

    # -- probes ---------------------------------------------------------------------------
    def probe_points_for(self, specimen_id, img, style):
        s = _scene(specimen_id)
        x, y, w, h, cols = _table_rect(s)
        geo = _GEO[s.id]
        out = {"title": (round(x + w * 0.38), round(y + 4))}
        if s.mode == "day":
            out["weekdays"] = (round(x + w * 0.5), round(y + 1 + 34 + 4))
        for name in ("active", "plain", "today", "disabled"):
            if geo.get(name) is not None:
                out[name] = _cell_corner(s, *geo[name])
        return out

    def probe_points(self, img, style):
        raise NotImplementedError("calendar probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        return _cal.TOKENS

    # -- Qt adapter -------------------------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(_scene(specimen.id), parent)

    def qt_set_state(self, widget, state):
        if state == "open":
            widget.input.field.setFocus()
            widget.show_popup()

    def qt_state(self, widget):
        if widget.scene.kind == "inline":
            return "default"
        return "open" if widget.is_open() else "closed"

    def qt_animations(self, widget):
        if widget.scene.kind == "inline":
            return []
        return [*widget.animations(), *[t.anim for t in widget.input.tracks()]]

    def qt_declared_transitions(self, widget):
        if widget.scene.kind == "inline":
            return []
        from fomantic_qt.input import declared_transitions
        return declared_transitions(widget.input)

    def qt_frame_parts(self, widget):
        if widget.scene.kind == "inline":
            return {}
        return {"popup": widget.popup.frame_values()}

    def qt_activated(self, widget):
        return widget.activated

    def qt_measure(self, widget):
        return _measure(widget)

    # observables
    def qt_date(self, widget):
        d = widget.model.date
        return None if d is None else d.strftime("%Y-%m-%d %H:%M")

    def qt_focusdate(self, widget):
        d = widget.model.focus_date
        return None if d is None else d.strftime("%Y-%m-%d")

    def qt_mode(self, widget):
        return widget.model.mode

    def qt_title(self, widget):
        return widget.model.build().header

    def qt_phase(self, widget):
        return "shown" if widget.scene.kind == "inline" else widget.popup.phase()

    def qt_input(self, widget):
        return widget.input.field.text() if widget.scene.kind == "popup" else None

    def qt_part_at(self, widget, part):
        if part == "backdrop":
            return widget, QPoint(POPUP_W - 10, POPUP_H - 10)
        if part == "field":
            f = widget.input.field
            return f, QPoint(f.width() // 2, f.height() // 2)
        view = widget.view
        container = float(widget.width()) if widget.scene.kind == "inline" else 0.0
        lay = _cal.layout(view.grid(), container)
        target = widget if widget.scene.kind == "inline" else widget.popup
        base = widget.table_origin()
        m = re.fullmatch(r"r(\d)c(\d)", part)
        if m:
            r, col = int(m[1]) - 1, int(m[2]) - 1
            if r >= len(lay.cells) or col >= len(lay.cells[r]):
                # The reference has no such cell in this view (a Qt view left in another mode
                # by a bug): the click lands on nothing, and the checkpoints that follow differ.
                return target, QPoint(-5, -5)
            c = lay.cells[r][col].center() + base
        elif part == "title":
            c = view._link_rect(view.grid(), lay).center() + base
        elif part == "prev":
            c = lay.prev_box.center() + base
        elif part == "next":
            c = lay.next_box.center() + base
        else:
            return super().qt_part_at(widget, part)
        return target, QPoint(round(c.x()), round(c.y()))


class _Inline(_cal.Calendar):
    activated = Signal()

    def __init__(self, scene: Scene, parent):
        o = _cal.Options(type=scene.type, today=lambda: TODAY, **(scene.extra or {}))
        super().__init__(o, _selected(scene), parent)
        self.scene = scene
        self.resize(self.sizeHint())
        self.input = None

    def table_origin(self) -> QPointF:
        return QPointF(0, 0)


class _Popup(_cal.CalendarField):
    activated = Signal()

    def __init__(self, scene: Scene, parent):
        o = _cal.Options(type=scene.type, today=lambda: TODAY, **(scene.extra or {}))
        super().__init__(o, _selected(scene), parent=parent)
        self.scene = scene
        self.setFixedSize(POPUP_W, POPUP_H)

    def table_origin(self) -> QPointF:
        return self.popup.table_origin()


def _Scene(scene: Scene, parent):          # noqa: N802 - a factory used like a class
    return (_Inline if scene.kind == "inline" else _Popup)(scene, parent)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _cell_part(cell, r: int, c: int, rect: QRectF, origin: QPointF, ring: bool) -> dict:
    from fomantic_qt._box import Shadow
    bg, fg, weight = _cal.cell_style(cell)
    top = 1.0 if r > 0 else 0.0
    left = 1.0 if c > 0 else 0.0
    ring_shadow = [Shadow(0, 0, 0, 1, _cal.FOCUS_RING, inset=True)] if ring and cell.focus else []
    box = Box(background=bg, color=fg, border_width=(top, 0, 0, left), border_color=_cal.RULE,
              font_px=14.0, font_weight=weight, shadows=ring_shadow)
    return {"rect": _rect(rect.translated(origin)), "style": box.part_css()}


def _measure(widget) -> dict:
    scene = widget.scene
    model = widget.model
    grid = model.build()
    inline = scene.kind == "inline"
    popup_hidden = (not inline) and widget.popup.phase() == "hidden"
    g = widget.geometry()
    # the reference reports a `display: none` element as a zero rect at the page origin
    zero_origin = QPointF(-g.x(), -g.y())
    root_box = Box(background=_cal.QColor(0, 0, 0, 0), color=_cal.BODY, font_px=14.0)
    out = {"style": root_box.css(), "parts": {}}
    parts = out["parts"]
    if not inline:
        im = _INPUT.qt_measure(widget.input)
        f = im["parts"]["field"]
        parts["field"] = {"rect": f["rect"], "style": f["style"]}
        pop = widget.popup
        if popup_hidden:
            origin = zero_origin
        else:
            tl = widget.mapFrom(widget.window(), pop.geometry().topLeft())
            origin = QPointF(tl.x() + _popup.PAINT_OUTSET, tl.y() + _popup.PAINT_OUTSET)
        st = pop.style_now()
        lay0 = _cal.layout(grid, 0.0)
        popup_rect = QRectF(0, 0, lay0.width, lay0.height) if not popup_hidden else QRectF(0, 0, 0, 0)
        parts["popup"] = {"rect": _rect(popup_rect.translated(origin)),
                          "style": {**st.box.part_css(), **pop.frame_values()}}
        if popup_hidden:
            parts["popup"]["style"]["transform"] = "none"
        container = 0.0
    else:
        origin = QPointF(0, 0)
        container = float(widget.width())
    lay = _cal.layout(grid, container)
    zero = QRectF(0, 0, 0, 0)

    def at(rect: QRectF) -> QRectF:
        return zero if popup_hidden else rect

    table_box = Box(background=_cal._tbl("background"), color=_cal.BODY,
                    border_width=(1.0,) * 4, border_color=_cal.FRAME, radius=4.0, font_px=14.0)
    parts["table"] = {"rect": _rect(at(QRectF(0, 0, lay.width, lay.height)).translated(origin)),
                      "style": table_box.part_css()}
    head = Box(background=_cal._tbl("headerBackground"), color=_cal.BODY,
               padding=(7.0, 0.0, 7.0, 0.0), border_width=(0, 0, 0 if grid.mode == "day" else 1, 0),
               border_color=_cal.RULE, radius=(4.0, 4.0, 0.0, 0.0), font_px=14.0, font_weight=700)
    parts["title"] = {"rect": _rect(at(lay.title).translated(origin)),
                      "style": {**head.part_css(), **head.border_css()}}
    if lay.days is not None:
        days = Box(background=_cal._tbl("headerBackground"), color=_cal.BODY,
                   padding=(2.8, 7.0, 4.2, 7.0), border_width=(0, 0, 1, 0), border_color=_cal.RULE,
                   font_px=14.0, font_weight=700)
        first = QRectF(lay.days.x(), lay.days.y(), lay.col_w, lay.days.height())
        parts["weekdays"] = {"rect": _rect(at(first).translated(origin)),
                             "style": {**days.part_css(), **days.border_css()}}
    for name, icon, off in (("prev-icon", lay.prev_icon, grid.prev_disabled),
                            ("next-icon", lay.next_icon, grid.next_disabled)):
        col = _cal._tbl("disabledTextColor") if off else _cal._tbl("headerColor")
        parts[name] = {"rect": _rect(at(icon).translated(origin)),
                       "style": plain_part({"color": css_colour(col)})}
    picks = {"cell-first": lambda c: c.row == 0 and c.col == 0,
             "cell-active": lambda c: c.active, "cell-today": lambda c: c.today,
             "cell-disabled": lambda c: c.disabled,
             "cell-plain": lambda c: not (c.disabled or c.active or c.today or c.adjacent)}
    for name, pred in picks.items():
        cell = next((c for row in grid.rows for c in row if pred(c)), None)
        if cell is not None:
            parts[name] = _cell_part(cell, cell.row, cell.col,
                                     at(lay.cells[cell.row][cell.col]), origin,
                                     (not inline) and widget.active())
    return out


CELL_PARTS = {f"r{r}c{c}": f"tbody tr:nth-child({r}) td:nth-child({c})"
              for r in range(1, 7) for c in range(1, 8)}
CELL_DECLARED = ("fontWeight", "fontSize")

COMPONENT = CalendarComponent(
    name="calendar",
    fomantic_type="module",
    fomantic_name="calendar",
    markup=MARKUP,
    wanted={"calendar": "ui calendar"},
    css=("reset", "site", "input", "table", "icon", "popup", "transition", "grid", "calendar"),
    scripts=("transition", "popup", "calendar"),
    init_js=_init_js(),
    viewport=(POPUP_W + 2 * PAD, 2 * PAD + CELL * (len(SCENES) - 1) + POPUP_H + 20),
    cell_px=CELL,
    page_pad_px=PAD,
    font_px=14.0,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("field", "input", declared=FIELD_PROPS),
        Part("popup", ".ui.popup", declared=("opacity", "transform")),
        Part("table", ".ui.table"),
        Part("title", ".ui.table thead tr:first-child th",
             declared=("paddingTop", "paddingBottom", "fontWeight", "fontSize",
                       "borderBottomWidth")),
        Part("weekdays", ".ui.table thead tr:nth-child(2) th",
             declared=("paddingTop", "paddingBottom", "fontWeight", "borderBottomWidth",
                       "borderBottomColor")),
        Part("prev-icon", ".ui.table .prev i", kind="icon"),
        Part("next-icon", ".ui.table .next i", kind="icon"),
        Part("cell-first", ".ui.table tbody tr:first-child td:first-child",
             declared=CELL_DECLARED),
        Part("cell-active", ".ui.table td.active", declared=CELL_DECLARED),
        Part("cell-today", ".ui.table td.today", declared=CELL_DECLARED),
        Part("cell-disabled", ".ui.table td.disabled", declared=CELL_DECLARED),
        Part("cell-plain", ".ui.table td:not(.disabled):not(.active):not(.today):not(.adjacent)",
             declared=CELL_DECLARED),
    ),
    scenario_parts={"field": "input", "title": ".ui.table thead .link", "prev": ".ui.table .prev",
                    "next": ".ui.table .next", "backdrop": "[data-part='backdrop']",
                    **CELL_PARTS},
    transitions=(TransitionSample("cal-popup", "open"),),
    transition_hold="before_enter",  # see browser_state: the popup's 200 ms scale-in
    timing_specimen="cal-popup",
    timing_parts=("field",),
    observables=(
        Observable("date", qt="qt_date",
                   js="$(el).calendar('get date', 'YYYY-MM-DD HH:mm')"),
        Observable("focusdate", qt="qt_focusdate",
                   js="$(el).calendar('get focusDate', 'YYYY-MM-DD')"),
        Observable("mode", qt="qt_mode", js="$(el).calendar('get mode')"),
        Observable("title", qt="qt_title",
                   js="el.querySelector('table thead tr:first-child th').textContent"),
        Observable("phase", qt="qt_phase", js="""(() => {
          const p = el.querySelector('.ui.popup');
          if (!p) return 'shown';
          if (getComputedStyle(p).display === 'none') return 'hidden';
          if (p.classList.contains('in')) return 'in';
          if (p.classList.contains('out')) return 'out';
          return 'shown'; })()"""),
        Observable("input", qt="qt_input",
                   js="(() => { const i = el.querySelector('input'); return i ? i.value : null; })()"),
    ),
    mutations=MUTATIONS,
)


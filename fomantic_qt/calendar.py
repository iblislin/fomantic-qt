# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, calendar.css, table.css and the
# calendar module's default settings and logic (MIT); see NOTICE.
"""Fomantic's calendar module: a date / month / year / hour / minute picker, inline or in a
popup under an input.

``CalendarModel`` is the module's logic with no Qt in it: the selected ``date``, the
``focus_date`` (the cell the keyboard and the pointer are on), the ``mode`` (`day`, `month`,
`year`, `hour`, `minute`) and the rules of ``calendar.js`` for the cells of each mode, the
`prev` / `next` links, `minDate` / `maxDate`, the adjacent days of other months, header clicks,
cell clicks (a `date` calendar finishes on a day, a `datetime` one goes on to hour and minute)
and the arrow / Enter keys. ``CalendarView`` lays the table out as table.css and calendar.css
do and paints it; ``Calendar`` is the inline widget; ``CalendarField`` is an input that shows a
``CalendarPopup`` (`ui popup` with the arrow, scaled in over 200 ms) on a click.

The cells use table.variables' colours (``fomantic_qt.table.TOKENS``); ``TOKENS`` here are
calendar.variables. Today is ``Options.today()``, so a test can pin it.

Not ported: sizes, `inverted`, range calendars (`startCalendar` / `endCalendar`), `multiMonth`,
week numbers, the today button, `eventDates` / `disabledDates` messages and tooltips,
`enabledDates`, `touchReadonly`, RTL, 2-digit-year and free-form text parsing beyond
``parse_date``'s patterns, `on: focus` / `hover` triggers and the `time` type.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import Weak, holds_window, let_go_after_event, while_alive
from fomantic_qt import icon as _icon
from fomantic_qt import popup as _popup
from fomantic_qt import table as _table
from fomantic_qt._box import Box, Exposed, baseline, draw_text, font, text_width
from fomantic_qt._css import colour, px, mark_px
from fomantic_qt.config import css_px, root_px
from fomantic_qt._snap import snap_edge
from fomantic_qt.input import Input

__all__ = ["CalendarModel", "Options", "CalendarView", "Calendar", "CalendarField",
           "CalendarPopup", "TOKENS", "TEXT", "format_date", "parse_date", "MODES", "build_grid"]

MODES = ("year", "month", "day", "hour", "minute")

# calendar.variables (site.variables first), resolved; em lengths in px at the 14 px page.
TOKENS: dict[str, str] = {
    "focusBoxShadow": "inset 0 0 0 1px #85b7d9",
    "focusInvertedBoxShadow": "inset 0 0 0 1px #85b7d9",
    "todayFontWeight": "bold",
    "rangeBackground": "rgba(0, 0, 0, 0.05)",
    "rangeTextColor": "rgba(0, 0, 0, 0.95)",
    "rangeBoxShadow": "none",
    "rangeInvertedBackground": "rgba(255, 255, 255, 0.08)",
    "rangeInvertedTextColor": "#ffffff",
    "rangeInvertedBoxShadow": "none",
    "invertedArrowBackground": "#2b2b2b",
    "adjacentTextColor": "rgba(0, 0, 0, 0.6)",
    "adjacentBackground": "rgba(0, 0, 0, 0.03)",
    "adjacentInvertedTextColor": "rgba(255, 255, 255, 0.8)",
    "adjacentInvertedBackground": "rgba(255, 255, 255, 0.02)",
    "multiMonthMargin": "-14px",
    "multiMonthPadding": "0",
    "cellPadding": "7px",
    "cellLeftRightPadding": "1.4px",
    "cellHeaderTopPadding": "2.8px",
    "cellHeaderBottomPadding": "4.2px",
    "widthPrevNext": "14.28571429",
    "widthYearMonthMinute": "210px",
    "widthDay": "252px",
    "widthDayAndWeek": "308px",
    "widthHour": "280px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "focusBoxShadow", "focusInvertedBoxShadow")

# The module's `text` setting and the formats of `formatter`.
TEXT = {
    "days": ["S", "M", "T", "W", "T", "F", "S"],
    "dayNamesShort": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
    "dayNames": ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
    "months": ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"],
    "monthsShort": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                    "Dec"],
    "am": "AM", "pm": "PM",
}
FORMATS = {"monthHeader": "YYYY", "dayHeader": "MMMM YYYY", "hourHeader": "MMMM D, YYYY",
           "minuteHeader": "MMMM D, YYYY", "datetime": "MMMM D, YYYY h:mm A",
           "date": "MMMM D, YYYY", "time": "h:mm A", "cellTime": "h:mm A", "month": "MMMM YYYY",
           "year": "YYYY"}
_TIME_GAP_TABLE = {5: (4, 3), 10: (3, 2), 15: (2, 2), 20: (3, 1), 30: (2, 1)}   # (rows, columns)
_TOKEN = re.compile(r"d{1,4}|D{1,2}|M{1,4}|YY(?:YY)?|([Hhmsw])\1?|[ASYa]|\"[^\"]*\"|'[^']*'")


def js_day(d: datetime) -> int:
    """`Date.getDay()`: 0 for Sunday."""
    return (d.weekday() + 1) % 7


def make_date(y: int, m0: int, d: int = 1, h: int = 0, mi: int = 0) -> datetime:
    """`new Date(y, m0, d, h, mi)` with JavaScript's overflow: months and days roll over."""
    y += m0 // 12
    m0 %= 12
    return datetime(y, m0 + 1, 1, 0, 0) + timedelta(days=d - 1, hours=h, minutes=mi)


def week_of_year(d: datetime) -> int:
    return d.isocalendar()[1]


def format_date(fmt: str, d: datetime | None, text: dict = TEXT) -> str:
    """calendar.js `helper.dateFormat`: the module's token language."""
    if d is None:
        return ""
    h12 = d.hour % 12 or 12
    am = (text["am"] if d.hour < 12 else text["pm"]).lower()
    day = d.day
    suffix = ["th", "st", "nd", "rd"][0 if (day % 10) > 3 else (0 if (day % 100) - (day % 10) == 10
                                                                  else day % 10)]
    tokens = {
        "D": day, "DD": f"{day:02d}", "M": d.month, "MM": f"{d.month:02d}",
        "MMM": text["monthsShort"][d.month - 1], "MMMM": text["months"][d.month - 1],
        "Y": d.year, "YY": str(d.year)[2:], "YYYY": d.year,
        "d": js_day(d), "dd": text["dayNamesShort"][js_day(d)][:2],
        "ddd": text["dayNamesShort"][js_day(d)], "dddd": text["dayNames"][js_day(d)],
        "h": h12, "hh": f"{h12:02d}", "H": d.hour, "HH": f"{d.hour:02d}", "m": d.minute,
        "mm": f"{d.minute:02d}", "s": d.second, "ss": f"{d.second:02d}", "a": am,
        "A": am.upper(), "S": suffix, "w": week_of_year(d), "ww": f"{week_of_year(d):02d}",
    }
    return _TOKEN.sub(lambda m: str(tokens[m.group(0)]) if m.group(0) in tokens
                      else m.group(0)[1:-1], fmt)


_NUM_DATE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$")
_ISO_DATE = re.compile(r"^(\d{4})[./-](\d{1,2})[./-](\d{1,2})$")
_WORD_DATE = re.compile(r"^([A-Za-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})"
                        r"(?:\s+(\d{1,2}):(\d{2})\s*([AaPp][Mm])?)?$")


def parse_date(text: str, text_table: dict = TEXT) -> datetime | None:
    """A subset of calendar.js `parser.date`: `YYYY-MM-DD` (also `/` and `.`), `M/D/YYYY`
    (month first), and `Month D, YYYY [h:mm [AM|PM]]` (a month name or its prefix). Anything
    else is None."""
    t = " ".join(str(text or "").split())
    if not t:
        return None
    try:
        m = _ISO_DATE.match(t)
        if m:
            return datetime(int(m[1]), int(m[2]), int(m[3]))
        m = _NUM_DATE.match(t)
        if m:
            return datetime(int(m[3]), int(m[1]), int(m[2]))
        m = _WORD_DATE.match(t)
        if m:
            word = m[1].lower()
            month = next((i + 1 for i, name in enumerate(text_table["months"])
                          if name[:len(word)].lower() == word), None)
            if month is None:
                return None
            hour, minute = int(m[4] or 0), int(m[5] or 0)
            if m[6]:
                if m[6].lower() == "am" and hour == 12:
                    hour = 0
                elif m[6].lower() == "pm" and hour < 12:
                    hour += 12
            return datetime(int(m[3]), month, int(m[2]), hour, minute)
    except ValueError:
        return None
    return None


@dataclass
class Options:
    """The module's settings the port supports."""
    type: str = "datetime"                 # date | datetime | month | year
    start_mode: str | bool = False
    first_day_of_week: int = 0
    min_date: datetime | None = None
    max_date: datetime | None = None
    min_time_gap: int = 5
    constant_height: bool = True
    select_adjacent_days: bool = False
    disable_year: bool = False
    disable_month: bool = False
    disable_minute: bool = False
    disabled_days_of_week: tuple = ()
    disabled_dates: tuple = ()
    initial_date: datetime | None = None
    cell_time: str = FORMATS["cellTime"]
    closable: bool = True
    today: Callable[[], datetime] = datetime.now

    def format_for(self) -> str:
        return FORMATS[self.type] if self.type in FORMATS else FORMATS["datetime"]


def mode_columns(o: Options, mode: str) -> tuple[int, int]:
    """(rows, columns) of a mode's table body."""
    if mode == "day":
        return 6, 7
    if mode == "hour":
        return 6, 4
    if mode in ("month", "year"):
        return 4, 3
    return _TIME_GAP_TABLE[o.min_time_gap]


@dataclass
class Cell:
    row: int
    col: int
    date: datetime
    text: str
    adjacent: bool = False
    disabled: bool = False
    active: bool = False
    today: bool = False
    focus: bool = False


@dataclass
class Grid:
    mode: str
    header: str
    columns: int
    rows: list[list[Cell]]
    day_names: list[str]
    prev_date: datetime
    next_date: datetime
    prev_disabled: bool
    next_disabled: bool
    header_mode: str


class CalendarModel:
    """calendar.js without the DOM."""

    def __init__(self, options: Options | None = None, date: datetime | None = None):
        self.o = options or Options()
        self.date: datetime | None = None
        self.focus_date: datetime | None = None
        self.mode = self.valid_mode(self.o.start_mode)
        self.changes: list[tuple] = []          # (date, text, mode) of every set_date
        self._view: datetime | None = None      # the date the table was last built around
        if date is not None:
            self.set_date(date)
        elif self.o.initial_date is not None:
            self.set_date(self.o.initial_date)

    # -- modes ---------------------------------------------------------------------------
    def valid_modes(self) -> list[str]:
        o, modes = self.o, []
        if o.type != "time":
            if not o.disable_year or o.type == "year":
                modes.append("year")
            if not (o.disable_month or o.type == "year") or o.type == "month":
                modes.append("month")
            if "date" in o.type:
                modes.append("day")
        if "time" in o.type:
            modes.append("hour")
            if not o.disable_minute:
                modes.append("minute")
        return modes

    def valid_mode(self, mode) -> str:
        if mode in self.valid_modes():
            return mode
        return {"time": "hour", "month": "month", "year": "year"}.get(self.o.type, "day")

    def set_mode(self, mode: str) -> None:
        mode = self.valid_mode(mode)
        if mode != self.mode:
            self.mode = mode
            self.refresh()

    def refresh(self) -> None:
        """`module.refresh`: the table is rebuilt around the focus date the next time it is drawn.
        Moving the pointer over cells changes the focus date without a refresh."""
        self._view = None

    # -- range helpers ----------------------------------------------------------------------
    def date_diff(self, d1: datetime, d2: datetime, mode: str = "day") -> float:
        """Milliseconds from d1 to d2 at the accuracy of ``mode``."""
        gap = self.o.min_time_gap
        year, ym = mode == "year", mode in ("year", "month")
        minute, hm = mode == "minute", mode in ("minute", "hour")

        def norm(d: datetime) -> datetime:
            return datetime(d.year, 1 if year else d.month, 1 if ym else d.day,
                            d.hour if hm else 0, gap * (d.minute // gap) if minute else 0)
        return (norm(d2) - norm(d1)).total_seconds() * 1000.0

    def date_equal(self, d1, d2, mode: str) -> bool:
        return d1 is not None and d2 is not None and self.date_diff(d1, d2, mode) == 0

    def _min(self) -> datetime | None:
        m = self.o.min_date
        if m is None:
            return None
        gap = self.o.min_time_gap
        return make_date(m.year, m.month - 1, m.day, m.hour, gap * math.ceil(m.minute / gap))

    def is_date_in_range(self, d: datetime | None, mode: str) -> bool:
        lo, hi = self._min(), self.o.max_date
        return not (d is None or (lo and self.date_diff(d, lo, mode) > 0)
                    or (hi and self.date_diff(hi, d, mode) > 0))

    def date_in_range(self, d: datetime | None) -> datetime | None:
        if d is None:
            return d
        lo, hi = self._min(), self.o.max_date
        if lo and self.date_diff(d, lo, "minute") > 0:
            return lo
        if hi and self.date_diff(hi, d, "minute") > 0:
            return hi
        return d

    def is_disabled(self, d: datetime, mode: str) -> bool:
        if mode == "day" and js_day(d) in self.o.disabled_days_of_week:
            return True
        return mode in ("day", "month", "year", "hour") and any(
            self.date_equal(d, x, mode) for x in self.o.disabled_dates)

    # -- the selected and focused dates ---------------------------------------------------------
    def set_focus_date(self, d: datetime | None, refresh: bool = True) -> None:
        d = self.date_in_range(d)
        changed = d != self.focus_date
        self.focus_date = d
        if refresh and changed and d is not None:
            self.refresh()

    def set_date(self, d: datetime | None, fire_change: bool = True) -> None:
        """`set.date`: the range clamps it, and the focus date follows."""
        d = self.date_in_range(d)
        self.set_focus_date(d)
        if d != self.date:
            self.refresh()
        self.date = d
        if fire_change:
            self.changes.append((d, format_date(self.o.format_for(), d), self.mode))

    def clear(self) -> None:
        self.set_date(None)

    def view_date(self) -> datetime:
        """The date the table is built around (`display` in create.calendar)."""
        if self._view is None:
            d = self.date_in_range(self.focus_date or self.date or self.o.initial_date
                                   or self.o.today())
            if self.focus_date is None:
                self.focus_date = d
            self._view = d
        return self._view

    # -- the table --------------------------------------------------------------------------
    def build(self) -> Grid:
        o, mode = self.o, self.mode
        today, date = o.today(), self.date
        display = self.view_date()
        focus = self.focus_date
        is_year, is_month, is_day = mode == "year", mode == "month", mode == "day"
        is_hour, is_minute = mode == "hour", mode == "minute"
        year, month, day = display.year, display.month - 1, display.day
        hour, minute = display.hour, display.minute
        rows, columns = mode_columns(o, mode)
        first_col = (js_day(make_date(year, month, 1)) - o.first_day_of_week % 7 + 7) % 7
        if not o.constant_height and is_day:
            days = (make_date(year, month + 1, 1) - make_date(year, month, 1)).days
            rows = math.ceil((days + first_col) / 7)
        year_change = 10 if is_year else (1 if is_month else 0)
        month_change = 1 if is_day else 0
        day_change = 1 if (is_hour or is_minute) else 0
        pn_day = day if (is_hour or is_minute) else 1
        prev_date = make_date(year - year_change, month - month_change, pn_day - day_change, hour)
        next_date = make_date(year + year_change, month + month_change, pn_day + day_change, hour)
        decade = math.ceil(year / 10) * 10
        if is_year:
            prev_last, next_first = make_date(decade - 9, 0, 0), make_date(decade + 1, 0, 1)
        elif is_month:
            prev_last, next_first = make_date(year, 0, 0), make_date(year + 1, 0, 1)
        elif is_day:
            prev_last, next_first = make_date(year, month, 0), make_date(year, month + 1, 1)
        else:
            prev_last = make_date(year, month, day, -1)
            next_first = make_date(year, month, day + 1)
        header_date = (make_date(year, 0, 1) if (is_year or is_month) else
                       make_date(year, month, 1) if is_day else
                       make_date(year, month, day, hour, minute))
        if is_year:
            header = f"{decade - 9} - {decade + 2}"
        else:
            header = format_date(FORMATS[f"{mode}Header"], header_date)
        header_mode = ("day" if o.disable_year else "year") if is_month else (
            ("year" if o.disable_month else "month") if is_day else "day")
        i = (decade - 9) if is_year else (1 - first_col if is_day else 0)
        grid_rows: list[list[Cell]] = []
        for r in range(rows):
            row = []
            for c in range(columns):
                if is_year:
                    cd, text = make_date(i, month, 1, hour, minute), str(i)
                elif is_month:
                    cd, text = make_date(year, i, 1, hour, minute), TEXT["monthsShort"][i]
                elif is_day:
                    cd = make_date(year, month, i, hour, minute)
                    text = str(cd.day)
                elif is_hour:
                    cd = make_date(year, month, day, i)
                    text = format_date(o.cell_time, cd)
                else:
                    cd = make_date(year, month, day, hour, i * o.min_time_gap)
                    text = format_date(o.cell_time, cd)
                adjacent = is_day and (cd.month - 1) != (month + 12) % 12
                disabled = ((not o.select_adjacent_days and adjacent)
                            or not self.is_date_in_range(cd, mode) or self.is_disabled(cd, mode))
                active = self.date_equal(cd, date, mode)
                is_today = self.date_equal(cd, today, mode)
                cell = Cell(r, c, cd, text, adjacent=adjacent, disabled=disabled,
                            active=active and not (adjacent and disabled),
                            today=(not adjacent and is_today) and not (is_hour or is_minute))
                if self.date_equal(cd, focus, mode):
                    self.focus_date = cd          # exactly the cell's date, as the module does
                    focus = cd
                row.append(cell)
                i += 1
            grid_rows.append(row)
        for row in grid_rows:                      # update.focus: the `focus` class
            for cell in row:
                cell.focus = (self.date_equal(cell.date, self.focus_date, mode)
                              and (not cell.adjacent or o.select_adjacent_days)
                              and not cell.disabled)
        names = [TEXT["days"][(c + o.first_day_of_week) % 7] for c in range(7)] if is_day else []
        return Grid(mode, header, columns, grid_rows, names, prev_date, next_date,
                    not self.is_date_in_range(prev_last, mode),
                    not self.is_date_in_range(next_first, mode), header_mode)

    # -- the module's actions ----------------------------------------------------------------
    def select_date(self, d: datetime, force: bool = False) -> bool:
        """`selectDate`: returns True when the selection is complete (the popup closes)."""
        o, mode = self.o, self.mode
        complete = (force or mode == "minute" or (o.disable_minute and mode == "hour")
                    or (o.type == "date" and mode == "day")
                    or (o.type == "month" and mode == "month")
                    or (o.type == "year" and mode == "year"))
        if complete:
            self.set_date(d)
            return True
        new_mode = (("month" if not o.disable_month else "day") if mode == "year" else
                    "day" if mode == "month" else "hour" if mode == "day" else "minute")
        self.set_mode(new_mode)
        if mode == "hour" or (mode == "day" and self.date is not None):
            self.set_date(d, fire_change=False)
        else:
            self.set_focus_date(d)
        return False

    def click_cell(self, cell: Cell) -> bool:
        """mouseup on a cell; disabled ones do nothing."""
        if cell.disabled:
            return False
        return self.select_date(cell.date)

    def click_title(self) -> None:
        self.set_mode(self.build().header_mode)

    def click_prev(self) -> None:
        g = self.build()
        if not g.prev_disabled:
            self.set_focus_date(g.prev_date)

    def click_next(self) -> None:
        g = self.build()
        if not g.next_disabled:
            self.set_focus_date(g.next_date)

    def key(self, key: str) -> str | None:
        """An arrow or Enter key while the calendar is open: 'selected' when Enter completed the
        selection, else None."""
        mode, o = self.mode, self.o
        if key in ("Left", "Up", "Right", "Down"):
            big = {"day": 7, "hour": 4, "minute": mode_columns(o, "minute")[1]}.get(mode, 3)
            inc = {"Left": -1, "Up": -big, "Right": 1, "Down": big}[key]
            if mode == "minute":
                inc *= o.min_time_gap
            f = self.focus_date or self.date or o.today()
            y = f.year + (inc if mode == "year" else 0)
            mo = f.month - 1 + (inc if mode == "month" else 0)
            d = f.day + (inc if mode == "day" else 0)
            h = f.hour + (inc if mode == "hour" else 0)
            mi = f.minute + (inc if mode == "minute" else 0)
            nd = make_date(y, mo, d, h, mi)
            if self.is_date_in_range(nd, mode):
                self.set_focus_date(nd)
        elif key == "Enter":
            d = self.focus_date
            if d and not self.is_disabled(d, mode):
                return "selected" if self.select_date(d) else None
        return None


# -- layout and painting (table.css, calendar.css) ---------------------------------------------
# The metrics below are px of Fomantic's 14 px design; every use scales them with css_px().
# The table's 1 px rules are CSS px and are added unscaled (RULE_PX), not folded in.
# `root_px()` is the em of the table's text.

LINE = 19.984375                  # a 1.4285em line, to the 1/64 px Chromium stores
RULE_PX = 1.0                     # a th / td border: `1px solid`, not scaled
HEAD_H = 34.0                     # the title row; outside day mode a rule follows it
DAYS_H = 26.984375                # the weekday row: 2.8 + 4.2 padding and a line (+ a rule)
ROW_H = 34.0                      # a body row (each after the first has a top rule)
ICON_W_EM = 1.18                  # `i.icon { width: 1.18em }`
MIN_WIDTH_EM = {"day": 18.0, "hour": 20.0, "month": 15.0, "year": 15.0, "minute": 15.0}


def _tbl(name: str):
    return colour(_table.TOKENS[name])


BODY = colour("rgba(0, 0, 0, 0.87)")
RULE = _tbl("internalBorderColor")        # th / td rules (rgba(34, 36, 38, 0.1))
FRAME = _tbl("borderColor")               # the table's border (rgba(34, 36, 38, 0.15))
FOCUS_RING = colour("#85b7d9")


@dataclass
class TableLayout:
    width: float
    height: float
    col_w: float
    title: QRectF                           # the first header cell
    days: QRectF | None                     # the weekday row
    cells: list[list[QRectF]]
    prev_icon: QRectF
    next_icon: QRectF
    prev_box: QRectF
    next_box: QRectF


def table_width(mode: str, container: float) -> float:
    """`width: 100%` of the container, never below the mode's `min-width`."""
    return max(container, MIN_WIDTH_EM[mode] * root_px())


def layout(grid: Grid, container: float) -> TableLayout:
    """Positions in the table's own coordinates (its border box at the origin)."""
    w = table_width(grid.mode, container)
    inner = w - 2.0
    col_w = inner / grid.columns
    day = grid.mode == "day"
    head = css_px(HEAD_H) + (0.0 if day else RULE_PX)
    y = 1.0
    title = QRectF(1.0, y, inner, head)
    link_w = inner * float(TOKENS["widthPrevNext"]) / 100.0
    pad_top = float(px(TOKENS["cellPadding"]))
    icon_y = y + pad_top + css_px(3.0)
    prev_box = QRectF(1.0, y + pad_top, link_w, css_px(20.0))
    next_box = QRectF(1.0 + inner - link_w, y + pad_top, link_w, css_px(20.0))
    icon_w, icon_h = ICON_W_EM * root_px(), root_px()
    prev_icon = QRectF(prev_box.center().x() - icon_w / 2, icon_y, icon_w, icon_h)
    next_icon = QRectF(next_box.center().x() - icon_w / 2, icon_y, icon_w, icon_h)
    y += head
    days = None
    if day:
        days = QRectF(1.0, y, inner, css_px(DAYS_H) + RULE_PX)
        y += days.height()
    cells: list[list[QRectF]] = []
    for r, row in enumerate(grid.rows):
        h = css_px(ROW_H) + (0.0 if r == 0 else RULE_PX)
        cells.append([QRectF(1.0 + c * col_w, y, col_w, h) for c in range(len(row))])
        y += h
    return TableLayout(w, y + 1.0, col_w, title, days, cells, prev_icon, next_icon, prev_box,
                       next_box)


def cell_style(cell: Cell) -> tuple[object, object, int]:
    """(background, text colour, weight) of a body cell, from table.css and calendar.css."""
    bg, fg, weight = QColor(0, 0, 0, 0), BODY, 400
    if cell.active:
        bg = _tbl("activeBackgroundColor")
    elif cell.adjacent and not cell.disabled:
        bg = colour(TOKENS["adjacentBackground"])
    if cell.disabled:
        fg = _tbl("disabledTextColor")
    elif cell.adjacent and not cell.active:
        fg = colour(TOKENS["adjacentTextColor"])
    if cell.today:
        weight = 700
    return bg, fg, weight


class CalendarView:
    """Layout, painting and hit testing of one calendar table (no widget of its own)."""

    def __init__(self, model: CalendarModel):
        self.model = model

    def grid(self) -> Grid:
        return self.model.build()

    def hit(self, pos: QPointF, container: float):
        """('cell', Cell) | ('title',) | ('prev',) | ('next',) | None at ``pos`` (table coords)."""
        g = self.grid()
        lay = layout(g, container)
        if lay.title.contains(pos):
            if lay.prev_box.contains(pos):
                return ("prev",)
            if lay.next_box.contains(pos):
                return ("next",)
            return ("title",) if self._link_rect(g, lay).contains(pos) else None
        for r, row in enumerate(lay.cells):
            for c, rect in enumerate(row):
                if rect.contains(pos):
                    return ("cell", g.rows[r][c])
        return None

    def _link_rect(self, g: Grid, lay: TableLayout) -> QRectF:
        w = text_width(g.header, root_px(), 700)
        return QRectF(lay.title.center().x() - w / 2, lay.title.y() + css_px(7.0), w, css_px(20.0))

    def paint(self, p: QPainter, origin: QPointF, container: float, ring: bool = False,
              exposed: Exposed | None = None) -> None:
        g = self.grid()
        lay = layout(g, container)
        p.save()
        p.translate(origin)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        from fomantic_qt._box import rounded
        r4 = px(_table.TOKENS["borderRadius"])
        outer = QRectF(0, 0, lay.width, lay.height)
        clip = rounded(outer, r4)
        p.setClipPath(clip)
        p.fillRect(outer, _tbl("background"))
        head_bg = _tbl("headerBackground")
        sn = snap_edge
        day = g.mode == "day"
        # header rows
        p.fillRect(QRectF(1, 1, lay.width - 2, sn(lay.title.bottom()) - 1), head_bg)
        if not day:
            p.fillRect(QRectF(1, sn(lay.title.bottom()) - 1, lay.width - 2, 1), RULE)
        p.setFont(font(root_px(), 700))
        p.setPen(_tbl("headerColor"))
        cx = lay.title.center().x()
        em = root_px()
        w = text_width(g.header, em, 700)
        title_base = baseline(lay.title.y() + css_px(7.0), css_px(20.0), em, 700)
        draw_text(p, QPointF(cx - w / 2, title_base), g.header)
        for box, icon_rect, name, off in ((lay.prev_box, lay.prev_icon, "chevron left",
                                           g.prev_disabled),
                                          (lay.next_box, lay.next_icon, "chevron right",
                                           g.next_disabled)):
            c = _tbl("disabledTextColor") if off else _tbl("headerColor")
            img = _icon.render(name, round(em), c)
            p.drawImage(QPointF(icon_rect.center().x() - em / 2, icon_rect.y()), img)
        if lay.days is not None:
            d = lay.days
            p.fillRect(QRectF(d.x(), sn(d.y()), d.width(), sn(d.bottom()) - sn(d.y())), head_bg)
            p.fillRect(QRectF(d.x(), sn(d.bottom()) - 1, d.width(), 1), RULE)
            p.setFont(font(em, 700))
            for c, name in enumerate(g.day_names):
                x0 = d.x() + c * lay.col_w
                tw = text_width(name, em, 700)
                draw_text(p, QPointF(x0 + (lay.col_w - tw) / 2,
                                     baseline(d.y() + css_px(2.8), css_px(LINE), em, 700)), name)
        # body
        for r, row in enumerate(g.rows):
            for c, cell in enumerate(row):
                rect = lay.cells[r][c]
                if exposed is not None and not exposed.meets(rect.translated(origin), em):
                    continue
                x0, y0 = sn(rect.left()), sn(rect.top())
                x1, y1 = sn(rect.right()), sn(rect.bottom())
                box = QRectF(x0, y0, x1 - x0, y1 - y0)
                bg, fg, weight = cell_style(cell)
                if bg.alpha():
                    p.fillRect(box, bg)
                if r > 0:
                    p.fillRect(QRectF(x0, y0, box.width(), 1), RULE)
                if c > 0:
                    p.fillRect(QRectF(x0, y0, 1, box.height()), RULE)
                if ring and cell.focus:
                    for edge in (QRectF(x0, y0, box.width(), 1),
                                 QRectF(x0, y1 - 1, box.width(), 1),
                                 QRectF(x0, y0, 1, box.height()),
                                 QRectF(x1 - 1, y0, 1, box.height())):
                        p.fillRect(edge, FOCUS_RING)
                p.setFont(font(em, weight))
                p.setPen(fg)
                tw = text_width(cell.text, em, weight)
                left = rect.left() + (1.0 if c > 0 else 0.0)
                inner_w = rect.width() - (1.0 if c > 0 else 0.0)
                top = rect.top() + (1.0 if r > 0 else 0.0) + float(px(TOKENS["cellPadding"]))
                draw_text(p, QPointF(left + (inner_w - tw) / 2,
                                     baseline(top, css_px(LINE), em, weight)), cell.text)
        p.restore()
        # the table's own border, over the clipped content
        p.save()
        p.translate(origin)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        from fomantic_qt._box import paint_box
        paint_box(p, QRectF(0, 0, lay.width, lay.height),
                  Box(background=QColor(0, 0, 0, 0), color=BODY,
                      border_width=(1.0,) * 4, border_color=FRAME, radius=r4))
        p.restore()

    def size(self, container: float) -> QSize:
        lay = layout(self.grid(), container)
        return QSize(round(lay.width), round(lay.height))


class _Keys:
    """Qt key -> the module's key names."""
    MAP = {Qt.Key.Key_Left: "Left", Qt.Key.Key_Right: "Right", Qt.Key.Key_Up: "Up",
           Qt.Key.Key_Down: "Down", Qt.Key.Key_Return: "Enter", Qt.Key.Key_Enter: "Enter",
           Qt.Key.Key_Escape: "Escape", Qt.Key.Key_Tab: "Tab", Qt.Key.Key_Backtab: "Tab"}


class Calendar(QWidget):
    """An inline calendar (`inline: true`): the table in a block as wide as the widget (at least
    the mode's `min-width`). The widget takes the keyboard (its container has `tabindex="0"`)."""

    changed = Signal()          # the selected date changed
    modeChanged = Signal(str)

    def __init__(self, options: Options | None = None, date: datetime | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.model = CalendarModel(options, date)
        self.view = CalendarView(self.model)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self._down: tuple | None = None

    def sizeHint(self) -> QSize:
        return self.view.size(0.0)

    def _hit(self, pos):
        return self.view.hit(pos, float(self.width()))

    @paints
    def paintEvent(self, event) -> None:
        p = open_painter(self)
        self.view.paint(p, QPointF(0, 0), float(self.width()), exposed=Exposed(event.region()))
        p.end()

    # -- pointer ----------------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:
        h = self._hit(event.position())
        if h and h[0] == "cell":
            self.model.set_focus_date(h[1].date, refresh=False)   # mouseover: no refresh
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        h = self._hit(event.position())
        if h and h[0] == "cell":
            self.model.set_focus_date(h[1].date, refresh=False)
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        event.accept()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:
        self.click_at(event.position())
        event.accept()

    def click_at(self, pos) -> bool:
        """The module's mouseup on whatever is at ``pos``; True when the date was selected."""
        h = self._hit(pos)
        done = False
        old_mode, old_date = self.model.mode, self.model.date
        if h is None:
            return False
        if h[0] == "cell":
            done = self.model.click_cell(h[1])
        elif h[0] == "title":
            self.model.click_title()
        elif h[0] == "prev":
            self.model.click_prev()
        else:
            self.model.click_next()
        self.update()
        if self.model.mode != old_mode:
            self.modeChanged.emit(self.model.mode)
        if self.model.date != old_date:
            self.changed.emit()
        return done

    # -- keyboard ---------------------------------------------------------------------------
    @holds_window
    def keyPressEvent(self, event) -> None:
        name = _Keys.MAP.get(event.key())
        if name in ("Left", "Right", "Up", "Down", "Enter"):
            old = self.model.date
            self.model.key(name)
            self.update()
            if self.model.date != old:
                self.changed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class CalendarPopup(_popup.Popup):
    """The calendar's `.ui.popup`: the table in a box without padding or border, an arrow, the
    module's 200 ms scale in / out."""

    field = Weak()

    def __init__(self, field: "CalendarField", parent: QWidget | None = None):
        super().__init__(field.input, "", "", "bottom left", "medium", False, parent,
                         hover=False)
        self.field = field
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setMouseTracking(True)

    def _container(self) -> float:
        return 0.0

    def table_size(self) -> QSize:
        return self.field.view.size(0.0)

    def style_now(self):
        s = super().style_now()
        s.box.padding = (0.0,) * 4
        s.box.border_width = (0.0,) * 4
        return s

    def measure(self, position: str):
        sz = self.table_size()
        return _popup.resolve(position, "medium", False), float(sz.width()), float(sz.height())

    def _find_position(self):
        found = None
        tried: set[str] = set()
        position = self._requested
        for _ in range(_popup.SETTINGS["max_search_depth"] + 1):
            style, width, height = self.measure(position)
            box = _popup.place(position, self.target_rect(), width, height, style.distance)
            if not _popup.offstage(box, self.boundary()):
                found = (position, box)
                break
            position = _popup.next_position(position, tried)
        return found

    def table_origin(self) -> QPointF:
        return QPointF(_popup.PAINT_OUTSET, _popup.PAINT_OUTSET)

    def _paint_popup(self, p: QPainter) -> None:
        s = self.style_now()
        rect = self.box_rect()
        from fomantic_qt._box import paint_box
        paint_box(p, rect, s.box, background=colour("#ffffff"))
        self.field.view.paint(p, rect.topLeft(), 0.0, ring=self.field.active())
        _popup.paint_arrow(p, s, rect, self._position)

    def _hit(self, pos):
        return self.field.view.hit(pos - self.table_origin(), 0.0)

    def mouseMoveEvent(self, event) -> None:
        h = self._hit(event.position())
        if h and h[0] == "cell":
            self.field.model.set_focus_date(h[1].date, refresh=False)
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        h = self._hit(event.position())
        if h and h[0] == "cell":
            self.field.model.set_focus_date(h[1].date, refresh=False)
            self.update()
        event.accept()       # mousedown is default-prevented: the input keeps its focus

    @holds_window
    def mouseReleaseEvent(self, event) -> None:
        self.field.click_popup(self._hit(event.position()))
        event.accept()


class CalendarField(QWidget):
    """``.ui.calendar`` with an ``.ui.input``: the popup opens when the input is clicked, closes
    on a click elsewhere, Escape or Tab, and a finished selection (``closable``) writes the
    formatted date into the input."""

    changed = Signal()

    def __init__(self, options: Options | None = None, date: datetime | None = None,
                 placeholder: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.model = CalendarModel(options, date)
        self.view = CalendarView(self.model)
        self.input = Input(parent=self)
        if placeholder:
            self.input.field.setPlaceholderText(placeholder)
        self.input.resize(self.input.sizeHint())
        self.resize(self.input.size())
        self._active = False
        self._popup: CalendarPopup | None = None
        self.input.clicked.connect(self._input_clicked)
        self.input.field.installEventFilter(self)
        self.input.field.textEdited.connect(self._text_edited)
        self._write_input()

    @property
    def popup(self) -> "CalendarPopup":
        """The popup, made on first use as a child of the window (it must not be clipped to the
        field)."""
        if self._popup is None:
            self._popup = CalendarPopup(self, self.window())
            self._popup.phaseChanged.connect(self._phase_changed)
        return self._popup

    def _phase_changed(self, phase: str) -> None:
        if phase == "hidden":
            QApplication.instance().removeEventFilter(self)
            self.input.field.clearFocus()          # `onHidden`: calendar.js calls `module.blur()`

    def animations(self) -> list:
        return self.popup.animations()

    def active(self) -> bool:
        """`.ui.calendar.popup.active`: set while the input has focus."""
        return self._active

    def is_open(self) -> bool:
        return self.popup.phase() in ("in", "shown")

    def show_popup(self) -> None:
        if self.popup.phase() == "hidden":
            self.model.set_focus_date(self.model.date)        # onShow
            self.model.set_mode(self.model.o.start_mode)
            QApplication.instance().installEventFilter(self)    # popup.js `bind.clickaway`
            self.popup.show_popup()

    def hide_popup(self) -> None:
        self.popup.hide_popup()

    def _write_input(self) -> None:
        self.input.field.setText(format_date(self.model.o.format_for(), self.model.date))

    def _input_clicked(self) -> None:
        if self.popup.phase() == "hidden":
            self.show_popup()
        else:
            self.hide_popup()

    def _text_edited(self, text: str) -> None:
        self.model.set_date(parse_date(text), fire_change=False)
        self.popup.update()

    def click_popup(self, hit) -> None:
        m = self.model
        old_date, old_mode = m.date, m.mode
        if hit is None:
            return
        if hit[0] == "cell":
            if m.click_cell(hit[1]) and m.o.closable:
                self._write_input()
                self.hide_popup()
        elif hit[0] == "title":
            m.click_title()
        elif hit[0] == "prev":
            m.click_prev()
        else:
            m.click_next()
        self.popup.update()
        if m.date != old_date:
            self.changed.emit()
        _ = old_mode

    @while_alive
    def eventFilter(self, obj, event) -> bool:
        t = event.type()
        if obj is self.input.field:
            if t == QEvent.Type.FocusIn:
                self._active = True
                self.popup.update()
            elif t == QEvent.Type.FocusOut:
                self._active = False
                if self.model.date is not None or not self.input.field.text():
                    self._write_input()
                self.popup.update()
            elif t == QEvent.Type.KeyPress:
                let_go_after_event(self)
                return self._key(event)
        elif t == QEvent.Type.MouseButtonRelease and self.is_open() and isinstance(obj, QWidget):
            inside = obj is self._popup or self._popup.isAncestorOf(obj)
            if not inside:
                let_go_after_event(self)
                self.hide_popup()         # `hideGracefully`: a click outside the popup
        return False

    def _key(self, event) -> bool:
        name = _Keys.MAP.get(event.key())
        if name is None:
            return False
        if name == "Tab":
            self.hide_popup()
            return False
        if self.is_open() or self.popup.phase() == "out":
            if name in ("Left", "Right", "Up", "Down"):
                old = self.model.date
                self.model.key(name)
                self.popup.update()
                if name in ("Up", "Down"):
                    event.accept()
                _ = old
                return True
            if name == "Enter":
                if self.model.key("Enter") == "selected":
                    if self.model.o.closable:
                        self._write_input()
                        self.hide_popup()
                    self.changed.emit()
                self.popup.update()
                return True
            if name == "Escape":
                self.hide_popup()
                return True
        if name in ("Up", "Down"):
            self.show_popup()
            return True
        return False

    def mousePressEvent(self, event) -> None:
        event.ignore()


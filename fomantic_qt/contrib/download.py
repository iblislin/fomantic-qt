# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""A download row: a progress bar, the size of the download as text, and one button.

``DownloadRow`` draws a download; it does not download. It has no network, no thread and no
file: the application tells it what is happening (``set_bytes``, ``set_checking``, ...) and
hears about the button (``cancelRequested``, ``retryRequested``).

It is built from the core: a ``Progress`` bar, a ``Text`` line and two ``Button`` s.

States (``DownloadRow.state``):

* ``waiting``: the download is queued or has not reported a size yet.
* ``running``: bytes arrive (``set_bytes``). The button is *Cancel*.
* ``checking``: the last byte is in and the checksum is being verified. No button.
* ``done``: finished (green). No button.
* ``failed``: red, the line shows the reason. The button is *Retry*.
* ``cancelled``: no button; start again with ``set_waiting``.

The button only asks: ``cancelRequested`` and ``retryRequested`` change nothing in the row; the
application answers with the next ``set_*`` call.

The row does not repaint at the pace of its caller. ``set_bytes`` may be called thousands of
times a second; the line, the bar and the accessible text change at most every
``REPAINT_INTERVAL_MS`` (100 ms), through a single-shot timer that runs only while a value is
waiting to be shown. The first value of a download, and every change of state, is shown at
once, and the last value is never lost.

``set_bytes`` and the other ``set_*`` methods must be called on the GUI thread (they touch
widgets and a ``QTimer``). From a worker thread, emit a signal and connect it to the row.

Texts: ``DownloadRow(texts=...)`` takes a mapping of any of ``TEXT_KEYS`` over the built-in
texts of ``locale`` (``"en"``, the default, or ``"zh-TW"``). The core has no language
selection of its own, so the language is this ``locale`` argument and nothing global.

Sizes are decimal (1 MB = 1,000,000 bytes), see ``format_size`` and ``format_progress``.

Accessibility: as in the core (``Message``, ``Header``, ``Segment``), the row sets its
accessible name and description; the core has no ``QAccessibleValueInterface`` for any
component, so the row has none either. The name is the text of the download (``Downloaded
49.5 / 109.8 MB``, or the state's text), the description the percentage (``45%``). Both change
with the throttled repaint, not with every call, so a screen reader is not flooded.

Text is shown literally. The reason of ``set_failed`` may come from a server or a file name, so
it is never interpreted: the line draws it with ``QPainter.drawText`` (no mnemonics, no markup),
the accessible name is a plain string, and a tooltip, which Qt shows as rich text when a string
looks like markup, is escaped into explicit rich text (``_tooltip``). The reason never
reaches a button. The button texts are the application's own: a ``&`` in one is read as a mnemonic
by the core's ``Button`` (``QAbstractButton.setText``), as everywhere else in the core.
"""

from __future__ import annotations

import html
import math
import time
from collections.abc import Mapping
from dataclasses import replace

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QHBoxLayout, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget)

from fomantic_qt._alive import guard
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import progress
from fomantic_qt import text as _text
from fomantic_qt._box import draw_text, font, shared_style
from fomantic_qt.button import Button
from fomantic_qt.config import css_px
from fomantic_qt.contrib.centered_progress import CenteredProgress
from fomantic_qt.progress import Progress
from fomantic_qt.text import Text, TextStyle, layout as text_layout

__all__ = ["DownloadRow", "format_size", "format_progress", "REPAINT_INTERVAL_MS", "TEXTS",
           "TEXT_KEYS", "STATES", "PERCENT_POSITIONS"]

REPAINT_INTERVAL_MS = 100
PERCENT_POSITIONS = ("end", "center")
STATES = ("waiting", "running", "checking", "done", "failed", "cancelled")

TEXTS: dict[str, dict[str, str]] = {
    "en": {"waiting": "Waiting", "downloaded": "Downloaded", "cancel": "Cancel",
           "retry": "Retry", "checking": "Checking", "done": "Done", "failed": "Failed",
           "cancelled": "Cancelled"},
    "zh-TW": {"waiting": "等待中", "downloaded": "已下載", "cancel": "取消", "retry": "重試",
              "checking": "正在檢查", "done": "已完成", "failed": "失敗", "cancelled": "已取消"},
}
TEXT_KEYS = tuple(TEXTS["en"])

_UNITS = ("B", "kB", "MB", "GB", "TB")
# The row's gaps are Fomantic's 1em and 0.5em, at the configured root em.
_GAP_EM = (14.0, 7.0)


def _monotonic() -> float:
    """The clock of the repaint limit (seconds); the tests replace it."""
    return time.monotonic()


# -- formatting ---------------------------------------------------------------------------

def _count(value, what: str) -> int:
    n = int(value)
    if n < 0:
        raise ValueError(f"{what} must not be negative, got {value!r}")
    return n


def _tenths(n: int, unit: int) -> int:
    """``n`` bytes in tenths of unit ``unit`` (1000 ** unit bytes), rounded half up."""
    size = 1000 ** unit
    return (n * 10 + size // 2) // size


def _unit_of(n: int) -> int:
    """The unit an amount of ``n`` bytes is written in: the first whose rounded one-decimal
    value is below 1000, so 999,949 bytes is ``999.9 kB`` and 999,950 bytes is ``1.0 MB``
    (never ``1000.0 kB``)."""
    unit = 0
    while unit < len(_UNITS) - 1 and _tenths(n, unit) >= 10_000:
        unit += 1
    return unit


def _in_unit(n: int, unit: int) -> str:
    if unit == 0:
        return str(n)                       # whole bytes carry no decimal
    t = _tenths(n, unit)
    return f"{t // 10}.{t % 10}"


def format_size(n_bytes: int) -> str:
    """One size, in decimal units with one decimal: ``49.5 MB``, ``1.6 GB``, ``999 B``.

    The unit is chosen from the number itself (B, kB, MB, GB, TB; 1 MB = 1,000,000 bytes) after
    rounding to one decimal, half up, so no size reads as ``1000.0 kB``. Whole bytes have no
    decimal. Raises ``ValueError`` for a negative count."""
    n = _count(n_bytes, "n_bytes")
    unit = _unit_of(n)
    return f"{_in_unit(n, unit)} {_UNITS[unit]}"


def format_progress(done: int, total: int | None) -> str:
    """``done`` of ``total`` bytes in one unit, chosen from the total: ``49.5 / 109.8 MB``,
    ``0.4 / 1.6 GB``.

    A total of 0 or ``None`` is an unknown total, and the text is the size alone
    (``49.5 MB``, its unit chosen from ``done``). A ``done`` larger than the total is written as
    it is (``2.0 / 1.0 MB``). Raises ``ValueError`` for a negative count."""
    d = _count(done, "done")
    t = 0 if total is None else _count(total, "total")
    if t == 0:
        return format_size(d)
    unit = _unit_of(t)
    return f"{_in_unit(d, unit)} / {_in_unit(t, unit)} {_UNITS[unit]}"


# -- the text line ------------------------------------------------------------------------

class _Line(Text):
    """The core ``Text`` with the two things a changing line needs and ``Text`` has not: a
    setter, and a width that does not shrink. (``Text`` has no ``set_text``; this subclass
    sets its text field itself.)

    ``centered`` is CSS ``text-align: center``, as Fomantic's ``.ui.progress > .label``: the text
    is painted at the centre of the widget. A text wider than the widget starts at the left edge
    (CSS aligns an overflowing line to the start). That form is the progress label, so its weight
    is the progress ``labelFontWeight`` variable (bold, unless ``configure(variables=...)`` set
    it); the compact line is a cell value and keeps the page's weight."""

    def __init__(self, parent: QWidget, centered: bool = False):
        super().__init__("", parent=parent)
        self._reserved = 0
        self._centered = centered

    def style_now(self) -> TextStyle:
        style = super().style_now()
        if self._centered:
            style = replace(style, font_weight=progress.label_font_weight())
        return style

    def _lengths(self) -> TextStyle:
        """``style_now()`` to read lengths and the font from: the line asks for it at each report."""
        style = shared_style(_text.resolve, (_text.TOKENS,), **self.variant)
        return replace(style, font_weight=progress.label_font_weight()) if self._centered else style

    def layout_now(self):
        return text_layout(self._lengths(), self._text)

    @paints
    def paintEvent(self, event) -> None:
        if not self._centered:
            super().paintEvent(event)
            return
        s = self.style_now()
        lay = self.layout_now()
        x = max(0.0, (self.width() - lay.width) / 2.0)
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.setOpacity(s.opacity)
        p.setFont(font(s.font_px, s.font_weight))
        p.setPen(s.color)
        draw_text(p, QPointF(x, lay.ascent), self._text)
        p.end()

    def set_line(self, text: str, error: bool = False) -> bool:
        """Show ``text`` (red for an error). Returns whether anything changed."""
        state = "error" if error else None
        if text == self._text and self.variant["state"] == state:
            return False
        self._text = text
        self.variant["state"] = state
        self.updateGeometry()
        self.update()
        return True

    def width_of(self, text: str) -> int:
        return math.ceil(text_layout(self._lengths(), text).width)

    def widest_digit(self) -> str:
        return max("0123456789", key=self.width_of)

    def reserve(self, width: int, grow_only: bool = False) -> None:
        """The width the line keeps whatever it shows (a bigger text still gets its room)."""
        width = max(width, self._reserved) if grow_only else width
        if width != self._reserved:
            self._reserved = width
            self.updateGeometry()

    def sizeHint(self) -> QSize:
        s = super().sizeHint()
        return QSize(max(s.width(), self._reserved), s.height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self._reserved, super().sizeHint().height())


def _tooltip(text: str) -> str:
    """``text`` as a tooltip that shows it literally. Qt renders a tooltip as rich text when the
    string looks like markup (``mightBeRichText``), which would load an ``<img>`` and swallow
    tags, so it is made explicit rich text with every ``&``, ``<`` and ``>`` escaped (what
    ``Qt::convertFromPlainText`` does, which PySide6 does not expose); spaces and line breaks are
    kept. Empty stays empty (no tooltip)."""
    if not text:
        return ""
    body = html.escape(text, quote=False).replace("\r\n", "\n").replace("\n", "<br>")
    return f'<p style="white-space: pre-wrap">{body}</p>'


def _normalise_locale(locale: str) -> str:
    key = str(locale).replace("_", "-").lower()
    for name in TEXTS:
        if name.lower() == key:
            return name
    raise ValueError(f"unknown locale {locale!r}, expected one of {sorted(TEXTS)}")


# -- the row ------------------------------------------------------------------------------

class DownloadRow(QWidget):
    """A progress bar, the text of a download below it, and a Cancel or Retry button.

    ``compact=True`` is the one-line form for a table cell: a thin bar and one short text
    beside it (the percentage; the state's word when it is not running), and no button. The
    text of the download is then the tooltip.

    In the normal form the text is centred under the bar, as Fomantic's ``.ui.progress >
    .label`` is, whatever ``percent_position`` is.

    ``color`` is the core ``Progress``'s bar colour (one of ``progress.COLOURS``, for example
    ``"primary"``; None, the default, is Fomantic's plain grey bar). Done and failed keep their
    green and red, which win over a colour as they do in the core.

    ``percent_position`` is where the percentage in the bar sits: ``"end"`` (the default) is the
    core's, inside the bar at its end and moving with it; ``"center"`` is ``CenteredProgress``,
    centred on the whole track with a fixed position, white where the bar is and dark where it is
    not. The compact row has no text in its bar and ignores it. Anything else raises
    ``ValueError``.

    ``cancel_variant`` is the Cancel button's ``Button`` variant: ``"default"`` (the default) is
    the grey ``ui button``, Fomantic's usual look of a cancel or deny action. ``"basic"`` is the
    white outline button. The Retry button is always ``"primary"``. An unknown variant raises
    ``ValueError``.

    ``texts`` replaces any of ``TEXT_KEYS`` (``waiting``, ``downloaded``, ``cancel``,
    ``retry``, ``checking``, ``done``, ``failed``, ``cancelled``); ``locale`` picks the built-in
    set the rest comes from (``"en"`` or ``"zh-TW"``). An unknown key or locale raises
    ``ValueError``.

    See the module docstring for the states, the repaint limit and the threading rule.
    """

    cancelRequested = Signal()
    retryRequested = Signal()

    def __init__(self, texts: Mapping[str, str] | None = None, *, locale: str = "en",
                 compact: bool = False, color: str | None = None,
                 percent_position: str = "end", cancel_variant: str = "default",
                 parent: QWidget | None = None):
        super().__init__(parent)
        merged = dict(TEXTS[_normalise_locale(locale)])
        for key, value in (texts or {}).items():
            if key not in merged:
                raise ValueError(f"unknown text {key!r}, expected one of {list(TEXT_KEYS)}")
            if not isinstance(value, str):
                raise TypeError(f"text {key!r} must be a string, got {value!r}")
            merged[key] = value
        self._texts = merged
        self._compact = bool(compact)

        self._state = "waiting"
        self._done = 0
        self._total = 0                 # 0: unknown
        self._reason = ""
        self._shown: tuple[int, int] | None = None   # the (done, total) on screen
        self._last_shown = 0.0
        self._pending = False
        self._reserved_for: int | None = None        # the total the line's width was made for
        self._base_reserve = 0

        if percent_position not in PERCENT_POSITIONS:
            raise ValueError(f"unknown percent_position {percent_position!r}, expected one of "
                             f"{PERCENT_POSITIONS}")
        self._centered = percent_position == "center" and not compact
        if self._centered:
            self._progress = CenteredProgress(0.0, width=None, auto_success=False, color=color,
                                              show_text=False, parent=self)
        else:
            self._progress = Progress(0.0, width=None, auto_success=False, show_percent=False,
                                      size="tiny" if compact else "default", color=color,
                                      parent=self)
        self._line = _Line(self, centered=not compact)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(guard(self, self._flush))

        self._cancel = Button(merged["cancel"], cancel_variant, parent=self)
        self._retry = Button(merged["retry"], "primary", parent=self)
        self._cancel.clicked.connect(self._on_cancel)
        self._retry.clicked.connect(self._on_retry)
        self._buttons: QStackedLayout | None = None

        gap, small = (round(css_px(em)) for em in _GAP_EM)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(gap)
        if compact:
            self._cancel.hide()
            self._retry.hide()
            outer.addWidget(self._progress, 1, Qt.AlignmentFlag.AlignVCenter)
            outer.addWidget(self._line, 0, Qt.AlignmentFlag.AlignVCenter)
            # The widest of the percentage and the words, so the bar keeps its length from the
            # first value to the end (in a table the column does not jump when it finishes).
            words = (merged[k] for k in ("waiting", "checking", "done", "failed", "cancelled"))
            self._base_reserve = max(self._digits_width("100%"),
                                     *(self._line.width_of(w) for w in words))
            self._line.reserve(self._base_reserve)
        else:
            column = QVBoxLayout()
            column.setSpacing(small)
            column.addWidget(self._progress)
            column.addWidget(self._line)
            outer.addLayout(column, 1)
            # One cell for whichever button is shown (and an empty page for none), so the bar
            # keeps its width when the button comes and goes.
            holder = QWidget(self)
            self._buttons = QStackedLayout(holder)
            self._buttons.setContentsMargins(0, 0, 0, 0)
            blank = QWidget(holder)
            for page in (self._cancel, self._retry, blank):
                self._buttons.addWidget(page)
            outer.addWidget(holder, 0, Qt.AlignmentFlag.AlignVCenter)
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)
        self.setSizePolicy(policy)
        self._paint_state()

    # -- read back ---------------------------------------------------------------------
    @property
    def state(self) -> str:
        """One of ``STATES``."""
        return self._state

    @property
    def percent(self) -> float:
        """Percent of the last ``set_bytes`` (0 to 100; 0 for an unknown total; 100 once
        checking or done). Not the throttled value on screen: see ``text()`` for that."""
        if self._state in ("checking", "done"):
            return 100.0
        return self._percent_of(self._done, self._total)

    def text(self) -> str:
        """The text line as it is on screen now (a pending value is not in it yet)."""
        return self._line.text()

    @property
    def cancel_button(self) -> Button:
        return self._cancel

    @property
    def retry_button(self) -> Button:
        return self._retry

    # -- input -------------------------------------------------------------------------
    def set_waiting(self) -> None:
        """Start (or start again): nothing has arrived. The bar is empty, the button Cancel."""
        self._done, self._total, self._reason = 0, 0, ""
        self._shown = None
        self._reserved_for = None
        self._line.reserve(self._base_reserve)
        self._enter("waiting")

    def set_bytes(self, done: int, total: int | None = None) -> None:
        """``done`` of ``total`` bytes have arrived (``total`` 0 or ``None``: not known).

        Call it as often as you like, **on the GUI thread**; what is on screen changes at most
        every ``REPAINT_INTERVAL_MS``, the first value at once and the last one never lost.
        Ignored once the download is checking, done, failed or cancelled (a late value from a
        worker must not bring a finished row back); ``set_waiting`` starts a new one."""
        d = _count(done, "done")
        t = 0 if total is None else _count(total, "total")
        if self._state not in ("waiting", "running"):
            return
        self._done, self._total = d, t
        if self._state == "waiting":
            self._enter("running")
            return
        if (d, t) == self._shown:
            self._stop_waiting()
            return
        elapsed_ms = (_monotonic() - self._last_shown) * 1000.0
        if elapsed_ms >= REPAINT_INTERVAL_MS:
            self._show_now()
            return
        self._pending = True
        if not self._timer.isActive():
            self._timer.start(max(1, math.ceil(REPAINT_INTERVAL_MS - elapsed_ms)))

    def set_checking(self) -> None:
        """The last byte is in; the checksum is being verified. The bar is full, no button."""
        self._enter("checking")

    def set_done(self) -> None:
        """Finished: the bar is green and full, no button."""
        self._enter("done")

    def set_failed(self, reason: str = "") -> None:
        """Failed: the bar is red and keeps its place, the line shows ``reason`` (the
        ``failed`` text when it is empty) and the button is Retry."""
        self._reason = str(reason)
        self._enter("failed")

    def set_cancelled(self) -> None:
        """Cancelled: the bar stays where it was, no button."""
        self._enter("cancelled")

    # -- the repaint limit -------------------------------------------------------------
    def _enter(self, state: str) -> None:
        """A change of state shows everything at once, and drops any value still waiting."""
        self._state = state
        self._show_now()

    def _stop_waiting(self) -> None:
        self._pending = False
        self._timer.stop()

    def _show_now(self) -> None:
        self._stop_waiting()
        self._last_shown = _monotonic()
        self._shown = (self._done, self._total)
        self._paint_state()

    def _flush(self) -> None:
        if self._pending:
            self._show_now()

    # -- what is on screen -------------------------------------------------------------
    @staticmethod
    def _percent_of(done: int, total: int) -> float:
        return min(100.0, done * 100.0 / total) if total > 0 else 0.0

    def _digits_width(self, template: str) -> int:
        """The width of ``template`` with every digit as wide as the widest digit."""
        wide = self._line.widest_digit()
        return self._line.width_of("".join(wide if c.isdigit() else c for c in template))

    def _full_text(self, done: int, total: int) -> str:
        t = self._texts
        if self._state == "running":
            return f"{t['downloaded']} {format_progress(done, total)}"
        if self._state == "failed":
            return self._reason or t["failed"]
        return t[{"waiting": "waiting", "checking": "checking", "done": "done",
                  "cancelled": "cancelled"}[self._state]]

    def _short_text(self, done: int, total: int) -> str:
        if self._state == "running":
            return f"{round(self._percent_of(done, total))}%" if total > 0 else format_size(done)
        if self._state == "failed":
            return self._texts["failed"]
        return self._full_text(done, total)

    def _reserve_width(self, total: int) -> None:
        """Keep the line as wide as the widest text a download of ``total`` bytes shows (the
        widest digit in every place), so the digits changing never move what is beside or
        round the line. Only a running download has digits; the width is made again when the
        total changes."""
        if self._state != "running" or self._reserved_for == total:
            return
        self._reserved_for = total
        if self._compact:
            template = "100%" if total > 0 else format_size(888_800_000)
        elif total > 0:
            template = f"{self._texts['downloaded']} {format_progress(total, total)}"
        else:
            template = f"{self._texts['downloaded']} {format_size(888_800_000)}"
        self._line.reserve(self._digits_width(template), grow_only=self._compact)

    def _paint_state(self) -> None:
        """Put the shown value and state into the bar, the line, the button and the
        accessible text."""
        done, total = self._shown if self._shown is not None else (0, 0)
        state = self._state
        known = total > 0
        bar = self._progress
        if state in ("checking", "done"):
            percent = 100.0
        elif state == "waiting":
            percent = 0.0
        else:
            percent = self._percent_of(done, total)
        has_text = (not self._compact and state != "waiting"
                    and (known or state in ("checking", "done")))
        if self._centered:
            bar.show_text = has_text            # the core's own text stays off
        else:
            bar.show_percent = has_text
        bar.set_percent(percent)
        bar.set_state({"done": "success", "failed": "error"}.get(state, "default"))

        self._reserve_width(total)
        full = self._full_text(done, total)
        text = self._short_text(done, total) if self._compact else full
        self._line.set_line(text, error=(state == "failed"))
        if self._compact:
            self.setToolTip(_tooltip(self._reason if state == "failed" and self._reason else full))
        else:
            self.setToolTip(_tooltip(self._reason if state == "failed" else ""))
        if self._buttons is not None:
            self._buttons.setCurrentIndex({"waiting": 0, "running": 0, "failed": 1}.get(state, 2))
        self.setAccessibleName(full)
        self.setAccessibleDescription(f"{round(percent)}%")
        self._sync_animation()

    def _sync_animation(self) -> None:
        """The bar's sheen runs while the download is in progress and the row is visible, and
        not otherwise (nothing animates in a finished row or in a hidden one)."""
        busy = self._state in ("waiting", "running", "checking")
        self._progress.active = busy and self.isVisible()
        self._progress.set_state(self._progress.state())    # re-evaluates the sheen

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_animation()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_animation()

    # -- the buttons -------------------------------------------------------------------
    def _on_cancel(self) -> None:
        self.cancelRequested.emit()

    def _on_retry(self) -> None:
        self.retryRequested.emit()

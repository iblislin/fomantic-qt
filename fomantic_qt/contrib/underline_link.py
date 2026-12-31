# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""``Link`` and ``LinkText`` with the animated underline of the website fomantic-ui.com (#97).

The line is not part of Fomantic-UI. It is what the style sheet of the website does for the links of
its documentation. Only the values are taken from there, no code of it: a line of 1 px, 1 px above
the bottom of the inline box, as wide as the text, that grows from the middle to both ends
(``scaleX`` from 0 to 1) in 0.2 s with the curve ``ease``, while its colour goes from #4183c4 to
#2c76bf. It shows while the pointer is on the link or the link has the focus, and goes back the same
way. Each line of a link that is over the end of a line has a line of its own.

Like each part of the library it does not read the setting for less motion (#93). A program that
needs less motion uses ``fomantic_qt.link``.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter

from fomantic_qt._css import Track, colour, mix
from fomantic_qt._timing import timing
from fomantic_qt.link import OUTSET, Layout, Link, LinkText

__all__ = ["UnderlineLink", "UnderlineLinkText", "DURATION_MS", "EASING"]

DURATION_MS, EASING = 200, "ease"
HEIGHT, ABOVE_BOTTOM = 1.0, 1.0
AT_REST, SHOWN = "#4183c4", "#2c76bf"


class _Underline:
    """The lines under the links of a ``LinkText``: one track for each link, 0 (no line) to 1."""

    def underline(self, index: int) -> float:
        """How much of the width of link ``index`` its line has now, from 0 to 1."""
        return self._underlines[index].value

    def underline_rects(self, index: int) -> list[QRectF]:
        """The whole line under each line of a link, in the widget."""
        return [QRectF(r.x() + OUTSET, round(r.bottom()) + OUTSET - ABOVE_BOTTOM - HEIGHT, r.width(), HEIGHT)
                for r in self.layout_now().rects(index)]

    def relayout(self) -> None:
        super().relayout()
        tracks = self.__dict__.setdefault("_underlines", [])
        for track in tracks[len(self.links()):]:
            track.drop()
        del tracks[len(self.links()):]
        for i in range(len(tracks), len(self.links())):
            tracks.append(Track(self, "underline", 0.0, timing("underline_link.line", DURATION_MS, EASING),
                                partial(self._line_frame, i)))
        for i in range(len(tracks)):
            self._aim(i)

    def _update_link(self, index: int) -> None:     # (the pointer or the focus came or went)
        super()._update_link(index)
        self._aim(index)

    def _aim(self, index: int) -> None:
        """Start the line of a link on its way to where it belongs. A hidden widget has it there at once."""
        tracks = self.__dict__.get("_underlines", ())
        if index >= len(tracks):
            return
        to = 1.0 if index == self.hover_index() or self.link_widget(index).hasFocus() else 0.0
        if self.isVisible():
            tracks[index].retarget(to)
        else:
            _end(tracks[index], to)

    def _line_frame(self, index: int) -> None:
        for r in self.underline_rects(index):
            self.update(r.toAlignedRect())

    def hideEvent(self, event) -> None:  # noqa: N802
        for track in self.__dict__.get("_underlines", ()):
            _end(track, track.end)
        super().hideEvent(event)

    def _paint_over(self, p: QPainter, lay: Layout, exposed) -> None:
        for i, track in enumerate(self._underlines):
            share = track.value
            if share <= 0.0:
                continue
            ink = mix(colour(AT_REST), colour(SHOWN), share)
            for r in self.underline_rects(i):
                if exposed.meets(r, 1.0):
                    p.fillRect(QRectF(r.x() + r.width() * (1.0 - share) / 2, r.y(), r.width() * share,
                                      r.height()), ink)


def _end(track: Track, value: float) -> None:
    track.halt()
    track.start = track.end = track.value = value


class UnderlineLink(_Underline, Link):
    """``fomantic_qt.link.Link`` with the animated underline (see the module)."""


class UnderlineLinkText(_Underline, LinkText):
    """``fomantic_qt.link.LinkText`` with the animated underline under each link (see the module)."""

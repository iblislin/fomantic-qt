# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Greedy word wrapping, the way a browser breaks a paragraph of Latin text.

Lines break at spaces only; a word wider than the line stays whole on a line
of its own (the paragraph's min-content width). Widths are the full-hinted
advances ``fomantic_qt._box.text_width`` uses, which match headless
Chromium's text layout.
"""

from __future__ import annotations

from fomantic_qt._box import text_width


def max_content(text: str, px_size: float, weight: int) -> float:
    """The paragraph's width on one line (its max-content width)."""
    return text_width(" ".join(text.split()), px_size, weight) if text.split() else 0.0


def wrap(text: str, width: float, px_size: float, weight: int) -> list[str]:
    """Break ``text`` into lines no wider than ``width`` (an overlong word excepted)."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        candidate = f"{cur} {word}"
        if text_width(candidate, px_size, weight) <= width + 1e-6:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def lu_floor(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it when it truncates: a multiple
    of 1/64 px, rounded down (em paddings, a number line-height's product)."""
    return int(v * 64 + 1e-9) / 64


def lu_round(v: float) -> float:
    """A length rounded to the nearest 1/64 px (a fixed line-height such as
    1.4285em's 19.999px, which is a 20 px line box)."""
    return int(v * 64 + 0.5) / 64

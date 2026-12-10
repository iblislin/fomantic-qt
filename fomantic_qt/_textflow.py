# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Greedy line breaking, the way a browser breaks a paragraph of text.

A line may break at a space, and between two characters when one of them is a CJK
character, except where kinsoku forbids it: a line never starts with a closing mark
(``，。、」』）；：！？`` ...) and never ends with an opening one (``「『（`` ...). A word
wider than the line stays whole on a line of its own (the paragraph's min-content width).
Which marks may start or end a line is what Chromium does (``line-break: auto``), measured
character by character with the popup component's CJK specimens; ``_NO_START`` and
``_NO_END`` hold the ones it refuses.

Widths are the full-hinted advances ``fomantic_qt._box.text_width`` uses, which match
headless Chromium's text layout.
"""

from __future__ import annotations

from fomantic_qt._box import text_width

# Characters whose script breaks between any two of them (UAX 14 class ID: Han, kana, Hangul
# syllables, the CJK symbols and the fullwidth forms).
_CJK_RANGES = ((0x2E80, 0xA4CF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFE30, 0xFE4F),
               (0xFF00, 0xFFEF), (0x20000, 0x3FFFF))
# Never the first character of a line: closing marks, the full stops and commas, and the
# ASCII ones that follow a word. Chromium lets ー ～ — ・ and the small kana start a line.
_NO_START = frozenset(
    "，。、；：？！．）〕］｝」』】〉》…‧‥々〜ゝゞヽヾ・｡､･｣”’"      # CJK and general punctuation
    "﹐﹒﹔﹕﹖﹗"                                                    # small-form variants
    ",.;:!?)]}%°′″℃\"'–-")                                       # ASCII and units
# Never the last character of a line: opening marks, currency signs and the quotes.
_NO_END = frozenset("（〔［｛「『【〈《〝“‘([{$¥￥＄£\"'")
# What CSS collapses: a newline is handled before this, any other control or no-break space
# (U+00A0, U+3000) is an ordinary character.
_SPACES = " \t\f\r"


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in _CJK_RANGES)


def _may_break(before: str, after: str) -> bool:
    """Whether a line may break between two adjacent characters of a paragraph."""
    if after in _NO_START or before in _NO_END:
        return False
    return _is_cjk(before) or _is_cjk(after)


def break_units(paragraph: str) -> list[tuple[bool, str]]:
    """A paragraph (no newline in it) as ``(space_before, text)`` units that a line break
    may separate. ``space_before`` is whether white space preceded the unit (a run of it is
    one space, and none at the paragraph's ends)."""
    units: list[list] = []
    space, last = False, ""
    for char in paragraph:
        if char in _SPACES:
            space = True
            continue
        if units and not space and not _may_break(last, char):
            units[-1][1] += char
        else:
            units.append([space and bool(units), char])
        space, last = False, char
    return [(sp, text) for sp, text in units]


def _paragraphs(text: str, hard_breaks: bool) -> list[str]:
    """The paragraphs a text is laid out as. With ``hard_breaks`` every newline starts a
    new one (CSS ``white-space: pre-line``: a blank line is a line, a final newline is not);
    without, newlines are white space and the text is one."""
    if not hard_breaks:
        return [text.replace("\r", " ").replace("\n", " ")]
    parts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not parts[-1].strip(_SPACES):
        parts.pop()
    return parts


def _line(units: list[tuple[bool, str]], first: int, last: int) -> str:
    return "".join((" " if sp and i > first else "") + t
                   for i, (sp, t) in enumerate(units[first:last], first))


def _wrap_paragraph(paragraph: str, width: float, px_size: float, weight: int) -> list[str]:
    units = break_units(paragraph)
    if not units:
        return [""]
    lines: list[str] = []
    start = 0
    for end in range(1, len(units)):
        if text_width(_line(units, start, end + 1), px_size, weight) > width + 1e-6:
            lines.append(_line(units, start, end))
            start = end
    lines.append(_line(units, start, len(units)))
    return lines


def max_content(text: str, px_size: float, weight: int, hard_breaks: bool = False) -> float:
    """The text's width on one line per paragraph (its max-content width)."""
    return max((text_width(_line(u, 0, len(u)), px_size, weight)
                for u in map(break_units, _paragraphs(text, hard_breaks)) if u), default=0.0)


def min_content(text: str, px_size: float, weight: int, hard_breaks: bool = False) -> float:
    """The width of the text's widest unbreakable unit (its min-content width)."""
    return max((text_width(t, px_size, weight)
                for u in map(break_units, _paragraphs(text, hard_breaks)) for _, t in u),
               default=0.0)


def wrap(text: str, width: float, px_size: float, weight: int,
         hard_breaks: bool = False) -> list[str]:
    """Break ``text`` into lines no wider than ``width`` (an overlong word excepted).

    ``hard_breaks``: a newline ends a line, as under CSS ``white-space: pre-line``. Off, a
    newline is white space like a space, as in an ordinary CSS paragraph."""
    lines: list[str] = []
    for paragraph in _paragraphs(text, hard_breaks):
        lines += _wrap_paragraph(paragraph, width, px_size, weight)
    return [] if lines == [""] and not hard_breaks else lines


def lu_floor(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it when it truncates: a multiple
    of 1/64 px, rounded down (em paddings, a number line-height's product)."""
    return int(v * 64 + 1e-9) / 64


def lu_round(v: float) -> float:
    """A length rounded to the nearest 1/64 px (a fixed line-height such as
    1.4285em's 19.999px, which is a 20 px line box)."""
    return int(v * 64 + 0.5) / 64

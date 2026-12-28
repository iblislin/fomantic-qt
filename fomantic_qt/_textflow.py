# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Greedy line breaking, the way a browser breaks a paragraph of text.

A line may break at a space, and between two characters when one of them is a CJK
character, except where kinsoku forbids it: a line never starts with a closing mark
(``，。、」』）；：！？`` ...) and never ends with an opening one (``「『（`` ...). A word
wider than the line stays whole on a line of its own (the paragraph's min-content width), so
it is painted past the line's end: a browser does the same unless the text sets
``overflow-wrap``, and so this is the default (``overflow_wrap="normal"``).
``overflow_wrap="anywhere"`` is the opt-in equivalent of CSS ``overflow-wrap: anywhere``: a
word that does not fit a line of its own is broken so that no line is wider than the width,
after one of ``_BREAK_AFTER`` (path separators, hyphens, underscores, dots) when the line has
one, and otherwise at a grapheme boundary. A word that fits is never broken, and a word that
is too wide first moves to a new line, as in a browser.
Which marks may start or end a line is what Chromium does (``line-break: auto``), measured
character by character with the popup component's CJK specimens; ``_NO_START`` and
``_NO_END`` hold the ones it refuses.

Widths are the full-hinted advances ``fomantic_qt._box.text_width`` uses, which match
headless Chromium's text layout.
"""

from __future__ import annotations

from PySide6.QtCore import QTextBoundaryFinder

from fomantic_qt._box import Memo, font_key, text_width

_lines = Memo(1024)         # (text, width, font): the lines of fit_lines
_wraps = Memo(1024)         # (text, width, font): kept_lines
_words = Memo(1024)         # (text, font, options): min_content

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
# CSS ``overflow-wrap`` values the flow knows, and the characters a broken word prefers to
# break after (path separators, hyphen, underscore, dot).
OVERFLOW_WRAPS = ("normal", "anywhere")
_BREAK_AFTER = frozenset("/\\-_.")


def check_overflow_wrap(value: str) -> str:
    if value not in OVERFLOW_WRAPS:
        raise ValueError(f"unknown overflow_wrap {value!r}; one of {OVERFLOW_WRAPS}")
    return value


def graphemes(text: str) -> list[str]:
    """``text`` as its user-perceived characters (Qt's UAX 29 grapheme clusters: a base
    with its combining marks, an emoji ZWJ sequence, a flag). Half a surrogate pair, as a text that
    was cut can have, is a character of its own."""
    finder = QTextBoundaryFinder(QTextBoundaryFinder.BoundaryType.Grapheme, text)
    data, cuts, out = text.encode("utf-16-le", "surrogatepass"), [0], []
    while (cut := finder.toNextBoundary()) != -1:    # offsets are UTF-16 code units
        cuts.append(cut)
    for a, b in zip(cuts, cuts[1:]):
        out.append(data[2 * a:2 * b].decode("utf-16-le", "surrogatepass"))
    return out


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


def _split_word(word: str, width: float, px_size: float, weight: int) -> list[str]:
    """A word too wide for a line as pieces that each fit it (one grapheme, however wide,
    is a piece): every piece but the last takes the line up to the last
    ``_BREAK_AFTER`` character that fits, else as many graphemes as fit."""
    cells = graphemes(word)
    pieces: list[str] = []
    pos = 0
    while pos < len(cells):
        n = 1
        while (pos + n < len(cells)
               and text_width("".join(cells[pos:pos + n + 1]), px_size, weight) <= width + 1e-6):
            n += 1
        if pos + n < len(cells):
            n = next((k for k in range(n, 0, -1) if cells[pos + k - 1] in _BREAK_AFTER), n)
        pieces.append("".join(cells[pos:pos + n]))
        pos += n
    return pieces


def _wrap_paragraph(paragraph: str, width: float, px_size: float, weight: int,
                    overflow_wrap: str = "normal") -> list[str]:
    units = break_units(paragraph)
    if not units:
        return [""]
    if overflow_wrap == "anywhere":
        split: list[tuple[bool, str]] = []
        for space, text in units:
            if text_width(text, px_size, weight) <= width + 1e-6:
                split.append((space, text))
                continue
            split += [(space and i == 0, p) for i, p in enumerate(_split_word(
                text, width, px_size, weight))]
        units = split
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


def min_content(text: str, px_size: float, weight: int, hard_breaks: bool = False,
                overflow_wrap: str = "normal") -> float:
    """The width of the text's widest unbreakable unit (its min-content width); with
    ``overflow_wrap="anywhere"`` a word breaks anywhere, so it is the widest grapheme."""
    check_overflow_wrap(overflow_wrap)
    return _words.get((text, font_key(px_size, weight), hard_breaks, overflow_wrap),
                      lambda: _widest_unit(text, px_size, weight, hard_breaks, overflow_wrap))


def _widest_unit(text: str, px_size: float, weight: int, hard_breaks: bool,
                 overflow_wrap: str) -> float:
    units = [t for u in map(break_units, _paragraphs(text, hard_breaks)) for _, t in u]
    if overflow_wrap == "anywhere":
        units = [g for t in units for g in graphemes(t)]
    return max((text_width(t, px_size, weight) for t in units), default=0.0)


def wrap(text: str, width: float, px_size: float, weight: int,
         hard_breaks: bool = False, overflow_wrap: str = "normal") -> list[str]:
    """Break ``text`` into lines no wider than ``width`` (an overlong word excepted).

    ``hard_breaks``: a newline ends a line, as under CSS ``white-space: pre-line``. Off, a
    newline is white space like a space, as in an ordinary CSS paragraph.
    ``overflow_wrap``: ``"normal"`` leaves a word wider than ``width`` whole on its line,
    as a browser does; ``"anywhere"`` breaks it as CSS ``overflow-wrap: anywhere`` (see the
    module docstring), so that no line is wider than ``width`` (but a single grapheme)."""
    check_overflow_wrap(overflow_wrap)
    lines: list[str] = []
    for paragraph in _paragraphs(text, hard_breaks):
        lines += _wrap_paragraph(paragraph, width, px_size, weight, overflow_wrap)
    return [] if lines == [""] and not hard_breaks else lines


def flow(text: str, line_height: float, px_size: float, weight: int, room) -> list[tuple[str, float, float]]:
    """``wrap`` around floated boxes: ``(line, x, y)`` for each line. ``room(y)`` is ``(x, width, more)`` for
    a line whose top is at ``y``; ``more`` is the next ``y`` with more room, or None. As in CSS, a line
    whose first word has no room goes down to there."""
    units = break_units(_paragraphs(text, False)[0])
    out: list[tuple[str, float, float]] = []
    y, start = 0.0, 0
    while start < len(units):
        x, width, more = room(y)
        end = start + 1
        while end < len(units) and text_width(_line(units, start, end + 1), px_size, weight) <= width + 1e-6:
            end += 1
        if more is not None and text_width(_line(units, start, end), px_size, weight) > width + 1e-6:
            y = more
            continue
        out.append((_line(units, start, end), x, y))
        y, start = y + line_height, end
    return out


def kept_lines(text: str, width: float, px_size: float, weight: int) -> list[str]:
    """``wrap(text, width, px_size, weight)``, remembered."""
    return list(_wraps.get((text, width, font_key(px_size, weight)),    # a copy: the caller's own
                           lambda: wrap(text, width, px_size, weight)))


def fit_lines(text: str, width: float, px_size: float, weight: int,
              overflow_wrap: str = "normal") -> list[str]:
    """The lines of a text that is at least one line tall (an empty one too): the text itself
    when it fits on one line, else ``wrap``."""
    if text_width(text, px_size, weight) <= width + 1e-6:
        return [text]
    return list(_lines.get((text, width, font_key(px_size, weight), overflow_wrap),   # a copy: callers add
                           lambda: wrap(text, width, px_size, weight,
                                        overflow_wrap=overflow_wrap) or [text]))


def lu_floor(v: float) -> float:
    """A length as Chromium's LayoutUnit stores it when it truncates: a multiple
    of 1/64 px, rounded down (em paddings, a number line-height's product)."""
    return int(v * 64 + 1e-9) / 64


def lu_round(v: float) -> float:
    """A length rounded to the nearest 1/64 px (a fixed line-height such as
    1.4285em's 19.999px, which is a 20 px line box)."""
    return int(v * 64 + 0.5) / 64

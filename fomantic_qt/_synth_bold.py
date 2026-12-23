# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Bold text in a face that has no Bold, measured and painted the way Chromium does it.

A bold request often ends at a face with a Regular only: a CJK fallback font, or the only face
of an application's own family. Both sides then make the bold themselves, and differently:

- Chromium lays the text out with the regular advances, and Skia fills each outline and strokes
  it with a pen of 1/24 of the font size (at 9 px and below) to 1/32 of it (at 36 px and above),
  centred on the outline.
- Qt (FreeType) grows the outline up and to the right by 1/24 of the size, adds that to the
  hinted advance (14 px becomes 15 px), and does neither once a glyph is drawn larger than 64
  device px, where it paints the outline: the same text is then regular weight.

So a glyph of such a face is measured here with its regular advance (``excess``) and painted as
the outline of the regular face under Skia's pen (``layout`` and ``Layout.paint``), at any size.
Text whose every glyph comes from a face that is bold itself is left to Qt: ``excess`` is 0 and
``layout`` is None, so nothing changes for it.

The rule for "has no Bold" is Chromium's: a weight of 600 or more is asked for and the face's
own weight (OS/2 ``usWeightClass``) is below 600. Left to Qt are a variable font (its weight axis
makes the bold), a glyph with no outline (a colour emoji, a bitmap font) and a face that Qt does
not give back by its name.

All this is measured with FreeType only. ``tools/measure_synth_bold.py`` asks the same of
DirectWrite (Windows) and CoreText (macOS); nobody has run it there yet.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (QFont, QGlyphRun, QGuiApplication, QPainter, QPainterPath,
                           QPainterPathStroker, QRawFont, QTextLayout, QTransform)

BOLD_FROM = 600          # CSS: a request this heavy is synthesised from a lighter face
OUTLINE_PX = 512         # outlines are read at this size, unhinted, and scaled
TEXT_PX = 1000           # a fractional size is drawn by Qt at this one (_box.EXACT_TEXT_PX)
# Skia's fake bold: the pen's width as a fraction of the font size, linear between two sizes.
_PEN_PX = (9.0, 36.0)
_PEN_EM = (1 / 24, 1 / 32)
_LAYOUTS = 2048          # texts and outlines kept (least recently used goes first)
_OUTLINES = 1024


def pen_em(px_size: float) -> float:
    """The width of Skia's pen, as a fraction of the font size, at a size in device px."""
    t = (px_size - _PEN_PX[0]) / (_PEN_PX[1] - _PEN_PX[0])
    return _PEN_EM[0] + (_PEN_EM[1] - _PEN_EM[0]) * min(max(t, 0.0), 1.0)


def _table(raw: QRawFont, tag: str) -> bytes:
    return raw.fontTable(tag).data()


def _own_weight(raw: QRawFont) -> int:
    """The face's weight, from OS/2 or (a font without that table) the bold bit of ``head``."""
    os2 = _table(raw, "OS/2")
    if len(os2) >= 6:
        return int.from_bytes(os2[4:6], "big")
    head = _table(raw, "head")
    return 700 if len(head) >= 46 and head[45] & 1 else 400


def _has_weight_axis(raw: QRawFont) -> bool:
    fvar = _table(raw, "fvar")
    if len(fvar) < 16:
        return False
    at, count, size = (int.from_bytes(fvar[i:i + 2], "big") for i in (4, 8, 10))
    return any(fvar[at + i * size:at + i * size + 4] == b"wght" for i in range(count))


def _regular(raw: QRawFont, f: QFont) -> QRawFont | None:
    """The face of ``raw`` with nothing synthesised, at the size and hinting of ``f``."""
    for style in (None, raw.styleName()):
        g = QFont(raw.familyName())
        if f.pixelSize() > 0:
            g.setPixelSize(f.pixelSize())
        else:
            g.setPointSizeF(f.pointSizeF())
        g.setHintingPreference(f.hintingPreference())
        g.setItalic(f.italic())
        if style:
            g.setStyleName(style)
        found = QRawFont.fromFont(g)
        # the name may lead to another file of the family: only the same face will do
        if (found.isValid() and _table(found, "head") == _table(raw, "head")
                and found.familyName() == raw.familyName()):
            return found
    return None


def _face_key(raw: QRawFont) -> bytes:
    """What tells one face from another (``head`` holds the file's checksum)."""
    return b"\0".join((_table(raw, "head"), raw.familyName().encode(), raw.styleName().encode()))


@dataclass(frozen=True)
class _Glyph:
    x: float                    # the pen position, from the text's origin on the baseline
    y: float
    index: int
    face: bytes                 # _face_key
    regular: QRawFont | None    # set: the bold is synthesised, from this face


class Layout:
    """One line of text in which some glyph's bold is synthesised."""

    def __init__(self, f: QFont, text: str, glyphs: list[_Glyph], excess: float):
        self._font, self._text, self._glyphs, self.excess = f, text, glyphs, excess
        self._real_faces: dict[bytes, QRawFont] | None = None

    def _places(self, p: QPainter, pos: QPointF) -> list[QPointF]:
        """Where each glyph goes, for a baseline that starts at ``pos``. Chromium puts every
        glyph at a whole device px across, so a text that only moves and does not scale or turn
        does too; down, ``pos`` is taken as it is (``_box.baseline`` makes it whole)."""
        at = [QPointF(pos.x() + g.x, pos.y() + g.y) for g in self._glyphs]
        t, ratio = p.transform(), p.device().devicePixelRatioF()
        if (t.m11(), t.m12(), t.m21(), t.m22()) != (1.0, 0.0, 0.0, 1.0):
            return at
        dx = t.dx()
        return [QPointF(math.floor((q.x() + dx) * ratio + 0.5) / ratio - dx, q.y()) for q in at]

    def paint(self, p: QPainter, pos: QPointF, px: float) -> None:
        """Paint the text with its baseline starting at ``pos``, in the painter's pen colour.
        ``px`` is the CSS size."""
        places = self._places(p, pos)
        width = pen_em(px * p.device().devicePixelRatioF())
        colour = p.pen().color()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for g, at in zip(self._glyphs, places, strict=True):
            if g.regular is not None:
                p.save()
                p.translate(at)
                p.scale(px / OUTLINE_PX, px / OUTLINE_PX)
                p.fillPath(_bold_outline(g, width), colour)
                p.restore()
        p.restore()
        self._paint_real(p, places, px)

    def _paint_real(self, p: QPainter, places: list[QPointF], px: float) -> None:
        """The glyphs that need no help, by Qt, unhinted and at the exact size, as
        ``fomantic_qt._box.draw_text`` draws a text: a fractional size from TEXT_PX."""
        if all(g.regular is not None for g in self._glyphs):
            return
        k = 1.0 if float(px).is_integer() else px / TEXT_PX
        if self._real_faces is None:
            f = QFont(self._font)
            f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
            f.setPixelSize(round(px / k))
            self._real_faces = {_face_key(r.rawFont()): r.rawFont()
                                for r in _lay_out(f, self._text)[0]}
        p.save()
        p.scale(k, k)
        for face, raw in self._real_faces.items():
            mine = [(g.index, at / k) for g, at in zip(self._glyphs, places, strict=True)
                    if g.regular is None and g.face == face]
            if mine:
                run = QGlyphRun()
                run.setRawFont(raw)
                run.setGlyphIndexes([index for index, _ in mine])
                run.setPositions([at for _, at in mine])
                p.drawGlyphRun(QPointF(0.0, 0.0), run)
        p.restore()


_outlines: OrderedDict[tuple, QPainterPath] = OrderedDict()


def _bold_outline(g: _Glyph, width_em: float) -> QPainterPath:
    key = (g.face, g.index, round(width_em, 5))
    if key in _outlines:
        _outlines.move_to_end(key)
        return _outlines[key]
    f = QFont()
    f.setPixelSize(OUTLINE_PX)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    raw = _regular(g.regular, f) or g.regular
    k = OUTLINE_PX / raw.pixelSize()
    path = _stroke_and_fill(QTransform.fromScale(k, k).map(raw.pathForGlyph(g.index)),
                            width_em * OUTLINE_PX)
    _outlines[key] = path
    if len(_outlines) > _OUTLINES:
        _outlines.popitem(last=False)
    return path


def _stroke_and_fill(outline: QPainterPath, width: float) -> QPainterPath:
    """The outline filled and stroked, as one path with no overlap: where two contours overlap
    within a pixel Qt's rasteriser adds their coverage up, and small text would come out too
    dark."""
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    return stroker.createStroke(outline).united(outline)


def _lay_out(f: QFont, text: str) -> tuple[list[QGlyphRun], float]:
    """The glyph runs of a text on one line, and the line's baseline."""
    lay = QTextLayout(text, f)
    lay.beginLayout()
    line = lay.createLine()
    lay.endLayout()
    return (lay.glyphRuns(), line.y() + line.ascent()) if line.isValid() else ([], 0.0)


def _build(f: QFont, text: str) -> Layout | None:
    """Lay the text out with the hinted advances of ``fomantic_qt._box.text_width``; None if no
    glyph of it is synthesised."""
    runs, base = _lay_out(f, text)
    cells = []      # (x, y, index, face, regular face or None, excess advance)
    for run in runs:
        bold, indexes = run.rawFont(), run.glyphIndexes()
        regular = None
        if _own_weight(bold) < BOLD_FROM and not _has_weight_axis(bold):
            regular = _regular(bold, f)
        more = [0.0] * len(indexes)
        if regular is not None:
            more = [a.x() - b.x() for a, b in zip(bold.advancesForGlyphIndexes(indexes),
                                                  regular.advancesForGlyphIndexes(indexes))]
        for at, index, extra in zip(run.positions(), indexes, more, strict=True):
            own = regular
            if (own is not None and own.pathForGlyph(index).isEmpty()
                    and not own.boundingRect(index).isEmpty()):
                own = None      # a colour or bitmap glyph has no outline to stroke
            cells.append((at.x(), at.y() - base, index, _face_key(bold), own, extra))
    if all(c[4] is None and c[5] == 0.0 for c in cells):
        return None
    glyphs, excess = [], 0.0
    for x, y, index, face, own, extra in sorted(cells, key=lambda c: c[0]):
        glyphs.append(_Glyph(x - excess, y, index, face, own))
        excess += extra
    return Layout(f, text, glyphs, excess)


_layouts: OrderedDict[tuple[str, str], Layout | None] = OrderedDict()
_ascii_plain: dict[str, bool] = {}
_hooked = False


def clear() -> None:
    """Forget every answer. Runs when the application's fonts change: another face may then be
    the one Qt resolves."""
    _layouts.clear()
    _ascii_plain.clear()
    _outlines.clear()


def _is_ascii_plain(f: QFont) -> bool:
    """Whether the primary face is bold itself and has all of printable ASCII: most texts are
    answered by this alone."""
    raw = QRawFont.fromFont(f)
    return (raw.isValid() and (_own_weight(raw) >= BOLD_FROM or _has_weight_axis(raw))
            and all(raw.supportsCharacter(chr(c)) for c in range(0x20, 0x7F)))


def layout(f: QFont, text: str) -> Layout | None:
    """The text's layout if some glyph's bold is synthesised in font ``f`` (made with full
    hinting, ``fomantic_qt._box.font(..., hinting=True)``), else None."""
    global _hooked
    if int(f.weight()) < BOLD_FROM or not text:
        return None
    if not _hooked and QGuiApplication.instance() is not None:
        QGuiApplication.instance().fontDatabaseChanged.connect(clear)
        _hooked = True
    key = "|".join((f.key(), *f.families()))    # QFont.key() names the first family only
    if text.isascii():
        if key not in _ascii_plain:
            _ascii_plain[key] = _is_ascii_plain(f)
        if _ascii_plain[key]:
            return None
    if (key, text) in _layouts:
        _layouts.move_to_end((key, text))
        return _layouts[key, text]
    made = _layouts[key, text] = _build(f, text)
    if len(_layouts) > _LAYOUTS:
        _layouts.popitem(last=False)
    return made


def excess(f: QFont, text: str) -> float:
    """How much wider Qt measures ``text`` in font ``f`` (made with full hinting) than Chromium
    does, because of the synthesised bold."""
    lay = layout(f, text)
    return 0.0 if lay is None else lay.excess

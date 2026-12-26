# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Three CJK font families made for the tests, so that no test depends on the fonts of the machine.

``NO_BOLD`` has a Regular face only: a bold text in it is synthesised, by Qt and by the browser.
``WITH_BOLD`` has a Regular and a real Bold face: nothing is synthesised. ``TALL`` has a Regular face
whose ascent and descent are those of Noto Sans CJK, larger than the Latin face's: a line with one of its
characters is higher. All have the eight characters of ``CHARS``, one em wide as a CJK font's are, and
nothing else.

The faces are built at run time from the bundled "FQT Latin" (``cmap``, ``hmtx``, ``name`` and
the checksums are rewritten with ``struct``; the characters are drawn as Latin capitals, which is
of no importance here) and are written to a temporary directory. They are not distributed.
"""

from __future__ import annotations

import functools
import io
import struct
import tempfile
from pathlib import Path
from unittest import mock

from fomantic_qt.fonts import FONT_DIR

NO_BOLD = "FQT Test NoBold"
WITH_BOLD = "FQT Test WithBold"
TALL = "FQT Test Tall"
TALL_ASCENT, TALL_DESCENT = 1.16, 0.288     # em
CHARS = "新增文件逐字稿中"


def latin(family: str) -> str:
    """The bundled Latin, Regular and Bold, under a name that belongs to ``family``: as the
    first family of a list it makes ``family`` the fallback for the CJK characters. (Qt keeps a
    first family's fallback faces: one name before two families would give the first's for
    both.)"""
    return f"{family} Latin"


_SHAPES = "HEARBGSK"
_LAYOUT_TABLES = ("GPOS", "GSUB", "GDEF", "FFTM")   # kerning and ligatures of the Latin letters


def _tables(data: bytes) -> dict[str, bytes]:
    out = {}
    for i in range(struct.unpack(">H", data[4:6])[0]):
        tag, _sum, offset, length = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
        out[tag.decode("latin-1")] = data[offset:offset + length]
    return out


def _checksum(data: bytes) -> int:
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def _sfnt(tables: dict[str, bytes]) -> bytes:
    tags = sorted(tables)
    n = len(tags)
    power = n.bit_length() - 1
    head = struct.pack(">IHHHH", 0x00010000, n, 16 << power, power, 16 * n - (16 << power))
    records, body, offset = b"", b"", 12 + 16 * n
    for tag in tags:
        data = tables[tag]
        records += struct.pack(">4sIII", tag.encode("latin-1"), _checksum(data), offset, len(data))
        padded = data + b"\0" * (-len(data) % 4)
        body, offset = body + padded, offset + len(padded)
    return head + records + body


def _glyph_ids(cmap: bytes, chars: str) -> list[int]:
    """The glyphs of BMP characters in a font's format 4 subtable."""
    for i in range(struct.unpack(">H", cmap[2:4])[0]):
        at = struct.unpack(">HHI", cmap[4 + 8 * i:12 + 8 * i])[2]
        if struct.unpack(">H", cmap[at:at + 2])[0] == 4:
            break
    else:
        raise AssertionError("no format 4 cmap")
    seg = struct.unpack(">H", cmap[at + 6:at + 8])[0] // 2

    def u16(where: int) -> int:
        return struct.unpack(">H", cmap[where:where + 2])[0]
    out = []
    for char in chars:
        code = ord(char)
        k = next(k for k in range(seg) if u16(at + 14 + 2 * k) >= code)
        start = u16(at + 16 + 2 * seg + 2 * k)
        delta = u16(at + 16 + 4 * seg + 2 * k)
        ro_at = at + 16 + 6 * seg + 2 * k
        ro = u16(ro_at)
        gid = (code + delta) & 0xFFFF if not ro else u16(ro_at + ro + 2 * (code - start))
        assert start <= code and gid, char
        out.append(gid)
    return out


def _cmap(mapping: dict[int, int]) -> bytes:
    """A format 4 subtable (one segment per character) under the Windows Unicode encoding."""
    segments = [(c, c, (g - c) & 0xFFFF) for c, g in sorted(mapping.items())]
    segments.append((0xFFFF, 0xFFFF, 1))
    n = len(segments)
    power = n.bit_length() - 1
    body = struct.pack(">HHHH", 2 * n, 2 << power, power, 2 * n - (2 << power))
    body += struct.pack(f">{n}H", *(e for _, e, _ in segments)) + b"\0\0"
    body += struct.pack(f">{n}H", *(s for s, _, _ in segments))
    body += struct.pack(f">{n}H", *(d for _, _, d in segments)) + b"\0\0" * n
    sub = struct.pack(">HHH", 4, 6 + len(body), 0) + body
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub


def _name(family: str, style: str) -> bytes:
    names = {1: family, 2: style, 4: f"{family} {style}", 6: f"{family}-{style}".replace(" ", "")}
    records, text = b"", b""
    for name_id, value in names.items():
        raw = value.encode("utf-16-be")
        records += struct.pack(">6H", 3, 1, 0x409, name_id, len(raw), len(text))
        text += raw
    return struct.pack(">HHH", 0, len(names), 6 + len(records)) + records + text


def _wide(hmtx: bytes, hhea: bytes, gids: list[int], advance: int) -> bytes:
    n = struct.unpack(">H", hhea[34:36])[0]
    out = bytearray(hmtx)
    for gid in gids:
        assert gid < n
        out[4 * gid:4 * gid + 2] = struct.pack(">H", advance)
    return bytes(out)


def _build(source: str, family: str, style: str) -> bytes:
    tables = {k: v for k, v in _tables((FONT_DIR / source).read_bytes()).items()
              if k not in _LAYOUT_TABLES}
    gids = _glyph_ids(tables["cmap"], _SHAPES)
    upem = struct.unpack(">H", tables["head"][18:20])[0]
    tables["hmtx"] = _wide(tables["hmtx"], tables["hhea"], gids, upem)
    tables["cmap"] = _cmap(dict(zip(map(ord, CHARS), gids, strict=True)))
    return _named(tables, family, style)


def _build_tall(source: str, family: str, style: str) -> bytes:
    tables = _tables(_build(source, family, style))
    upem = struct.unpack(">H", tables["head"][18:20])[0]
    up, down = round(TALL_ASCENT * upem), round(TALL_DESCENT * upem)
    hhea, os2 = tables["hhea"], tables["OS/2"]
    tables["hhea"] = hhea[:4] + struct.pack(">hhh", up, -down, 0) + hhea[10:]
    tables["OS/2"] = os2[:68] + struct.pack(">hhhHH", up, -down, 0, up, down) + os2[78:]
    return _named(tables, family, style)


def _rename(source: str, family: str, style: str) -> bytes:
    return _named(_tables((FONT_DIR / source).read_bytes()), family, style)


def _named(tables: dict[str, bytes], family: str, style: str) -> bytes:
    tables["name"] = _name(family, style)
    tables["head"] = tables["head"][:8] + b"\0" * 4 + tables["head"][12:]
    adjust = (0xB1B0AFBA - _checksum(_sfnt(tables))) & 0xFFFFFFFF
    tables["head"] = tables["head"][:8] + struct.pack(">I", adjust) + tables["head"][12:]
    return _sfnt(tables)


@functools.lru_cache(maxsize=None)
def files() -> dict[tuple[str, int], Path]:
    """(family, weight) -> a font file, written once per process."""
    files.keep = tempfile.TemporaryDirectory(prefix="fqt-test-faces-")   # removed at exit
    out = {}
    for family, weight, build in (
            (NO_BOLD, 400, _build), (WITH_BOLD, 400, _build), (WITH_BOLD, 700, _build),
            (TALL, 400, _build_tall),
            *((latin(f), w, _rename) for f in (NO_BOLD, WITH_BOLD, TALL) for w in (400, 700))):
        style = "Bold" if weight == 700 else "Regular"
        out[family, weight] = Path(files.keep.name) / f"{family.replace(' ', '')}-{style}.ttf"
        out[family, weight].write_bytes(build(f"FQTLatin-{style}.ttf", family, style))
    return out


@functools.lru_cache(maxsize=None)
def load() -> None:
    """Start the application if need be, and register the faces with Qt."""
    from PySide6.QtGui import QFontDatabase

    from harness import qt_driver
    qt_driver.app()
    for (family, _weight), path in files().items():
        font_id = QFontDatabase.addApplicationFont(str(path))
        got = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else None
        assert got == [family], (path, got)


def css() -> str:
    """``@font-face`` rules with the same files for the browser (a page at a ``file:`` URL)."""
    return "\n".join(f'@font-face {{ font-family: "{family}"; font-weight: {weight}; '
                     f'src: url("{path.as_uri()}"); }}'
                     for (family, weight), path in files().items())


# -- the same text on both sides --------------------------------------------------------------

# whole sizes, sizes a `configure(em_px=...)` or an em token makes, and two Qt draws as outlines
SIZES = (9, 11, 12, 12.75, 14, 14.5, 17, 18, 21.857, 24, 30.5, 36, 43.7, 64, 72)
TEXT = "新增文件"
MIXED = "新a增文Wafer"
ROW, LEFT, TOP = 120, 10, 4     # each size's row on the page, and the text's place in it


def in_family(family: str):
    """The library's text families for a test: the Latin face, then ``family`` for the CJK."""
    from fomantic_qt import config
    return mock.patch.object(config, "_families", (latin(family), family))


def rows(family: str, weight: int, text: str) -> str:
    """The text once per size, as the elements ``s0``, ``s1``, ..."""
    return "".join(
        f'<span id="s{i}" style="position: absolute; left: {LEFT}px; top: {i * ROW + TOP}px; '
        f"white-space: nowrap; line-height: 1; color: #000; "
        f"font-family: '{latin(family)}', '{family}'; font-size: {px}px; "
        f'font-weight: {weight}">{text}</span>' for i, px in enumerate(SIZES))


def in_browser(body: str, style: str = "", scale: int = 1, height: int = 600) -> dict:
    """``{"rects": {id: rect}, "image": grey PIL image}`` of a page with ``body`` in the
    reference browser."""
    from PIL import Image
    from playwright.sync_api import sync_playwright

    from harness.browser_driver import CHROMIUM_ARGS
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        page_file = Path(tmp) / "page.html"
        page_file.write_text(f'<!DOCTYPE html><meta charset="utf-8"><style>{css()}\n{style}\n'
                             f"body {{ margin: 0; background: #fff; }}</style>{body}",
                             encoding="utf-8")
        browser = pw.chromium.launch(args=CHROMIUM_ARGS)
        page = browser.new_page(viewport={"width": 600, "height": height},
                                device_scale_factor=scale)
        page.goto(page_file.as_uri())
        page.evaluate("document.fonts.ready.then(() => 1)")
        rects = page.evaluate(
            "Object.fromEntries([...document.querySelectorAll('[id]')].map(e => "
            "{const r = e.getBoundingClientRect(); return [e.id, {x: r.x, y: r.y, "
            "width: r.width, height: r.height}]}))")
        image = Image.open(io.BytesIO(page.screenshot())).convert("L")
        browser.close()
    return {"rects": rects, "image": image}

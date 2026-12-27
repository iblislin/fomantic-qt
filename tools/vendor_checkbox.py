# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Regenerate the font of the check and the dash, ``fomantic_qt/assets/fonts/fomantic/Checkbox.ttf``.

    python -I tools/vendor_checkbox.py [--source FILE]

It needs the standard library only. The input is ``dist/components/checkbox.css`` of Fomantic-UI 2.9.4
(``--source``, default: the pinned npm install under ``reference/node_modules``). The font is in it as a
data URI, a WOFF 1 file, and the tool checks its sha256.

Why TrueType: Qt on Windows does not load WOFF (``QFontDatabase.addApplicationFont`` returns -1, #110).
Only the container changes. A WOFF 1 file is a TrueType file whose tables are compressed one by one: the
tool unpacks each table and changes no byte of it. ``tests/test_checkbox_assets.py`` compares them.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import re
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fomantic_qt" / "assets" / "fonts" / "fomantic" / "Checkbox.ttf"
DEFAULT_SOURCE = (ROOT / "reference" / "node_modules" / "fomantic-ui" / "dist" / "components"
                  / "checkbox.css")
WOFF_SHA256 = "977717a46540c69ee7d4935a0f15ddad7311b7fc3a0390cd32ed4a298454bcdd"
FILE_CHECKSUM = 0xB1B0AFBA      # the sum of a whole TrueType file, by the specification


def woff_of(css: str) -> bytes:
    """The WOFF file in the data URI of ``checkbox.css``."""
    m = re.search(r'font-family: Checkbox;\s*src: url\("data:application/font-woff;[^,"]*base64,([^"]+)"', css)
    if m is None:
        raise SystemExit("no data URI of the Checkbox font")
    return base64.b64decode(m.group(1))


def tables_of(woff: bytes) -> dict[bytes, tuple[int, bytes]]:
    """{tag: (checksum, content)} of a WOFF 1 file, unpacked, in the order of the file."""
    signature, _flavour, length, count = struct.unpack(">4sIIH", woff[:14])
    if signature != b"wOFF" or length != len(woff):
        raise SystemExit("not a whole WOFF 1 file")
    out = {}
    entries = [struct.unpack(">4s4I", woff[44 + 20 * i:64 + 20 * i]) for i in range(count)]
    for tag, offset, packed, size, checksum in sorted(entries, key=lambda entry: entry[1]):
        data = woff[offset:offset + packed]
        out[tag] = checksum, zlib.decompress(data) if packed < size else data
        if len(out[tag][1]) != size:
            raise SystemExit(f"table {tag!r} has the wrong size")
    return out


def convert(woff: bytes) -> bytes:
    """The same font as a plain TrueType file: a table directory, then the tables, each at a multiple of 4.
    They have the order of the WOFF file, which is that of the original: ``head`` has a checksum of the whole
    file, and the places of the tables count in it."""
    tables = tables_of(woff)
    power = len(tables).bit_length() - 1
    search = 16 << power
    head = woff[4:8] + struct.pack(">4H", len(tables), search, power, 16 * len(tables) - search)
    places, body, start = {}, b"", 12 + 16 * len(tables)
    for tag, (checksum, data) in tables.items():
        places[tag] = struct.pack(">4s3I", tag, checksum, start + len(body), len(data))
        body += data + bytes(-len(data) % 4)
    font = head + b"".join(places[tag] for tag in sorted(places)) + body
    if sum(struct.unpack(f">{len(font) // 4}I", font)) & 0xFFFFFFFF != FILE_CHECKSUM:
        raise SystemExit("the checksum of the font file is wrong")
    return font


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    woff = woff_of(ap.parse_args().source.read_text(encoding="utf-8"))
    got = hashlib.sha256(woff).hexdigest()
    if got != WOFF_SHA256:
        raise SystemExit(f"the WOFF file: sha256 {got} is not the pinned {WOFF_SHA256}")
    ttf = convert(woff)
    OUT.write_bytes(ttf)
    print(f"wrote {OUT.relative_to(ROOT)}, {len(ttf)} bytes, sha256 {hashlib.sha256(ttf).hexdigest()}")


if __name__ == "__main__":
    main()

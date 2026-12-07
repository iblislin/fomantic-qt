# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Regenerate the bundled Noto assets under ``fomantic_qt/noto/``.

    python -I tools/vendor_noto.py [--cache DIR]

Needs ``fonttools`` (a build-time tool only; the library and the harness never import it).
Every upstream file is fetched from its official repository at a pinned commit / tag and
checked against a pinned sha256, so the output is reproducible: a changed upstream byte stops
the run instead of silently changing what is shipped. Downloads are cached in ``--cache``
(default: ``tools/.cache``, git-ignored) and are never needed at run time.

Outputs (licences: docs/acceptance-spec.md, NOTICE):

- ``noto/emoji/NotoEmoji-subset.ttf``: Noto Emoji (monochrome, v3.002, SIL OFL 1.1) instanced
  at wght 400 and subset to ``EMOJI`` (a Modified Version under the OFL; it keeps the name,
  the OFL declares no Reserved Font Name), plus ``noto/emoji/OFL.txt``.
- ``noto/flags/<code>.png``: the flag bitmaps of Noto Color Emoji's flags-only font (font
  version 2.057, SIL OFL 1.1), extracted unmodified from its CBDT strike (136 x 128 px each) for
  ``FLAGS``, plus the font's licence and the public-domain notice of the region-flags project
  the artwork comes from.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fomantic_qt" / "noto"

# google/fonts, "Update Noto Emoji to the 3.002 release".
FONTS_COMMIT = "b979dba422e445492b0eb9951ac52ee0b4d648c3"
FONTS_RAW = f"https://raw.githubusercontent.com/google/fonts/{FONTS_COMMIT}/ofl/notoemoji/"
# googlefonts/noto-emoji tag v2026-09-24-unicode18_0.
EMOJI_TAG = "v2026-09-24-unicode18_0"
EMOJI_COMMIT = "e20cbc2bbec1926686be9f9bee7d1d2cfa1fea0e"
EMOJI_RAW = f"https://raw.githubusercontent.com/googlefonts/noto-emoji/{EMOJI_TAG}/"

SOURCES: dict[str, tuple[str, str]] = {   # name -> (url, sha256)
    "NotoEmoji[wght].ttf": (
        FONTS_RAW + "NotoEmoji%5Bwght%5D.ttf",
        "de6c18832938afc99caf132b39d6a30a19bac7f2e812e28db2535b4608d27551"),
    "NotoEmoji-OFL.txt": (
        FONTS_RAW + "OFL.txt",
        "500bb1ccf43df7bbb522112f9133a52b16e1c35e809632f5d8609b179152de5b"),
    "NotoColorEmoji-flagsonly.ttf": (
        EMOJI_RAW + "2D/fonts/NotoColorEmoji-flagsonly.ttf",
        "6d3b266ee9631119cd6fea9eea7ea2226874a441532e18908c5b839322f3c5dd"),
    "NotoColorEmoji-LICENSE.txt": (
        EMOJI_RAW + "2D/fonts/LICENSE",
        "6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2"),
    "region-flags-LICENSE.txt": (
        EMOJI_RAW + "third_party/region-flags/LICENSE",
        "73af5be6e2ea006b75bebfd2f463f252c5ce8c94024c639dbdd97f0456272a5a"),
}

def _names():
    """fomantic_qt/_noto_names.py (plain data) loaded by path, so the tool needs no Qt."""
    spec = importlib.util.spec_from_file_location("_noto_names",
                                                  ROOT / "fomantic_qt" / "_noto_names.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NAMES = _names()
EMOJI: dict[str, int] = NAMES.EMOJI          # Fomantic name -> code point
FLAGS: tuple[str, ...] = NAMES.FLAG_CODES    # ISO 3166-1 alpha-2 codes


def fetch(name: str, cache: Path) -> bytes:
    url, want = SOURCES[name]
    path = cache / name
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r:   # noqa: S310 (pinned https URL)
            path.write_bytes(r.read())
    data = path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        raise SystemExit(f"{name}: sha256 {got} is not the pinned {want} ({url})")
    return data


def subset_emoji(data: bytes) -> bytes:
    from fontTools import subset
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    font = instancer.instantiateVariableFont(
        TTFont(io.BytesIO(data), recalcTimestamp=False), {"wght": 400})
    options = subset.Options()
    options.layout_features = []          # one code point, one glyph: no GSUB / GPOS needed
    options.name_IDs = ["*"]              # keep the copyright and licence records (OFL)
    options.notdef_outline = True
    options.glyph_names = False
    options.hinting = False
    sub = subset.Subsetter(options)
    sub.populate(unicodes=sorted(EMOJI.values()))
    sub.subset(font)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def extract_flags(data: bytes) -> dict[str, bytes]:
    """{code: PNG bytes} read from the CBDT strike through the font's own GSUB ligatures
    (regional indicator pair -> flag glyph), so the pairing is the font's, not ours."""
    from fontTools.ttLib import TTFont

    font = TTFont(io.BytesIO(data))
    cmap = font.getBestCmap()
    letter = {chr(0x1F1E6 + i): cmap[0x1F1E6 + i] for i in range(26)}   # 'A' -> glyph name
    ligature: dict[tuple[str, str], str] = {}
    for lookup in font["GSUB"].table.LookupList.Lookup:
        for st in lookup.SubTable:
            st = getattr(st, "ExtSubTable", st)
            for first, ligs in getattr(st, "ligatures", {}).items():
                for lig in ligs:
                    if len(lig.Component) == 1:
                        ligature[(first, lig.Component[0])] = lig.LigGlyph
    strike = font["CBDT"].strikeData[0]
    glyph_of = {c: letter_pair(c, letter, ligature) for c in FLAGS}
    out = {}
    for code, glyph in glyph_of.items():
        png = bytes(strike[glyph].imageData)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SystemExit(f"{code}: glyph {glyph} is not a PNG")
        out[code] = png
    return out


def letter_pair(code: str, letter: dict[str, str], ligature: dict) -> str:
    a, b = (letter[chr(0x1F1E6 + ord(ch) - ord("a"))] for ch in code)
    if (a, b) not in ligature:
        raise SystemExit(f"the flags-only font has no flag for {code!r}")
    return ligature[(a, b)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, default=ROOT / "tools" / ".cache")
    args = ap.parse_args()

    emoji_dir, flag_dir = OUT / "emoji", OUT / "flags"
    emoji_dir.mkdir(parents=True, exist_ok=True)
    flag_dir.mkdir(parents=True, exist_ok=True)
    (emoji_dir / "NotoEmoji-subset.ttf").write_bytes(
        subset_emoji(fetch("NotoEmoji[wght].ttf", args.cache)))
    (emoji_dir / "OFL.txt").write_bytes(fetch("NotoEmoji-OFL.txt", args.cache))
    for code, png in extract_flags(fetch("NotoColorEmoji-flagsonly.ttf", args.cache)).items():
        (flag_dir / f"{code}.png").write_bytes(png)
    (flag_dir / "LICENSE_NotoColorEmoji.txt").write_bytes(
        fetch("NotoColorEmoji-LICENSE.txt", args.cache))
    (flag_dir / "LICENSE_region-flags.txt").write_bytes(
        fetch("region-flags-LICENSE.txt", args.cache))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(EMOJI)} glyphs, {len(FLAGS)} flags")


if __name__ == "__main__":
    main()

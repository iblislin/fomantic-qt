# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Regenerate the bundled text font ``fomantic_qt/assets/fonts/lato/FQTLatin-*.ttf``.

    python -I tools/vendor_lato.py [--source DIR] [--verify]

Needs ``fonttools`` and ``brotli`` (build-time only; the library and the harness never import
them). The input is the ``LatoLatin-{Regular,Bold,Italic}.woff2`` that Fomantic-UI 2.9.4 ships
in ``dist/themes/default/assets/fonts/`` (``--source``, default: the pinned npm install under
``reference/node_modules``); each file is checked against its pinned sha256.

Why TrueType: Qt on Windows cannot decode WOFF2 (``QFontDatabase.addApplicationFont`` returns
-1; measured on the GitHub Windows runner with PySide6 6.12.1), while every platform loads
plain TrueType. The conversion is lossless: only the ``name`` table is rewritten, and
``--verify`` proves that every other table is byte-identical to the decoded WOFF2.

Why the rename: Lato is under the SIL OFL 1.1 with the Reserved Font Name "Lato", and a format
conversion makes a Modified Version, which may not use the Reserved Font Name. The family is
therefore ``FQT Latin`` (full name ``FQT Latin Regular``, PostScript name
``FQTLatin-Regular``). The copyright, licence, trademark, designer and vendor records are kept
verbatim and the description records the modification. See NOTICE and docs/licence-audit.md.
"""

from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fomantic_qt" / "assets" / "fonts" / "lato"
DEFAULT_SOURCE = (ROOT / "reference" / "node_modules" / "fomantic-ui" / "dist" / "themes"
                  / "default" / "assets" / "fonts")

OLD_FAMILY, NEW_FAMILY = "LatoLatin", "FQT Latin"
OLD_PS, NEW_PS = "LatoLatin", "FQTLatin"   # PostScript and unique-id spelling

# style -> (sha256 of Fomantic-UI 2.9.4's LatoLatin-<style>.woff2,
#           sha256 of the FQTLatin-<style>.ttf this tool writes from it)
FACES: dict[str, tuple[str, str]] = {
    "Regular": ("f1a5932ac70017fcf8343f1a8f7415b9409fb7b8441cebd5b1f2a9e9c3e7539e",
                "071b9ac823c1e75564d141794f6c38382071ed0e95f52cfced229d42248520cb"),
    "Bold": ("d952174432302829bdc762952b19b7865f62b6310959c83e99d742252d7e1791",
             "9d83bd597d14284537ee9617282be3cfb9afb6a7df08df369d72a724882402f8"),
    "Italic": ("fb5c3963ac864443411ae075eb8b74224a6eddd41cf037bfd5ec68dfa48d6956",
               "98baa29a59ecca6c6cac6ad95cc3c169a792128899fe660b6268f6fcece712be"),
}

DESCRIPTION = (
    "FQT Latin is a Modified Version of Lato 2.015 (LatoLatin, 2015-08-06) by Lukasz "
    "Dziedzic (tyPoland), converted losslessly from the WOFF2 files of Fomantic-UI 2.9.4 to "
    "TrueType and renamed because the Reserved Font Name \"Lato\" may not be used by a "
    "Modified Version. Only the name table differs. Licensed under the SIL Open Font "
    "License, Version 1.1 (http://scripts.sil.org/OFL)."
)

DESCRIPTION_ID = 10


def source_woff2(source: Path, style: str) -> bytes:
    data = (source / f"LatoLatin-{style}.woff2").read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != FACES[style][0]:
        raise SystemExit(f"LatoLatin-{style}.woff2: sha256 {got} is not the pinned "
                         f"{FACES[style][0]}")
    return data


def convert(woff2: bytes) -> bytes:
    """The WOFF2 as a plain TrueType font whose ``name`` table carries the new names."""
    from fontTools.ttLib import TTFont

    font = TTFont(io.BytesIO(woff2), recalcTimestamp=False)
    font.flavor = None
    for rec in font["name"].names:
        if rec.nameID == 1:
            rec.string = NEW_FAMILY
        elif rec.nameID in (3, 6):
            rec.string = rec.toUnicode().replace(OLD_PS, NEW_PS)
        elif rec.nameID == 4:
            rec.string = rec.toUnicode().replace(OLD_FAMILY + " ", NEW_FAMILY + " ")
        elif rec.nameID == DESCRIPTION_ID:
            rec.string = DESCRIPTION
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def verify(woff2: bytes, ttf: bytes) -> dict:
    """Compare the raw bytes of every table (``name`` apart) of the decoded WOFF2 and the TTF."""
    from fontTools.ttLib import TTFont

    a = TTFont(io.BytesIO(woff2), recalcTimestamp=False)
    b = TTFont(io.BytesIO(ttf), recalcTimestamp=False)
    tags = sorted(set(a.reader.keys()) | set(b.reader.keys()))
    differing, compared = [], 0
    for tag in tags:
        if tag == "name":
            continue
        ra = a.reader[tag] if tag in a.reader else None
        rb = b.reader[tag] if tag in b.reader else None
        if tag == "head" and ra and rb:     # checkSumAdjustment is a whole-file checksum
            ra, rb = ra[:8] + ra[12:], rb[:8] + rb[12:]
        compared += 1
        if ra != rb:
            differing.append(tag)
    names_a = {(r.platformID, r.platEncID, r.langID, r.nameID): r.toUnicode()
               for r in a["name"].names}
    names_b = {(r.platformID, r.platEncID, r.langID, r.nameID): r.toUnicode()
               for r in b["name"].names}
    changed = sorted(k[3] for k in names_a if names_a[k] != names_b.get(k))
    return {"tables_compared": compared, "tables_differing": differing,
            "name_records": len(names_a), "name_records_added_or_removed":
            len(set(names_a) ^ set(names_b)), "name_ids_changed": sorted(set(changed)),
            "lato_in_font_names": sorted(
                k[3] for k, v in names_b.items()
                if k[3] in (1, 2, 3, 4, 6, 16, 17, 21, 22) and "lato" in v.lower())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--verify", action="store_true",
                    help="also compare every table but `name` with the decoded WOFF2")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for style in FACES:
        woff2 = source_woff2(args.source, style)
        ttf = convert(woff2)
        path = OUT / f"FQTLatin-{style}.ttf"
        path.write_bytes(ttf)
        digest = hashlib.sha256(ttf).hexdigest()
        print(f"wrote {path.relative_to(ROOT)} sha256 {digest}")
        if args.verify:
            print(f"  verify {style}: {verify(woff2, ttf)}")


if __name__ == "__main__":
    main()

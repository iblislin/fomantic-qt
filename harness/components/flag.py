# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `i.flag`: ten flags by country code, three by an alias class list
(`united states`, `united kingdom`, `south korea`) and the sizes small to massive.

Own markup (the markup policy in harness.component): one `<i class="... flag">` per variant.
The box model is emoji's (harness/components/_inline_glyph.py): an inline `i` seven no-break
spaces wide with the picture in its `::before`. The reference page's picture is a Twemoji
image the harness never loads and the Qt side draws a Noto Color Emoji flag
(docs/acceptance-spec.md, "Emoji and flags"), so the shape is reported
`n/a: different emoji set` and masked; the selected flag is compared through the
`background-image` the Qt side reports (the Twemoji file Fomantic names for it).
"""

from __future__ import annotations

from harness.component import Mutation, TokenSpec
from harness.components._inline_glyph import (TWEMOJI_PATH, InlineGlyphComponent,
                                              glyph_parts)

from fomantic_qt import flag as _flag
from fomantic_qt._noto_names import FLAG_CODES, twemoji_flag_file

CODES = FLAG_CODES
ALIASES = ("united states", "united kingdom", "south korea")
SIZES = _flag.SIZES
SIZE_FLAG = "tw"

# variant -> class list; specimen id -> (variant, attrs, Flag kwargs, states)
CLASS_VARIANTS: dict[str, str] = {
    **{c: f"{c} flag" for c in CODES},
    **{a: f"{a} flag" for a in ALIASES},
    **{f"size-{s}": f"{s} {SIZE_FLAG} flag" for s in SIZES},
}
SPECS: dict[str, tuple[str, dict, dict, tuple[str, ...]]] = {
    **{f"flag-{c}": (c, {}, {"name": c}, ("default",)) for c in CODES},
    **{f"flag-{a.replace(' ', '-')}": (a, {}, {"name": a}, ("default",)) for a in ALIASES},
    **{f"flag-{s}": (f"size-{s}", {}, {"name": SIZE_FLAG, "size": s}, ("default",))
       for s in SIZES},
}
MARKUP = "\n".join(f'<i class="{cls}"></i>' for cls in CLASS_VARIANTS.values())
CELL_PX = 220
VIEWPORT = (400, 2 * 16 + CELL_PX * len(SPECS) + 60)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("flagLineHeight", "length"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import flag
        old = flag.TOKENS[name]
        flag.TOKENS[name] = value
        return f"flag.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _size(name: str, value: int):
    def apply() -> str:
        from fomantic_qt import flag
        old = flag.SIZE_MAP[name]
        flag.SIZE_MAP[name] = value
        return f"flag.SIZE_MAP[{name!r}]: {old} -> {value}"
    return apply


def _alias(name: str, code: str):
    def apply() -> str:
        from fomantic_qt import _noto_names
        old = _noto_names.FLAG_CLASSES[name]
        _noto_names.FLAG_CLASSES[name] = code
        return f"FLAG_CLASSES[{name!r}]: {old} -> {code}"
    return apply


def _middle_forgotten() -> str:
    """Cascade bug: a sized flag keeps `vertical-align: baseline`."""
    from fomantic_qt import flag
    original = flag._resolve

    def resolve(tokens, size_map, size, disabled=False, context_px=None):
        s = original(tokens, size_map, size, disabled, context_px)
        s.vertical_align = "baseline"
        return s
    flag._resolve = resolve
    return "resolve: a sized flag is vertical-align: baseline"


def _six_spaces() -> str:
    """Layout bug: the ::before is six no-break spaces wide instead of seven."""
    from fomantic_qt import _inline_glyph
    _inline_glyph.NBSPS = "\N{NO-BREAK SPACE}" * 6
    return "_inline_glyph.NBSPS: seven no-break spaces -> six"


MUTATIONS = (
    Mutation("token-line-height", 1, _token("flagLineHeight", "1.2em")),
    Mutation("token-text-colour", 1, _token("textColor", "rgba(0, 0, 0, 0.86)")),
    Mutation("size-massive", 2, _size("massive", 7), "font size and box of `massive`"),
    Mutation("size-small", 2, _size("small", 2), "font size and box of `small`"),
    Mutation("wrong-flag", 2, _alias("tw", "jp"),
             "the selected picture, which no token holds"),
    Mutation("wrong-alias", 2, _alias("united kingdom", "us"),
             "an alias class list selecting another flag"),
    Mutation("vertical-align", 2, _middle_forgotten, "cascade bug no token reveals"),
    Mutation("line-box-width", 2, _six_spaces, "the ::before box and the element's width"),
)


class FlagComponent(InlineGlyphComponent):
    SPECIMENS = SPECS

    def qt_tokens(self):
        return _flag.TOKENS

    def build(self, specimen, parent):
        return _flag.Flag(parent=parent, **SPECS[specimen.id][2])

    def image_url(self, widget) -> str:
        return f'url("{TWEMOJI_PATH}{twemoji_flag_file(widget.code)}.svg")'


COMPONENT = FlagComponent(
    name="flag",
    fomantic_type="element",
    fomantic_name="flag",
    markup=MARKUP,
    wanted=CLASS_VARIANTS,
    css=("reset", "site", "flag"),
    viewport=VIEWPORT,
    cell_px=CELL_PX,
    token_specs=TOKEN_SPECS,
    parts=glyph_parts(),
    declared_extra=("verticalAlign",),
    mutations=MUTATIONS,
    capture_outset=2,
)

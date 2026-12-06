# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `em[data-emoji]`: eleven emoji names, the sizes small to big, disabled
and loading (the `loader` spin of the `::before`).

Own markup (the markup policy in harness.component): one `<em data-emoji>` per variant. The
reference page's picture is a Twemoji image the harness never loads and the Qt side draws a
Noto Emoji glyph (docs/acceptance-spec.md, "Emoji and flags"), so the shape is reported
`n/a: different emoji set` and masked; see harness/components/_inline_glyph.py for what is
compared instead.
"""

from __future__ import annotations

from harness.component import Mutation, TokenSpec, TransitionSample
from harness.components._inline_glyph import (TWEMOJI_PATH, InlineGlyphComponent,
                                              glyph_parts)

from fomantic_qt import emoji as _emoji

NAMES = tuple(_emoji.CODEPOINTS)
SIZES = _emoji.SIZES
DEFAULT_NAME = NAMES[0]

CLASS_VARIANTS = {"default": "", **{s: s for s in SIZES}, "disabled": "disabled",
                  "loading": "loading"}
# specimen id -> (variant, attrs, Emoji kwargs, states)
SPECS: dict[str, tuple[str, dict, dict, tuple[str, ...]]] = {
    "emoji-default": ("default", {"data-emoji": DEFAULT_NAME}, {"name": DEFAULT_NAME},
                      ("default",)),
    **{f"emoji-name-{n}": ("default", {"data-emoji": n}, {"name": n}, ("default",))
       for n in NAMES if n != DEFAULT_NAME},
    **{f"emoji-{s}": (s, {"data-emoji": DEFAULT_NAME}, {"name": DEFAULT_NAME, "size": s},
                      ("default",)) for s in SIZES},
    "emoji-disabled": ("disabled", {"data-emoji": DEFAULT_NAME},
                       {"name": DEFAULT_NAME, "disabled": True}, ("disabled",)),
    "emoji-loading": ("loading", {"data-emoji": DEFAULT_NAME},
                      {"name": DEFAULT_NAME, "loading": True}, ("default",)),
}
MARKUP = "\n".join(
    f'<em data-emoji="{DEFAULT_NAME}"></em>' if not cls
    else f'<em class="{cls}" data-emoji="{DEFAULT_NAME}"></em>'
    for cls in CLASS_VARIANTS.values())
CELL_PX = 150
VIEWPORT = (400, 2 * 16 + CELL_PX * len(SPECS) + 60)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("opacity", "number"),
    TokenSpec("disabledOpacity", "number"),
    TokenSpec("loadingDuration", "duration"),
    TokenSpec("emojiLineHeight", "length"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import emoji
        old = emoji.TOKENS[name]
        emoji.TOKENS[name] = value
        return f"emoji.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _size(name: str, value: int):
    def apply() -> str:
        from fomantic_qt import emoji
        old = emoji.SIZE_MAP[name]
        emoji.SIZE_MAP[name] = value
        return f"emoji.SIZE_MAP[{name!r}]: {old} -> {value}"
    return apply


def _wrong_glyph() -> str:
    """A mapping bug no token reveals: `smile` selects the heart's code point."""
    from fomantic_qt import emoji
    emoji.CODEPOINTS["smile"] = emoji.CODEPOINTS["heart"]
    return "emoji.CODEPOINTS['smile']: U+1F604 -> U+2764"


def _middle_forgotten() -> str:
    """Cascade bug: a sized emoji keeps `vertical-align: baseline`."""
    from fomantic_qt import emoji
    original = emoji._resolve

    def resolve(tokens, size_map, size, disabled=False, context_px=None):
        s = original(tokens, size_map, size, disabled, context_px)
        s.vertical_align = "baseline"
        return s
    emoji._resolve = resolve
    return "resolve: a sized emoji is vertical-align: baseline"


def _six_spaces() -> str:
    """Layout bug: the ::before is six no-break spaces wide instead of seven."""
    from fomantic_qt import _inline_glyph
    _inline_glyph.NBSPS = "\N{NO-BREAK SPACE}" * 6
    return "_inline_glyph.NBSPS: seven no-break spaces -> six"


def _slow_spin() -> str:
    """Only the sampled frames can see it: every declared value is unchanged."""
    from fomantic_qt import emoji
    emoji.Emoji.loading_ms = lambda self: 3000.0
    return "Emoji.loading_ms: 2000 ms (the token) -> 3000 ms"


def _reverse_spin() -> str:
    from fomantic_qt import _inline_glyph
    _inline_glyph.GlyphBox.angle = lambda self: (-360.0 * float(self._spin.currentValue())
                                                 if self.loading else 0.0)
    return "GlyphBox.angle: clockwise -> counter-clockwise"


MUTATIONS = (
    Mutation("token-disabled-opacity", 1, _token("disabledOpacity", "0.5")),
    Mutation("token-loading-duration", 1, _token("loadingDuration", "1500ms")),
    Mutation("size-big", 2, _size("big", 4), "font size and box of `big`"),
    Mutation("size-medium", 2, _size("medium", 3), "font size and box of `medium`"),
    Mutation("wrong-glyph", 2, _wrong_glyph, "the selected picture, which no token holds"),
    Mutation("vertical-align", 2, _middle_forgotten, "cascade bug no token reveals"),
    Mutation("line-box-width", 2, _six_spaces, "the ::before box and the element's width"),
    Mutation("line-height", 2, _token("emojiLineHeight", "1.2em"), "the ::before box's height"),
    Mutation("spin-duration", 3, _slow_spin, "only the sampled frames can see it"),
    Mutation("spin-direction", 3, _reverse_spin, "only the sampled frames can see it"),
)


class EmojiComponent(InlineGlyphComponent):
    SPECIMENS = SPECS

    def qt_tokens(self):
        return _emoji.TOKENS

    def build(self, specimen, parent):
        return _emoji.Emoji(parent=parent, **SPECS[specimen.id][2])

    def image_url(self, widget) -> str:
        return f'url("{TWEMOJI_PATH}{_emoji.CODEPOINTS[widget.name]:x}.svg")'


COMPONENT = EmojiComponent(
    name="emoji",
    fomantic_type="element",
    fomantic_name="emoji",
    markup=MARKUP,
    wanted=CLASS_VARIANTS,
    css=("reset", "site", "emoji", "loader"),   # `animation: loader` lives in loader.css
    viewport=VIEWPORT,
    cell_px=CELL_PX,
    token_specs=TOKEN_SPECS,
    parts=glyph_parts(),
    declared_extra=("verticalAlign",),
    transitions=(TransitionSample("emoji-loading", "default"),),
    timing_specimen="emoji-loading",
    mutations=MUTATIONS,
    capture_outset=2,
)

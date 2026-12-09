# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Process-wide configuration: the root em size and the font family.

Every token table in this package holds Fomantic's values resolved at Fomantic's own
``@emSize`` of 14 px (that is what the acceptance harness compares them against). A consuming
application whose text is larger configures a different root em once, before the first widget
is created::

    import fomantic_qt
    fomantic_qt.configure(em_px=17.0, family="Noto Sans")

Every length Fomantic writes in em or rem is then the 14-px design value scaled by
``em_px / 14``, through the one function ``css_px`` (``fomantic_qt._css.px``, the ``_len``
helpers and every module's own unit parsing all go through it), which is what changing
``@emSize`` does in Fomantic. A length Fomantic writes in px (a 1 px border, a shadow's
offsets, a fixed width or breakpoint) stays px, as it does in a browser: the token tables
mark those values (``fomantic_qt._css.CssPx``, held to lessc's answer by
tests/test_px_lengths.py), and literal px constants are used as they are.

The configuration is frozen by its first read: ``configure`` called after a widget exists
raises ``RuntimeError`` (a widget laid out at one root and painted at another would be
wrong, and there is no live re-layout). Calling it again with the values already in force is
a no-op.
"""

from __future__ import annotations

FOMANTIC_EM_PX = 14.0   # Fomantic's `@emSize`: the root every token table is resolved at

_em_px = FOMANTIC_EM_PX
_family: str | None = None     # None: the bundled Lato
_frozen = False


def configure(em_px: float = FOMANTIC_EM_PX, family: str | None = None) -> None:
    """Set the root em size in px and the text font family (None: the bundled Lato).

    Must be called before the first fomantic_qt widget is created; afterwards it raises
    ``RuntimeError`` unless the values are the ones already in force. Pixel comparisons
    against Fomantic (the acceptance harness) hold only at the defaults.
    """
    global _em_px, _family
    em_px = float(em_px)
    if not em_px > 0:
        raise ValueError(f"em_px must be positive, got {em_px!r}")
    if (em_px, family) == (_em_px, _family):
        return
    if _frozen:
        raise RuntimeError(
            "fomantic_qt.configure() must be called before the first widget is created "
            f"(in force: em_px={_em_px!r}, family={_family!r})")
    _em_px, _family = em_px, family


def css_px(design_px: float) -> float:
    """A length in Fomantic's 14-px design (a token table value, or a constant derived from
    one) as px at the configured root em. The one place the configured size enters."""
    global _frozen
    _frozen = True
    if _em_px == FOMANTIC_EM_PX:
        return design_px     # exactly the token value: the harness compares it as such
    return design_px * _em_px / FOMANTIC_EM_PX


def root_px() -> float:
    """The configured root em in px: what a `rem` (and the page's `em`) is."""
    return css_px(FOMANTIC_EM_PX)


def family() -> str:
    """The text font family: the configured one, else the bundled Lato (loaded on demand)."""
    global _frozen
    _frozen = True
    if _family is not None:
        return _family
    from fomantic_qt.fonts import load_fonts
    return load_fonts()


def is_default() -> bool:
    """Whether the configuration is Fomantic's own (14 px, Lato)."""
    return _em_px == FOMANTIC_EM_PX and _family is None

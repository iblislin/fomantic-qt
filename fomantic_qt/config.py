# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Process-wide configuration: the root em size, the font family and the theme variables.

Every token table in this package holds Fomantic's values resolved at Fomantic's own
``@emSize`` of 14 px (that is what the acceptance harness compares them against). A consuming
application whose text is larger configures a different root em once, before the first widget
is created::

    import fomantic_qt
    fomantic_qt.configure(em_px=17.0, families=["Noto Sans", "Noto Sans CJK TC"])

Every length Fomantic writes in em or rem is then the 14-px design value scaled by
``em_px / 14``, through the one function ``css_px`` (``fomantic_qt._css.px``, the ``_len``
helpers and every module's own unit parsing all go through it), which is what changing
``@emSize`` does in Fomantic. A length Fomantic writes in px (a 1 px border, a shadow's
offsets, a fixed width or breakpoint) stays px, as it does in a browser: the token tables
mark those values (``fomantic_qt._css.CssPx``, held to lessc's answer by
tests/test_px_lengths.py), and literal px constants are used as they are.

An application can also change a theme variable of a component, as a Fomantic theme does in its
``<component>.variables`` file. ``variables`` maps ``"<component>.<variable>"`` to a new value::

    fomantic_qt.configure(variables={"progress.labelFontWeight": "normal"})

``<component>`` is the name of the module (``progress``, ``button``, ``modal``). ``<variable>`` is
a key of the ``TOKENS`` table of that module. The new value must have the form of the default:
a weight stays a weight (``bold`` or ``normal``), a length stays a length (``7px``, ``0.5em``),
and so on. An unknown component, an unknown variable or a value of another form raises an error.
A variable that one table copies from another at import time is not changed in the copy.
``button`` is a second name for the table ``tokens``, which holds the variables of the button.

``easing`` is the default curve of the application for the animations of this library, and
``animations`` changes single ones. ``fomantic_qt._timing`` has their names, and says which value
wins::

    fomantic_qt.configure(easing="ease-in-out", animations={"modal.box": "300ms ease"})

The configuration is frozen by its first read: ``configure`` called after a widget exists
raises ``RuntimeError`` (a widget laid out at one root and painted at another would be
wrong, and there is no live re-layout). Calling it again with the values already in force is
a no-op.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtGui import QFont

FOMANTIC_EM_PX = 14.0   # Fomantic's `@emSize`: the root every token table is resolved at

_em_px = FOMANTIC_EM_PX
_families: tuple[str, ...] | None = None     # None: the bundled Lato
_registered: tuple[str, ...] | None = None   # the _families whose bundled font has been loaded
_frozen = False
_load_fonts = None   # fonts.load_fonts, imported at the first question
_version = 0           # counts the changes that configure() made; see state_key()
_variables: dict[str, str] = {}                 # "component.variable" -> the value in force
_easing: str | None = None                      # the default curve; None: Fomantic's own curves
_animations: dict[str, tuple] = {}              # animation or component -> (ms, easing), or None
_defaults: dict[str, str] = {}                  # "component.variable" -> Fomantic's value

_FORMS = (
    ("weight", re.compile(r"(bold|normal)")),
    ("length", re.compile(r"-?\d+(\.\d+)?(px|em|rem)")),
    ("duration", re.compile(r"\d+(\.\d+)?(ms|s)")),
    ("colour", re.compile(r"(#[0-9a-fA-F]{6}|rgba?\([^()]*\))")),
    ("number", re.compile(r"-?\d+(\.\d+)?")),
)


def _form(value: str) -> str:
    """The form of a token value: ``weight``, ``length``, ``duration``, ``colour``, ``number``,
    ``easing`` or ``other`` (a gradient, a keyword)."""
    from fomantic_qt._timing import is_easing
    for name, pattern in _FORMS:
        if pattern.fullmatch(value):
            return name
    return "easing" if is_easing(value) else "other"


def _table_of(component: str) -> dict[str, str]:
    """The ``TOKENS`` table of a component, or ``ValueError``."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", component):
        raise ValueError(f"unknown component {component!r}")
    try:
        module = importlib.import_module(f"fomantic_qt.{component}")
    except ModuleNotFoundError as error:
        if error.name != f"fomantic_qt.{component}":
            raise
        raise ValueError(f"unknown component {component!r}") from None
    table = getattr(module, "TOKENS", None)
    if not isinstance(table, dict):
        raise ValueError(f"component {component!r} has no theme variables")
    return table


_TABLES = {"button": "tokens"}      # a component whose ``TOKENS`` are in another module


def _checked_variables(variables: Mapping[str, str] | None) -> dict[str, str]:
    """``variables`` validated and copied: every name known, every value of the default's form."""
    wanted: dict[str, str] = {}
    for name, value in (variables or {}).items():
        component, dot, variable = str(name).partition(".")
        if not dot or not variable:
            raise ValueError(f"a variable is named '<component>.<variable>', got {name!r}")
        given, component = name, _TABLES.get(component, component)
        table, name = _table_of(component), f"{component}.{variable}"
        if variable not in table:
            raise ValueError(f"unknown variable {given!r}: component {component!r} has none")
        if not isinstance(value, str):
            raise TypeError(f"the value of {given!r} must be a string, got {value!r}")
        default = _defaults.get(name, table[variable])
        if _form(value) != _form(default):
            form = _form(default)
            raise ValueError(f"the value of {given!r} must be {'an' if form[0] in 'aeiou' else 'a'} "
                             f"{form} like {default!r}, got {value!r}")
        if wanted.get(name, value) != value:
            raise ValueError(f"{given!r} and {name!r} are one variable, with two values")
        wanted[name] = value
    return wanted


def _apply_variables(wanted: dict[str, str]) -> None:
    """Put Fomantic's values back, then the ``wanted`` ones, into the component tables."""
    from fomantic_qt._timing import Chosen
    for name, default in _defaults.items():
        component, _dot, variable = name.partition(".")
        _table_of(component)[variable] = default
    for name, value in wanted.items():
        component, _dot, variable = name.partition(".")
        table = _table_of(component)
        _defaults.setdefault(name, table[variable])
        timed = _form(_defaults[name]) in ("duration", "easing")
        table[variable] = Chosen(value) if timed else value
    _variables.clear()
    _variables.update(wanted)


def configure(em_px: float = FOMANTIC_EM_PX, family: str | None = None,
              families: Sequence[str] | None = None,
              variables: Mapping[str, str] | None = None, easing: str | None = None,
              animations: Mapping[str, str] | None = None) -> None:
    """Set the root em size in px and the text font family (None: the bundled Lato).

    ``families`` is a list or tuple of family names in priority order: the first is the primary
    face and Qt falls back to the rest glyph by glyph (``QFont.setFamilies``), which is how a
    CJK string gets the application's CJK face instead of whatever the system picks.
    ``family="X"`` is ``families=["X"]``; passing both is an error. The bundled font is loaded when
    "FQT Latin" is one of the names (at the first widget, not here); the library loads no other.

    ``variables`` replaces theme variables (see the module text): ``{"progress.labelFontWeight":
    "normal"}``. It is the whole set in force: a variable that an earlier call set and this call
    leaves out has Fomantic's value again. A variable change reaches every widget that reads the
    table after the call, and the call must come before the first widget, as for the em size.

    ``easing`` is the curve of each animation that has no own answer below: a CSS keyword (`ease`,
    `ease-in`, `ease-out`, `ease-in-out`, `linear`) or `cubic-bezier(x1, y1, x2, y2)`. None: each
    has Fomantic's curve. ``animations`` gives one animation (``"modal.box"``) or all those of a
    component (``"modal"``) a duration, an easing or both: ``"300ms ease"``. Endless turns, and the
    two animations whose curve is the effect, change only when they are named themselves. A variable
    of a curve wins over ``easing``, and ``animations`` over both. A duration that an argument of a
    widget gives wins over ``animations``. Like ``variables``, each is the whole set in force.

    Must be called before the first fomantic_qt widget is created; afterwards it raises
    ``RuntimeError`` unless the values are the ones already in force. Pixel comparisons
    against Fomantic (the acceptance harness) hold only at the defaults.
    """
    global _em_px, _families, _version, _easing, _animations
    from fomantic_qt import _timing
    em_px = float(em_px)
    if not em_px > 0:
        raise ValueError(f"em_px must be positive, got {em_px!r}")
    if family is not None and families is not None:
        raise ValueError("configure() takes either family= or families=, not both")
    if families is not None:
        if isinstance(families, str) or not all(isinstance(n, str) and n for n in families):
            raise TypeError("families must be a list or tuple of non-empty family names, "
                            f"got {families!r}")
        if not families:
            raise ValueError("families must name at least one family")
        wanted = tuple(families)
    else:
        wanted = None if family is None else (family,)
    new_variables = _checked_variables(variables)
    if easing is not None and not isinstance(easing, str):
        raise TypeError(f"easing must be a string, got {easing!r}")
    if easing is not None and not _timing.is_easing(easing):
        raise ValueError(f"easing must be a CSS easing like 'ease-in-out' or "
                         f"'cubic-bezier(0.42, 0, 0.58, 1)', got {easing!r}")
    new_animations = {name: _timing.parse_animation(name, value)
                      for name, value in (animations or {}).items()}
    if (em_px, wanted, new_variables, easing, new_animations) == (
            _em_px, _families, _variables, _easing, _animations):
        return
    if _frozen:
        raise RuntimeError(
            "fomantic_qt.configure() must be called before the first widget is created "
            f"(in force: em_px={_em_px!r}, families={_families!r}, variables={_variables!r}, "
            f"easing={_easing!r}, animations={_animations!r})")
    _em_px, _families = em_px, wanted
    _easing, _animations = easing, new_animations
    _version += 1
    _apply_variables(new_variables)
    _timing.forget()


def freeze() -> None:
    """Something read the configuration: from now on ``configure()`` cannot change it."""
    global _frozen
    _frozen = True


def easing() -> str | None:
    """The default curve of the application, or None."""
    return _easing


def animations() -> dict[str, tuple[float | None, str | None]]:
    """What ``configure(animations=...)`` set: a name -> (ms or None, easing or None)."""
    return _animations


def state_key() -> tuple:
    """What a remembered geometry answer depends on besides its own arguments: a memo that has
    this in its key is never read again after the configuration changed."""
    return (_version, _em_px, _families)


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


def _bundled_family() -> str:
    # (``fonts`` keeps the name; an import statement here costs more than all the rest of a
    # question about a font, and a layout asks thousands)
    global _load_fonts
    if _load_fonts is None:
        from fomantic_qt.fonts import load_fonts
        _load_fonts = load_fonts
    return _load_fonts()


def _register_bundled(names: tuple[str, ...]) -> None:
    """Load the bundled font if ``names`` has it (Qt ignores the case of a family name). Without
    an application there is no font database: the next question tries again."""
    global _registered
    from PySide6.QtGui import QGuiApplication

    from fomantic_qt.fonts import FAMILY
    if any(name.casefold() == FAMILY.casefold() for name in names):
        if QGuiApplication.instance() is None:
            return
        _bundled_family()
    _registered = names


def families() -> list[str]:
    """The text font families in priority order: the configured ones, else the bundled Lato.
    The bundled font is loaded on demand, when it is in use."""
    global _frozen
    _frozen = True
    if _families is not None:
        if _registered is not _families:
            _register_bundled(_families)
        return list(_families)
    return [_bundled_family()]


def family() -> str:
    """The primary text font family: the first of ``families()``."""
    return families()[0]


def text_font() -> QFont:
    """A QFont of the configured text families, with Qt's per-glyph fallback in their order."""
    from PySide6.QtGui import QFont
    names = families()
    f = QFont(names[0])
    if len(names) > 1:
        f.setFamilies(names)
    return f


def is_default() -> bool:
    """Whether the configuration is Fomantic's own (14 px, Lato)."""
    return _em_px == FOMANTIC_EM_PX and _families is None

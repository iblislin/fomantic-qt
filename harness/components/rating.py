# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.rating`.

Markup is this module's own: the pinned package ships no rating example page, and the module
generates its icons itself (`<i class="star icon">` per `data-max-rating`, the first
`data-rating` of them active), so each specimen is an empty `div.ui.rating` plus the module's
data attributes. Reference behaviour is Fomantic's own rating module
(``scripts=("rating",)``), initialised on every specimen; ``onRate`` calls are recorded in
``window.__fqtRates`` for tier 4.

Specimens: a star and a heart rating, a partially active one, a disabled one, the 15 colour
variants (each with a full, a partial and an inactive icon), the sizes, and two tier 4 only
fixtures (``rt-clear``, clearable; ``rt-single``, one heart, which `clearable: auto` makes
clearable).

States are ``default`` and ``hover-<n>`` (the module's `mouseenter` on icon n, fired through
jQuery: the icons and the root get `selected`, which no pseudo-class reaches).
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

from fomantic_qt import rating as _rating

COLOURS = _rating.COLOURS
SIZE_NAMES = tuple(s for s in _rating.SIZES if s != "medium")   # no `.ui.medium.rating` rule
NICONS = 5

# id -> (class list, Rating kwargs, states). `max_rating=None` leaves the module's default (4).
SPECS: dict[str, tuple[str, dict, tuple[str, ...]]] = {
    "rt-star": ("ui rating", {"icon": "star", "rating": 3, "max_rating": 5},
                ("default", "hover-1", "hover-3", "hover-5")),
    "rt-heart": ("ui rating", {"icon": "heart", "rating": 2}, ("default", "hover-4")),
    "rt-partial": ("ui rating", {"rating": 2.5, "max_rating": 5},
                   ("default", "hover-3", "hover-5")),
    "rt-disabled": ("ui disabled rating", {"rating": 3, "max_rating": 5, "disabled": True},
                    ("default",)),
    **{f"rt-{c}": (f"ui {c} rating", {"rating": 1.5, "max_rating": 3, "colour_name": c},
                   ("default", "hover-2", "hover-3")) for c in COLOURS},
    **{f"rt-{s}": (f"ui {s} rating", {"rating": 1.5, "max_rating": 3, "size": s}, ("default",))
       for s in SIZE_NAMES},
    "rt-clear": ("ui rating", {"rating": 2, "max_rating": 5, "clearable": True}, ()),
    "rt-single": ("ui rating", {"icon": "heart", "max_rating": 1}, ()),
    "rt-plain": ("ui rating", {"rating": 1, "max_rating": 4}, ()),
    "rt-other": ("ui rating", {"rating": 0, "max_rating": 3}, ()),
}


def _attrs(kw: dict) -> dict[str, str]:
    out = {}
    if "icon" in kw:
        out["data-icon"] = kw["icon"]
    if "rating" in kw:
        out["data-rating"] = f"{kw['rating']:g}"
    if kw.get("max_rating") is not None:
        out["data-max-rating"] = str(kw["max_rating"])
    return out


MARKUP = "\n".join(f'<div class="{cls}"></div>' for cls in dict.fromkeys(c for c, _, _ in SPECS.values()))
WANTED = {cls: cls for cls in dict.fromkeys(c for c, _, _ in SPECS.values())}
CELL = 44
PAD = 16
VIEWPORT = (200 + 2 * PAD, 2 * PAD + CELL * len(SPECS) + 20)

PARTS = tuple(Part(f"i{n}", f".icon:nth-child({n})", kind="icon",
                   declared=("color", "opacity", "textShadow", "webkitTextStrokeWidth",
                             "webkitTextStrokeColor"))
              for n in range(1, NICONS + 1))

_COLOUR_TOKENS = tuple(n for c in COLOURS for n in _rating._site_names(c))
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"), TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"), TokenSpec("iconWidth", "length"),
    TokenSpec("inactiveBackground", "colour"), TokenSpec("inactiveColor", "colour"),
    TokenSpec("selectedBackground", "colour"), TokenSpec("selectedColor", "colour"),
    TokenSpec("activeBackground", "colour"), TokenSpec("activeColor", "colour"),
    TokenSpec("shadowWidth", "length"),
    TokenSpec("interactiveActiveIconOpacity", "number"),
    TokenSpec("interactiveSelectedIconOpacity", "number"),
    *(TokenSpec(s, "length") for s in _rating.SIZES),
    *(TokenSpec(n, "colour") for n in _COLOUR_TOKENS),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import rating
        old = rating.TOKENS[name]
        rating.TOKENS[name] = value
        return f"rating.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _transition(prop: str, key: str, value: str):
    def apply() -> str:
        from fomantic_qt import rating
        entry = next(t for t in rating.TRANSITIONS["icon"] if t["property"] == prop)
        old = entry[key]
        entry[key] = value
        return f"rating.TRANSITIONS[icon][{prop}][{key}]: {old} -> {value}"
    return apply


def _selected_partial_visible() -> str:
    """A cascade bug no token reveals: a hovered partial default icon stays drawn
    (rating.css's `.ui.ui.ui` override really makes it transparent)."""
    from fomantic_qt import rating
    original = rating.resolve_icon

    def resolve_icon(active=False, partial=False, selected=False, root_selected=False,
                     colour_name=None, full=0.0):
        s = original(active, partial, selected, root_selected, colour_name, full)
        if selected and partial and colour_name is None:
            return original(active, False, selected, root_selected, colour_name, full)
        return s
    rating.resolve_icon = resolve_icon
    return "resolve_icon: a selected partial icon in the default colour keeps its colour"


def _inactive_painted_dim() -> str:
    """Declared values right, painting wrong: inactive glyphs are painted at 60 % alpha."""
    from fomantic_qt import rating
    original = rating.Rating._paint_icon

    def paint(self, p, i, mask, side):
        if not self._active[i]:
            p.setOpacity(0.6)
        original(self, p, i, mask, side)
    rating.Rating._paint_icon = paint
    return "Rating._paint_icon: inactive icons are painted at 60 % of their alpha"


def _hover_colour_jump() -> str:
    """The colour fade is declared right but jumps: frames in between are at the end value."""
    from fomantic_qt import rating
    rating.mix_style = lambda a, b, t: a if t <= 0.0 else b
    return "mix_style: no interpolation, the end style from the first frame"


def _click_keeps_selected() -> str:
    """A click leaves the hover marks in place (the module clears them in `set rating`)."""
    from fomantic_qt import rating

    def apply(self, r):
        sel = (self._selected_through, self._root_selected)
        self._active, self._partial, self._full = rating.classes_for(r, self._n)
        self._selected_through, self._root_selected = sel
        self._restyle()
    rating.Rating._apply = apply
    return "Rating._apply: set rating keeps the `selected` marks"


def _leave_keeps_selected() -> str:
    from fomantic_qt import rating
    rating.Rating._mouse_left = lambda self: setattr(self, "_hover", -1)
    return "Rating._mouse_left: leaving an icon no longer clears the `selected` marks"


MUTATIONS = (
    Mutation("token-hover-colour", 1, _token("lightYellowHover", "#ebcd01"),
             "off-by-one hovered colour of the yellow variant"),
    Mutation("selected-partial", 2, _selected_partial_visible,
             "a cascade bug no token reveals: the hovered partial icon stays visible"),
    Mutation("dim-inactive", 2, _inactive_painted_dim,
             "declared values right, painting wrong: only the pixel probes catch it"),
    Mutation("fade-duration", 3, _transition("color", "duration", "150ms"),
             "the icons' colour fade takes 150 ms instead of 100 ms"),
    Mutation("fade-easing", 3, _transition("color", "easing", "linear"),
             "the icons' colour fade is linear instead of ease"),
    Mutation("fade-frames", 3, _hover_colour_jump,
             "the declared timing is right but the colour jumps (frames only)"),
    Mutation("click-selected", 4, _click_keeps_selected,
             "a click must clear the hover marks, as `set rating` does"),
    Mutation("leave-selected", 4, _leave_keeps_selected,
             "leaving an icon must clear the hover marks"),
)

ACTIONS = {
    "set-1": "$(el).rating('set rating', 1)",
    "set-3": "$(el).rating('set rating', 3)",
    "set-1.5": "$(el).rating('set rating', 1.5)",
    "set-0.5": "$(el).rating('set rating', 0.5)",
    "set-0": "$(el).rating('set rating', 0)",
    "clear": "$(el).rating('clear rating')",
    "disable": "$(el).rating('disable')",
    "enable": "$(el).rating('enable')",
}

INIT_JS = """window.__fqtRates = {};
$('.ui.rating').each(function () {
  var opts = {onRate: function (r) {
    (window.__fqtRates[this.id] = window.__fqtRates[this.id] || []).push(r);
  }};
  if (this.id === 'rt-clear') opts.clearable = true;
  $(this).rating(opts);
});"""


def _count(cls: str) -> str:
    return f"el.querySelectorAll('.icon.{cls}').length"


class RatingComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()   # refuses classes the CSS does not name
        return [Specimen(id=sid, variant=sid[3:], tag="div", classes=cls, inner_html="",
                         text="", states=states, disabled=bool(kw.get("disabled")),
                         attrs=_attrs(kw))
                for sid, (cls, kw, states) in SPECS.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        n = int(state.rsplit("-", 1)[1])
        icon = f"$(el).find('.icon').eq({n - 1})"
        return BrowserState(enter_js=f"{icon}.trigger('mouseenter');",
                            leave_js=f"{icon}.trigger('mouseleave');")

    def probe_points(self, img, style):
        """Two points inside every glyph's body (left and right of the icon's centre, which
        a partial icon's colour edge crosses), on the row where a star is widest."""
        fpx = float(style["fontSize"].removesuffix("px"))
        iw = 1.25 * fpx
        n = max(1, round(img.size[0] / iw))
        y = round(fpx * 0.43)
        pts = {}
        for i in range(n):
            for k, frac in (("l", 0.40), ("r", 0.60)):
                pts[f"icon{i + 1}-{k}"] = (min(round(i * iw + frac * iw), img.size[0] - 1), y)
        return pts

    def qt_tokens(self):
        from fomantic_qt.rating import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.rating import Rating
        kw = dict(SPECS[specimen.id][1])
        disabled = kw.pop("disabled", False)
        kw.setdefault("max_rating", 4)
        w = Rating(parent=parent, **kw)
        w.setEnabled(not disabled)
        w._fqt_rates = []
        w.rated.connect(lambda r, rates=w._fqt_rates: rates.append(r))
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        if state == "default":
            return
        widget.hover_icon(int(state.rsplit("-", 1)[1]) - 1)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.rating import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.tracks()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.rating import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        from fomantic_qt._css import css_colour
        return {f"i{i + 1}": {"color": css_colour(widget.style_of(i).color),
                              "opacity": f"{widget.style_of(i).opacity:.4f}"}
                for i in range(widget.max_rating())}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "root":
            c = widget.box_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        if part.startswith("i") and part[1:].isdigit():
            c = widget.icon_rect(int(part[1:]) - 1).center()
            return widget, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_act(self, widget, name):
        if name.startswith("set-"):
            widget.set_rating(float(name[4:]))
        elif name == "clear":
            widget.clear_rating()
        elif name == "disable":
            widget.disable()
        elif name == "enable":
            widget.enable()
        else:
            super().qt_act(widget, name)

    def qt_active(self, widget):
        return widget.rating()

    def qt_selected(self, widget):
        return widget.selected_count()

    def qt_partial(self, widget):
        return widget.partial_index()

    def qt_filled(self, widget):
        return round(widget.partial_fraction() * 100, 4) if widget.partial_index() >= 0 else 0

    def qt_icons(self, widget):
        return widget.max_rating()

    def qt_rates(self, widget):
        return ",".join(f"{r:g}" for r in widget._fqt_rates)

    def qt_disabled(self, widget):
        return widget.is_disabled()


COMPONENT = RatingComponent(
    name="rating",
    fomantic_type="module",
    fomantic_name="rating",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "rating", "icon"),
    scripts=("rating",),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"root": ""},
    actions=ACTIONS,
    transitions=(TransitionSample("rt-yellow", "hover-3"),
                 TransitionSample("rt-star", "hover-5")),
    timing_specimen="rt-yellow",
    timing_parts=tuple(f"i{n}" for n in range(1, NICONS + 1)),
    observables=(
        Observable("active", js=_count("active"), qt="qt_active"),
        Observable("selected", js=_count("selected"), qt="qt_selected"),
        Observable("partial",
                   js="[...el.querySelectorAll('.icon')].findIndex(i => i.classList.contains('partial'))",
                   qt="qt_partial"),
        Observable("filled",
                   js="(() => { const p = el.querySelector('.icon.partial'); "
                      "return p ? parseFloat(p.style.getPropertyValue('--full')) : 0; })()",
                   qt="qt_filled"),
        Observable("icons", js="el.querySelectorAll('.icon').length", qt="qt_icons"),
        Observable("rates", js="(window.__fqtRates[el.id] || []).join(',')", qt="qt_rates"),
        Observable("disabled", js="el.classList.contains('disabled')", qt="qt_disabled"),
    ),
    mutations=MUTATIONS,
)

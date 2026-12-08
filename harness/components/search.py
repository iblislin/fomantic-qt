# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.search`.

Markup is this module's own (the pinned package ships no search example page): a `div.ui.search`
holding the `ui icon input` with the `prompt` and the `search icon`; the module appends the
`.results` box itself. Reference behaviour comes from Fomantic's own search and transition
modules (``scripts=("transition", "search")``) over a LOCAL ``source`` (never ``apiSettings``),
initialised on every specimen; ``onSelect`` and ``onSearchQuery`` calls are recorded in
``window.__fqtSelected`` / ``window.__fqtQueries`` for tier 4.

Specimens: ``se-search`` (standard results), ``se-empty`` (a term nothing matches: the "No
Results" message), ``se-fluid``, ``se-category`` (one result per category), ``se-loading``
(the `loading` class added by the state: the ring on the icon), and the tier 4 fixtures ``se-live`` /
``se-other`` (standard) and ``se-cat`` (category).

States are ``default``, ``focus``, ``loading`` (the class, held only while the state is: the
spinner never ends, and a page with one running cannot be settled for tier 4), ``open`` (the term typed and queried, the box shown with
`scale in` finished, the prompt not focused), ``open-focus``, ``open-active-<n>`` (the
module's `.active` on result n, as the Down key puts it) and ``open-hover-<n>``; ``closing``
exists for tier 3 only. A part that only exists while the box is displayed uses
``.results.transition:not(.hidden)``, the way dropdown.py's menu does.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, Mutation, Observable, Part, RingProbe,
                               Specimen, TokenSpec, TransitionSample)

SOURCE_JS = """[
 {title: 'Argentina', description: 'Buenos Aires'},
 {title: 'Armenia', description: 'Yerevan'},
 {title: 'Canada', description: 'Ottawa'},
 {title: 'Australia', description: 'Canberra'},
 {title: 'Spain', description: 'Madrid'}]"""
CATEGORY_JS = """[
 {category: 'Countries', title: 'Argentina', description: 'Buenos Aires'},
 {category: 'Cities', title: 'Paris', description: 'France'},
 {category: 'Cities', title: 'Canberra', description: 'Australia'}]"""
SOURCE = [{"title": "Argentina", "description": "Buenos Aires"},
          {"title": "Armenia", "description": "Yerevan"},
          {"title": "Canada", "description": "Ottawa"},
          {"title": "Australia", "description": "Canberra"},
          {"title": "Spain", "description": "Madrid"}]
CATEGORY = [{"category": "Countries", "title": "Argentina", "description": "Buenos Aires"},
            {"category": "Cities", "title": "Paris", "description": "France"},
            {"category": "Cities", "title": "Canberra", "description": "Australia"}]
INNER = ('<div class="ui icon input"><input class="prompt" type="text" placeholder="Search...">'
         '<i class="search icon"></i></div>')
FLUID_INNER = INNER.replace("ui icon input", "ui fluid icon input")

WIDTH = 388.0
PAD = 150
OUTSET = 150
CELL = 200
TERM = "ar"       # two results in the standard source, two categories in the category one
NO_MATCH = "zz"

# id -> (class list, Search kwargs, inner html, source, term, states)
OPEN = ("open", "open-focus", "open-active-2", "open-hover-2")
SPECS: dict[str, tuple[str, dict, str, list, str, tuple[str, ...]]] = {
    "se-search": ("ui search", {}, INNER, SOURCE, TERM, ("default", "focus") + OPEN),
    "se-empty": ("ui search", {}, INNER, SOURCE, NO_MATCH, ("open",)),
    "se-fluid": ("ui fluid search", {"fluid": True}, FLUID_INNER, SOURCE, TERM,
                 ("default", "open")),
    "se-category": ("ui category search", {"kind": "category"}, INNER, CATEGORY, TERM,
                    ("default", "open", "open-active-2", "open-hover-1")),
    "se-loading": ("ui search", {}, INNER, SOURCE, TERM, ("loading",)),
    "se-live": ("ui search", {}, INNER, SOURCE, TERM, ()),
    "se-other": ("ui search", {}, INNER, SOURCE, TERM, ()),
    "se-cat": ("ui category search", {"kind": "category"}, INNER, CATEGORY, TERM, ()),
}
MARKUP = f'<div class="ui search">{INNER}</div>\n<div class="ui category search">{INNER}</div>'
WANTED = {"search": "ui search", "category": "ui category search"}
VIEWPORT = (int(WIDTH) + 2 * PAD, 2 * PAD + CELL * len(SPECS))

# The module animates every `.results` it finds, so a category's own results cells carry the
# `transition` classes too: the standard parts are looked for in the standard box only.
OPEN_BOX = ".results.transition:not(.hidden)"
STD_BOX = f":scope:not(.category) > {OPEN_BOX}"
CAT_BOX = f":scope.category > {OPEN_BOX}"
SIDES = ("Top", "Right", "Bottom", "Left")
PADDINGS = tuple(f"padding{s}" for s in SIDES)
RESULT_DECLARED = ("borderBottomWidth", "borderBottomColor") + PADDINGS
PARTS = (
    Part("prompt", ".prompt", declared=("borderBottomWidth", "fontSize", "fontWeight")
         + PADDINGS),
    Part("icon", "i.icon", kind="icon", declared=("opacity",)),
    Part("ring-back", ":scope.loading i.icon", pseudo="::before",
         declared=("borderTopWidth",), measured=("width", "height")),
    Part("ring", ":scope.loading i.icon", pseudo="::after",
         declared=("borderTopWidth", "transform"), measured=("width", "height")),
    Part("results", OPEN_BOX,
         declared=("borderRightWidth", "borderBottomWidth", "borderLeftWidth",
                   "borderRightColor", "borderBottomColor", "borderLeftColor",
                   "borderBottomLeftRadius", "borderBottomRightRadius", "transform",
                   "opacity")),
    Part("message", f"{STD_BOX} > .message"),
    *(Part(f"r{n}", f"{STD_BOX} > .result:nth-child({n})", declared=RESULT_DECLARED)
      for n in (1, 2, 3)),
    *(Part(f"t{n}", f"{STD_BOX} > .result:nth-child({n}) .title",
           declared=("fontSize", "fontWeight")) for n in (1, 2, 3)),
    *(Part(f"d{n}", f"{STD_BOX} > .result:nth-child({n}) .description",
           declared=("fontSize", "fontWeight")) for n in (1, 2, 3)),
    *(Part(f"c{n}", f"{CAT_BOX} > .category:nth-child({n})") for n in (1, 2)),
    *(Part(f"n{n}", f"{CAT_BOX} > .category:nth-child({n}) > .name",
           declared=("fontSize", "fontWeight") + PADDINGS) for n in (1, 2)),
    *(Part(f"cr{n}", f"{CAT_BOX} > .category:nth-child({n}) .result",
           declared=RESULT_DECLARED) for n in (1, 2)),
    *(Part(f"ct{n}", f"{CAT_BOX} > .category:nth-child({n}) .result .title",
           declared=("fontSize", "fontWeight")) for n in (1, 2)),
    *(Part(f"cd{n}", f"{CAT_BOX} > .category:nth-child({n}) .result .description",
           declared=("fontSize", "fontWeight")) for n in (1, 2)),
)
SCENARIO_PARTS = {"root": "", "prompt": ".prompt", "icon": "i.icon",
                  **{f"r{n}": f".results > .result:nth-child({n})" for n in (1, 2, 3)},
                  **{f"cr{n}": f".results > .category:nth-child({n}) .result" for n in (1, 2)}}

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("promptBackground", "colour"), ("promptVerticalPadding", "length"),
    ("promptHorizontalPadding", "length"), ("promptLineHeight", "length"),
    ("promptFontSize", "length"), ("promptPadding", "text"), ("promptBorder", "text"),
    ("promptBorderRadius", "length"), ("promptColor", "colour"), ("promptTransition", "text"),
    ("promptBoxShadow", "text"), ("resultsWidth", "length"), ("resultsBackground", "colour"),
    ("resultsDistance", "length"), ("resultsBorderRadius", "length"), ("resultsBorder", "text"),
    ("resultsBoxShadow", "text"), ("resultFontSize", "length"),
    ("resultVerticalPadding", "length"), ("resultHorizontalPadding", "length"),
    ("resultPadding", "text"), ("resultTextColor", "colour"), ("resultLineHeight", "number"),
    ("resultDivider", "text"), ("resultLastDivider", "text"), ("resultTitleMargin", "text"),
    ("resultTitleFontWeight", "text"), ("resultTitleFontSize", "length"),
    ("resultTitleColor", "colour"), ("resultDescriptionFontSize", "length"),
    ("resultDescriptionDistance", "length"), ("resultDescriptionColor", "colour"),
    ("messageVerticalPadding", "length"), ("messageHorizontalPadding", "length"),
    ("messageHeaderFontSize", "length"), ("messageHeaderFontWeight", "text"),
    ("messageHeaderColor", "colour"), ("messageDescriptionDistance", "length"),
    ("messageDescriptionFontSize", "length"), ("messageDescriptionColor", "colour"),
    ("promptFocusBackground", "colour"), ("promptFocusBorderColor", "colour"),
    ("promptFocusColor", "colour"), ("resultHoverBackground", "colour"),
    ("invertedLoaderFillColor", "colour"), ("categoryActiveBackground", "colour"),
    ("categoryNameActiveColor", "colour"), ("resultActiveBorderLeft", "colour"),
    ("resultActiveBackground", "colour"), ("resultActiveBoxShadow", "text"),
    ("resultActiveTitleColor", "colour"), ("resultActiveDescriptionColor", "colour"),
    ("categoryBackground", "colour"), ("categoryBoxShadow", "text"),
    ("categoryDivider", "text"), ("categoryTransition", "text"),
    ("categoryResultsWidth", "length"), ("categoryResultBackground", "colour"),
    ("categoryResultLeftBorder", "text"), ("categoryNameWidth", "length"),
    ("categoryNameBackground", "colour"), ("categoryNameFontSize", "length"),
    ("categoryNamePadding", "text"), ("categoryNameFontWeight", "text"),
    ("categoryNameColor", "colour"),
))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import search
        old = search.TOKENS[name]
        search.TOKENS[name] = value
        return f"search.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _active_keeps_hover_colours() -> str:
    """A cascade bug no token reveals: `.result.active` keeps the lighter title colour."""
    from fomantic_qt import search
    original = search.resolve_result

    def resolve_result(hover=False, active=False):
        s = original(hover, active)
        if active:
            rest = original(hover, False)
            s.title_color, s.description_color = rest.title_color, rest.description_color
        return s
    search.resolve_result = resolve_result
    return "resolve_result: an active result keeps the resting title and description colours"


def _divider_unpainted() -> str:
    """Declared values right, painting wrong: the result dividers are not painted."""
    from fomantic_qt import search
    original = search.Search._paint_result

    def paint(self, p, row, o, panel):
        keep, row.border_bottom = row.border_bottom, False
        original(self, p, row, o, panel)
        row.border_bottom = keep
    search.Search._paint_result = paint
    return "Search._paint_result: the border-bottom between results is declared but not painted"


def _scale_duration() -> str:
    from fomantic_qt import search
    search.SCALE["duration_ms"] = 300.0
    return "SCALE['duration_ms']: 200 -> 300"


def _icon_fade() -> str:
    from fomantic_qt import search
    search.TRANSITIONS["icon"][0]["duration"] = "100ms"
    return "TRANSITIONS['icon'][0]['duration']: 300ms -> 100ms"


def _spin_duration() -> str:
    from fomantic_qt import search
    search.SPIN["duration_ms"] = 800.0
    return "SPIN['duration_ms']: 600 -> 800"


def _up_wraps() -> str:
    """Up on the first result must stay on it (the module does not wrap)."""
    from fomantic_qt import search

    def key(self, event):
        from PySide6.QtCore import Qt
        if event.key() == Qt.Key.Key_Up and self._active == 0 and self.is_visible_results():
            self._active = len(self._entries) - 1
            self._panel.update()
            return True
        return original(self, event)
    original = search.Search._key
    search.Search._key = key
    return "Search._key: Up on the first result wraps to the last"


def _enter_keeps_box() -> str:
    """Enter on the active result must hide the box."""
    from fomantic_qt import search

    def clicked(self, i):
        if self._empty or not 0 <= i < len(self._entries):
            return
        entry = self._entries[i]
        self.selected.emit(entry.data)
        self.set_value(entry.title)
    search.Search._result_clicked = clicked
    return "Search._result_clicked: selecting a result leaves the results box open"


def _no_delay() -> str:
    """Typing queries at once instead of after the 200 ms delay."""
    from fomantic_qt import search
    search.Search._input = lambda self, _t: self.query()
    return "Search._input: no searchDelay"


MUTATIONS = (
    Mutation("token-active-bg", 1, _token("resultActiveBackground", "#f3f4f6"),
             "off-by-one active result background in the token table"),
    Mutation("active-colours", 2, _active_keeps_hover_colours,
             "a cascade bug no token reveals: an active result keeps the resting text colours"),
    Mutation("dividers", 2, _divider_unpainted,
             "declared values right, painting wrong: only the pixel probes catch it"),
    Mutation("scale-duration", 3, _scale_duration,
             "the results scale in 300 ms instead of 200 ms (frames and declared)"),
    Mutation("icon-fade", 3, _icon_fade,
             "the icon's opacity transition takes 100 ms instead of 300 ms"),
    Mutation("spin-duration", 3, _spin_duration,
             "the loading ring turns in 800 ms instead of 600 ms (frames only)"),
    Mutation("up-wraps", 4, _up_wraps, "Up on the first result must not wrap"),
    Mutation("select-keeps-box", 4, _enter_keeps_box,
             "selecting a result hides the results box"),
    Mutation("no-delay", 4, _no_delay, "typing queries only after the 200 ms searchDelay"),
)

INIT_JS = """$.fn.transition.settings.useFailSafe = false;
window.__fqtSelected = {};
window.__fqtQueries = {};
var plain = %(plain)s, categorised = %(cat)s;
$('.ui.search').each(function () {
  var id = this.id;
  window.__fqtSelected[id] = [];
  window.__fqtQueries[id] = 0;
  $(this).search({
    type: $(this).hasClass('category') ? 'category' : 'standard',
    source: $(this).hasClass('category') ? categorised : plain,
    onSelect: function (r) { window.__fqtSelected[id].push(r.title); },
    onSearchQuery: function () { window.__fqtQueries[id] += 1; },
  });
});""" % {"plain": SOURCE_JS, "cat": CATEGORY_JS}


def _active_js(n: int) -> str:
    return (f"$(el).find('.result').eq({n - 1}).addClass('active').closest('.category')"
            ".addClass('active');")


def _hover_selector(sid: str, n: int) -> str:
    if SPECS[sid][1].get("kind") == "category":
        return f".results > .category:nth-child({n}) .result"
    return f".results > .result:nth-child({n})"


class SearchComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(id=sid, variant=sid[3:], tag="div", classes=cls, inner_html=inner,
                         text="", states=states, attrs={"data-term": term})
                for sid, (cls, kw, inner, src, term, states) in SPECS.items()]

    def browser_state(self, state: str) -> BrowserState:
        # The term comes from the specimen's own `data-term`, so one state name serves all.
        query = ("el.querySelector('.prompt').value = el.dataset.term; $(el).search('query');")
        # leave at once: `hide results` would queue a 200 ms `scale out` behind a paused
        # `scale in`, which would still be running when the next state is entered
        hide = ("$(el).find('.results').transition('stop all').transition('hide'); "
                "el.querySelector('.prompt').value = '';")
        if state == "default":
            return BrowserState()
        if state == "focus":
            return BrowserState(force=((".prompt", ("focus",)),))
        if state == "loading":   # the class only while the state is held: the ring never stops
            return BrowserState(enter_js="el.classList.add('loading');",
                                leave_js="el.classList.remove('loading');")
        if state == "open":
            return BrowserState(enter_js=query, leave_js=hide)
        if state == "open-focus":
            return BrowserState(force=((".prompt", ("focus",)),), enter_js=query, leave_js=hide)
        if state.startswith("open-active-"):
            n = int(state.rsplit("-", 1)[1])
            return BrowserState(enter_js=query + _active_js(n), leave_js=hide)
        if state.startswith("open-hover-"):
            n = int(state.rsplit("-", 1)[1])
            # the n-th result of a standard box, the result of the n-th category of the other
            sel = (f":is(.results > .result:nth-child({n}), "
                   f".results > .category:nth-child({n}) .result)")
            return BrowserState(force=((sel, ("hover",)),), enter_js=query, leave_js=hide)
        raise KeyError(state)

    def probe_points(self, img, style):
        w, h = img.size
        o = OUTSET
        mid = o + 19
        pts = {"prompt-pad": (o + 7, mid), "prompt-mid": (o + 120, mid),
               "prompt-top": (o + 120, o), "prompt-bottom": (o + 120, o + 37),
               "prompt-left": (o, mid)}
        return pts

    def ring_probes_for(self, specimen_id, scale, img, style, state="default"):
        """The loading ring read at every angle: the track (`::before`) over the whole
        circumference the arc (`::after`) leaves, the arc over a quarter of it."""
        if specimen_id != "se-loading" or state != "loading":
            return ()
        from fomantic_qt import search as s
        widget = s.Search(SOURCE, width=WIDTH, loading=True)
        ring, c = widget.ring_rect(), widget.ring_rect().center()
        # the ring is the icon's pseudo-elements: the icon's opacity (0.5 at rest) covers both
        k = widget._icon.value
        return (RingProbe("loading", (OUTSET + c.x()) * scale, (OUTSET + c.y()) * scale,
                          (ring.width() / 2 - widget.ring_width() / 2) * scale,
                          track=f"rgba(0, 0, 0, {0.1 * k:g})", arc=f"rgba(0, 0, 0, {0.87 * k:g})"),)

    def probe_points_for(self, specimen_id, img, style):
        from fomantic_qt import search as s
        o = OUTSET
        w, h = img.size
        pts = self.probe_points(img, style)
        cls, kw, _inner, src, term, _states = SPECS[specimen_id]
        entries = s.entries_for(s.search_object(term, src)) if term != NO_MATCH else []
        if kw.get("kind") == "category":
            entries = [e for e in entries if e.data.get("category")]
        lay = s.layout_results(entries, kw.get("kind", "standard"),
                               WIDTH if kw.get("fluid") else None)
        top = o + 38 + 7
        pts.update({"res-left": (o, top + 30), "res-right": (o + int(lay.width) - 1, top + 30),
                    "res-bottom": (o + int(lay.width // 2), top + int(lay.height) - 1),
                    "res-shadow": (o + int(lay.width // 2), top + int(lay.height) + 3),
                    "res-shadow-2": (o + int(lay.width // 2), top + int(lay.height) + 6),
                    "res-above": (o + int(lay.width // 2), top - 1)})
        for k, row in enumerate(lay.results):
            y = top + int(row.rect.y()) + 6
            pts[f"row{k + 1}-pad"] = (o + int(row.rect.x()) + 6, y)
            if row.border_bottom:
                # the divider fills the last row of the snapped box
                pts[f"row{k + 1}-sep"] = (o + int(row.rect.x()) + 6,
                                          top + int(row.rect.bottom() + 0.5) - 1)
        if lay.rows and lay.rows[0].kind == "category":
            for k, row in enumerate(lay.rows):
                pts[f"cat{k + 1}-name"] = (o + int(row.name_rect.x()) + 4,
                                           top + int(row.name_rect.y()) + 4)
        return {k: (x, y) for k, (x, y) in pts.items() if 0 <= x < w and 0 <= y < h}

    def frame_probe_points_for(self, specimen_id, img, style):
        """On a frame only flat areas: the prompt's straight edges and padding, each row's left
        padding and each category name. A box scaling in is re-rasterised in the browser and
        resampled in Qt, which anti-aliases its 1 px lines, its shadow and a curved edge
        differently (up to 8 levels at the first, dE 1.3 - 1.8)."""
        pts = self.probe_points_for(specimen_id, img, style)
        keep = {k: v for k, v in pts.items()
                if k in ("prompt-pad", "prompt-mid", "prompt-top", "prompt-bottom")
                or k.endswith("-pad") or k.endswith("-name")}
        return keep

    def qt_tokens(self):
        from fomantic_qt.search import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.search import Search
        cls, kw, inner, src, term, _states = SPECS[specimen.id]
        w = Search(src, width=WIDTH, parent=parent, **kw)
        w._fqt_term = term
        w._fqt_selected, w._fqt_queries = [], [0]
        w.selected.connect(lambda r, sel=w._fqt_selected: sel.append(r["title"]))
        w.queried.connect(lambda _t, q=w._fqt_queries: q.__setitem__(0, q[0] + 1))
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state == "default":
            return
        if state == "focus":
            qt_driver.focus(widget)
            return
        if state == "loading":
            widget.set_loading(True)
            return
        widget.set_value(widget._fqt_term)
        widget.query()
        if state == "open-focus":
            qt_driver.focus(widget)
        elif state.startswith("open-active-"):
            widget._active = int(state.rsplit("-", 1)[1]) - 1
        elif state.startswith("open-hover-"):
            n = int(state.rsplit("-", 1)[1])
            panel = widget._panel
            row = panel.layout_.rows[n - 1]
            row = row.children[0] if row.kind == "category" else row
            c = row.rect.translated(panel.box().topLeft()).center()
            QApplication.sendEvent(panel, QMouseEvent(
                QEvent.Type.MouseMove, c, panel.mapToGlobal(c), Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.search import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.tracks() + [widget._spin]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.search import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        out = {}
        if widget.is_visible_results():
            opacity, _ = widget._scale.values()
            out["results"] = {"opacity": f"{opacity:.4f}",
                              "transform": widget._scale.css_transform()}
        if widget._loading:
            out["ring"] = {"transform": widget.spin_css()}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "root":
            c = widget.box_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        if part == "prompt":
            c = widget.text_rect().center()
            return widget.field, widget.field.mapFromParent(QPoint(round(c.x()), round(c.y())))
        if part == "icon":
            c = widget.icon_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        if part[0] in "rc" and part.lstrip("cr").isdigit():
            n = int(part.lstrip("cr"))
            panel = widget._panel
            c = panel.layout_.results[n - 1].rect.translated(panel.box().topLeft()).center()
            return panel, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_value(self, widget):
        return widget.value()

    def qt_open(self, widget):
        return widget.is_visible_results()

    def qt_count(self, widget):
        return widget.result_count()

    def qt_active(self, widget):
        return widget.active_index()

    def qt_message(self, widget):
        return "No Results" if widget.message_shown() else ""

    def qt_focus_class(self, widget):
        return widget.has_focus_class()

    def qt_selected(self, widget):
        return "|".join(widget._fqt_selected)

    def qt_queries(self, widget):
        return widget._fqt_queries[0]

    def qt_animating(self, widget):
        return widget.is_animating()

    def qt_cat_active(self, widget):
        return "|".join(widget.category_active())

    def qt_focused_prompt(self, widget):
        return widget.is_focused()


_ALL = "[...el.querySelectorAll('.results .result')]"
COMPONENT = SearchComponent(
    name="search",
    fomantic_type="module",
    fomantic_name="search",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "input", "icon", "search", "transition", "loader"),
    scripts=("transition", "search"),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts=SCENARIO_PARTS,
    state_selector={},
    transitions=(TransitionSample("se-search", "open"),
                 TransitionSample("se-search", "focus"),
                 TransitionSample("se-loading", "loading")),
    timing_specimen="se-search",
    timing_parts=("prompt", "icon"),
    observables=(
        Observable("value", js="el.querySelector('.prompt').value", qt="qt_value"),
        Observable("open", js="$(el).find('> .results').is(':visible')", qt="qt_open"),
        Observable("animating", js="$(el).find('> .results').hasClass('animating')",
                   qt="qt_animating"),
        Observable("count", js=f"{_ALL}.length", qt="qt_count"),
        Observable("active", js=f"{_ALL}.findIndex(r => r.classList.contains('active'))",
                   qt="qt_active"),
        Observable("message",
                   js="(el.querySelector('.results .message .header') || {textContent: ''})"
                      ".textContent", qt="qt_message"),
        Observable("focus", js="el.classList.contains('focus')", qt="qt_focus_class"),
        Observable("prompt-focused", js="document.activeElement === el.querySelector('.prompt')",
                   qt="qt_focused_prompt"),
        Observable("selected", js="(window.__fqtSelected[el.id] || []).join('|')",
                   qt="qt_selected"),
        Observable("queries", js="window.__fqtQueries[el.id]", qt="qt_queries"),
        Observable("category-active",
                   js="[...el.querySelectorAll('.category.active > .name')]"
                      ".map(n => n.textContent).join('|')", qt="qt_cat_active"),
    ),
    mutations=MUTATIONS,
)

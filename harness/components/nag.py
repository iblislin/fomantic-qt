# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.nag`.

Markup is this module's own (the pinned package ships no nag example page): a `div.ui.nag`
with a `span.title` and the `close icon`. Reference behaviour comes from Fomantic's own nag
module (``scripts=("nag",)``), initialised on every specimen with its dismissal kept in the
reference page's `localStorage` (an empty one: Playwright's browser is a throwaway profile,
and ``init_js`` clears it first), under the specimen's id as key, and with the show animation
finished at once so the page starts settled.

The module shows and hides with jQuery's ``slideDown`` / ``slideUp`` (a ``fadeIn`` / ``fadeOut``
for ``nag-fade``), which are not Web Animations. As accordion.py does, ``init_js`` installs a
clock the harness can freeze and seek (``window.__fqtSeek``), and the tier 3 states
``showing`` / ``hiding`` start a do-nothing Web Animation of the same 500 ms on the nag so the
seek has a timeline to take its absolute times from.

States: ``default``, ``hover`` and ``close-hover`` (the pointer over the close icon, which
is over the nag too); ``showing`` / ``hiding`` exist for tier 3 only.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable, Part,
                               Specimen, TokenSpec, TransitionSample)

from fomantic_qt import nag as _nag

TITLE = "We use cookies"
INNER = f'<span class="title">{TITLE}</span><i class="close icon"></i>'
COLOURS = _nag.COLOURS
SIZE_NAMES = tuple(s for s in _nag.SIZES if s != "medium")
BOX_STATES = ("default", "hover", "close-hover")
WIDTH = 368.0

# id -> (class list, Nag kwargs, states)
SPECS: dict[str, tuple[str, dict, tuple[str, ...]]] = {
    "nag-default": ("ui nag", {}, BOX_STATES),
    "nag-inverted": ("ui inverted nag", {"inverted": True}, BOX_STATES),
    "nag-bottom": ("ui bottom nag", {}, ("default",)),
    **{f"nag-{c}": (f"ui {c} nag", {"colour_name": c},
                    ("default", "hover") if c == "black" else ("default",)) for c in COLOURS},
    **{f"nag-inverted-{c}": (f"ui inverted {c} nag", {"inverted": True, "colour_name": c},
                             ("default",)) for c in COLOURS},
    **{f"nag-{s}": (f"ui {s} nag", {"size": s}, ("default",)) for s in SIZE_NAMES},
    # tier 4 fixtures (and the fade, which tier 3 samples)
    "nag-fade": ("ui nag", {"animation": "fade"}, ()),
    "nag-store": ("ui nag", {}, ()),
    "nag-persist": ("ui nag", {"persist": True}, ()),
    "nag-timed": ("ui nag", {}, ()),
}

MARKUP = f'<div class="ui nag">{INNER}</div>'
WANTED = {"nag": "ui nag"}
PAD = 16
OUTSET = 6
CELL = 62
VIEWPORT = (int(WIDTH) + 2 * PAD, 2 * PAD + CELL * len(SPECS))

CLOSE = ".close.icon"
PARTS = (
    Part("title", ".title", declared=("fontSize", "fontWeight")),
    Part("close", CLOSE, kind="icon", declared=("opacity", "color")),
    # the nag itself, for the box height a slide animates (a measured, +-1 px, value)
    Part("self", "", measured=("height",)),
)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    *(TokenSpec(n, k) for n, k in (
        ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
        ("position", "text"), ("width", "percent"), ("zIndex", "number"), ("margin", "length"),
        ("background", "colour"), ("opacity", "number"), ("minHeight", "length"),
        ("padding", "text"), ("lineHeight", "length"), ("boxShadow", "shadow"),
        ("fontSize", "length"), ("textAlign", "text"), ("color", "colour"),
        ("transition", "text"), ("titleColor", "colour"), ("titleMargin", "text"),
        ("closeSize", "length"), ("closeMargin", "text"), ("closeTop", "percent"),
        ("closeRight", "length"), ("closeColor", "colour"), ("closeTransition", "text"),
        ("closeOpacity", "number"), ("nagHoverBackground", "colour"),
        ("nagHoverOpacity", "number"), ("closeHoverOpacity", "number"), ("top", "length"),
        ("bottom", "length"), ("borderRadius", "length"), ("topBorderRadius", "text"),
        ("bottomBorderRadius", "text"), ("invertedBackground", "colour"),
        ("invertedTitleColor", "colour"), ("invertedCloseColor", "colour"),
        ("groupedBorderRadius", "length"), ("darkTextColor", "colour"),
        ("invertedTextColor", "colour"), ("textColor", "colour"), ("white", "colour"))),
    *(TokenSpec(s, "length") for s in _nag.SIZES),
    *(TokenSpec(f"{s}Raw", "number") for s in _nag.SIZES),
    *(TokenSpec(n, "colour") for c in COLOURS for n in _nag._site(c)),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import nag
        old = nag.TOKENS[name]
        nag.TOKENS[name] = value
        return f"nag.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _inverted_black_dark_title() -> str:
    """A cascade bug no token reveals: `.ui.inverted.black.nag .title` is not applied."""
    from fomantic_qt import nag
    original = nag.resolve

    def resolve(hover=False, close_hover=False, colour_name=None, inverted=False):
        s = original(hover, close_hover, colour_name, inverted)
        if inverted and colour_name == "black":
            s.title_color = nag._c("invertedTitleColor")
        return s
    nag.resolve = resolve
    return "resolve: an inverted black nag keeps the inverted title colour"


def _shadow_unpainted() -> str:
    """Declared values right, painting wrong: the nag's drop shadow is not painted."""
    from dataclasses import replace

    from fomantic_qt import nag
    original = nag.paint_box
    nag.paint_box = lambda p, rect, box, *a, **k: original(p, rect, replace(box, shadows=[]),
                                                           *a, **k)
    return "paint_box: the box-shadow is declared but not painted"


def _slide_duration() -> str:
    from fomantic_qt import nag
    nag.SLIDE["duration_ms"] = 400.0
    return "SLIDE['duration_ms']: 500 -> 400"


def _close_fade() -> str:
    from fomantic_qt import nag
    nag.TRANSITIONS["close"][0]["duration"] = "0.3s"
    return "TRANSITIONS['close'][0]['duration']: 0.2s -> 0.3s"


def _close_stores_nothing() -> str:
    """Closing hides the nag but forgets to remember it."""
    from fomantic_qt import nag

    def dismiss(self):
        self.hide_nag()
        self.dismissed.emit()
    nag.Nag.dismiss = dismiss
    return "Nag.dismiss: the dismissal is not stored"


def _close_counts_as_click() -> str:
    """A click on the close icon also counts as a click on the nag."""
    from fomantic_qt import nag
    original = nag.Nag.dismiss

    def dismiss(self):
        original(self)
        self.clicked.emit()
    nag.Nag.dismiss = dismiss
    return "Nag.dismiss: a dismissal also emits clicked"


def _hide_jumps_the_queue() -> str:
    """A hide asked during the show animation cancels it instead of waiting for it."""
    from fomantic_qt import nag

    def hide_nag(self):
        if self._displayed:
            self._queue.clear()
            self._start("out")
        else:
            self.hidden.emit()
    nag.Nag.hide_nag = hide_nag
    return "Nag.hide_nag: no effects queue, a hide interrupts a show"


MUTATIONS = (
    Mutation("token-inverted-bg", 1, _token("invertedBackground", "#f3f4f6"),
             "off-by-one inverted background in the token table"),
    Mutation("inverted-black-title", 2, _inverted_black_dark_title,
             "a cascade bug no token reveals: the inverted black nag's title"),
    Mutation("shadow", 2, _shadow_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("slide-duration", 3, _slide_duration,
             "the slide takes 400 ms instead of 500 ms (frames and tier 4 timing)"),
    Mutation("close-fade", 3, _close_fade,
             "the close icon's opacity transition takes 0.3 s instead of 0.2 s"),
    Mutation("dismiss-stores", 4, _close_stores_nothing,
             "closing must store the dismissal"),
    Mutation("close-is-click", 4, _close_counts_as_click,
             "a click on the close icon is not a click on the nag"),
    Mutation("hide-queue", 4, _hide_jumps_the_queue,
             "a hide during a show waits for it (jQuery's effects queue)"),
)

# -- the reference page -----------------------------------------------------------------

# Date.now is what jQuery's effects read: frozen when a transition state is entered, and each
# seek sets it `ms` after the freeze and ticks the effects.
INIT_JS = """(function () {
  const real = Date.now.bind(Date);
  let frozen = null, base = 0;
  Date.now = () => (frozen === null ? real() : frozen);
  window.__fqtClock = {freeze() { frozen = real(); base = frozen; }, thaw() { frozen = null; }};
  window.__fqtSeek = (ms) => { if (frozen !== null) { frozen = base + ms; jQuery.fx.tick(); } };
})();
localStorage.clear();
$('.ui.nag').each(function () {
  var s = {storageMethod: 'localstorage', key: this.id};
  if (this.id === 'nag-fade') s.animation = {show: 'fade', hide: 'fade'};
  if (this.id === 'nag-persist') s.persist = true;
  $(this).nag(s);
});
$('.ui.nag').finish();"""

# A Web Animation that changes nothing, so the tier 3 seek has the module's 500 ms timeline.
_GHOST = "el.animate([{'--fqt-ghost': 0}, {'--fqt-ghost': 1}], {duration: 500});"
_RESTORE = ("window.__fqtClock.thaw(); $(el).stop(true, true); $(el).show();")

ACTIONS = {
    "show": "$(el).nag('show')",
    "hide": "$(el).nag('hide')",
    "dismiss": "$(el).nag('dismiss')",
    "clear": "$(el).nag('clear')",
    "timer": "$(el).nag({storageMethod: 'localstorage', key: el.id, displayTime: 300})",
}


def _settings(kw: dict) -> dict:
    return {k: v for k, v in kw.items() if k in ("colour_name", "inverted", "size", "animation",
                                                 "persist")}


class NagComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()   # refuses classes the CSS does not name
        return [Specimen(id=sid, variant=sid[4:], tag="div", classes=cls, inner_html=INNER,
                         text=TITLE, states=states) for sid, (cls, kw, states) in SPECS.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        if state == "hover":
            return BrowserState(force=((None, ("hover",)),))
        if state == "close-hover":
            return BrowserState(force=((None, ("hover",)), (CLOSE, ("hover",))))
        if state == "showing":   # hidden, then shown, the clock frozen at the start
            return BrowserState(
                enter_js="$(el).stop(true, true).hide(); window.__fqtClock.freeze(); "
                         + _GHOST + " $(el).nag('show');", leave_js=_RESTORE)
        if state == "hiding":
            return BrowserState(
                enter_js="window.__fqtClock.freeze(); " + _GHOST + " $(el).nag('hide');",
                leave_js=_RESTORE)
        raise KeyError(state)

    def probe_points(self, img, style):
        """The padding left of the title, the top and left edges, the corner outside the
        rounded corner and the drop shadow below and beside the box (never text)."""
        w, h = img.size
        o = OUTSET
        bh = h - 2 * o
        mid = o + bh // 2
        pts = {"corner": (o, o), "left-edge": (o, mid), "top-edge": (o + 60, o),
               "pad": (o + 40, mid), "pad-right": (w - o - 60, mid),
               "shadow-bottom": (o + 180, o + bh), "shadow-bottom-2": (o + 180, o + bh + 1),
               "shadow-left": (o - 1, mid), "shadow-right": (w - o, mid)}
        return {k: (x, y) for k, (x, y) in pts.items() if 0 <= y < h}

    def qt_tokens(self):
        from fomantic_qt.nag import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.nag import Nag
        kw = _settings(SPECS[specimen.id][1])
        w = Nag(TITLE, width=WIDTH, parent=parent, **kw)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from harness import qt_driver
        if state == "default":
            return
        if state == "hover":
            qt_driver.enter(widget)
        elif state == "close-hover":
            widget.hover_close()
        elif state == "showing":
            widget.hide_nag()
            qt_driver.settle(self, widget)
            widget.show_nag()
        elif state == "hiding":
            widget.hide_nag()
        else:
            raise KeyError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.nag import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.tracks()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.nag import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        m = self.qt_measure(widget)
        return {"height": m["parts"]["self"]["style"]["height"].removesuffix("px"),
                "padding-top": m["style"]["paddingTop"].removesuffix("px")}

    def qt_frame_parts(self, widget):
        return {"close": {"opacity": f"{widget.style_now().close_opacity:.4f}"}} \
            if widget.is_displayed() else {}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        r = {"root": widget.box_rect, "title": widget.title_rect,
             "close": widget.close_rect}.get(part)
        if r is None:
            return super().qt_part_at(widget, part)
        c = r().center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_act(self, widget, name):
        if name == "show":
            widget.show_nag()
        elif name == "hide":
            widget.hide_nag()
        elif name == "dismiss":
            widget.dismiss()
        elif name == "clear":
            widget.clear()
        elif name == "timer":
            widget.set_display_time(300)
        else:
            super().qt_act(widget, name)

    def qt_visible(self, widget):
        return widget.is_displayed()

    def qt_stored(self, widget):
        return widget.stored()

    def qt_animating(self, widget):
        return widget.is_animating()


COMPONENT = NagComponent(
    name="nag",
    fomantic_type="module",
    fomantic_name="nag",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "nag", "icon"),
    scripts=("nag",),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"root": "", "title": ".title", "close": CLOSE},
    actions=ACTIONS,
    transitions=(TransitionSample("nag-default", "showing"),
                 # Not 0.75: the box is 2.6 px tall there, three rows of anti-aliased corner
                 # and shadow where Skia's and Qt's coverage differ by up to 11 levels
                 # (dE2000 1.9 - 2.7 on one corner pixel, whatever radius model is used).
                 TransitionSample("nag-default", "hiding", fractions=(0.0, 0.25, 0.5)),
                 TransitionSample("nag-default", "close-hover"),
                 TransitionSample("nag-fade", "showing")),
    timing_specimen="nag-default",
    timing_parts=("close",),
    frame_values=(FrameValue("height", "self", "height", "px"),
                  FrameValue("padding-top", None, "paddingTop", "px")),
    observables=(
        Observable("visible", js="getComputedStyle(el).display !== 'none'", qt="qt_visible"),
        Observable("stored", js="localStorage.getItem(el.id)", qt="qt_stored"),
        Observable("animating", js="$(el).is(':animated')", qt="qt_animating"),
    ),
    mutations=MUTATIONS,
)

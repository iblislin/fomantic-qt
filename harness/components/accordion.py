# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.accordion` and `.ui.styled.accordion`.

Markup is this module's own (the pinned package ships no accordion example
page): a `.ui.accordion` of two `.title` / `.content` pairs, each title with
the `dropdown icon` and each content one paragraph.

Reference behaviour comes from Fomantic's own accordion module
(``scripts=("transition", "accordion")``). Its slide is a jQuery ``slideDown`` /
``slideUp``, which is not a Web Animation, so ``init_js`` installs a clock the
harness can freeze and seek (``window.__fqtSeek``, called by the tier 3 seek
with the same absolute time the Web Animations are seeked to): ``Date.now`` is
frozen when a transition state is entered, and each frame advances it and ticks
jQuery's effects. The module's children fade (transition module) is a CSS
animation and is seeked the ordinary way.

States: ``default``, ``hover`` (title 1), ``open`` (title 1 open, slide and
fade finished), ``open-hover``, ``open-2`` (title 2 open). ``opening`` and
``closing`` exist for tier 3 only (the slide in flight, clock frozen).

Parts: ``t<i>`` title, ``i<i>`` its icon, ``c<i>`` content and ``p<i>`` its
paragraph. A content part exists only while the content is displayed
(`.active` once open, `.animating` during a slide), because a `display: none`
element still has a (zero) rect in the browser.
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, FrameValue, Mutation, Observable,
                               OwnToken, Part, Specimen, TokenSpec, TransitionSample)

ITEMS = (("What is a dog?", "A dog is a type of domesticated animal."),
         ("What kinds are there?", "There are many breeds of dogs around."))
ITEM = ('<div class="title"><i class="dropdown icon"></i>{title}</div>'
        '<div class="content"><p>{text}</p></div>')
INNER = "".join(ITEM.format(title=t, text=x) for t, x in ITEMS)
MARKUP = (f'<div class="ui accordion">{INNER}</div>\n'
          f'<div class="ui styled accordion">{INNER}</div>')
WANTED = {"accordion": "ui accordion", "styled": "ui styled accordion"}
STATES = {
    "accordion": ("default", "open", "open-2"),
    "styled": ("default", "hover", "open", "open-hover", "open-2"),
}
VIEWPORT_W = 656
PAD = 16
CELL = 150
OUTSET = 4

# Where the content parts are (`:is(.active, .animating)`: displayed only).
SHOWN = ":is(.active, .animating)"
CONTENT = {1: f".content:nth-child(2){SHOWN}", 2: f".content:nth-child(4){SHOWN}"}
TITLE = {1: ".title:nth-child(1)", 2: ".title:nth-child(3)"}
TITLE_DECLARED = ("fontWeight", "fontSize", "paddingTop", "paddingRight", "paddingBottom",
                  "paddingLeft")
CONTENT_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")
PARTS = tuple(
    part
    for i in (1, 2)
    for part in (
        Part(f"t{i}", TITLE[i], declared=TITLE_DECLARED),
        Part(f"i{i}", f"{TITLE[i]} > i.icon", kind="icon", declared=("transform",)),
        Part(f"c{i}", CONTENT[i], declared=CONTENT_DECLARED, measured=("height",)),
        Part(f"p{i}", f"{CONTENT[i]} > p", declared=("opacity",)),
    ))

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("titleFontSize", "length"), ("titleColor", "colour"), ("titleLineHeight", "number"),
    ("iconOpacity", "number"), ("iconWidth", "length"), ("iconHeight", "length"),
    ("styledWidth", "length"), ("styledBackground", "colour"),
    ("styledBorderRadius", "length"), ("styledBoxShadow", "shadow"),
    ("styledTitleFontWeight", "weight"), ("styledTitleColor", "colour"),
    ("borderColor", "colour"), ("styledTitleHoverBackground", "colour"),
    ("styledTitleHoverColor", "colour"), ("styledActiveTitleBackground", "colour"),
    ("styledActiveTitleColor", "colour"),
))

# The reference page's clock: jQuery reads Date.now() for every effect, so a
# frozen Date.now freezes a slide, and `window.__fqtSeek(ms)` moves it to
# ``ms`` after the freeze. The transition module's fail-safe timer (duration +
# 100 ms, wall clock) would complete a paused animation behind the seek, so it is
# turned off: in the defaults, and in each call's settings, because the accordion
# module asks for it explicitly (`useFailSafe: true` on its children's fade) and a
# call's settings override the defaults. A 400 ms stall after the entry let the
# timer complete the held fade (issue #2); `animationend` still fires when an
# animation is finished, so only the timer is turned off.
INIT_JS = """$.fn.transition.settings.useFailSafe = false;
(function () {
  const transition = $.fn.transition;
  $.fn.transition = Object.assign(function (...args) {
    return transition.apply(this, args.map(a => ($.isPlainObject(a)
      ? Object.assign({}, a, {useFailSafe: false}) : a)));
  }, transition);
})();
(function () {
  const real = Date.now.bind(Date);
  let frozen = null, base = 0;
  Date.now = () => (frozen === null ? real() : frozen);
  window.__fqtClock = {freeze() { frozen = real(); base = frozen; }, thaw() { frozen = null; }};
  window.__fqtSeek = (ms) => { if (frozen !== null) { frozen = base + ms; jQuery.fx.tick(); } };
})();
$('.ui.accordion').accordion();"""

_FINISH = "$(el).find('.content').finish();"
# Finishing a slide up hides the content (`display: none`), which cancels its
# children's fade out: no `animationend` comes, and with the fail-safe timer off
# the transition module would leave them `.animating` for the next entry. They
# are completed here the way the fail-safe timer completes them (a triggered
# `animationend`), at once instead of 450 ms later.
_CLOSE_ALL = ("window.__fqtClock.thaw(); "
              "$(el).find('.title.active').each(function () { $(el).accordion('close', "
              "$(el).find('> .title').index(this)); }); " + _FINISH
              + " $(el).find('.content > .animating').each(function () { "
                "$(this).triggerHandler('animationend'); });")


def _open(i: int) -> str:
    return f"$(el).accordion('open', {i}); {_FINISH}"


# The slots of `Accordion` that Fomantic's does not have (#29).
OWN_TOKENS = (
    OwnToken("summaryFontSize", "0.875em", 29, "the summary, as a comment's metadata"),
    OwnToken("summaryColor", "rgba(0, 0, 0, 0.4)", 29, "the summary, as a comment's metadata"),
    OwnToken("summarySpacing", "0.5em", 29, "the summary, after the title"),
    OwnToken("focusRingColor", "#96c8da", 29, "a focusable title, as the checkbox's focus"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import accordion
        old = accordion.TOKENS[name]
        accordion.TOKENS[name] = value
        return f"accordion.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _last_padding_kept() -> str:
    """A cascade bug no token reveals: the last content keeps its bottom padding."""
    from fomantic_qt import accordion
    original = accordion.content_padding

    def content_padding(variant, last):
        return original(variant, False)
    accordion.content_padding = content_padding
    return "content_padding: the last content keeps `padding-bottom: 1em`"


def _title_border_unpainted() -> str:
    """Declared values right, painting wrong: the styled titles' separators vanish."""
    from fomantic_qt import accordion
    original = accordion.resolve_title

    def resolve_title(variant, index, active, hover):
        s = original(variant, index, active, hover)
        s.border_top_color = accordion.CLEAR  # declared border stays, painted colour is lost
        return s
    accordion.resolve_title = resolve_title
    return "resolve_title: the styled title separator is painted transparent"


def _hover_unstyled() -> str:
    """A hovered styled title keeps its resting colour."""
    from fomantic_qt import accordion
    original = accordion.resolve_title

    def resolve_title(variant, index, active, hover):
        return original(variant, index, active, False)
    accordion.resolve_title = resolve_title
    return "resolve_title: hover no longer restyles a title"


def _slide_duration() -> str:
    """The slide runs 300 ms instead of the module's 350 ms."""
    from fomantic_qt import accordion
    accordion.SETTINGS["duration"] = 300
    return "accordion.SETTINGS['duration']: 350 -> 300"


def _fade_easing() -> str:
    from fomantic_qt import accordion
    accordion.SETTINGS["fade_easing"] = "linear"
    return "accordion.SETTINGS['fade_easing']: ease -> linear"


def _icon_duration() -> str:
    from fomantic_qt import accordion
    original = accordion.ms
    accordion.ms = lambda value: 150.0 if value == "100ms" else original(value)
    return "accordion.ms: the icon / title fades are built 150 ms long"


def _not_exclusive() -> str:
    """Opening one title no longer closes the others."""
    from fomantic_qt import accordion
    original = accordion.Accordion.__init__

    def init(self, items, variant="accordion", width=300.0, exclusive=True, parent=None):
        original(self, items, variant, width, False, parent)
    accordion.Accordion.__init__ = init
    return "Accordion: `exclusive` defaults to false"


def _enter_toggles() -> str:
    """A title becomes keyboard operable (Fomantic's `div.title` is not)."""
    from PySide6.QtCore import Qt

    from fomantic_qt import accordion
    accordion.Accordion.setFocusPolicy = lambda self, policy: None
    original = accordion.Accordion.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        QWidgetFocus = Qt.FocusPolicy.StrongFocus
        super(accordion.Accordion, self).setFocusPolicy(QWidgetFocus)

    def key_press(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Space):
            self.toggle(0)
            event.accept()
            return
        super(accordion.Accordion, self).keyPressEvent(event)
    accordion.Accordion.__init__ = init
    accordion.Accordion.keyPressEvent = key_press
    return "Accordion: focusable, and Enter / Space toggle the first title"


MUTATIONS = (
    Mutation("token-title-colour", 1, _token("styledTitleColor", "rgba(0, 0, 0, 0.41)"),
             "off-by-one styled title colour in the token table"),
    Mutation("last-padding", 2, _last_padding_kept,
             "a cascade bug no token reveals: the last content keeps its bottom padding"),
    Mutation("hover-colour", 2, _hover_unstyled,
             "a cascade bug no token reveals: the styled hover colour is lost"),
    Mutation("separator", 2, _title_border_unpainted,
             "declared values right, painting wrong: only the pixels catch it"),
    Mutation("slide-duration", 3, _slide_duration,
             "the slide takes 300 ms instead of 350 ms; only the sampled frames see it"),
    Mutation("fade-easing", 3, _fade_easing,
             "the children fade linearly instead of with `ease`"),
    Mutation("icon-duration", 3, _icon_duration,
             "the icon turns in 150 ms instead of 100 ms"),
    Mutation("exclusive", 4, _not_exclusive,
             "opening a title leaves the others open"),
    Mutation("keyboard", 4, _enter_toggles,
             "a title becomes focusable and Enter toggles it"),
)


class AccordionComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"ac-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=STATES[v])
                for v, el in found.items()]

    def browser_state(self, state: str) -> BrowserState:
        hover = ((TITLE[1], ("hover",)),)
        if state == "default":
            return BrowserState()
        if state == "hover":
            return BrowserState(force=hover)
        if state == "open":
            return BrowserState(enter_js=_open(0), leave_js=_CLOSE_ALL)
        if state == "open-hover":
            return BrowserState(force=hover, enter_js=_open(0), leave_js=_CLOSE_ALL)
        if state == "open-2":
            return BrowserState(enter_js=_open(1), leave_js=_CLOSE_ALL)
        if state == "opening":  # the slide in flight, the clock frozen at its start
            return BrowserState(enter_js="window.__fqtClock.freeze(); "
                                         "$(el).accordion('open', 0);", leave_js=_CLOSE_ALL)
        if state == "closing":  # open and settled, then sliding up, frozen
            # Tier 3 holds the timeline before this runs (transition_hold), so the open
            # is settled by finishing its animations (the children's fade, the icon's
            # turn), not by waiting for them: a frame then dispatches the `animationend`
            # that completes the fade in the transition module. A real 500 ms wait was
            # here before (issue #2): it settles nothing on a held timeline.
            return BrowserState(
                enter_js=_open(0) + """ return (async () => {
                  const busy = () => el.querySelector('.content.animating, .content .animating');
                  for (let i = 0; i < 100 && busy(); i++) {
                    document.getAnimations().forEach(a => {
                      if (a.effect && a.effect.target && el.contains(a.effect.target)) a.finish();
                    });
                    await new Promise(r => requestAnimationFrame(r));
                  }
                  if (busy()) throw new Error('accordion: the open did not settle');
                  document.getAnimations().forEach(a => {
                    if (a.effect && a.effect.target && el.contains(a.effect.target)) a.finish();
                  });
                  window.__fqtClock.freeze();
                  $(el).accordion('close', 0);
                })();""",
                leave_js=_CLOSE_ALL)
        raise KeyError(state)

    def probe_points(self, img, style):
        """A column at the right edge (title separators, the content's blank rows;
        never text) and the pixels just outside both sides (the styled ring)."""
        w, h = img.size
        o = OUTSET
        pts = {"left-outside": (o - 1, h // 2), "right-outside": (w - o, h // 2)}
        for k, y in enumerate(range(o + 1, h - o - 3, 3)):
            pts[f"col-{k}"] = (w - o - 12, y)
        return pts

    def qt_tokens(self):
        from fomantic_qt.accordion import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.accordion import Accordion
        w = Accordion(ITEMS, specimen.variant, width=VIEWPORT_W - 2 * PAD, parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state == "default":
            return
        if state in ("open", "open-hover", "open-2"):
            widget.open(1 if state == "open-2" else 0)
            qt_driver.settle(self, widget)
        elif state == "opening":
            widget.open(0)
        elif state == "closing":
            widget.open(0)
            qt_driver.settle(self, widget)
            widget.close(0)
        if state in ("hover", "open-hover"):
            c = widget.title_rect(0).center()
            QApplication.sendEvent(widget, QMouseEvent(
                QEvent.Type.MouseMove, c, widget.mapToGlobal(c), Qt.MouseButton.NoButton,
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.accordion import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.accordion import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        return {f"t{i + 1}-color": widget._tcolor[i].value.name(QColor.NameFormat.HexArgb)
                for i in range(widget.count())}

    def qt_frame_parts(self, widget):
        from fomantic_qt.accordion import measure
        out = {}
        for name, part in measure(widget)["parts"].items():
            style = part["style"]
            if name[0] == "i":
                out[name] = {"transform": style["transform"]}
            elif name[0] == "c":
                out[name] = {"height": style["height"], "paddingTop": style["paddingTop"],
                             "paddingBottom": style["paddingBottom"]}
            elif name[0] == "p":
                out[name] = {"opacity": style["opacity"]}
        return out

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        c = widget.title_rect(int(part[5:]) - 1).center()
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_open_titles(self, widget):
        return widget.open_titles()

    def qt_shown(self, widget):
        return widget.shown_contents()

    def qt_active_contents(self, widget):
        return widget.active_contents()

    def qt_hover_title(self, widget):
        return widget.hover_index()


def _indices(selector: str, test: str) -> str:
    return (f"[...el.querySelectorAll(':scope > {selector}')]"
            f".map((c, i) => ({test}) ? i : -1).filter(i => i >= 0)")


COMPONENT = AccordionComponent(
    name="accordion",
    fomantic_type="module",
    fomantic_name="accordion",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "accordion", "transition", "icon"),
    scripts=("transition", "accordion"),
    init_js=INIT_JS,
    viewport=(VIEWPORT_W, 2 * PAD + CELL * len(WANTED)),
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    own_tokens=OWN_TOKENS,
    parts=PARTS,
    scenario_parts={"title1": TITLE[1], "title2": TITLE[2]},
    transitions=(TransitionSample("ac-accordion", "opening"),
                 TransitionSample("ac-accordion", "closing"),
                 TransitionSample("ac-styled", "opening"),
                 TransitionSample("ac-styled", "hover")),
    transition_hold="before_enter",  # see browser_state: "closing" settles without the clock
    timing_specimen="ac-styled",
    timing_parts=("t1", "i1", "t2", "i2"),
    frame_values=(FrameValue("t1-color", "t1", "color", "colour"),
                  FrameValue("t2-color", "t2", "color", "colour")),
    observables=(
        # `.active` is on a title the moment it opens and off the moment it closes;
        # on a content only once the slide down has ended (and off when the slide up has).
        Observable("open", qt="qt_open_titles",
                   js=_indices("div.title", "c.classList.contains('active')")),
        Observable("shown", qt="qt_shown",
                   js=_indices("div.content", "getComputedStyle(c).display !== 'none'")),
        Observable("content-active", qt="qt_active_contents",
                   js=_indices("div.content", "c.classList.contains('active')")),
        Observable("hover-title", qt="qt_hover_title",
                   js="[...el.querySelectorAll(':scope > div.title')]"
                      ".findIndex(t => t.matches(':hover'))"),
    ),
    mutations=MUTATIONS,
)

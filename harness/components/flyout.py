# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.flyout` (Fomantic's flyout module).

Every specimen is a *scene*: a `.pushable` context (480 x 260, the module's ``context:`` setting,
white so that the pusher inherits an opaque background) holding a `.ui.flyout` (a close icon, a
`.ui.header`, a content line and two actions, Cancel `deny` and OK `approve`) and a `.pusher`
with an Open button (``flyout('attach events', ...)``). Four scenes cover the directions: left,
right, top and bottom. The scene is the specimen root; the flyout, its header, content, actions,
close icon and buttons, the pusher and its `::after` dimmer are parts. States: ``hidden``,
``visible`` (the module's `show` finished: `visible` and `dimmed`, `animating` gone, focus on
the first action) and ``close-hover`` (visible, the pointer on the close icon).

Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRectF, Signal

from fomantic_qt import _pushable
from fomantic_qt import flyout as _flyout
from fomantic_qt.button import Button
from fomantic_qt.flyout import FlyoutContext
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

SCENE_W, SCENE_H = 480, 260
CELL = 280
PAD = 16
TITLE = "Flyout"
TEXT = "Flyout content."
BUTTONS = (("Cancel", "basic", "cancel"), ("OK", "primary", "ok"))
BUTTON_AT = (16, 16)
MARKER = 12
EASE = (0.25, 0.1, 0.25, 1.0)
SAMPLE_FRACTIONS = (0.0, 0.25, 0.5, 0.75, 1.0)


@dataclass(frozen=True)
class Scene:
    id: str
    direction: str


SCENES = tuple(Scene(f"fl-{d}", d) for d in _pushable.DIRECTIONS)

FLYOUT_CLASSES = {d: f"ui {d} flyout" for d in _pushable.DIRECTIONS}
_ACTIONS = "".join(
    f'<button class="ui {v} button" data-part="{n}">{t}</button>' for t, v, n in BUTTONS)
MARKUP = "\n".join(
    f'<div class="{c}"><i class="close icon"></i><div class="ui header">{TITLE}</div>'
    f'<div class="content">{TEXT}</div><div class="actions">{_ACTIONS}</div></div>'
    for c in FLYOUT_CLASSES.values())

TOKEN_NAMES = (
    ("perspective", "length"), ("duration", "duration"), ("easing", "easing"),
    ("dimmerColor", "colour"), ("dimmerTransition", "text"),
    ("blurredBackgroundColor", "colour"), ("blurredEndFilter", "text"),
    ("canvasBackground", "colour"), ("boxShadow", "shadow"), ("horizontalBoxShadow", "shadow"),
    ("verticalBoxShadow", "shadow"), ("bottomLayer", "number"), ("middleLayer", "number"),
    ("fixedLayer", "number"), ("topLayer", "number"), ("dimmerLayer", "number"),
    ("actionBorder", "text"), ("actionBackground", "colour"), ("actionPadding", "length"),
    ("actionAlign", "text"), ("buttonDistance", "length"), ("buttonCenteredDistance", "length"),
    ("buttonLeftDistance", "length"), ("contentMinHeight", "text"),
    ("contentMinHeightWithoutHeader", "text"), ("scrollingContentMaxHeight", "text"),
    ("scrollingContentMaxHeightWithoutHeader", "text"),
    ("scrollingContentMaxHeightTopBottom", "text"), ("closeOpacity", "number"),
    ("closeSize", "length"), ("closeColor", "colour"), ("closeHitbox", "length"),
    ("closePadding", "length"), ("closeMargin", "text"), ("closeTop", "length"),
    ("closeRight", "length"), ("headerMargin", "length"), ("headerVerticalPadding", "length"),
    ("headerHorizontalPadding", "length"), ("headerPadding", "text"),
    ("headerBackground", "colour"), ("headerColor", "colour"), ("headerBoxShadow", "text"),
    ("headerBorder", "text"), ("contentFontSize", "length"), ("contentPadding", "length"),
    ("contentLineHeight", "number"), ("contentBackground", "colour"),
    ("veryThinWidth", "length"), ("thinWidth", "length"), ("width", "length"),
    ("wideWidth", "length"), ("veryWideWidth", "length"), ("height", "length"),
    ("invertedBackground", "colour"), ("invertedCloseColor", "colour"),
    ("invertedHeaderColor", "colour"), ("invertedActionBackground", "colour"),
    ("invertedActionBorder", "text"), ("invertedActionColor", "colour"),
)
TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in TOKEN_NAMES)

PADDING = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft")


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        old = _flyout.TOKENS[name]
        _flyout.TOKENS[name] = value
        return f"flyout.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _setting(key: str, value):
    def apply() -> str:
        old, _flyout.SETTINGS[key] = _flyout.SETTINGS[key], value
        return f"flyout.SETTINGS[{key!r}]: {old} -> {value}"
    return apply


def _no_header_rule() -> str:
    """A cascade bug no token reveals: the rules under the header and above the actions vanish."""
    _flyout.BORDER = _flyout.colour("rgba(34, 36, 38, 0)")
    return "flyout.BORDER: the rule under the header and above the actions is transparent"


def _escape_ignored() -> str:
    from PySide6.QtCore import Qt
    original = _flyout.FlyoutContext.keyPressEvent

    def key_press(self, event):
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()
            return
        original(self, event)
    _flyout.FlyoutContext.keyPressEvent = key_press
    return "FlyoutContext: Escape no longer hides"


def _no_focus_trap() -> str:
    from PySide6.QtWidgets import QWidget
    _flyout.FlyoutContext.focusNextPrevChild = \
        lambda self, next_: QWidget.focusNextPrevChild(self, next_)
    return "FlyoutContext: Tab and Shift+Tab use the window's focus chain"


def _close_icon_ignored() -> str:
    _flyout.Flyout.mouseReleaseEvent = lambda self, event: event.accept()
    return "Flyout: a click on the close icon does nothing"


def _page_click_ignored() -> str:
    _pushable._Dimmer.mouseReleaseEvent = lambda self, event: event.accept()
    return "_Dimmer: a click on the page does nothing"


def _dimmer_jumps() -> str:
    _pushable.Context.dimmer_opacity = lambda self: 1.0 if self._dimmed else 0.0
    return "Context.dimmer_opacity: 1 while dimmed (no fade)"


MUTATIONS = (
    Mutation("token-header-colour", 1, _token("headerColor", "rgba(0, 0, 0, 0.86)"),
             "off-by-one header colour in the token table"),
    Mutation("padding", 2, _token("contentPadding", "22px"),
             "the content's declared padding and the flyout's blocks change"),
    Mutation("close-top", 2, _token("closeTop", "20px"), "the close icon sits 2.5 px too low"),
    Mutation("rule", 2, _no_header_rule,
             "a cascade bug no token reveals: the header and actions rules are not painted"),
    Mutation("duration", 3, _setting("duration", 400),
             "everything animates for 400 ms instead of 500 ms"),
    Mutation("easing", 3, _setting("easing", "linear"), "`linear` instead of `ease`"),
    Mutation("dimmer-jumps", 3, _dimmer_jumps,
             "the dimmer is at full opacity from the first frame instead of fading"),
    Mutation("escape", 4, _escape_ignored),
    Mutation("trap", 4, _no_focus_trap),
    Mutation("close-icon", 4, _close_icon_ignored),
    Mutation("page-click", 4, _page_click_ignored),
    Mutation("autofocus", 4, _setting("autofocus", False),
             "focus does not move to the first action once shown"),
)


# -- probe geometry (the harness's own, from flyout.css; never from the library) -----------------

_UNIT = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}
HEADER_H = 2 * 17.5 + 23.140625 + 1.0
CONTENT_NATURAL = 2 * 21.0 + 19.59375
ACTIONS_H = 1.0 + 2 * 14.0 + 36.0


def _ease(x: float) -> float:
    from fomantic_qt.transition import CubicBezier
    return CubicBezier(*EASE)(x)


def _scene(specimen_id: str) -> Scene:
    return next(s for s in SCENES if s.id == specimen_id)


def _size(s: Scene) -> tuple[float, float]:
    if s.direction in ("left", "right"):
        return 400.0, float(SCENE_H)
    return float(SCENE_W), HEADER_H + CONTENT_NATURAL + ACTIONS_H


def _panel_rect(s: Scene, q: float) -> QRectF:
    pw, ph = _size(s)
    x = SCENE_W - pw if s.direction == "right" else 0.0
    y = SCENE_H - ph if s.direction == "bottom" else 0.0
    ux, uy = _UNIT[s.direction]
    ext = pw if s.direction in ("left", "right") else ph
    f = ext * (1.0 - q)
    return QRectF(x + ux * f, y + uy * f, pw, ph)


def _blocked_local(s: Scene) -> list[QRectF]:
    """Parts of the flyout a probe must stay off, in the flyout's own coordinates: the text, the
    close icon, the buttons and the two rules."""
    pw, ph = _size(s)
    if s.direction in ("left", "right"):
        content_h = ph - HEADER_H - ACTIONS_H
    else:
        content_h = CONTENT_NATURAL
    actions_top = HEADER_H + content_h
    return [
        QRectF(10, 10, 140, 40),                                      # the title
        QRectF(pw - 62, 8, 50, 50),                                   # the close icon
        QRectF(0, HEADER_H - 5, pw, 10),                              # the header's rule
        QRectF(10, HEADER_H + 10, 230, 40),                           # the content text
        QRectF(0, actions_top - 5, pw, 10),                           # the actions' rule
        QRectF(pw - 230, actions_top, 230, ACTIONS_H),                # the buttons
    ]


def _near_edge(x: float, y: float, rect, margin: float) -> bool:
    inner = rect.adjusted(margin, margin, -margin, -margin)
    outer = rect.adjusted(-margin, -margin, margin, margin)
    return outer.contains(x, y) and not inner.contains(x, y)


def _probe_set(s: Scene) -> dict[str, tuple[int, int]]:
    """Flat colours only: kept points are clear, at every progress the tiers sample, of the page's
    edge, of the flyout's edge and shadow, of its text, rules, close icon and buttons and of the
    Open button; one point per combination of covering layers and flyout zone is probed."""
    qs = sorted({0.0, 1.0, *(_ease(f) for f in SAMPLE_FRACTIONS)})
    bx, by = BUTTON_AT
    blocked = _blocked_local(s)
    pw, ph = _size(s)
    groups: dict[tuple, tuple[int, int]] = {}
    for y in range(12, SCENE_H - 8, 8):
        for x in range(12, SCENE_W - 8, 8):
            ok, sig = True, []
            for q in qs:
                panel = _panel_rect(s, q)
                if _near_edge(x, y, panel, 40.0) or QRectF(bx - 8, by - 8, 106, 64).contains(x, y):
                    ok = False
                    break
                zone = None
                if panel.contains(x, y):
                    lx, ly = x - panel.x(), y - panel.y()
                    if any(b.adjusted(-6, -6, 6, 6).contains(lx, ly) for b in blocked):
                        ok = False
                        break
                    zone = (ly > HEADER_H, ly > ph - ACTIONS_H)
                sig.append(zone)
            if ok:
                groups.setdefault(tuple(sig), (x, y))
    return {f"p{i}": pt for i, pt in enumerate(groups.values())}


def _marker_context_point(s: Scene) -> tuple[float, float]:
    """A point of the context that stays visible and clear of the flyout once it is shown."""
    return {"left": (440.0, 100.0), "right": (40.0, 100.0),
            "top": (240.0, 225.0), "bottom": (240.0, 35.0)}[s.direction]


def _scene_html(s: Scene, found) -> str:
    inner = found.inner_html.replace('class="ui basic button"', 'class="ui basic deny button"') \
                            .replace('class="ui primary button"',
                                     'class="ui primary approve button"')
    mx, my = _marker_context_point(s)
    return (
        f'<{found.tag} id="{s.id}-flyout" class="{FLYOUT_CLASSES[s.direction]}">{inner}'
        f'</{found.tag}>'
        f'<div class="pusher">'
        f'<button class="ui button" id="{s.id}-open" data-part="open" '
        f'style="margin:{BUTTON_AT[1]}px {BUTTON_AT[0]}px">Open</button>'
        f'<div data-part="page" style="position:absolute;left:{mx - 10:g}px;top:{my - 10:g}px;'
        f'width:20px;height:20px"></div></div>')


class FlyoutComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(
            id=s.id, variant=s.direction, tag="div", classes="pushable",
            inner_html=_scene_html(s, found[s.direction]), text="",
            states=("hidden", "visible", "close-hover"),
            attrs={"style": f"width:{SCENE_W}px;height:{SCENE_H}px;background:#ffffff"})
            for s in SCENES]

    def browser_state(self, state):
        flyout = "$(el).find('> .ui.flyout')"
        if state == "hidden":
            return BrowserState()
        force = ((".ui.flyout > .close", ("hover",)),) if state == "close-hover" else ()
        # `sliding` is the show, left running for tier 3 to seek; the tier 2 states wait until the
        # module has finished: the transitions end, its `transitionend` handler autofocuses the
        # first action, and the focus colour fade it starts ends too.
        settle = "" if state == "sliding" else """
              for (let i = 0; i < 3; i++) {
                await frames();
                document.getAnimations().forEach(a => a.finish());
              }
              await frames();"""
        return BrowserState(
            force=force,
            enter_js=f"""const frames = () => new Promise(
                r => requestAnimationFrame(() => requestAnimationFrame(r)));
              return (async () => {{
                {flyout}.flyout('show');{settle}
              }})();""",
            # The module changes classes in requestAnimationFrame and waits for `transitionend`:
            # finish what a sampled frame left paused first, then hide and finish that.
            leave_js=f"""const frames = () => new Promise(
                r => requestAnimationFrame(() => requestAnimationFrame(r)));
              return (async () => {{
                document.getAnimations().forEach(a => a.finish());
                await frames();
                {flyout}.flyout('hide');
                await frames();
                document.getAnimations().forEach(a => a.finish());
                await frames();
              }})();""")

    # -- probes -----------------------------------------------------------------------
    def probe_points_for(self, specimen_id, img, style):
        return _probe_set(_scene(specimen_id))

    def probe_points(self, img, style):
        raise NotImplementedError("flyout probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        return _flyout.TOKENS

    # -- Qt adapter -------------------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(_scene(specimen.id), parent)

    def qt_set_state(self, widget, state):
        widget.asked = state
        if state in ("visible", "close-hover", "sliding"):
            widget.show_flyout()
        if state == "close-hover":
            widget.flyout.set_close_hover(True)

    def qt_state(self, widget):
        if getattr(widget, "asked", "") == "sliding" and widget.is_visible():
            return "sliding"          # the same widget state, named for tier 3's seeking
        return widget.state()

    def qt_measure(self, widget):
        return _flyout.measure(widget)

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        return _flyout.declared_transitions(widget)

    def qt_frame_parts(self, widget):
        m = _flyout.measure(widget)["parts"]
        return {"flyout": {"transform": m["flyout"]["style"]["transform"]},
                "pusher": {"transform": m["pusher"]["style"]["transform"]},
                "dimmer": {"opacity": m["dimmer"]["style"]["opacity"]}}

    def qt_activated(self, widget):
        return widget.activated

    def qt_phase(self, widget):
        return widget.phase()

    def qt_dimmed(self, widget):
        return widget.is_dimmed()

    def qt_focus_part(self, widget):
        from PySide6.QtWidgets import QApplication
        if QApplication.focusWidget() is widget.button:
            return "open"
        return widget.focus_part()

    def qt_act(self, widget, name):
        {"show": widget.show_flyout, "hide": widget.hide_flyout,
         "toggle": widget.toggle_flyout}[name]()

    def qt_part_at(self, widget, part):
        fl = widget.flyout
        if part == "open":
            b = widget.button
            return b, QPoint(b.width() // 2, b.height() // 2)
        if part == "page":
            x, y = _marker_context_point(widget.scene)
            return widget._dim, QPoint(round(x), round(y))
        if part == "close":
            r = fl.close_rect()
            return fl, QPoint(round(r.center().x()), round(r.center().y()))
        if part == "header":       # the blank right of the title, below the close icon's box
            lay = fl.layout_now()
            return fl, QPoint(_pushable.OUTSET + round(lay.width / 2),
                              _pushable.OUTSET + round(lay.header_h) - 6)
        if part in ("cancel", "ok"):
            b = next(b for b in fl.buttons if b.objectName() == part)
            return b, QPoint(b.width() // 2, b.height() // 2)
        return super().qt_part_at(widget, part)


class _Scene(FlyoutContext):
    """The Qt scene: the context with an Open button in its page."""

    activated = Signal()   # nothing in a flyout scene counts as an activation here

    def __init__(self, scene: Scene, parent):
        super().__init__(parent, scene.direction, TITLE, TEXT, BUTTONS, True)
        self.scene = scene
        self.setFixedSize(SCENE_W, SCENE_H)
        self.button = Button("Open", "default", self.pusher)
        self.button.resize(self.button.sizeHint())
        self.button.move(*BUTTON_AT)
        self.button.clicked.connect(self.toggle_flyout)   # flyout('attach events', ...)
        self.relayout()


COMPONENT = FlyoutComponent(
    name="flyout",
    fomantic_type="module",
    fomantic_name="flyout",
    markup=MARKUP,
    wanted=dict(FLYOUT_CLASSES),
    css=("reset", "site", "button", "header", "icon", "flyout"),
    scripts=("flyout",),
    init_js="\n".join(
        f"$('#{s.id}-flyout').flyout({{context: '#{s.id}'}})"
        f".flyout('attach events', '#{s.id}-open');" for s in SCENES),
    viewport=(SCENE_W + 2 * PAD, 2 * PAD + CELL * len(SCENES)),
    cell_px=CELL,
    page_pad_px=PAD,
    font_px=14.0,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("flyout", ".ui.flyout", declared=("transform",)),
        Part("header", ".ui.flyout > .header",
             declared=(*PADDING, "fontSize", "fontWeight", "lineHeight", "borderBottomWidth",
                       "borderBottomColor")),
        Part("content", ".ui.flyout > .content", declared=(*PADDING, "fontSize", "lineHeight")),
        Part("actions", ".ui.flyout > .actions", declared=(*PADDING, "textAlign")),
        Part("close", ".ui.flyout > .close", kind="icon", declared=("opacity",)),
        Part("cancel", "[data-part='cancel']"),
        Part("ok", "[data-part='ok']"),
        Part("pusher", ".pusher", declared=("transform",)),
        Part("dimmer", ".pusher", pseudo="::after", declared=("opacity",),
             measured=("width", "height")),
    ),
    scenario_parts={"open": "[data-part='open']", "page": "[data-part='page']",
                    "close": ".ui.flyout > .close", "header": ".ui.flyout > .header",
                    "cancel": "[data-part='cancel']", "ok": "[data-part='ok']"},
    actions={"show": "$(el).find('> .ui.flyout').flyout('show');",
             "hide": "$(el).find('> .ui.flyout').flyout('hide');",
             "toggle": "$(el).find('> .ui.flyout').flyout('toggle');"},
    transitions=tuple(TransitionSample(s.id, "sliding") for s in SCENES),
    timing_specimen="fl-left",
    timing_parts=("pusher", "dimmer"),
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const s = el.querySelector(':scope > .ui.flyout');
          const v = s.classList.contains('visible'), a = s.classList.contains('animating');
          return a ? (v ? 'in' : 'out') : (v ? 'shown' : 'hidden'); })()"""),
        Observable("dimmed", qt="qt_dimmed",
                   js="el.querySelector(':scope > .pusher').classList.contains('dimmed')"),
        Observable("focus", qt="qt_focus_part", js="""(() => {
          const a = document.activeElement, f = el.querySelector(':scope > .ui.flyout');
          if (!a || !el.contains(a)) return null;
          if (a.dataset.part) return a.dataset.part;
          return f.contains(a) ? 'flyout' : null; })()"""),
    ),
    mutations=MUTATIONS,
)

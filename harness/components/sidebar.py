# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.sidebar` (Fomantic's sidebar module).

Every specimen is a *scene*: a `.pushable` context (480 x 180, the module's ``context:``
setting, white so that the pusher inherits an opaque background as Fomantic's pages do) holding
a `.ui.sidebar` (its own background: a sidebar has none) and a `.pusher` with a Toggle button
(``sidebar('attach events', ..., 'toggle')``). Ten scenes cover the module's directions and its
transitions: left with `overlay`, `push`, `uncover`, `slide along`, `slide out` and
`scale down`; right with `push` and the default `uncover`; top with the default `overlay`
and bottom with `push`. The scene is the specimen root; the sidebar, the pusher and the
pusher's `::after` dimmer are parts. States: ``hidden`` and ``visible`` (the module's
`show` finished: `visible` and `dimmed`, `animating` gone).

Markup is this module's own (the markup policy in harness.component).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, Signal

from fomantic_qt import _pushable
from fomantic_qt import sidebar as _sidebar
from fomantic_qt.button import Button
from fomantic_qt.sidebar import Pushable
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

SCENE_W, SCENE_H = 480, 180
CELL = 200
PAD = 16
BAR = 60                       # height of a top / bottom sidebar's content
SIDEBAR_BG = "#f9fafb"
BUTTON_AT = (16, 16)
MARKER = 12                    # the bare-context marker's size

# Ease, the sidebar.css transition's timing function, for the probe geometry. The probes are
# the harness's own, never the library's (a mutated easing must not move them).
EASE = (0.25, 0.1, 0.25, 1.0)
SAMPLE_FRACTIONS = (0.0, 0.25, 0.5, 0.75, 1.0)


@dataclass(frozen=True)
class Scene:
    id: str
    direction: str
    transition: str     # the module's `transition` setting ('auto' resolves to the default)


SCENES = (
    Scene("sb-left-overlay", "left", "overlay"),
    Scene("sb-left-push", "left", "push"),
    Scene("sb-left-uncover", "left", "uncover"),
    Scene("sb-left-slide-along", "left", "slide along"),
    Scene("sb-left-slide-out", "left", "slide out"),
    Scene("sb-left-scale-down", "left", "scale down"),
    Scene("sb-right-push", "right", "push"),
    Scene("sb-right-uncover", "right", "uncover"),
    Scene("sb-top-overlay", "top", "overlay"),
    Scene("sb-bottom-push", "bottom", "push"),
)

SIDEBAR_CLASSES = {d: f"ui {d} sidebar" for d in _pushable.DIRECTIONS}
MARKUP = "\n".join(f'<div class="{c}"></div>' for c in SIDEBAR_CLASSES.values())

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("perspective", "length"),
    TokenSpec("duration", "duration"),
    TokenSpec("easing", "easing"),
    TokenSpec("dimmerColor", "colour"),
    TokenSpec("dimmerTransition", "text"),
    TokenSpec("blurredBackgroundColor", "colour"),
    TokenSpec("blurredEndFilter", "text"),
    TokenSpec("canvasBackground", "colour"),
    TokenSpec("boxShadow", "shadow"),
    TokenSpec("horizontalBoxShadow", "shadow"),
    TokenSpec("verticalBoxShadow", "shadow"),
    TokenSpec("bottomLayer", "number"),
    TokenSpec("middleLayer", "number"),
    TokenSpec("fixedLayer", "number"),
    TokenSpec("topLayer", "number"),
    TokenSpec("dimmerLayer", "number"),
    TokenSpec("veryThinWidth", "length"),
    TokenSpec("thinWidth", "length"),
    TokenSpec("width", "length"),
    TokenSpec("wideWidth", "length"),
    TokenSpec("veryWideWidth", "length"),
    TokenSpec("height", "length"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        old = _sidebar.TOKENS[name]
        _sidebar.TOKENS[name] = value
        return f"sidebar.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _setting(key: str, value):
    def apply() -> str:
        old, _sidebar.SETTINGS[key] = _sidebar.SETTINGS[key], value
        return f"sidebar.SETTINGS[{key!r}]: {old} -> {value}"
    return apply


def _always_above() -> str:
    """A layering bug no token reveals: every sidebar is above the page (z-index 102)."""
    _pushable.panel_above_page = lambda transition: True
    return "panel_above_page: always true (uncover / slide along / slide out sit over the page)"


def _push_does_not_push() -> str:
    """The `push` transition leaves the page where it is (an `overlay`)."""
    original = _pushable.pusher_end

    def pusher_end(direction, transition, extent):
        return original(direction, "overlay" if transition == "push" else transition, extent)
    _pushable.pusher_end = pusher_end
    return "pusher_end: `push` moves nothing"


def _scale_origin() -> str:
    """The page scales about its middle instead of `75% 50%`."""
    _pushable._ORIGIN["left"] = (0.5, 0.5)
    return "_ORIGIN['left']: (0.75, 0.5) -> (0.5, 0.5)"


def _closable_off() -> str:
    _sidebar.SETTINGS["closable"] = False
    return "sidebar.SETTINGS['closable']: true -> false"


def _escape_closes() -> str:
    """A keyboard shortcut the sidebar module does not have."""
    from PySide6.QtCore import Qt
    original = _pushable.Context.keyPressEvent

    def key_press(self, event):
        if event.key() == Qt.Key.Key_Escape and self.is_visible():
            self.hide_panel()
            event.accept()
            return
        original(self, event)
    _pushable.Context.keyPressEvent = key_press
    return "Context: Escape hides the sidebar"


def _page_click_ignored() -> str:
    """A click on the dimmed page no longer reaches the clickaway handler."""
    _pushable._Dimmer.mouseReleaseEvent = lambda self, event: event.accept()
    return "_Dimmer: a click on the page does nothing"


MUTATIONS = (
    Mutation("token-dimmer", 1, _token("dimmerColor", "rgba(0, 0, 0, 0.41)"),
             "off-by-one dimmer alpha in the token table"),
    Mutation("width", 2, _token("width", "250px"),
             "a left / right sidebar is 10 px narrower than sidebar.variables says"),
    Mutation("layering", 3, _always_above,
             "a layering bug no token reveals, visible only while the page slides: the "
             "uncovering sidebars paint over it"),
    Mutation("push", 2, _push_does_not_push, "the page does not move for `push`"),
    Mutation("duration", 3, _setting("duration", 400),
             "everything animates for 400 ms instead of 500 ms"),
    Mutation("easing", 3, _setting("easing", "linear"), "`linear` instead of `ease`"),
    Mutation("origin", 2, _scale_origin,
             "`scale down` shrinks the page about its middle, not about `75% 50%`"),
    Mutation("closable", 4, _closable_off, "a click on the page no longer hides the sidebar"),
    Mutation("page-click", 4, _page_click_ignored,
             "the dimmer swallows the click that should hide the sidebar"),
    Mutation("escape", 4, _escape_closes, "Escape hides the sidebar (the module has no keyboard)"),
)


# -- probe geometry --------------------------------------------------------------------------

def _ease(x: float) -> float:
    from fomantic_qt.transition import CubicBezier
    return CubicBezier(*EASE)(x)


def _scene(specimen_id: str) -> Scene:
    return next(s for s in SCENES if s.id == specimen_id)


# sidebar.css, as the harness's own tables: the probes must not follow a mutated library.
_UNIT = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}
_HIDDEN_FRACTION = {"overlay": 1.0, "push": 1.0, "scale down": 1.0, "uncover": 0.0,
                    "slide along": 0.5, "slide out": -0.5}
_ABOVE_PAGE = ("overlay", "push", "scale down")
_ORIGINS = {"left": (0.75, 0.5), "right": (0.25, 0.5), "top": (0.5, 0.75), "bottom": (0.5, 0.25)}


def _sizes(s: Scene) -> tuple[float, float]:
    """The sidebar's border box size, from the CSS."""
    return (260.0, float(SCENE_H)) if s.direction in ("left", "right") else (float(SCENE_W),
                                                                             float(BAR))


def _extent(s: Scene) -> float:
    pw, ph = _sizes(s)
    return pw if s.direction in ("left", "right") else ph


def _panel_rect(s: Scene, q: float):
    from PySide6.QtCore import QRectF
    pw, ph = _sizes(s)
    x = SCENE_W - pw if s.direction == "right" else 0.0
    y = SCENE_H - ph if s.direction == "bottom" else 0.0
    ux, uy = _UNIT[s.direction]
    f = _HIDDEN_FRACTION[s.transition] * _extent(s) * (1.0 - q)
    return QRectF(x + ux * f, y + uy * f, pw, ph)


def _page_transform(s: Scene) -> tuple[str, float, float]:
    if s.transition == "overlay":
        return "none", 0.0, 0.0
    if s.transition == "scale down":
        return "scale", 0.75, 0.0
    ux, uy = _UNIT[s.direction]
    return "translate", -ux * _extent(s), -uy * _extent(s)


def _page_rect(s: Scene, q: float):
    from PySide6.QtCore import QRectF
    kind, a, b = _page_transform(s)
    if kind == "translate":
        return QRectF(a * q, b * q, SCENE_W, SCENE_H)
    if kind == "scale":
        k = 1.0 + (a - 1.0) * q
        ox, oy = _ORIGINS[s.direction]
        ox, oy = ox * SCENE_W, oy * SCENE_H
        return QRectF(ox - ox * k, oy - oy * k, SCENE_W * k, SCENE_H * k)
    return QRectF(0, 0, SCENE_W, SCENE_H)


def _near_edge(x: float, y: float, rect, margin: float) -> bool:
    inner = rect.adjusted(margin, margin, -margin, -margin)
    outer = rect.adjusted(-margin, -margin, margin, margin)
    return outer.contains(x, y) and not inner.contains(x, y)


def _probe_set(s: Scene) -> dict[str, tuple[int, int]]:
    """Flat colours only. A point is kept when, at every progress the tiers sample (0, 1 and the
    eased value at each quarter of the transition), it is clear of the page's edge, of the
    sidebar's edge and shadow, of the button and of the scene's edge; the kept points are
    grouped by which layers cover them at each progress, and one point per group is probed."""
    from PySide6.QtCore import QRectF
    qs = sorted({0.0, 1.0, *(_ease(f) for f in SAMPLE_FRACTIONS)})
    bx, by = BUTTON_AT
    groups: dict[tuple, tuple[int, int]] = {}
    for y in range(12, SCENE_H - 8, 8):
        for x in range(12, SCENE_W - 8, 8):
            ok, sig = True, []
            for q in qs:
                panel, page = _panel_rect(s, q), _page_rect(s, q)
                shadow = 40.0 if s.transition in _ABOVE_PAGE else 8.0
                button = QRectF(page.x() + bx * page.width() / SCENE_W,
                                page.y() + by * page.height() / SCENE_H, 90, 48)
                if (_near_edge(x, y, panel, shadow) or _near_edge(x, y, page, 8.0)
                        or button.adjusted(-8, -8, 8, 8).contains(x, y)):
                    ok = False
                    break
                sig.append((panel.contains(x, y), page.contains(x, y)))
            if ok:
                groups.setdefault(tuple(sig), (x, y))
    return {f"p{i}": pt for i, pt in enumerate(groups.values())}


def _marker_context_point(s: Scene) -> tuple[float, float]:
    """A point of the context, visible and not under the sidebar once the sidebar is shown:
    where the scenario clicks the pusher."""
    return {"left": (370.0, 100.0), "right": (110.0, 100.0),
            "top": (240.0, 130.0), "bottom": (240.0, 60.0)}[s.direction]


def _page_point(s: Scene) -> tuple[float, float]:
    """``_marker_context_point`` in the pusher's own coordinates (the pusher is moved or
    scaled while the sidebar is shown)."""
    tx, ty = _marker_context_point(s)
    kind, a, b = _page_transform(s)
    if kind == "translate":
        return tx - a, ty - b
    if kind == "scale":
        ox, oy = _ORIGINS[s.direction]
        ox, oy = ox * SCENE_W, oy * SCENE_H
        return ox + (tx - ox) / a, oy + (ty - oy) / a
    return tx, ty


def _scene_html(s: Scene, found) -> str:
    bar = f'<div style="height:{BAR}px"></div>' if s.direction in ("top", "bottom") else ""
    px_, py_ = _page_point(s)
    return (
        f'<{found.tag} id="{s.id}-sidebar" class="{SIDEBAR_CLASSES[s.direction]}" '
        f'style="background:{SIDEBAR_BG}">{bar}</{found.tag}>'
        f'<div class="pusher">'
        f'<button class="ui button" id="{s.id}-open" data-part="open" '
        f'style="margin:{BUTTON_AT[1]}px {BUTTON_AT[0]}px">Toggle</button>'
        f'<div data-part="page" style="position:absolute;left:{px_ - 10:g}px;top:{py_ - 10:g}px;'
        f'width:20px;height:20px"></div></div>'
        f'<div data-part="bare" style="position:absolute;right:0;bottom:0;width:{MARKER}px;'
        f'height:{MARKER}px;pointer-events:none"></div>')


class SidebarComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(
            id=s.id, variant=f"{s.direction} {s.transition}", tag="div", classes="pushable",
            inner_html=_scene_html(s, found[s.direction]), text="", states=("hidden", "visible"),
            attrs={"style": f"width:{SCENE_W}px;height:{SCENE_H}px;background:#ffffff"})
            for s in SCENES]

    def browser_state(self, state):
        if state != "visible":
            return BrowserState()
        sidebar = "$(el).find('> .ui.sidebar')"
        return BrowserState(
            enter_js=f"{sidebar}.sidebar('show');",
            # The module changes classes in requestAnimationFrame and waits for `transitionend`.
            # Finish what a sampled frame left paused first (hiding a page paused at its start
            # makes no transition, so the module would never see the end it waits for), then
            # hide and finish that, waiting two frames after each step.
            leave_js=f"""const frames = () => new Promise(
                r => requestAnimationFrame(() => requestAnimationFrame(r)));
              return (async () => {{
                document.getAnimations().forEach(a => a.finish());
                await frames();
                {sidebar}.sidebar('hide');
                await frames();
                document.getAnimations().forEach(a => a.finish());
                await frames();
              }})();""")

    # -- probes -----------------------------------------------------------------------
    def probe_points_for(self, specimen_id, img, style):
        return _probe_set(_scene(specimen_id))

    def probe_points(self, img, style):
        raise NotImplementedError("sidebar probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        return _sidebar.TOKENS

    # -- Qt adapter -------------------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(_scene(specimen.id), parent)

    def qt_set_state(self, widget, state):
        if state == "visible":
            widget.show_sidebar()

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _sidebar.measure(widget)

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        return _sidebar.declared_transitions(widget)

    def qt_frame_parts(self, widget):
        m = _sidebar.measure(widget)["parts"]
        return {"sidebar": {"transform": m["sidebar"]["style"]["transform"]},
                "pusher": {"transform": m["pusher"]["style"]["transform"]},
                "dimmer": {"opacity": m["dimmer"]["style"]["opacity"]}}

    def qt_activated(self, widget):
        return widget.activated

    def qt_phase(self, widget):
        return widget.phase()

    def qt_dimmed(self, widget):
        return widget.is_dimmed()

    def qt_act(self, widget, name):
        {"show": widget.show_sidebar, "hide": widget.hide_sidebar,
         "toggle": widget.toggle_sidebar}[name]()

    def qt_part_at(self, widget, part):
        s = widget.scene
        if part == "open":
            b = widget.button
            return b, QPoint(b.width() // 2, b.height() // 2)
        if part == "sidebar":
            r = widget.panel_box()
            return widget.panel, QPoint(round(_pushable.OUTSET + r.width() / 2),
                                        round(_pushable.OUTSET + r.height() / 2))
        if part == "page":
            tx, ty = _marker_context_point(s)
            if widget.scaled():       # the page is a snapshot: the context takes the click
                return widget, QPoint(round(tx), round(ty))
            return widget._dim, QPoint(*_local(widget, s))
        if part == "bare":
            return widget, QPoint(SCENE_W - MARKER // 2, SCENE_H - MARKER // 2)
        return super().qt_part_at(widget, part)


def _local(widget, s: Scene) -> tuple[int, int]:
    x, y = _page_point(s)
    return round(x), round(y)


class _Scene(Pushable):
    """The Qt scene: the context with a Toggle button in its page."""

    activated = Signal()   # nothing in a sidebar scene counts as an activation here

    def __init__(self, scene: Scene, parent):
        extent = BAR if scene.direction in ("top", "bottom") else 0
        super().__init__(parent, scene.direction, scene.transition, background="#ffffff",
                         sidebar_background=SIDEBAR_BG, extent=extent)
        self.scene = scene
        self.setFixedSize(SCENE_W, SCENE_H)
        self.button = Button("Toggle", "default", self.pusher)
        self.button.resize(self.button.sizeHint())
        self.button.move(*BUTTON_AT)
        self.button.clicked.connect(self.toggle_sidebar)   # sidebar('attach events', ..., 'toggle')
        self.relayout()


COMPONENT = SidebarComponent(
    name="sidebar",
    fomantic_type="module",
    fomantic_name="sidebar",
    markup=MARKUP,
    wanted=dict(SIDEBAR_CLASSES),
    css=("reset", "site", "button", "sidebar"),
    scripts=("sidebar",),
    init_js="\n".join(
        f"$('#{s.id}-sidebar').sidebar({{context: '#{s.id}', transition: '{s.transition}'}})"
        f".sidebar('attach events', '#{s.id}-open', 'toggle');" for s in SCENES),
    viewport=(SCENE_W + 2 * PAD, 2 * PAD + CELL * len(SCENES)),
    cell_px=CELL,
    page_pad_px=PAD,
    font_px=14.0,
    token_specs=TOKEN_SPECS,
    parts=(
        Part("sidebar", ".ui.sidebar", declared=("transform",)),
        Part("pusher", ".pusher", declared=("transform",)),
        Part("dimmer", ".pusher", pseudo="::after", declared=("opacity",),
             measured=("width", "height")),
    ),
    actions={"show": "$(el).find('> .ui.sidebar').sidebar('show');",
             "hide": "$(el).find('> .ui.sidebar').sidebar('hide');",
             "toggle": "$(el).find('> .ui.sidebar').sidebar('toggle');"},
    scenario_parts={"open": "[data-part='open']", "sidebar": ".ui.sidebar",
                    "page": "[data-part='page']", "bare": "[data-part='bare']"},
    transitions=tuple(TransitionSample(s.id, "visible") for s in SCENES),
    timing_specimen="sb-left-push",
    timing_parts=("sidebar", "pusher", "dimmer"),
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const s = el.querySelector(':scope > .ui.sidebar');
          const v = s.classList.contains('visible'), a = s.classList.contains('animating');
          return a ? (v ? 'in' : 'out') : (v ? 'shown' : 'hidden'); })()"""),
        Observable("dimmed", qt="qt_dimmed",
                   js="el.querySelector(':scope > .pusher').classList.contains('dimmed')"),
    ),
    mutations=MUTATIONS,
)

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the transition module (transition.css + transition.js).

The module has no markup of its own: it animates whatever element it is called on. The
gallery's specimens are therefore *stages*: a classless host `div` (200 x 100, `position:
relative`) holding one flat 120 x 60 box at (40, 20) that carries the module's classes
(`transition visible`). The host never moves, so the screenshot of the host is the same
absolute area on every frame and on both sides, whatever the box does inside it.
``tr-visible`` and ``tr-stack`` are the static specimens: a visible box, and three boxes in
flow whose middle one is `hidden transition` (`display: none`: it takes no room). Every
other ``tr-<preset>`` is a stage whose box runs that preset (the module's call
`$(box).transition('<animation>')`).

Own markup (harness.component's markup policy): only the class names `transition`,
`visible` and `hidden`, which transition.css names; the animation classes (`fade`, `in`,
`animating` ...) are added at run time by the module itself.

Tier 2: the two static specimens (the declared opacity / transform / origin of the box, its
colour and rect, and pixels). Tier 3: `fade`, `scale`, `fade up` / `down`, `fly left` /
`right`, `slide down` / `up` and `drop`, each `in` and `out`, at five times of their own
duration, and a few more presets at three (every animation is seeked to the same absolute
time on both sides). Each frame compares the box's interpolated opacity and transform
(+-0.01) and a grid of flat pixels of the reference (the pixels of the host that are flat in
the browser's frame; a pixel near the box's moving edge is anti-aliased differently by the
two rasterisers). A fade out ends in `display: none`, so its last frame is left out.

Tier 4: `act` calls the module (`transition('fade')`, `'show'`, `'stop all'` ...) and the
observables are the box's classes, its `animation-name`, and whether it is animating in or
out, visible or hidden; the `wait` steps put the 300 / 400 / 600 ms durations against the
real clock.
"""

from __future__ import annotations

from dataclasses import dataclass

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

BLUE, RED, GREEN = "#2185d0", "#db2828", "#21ba45"
WRAP_W, WRAP_H = 200, 100
BOX_X, BOX_Y, BOX_W, BOX_H = 40, 20, 120, 60
OUTSET = 8
PAD = 16
CELL = 130
VIEWPORT_W = WRAP_W + 2 * PAD

# the presets, as the module's `animation` strings (a direction is added per state)
PRESET_SPECIMENS = {
    "tr-fade": "fade", "tr-fade-up": "fade up", "tr-fade-down": "fade down",
    "tr-fade-left": "fade left", "tr-fade-right": "fade right", "tr-scale": "scale",
    "tr-zoom": "zoom", "tr-drop": "drop", "tr-slide-down": "slide down",
    "tr-slide-up": "slide up", "tr-slide-left": "slide left", "tr-slide-right": "slide right",
    "tr-fly": "fly", "tr-fly-up": "fly up", "tr-fly-down": "fly down",
    "tr-fly-left": "fly left", "tr-fly-right": "fly right",
}
STATIC = ("tr-visible", "tr-stack")
# `glow` is static: no direction. Its box paints nothing over a host that has the colour of the first
# keyframe, because the library begins and ends with the ground that is there.
GLOW = "tr-glow"
GLOW_GROUND = "#fcfcfd"
ORDER = (*STATIC, *PRESET_SPECIMENS, GLOW)
VIEWPORT = (VIEWPORT_W, 2 * PAD + CELL * len(ORDER))


@dataclass(frozen=True)
class BoxSpec:
    classes: str
    colour: str


def _boxes(spec_id: str) -> tuple[BoxSpec, ...]:
    if spec_id == "tr-stack":
        return (BoxSpec("transition visible", BLUE), BoxSpec("hidden transition", RED),
                BoxSpec("transition visible", GREEN))
    return (BoxSpec("transition visible", "transparent" if spec_id == GLOW else BLUE),)


def _box_html(spec_id: str, b: BoxSpec) -> str:
    # The module rewrites `style` (it drops a `display` declaration and appends its own),
    # so every declaration here ends in a semicolon.
    pos = "" if spec_id == "tr-stack" else (
        f"position: absolute; left: {BOX_X}px; top: {BOX_Y}px; ")
    return (f'<div class="{b.classes}" style="{pos}width: {BOX_W}px; height: {BOX_H}px; '
            f'background: {b.colour};"></div>')


def _inner(spec_id: str) -> str:
    return "".join(_box_html(spec_id, b) for b in _boxes(spec_id))


def _host_style(spec_id: str) -> str:
    h = "" if spec_id == "tr-stack" else f" height: {WRAP_H}px;"
    ground = f" background: {GLOW_GROUND};" if spec_id == GLOW else ""
    return f"position: relative; width: {WRAP_W}px;{h}{ground}"


MARKUP = "\n".join(_inner(i) for i in STATIC)

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("defaultDuration", "duration"), TokenSpec("defaultEasing", "easing"),
    TokenSpec("transitionDefaultDuration", "duration"),
    TokenSpec("transitionDefaultEasing", "easing"),
)

# -- tier 3: what is sampled -------------------------------------------------------------
_IN, _OUT = None, (0.0, 0.25, 0.5, 0.75)   # a fade out ends in `display: none`
_MID = (0.25, 0.5, 0.75)
FULL = ("tr-fade", "tr-scale", "tr-fade-up", "tr-fade-down", "tr-fly-left", "tr-fly-right",
        "tr-slide-down", "tr-slide-up", "tr-drop")
MID = (("tr-fade-left", "in"), ("tr-fade-right", "out"), ("tr-slide-left", "in"),
       ("tr-slide-right", "out"), ("tr-zoom", "in"), ("tr-fly-up", "in"),
       ("tr-fly-down", "out"))
TRANSITIONS = (
    *(TransitionSample(s, f"{PRESET_SPECIMENS[s]} {d}", _IN if d == "in" else _OUT)
      for s in FULL for d in ("in", "out")),
    *(TransitionSample(s, f"{PRESET_SPECIMENS[s]} {d}", _MID) for s, d in MID),
    TransitionSample(GLOW, "glow", (0.0, 0.15, 0.3, 0.6, 1.0)),
)

# -- tier 4: the module calls an app makes --------------------------------------------------
METHODS = {"show": "show", "hide": "hide", "toggle": "toggle", "stop": "stop",
           "stop-all": "stop all"}


def _animation_actions() -> dict[str, str]:
    """action name -> the module's animation string: `fade`, `fade-in`, `fly-left-out` ..."""
    out = {}
    for a in PRESET_SPECIMENS.values():
        out[a.replace(" ", "-")] = a
        for d in ("in", "out"):
            out[f"{a} {d}".replace(" ", "-")] = f"{a} {d}"
    return out


ANIMATIONS = _animation_actions()
ACTIONS = {
    **{n: f"$(el.firstElementChild).transition({a!r});" for n, a in ANIMATIONS.items()},
    **{n: f"$(el.firstElementChild).transition({m!r});" for n, m in METHODS.items()},
}

INIT_JS = "$.fn.transition.settings.useFailSafe = false;"

_ENTER = ("const b = el.firstElementChild; b.__fqtClass = b.className; "
          "b.__fqtStyle = b.getAttribute('style'); %s $(b).transition(%r);")
_LEAVE = ("const b = el.firstElementChild; $(b).transition('stop all'); "
          "if (b.__fqtClass !== undefined) { b.className = b.__fqtClass; "
          "b.setAttribute('style', b.__fqtStyle); }")

PART_BOX = Part("box", "div", declared=("opacity", "transform", "transformOrigin"))
PARTS = (PART_BOX, Part("stack-c", "div:nth-child(3)", declared=("transform",)))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import transition
        old = transition.TOKENS[name]
        transition.TOKENS[name] = value
        return f"transition.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _preset(name: str, **changes):
    def apply() -> str:
        from dataclasses import replace

        from fomantic_qt import transition
        old = transition.PRESETS[name]
        transition.PRESETS[name] = replace(old, **changes)
        return f"transition.PRESETS[{name!r}]: {changes}"
    return apply


def _hidden_is_shown() -> str:
    """A `hidden` element is laid out and painted (its `display: none` is lost)."""
    from fomantic_qt import transition
    original = transition.Transition.__init__

    def init(self, widget, classes=""):
        original(self, widget, classes)
        widget.show()
    transition.Transition.__init__ = init
    return "Transition.__init__: a `hidden` widget is shown"


def _box_inset() -> str:
    """The box paints 1 px short on every side (declared values unchanged)."""
    from PySide6.QtGui import QPainter

    from fomantic_qt import transition

    def paint(self, event):
        p = QPainter(self)
        p.fillRect(self.rect().adjusted(1, 1, -1, -1), self._colour)
        p.end()
    transition.TransitionBox.paintEvent = paint
    return "TransitionBox.paintEvent: painted 1 px inside its rect"


def _origin_at_corner() -> str:
    """The reported transform-origin is the box's corner, not its centre, at rest."""
    from fomantic_qt import transition
    original = transition.Transition.origin

    def origin(self):
        return original(self) if self._run else (0.0, 0.0)
    transition.Transition.origin = origin
    return "Transition.origin: (0, 0) at rest"


def _scale_start() -> str:
    from fomantic_qt import transition
    from fomantic_qt.transition import Keyframe, Variant, Xform
    old = transition.PRESETS["scale"]
    from dataclasses import replace
    inward = Variant("scaleIn", (Keyframe(0.0, 0.0, Xform(sx=0.7, sy=0.7)),
                                 old.inward.keyframes[1]))
    transition.PRESETS["scale"] = replace(old, inward=inward)
    return "transition.PRESETS['scale']: scale in starts at 0.7, not 0.8"


def _fly_distance() -> str:
    from dataclasses import replace

    from fomantic_qt import transition
    from fomantic_qt.transition import Keyframe, Variant, Xform
    old = transition.PRESETS["fly left"]
    first, *rest = old.inward.keyframes
    inward = Variant(old.inward.name, (Keyframe(0.0, 0.0, Xform(tx=1400.0)), *rest))
    transition.PRESETS["fly left"] = replace(old, inward=inward)
    return "transition.PRESETS['fly left']: flies in from 1400 px, not 1500 px"


def _fade_up_distance() -> str:
    from dataclasses import replace

    from fomantic_qt import transition
    from fomantic_qt.transition import Keyframe, Variant, Xform
    old = transition.PRESETS["fade up"]
    inward = Variant(old.inward.name, (Keyframe(0.0, 0.0, Xform(ty_pct=20.0)),
                                       old.inward.keyframes[1]))
    transition.PRESETS["fade up"] = replace(old, inward=inward)
    return "transition.PRESETS['fade up']: starts 20 % low, not 10 %"


def _transform_unpainted() -> str:
    """Declared values right, painting wrong: the box is faded but never scaled or moved."""
    from fomantic_qt import transition
    original = transition._Effect.set_state

    def set_state(self, opacity, matrix, origin):
        original(self, opacity, matrix, origin)
        self._a = self._d = 1.0
        self._e = self._f = 0.0
    transition._Effect.set_state = set_state
    return "_Effect.set_state: the painted transform is the identity (the reported one is not)"


def _opacity_unpainted() -> str:
    from fomantic_qt import transition
    original = transition._Effect.set_state

    def set_state(self, opacity, matrix, origin):
        original(self, 1.0, matrix, origin)
    transition._Effect.set_state = set_state
    return "_Effect.set_state: the painted opacity is always 1"


def _glow_faint() -> str:
    """`glow` lights the ground only half."""
    from fomantic_qt import transition
    original = transition.glow_tint

    def tint(light, ground):
        return original(light / 2.0, ground)
    transition.glow_tint = tint
    return "glow_tint: half the light"


def _queue_dropped() -> str:
    """A call made while an animation runs is lost instead of queued behind it."""
    from fomantic_qt import transition
    original = transition.Transition.animate

    def animate(self, animation="fade", duration=None, on_complete=None):
        if self.is_animating():
            return False
        return original(self, animation, duration, on_complete)
    transition.Transition.animate = animate
    return "Transition.animate: ignored while animating"


def _stop_all_keeps_queue() -> str:
    from fomantic_qt import transition
    transition.Transition.stop_all = transition.Transition.stop
    return "Transition.stop_all: the queue is kept"


def _hide_keeps_animation() -> str:
    """`hide` does not cancel the running animation."""
    from fomantic_qt import transition

    def hide(self):
        self._classes.discard("visible")
        self._classes |= {"transition", "hidden"}
        self._force_hidden()
    transition.Transition.hide = hide
    return "Transition.hide: a running animation is not reset"


def _direction_inverted() -> str:
    """With no direction given, a hidden element goes out and a visible one comes in."""
    from fomantic_qt import transition
    original = transition.Transition.animate

    def animate(self, animation="fade", duration=None, on_complete=None):
        if not any(w in ("in", "out") for w in animation.split()):
            animation += " in" if self.is_visible() and not self.is_hidden() else " out"
        return original(self, animation, duration, on_complete)
    transition.Transition.animate = animate
    return "Transition.animate: the implicit direction is inverted"


def _visible_class_lost() -> str:
    """`show` forgets the `visible` class (the element is shown all the same)."""
    from fomantic_qt import transition

    def show(self):
        self._force_visible()
        self._classes.discard("hidden")
        self._classes.add("transition")
    transition.Transition.show = show
    return "Transition.show: no `visible` class"


MUTATIONS = (
    Mutation("token-duration", 1, _token("transitionDefaultDuration", "250ms"),
             "the module's default duration in the token table"),
    Mutation("token-easing", 1, _token("transitionDefaultEasing", "ease-in"),
             "the module's default easing in the token table"),
    Mutation("hidden-shown", 2, _hidden_is_shown,
             "a hidden box takes room and paints (its display: none is lost)"),
    Mutation("box-inset", 2, _box_inset, "declared values right, painting wrong"),
    Mutation("origin-at-rest", 2, _origin_at_corner,
             "the declared transform-origin at rest is the corner"),
    Mutation("drop-duration", 3, _preset("drop", duration=300.0),
             "drop runs 300 ms instead of 400 ms"),
    Mutation("fade-easing", 3, _preset("fade", easing="linear"), "fade is linear"),
    Mutation("scale-start", 3, _scale_start, "scale in starts at 0.7, not 0.8"),
    Mutation("fly-distance", 3, _fly_distance, "fly left in starts 1400 px away, not 1500"),
    Mutation("fade-up-distance", 3, _fade_up_distance, "fade up in starts 20 % low, not 10 %"),
    Mutation("slide-up-origin", 3, _preset("slide up", origin=(0.5, 0.0)),
             "slide up scales about its top edge, not its bottom edge"),
    Mutation("transform-unpainted", 3, _transform_unpainted,
             "declared transform right, the pixels are never scaled or moved"),
    Mutation("opacity-unpainted", 3, _opacity_unpainted,
             "declared opacity right, the pixels are always opaque"),
    Mutation("glow-faint", 3, _glow_faint, "glow lights half as much as the CSS"),
    Mutation("fly-duration", 4, _preset("fly left", duration=400.0),
             "fly runs 400 ms instead of 600 ms (seen against the real clock)"),
    Mutation("queue", 4, _queue_dropped, "a call made while animating is lost, not queued"),
    Mutation("stop-all", 4, _stop_all_keeps_queue, "`stop all` leaves the queue running"),
    Mutation("hide-reset", 4, _hide_keeps_animation, "`hide` does not cancel the animation"),
    Mutation("direction", 4, _direction_inverted, "the implicit direction is inverted"),
    Mutation("visible-class", 4, _visible_class_lost, "`show` forgets the `visible` class"),
)


def _grid_points(img, margin: int = 6, step: int = 14) -> dict[str, tuple[int, int]]:
    """A grid over the host (inside the capture's outset) of the pixels that are flat in
    ``img`` (a 5 x 5 window within 2 levels), so that no probe sits on an anti-aliased edge."""
    o = OUTSET
    pts = {}
    for y in range(o + margin, o + WRAP_H - margin + 1, step):
        for x in range(o + margin, o + WRAP_W - margin + 1, step):
            window = img.crop((x - 2, y - 2, x + 3, y + 3))
            if all(hi - lo <= 2 for lo, hi in window.getextrema()):
                pts[f"flat-{x - o}-{y - o}"] = (x, y)
    return pts


class TransitionComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()   # validates every class of MARKUP against transition.css
        return [Specimen(id=i, variant=i[3:], tag="div", classes="", inner_html=_inner(i),
                         text="", states=("default",) if i in STATIC else (),
                         attrs={"style": _host_style(i)})
                for i in ORDER]

    def browser_state(self, state):
        if state == "default":
            return BrowserState()
        hide = "$(b).transition('hide');" if state.endswith(" in") else ""
        return BrowserState(enter_js=_ENTER % (hide, state), leave_js=_LEAVE)

    def probe_points_for(self, specimen_id, img, style):
        o = OUTSET
        if specimen_id == "tr-visible":
            pts = {}
            for name, (x, y) in {
                    "in-centre": (100, 50), "in-1": (50, 30), "in-2": (150, 70),
                    "in-top-left": (BOX_X, BOX_Y), "in-bottom-right": (159, 79),
                    "out-left": (BOX_X - 1, 50), "out-right": (160, 50),
                    "out-top": (100, BOX_Y - 1), "out-bottom": (100, 80),
                    "page-1": (4, 4), "page-2": (196, 96), "below": (100, 104)}.items():
                pts[name] = (o + x, o + y)
            return pts
        if specimen_id == "tr-stack":
            # A is 0-60, the hidden B takes no room, C is 60-120; below the host is white
            return {name: (o + x, o + y) for name, (x, y) in {
                "a-centre": (100, 30), "a-last": (60, 59), "c-first": (60, 60),
                "c-centre": (100, 90), "c-last": (60, 119), "below": (60, 123),
                "right": (170, 90), "left": (20, 30)}.items()}
        return _grid_points(img)

    def qt_tokens(self):
        from fomantic_qt.transition import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _stage(specimen.id, parent)

    def qt_set_state(self, widget, state):
        if state == "default":
            return
        t = widget.boxes[0].transition
        if state.endswith(" in"):
            t.hide()
        t.animate(state)

    def qt_state(self, widget):
        return widget.boxes[0].transition.animation() or "default"

    def qt_measure(self, widget):
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import colour, css_colour, fmt_px

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        def part(box):
            t = box.transition
            op, _ = t.values()
            ox, oy = t.origin()
            return {"rect": rect(t.mapped_rect()), "style": plain_part({
                "color": css_colour(colour("rgba(0, 0, 0, 0.87)")),
                "backgroundColor": css_colour(box._colour), "opacity": f"{op:g}",
                "transform": t.css_transform(),
                "transformOrigin": f"{fmt_px(ox)} {fmt_px(oy)}"})}

        root = Box(background=colour("rgba(0, 0, 0, 0)"), color=colour("rgba(0, 0, 0, 0.87)"),
                   font_px=14.0).css()
        parts = {"box": part(widget.boxes[0])}
        if len(widget.boxes) == 3:
            parts["stack-c"] = part(widget.boxes[2])
        return {"style": {**root, "transform": "none"}, "parts": parts,
                "box": {"x": 0.0, "y": 0.0, "width": float(widget.width()),
                        "height": float(widget.height())}}

    def qt_animations(self, widget):
        return [a for b in widget.boxes for a in b.transition.animations()]

    def qt_declared_transitions(self, widget):
        return []   # transition.css declares no CSS transition, only keyframe animations

    def qt_frame_parts(self, widget):
        t = widget.boxes[0].transition
        op, _ = t.values()
        return {"box": {"opacity": f"{op:.6f}", "transform": t.css_transform()}}

    def qt_activated(self, widget):
        return widget.clicked   # never emitted: no scenario clicks a stage

    def qt_act(self, widget, name):
        t = widget.boxes[0].transition
        if name in ANIMATIONS:
            t.animate(ANIMATIONS[name])
        else:
            getattr(t, METHODS[name].replace(" ", "_"))()

    def qt_classes(self, widget):
        return " ".join(widget.boxes[0].transition.classes())

    def qt_phase(self, widget):
        return widget.boxes[0].transition.phase()

    def qt_animation(self, widget):
        return widget.boxes[0].transition.animation_name()

    def qt_shown(self, widget):
        return widget.boxes[0].transition.is_visible()


def _stage(spec_id: str, parent):
    """The Qt mirror of a specimen's host `div` and its boxes."""
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from fomantic_qt.transition import TransitionBox

    class Stage(QWidget):
        clicked = Signal()

    w = Stage(parent)
    w.boxes = []
    if spec_id == "tr-stack":
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for b in _boxes(spec_id):
            box = TransitionBox(BOX_W, BOX_H, b.colour, b.classes, w)
            lay.addWidget(box, 0, Qt.AlignmentFlag.AlignLeft)
            w.boxes.append(box)
        lay.activate()
        w.setFixedSize(WRAP_W, lay.sizeHint().height())
    else:
        w.setFixedSize(WRAP_W, WRAP_H)
        if spec_id == GLOW:
            palette = w.palette()
            palette.setColor(palette.ColorRole.Window, QColor(GLOW_GROUND))
            w.setPalette(palette)
            w.setAutoFillBackground(True)
        for b in _boxes(spec_id):
            box = TransitionBox(BOX_W, BOX_H, b.colour, b.classes, w)
            box.move(BOX_X, BOX_Y)
            w.boxes.append(box)
    return w


COMPONENT = TransitionComponent(
    name="transition",
    fomantic_type="module",
    fomantic_name="transition",
    markup=MARKUP,
    css=("reset", "site", "transition"),
    scripts=("transition",),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=("transform",),
    transitions=TRANSITIONS,
    timing_specimen="tr-visible",
    actions=ACTIONS,
    observables=(
        Observable("classes", qt="qt_classes",
                   js="[...el.firstElementChild.classList].sort().join(' ')"),
        Observable("animation", qt="qt_animation",
                   js="getComputedStyle(el.firstElementChild).animationName"),
        Observable("phase", qt="qt_phase", js="""(() => {
          const b = el.firstElementChild;
          if (b.classList.contains('animating'))
            return 'animating-' + (b.classList.contains('in') ? 'in' : 'out');
          return getComputedStyle(b).display === 'none' ? 'hidden' : 'visible'; })()"""),
        Observable("shown", qt="qt_shown",
                   js="getComputedStyle(el.firstElementChild).display !== 'none'"),
    ),
    mutations=MUTATIONS,
)

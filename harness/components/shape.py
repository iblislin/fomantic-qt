# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.shape`.

Markup is this module's own (the pinned package ships no shape example page): a
`div.ui.cube.shape` or `div.ui.text.shape` holding `div.sides` with the `side`s, the first of
them `active`; a cube side wraps its text in `.content > div`. Reference behaviour comes from
Fomantic's own shape module (``scripts=("shape",)``), initialised on every specimen; its
``onBeforeChange`` / ``onChange`` calls are recorded in ``window.__fqtShape``.

The module animates with CSS transitions (the `.sides` transform and the leaving side's opacity,
0.6 s `ease-in-out`), which are Web Animations: tier 3 seeks them like any other. Its 3D
rendering is compared by what is on the screen: a frame's pixel probes are taken from the
reference image's flat areas (see ``frame_probe_points_for``), the leaving side's opacity is
compared as a part value, and the declared timing is compared on the shape.

Specimens: ``sh-cube`` (sides 1 2 3), ``sh-text`` (Hello Fantastic Go: three widths), ``sh-one``
(a single side) and ``sh-more`` (a second cube, so a fixture can hold two shapes).

States are ``default`` and, for tier 3 only, ``flip-<direction>`` (the flip just started).
"""

from __future__ import annotations

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

from fomantic_qt import shape as _shape

CUBE_TEXTS = ("1", "2", "3")
TEXT_TEXTS = ("Hello", "Fantastic", "Go")
PAD = 40
OUTSET = _shape.Shape.outset()
CELL = 290

# id -> (kind, texts, states)
SPECS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "sh-cube": ("cube", CUBE_TEXTS, ("default",)),
    "sh-text": ("text", TEXT_TEXTS, ("default",)),
    "sh-one": ("cube", ("only",), ()),
    "sh-more": ("cube", CUBE_TEXTS, ()),
}


def _inner(kind: str, texts: tuple[str, ...]) -> str:
    sides = []
    for i, t in enumerate(texts):
        cls = "active side" if i == 0 else "side"
        body = f'<div class="content"><div>{t}</div></div>' if kind == "cube" else t
        sides.append(f'<div class="{cls}">{body}</div>')
    return f'<div class="sides">{"".join(sides)}</div>'


MARKUP = (f'<div class="ui cube shape">{_inner("cube", CUBE_TEXTS)}</div>\n'
          f'<div class="ui text shape">{_inner("text", TEXT_TEXTS)}</div>')
WANTED = {"cube": "ui cube shape", "text": "ui text shape"}
VIEWPORT = (330 + 2 * PAD, 2 * PAD + CELL * len(SPECS))

PARTS = (
    Part("sides", ".sides"),
    Part("active", ".sides > .active.side", declared=("paddingTop", "paddingRight",
                                                      "paddingBottom", "paddingLeft")),
    Part("content", ".sides > .active.side > .content > div", declared=("fontSize",)),
    Part("hidden", ".sides > .side.hidden", declared=("opacity",)),
)

TOKEN_SPECS: tuple[TokenSpec, ...] = tuple(TokenSpec(n, k) for n, k in (
    ("emSize", "length"), ("defaultDuration", "duration"), ("defaultEasing", "easing"),
    ("display", "text"), ("perspective", "length"), ("duration", "duration"),
    ("easing", "easing"), ("hiddenSideOpacity", "number"), ("animatingZIndex", "number"),
    ("transition", "text"), ("sideTransition", "text"), ("backfaceVisibility", "text"),
    ("sideMargin", "length"), ("cubeSize", "length"), ("cubeBackground", "colour"),
    ("cubePadding", "length"), ("cubeTextColor", "colour"), ("cubeBoxShadow", "shadow"),
    ("cubeTextAlign", "text"), ("cubeFontSize", "length"), ("textColor", "colour"),
))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import shape
        old = shape.TOKENS[name]
        shape.TOKENS[name] = value
        return f"shape.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _shadow_unpainted() -> str:
    """Declared values right, painting wrong: the cube side's box-shadow is not painted."""
    from dataclasses import replace

    from fomantic_qt import shape
    original = shape.paint_box
    shape.paint_box = lambda p, rect, box, *a, **k: original(p, rect, replace(box, shadows=[]),
                                                             *a, **k)
    return "paint_box: the side's box-shadow is declared but not painted"


def _line_height() -> str:
    """A cascade bug no token reveals: the line box is not the 20 px the body's `line-height`
    gave every descendant (a text shape is one line tall)."""
    from fomantic_qt import shape
    shape.LINE_HEIGHT = 15.0
    return "LINE_HEIGHT: 20 -> 15"


def _transition_duration() -> str:
    from fomantic_qt import shape
    shape.TRANSITIONS["root"][0]["duration"] = "defaultDuration"
    return "TRANSITIONS['root'][0]['duration']: duration (0.6 s) -> defaultDuration (0.1 s)"


def _wrong_turn() -> str:
    """`flip right` turns the way `flip left` does."""
    from fomantic_qt import shape
    original = shape.flip_matrices

    def flip_matrices(direction, w, h, p):
        return original("left" if direction == "right" else direction, w, h, p)
    shape.flip_matrices = flip_matrices
    return "flip_matrices: `right` is `left`"


def _backfaces_drawn() -> str:
    """Faces seen from behind are drawn too (no `backface-visibility: hidden`)."""
    from fomantic_qt import shape
    original = shape.Shape.faces

    def faces(self, p=None, direction=None):
        out = original(self, p, direction)
        for f in out:
            f.visible = True
        return out
    shape.Shape.faces = faces
    return "Shape.faces: backface-visibility is not hidden"


def _fade_not_applied() -> str:
    from fomantic_qt import shape
    shape.TOKENS["hiddenSideOpacity"] = "0.8"
    return "TOKENS['hiddenSideOpacity']: 0.6 -> 0.8 (the table still says 0.6)"


def _flips_not_queued() -> str:
    """A flip asked during a flip is dropped instead of queued."""
    from fomantic_qt import shape
    original = shape.Shape.flip

    def flip(self, direction):
        if self._animating:
            return
        original(self, direction)
    shape.Shape.flip = flip
    return "Shape.flip: no queue"


def _changed_at_start() -> str:
    """The active side changes when the flip starts, not when it ends."""
    from fomantic_qt import shape
    original = shape.Shape.flip

    def flip(self, direction):
        before = self._animating
        original(self, direction)
        if not before and self._animating:
            self._active = self._next
    shape.Shape.flip = flip
    return "Shape.flip: the active side is set at the start of the turn"


MUTATIONS = (
    Mutation("token-cube-background", 1, _token("cubeBackground", "#e6e6e7"),
             "off-by-one cube background in the token table"),
    Mutation("line-height", 2, _line_height,
             "a cascade bug no token reveals: the text shape's line box is 15 px, not 20"),
    Mutation("shadow", 2, _shadow_unpainted,
             "declared values right, painting wrong: only the pixel probes catch it"),
    Mutation("transition-duration", 3, _transition_duration,
             "the declared transition is 0.1 s instead of 0.6 s"),
    Mutation("wrong-turn", 3, _wrong_turn,
             "`flip right` turns the way `flip left` does (frames only)"),
    Mutation("backfaces", 3, _backfaces_drawn,
             "faces seen from behind are drawn (frames of the half turns)"),
    Mutation("no-queue", 4, _flips_not_queued, "a flip asked during a flip waits for it"),
    Mutation("changed-early", 4, _changed_at_start,
             "the side becomes active when the turn ends"),
)

INIT_JS = """window.__fqtShape = {};
$('.ui.shape').each(function () {
  var id = this.id;
  window.__fqtShape[id] = {before: [], changed: []};
  var sides = function (el) { return $(el).closest('.ui.shape').find('.side'); };
  $(this).shape({
    onBeforeChange: function () { window.__fqtShape[id].before.push(sides(this).index(this)); },
    onChange: function () { window.__fqtShape[id].changed.push(sides(this).index(this)); },
  });
});"""

# Leaving a flip state: forget the running turn and put the page back as it loaded (the first side
# active, no inline styles, the module initialised again), so the next frame starts from there.
_RESET = """const $m = $(el);
$m.find('.sides').off('transitionend');
$m.shape('destroy');
$m.removeClass('animating').removeAttr('style');
$m.find('.sides').removeAttr('style');
$m.find('.side').removeAttr('style').removeClass('active animating hidden').first().addClass('active');
window.__fqtShape[el.id] = {before: [], changed: []};
var id = el.id;
$m.shape({
  onBeforeChange: function () { window.__fqtShape[id].before.push($m.find('.side').index(this)); },
  onChange: function () { window.__fqtShape[id].changed.push($m.find('.side').index(this)); },
});"""

# Chromium paints a ~15 px white band across the seam of two box-shadowed faces turning in 3D
# (measured at 45 degrees: the faces are adjacent in the geometry, getBoundingClientRect agrees,
# and the band goes with `box-shadow: none`, not with `opacity`, `backface-visibility`, the
# perspective or the digits). It is not what the CSS says, so a turn's frames are taken without
# the sides' shadow; the shadow is compared at rest by tier 2.
_NO_SHADOW = "el.querySelectorAll('.side').forEach(s => { s.style.boxShadow = 'none'; });"

ACTIONS = {
    **{f"flip-{d}": f"$(el).shape('flip {d}')" for d in _shape.DIRECTIONS},
    "next-3": "$(el).shape('set next side', '.side:nth-child(3)')",
    "next-2": "$(el).shape('set next side', '.side:nth-child(2)')",
}


class ShapeComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()
        return [Specimen(id=sid, variant=sid[3:], tag="div",
                         classes=f"ui {kind} shape", inner_html=_inner(kind, texts), text="",
                         states=states) for sid, (kind, texts, states) in SPECS.items()]

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        if state.startswith("flip-"):
            return BrowserState(enter_js=_NO_SHADOW + f"$(el).shape('flip {state[5:]}');",
                                leave_js=_RESET)
        raise KeyError(state)

    def probe_points_for(self, specimen_id, img, style):
        """Inside the side near its corners, left of the digit (cube), the page around it and the
        shadow just outside the left and bottom edges. A text shape is its glyphs only: the page
        around the text, which must stay clear."""
        w, h = img.size
        o = OUTSET
        bw, bh = w - 2 * o, h - 2 * o
        if SPECS[specimen_id][0] == "text":
            return {"left": (o - 6, o + bh // 2), "above": (o + bw // 2, o - 6),
                    "right": (o + bw + 6, o + bh // 2), "below": (o + bw // 2, o + bh + 6)}
        return {"tl": (o + 12, o + 12), "tr": (o + bw - 13, o + 12), "bl": (o + 12, o + bh - 13),
                "br": (o + bw - 13, o + bh - 13), "mid-left": (o + 30, o + bh // 2),
                "outside": (o // 2, o // 2), "shadow-left": (o - 1, o + bh // 2),
                "shadow-bottom": (o + bw // 2, o + bh)}

    def frame_probe_points_for(self, specimen_id, img, style):
        """Points where the REFERENCE image is flat (a 3 x 3 patch of one colour) on a coarse
        grid: inside a face or in the page around it, never on an edge, the digit or a shadow,
        whose anti-aliasing a re-rasterised 3D layer in the browser and a warped picture in Qt
        render differently. A face in the wrong place or of the wrong shape moves the flat
        areas, and the same points then read another colour in Qt."""
        w, h = img.size
        px = img.load()
        pts = {}
        step = 14
        for y in range(1, h - 1, step):
            for x in range(1, w - 1, step):
                c = px[x, y]
                if all(px[x + dx, y + dy] == c for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    pts[f"flat-{x}-{y}"] = (x, y)
        return pts

    def qt_tokens(self):
        from fomantic_qt.shape import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.shape import Shape
        kind, texts, _states = SPECS[specimen.id]
        w = Shape(texts, kind=kind, parent=parent)
        w._fqt_before, w._fqt_changed = [], []
        w.before_change.connect(w._fqt_before.append)
        w.changed.connect(w._fqt_changed.append)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        if state == "default":
            return
        widget.set_side_shadows(False)   # as the reference's frames are taken
        widget.flip(state[5:])

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt.shape import measure
        return measure(widget)

    def qt_animations(self, widget):
        return widget.tracks()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.shape import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        if not widget.is_animating():
            return {}
        return {"hidden": {"opacity": f"{1.0 - (1.0 - 0.6) * widget._p:.4f}"}}

    def qt_activated(self, widget):
        return widget.clicked

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        if part == "root":
            c = widget.box_rect().center()
            return widget, QPoint(round(c.x()), round(c.y()))
        return super().qt_part_at(widget, part)

    def qt_act(self, widget, name):
        if name.startswith("flip-"):
            widget.flip(name[5:])
        elif name.startswith("next-"):
            widget.set_next_side(int(name[5:]) - 1)
        else:
            super().qt_act(widget, name)

    def qt_active(self, widget):
        return widget.active_index()

    def qt_animating(self, widget):
        return widget.is_animating()

    def qt_changes(self, widget):
        return ",".join(str(i) for i in widget._fqt_changed)

    def qt_befores(self, widget):
        return ",".join(str(i) for i in widget._fqt_before)

    def qt_width(self, widget):
        return round(widget.shape_size()[0])


COMPONENT = ShapeComponent(
    name="shape",
    fomantic_type="module",
    fomantic_name="shape",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "shape"),
    scripts=("shape",),
    init_js=INIT_JS,
    viewport=VIEWPORT,
    cell_px=CELL,
    page_pad_px=PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    scenario_parts={"root": ""},
    actions=ACTIONS,
    transitions=(TransitionSample("sh-cube", "flip-up"),
                 TransitionSample("sh-cube", "flip-down"),
                 TransitionSample("sh-cube", "flip-left"),
                 TransitionSample("sh-cube", "flip-right"),
                 TransitionSample("sh-cube", "flip-over"),
                 TransitionSample("sh-cube", "flip-back"),
                 TransitionSample("sh-text", "flip-up"),
                 TransitionSample("sh-text", "flip-over")),
    timing_specimen="sh-cube",
    observables=(
        Observable("active", js="[...el.querySelectorAll('.side')].findIndex(s => "
                                "s.classList.contains('active'))", qt="qt_active"),
        Observable("animating", js="el.classList.contains('animating')", qt="qt_animating"),
        Observable("changes", js="window.__fqtShape[el.id].changed.join(',')", qt="qt_changes"),
        Observable("befores", js="window.__fqtShape[el.id].before.join(',')", qt="qt_befores"),
        Observable("width", js="Math.round(el.getBoundingClientRect().width)", qt="qt_width"),
    ),
    mutations=MUTATIONS,
)

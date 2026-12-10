# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.popup` used as a tooltip (Fomantic's popup module).

Every specimen is a *scene*: a positioned wrapper holding a target (a plain
grey block) and a `.ui.popup` initialised on it with the popup module
(``$(target).popup({popup: ..., position: ...})``). The scene is the specimen
root; the popup, its arrow (the popup's ``::before``) and the target are parts,
so tier 2 compares the popup's box, its placement relative to the target and
its arrow. The state ``visible`` is the popup shown: the browser enters it
with ``popup('show')``, Qt with ``Popup.show_popup()``.

Markup is this module's own (the markup policy in harness.component): the
popup elements, written from popup.css's class names; the wrapper and target
carry no class, only inline layout.

Tier 4 uses the real hover path of both: the popup module's 50 ms show and
70 ms hide delays (``wait`` steps), its position search near the window edge
and the scale transition's phases.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRect, QRectF, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt import popup as _popup
from fomantic_qt.popup import Popup
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)

SCENE_W, SCENE_H = 360, 180
# Targets: x, y, width, height inside the scene. The heights are chosen so that a
# popup centred on its target (left / right) has its top and bottom edges land
# where Chromium paints them whether or not the popup is composited: Chromium
# snaps a composited box's height by itself and a plain box's two edges one by
# one, which differ by a pixel when the fractions straddle (a medium popup
# is 45.3125 px tall: 31 px is a target height that avoids it, 30 px is not;
# a small one is 42.234375 px tall and wants the even height).
TARGET = (140, 84, 80, 31)
TARGET_EVEN = (140, 84, 80, 30)
TARGET_EDGE = (140, 10, 80, 31)  # so close to the window's top that `top` cannot fit
TARGET_LEFT = (10, 84, 80, 31)    # near the left edge: a wide popup fits to its right
NARROW_RIGHT = (200, 84, 8, 31)   # 8 px wide: a popup aligned to its right edge sits left of it
NARROW_LEFT = (40, 84, 8, 31)     # ... and to its left edge sits right of it
TARGET_BG = "#e0e1e2"
AWAY = (0, 0, 12, 12)           # an empty corner of the scene: the pointer leaves the target there
TEXT = "Save changes"
HEADER = "Heads up"
# 45 characters, one 14 px em each: a 220 px line holds 15. The 16th character of the first
# line is the closing `，`, so a break that ignores kinsoku starts line 2 with it; the 15th of
# the second is the opening `「`, so the same break ends line 2 with it. With kinsoku the text
# is four lines (14, 14, 15 and 2 characters), without it three: the box height tells them apart.
CJK_TEXT = "按下錄音鍵後開始說話放開時會把，辨識出的文字貼到目前視窗「繁體中文」的標點不應出現在行首。"
# A paragraph break and a blank line (the library lays a newline out as `white-space:
# pre-line` does; see PRE_LINE).
NEWLINE_TEXT = "Save changes\nDiscard\n\nCancel"
# popup.css sets no `white-space` on `.ui.popup`, so the browser folds a newline into a
# space; Fomantic's own multi-line tooltip (`data-variation="multiline"`) is `pre-line`. The
# library lays '\n' out as a line break (GitHub issue 6), so the reference's text is `pre-line`.
PRE_LINE = "white-space:pre-line"
# Invisible text in both Lato faces: the popup is hidden at load, so without it
# nothing asks for the fonts and the first `popup('show')` would measure the
# popup in the fallback font (the load blocks `load`, so goto waits for it).
FONT_WARMUP = "W<b>W</b>"
CELL = 200
PAD = 16


@dataclass(frozen=True)
class Scene:
    id: str
    classes: str                # popup.css class list (the extraction key)
    position: str               # the `position` setting
    size: str = "medium"
    inverted: bool = False
    header: str = ""
    target: tuple = TARGET
    edges: bool = True          # probe the box's edge and shadow (see EDGELESS)
    text: str = TEXT


SCENES = (
    Scene("pop-edge", "ui top center popup", "top center", target=TARGET_EDGE),
    Scene("pop-top", "ui top center popup", "top center"),
    Scene("pop-bottom", "ui bottom center popup", "bottom center"),
    Scene("pop-left", "ui left center popup", "left center"),
    Scene("pop-right", "ui right center popup", "right center"),
    Scene("pop-inverted", "ui inverted top center popup", "top center", inverted=True),
    Scene("pop-tiny", "ui tiny top center popup", "top center", size="tiny"),
    Scene("pop-small", "ui small right center popup", "right center", size="small",
          target=TARGET_EVEN),
    # 71.5 px tall: half a pixel, which Chromium rounds one way composited and
    # the other way not, so its top and bottom rows cannot be pinned (edges=False:
    # only interior and arrow probes).
    Scene("pop-header", "ui top left popup", "top left", header=HEADER, edges=False),
    # Text that wraps (GitHub issue 6). To the right of a target near the scene's left edge,
    # so that the four-line box fits beside it.
    Scene("pop-cjk", "ui right center popup", "right center", target=TARGET_LEFT,
          text=CJK_TEXT),
    Scene("pop-newline", "ui right center popup", "right center", text=NEWLINE_TEXT),
    # An 8 px target, narrower than 2 x arrowPixelsFromEdge (GitHub issue 7): popup.js
    # moves the box so that the arrow points at the target's centre.
    Scene("pop-narrow-top-right", "ui top right popup", "top right", target=NARROW_RIGHT),
    Scene("pop-narrow-bottom-right", "ui bottom right popup", "bottom right",
          target=NARROW_RIGHT),
    Scene("pop-narrow-top-left", "ui top left popup", "top left", target=NARROW_LEFT),
    Scene("pop-narrow-bottom-left", "ui bottom left popup", "bottom left", target=NARROW_LEFT),
)
# `pop-edge` shares its classes with `pop-top`: the extractor picks the first
# element of each class set, so the markup holds one popup per distinct set.
_EXTRACTED = {s.classes: s for s in SCENES}


def _inner_html(s: Scene) -> str:
    head = f'<div class="header" style="{PRE_LINE}">{s.header}</div>' if s.header else ""
    return f'{head}<div class="content" style="{PRE_LINE}">{s.text}</div>'


def _popup_markup(s: Scene) -> str:
    return f'<div class="{s.classes}">{_inner_html(s)}</div>'


MARKUP = "\n".join(_popup_markup(s) for s in _EXTRACTED.values())

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("background", "colour"),
    TokenSpec("maxWidth", "length"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("borderWidth", "length"),
    TokenSpec("boxShadow", "shadow"),
    TokenSpec("color", "colour"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("popupDistanceAway", "length"),
    TokenSpec("arrowSize", "length"),
    TokenSpec("arrowOffset", "length"),
    TokenSpec("arrowDistanceFromEdge", "length"),
    TokenSpec("arrowColor", "colour"),
    TokenSpec("arrowBoxShadow", "shadow"),
    TokenSpec("leftArrowBoxShadow", "shadow"),
    TokenSpec("rightArrowBoxShadow", "shadow"),
    TokenSpec("bottomArrowBoxShadow", "shadow"),
    TokenSpec("headerFontWeight", "weight"),
    TokenSpec("headerFontSize", "length"),
    TokenSpec("headerDistance", "length"),
    TokenSpec("headerLineHeight", "number"),
    TokenSpec("invertedBackground", "colour"),
    TokenSpec("invertedColor", "colour"),
    TokenSpec("invertedBoxShadow", "shadow"),
    TokenSpec("invertedArrowColor", "colour"),
    *(TokenSpec(s, "length") for s in ("mini", "tiny", "small", "medium", "large", "big",
                                       "huge", "massive")),
    TokenSpec("wideWidth", "length"),
    TokenSpec("veryWideWidth", "length"),
    TokenSpec("largestMobileScreen", "length"),
)

POPUP_DECLARED = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "fontSize",
                  "fontWeight", "lineHeight", "opacity", "transform")
ARROW_MEASURED = ("top", "right", "bottom", "left", "width", "height")


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import popup
        old = popup.TOKENS[name]
        popup.TOKENS[name] = value
        return f"popup.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _setting(key: str, value, sub: str | None = None):
    def apply() -> str:
        from fomantic_qt import popup
        table = popup.SETTINGS if sub is None else popup.SETTINGS[key]
        name = key if sub is None else sub
        old, table[name] = table[name], value
        return f"popup.SETTINGS[{key!r}]{'' if sub is None else f'[{sub!r}]'}: {old} -> {value}"
    return apply


def _arrow_shadow_dropped() -> str:
    """A cascade bug no token reveals: a popup below its target loses the arrow's outline."""
    from fomantic_qt import popup
    original = popup.resolve

    def resolve(position="top center", size="medium", inverted=False):
        s = original(position, size, inverted)
        if position.startswith("bottom"):
            s.arrow.shadow = None
        return s
    popup.resolve = resolve
    return "resolve: bottom popups have no arrow box-shadow"


def _origin_wrong() -> str:
    """The scale animation grows from the box centre instead of the arrow side."""
    from fomantic_qt import popup
    popup._ORIGINS = {k: (0.5, 0.5) for k in popup._ORIGINS}
    return "popup._ORIGINS: every position scales about the centre"


def _no_flip() -> str:
    """The position search is gone: the requested position is used even off-window."""
    from fomantic_qt import popup

    def find_position(target, boundary, position, size, inverted, text, header=""):
        s = popup.resolve(position, size, inverted)
        lay = popup.layout(s, text, header)
        return position, popup.place(position, target, lay.width, lay.height, s.distance)
    popup.find_position = find_position
    return "popup.find_position: never leaves the requested position"


def _placement_too_close() -> str:
    """A placement bug, not a token: every popup is placed 2 px closer to its target."""
    from fomantic_qt import popup
    original = popup.place

    def place(position, target, width, height, distance, *a, **kw):
        return original(position, target, width, height, distance - 2, *a, **kw)
    popup.place = place
    return "popup.place: the distance to the target is 2 px short"


def _kinsoku_dropped() -> str:
    """Line breaking between CJK characters without kinsoku: a closing mark may start a line
    and an opening one end it."""
    from fomantic_qt import _textflow
    _textflow._NO_START = frozenset()
    _textflow._NO_END = frozenset()
    return "_textflow: no mark is kept off the start or the end of a line"


def _cjk_not_broken() -> str:
    """CJK text breaks at spaces only, like Latin: a paragraph without spaces is one unbreakable
    run (what the library did before GitHub issue 6)."""
    from fomantic_qt import _textflow
    _textflow._is_cjk = lambda char: False
    return "_textflow._is_cjk: no character is CJK"


def _newline_folded() -> str:
    """A newline is white space again: the paragraphs of a popup's text run together."""
    from fomantic_qt import _textflow, popup
    wrap, max_content = _textflow.wrap, _textflow.max_content
    popup.wrap = lambda text, width, px_size, weight, hard_breaks=False: wrap(
        text, width, px_size, weight)
    popup.max_content = lambda text, px_size, weight, hard_breaks=False: max_content(
        text, px_size, weight)
    return "popup.layout: a newline is a space"


def _narrow_right_sign() -> str:
    """The right-aligned correction for a narrow target shifts the box the wrong way (the
    sign of GitHub issue 7): the popup's right edge ends 2 x (20 - w/2) px too far left."""
    from fomantic_qt import popup
    original = popup.place

    def place(position, target, width, height, distance, *a, **kw):
        box = original(position, target, width, height, distance, *a, **kw)
        edge = popup.SETTINGS["arrow_pixels_from_edge"]
        if position.endswith("right") and position.split()[0] in ("top", "bottom") \
                and target.width() <= 2 * edge:
            box.translate(-2 * (edge - target.width() / 2), 0)
        return box
    popup.place = place
    return "popup.place: a narrow target's right-aligned popup is shifted the wrong way"


MUTATIONS = (
    Mutation("token-border", 1, _token("borderColor", "#d4d4d6"),
             "off-by-one border colour in the token table"),
    Mutation("padding", 2, _token("verticalPadding", "12px"),
             "the declared padding and the popup's height both change"),
    Mutation("distance", 2, _placement_too_close,
             "the popup sits 2 px too close to its target (placement, not box)"),
    Mutation("arrow-outline", 2, _arrow_shadow_dropped,
             "a cascade bug no token reveals: the arrow's outline is lost below the target"),
    Mutation("kinsoku", 2, _kinsoku_dropped,
             "a CJK paragraph breaks anywhere: its line count, so the box height, changes"),
    Mutation("cjk-break", 2, _cjk_not_broken,
             "CJK text only breaks at spaces: the popup is one long line, not a 250 px box"),
    Mutation("newline-folded", 2, _newline_folded,
             "a newline is a space: the paragraphs run together and the box is shorter"),
    Mutation("narrow-sign", 2, _narrow_right_sign,
             "the arrow of a right-aligned popup misses an 8 px target by 2 x (20 - w/2) px"),
    Mutation("duration", 3, _setting("duration", 300),
             "the scale transition takes 300 ms instead of 200 ms"),
    Mutation("origin", 3, _origin_wrong,
             "the scale transition's origin: only sampled frames reveal it"),
    Mutation("show-delay", 4, _setting("delay", 200, "show"),
             "the show delay is 200 ms instead of 50 ms"),
    Mutation("no-flip", 4, _no_flip,
             "no position search: near the window's top the popup stays above its target"),
)


class PopupComponent(Component):
    def _scene_html(self, s: Scene) -> str:
        x, y, w, h = s.target
        ax, ay, aw, ah = AWAY
        return (
            f'<div id="{s.id}-target" data-role="target" style="position:absolute;'
            f'left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:{TARGET_BG}"></div>'
            f'<div data-role="away" style="position:absolute;left:{ax}px;top:{ay}px;'
            f'width:{aw}px;height:{ah}px;color:transparent">{FONT_WARMUP}</div>'
            f'<div id="{s.id}-popup" class="{s.classes}">{_inner_html(s)}</div>')

    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for s in SCENES:
            assert s.classes in found, s.classes   # the class set is in MARKUP (the policy)
            out.append(Specimen(
                id=s.id, variant=s.id.removeprefix("pop-"), tag="div", classes="",
                inner_html=self._scene_html(s), text="",
                states=("visible",),
                attrs={"style": f"position:relative;width:{SCENE_W}px;height:{SCENE_H}px"}))
        return out

    def browser_state(self, state):
        if state != "visible":
            return BrowserState()
        target = "$(el).find('[data-role=target]')"
        popup = "$(el).find('.ui.popup')"
        return BrowserState(
            enter_js=f"{target}.popup('show');",
            # Hide, then run the transition module's completion at once, so the
            # next `popup('show')` finds the popup hidden, not mid-way out.
            leave_js=f"{target}.popup('hide'); {popup}.transition('complete');")

    # -- probes -----------------------------------------------------------------
    def _geometry(self, specimen_id: str):
        """(Scene, position in use, popup border box) in scene coordinates, from the
        library's own placement (the same function the Qt popup uses)."""
        popup = _popup
        index = [s.id for s in SCENES].index(specimen_id)
        s = SCENES[index]
        window = QRectF(-PAD, -(PAD + index * CELL), self.viewport[0], self.viewport[1])
        x, y, w, h = s.target
        position, box = popup.find_position(QRectF(x, y, w, h), window, s.position, s.size,
                                            s.inverted, s.text, s.header)
        # The pixels Chromium paints: every edge snapped to a whole pixel.
        l, t = popup.snap(box.left()), popup.snap(box.top())
        box = QRectF(l, t, popup.snap(box.right()) - l, popup.snap(box.bottom()) - t)
        return s, position, box

    def probe_points_for(self, specimen_id, img, style):
        """Padding strip next to the arrow side, a border pixel, the arrow's body and
        a point in the outer shadow; never the text."""
        popup = _popup
        s, position, box = self._geometry(specimen_id)
        st = popup.resolve(position, s.size, s.inverted)
        bw = st.box.border_width[0]
        side, _ = position.split()
        cx, cy = box.center().x(), box.center().y()
        left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
        acx = popup.arrow_centre(st, box, position)
        # A border pixel on the arrow's edge (the scale transition's origin edge, so
        # it stays put while the box scales), away from the arrow itself.
        qx = cx + box.width() / 4 if acx.x() < cx else cx - box.width() / 4
        qy = cy + box.height() / 4 if acx.y() < cy else cy - box.height() / 4
        pts = {"edge": {"top": (qx, bottom - 1), "bottom": (qx, top),
                        "left": (right - 1, qy), "right": (left, qy)}[side]}
        if side in ("top", "bottom"):
            pts["padding"] = (cx, bottom - bw - 5) if side == "top" else (cx, top + bw + 5)
            pts["arrow-body"] = (acx.x(), (bottom + 2) if side == "top" else (top - 3))
            pts["shadow"] = (cx + 20, bottom + 3)
        else:
            pts["padding"] = (right - bw - 6, cy) if side == "left" else (left + bw + 6, cy)
            pts["arrow-body"] = ((right + 2) if side == "left" else (left - 3), acx.y())
            pts["shadow"] = (cx, bottom + 3)
        if s.inverted:
            pts.pop("shadow")  # an inverted popup has no shadow
        if not s.edges:
            pts.pop("edge"), pts.pop("shadow", None)
        return {k: (popup.snap(x), popup.snap(y)) for k, (x, y) in pts.items()}

    def probe_points(self, img, style):
        raise NotImplementedError("popup probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.popup import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(next(s for s in SCENES if s.id == specimen.id), parent)

    def qt_set_state(self, widget, state):
        if state == "visible":
            widget.popup.show_popup()

    def qt_state(self, widget):
        return widget.popup.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px
        popup = _popup
        pop = widget.popup
        text = css_colour(popup.resolve().box.color)
        root = Box(background=QColor(0, 0, 0, 0), color=popup.resolve().box.color,
                   font_px=14.0).css()
        parts = {"target": {"rect": _rect(widget.target.geometry()),
                            "style": plain_part({"color": text,
                                                 "backgroundColor": css_colour(QColor(TARGET_BG))})}}
        if pop.phase() != "hidden":
            st = pop.style_now()
            g = pop.geometry()
            o = popup.PAINT_OUTSET
            rect = {"x": g.x() + o, "y": g.y() + o, "width": g.width() - 2 * o,
                    "height": g.height() - 2 * o}
            box_rect = QRectF(0, 0, rect["width"], rect["height"])
            style = {**st.box.part_css(), "lineHeight": fmt_px(st.line_height),
                     **pop.frame_values()}
            parts["popup"] = {"rect": rect, "style": style}
            arrow = popup.arrow_metrics(st, box_rect, pop.position())
            a = st.arrow
            parts["arrow"] = {"style": plain_part({
                "color": css_colour(st.box.color), "backgroundColor": css_colour(a.background),
                "boxShadow": a.shadow.css() if a.shadow else "none", **arrow})}
        return {"style": root, "parts": parts}

    def qt_animations(self, widget):
        return widget.popup.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.popup import declared_transitions
        return declared_transitions(widget.popup)

    def qt_frame_parts(self, widget):
        return {"popup": widget.popup.frame_values()}

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        from PySide6.QtCore import QPoint
        target = {"target": widget.target, "away": widget.away}.get(part)
        if target is None:
            return super().qt_part_at(widget, part)
        return target, QPoint(target.width() // 2, target.height() // 2)

    def qt_phase(self, widget):
        return widget.popup.phase()

    def qt_position(self, widget):
        return widget.popup.position()


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


class _Block(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(TARGET_BG))
        p.end()


class _Scene(QWidget):
    """The Qt scene: a target block, an empty corner and the popup anchored to the block."""

    activated = Signal()  # nothing in a popup scene is activatable; the harness connects it

    def __init__(self, scene: Scene, parent):
        super().__init__(parent)
        self.setFixedSize(SCENE_W, SCENE_H)
        x, y, w, h = scene.target
        self.target = _Block(self)
        self.target.setGeometry(QRect(x, y, w, h))
        ax, ay, aw, ah = AWAY
        self.away = QWidget(self)
        self.away.setGeometry(QRect(ax, ay, aw, ah))
        self.popup = Popup(self.target, scene.text, scene.header, scene.position, scene.size,
                           scene.inverted, parent=self)


COMPONENT = PopupComponent(
    name="popup",
    fomantic_type="module",
    fomantic_name="popup",
    markup=MARKUP,
    wanted={s.classes: s.classes for s in _EXTRACTED.values()},
    css=("reset", "site", "popup", "transition"),
    scripts=("transition", "popup"),
    init_js="\n".join(
        f"$('#{s.id}-target').popup({{popup: '#{s.id}-popup', position: '{s.position}'}});"
        for s in SCENES),
    viewport=(2 * PAD + SCENE_W + 8, 2 * PAD + CELL * len(SCENES)),
    cell_px=CELL,
    page_pad_px=PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("popup", ".ui.popup", declared=POPUP_DECLARED),
           Part("arrow", ".ui.popup", pseudo="::before",
                declared=("marginLeft", "marginTop"), measured=ARROW_MEASURED),
           Part("target", "[data-role='target']")),
    scenario_parts={"target": "[data-role='target']", "away": "[data-role='away']"},
    transitions=(TransitionSample("pop-top", "visible"),
                 TransitionSample("pop-inverted", "visible")),
    timing_specimen="pop-top",
    timing_parts=("popup",),
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const p = el.querySelector('.ui.popup');
          if (getComputedStyle(p).display === 'none') return 'hidden';
          if (p.classList.contains('in')) return 'in';
          if (p.classList.contains('out')) return 'out';
          return 'shown'; })()"""),
        Observable("position", qt="qt_position", js="""(() => {
          const c = el.querySelector('.ui.popup').classList;
          return ['top left', 'top center', 'top right', 'bottom left', 'bottom center',
                  'bottom right', 'left center', 'right center']
            .find(s => s.split(' ').every(w => c.contains(w))) || null; })()"""),
    ),
    mutations=MUTATIONS,
)

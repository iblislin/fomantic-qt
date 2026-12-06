# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.reveal`: `fade`, `move` (left, right, up, down), `rotate` (right,
left), `instant`, `active` and `disabled`, each with its hover state and the hover transition.

Own markup (the markup policy in harness.component): a `div.ui.<type>.reveal` of the two
contents, `<img class="visible content">` over `<img class="hidden content">`, both generated
100 x 70 PNGs (a data URI; the visible one in horizontal bands with a black corner, the hidden
one in vertical bands with a white corner, so a swap, a slide and a rotation each show). The
reveal is `width: 100px` as an app's container would make it (a block reveal is as wide as its
parent, which would stretch the hidden content of a `move`).

The capture takes in 100 px around the root, because a `rotate` swings its content that far
outside the box; the Qt widget is that much larger than the box and reports the box.

Compared: the root's box, display, position and overflow; both contents' rects (the visible
one's bounding box under its transform), position, display, z-index, opacity and transform;
pixel probes at flat points of the picture (see ``flat_points``), tier 3 on the declared
timing of the visible and hidden content and every frame of the hover transition, tier 4 on
the progress of the swap under the pointer.
"""

from __future__ import annotations

import base64
import io

from PIL import Image

from harness.component import (Component, Mutation, Observable, Part, Specimen, TokenSpec,
                               TransitionSample)

PAGE_PAD = 100
OUTSET = 100
CELL = 290
VIEWPORT_W = 500     # wider than the widgets (x up to 400): the page's corner stays uncovered
W, H = 100, 70


def _image(bands: str, marker: tuple[int, int, int], colours) -> Image.Image:
    img = Image.new("RGB", (W, H))
    n = len(colours)
    for y in range(H):
        for x in range(W):
            i = (y * n // H) if bands == "h" else (x * n // W)
            img.putpixel((x, y), colours[i])
    for y in range(8):
        for x in range(8):
            img.putpixel((x if bands == "h" else W - 1 - x, y), marker)
    return img


def _png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


VISIBLE = _image("h", (0, 0, 0), ((33, 133, 208), (251, 189, 8), (33, 186, 69)))
HIDDEN = _image("v", (255, 255, 255), ((219, 40, 40), (100, 53, 201), (0, 181, 173)))
VISIBLE_URI = "data:image/png;base64," + base64.b64encode(_png(VISIBLE)).decode()
HIDDEN_URI = "data:image/png;base64," + base64.b64encode(_png(HIDDEN)).decode()

# variant -> (class list, kind, direction, instant, active, disabled, states)
VARIANTS: dict[str, tuple[str, str, str | None, bool, bool, bool, tuple[str, ...]]] = {
    "fade": ("ui fade reveal", "fade", None, False, False, False, ("default", "hover")),
    "fade-active": ("ui active fade reveal", "fade", None, False, True, False, ("default",)),
    "fade-disabled": ("ui disabled fade reveal", "fade", None, False, False, True,
                      ("default",)),
    "fade-instant": ("ui instant fade reveal", "fade", None, True, False, False,
                     ("default", "hover")),
    "move": ("ui move reveal", "move", None, False, False, False, ("default", "hover")),
    "move-right": ("ui move right reveal", "move", "right", False, False, False,
                   ("default", "hover")),
    "move-up": ("ui move up reveal", "move", "up", False, False, False, ("default", "hover")),
    "move-down": ("ui move down reveal", "move", "down", False, False, False,
                  ("default", "hover")),
    "rotate": ("ui rotate reveal", "rotate", None, False, False, False, ("default", "hover")),
    "rotate-left": ("ui rotate left reveal", "rotate", "left", False, False, False,
                    ("default", "hover")),
}


def inner_html() -> str:
    return (f'<img class="visible content" src="{VISIBLE_URI}">'
            f'<img class="hidden content" src="{HIDDEN_URI}">')


MARKUP = "\n".join(f'<div class="{v[0]}">{inner_html()}</div>' for v in VARIANTS.values())

TEXT_TOKENS = {"transition", "moveTransition", "slideTransition", "rotateDegrees"}


def _token_specs() -> tuple[TokenSpec, ...]:
    from fomantic_qt.reveal import TOKENS
    out = []
    for name in TOKENS:
        if name in TEXT_TOKENS:
            kind = "text"
        elif name == "emSize":
            kind = "length"
        elif name in ("transitionDelay", "transitionDuration"):
            kind = "duration"
        elif name in ("defaultEasing", "transitionEasing"):
            kind = "easing"
        else:
            kind = "number"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

CONTENT_DECLARED = ("position", "display", "zIndex", "transform", "opacity")
ROOT_EXTRA = ("display", "position", "overflowX")
PARTS = (Part("visible", ":scope > .visible.content", declared=CONTENT_DECLARED),
         Part("hidden", ":scope > .hidden.content", declared=CONTENT_DECLARED))


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import reveal
        old = reveal.TOKENS[name]
        reveal.TOKENS[name] = value
        return f"reveal.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _instant_ignored() -> str:
    """A cascade bug no token reveals: `instant` keeps the 0.1 s delay."""
    from fomantic_qt import reveal
    original = reveal.resolve
    reveal.resolve = lambda kind="fade", direction=None, instant=False: original(
        kind, direction, False)
    return "resolve: `instant` is ignored"


def _move_up_is_left() -> str:
    """A cascade bug no token reveals: the move direction classes are ignored."""
    from fomantic_qt import reveal
    original = reveal.pose

    def pose(style, p, w, h):
        import dataclasses
        return original(dataclasses.replace(style, direction=None), p, w, h)
    reveal.pose = pose
    return "pose: a `move` always slides out to the left"


def _rotate_left_origin() -> str:
    """A cascade bug no token reveals: `rotate left` turns about the bottom right corner."""
    from fomantic_qt import reveal
    original = reveal.pose

    def pose(style, p, w, h):
        if style.kind != "rotate" or style.direction != "left":
            return original(style, p, w, h)
        import dataclasses

        from PySide6.QtGui import QTransform
        ps = original(dataclasses.replace(style, direction=None), p, w, h)
        t = QTransform()
        t.translate(w, h)
        t.rotate(-style.degrees * p)
        t.translate(-w, -h)
        ps.transform = t
        return ps
    reveal.pose = pose
    return "pose: `rotate left` pivots on the bottom right corner"


def _strut_gone() -> str:
    from fomantic_qt import reveal
    reveal.STRUT = 0.0
    return "reveal.STRUT: 10 -> 0 (the root is as high as the picture)"


def _hidden_on_top() -> str:
    """Paint-only bug: the hidden content is painted over the visible one."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter

    from fomantic_qt import reveal

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        o = self.margins[3]
        if self._style.clip:
            p.setClipRect(self.box_rect())
        ps = self.pose_now()
        p.save()
        p.translate(o, o)
        p.setOpacity(ps.opacity)
        p.setTransform(ps.transform, True)
        p.drawImage(QPointF(0.0, 0.0), self.visible_image)
        p.restore()
        p.drawImage(QPointF(o, o), self.hidden_image)
        p.end()
    reveal.Reveal.paintEvent = paintEvent
    return "Reveal.paintEvent: the hidden content is painted over the visible one"


def _no_clip() -> str:
    """Paint-only bug: a `move` is not clipped to its box (`overflow: hidden` lost)."""
    from fomantic_qt import reveal
    original = reveal.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        s.clip = False
        return s
    reveal.resolve = resolve
    return "resolve: a move reveal does not clip its content"


def _no_hover() -> str:
    from fomantic_qt import reveal
    reveal.Reveal.mouseMoveEvent = lambda self, event: None
    return "Reveal.mouseMoveEvent: the pointer no longer reveals"


def _disabled_reveals() -> str:
    from fomantic_qt import reveal
    reveal.Reveal.revealing = lambda self: self._hover or self.active_class
    return "Reveal: a disabled reveal still reveals under the pointer"


def _active_ignored() -> str:
    from fomantic_qt import reveal
    original = reveal.Reveal.__init__

    def init(self, *a, **kw):
        kw["active"] = False
        original(self, *a, **kw)
    reveal.Reveal.__init__ = init
    return "Reveal: the `active` class does not hold the reveal open"


MUTATIONS = (
    Mutation("token-delay", 1, _token("transitionDelay", "0.2s")),
    Mutation("token-duration", 1, _token("transitionDuration", "0.6s")),
    Mutation("token-easing", 1, _token("transitionEasing", "cubic-bezier(0.175, 0.885, 0.32, 1.1)")),
    Mutation("token-z-index", 1, _token("topZIndex", "4")),
    Mutation("rotate-degrees", 2, _token("rotateDegrees", "100deg"),
             "the revealed rotation is 100 degrees, not 110: the corners are elsewhere"),
    Mutation("z-index", 2, _token("topZIndex", "4"), "the visible content's z-index is 4"),
    Mutation("move-direction", 2, _move_up_is_left, "a cascade bug no token reveals"),
    Mutation("rotate-origin", 2, _rotate_left_origin, "a cascade bug no token reveals"),
    Mutation("strut", 2, _strut_gone, "the root is 10 px lower than the picture"),
    Mutation("paint-order", 2, _hidden_on_top,
             "boxes and declared values are right: only the pixels see the swap order"),
    Mutation("paint-clip", 2, _no_clip,
             "declared overflow and boxes are right: only the pixels outside the box see it"),
    Mutation("delay", 3, _token("transitionDelay", "0.3s"),
             "the declared delay is 0.3 s, not 0.1 s"),
    Mutation("duration", 3, _token("transitionDuration", "0.4s")),
    Mutation("easing", 3, _token("transitionEasing", "cubic-bezier(0.175, 0.885, 0.32, 1.1)"),
             "the move curve overshoots: declared bezier and every sampled frame differ"),
    Mutation("instant", 3, _instant_ignored, "an `instant` reveal keeps its delay"),
    Mutation("hover-ignored", 4, _no_hover, "the pointer never reveals"),
    Mutation("disabled-reveals", 4, _disabled_reveals,
             "a disabled reveal swaps under the pointer"),
    Mutation("active-ignored", 4, _active_ignored, "an `active` reveal starts shown"),
)


def _flat(img, x, y, r=2) -> bool:
    c = img.getpixel((x, y))
    return all(img.getpixel((x + dx, y + dy)) == c
               for dx in range(-r, r + 1) for dy in range(-r, r + 1))


def flat_points(img, cols: int = 6, rows: int = 5):
    """Probe points that stay valid under resampling: in each tile of a ``cols`` x ``rows``
    grid of the image, the first pixel (raster order) of a 5 x 5 square of one colour that is
    not the page's white. A rotated or fractionally shifted picture blurs its edges, so only
    the interior of a band is a fair point; the tile grid spreads the points over the bands."""
    w, h = img.size
    pts = {}
    for ty in range(rows):
        for tx in range(cols):
            x0, x1 = tx * w // cols, (tx + 1) * w // cols
            y0, y1 = ty * h // rows, (ty + 1) * h // rows
            found = None
            for y in range(max(y0, 2), min(y1, h - 2)):
                for x in range(max(x0, 2), min(x1, w - 2)):
                    if img.getpixel((x, y)) != (255, 255, 255) and _flat(img, x, y):
                        found = (x, y)
                        break
                if found:
                    break
            if found:
                pts[f"flat-{tx}-{ty}"] = found
    return pts


def _build_kwargs(v: str) -> dict:
    from PySide6.QtGui import QImage
    _, kind, direction, instant, active, disabled, _ = VARIANTS[v]
    return {"visible": QImage.fromData(_png(VISIBLE)), "hidden": QImage.fromData(_png(HIDDEN)),
            "kind": kind, "direction": direction, "instant": instant, "active": active,
            "disabled": disabled}


class RevealComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"reveal-{v}", variant=v, tag="div", classes=cls,
                         inner_html=inner_html(), text="", states=states,
                         attrs={"style": f"width: {W}px"})
                for v, (cls, _, _, _, _, _, states) in VARIANTS.items()]

    def probe_points_for(self, specimen_id, img, style):
        w, h = img.size
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        pts.update(flat_points(img))
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("reveal probes come from the image: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.reveal import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.reveal import Reveal
        return Reveal(parent=parent, **_build_kwargs(specimen.variant))

    def qt_set_state(self, widget, state):
        # tier 2 settles the animation, tier 3 seeks it to the time AFTER the delay (as the
        # reference page is): neither waits the delay out
        widget.set_hover(state == "hover", delay=False)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return widget.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.reveal import declared_transitions
        return declared_transitions(widget)

    def qt_frame_parts(self, widget):
        ps = widget.pose_now()
        return {"visible": {"opacity": f"{round(ps.opacity, 4):g}", "transform": ps.matrix}}

    def qt_activated(self, widget):
        return widget.activated

    def qt_pose(self, widget):
        """The swap's progress as 'rest' / 'mid' / 'end'."""
        p = widget.progress()
        return "rest" if p < 0.001 else "end" if p > 0.999 else "mid"


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import reveal as R
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import colour, css_colour

    s = widget.style_now()
    text = css_colour(colour("rgba(0, 0, 0, 0.87)"))
    ps = widget.pose_now()
    revealing = widget.revealing()
    parts = {
        "visible": {"rect": _rect(widget.visible_rect()), "style": plain_part({
            "color": text, "position": s.visible_position, "display": s.visible_display,
            "zIndex": str(R.z_index(s, "visible", revealing)), "transform": ps.matrix,
            "opacity": f"{round(ps.opacity, 4):g}"})},
        "hidden": {"rect": _rect(widget.hidden_rect()), "style": plain_part({
            "color": text, "position": s.hidden_position, "display": s.hidden_display,
            "zIndex": str(R.z_index(s, "hidden", revealing)), "transform": "none",
            "opacity": "1"})},
    }
    style = {**Box(background=QColor(0, 0, 0, 0), color=colour("rgba(0, 0, 0, 0.87)"),
                   font_px=0.0).css(), "display": "block", "position": "relative",
             "overflowX": "hidden" if s.clip else "visible"}
    return {"style": style, "parts": parts,
            "box": {"x": widget.margins[3], "y": widget.margins[0], "width": widget.box_w,
                    "height": widget.box_h}}


COMPONENT = RevealComponent(
    name="reveal",
    fomantic_type="element",
    fomantic_name="reveal",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "reveal"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    capture_outset=OUTSET,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    transitions=tuple(TransitionSample(f"reveal-{v}", "hover") for v in
                      ("fade", "fade-instant", "move", "move-right", "move-up", "move-down",
                       "rotate", "rotate-left")),
    timing_specimen="reveal-fade",
    timing_parts=("visible", "hidden"),
    observables=(
        Observable("pose",
                   "(() => { const v = el.querySelector(':scope > .visible.content'); "
                   "const cs = getComputedStyle(v); let p; "
                   "if (el.classList.contains('fade')) p = 1 - parseFloat(cs.opacity); "
                   "else { const m = new DOMMatrixReadOnly(cs.transform); "
                   "if (el.classList.contains('rotate')) "
                   "p = Math.abs(Math.atan2(m.b, m.a)) * 180 / Math.PI / 110; "
                   "else p = Math.max(Math.abs(m.e) / v.offsetWidth, "
                   "Math.abs(m.f) / v.offsetHeight); } "
                   "return p < 0.001 ? 'rest' : p > 0.999 ? 'end' : 'mid'; })()", "qt_pose"),
    ),
    mutations=MUTATIONS,
)

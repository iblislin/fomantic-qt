# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.placeholder`: paragraph, header, image header and card
placeholders, `square` and `rectangular` images, the six line lengths, `fluid`,
`inverted`, and three consecutive placeholders (the `+` rules: 2rem apart, each
animation 0.15 s later than the one before).

Own markup (the markup policy in harness.component): one `<div class="ui ... placeholder">`
per variant, written from placeholder.css's class names. Several variants share a class set
(`ui placeholder`), which the class-set extractor cannot tell apart, so each specimen takes its
class list and inner HTML from ``VARIANTS`` and ``self.extract()`` runs once over the whole
markup only for its check that every class is one the css file names. The Qt side parses the
same inner HTML, so the two sides cannot drift.

A placeholder paints a grey gradient through white boxes, so the pixel probes are a vertical
profile (every row, at the left and right edge) and, at each painted box, its left and right
edge: a box that is a pixel too tall, too short or too wide changes a probed pixel. Parts are
the `.image`, `.header`, `.paragraph` elements and their lines, and the lines' absolutely
placed `::after` / `::before` boxes (rects), plus the spacer and image-header pseudo-elements
(width and height). Declared values on every part: margins and height.

Tier 3: the shimmer is an infinite 2 s linear animation. Tier 3 seeks it to six absolute times
of the 2 s turn and compares the interpolated `background-position-x` and the pixels; the
animation's name, duration, easing, iteration count and delay are compared declared (tier 2).
Static captures hold it at time 0 on both sides (`-1200px`). The consecutive placeholders are
not sampled in tier 3: an `animation-delay` has no counterpart in the harness's Qt seek.

Dithering. Chromium dithers a gradient (Skia's 8x8 ordered dither), so a pixel the gradient
shows through is one level off in some channels, depending on where it is. One level is under
the tolerance on the white placeholder but 1.1 dE2000 in one channel of the dark inverted one,
and Qt paints no dither. Gradient pixels are therefore probed only on columns where the model
says dither cannot change the rounded level (``fomantic_qt.placeholder.dither_safe``: about a
fifth of the columns); a flat pixel (white, dark, the page) is probed anywhere, and a box
whose edge is a pixel out is still seen: the library's own edge pixel is flat, the browser's
is the gradient. The dither could not be reproduced exactly (the best model matched 98 % of
the pixels of one frame and 95 % of another).

The cells are ``CELL`` tall (the tallest specimen).
"""

from __future__ import annotations

from html.parser import HTMLParser

from harness.component import (Component, Mutation, Part, Specimen, TokenSpec,
                               TransitionSample)

VIEWPORT_W = 520
PAGE_PAD = 16
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 488: wider than 30rem, so `fluid` differs from plain
CELL = 252
SQUARE_MAX = 160                      # the inline `max-width` of the `square` / `rectangular` ones


def _lines(n: int, extra: str = "") -> str:
    return "".join('<div class="line"></div>' for _ in range(n))


def _div(cls: str, inner: str = "") -> str:
    return f'<div class="{cls}">{inner}</div>'


LENGTHS = ("full", "very long", "long", "medium", "short", "very short")
PARAGRAPH5 = _div("paragraph", _lines(5))
HEADER2 = _div("header", _lines(2))
PARAGRAPH3 = _div("paragraph", _lines(3))
IMAGE_HEADER2 = _div("image header", _lines(2))

# variant -> (root class list, inner HTML, root inline style or None, tier 3 sampled)
VARIANTS: dict[str, tuple[str, str, str | None]] = {
    "paragraph": ("ui placeholder", PARAGRAPH5, None),
    "header": ("ui placeholder", HEADER2 + PARAGRAPH3, None),
    "image-header": ("ui placeholder", IMAGE_HEADER2 + _div("paragraph", _lines(2)), None),
    "card": ("ui placeholder", _div("image") + HEADER2 + PARAGRAPH3, None),
    "paragraph-image": ("ui placeholder", _div("paragraph", _lines(2)) + _div("image"), None),
    "square": ("ui placeholder", _div("square image"), f"max-width: {SQUARE_MAX}px"),
    "rectangular": ("ui placeholder", _div("rectangular image"), f"max-width: {SQUARE_MAX}px"),
    "lengths": ("ui placeholder",
                "".join(_div(f"{w} line") for w in LENGTHS), None),
    "fluid": ("ui fluid placeholder", HEADER2 + PARAGRAPH5, None),
    "inverted": ("ui inverted placeholder", IMAGE_HEADER2 + PARAGRAPH3, None),
    "stack": ("", "".join(_div("ui placeholder", _div("paragraph", _lines(2)))
                          for _ in range(3)), None),
}
MARKUP = "\n".join(
    f'<div class="{cls}">{inner}</div>' if cls else f"<div>{inner}</div>"
    for cls, inner, _ in VARIANTS.values())
STACK = "stack"
SAMPLED = ("paragraph", "inverted", "fluid")       # tier 3
FRACTIONS = (0.0, 0.04, 0.08, 0.25, 0.46, 0.62)    # the glow sits at x = 180, 276, 372, -, 108, 468
TOKEN_NAMES = (
    "placeholderMaxWidth", "placeholderLineMargin", "placeholderHeaderLineHeight",
    "placeholderLineHeight", "placeholderParagraphLineHeight", "placeholderSpacing",
    "placeholderAnimationInterval", "consecutivePlaceholderSpacing", "placeholderImageHeight",
    "placeholderImageWidth", "placeholderImageTextIndent")
OUTDENT_NAMES = (
    "placeholderHeaderLineOneOutdent", "placeholderHeaderLineTwoOutdent",
    "placeholderLineOneOutdent", "placeholderLineTwoOutdent", "placeholderLineThreeOutdent",
    "placeholderLineFourOutdent", "placeholderLineFiveOutdent", "placeholderFullLineOutdent",
    "placeholderVeryLongLineOutdent", "placeholderLongLineOutdent",
    "placeholderMediumLineOutdent", "placeholderShortLineOutdent",
    "placeholderVeryShortLineOutdent")
TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("white", "colour"), TokenSpec("black", "colour"),
    *(TokenSpec(n, "length") for n in TOKEN_NAMES if n != "placeholderAnimationInterval"),
    TokenSpec("placeholderAnimationInterval", "duration"),
    *(TokenSpec(n, "percent") for n in OUTDENT_NAMES),
    TokenSpec("placeholderLoadingAnimationDuration", "duration"),
    TokenSpec("placeholderLoadingGradientWidth", "length"),
    TokenSpec("placeholderLoadingGradient", "text"),
    TokenSpec("placeholderInvertedLoadingGradient", "text"),
)

ANIMATION_EXTRA = ("animationName", "animationDuration", "animationTimingFunction",
                   "animationIterationCount", "animationDelay", "backgroundImage",
                   "backgroundSize", "backgroundPositionX")
ROOT_EXTRA = ("maxWidth", "overflow", "marginTop", *ANIMATION_EXTRA)
BOX_DECLARED = ("height", "marginTop", "marginBottom", "marginLeft")


def _parts() -> tuple[Part, ...]:
    out = [Part("shimmer", "", declared=("backgroundPositionX",)),
           Part("image", ".image:not(.header)", declared=(*BOX_DECLARED, "paddingTop")),
           Part("header", ".header:not(.image)", declared=BOX_DECLARED),
           Part("image-header", ".image.header", declared=BOX_DECLARED),
           Part("paragraph", ".paragraph", declared=BOX_DECLARED),
           Part("image-before", ".image:not(.header)", pseudo="::before",
                declared=("display",), measured=("width", "height")),
           Part("header-before", ".header:not(.image)", pseudo="::before",
                declared=("display",), measured=("width", "height")),
           Part("paragraph-before", ".paragraph", pseudo="::before",
                declared=("display",), measured=("width", "height")),
           Part("image-header-after", ".image.header", pseudo="::after",
                declared=("display", "marginLeft"), measured=("width", "height"))]
    for scope, name, count in ((".header", "h", 2), (".paragraph", "p", 5),
                               (":scope > ", "r", 6)):
        for k in range(1, count + 1):
            sel = f"{scope}{' ' if scope != ':scope > ' else ''}.line:nth-child({k})"
            out.append(Part(f"{name}l{k}", sel, declared=BOX_DECLARED))
            out.append(Part(f"{name}l{k}-after", f"{sel}::after"))
            if name == "h" or k == 1:
                out.append(Part(f"{name}l{k}-before", f"{sel}::before"))
    for k in (1, 2, 3):
        out.append(Part(f"ph{k}", f":scope > .ui.placeholder:nth-child({k})",
                        declared=(*BOX_DECLARED, *ANIMATION_EXTRA, "maxWidth")))
    return tuple(out)


PARTS = _parts()


# -- the markup as the Qt side's node tree -------------------------------------------------

class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        from fomantic_qt.placeholder import Node
        self._node = Node
        self.top: list = []
        self._stack: list = []

    def handle_starttag(self, tag, attrs):
        classes = tuple((dict(attrs).get("class") or "").split())
        node = self._node(classes)
        (self._stack[-1].children if self._stack else self.top).append(node)
        self._stack.append(node)

    def handle_endtag(self, tag):
        self._stack.pop()


def parse(html: str):
    """The Qt node tree of a specimen's inner HTML."""
    t = _Tree()
    t.feed(html)
    t.close()
    return t.top


def _walk(nodes, path=()):
    """(node, ancestors, 1-based index among its siblings) in document order."""
    for i, n in enumerate(nodes):
        yield n, path, i + 1
        yield from _walk(n.children, (*path, n))


def part_map(nodes) -> dict[str, tuple]:
    """{part name: (node, pseudo or None)} for the parts a specimen's markup has: the same
    elements the parts' CSS selectors pick (the first match in document order)."""
    found: dict[str, tuple] = {}

    def first(name, pred, pseudo=None):
        for n, path, idx in _walk(nodes):
            if pred(n, path, idx):
                found.setdefault(name, (n, pseudo))
                return n
        return None

    image = first("image", lambda n, p, i: n.has("image") and not n.has("header"))
    header = first("header", lambda n, p, i: n.has("header") and not n.has("image"))
    ihead = first("image-header", lambda n, p, i: n.has("image", "header"))
    para = first("paragraph", lambda n, p, i: n.has("paragraph"))
    for name, node in (("image", image), ("header", header), ("paragraph", para)):
        if node is not None:
            found[f"{name}-before"] = (node, "before")
    if ihead is not None:
        found["image-header-after"] = (ihead, "after")
    for scope, name, count in ((lambda n, p: any(a.has("header") for a in p), "h", 2),
                               (lambda n, p: any(a.has("paragraph") for a in p), "p", 5),
                               (lambda n, p: not p, "r", 6)):
        for k in range(1, count + 1):
            ln = first(f"{name}l{k}", lambda n, p, i, k=k, scope=scope:
                       n.has("line") and i == k and scope(n, p))
            if ln is not None:
                found[f"{name}l{k}-after"] = (ln, "line-after")
                if name == "h" or k == 1:
                    found[f"{name}l{k}-before"] = (ln, "line-before")
    return found


def _position(style: dict) -> float:
    """The root's `background-position-x` in whole px (a stack's wrapper reports `0%`)."""
    v = style.get("backgroundPositionX", "0%")
    return round(float(v[:-2])) if v.endswith("px") else 0.0


def _layers(variant: str):
    """[(y offset, Layout)] of every placeholder in a specimen, from its top."""
    from fomantic_qt import placeholder
    if variant != STACK:
        return [(0.0, variant_layout(variant))]
    gap = placeholder.em_len("consecutivePlaceholderSpacing")
    out, y = [], 0.0
    for n in variant_nodes(variant):
        lay = placeholder.layout(n.children, AVAIL)
        out.append((y, lay))
        y += lay.height + gap
    return out


def variant_nodes(variant: str):
    return parse(VARIANTS[variant][1])


def variant_layout(variant: str):
    from fomantic_qt import placeholder
    cls, _, style = VARIANTS[variant]
    mw = float(style.split(":")[1].strip().removesuffix("px")) if style else None
    return placeholder.layout(variant_nodes(variant), AVAIL, fluid="fluid" in cls.split(),
                              max_width=mw)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import placeholder
        old = placeholder.TOKENS[name]
        placeholder.TOKENS[name] = value
        return f"placeholder.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _inverted_keeps_white() -> str:
    """A cascade bug no token reveals: `inverted` swaps the gradient but leaves the surface
    colour white."""
    from fomantic_qt import placeholder
    original = placeholder.surface
    placeholder.surface = lambda inverted: original(False)
    return "surface: an inverted placeholder keeps the white surface"


def _gradient_peak_late() -> str:
    """Paint-only bug: the glow's brightest stop sits at 20 % of the tile, not 15 %; every
    declared value is right, only the pixels in the gaps move."""
    from fomantic_qt import placeholder
    original = placeholder.gradient_stops

    def stops(inverted):
        s = original(inverted)
        return [(0.20 if abs(at - 0.15) < 1e-9 else at, c) for at, c in s]
    placeholder.gradient_stops = stops
    return "gradient_stops: the peak is at 20 % of the tile"


def _snap_floor() -> str:
    """Paint-only bug: a box's edges are floored to pixels, not rounded, so the boxes whose
    edges fall on a fraction of a pixel (the percentage widths) are a pixel off."""
    import math

    from fomantic_qt import placeholder
    placeholder.snap = lambda x, w: (math.floor(x), math.floor(x + w))
    return "snap: pixel edges are floored"


def _paint_without_outdent() -> str:
    """The `::after` boxes that shorten the bars are laid out but never painted."""
    from fomantic_qt import placeholder
    original = placeholder.layout

    def layout(*a, **kw):
        lay = original(*a, **kw)
        lay.rects = [r for r in lay.rects if r.kind != "line-after"]
        return lay
    placeholder.layout = layout
    return "layout: the lines' ::after boxes are not painted"


def _reverse() -> str:
    """The glow travels right to left."""
    from fomantic_qt import placeholder
    placeholder.background_position = lambda t: 1200.0 - 2400.0 * t
    return "background_position: the gradient slides the other way"


def _ease() -> str:
    """The shimmer eases instead of running linearly: only the frames see it."""
    from fomantic_qt import _css, placeholder
    placeholder.shimmer_curve = lambda: _css.easing_curve("ease")
    return "shimmer_curve: the shimmer is `ease`"


def _hold_phase() -> str:
    """The gradient tile is moved but its repeat is not: the glow is painted once (no
    repeat), so a frame where the next tile should show has none."""
    from fomantic_qt import placeholder
    original = placeholder.paint_background

    def paint(p, width, height, inverted, pos_x):
        original(p, width, height, inverted, max(-1200.0, min(pos_x, 0.0)))
    placeholder.paint_background = paint
    return "paint_background: the position is clamped to one tile"


MUTATIONS = (
    Mutation("token-outdent", 1, _token("placeholderLineThreeOutdent", "11%")),
    Mutation("token-gradient", 1, _token(
        "placeholderLoadingGradient",
        "linear-gradient(to right, rgba(0, 0, 0, 0.08) 0, rgba(0, 0, 0, 0.16) 15%, "
        "rgba(0, 0, 0, 0.08) 30%)")),
    Mutation("line-margin", 2, _token("placeholderLineHeight", "0.6em"),
             "the gap between lines is 8 px, not 7: every row below the first moves"),
    Mutation("line-height", 2, _token("placeholderLineMargin", "0.9em"),
             "a line is 13 px tall"),
    Mutation("header-gap", 2, _token("placeholderHeaderLineHeight", "0.7em"),
             "the header's lines are 10 px apart"),
    Mutation("spacing", 2, _token("placeholderSpacing", "1.5em"),
             "the spacer before a later block is 21 px"),
    Mutation("image-indent", 2, _token("placeholderImageWidth", "3.5em"),
             "an image header's lines start 7 px further right"),
    Mutation("outdent", 2, _token("placeholderLineTwoOutdent", "55%"),
             "the second line's bar is 5 % longer"),
    Mutation("max-width", 2, _token("placeholderMaxWidth", "25rem"),
             "a plain placeholder is 70 px narrower"),
    Mutation("inverted-surface", 2, _inverted_keeps_white, "a cascade bug no token reveals"),
    Mutation("gradient-stop", 2, _gradient_peak_late,
             "declared values are right: only the pixels in the gaps see it"),
    Mutation("snap", 2, _snap_floor,
             "only the pixels at the edges of the percentage-wide boxes see it"),
    Mutation("outdent-unpainted", 2, _paint_without_outdent,
             "every declared value and rect is right; the bars are too long"),
    Mutation("speed", 3, _token("placeholderLoadingAnimationDuration", "1500ms"),
             "the glow travels a third faster"),
    Mutation("direction", 3, _reverse, "the glow travels the other way"),
    Mutation("easing", 3, _ease, "the shimmer is not linear"),
    Mutation("repeat", 3, _hold_phase, "the gradient tile is not repeated"),
)


class PlaceholderComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for v, (cls, inner, style) in VARIANTS.items():
            out.append(Specimen(id=f"placeholder-{v}", variant=v, tag="div", classes=cls,
                                inner_html=inner, text="", states=("default",),
                                attrs={"style": style} if style else {}))
        return out

    def probe_points_for(self, specimen_id, img, style):
        """A vertical profile (every row, at the left and right edge) and one pixel on each
        side of every painted box's left and right edge. A pixel the gradient shows through is
        probed only on a column where Chromium's gradient dither cannot change it (see
        ``placeholder.dither_safe``); a flat pixel (white, dark, the page) anywhere."""
        from fomantic_qt import placeholder
        w, h = img.size
        v = specimen_id.removeprefix("placeholder-")
        layers = _layers(v)
        inverted = "inverted" in VARIANTS[v][0].split()
        safe = placeholder.dither_safe(w, inverted, _position(style))

        def flat(x, y):
            for y0, lay in layers:
                if 0 <= y - y0 < lay.height and x < lay.width:
                    return any(r.rect.contains(x, y - y0) for r in lay.rects)
            return True       # the page between the stacked placeholders

        def usable(x, y):
            return 0 <= x < w and 0 <= y < h and (flat(x, y) or safe[x])

        def nearest(x, y, step):
            """The closest usable column from ``x`` going ``step`` ways (then the other)."""
            for dx in range(0, w):
                for sign in (step, -step):
                    if usable(x + sign * dx, y):
                        return x + sign * dx
            return None

        pts = {}
        for y in range(h):
            for name, x0, step in (("left", 2, 1), ("right", w - 3, -1)):
                x = nearest(x0, y, step)
                if x is not None:
                    pts[f"{name}-{y}"] = (x, y)
        # the gradient's shape: a row where the whole width shows it, probed every 16 px
        for y in range(h):
            if all(not flat(x, y) for x in range(0, w, 7)):
                for x0 in range(0, w, 16):
                    for dx in range(0, 8):
                        if usable(x0 + dx, y):
                            pts[f"shape-{x0}"] = (x0 + dx, y)
                            break
                break
        for li, (y0, lay) in enumerate(layers):
            for i, r in enumerate(lay.rects):
                ym = int(y0 + r.rect.y() + r.rect.height() / 2)
                x0, x1 = int(r.rect.x()), int(r.rect.x() + r.rect.width())
                for k, x in enumerate((x0 - 1, x0, x1 - 1, x1)):
                    if usable(x, ym):
                        pts[f"{r.kind}-{li}.{i}-edge{k}"] = (x, ym)
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("placeholder probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.placeholder import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _build_widget(specimen, parent)

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return widget.all_animations()

    def qt_declared_transitions(self, widget):
        return []   # placeholder.css declares no transition: the shimmer is an animation

    def qt_frame_parts(self, widget):
        return {"shimmer": {"backgroundPositionX": f"{widget.placeholder.position_x():g}px"}}

    def qt_activated(self, widget):
        return widget.activated


def _build_widget(specimen, parent):
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import QWidget

    from fomantic_qt import placeholder

    cls, _, style = VARIANTS[specimen.variant]
    nodes = parse(specimen.inner_html)
    mw = float(style.split(":")[1].strip().removesuffix("px")) if style else None

    class _Scene(QWidget):
        """The specimen: one placeholder, or (the stack) a wrapper holding three."""
        activated = Signal()   # a placeholder has no activation; never emitted (no tier 4)

        def __init__(self):
            super().__init__(parent)
            self.nodes = nodes
            self.stack: list = []
            self.placeholder = None
            if specimen.variant == STACK:
                gap = placeholder.em_len("consecutivePlaceholderSpacing")
                y = 0.0
                for k, n in enumerate(nodes):   # `.ui.placeholder + .ui.placeholder`
                    ph = placeholder.Placeholder(n.children, available_width=AVAIL, parent=self,
                                                 delay_ms=_delay_ms(k))
                    ph.move(0, round(y))
                    self.stack.append(ph)
                    y += ph.height() + gap
                self.resize(AVAIL, round(y - gap))
            else:
                self.placeholder = placeholder.Placeholder(
                    nodes, fluid="fluid" in cls.split(), inverted="inverted" in cls.split(),
                    available_width=AVAIL, max_width=mw, parent=self)
                self.resize(self.placeholder.size())

        def phs(self):
            return self.stack or [self.placeholder]

        def all_animations(self):
            return [a for ph in self.phs() for a in ph.animations()]

    return _Scene()


def _delay_ms(k: int) -> float:
    """`.ui.placeholder + ... + .ui.placeholder`: k times the interval."""
    from fomantic_qt import placeholder
    from fomantic_qt._css import ms
    return k * ms(placeholder.TOKENS["placeholderAnimationInterval"])


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


TEXT = "rgba(0, 0, 0, 0.87)"
CLEAR = "rgba(0, 0, 0, 0)"


def _animation_style(ph) -> dict:
    """The root's declared animation values, as a browser computes them."""
    from fomantic_qt import placeholder
    from fomantic_qt._css import fmt_px
    ms_ = placeholder.ms(placeholder.TOKENS["placeholderLoadingAnimationDuration"])
    pos = ph.position_x()
    return {
        "animationName": "placeholderShimmer", "animationDuration": f"{ms_ / 1000:g}s",
        "animationTimingFunction": "linear", "animationIterationCount": "infinite",
        "animationDelay": f"{ph.delay_ms / 1000:g}s",
        "backgroundImage": (placeholder.INVERTED_GRADIENT if ph.inverted
                            else placeholder.GRADIENT),
        "backgroundSize": f"{placeholder.TOKENS['placeholderLoadingGradientWidth']} 100%",
        "backgroundPositionX": "0%" if pos is None else fmt_px(pos),
    }


def _surface_css(inverted: bool) -> str:
    from fomantic_qt import placeholder
    from fomantic_qt._css import css_colour
    return css_colour(placeholder.surface(inverted))


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import placeholder
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import fmt_px

    parts: dict = {}
    phs = widget.phs()
    # the nodes the parts' selectors search: a placeholder's content, or the stack's three
    # placeholders (whose first paragraph, lines ... the selectors find too)
    owner = {}     # id(node) -> the placeholder widget laying it out
    for ph in phs:
        for n, _, _ in _walk(ph.nodes):
            owner[id(n)] = ph
    for name, (node, pseudo) in part_map(widget.nodes).items():
        ph = owner.get(id(node))
        if ph is None:
            continue
        rect = ph.layout_now().elements.get((id(node), pseudo))
        if rect is None:
            continue
        off = ph.pos() if widget.stack else None
        parts[name] = _part(node, pseudo, rect, ph, off)
    if widget.stack:
        gap = placeholder.em_len("consecutivePlaceholderSpacing")
        for k, ph in enumerate(widget.stack):
            parts[f"ph{k + 1}"] = {"rect": _rect(ph.geometry()), "style": plain_part({
                "color": TEXT, "backgroundColor": _surface_css(False),
                "height": fmt_px(ph.height()), "marginTop": fmt_px(0.0 if k == 0 else gap),
                "marginBottom": "0px", "marginLeft": "0px",
                "maxWidth": fmt_px(placeholder.em_len("placeholderMaxWidth")),
                **_animation_style(ph)})}
        parts["shimmer"] = {"rect": {"x": 0, "y": 0, "width": widget.width(),
                                     "height": widget.height()},
                            "style": plain_part({"color": TEXT, "backgroundPositionX": "0%"})}
        style = {**Box(background=QColor(0, 0, 0, 0), color=placeholder.colour("#000000"),
                       font_px=14.0).css(),
                 "color": TEXT, "maxWidth": "none", "overflow": "visible", "marginTop": "0px",
                 "animationName": "none", "animationDuration": "0s",
                 "animationTimingFunction": "ease", "animationIterationCount": "1",
                 "animationDelay": "0s", "backgroundImage": "none",
                 "backgroundSize": "auto", "backgroundPositionX": "0%"}
        return {"style": style, "parts": parts}
    ph = widget.placeholder
    anim = _animation_style(ph)
    parts["shimmer"] = {"rect": {"x": 0, "y": 0, "width": widget.width(),
                                 "height": widget.height()}, "style": plain_part({
        "color": TEXT, "backgroundColor": _surface_css(ph.inverted),
        "backgroundImage": anim["backgroundImage"],
        "backgroundPositionX": anim["backgroundPositionX"]})}
    max_width = ("none" if ph.fluid else fmt_px(
        ph.max_width if ph.max_width is not None else placeholder.em_len("placeholderMaxWidth")))
    style = {**Box(background=placeholder.surface(ph.inverted),
                   color=placeholder.colour("#000000"), font_px=14.0).css(),
             "color": TEXT, "maxWidth": max_width, "overflow": "hidden", "marginTop": "0px",
             **anim}
    return {"style": style, "parts": parts}


def _part(node, pseudo, rect, ph, offset):
    """One part: its rect (None for a pseudo-element a browser cannot measure) and style."""
    from fomantic_qt import placeholder
    from fomantic_qt._box import plain_part
    from fomantic_qt._css import fmt_px

    surface = _surface_css(ph.inverted)
    r = rect.translated(offset.x(), offset.y()) if offset is not None else rect
    if pseudo in ("line-before", "line-after"):
        return {"rect": _rect(r), "style": plain_part({"color": TEXT, "backgroundColor": surface})}
    if pseudo in ("before", "after"):
        # `.ui.placeholder > ::before` (a spacer of a root child) and `.image.header::after`
        painted = pseudo == "after" or any(n is node for n in ph.nodes)
        extra = ({"marginLeft": fmt_px(placeholder.em_len("placeholderImageWidth"))}
                 if pseudo == "after" else {})
        return {"style": plain_part({
            "color": TEXT, "backgroundColor": surface if painted else CLEAR, "display": "block",
            "width": fmt_px(rect.width()), "height": fmt_px(rect.height()), **extra})}
    return {"rect": _rect(r), "style": plain_part({
        "color": TEXT, "backgroundColor": surface if node.has("line") else CLEAR,
        **_declared_box(node, rect, ph)})}


def _declared_box(node, rect, ph) -> dict:
    """Height and margins of an element, as its computed style reports them."""
    from fomantic_qt import placeholder
    from fomantic_qt._css import fmt_px
    d = {"height": fmt_px(rect.height()), "marginTop": "0px", "marginBottom": "0px",
         "marginLeft": "0px"}
    if node.has("line"):
        parent = _parent_of(node, ph.nodes)
        index = next(i for i, s in enumerate(parent.children if parent else ph.nodes)
                     if s is node)
        m = placeholder.em_len("placeholderHeaderLineHeight"
                               if _within(node, ph.nodes, "header") else "placeholderLineHeight")
        d["marginBottom"] = fmt_px(m)
        d["marginTop"] = fmt_px(m if index > 0 else 0.0)
        if _within(node, ph.nodes, "image", "header"):
            d["marginLeft"] = fmt_px(placeholder.em_len("placeholderImageWidth"))
    if node.has("image") and not node.has("header"):
        pad = node.has("square") or node.has("rectangular")
        d["paddingTop"] = fmt_px(rect.height() if pad else 0.0)
        # `height: 0` with a percentage `padding-top`: a border-box's used (and so computed)
        # height is its padding
    return d


def _parent_of(node, nodes):
    for n, _, _ in _walk(nodes):
        if any(c is node for c in n.children):
            return n
    return None


def _within(node, nodes, *classes) -> bool:
    p = _parent_of(node, nodes)
    while p is not None:
        if p.has(*classes):
            return True
        p = _parent_of(p, nodes)
    return False



COMPONENT = PlaceholderComponent(
    name="placeholder",
    fomantic_type="element",
    fomantic_name="placeholder",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "placeholder"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    transitions=tuple(TransitionSample(f"placeholder-{v}", "default", FRACTIONS)
                      for v in SAMPLED),
    timing_specimen=f"placeholder-{SAMPLED[0]}",
    mutations=MUTATIONS,
)

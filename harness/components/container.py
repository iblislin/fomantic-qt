# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.container`: the plain container, `fluid`, `wide`,
`text container` and the `left` / `center` / `right aligned` and `justified`
text containers, each around one paragraph.

Own markup (the markup policy in harness.component): `<div class="ui ...
container"><p>...</p></div>`, the paragraph holding a `<span>` around its third
word. A container paints nothing of its own, so what is compared is its used
width and centring margins (declared, exact), its box and the paragraph's and
the marker word's rects (+-1 px: the word's x is where the alignment puts it,
and where `justified` stretches the line's spaces) and the declared text
properties.

The page is 1401 px wide, a "large monitor" in container.css's four media
queries; the gallery has one viewport, so the other three breakpoints (and the
mobile `margin: 1em` gutters) have no comparison and are proposed as n/a to the
user. A paragraph of 14 / 16 px Latin text holds no fully covered pixel (a stem
is 1.2 px wide), so the pixel probes are blank-corner checks only; the painted
text is judged by the rects and by the report's side-by-side images.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

from fomantic_qt.container import MARKER_WORD

# Five lines in a 700 px text container, the first one 117 px short of full: the long word
# makes the alignments (and the stretch of `justified`) move the marker word by tens of px.
WORDS = ("The quick brown fox jumps over the lazy dog while a calm wind carries the scent "
         "of rain across the quiet valley. Nobody on the road looked up, and the lanterns "
         "kept burning until the morning came. Far beyond the last fence the hills rose "
         "slowly out of the mist, and the river kept its own counsel. Nothing else moved "
         "before dawn, and the village slept on under the slow grey sky until the first "
         "bell was rung.").split(" ")
WORDS.insert(17, "uncharacteristically")
TEXT = " ".join(WORDS)
PARAGRAPH = "<p>" + " ".join(f"<span>{w}</span>" if i == MARKER_WORD else w
                             for i, w in enumerate(WORDS)) + "</p>"
CELL_PX = 130
TEXT_CONTAINER_MAX = 700.0   # px: the width of every text container
STRIP_PX = 40                # the blank strips probed: the first line is >= 58 px from each edge
FIRST_LINE_PX = 22           # rows of the first line (a 16 px paragraph's line is 22.86 px)
VIEWPORT_W = 1401
PAGE_PAD = 16
CELL_W = VIEWPORT_W - 2 * PAGE_PAD

# variant -> (class list, Container kwargs)
VARIANTS: dict[str, tuple[str, dict]] = {
    "plain": ("ui container", {}),
    "fluid": ("ui fluid container", {"fluid": True}),
    "wide": ("ui wide container", {"wide": True}),
    "text": ("ui text container", {"text_container": True}),
    "left": ("ui left aligned text container", {"text_container": True, "align": "left"}),
    "center": ("ui center aligned text container", {"text_container": True, "align": "center"}),
    "right": ("ui right aligned text container", {"text_container": True, "align": "right"}),
    "justified": ("ui justified text container", {"text_container": True, "align": "justified"}),
}
MARKUP = "\n".join(f'<div class="{cls}">{PARAGRAPH}</div>' for cls, _ in VARIANTS.values())
WANTED = {v: cls for v, (cls, _) in VARIANTS.items()}

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("wideRatio", "number"),
    TokenSpec("mobileGutter", "length"),
    *(TokenSpec(n, "length") for n in (
        "tabletBreakpoint", "computerBreakpoint", "largeMonitorBreakpoint",
        "largestMobileScreen", "largestTabletScreen", "largestSmallMonitor", "scrollbarWidth",
        "tabletMinimumGutter", "tabletWidth", "tabletWideWidth",
        "computerMinimumGutter", "computerWidth", "computerWideWidth",
        "largeMonitorMinimumGutter", "largeMonitorWidth", "largeMonitorWideWidth",
        "textWidth", "textSize")),
    TokenSpec("textLineHeight", "number"),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import container
        old = container.TOKENS[name]
        container.TOKENS[name] = value
        return f"container.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _centre_as_left() -> str:
    """A cascade bug: `center aligned` lays the text out left aligned (the declared
    `text-align` is still right, so only the marker word's rect sees it)."""
    from fomantic_qt import container
    original = container.layout

    def layout(style, text, align=None):
        return original(style, text, None if align == "center" else align)
    container.layout = layout
    return "layout: a `center aligned` paragraph is laid out left aligned"


def _justified_unstretched() -> str:
    """A layout bug: `justified` keeps the natural spaces."""
    from fomantic_qt import container
    original = container.layout

    def layout(style, text, align=None):
        return original(style, text, None if align == "justified" else align)
    container.layout = layout
    return "layout: a `justified` paragraph is laid out left aligned"


def _fluid_keeps_gutter() -> str:
    """A cascade bug: `fluid` keeps the centring margins of a plain container."""
    from fomantic_qt import container
    original = container.resolve

    def resolve(fluid=False, *a, **kw):
        s = original(False, *a, **kw)
        if fluid:
            s.width = 1369.0 - 2 * s.margin_left
        return s
    container.resolve = resolve
    return "resolve: a `fluid` container is as wide as the large-monitor one"


def _paint_left() -> str:
    """Paint-only bug: every line is painted at the box's left edge, whatever the layout
    (and so the declared values and the marker word's rect) say."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter

    from fomantic_qt import container
    from fomantic_qt._box import font
    from fomantic_qt.text import inline_box

    def paint(self, event) -> None:
        import math
        s = self.style_now()
        lay = self.layout_now()
        asc, desc = inline_box(s.font_px)
        p = QPainter(self)
        p.setFont(font(s.font_px, 400))
        p.setPen(s.color)
        base = math.floor((lay.line_height - (asc + desc)) / 2) + asc
        for i, line in enumerate(lay.lines):
            p.drawText(QPointF(lay.box.x(), lay.box.y() + i * lay.line_height + base), line)
        p.end()
    container.Container.paintEvent = paint
    return "Container.paintEvent: every line is painted left aligned"


MUTATIONS = (
    Mutation("token-width", 1, _token("largeMonitorWidth", "1128px")),
    Mutation("width", 2, _token("largeMonitorWidth", "1100px"),
             "the container is 27 px narrower and its margins 13.5 px wider"),
    Mutation("text-width", 2, _token("textWidth", "650px"),
             "the text container is 50 px narrower: it wraps differently"),
    Mutation("line-height", 2, _token("lineHeight", "1.5em"),
             "taller lines: only the heights see it"),
    Mutation("wide-ratio", 2, _token("largeMonitorWideWidth", "1300px")),
    Mutation("cascade-fluid", 2, _fluid_keeps_gutter, "a cascade bug no token reveals"),
    Mutation("align-center", 2, _centre_as_left,
             "the declared text-align is unchanged: only the marker word's rect sees it"),
    Mutation("justify", 2, _justified_unstretched,
             "the declared text-align is unchanged: only the marker word's rect sees it"),
    Mutation("paint-left", 2, _paint_left,
             "declared values and rects are right: only the blank-strip probes see it"),
)


def _darkest(img, box):
    """(x, y) of the pixel farthest from white in ``box`` (left, top, right, bottom)."""
    left, top, right, bottom = box
    best, at = -1, (left, top)
    for y in range(top, bottom):
        for x in range(left, right):
            d = sum(255 - c for c in img.getpixel((x, y)))
            if d > best:
                best, at = d, (x, y)
    return at


class ContainerComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"container-{v}", variant=v, tag="div", classes=cls,
                         inner_html=PARAGRAPH, text=TEXT, states=("default",))
                for v, (cls, _) in VARIANTS.items()]

    def probe_points(self, img, style):
        """The four corners of the box: blank in every variant (the text starts below
        the first line's half-leading and ends above the last line's descent). In a
        text container, whose first line is 117 px short of full, the strip a line's
        alignment leaves empty on the first line's mid row: the right strip of a left
        aligned paragraph, the left strip of a right aligned one and both of a centred
        one. Each strip is probed at its darkest pixel (per side, from its own image), so
        any ink at all in it is seen: a paragraph painted anywhere else than the browser
        puts it makes a pixel dark that the browser leaves white."""
        w, h = img.size
        pts = {"top-left": (0, 0), "top-right": (w - 1, 0),
               "bottom-left": (0, h - 1), "bottom-right": (w - 1, h - 1)}
        if float(style["width"][:-2]) <= TEXT_CONTAINER_MAX:
            align = style["textAlign"]
            if align in ("start", "left", "center"):
                pts["blank-right-strip"] = _darkest(img, (w - STRIP_PX, 0, w, FIRST_LINE_PX))
            if align in ("center", "right"):
                pts["blank-left-strip"] = _darkest(img, (0, 0, STRIP_PX, FIRST_LINE_PX))
        return pts

    def qt_tokens(self):
        from fomantic_qt.container import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.container import Container
        w = Container(specimen.text, available_width=CELL_W, viewport_width=VIEWPORT_W,
                      parent=parent, **VARIANTS[specimen.variant][1])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from PySide6.QtGui import QColor

        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        s = widget.style_now()
        lay = widget.layout_now()
        style = {**Box(background=QColor(0, 0, 0, 0), color=s.color, font_px=s.font_px,
                       font_weight=400).css(),
                 "width": fmt_px(s.width), "maxWidth": s.max_width,
                 "marginLeft": fmt_px(s.margin_left), "marginRight": fmt_px(s.margin_right),
                 "marginTop": "0px", "marginBottom": "0px", "textAlign": s.text_align,
                 "hyphens": s.hyphens, "display": "block", "lineHeight": fmt_px(s.line_height)}
        text = css_colour(s.color)
        parts = {
            "para": {"rect": rect(lay.paragraph), "style": plain_part({
                "color": text, "fontSize": fmt_px(s.font_px), "fontWeight": "400",
                "lineHeight": fmt_px(s.p_line_height), "marginTop": "0px",
                "marginBottom": "0px", "textAlign": s.text_align})},
            "word": {"rect": rect(lay.word), "style": plain_part({
                "color": text, "fontSize": fmt_px(s.font_px), "fontWeight": "400"})},
        }
        return {"style": style, "parts": parts, "box": widget.box_dict()}


COMPONENT = ContainerComponent(
    name="container",
    fomantic_type="element",
    fomantic_name="container",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "container"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL_PX * len(VARIANTS)),
    cell_px=CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("para", "p", declared=("fontSize", "fontWeight", "lineHeight", "marginTop",
                                       "marginBottom", "textAlign")),
           Part("word", "p span", declared=("fontSize", "fontWeight"))),
    declared_extra=("width", "maxWidth", "marginLeft", "marginRight", "marginTop",
                    "marginBottom", "textAlign", "hyphens", "display", "lineHeight"),
    mutations=MUTATIONS,
)

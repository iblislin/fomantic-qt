# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.segment`: default, basic, raised, stacked, padded,
vertical, `top attached` and `bottom attached`.

Own markup (harness.component's markup policy): one `div` per variant with
one line of text. Every gallery segment is its cell's only child, so the
vertical segment is the `:first-child` case (no top border); the Qt widget is
built with ``first=True`` to match, since a widget cannot see its siblings. The
same holds for the attached segments: no previous sibling, so a bottom attached
segment keeps its top border here (``follows_attached`` is unit-tested).

The bottom attached segment holds a child instead of text (an empty block 30 px
tall), which is what the Qt widget's ``content_layout`` is for; its height is
the borders, the padding and that child.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

OUTSET = 18  # px of paint outside the box: raised's blurred shadow reaches ~17 px
TEXT = "Segment"
VARIANTS = {"default": "ui segment", "basic": "ui basic segment",
            "raised": "ui raised segment", "stacked": "ui stacked segment",
            "padded": "ui padded segment", "vertical": "ui vertical segment",
            "top-attached": "ui top attached segment",
            "bottom-attached": "ui bottom attached segment"}
ATTACHED = {"top-attached": "top", "bottom-attached": "bottom"}
CHILD_PX = 30      # the bottom attached segment's child block
CHILD = f'<div style="height: {CHILD_PX}px"></div>'
MARKUP = "\n".join(
    f'<div class="{cls}">{CHILD if v == "bottom-attached" else TEXT}</div>'
    for v, cls in VARIANTS.items())
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))
# the root's other corners (a bottom attached segment rounds the bottom ones) and its
# horizontal margins (an attached segment's `margin: 0 -1px`)
EXTRA = BORDERS + ("borderTopRightRadius", "borderBottomRightRadius", "borderBottomLeftRadius",
                   "marginLeft", "marginRight")
VIEWPORT_W = 400
PAGE_PAD = 24  # > OUTSET, so the captured outset stays inside the page

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("fontSize", "length"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("background", "colour"),
    TokenSpec("borderWidth", "length"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("boxShadow", "shadow"),
    TokenSpec("verticalPadding", "length"),
    TokenSpec("horizontalPadding", "length"),
    TokenSpec("borderRadius", "length"),
    TokenSpec("raisedBoxShadow", "shadow"),
    TokenSpec("stackedHeight", "length"),
    TokenSpec("stackedPageBackground", "colour"),
    TokenSpec("stackedPadding", "length"),
    TokenSpec("stackedBorderColor", "colour"),
    TokenSpec("paddedSegmentPadding", "length"),
    TokenSpec("solidBorderColor", "colour"),
    TokenSpec("attachedBottomBoxShadow", "shadow"),
    TokenSpec("attachedHorizontalOffset", "length"),
    # `ui placeholder segment`, compared by the `segment-placeholder` component
    TokenSpec("placeholderBackground", "colour"),
    TokenSpec("placeholderBorderColor", "colour"),
    TokenSpec("placeholderBoxShadow", "shadow"),
    TokenSpec("placeholderMinHeight", "length"),
    TokenSpec("placeholderContentMaxWidth", "length"),
    TokenSpec("placeholderContentInlineButtonMargin", "text"),
)


def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import segment
        old = segment.TOKENS[name]
        segment.TOKENS[name] = value
        return f"segment.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _stacked_offset() -> str:
    from fomantic_qt import segment
    segment._STACKED_OFFSET = 1.0
    return "segment._STACKED_OFFSET: 3 -> 1 (the stacked page hangs 2px too high)"


def _vertical_keeps_radius() -> str:
    from fomantic_qt import segment
    original = segment.resolve

    def resolve(variant="default", first=True, *args):
        s = original(variant, first, *args)
        if variant == "vertical":
            s.box.radius = segment.px(segment.TOKENS["borderRadius"])
        return s
    segment.resolve = resolve
    return "resolve: vertical keeps the segment radius (cascade bug)"


def _bottom_attached_rounds_the_top() -> str:
    from fomantic_qt import segment
    original = segment.resolve

    def resolve(variant="default", first=True, attached=None, follows_attached=False):
        s = original(variant, first, attached, follows_attached)
        if attached == "bottom":
            r = segment.px(segment.TOKENS["borderRadius"])
            s.box.radius = (r, r, r, r)
        return s
    segment.resolve = resolve
    return "resolve: a bottom attached segment keeps all four rounded corners"


def _child_layout_ignores_the_padding() -> str:
    from fomantic_qt import segment
    original = segment.Segment.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        m = self.content_layout.contentsMargins()
        self.content_layout.setContentsMargins(m.left(), m.top(), m.right(), m.bottom() - 6)
    segment.Segment.__init__ = init
    return "Segment: the child layout's bottom margin is 6 px short of the padding"


MUTATIONS = (
    Mutation("token-colour", 1, _token("borderColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("padding", 2, _token("horizontalPadding", "15px")),
    Mutation("shadow-blur", 2, _token(
        "raisedBoxShadow",
        "0px 2px 4px 0px rgba(34, 36, 38, 0.12), 0px 2px 12px 0px rgba(34, 36, 38, 0.15)")),
    Mutation("stacked-page", 2, _stacked_offset),
    Mutation("cascade", 2, _vertical_keeps_radius),
    Mutation("attached-radius", 2, _bottom_attached_rounds_the_top),
    Mutation("attached-border", 1, _token("solidBorderColor", "#d4d4d6")),
    Mutation("child-layout-margin", 2, _child_layout_ignores_the_padding),
)


class SegmentComponent(Component):
    def specimens(self) -> list[Specimen]:
        found = self.extract()
        return [Specimen(id=f"segment-{v}", variant=v, tag=el.tag, classes=self.wanted[v],
                         inner_html=el.inner_html, text=el.text, states=("default",))
                for v, el in found.items()]

    def probe_points(self, img, style):
        """Padding background, left edge, and two points below the bottom edge
        (outer shadow; the stacked page)."""
        from harness.values import parse_px
        o = OUTSET
        w, h = img.size[0] - 2 * o, img.size[1] - 2 * o
        # Top padding area: a vertical segment has no horizontal padding, so
        # its text starts at the left edge.
        bt = parse_px(style["borderTopWidth"])
        pt = parse_px(style["paddingTop"])
        return {"background": (o + w // 2, o + int(bt + pt / 2)),
                "edge-left": (o, o + h // 2),
                "below-1": (o + w // 2, o + h + 1),
                "below-6": (o + w // 2, o + h + 6)}

    def probe_points_for(self, specimen_id, img, style):
        """An attached segment rounds one end only: the corner pixels of both ends tell the
        round end (the page shows through) from the square one (border colour)."""
        points = self.probe_points(img, style)
        if specimen_id.removeprefix("segment-") in ATTACHED:
            o = OUTSET
            w, h = img.size[0] - 2 * o, img.size[1] - 2 * o
            # A round end's corner pixel lies wholly outside the arc (radius 4). Chromium
            # paints the corner pixel of a SQUARE end next to a round one at 75 % coverage,
            # so there the probe is one pixel in: a whole border pixel.
            top_round = ATTACHED[specimen_id.removeprefix("segment-")] == "top"
            ty, by = (o, o + h - 1)
            tl, tr = ((o, o + w - 1) if top_round else (o + 1, o + w - 2))
            bl, br = ((o + 1, o + w - 2) if top_round else (o, o + w - 1))
            points.update({"corner-top-left": (tl, ty), "corner-top-right": (tr, ty),
                           "corner-bottom-left": (bl, by), "corner-bottom-right": (br, by)})
        return points

    def qt_tokens(self):
        from fomantic_qt.segment import TOKENS
        return TOKENS

    def qt_build(self, specimen, parent):
        from fomantic_qt.segment import Segment
        attached = ATTACHED.get(specimen.variant)
        # an attached segment is `calc(100% + 2px)` wide: its container's width and a border
        # on each side
        width = VIEWPORT_W - 2 * PAGE_PAD + (2 if attached else 0)
        w = Segment("" if specimen.variant == "bottom-attached" else specimen.text,
                    "default" if attached else specimen.variant, width=width, first=True,
                    parent=parent, attached=attached)
        if specimen.variant == "bottom-attached":
            from PySide6.QtWidgets import QWidget
            child = QWidget()
            child.setFixedHeight(CHILD_PX)
            w.content_layout.addWidget(child)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        s = widget.style_now()
        parts = {}
        if s.page is not None:
            pr = widget.page_rect()
            pg = s.page
            parts["page"] = {"style": plain_part({
                "color": css_colour(s.box.color), "backgroundColor": css_colour(pg.background),
                "borderTopWidth": fmt_px(pg.border_width),
                "borderTopColor": css_colour(pg.border_color),
                "bottom": fmt_px(-pg.offset),
                "width": fmt_px(pr.width()), "height": fmt_px(pr.height())})}
        from fomantic_qt._box import radii
        tl, tr, br, bl = radii(s.box.radius)
        extra = {"borderTopRightRadius": fmt_px(tr), "borderBottomRightRadius": fmt_px(br),
                 "borderBottomLeftRadius": fmt_px(bl),
                 "marginLeft": fmt_px(-s.overhang), "marginRight": fmt_px(-s.overhang)}
        return {"style": {**s.box.css(), **s.box.border_css(), **extra}, "parts": parts,
                "box": widget.box_dict()}


COMPONENT = SegmentComponent(
    name="segment",
    fomantic_type="element",
    fomantic_name="segment",
    markup=MARKUP,
    wanted=VARIANTS,
    css=("reset", "site", "segment"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 90 * len(VARIANTS)),
    cell_px=90,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("page", "", pseudo="::after",
                declared=("borderTopWidth", "borderTopColor", "bottom"),
                measured=("width", "height")),),
    declared_extra=EXTRA,
    capture_outset=OUTSET,
    mutations=MUTATIONS,
)

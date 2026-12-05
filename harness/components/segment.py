# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.segment`: default, basic, raised, stacked, padded,
vertical.

Own markup (harness.component's markup policy): one `div` per variant with
one line of text. Every gallery segment is its cell's only child, so the
vertical segment is the `:first-child` case (no top border); the Qt widget is
built with ``first=True`` to match, since a widget cannot see its siblings.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

OUTSET = 18  # px of paint outside the box: raised's blurred shadow reaches ~17 px
TEXT = "Segment"
VARIANTS = {"default": "ui segment", "basic": "ui basic segment",
            "raised": "ui raised segment", "stacked": "ui stacked segment",
            "padded": "ui padded segment", "vertical": "ui vertical segment"}
MARKUP = "\n".join(f'<div class="{cls}">{TEXT}</div>' for cls in VARIANTS.values())
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))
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

    def resolve(variant="default", first=True):
        s = original(variant, first)
        if variant == "vertical":
            s.box.radius = segment.px(segment.TOKENS["borderRadius"])
        return s
    segment.resolve = resolve
    return "resolve: vertical keeps the segment radius (cascade bug)"


MUTATIONS = (
    Mutation("token-colour", 1, _token("borderColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("padding", 2, _token("horizontalPadding", "15px")),
    Mutation("shadow-blur", 2, _token(
        "raisedBoxShadow",
        "0px 2px 4px 0px rgba(34, 36, 38, 0.12), 0px 2px 12px 0px rgba(34, 36, 38, 0.15)")),
    Mutation("stacked-page", 2, _stacked_offset),
    Mutation("cascade", 2, _vertical_keeps_radius),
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

    def qt_tokens(self):
        from fomantic_qt.segment import TOKENS
        return TOKENS

    def qt_build(self, specimen, parent):
        from fomantic_qt.segment import Segment
        w = Segment(specimen.text, specimen.variant,
                    width=VIEWPORT_W - 2 * PAGE_PAD, first=True, parent=parent)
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
        return {"style": {**s.box.css(), **s.box.border_css()}, "parts": parts,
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
    declared_extra=BORDERS,
    capture_outset=OUTSET,
    mutations=MUTATIONS,
)

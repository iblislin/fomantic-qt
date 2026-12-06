# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.rail`: a left and a right rail positioned against a `ui segment`:
the default (outside, `2rem` away), `internal`, `dividing`, `close` and `very close`,
`attached` and the sizes (which scale the em gaps).

Own markup (the markup policy in harness.component): a plain block (padding `8px 352px`, which
leaves room for rails 300 px wide and 28 px away on both sides of a 216 px segment; none for
the internal ones) holding the
`ui segment` that is the rails' containing block; each rail holds a `ui segment` with a word
(what Fomantic's examples put in a rail). The root is that block, so the capture takes in both
rails; every box is a part: ``seg`` (the container), ``rail<n>`` and ``in<n>`` (the segment
inside the n-th rail).

Compared: the root; every part's rect (the rails' boxes are what the component is about), and
for a rail its width, height, margins, padding and rules; the segments' paint (border, shadow
and background) and pixel probes on every segment's borders and shadow edge, the dividing
rules and the darkest pixel of every text.
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec
from harness.components._ink import probe_flags, run_probes

VIEWPORT_W = 1000
PAGE_PAD = 40
CELL = 76
WIDTH = VIEWPORT_W - 2 * PAGE_PAD     # 920: the root block's width
# The block's padding (top, right, bottom, left): room for the outside rails (the widest, a
# massive close one, reaches 349 px from the segment) and, for the internal ones, none: they
# sit inside a segment wide enough for two 300 px columns that do not overlap.
PAD = (8.0, 352.0, 8.0, 352.0)
PAD_INTERNAL = (8.0, 0.0, 8.0, 0.0)


def pad_of(name: str) -> tuple[float, float, float, float]:
    return PAD_INTERNAL if name.startswith("internal") else PAD


def _specs(name: str):
    from fomantic_qt.rail import RailSpec
    L, R = "Left", "Right"
    if name == "default":
        return [RailSpec("left", L), RailSpec("right", R)]
    if name == "internal":
        return [RailSpec("left", L, internal=True), RailSpec("right", R, internal=True)]
    if name == "dividing":
        return [RailSpec("left", L, dividing=True), RailSpec("right", R, dividing=True)]
    if name == "close":
        return [RailSpec("left", L, close=True), RailSpec("right", R, close=True,
                                                          very_close=True)]
    if name == "attached":
        return [RailSpec("left", L, attached=True), RailSpec("right", R, attached=True)]
    if name == "sizes":
        return [RailSpec("left", L, close=True, size="massive"),
                RailSpec("right", R, close=True, very_close=True, size="mini")]
    if name == "close-dividing":
        return [RailSpec("left", L, close=True, dividing=True),
                RailSpec("right", R, close=True, very_close=True, dividing=True)]
    if name == "internal-dividing":
        return [RailSpec("left", L, internal=True, dividing=True),
                RailSpec("right", R, internal=True, dividing=True)]
    raise KeyError(name)


VARIANTS = ("default", "internal", "dividing", "close", "attached", "sizes", "internal-dividing",
            "close-dividing")


def rail_classes(spec) -> str:
    words = ["ui"]
    if spec.size:
        words.append(spec.size)
    if spec.very_close:
        words.append("very")
    if spec.close:
        words.append("close")
    if spec.attached:
        words.append("attached")
    if spec.dividing:
        words.append("dividing")
    if spec.internal:
        words.append("internal")
    words += [spec.side, "rail"]
    return " ".join(words)


def inner_html(name: str) -> str:
    rails = " ".join(f'<div class="{rail_classes(s)}"><div class="ui segment">{s.text}</div>'
                     f'</div>' for s in _specs(name))
    return f'<div class="ui segment">Segment {rails}</div>'


MARKUP = "\n".join(f"<div>{inner_html(v)}</div>" for v in VARIANTS)


def _token_specs() -> tuple[TokenSpec, ...]:
    from fomantic_qt.rail import TOKENS
    text = {"closeWidth", "veryCloseWidth", "dividingBorder"}
    out = []
    for name in TOKENS:
        if name in text:
            kind = "text"
        elif name == "borderColor":
            kind = "colour"
        elif name == "height":
            kind = "percent"
        else:
            kind = "length"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

RAIL_DECLARED = ("position", "fontSize", "width", "height", "marginLeft", "marginRight",
                 "paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth",
                 "borderLeftColor", "borderRightColor")
SEGMENT_DECLARED = ("position", "width")
ROOT_EXTRA = ("display",)


def _parts() -> tuple[Part, ...]:
    seg = ":scope > .ui.segment"
    out = [Part("seg", seg, declared=SEGMENT_DECLARED)]
    for k in (1, 2):
        rail = f"{seg} > .rail:nth-of-type({k})"
        out.append(Part(f"rail{k}", rail, declared=RAIL_DECLARED))
        out.append(Part(f"in{k}", f"{rail} > .ui.segment", declared=SEGMENT_DECLARED))
    return tuple(out)


PARTS = _parts()


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import rail
        old = rail.TOKENS[name]
        rail.TOKENS[name] = value
        return f"rail.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _internal_ignored() -> str:
    """A cascade bug no token reveals: `internal` is read as the outside rail."""
    from fomantic_qt import rail
    original = rail.resolve

    def resolve(spec):
        import dataclasses
        return original(dataclasses.replace(spec, internal=False))
    rail.resolve = resolve
    return "resolve: `internal` rails are positioned outside"


def _close_loses_to_dividing() -> str:
    """A cascade bug: `dividing` is applied after `close` (the rules are written the other way
    round), so a rail with both takes the dividing width and gap."""
    from fomantic_qt import rail
    original = rail.resolve

    def resolve(spec):
        import dataclasses
        s = original(spec)
        if spec.close and spec.dividing:
            s = original(dataclasses.replace(spec, close=False, very_close=False))
        return s
    rail.resolve = resolve
    return "resolve: a close dividing rail takes the dividing width"


def _em_gaps_ignore_size() -> str:
    """A cascade bug: the em gaps of `close` are taken from the page's 14 px, not the rail's
    own size."""
    from fomantic_qt import rail
    original = rail.length
    rail.length = lambda value, em=14.0, root=14.0: original(value, 14.0, root)
    return "rail.length: an em gap is 14 px-based whatever the rail's size"


def _rule_inside() -> str:
    """Paint-only bug: the dividing rule is drawn a pixel inside the rail's edge; declared
    borders and boxes are unchanged."""
    from fomantic_qt import rail
    original = rail.rule_rects

    def rule_rects(s, rect):
        return [r.translated(-1.0 if s.border[1] else 1.0, 0.0) for r in original(s, rect)]
    rail.rule_rects = rule_rects
    return "rail.rule_rects: the dividing rule is a pixel inside the rail's edge"


def _segment_in_rail_low() -> str:
    """Paint-only bug: the text of a rail's segment is drawn 1 px low."""
    from fomantic_qt import rail
    original = rail.paint_segment

    def paint_segment(p, rect, text):
        if text != "Segment":
            p.translate(0, 1)
            original(p, rect, text)
            p.translate(0, -1)
        else:
            original(p, rect, text)
    rail.paint_segment = paint_segment
    return "paint_segment: the text in a rail's segment is 1 px low"


MUTATIONS = (
    Mutation("token-colour", 1, _token("borderColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("token-width", 1, _token("dividingWidth", "303px")),
    Mutation("token-calc", 1, _token("closeWidth", "calc(300px + 2em)")),
    Mutation("gap", 2, _token("splitDistance", "2.5rem"),
             "every outside rail is 7 px further from the segment"),
    Mutation("width", 2, _token("width", "310px")),
    Mutation("dividing-gap", 2, _token("splitDividingDistance", "2rem")),
    Mutation("close-gap", 2, _token("splitCloseDistance", "1.5em")),
    Mutation("very-close-width", 2, _token("veryCloseWidth", "calc(300px + 1em)")),
    Mutation("internal", 2, _internal_ignored, "a cascade bug no token reveals"),
    Mutation("close-dividing", 2, _close_loses_to_dividing, "a cascade bug no token reveals"),
    Mutation("em-size", 2, _em_gaps_ignore_size, "a cascade bug no token reveals"),
    Mutation("paint-rule", 2, _rule_inside,
             "declared values and boxes are right: only the pixels at a rail's edge see it"),
    Mutation("paint-text", 2, _segment_in_rail_low,
             "boxes and declared values are right: only the baseline probes see it"),
)


def _scene_kwargs(v: str) -> dict:
    return {"specs": _specs(v), "text": "Segment", "width": float(WIDTH), "pad": pad_of(v)}


def _segment_rects(v: str):
    """[(snapped rect, text)] of the container segment and the segment in each rail, in the
    root's coordinates."""
    from fomantic_qt._snap import snap
    from fomantic_qt.rail import RailScene
    scene = RailScene(**_scene_kwargs(v))
    out = [(snap(scene.segment_rect), scene.text(), scene.segment_rect)]
    for spec, lay in zip(scene.specs, scene.layouts, strict=True):
        out.append((snap(lay.segment), spec.text, lay.segment))
    return scene, out


class RailComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"rail-{v}", variant=v, tag="div", classes="", inner_html=inner_html(v),
                         text="", states=("default",),
                         attrs={"style": "padding: 8px {}px".format(int(pad_of(v)[1]))})
                for v in VARIANTS]

    def probe_points_for(self, specimen_id, img, style):
        """Every segment's border midpoints, its bottom shadow edge and a pixel of its
        background, the dividing rules, and the darkest pixel of every text."""
        from fomantic_qt import rail as R
        from fomantic_qt._box import baseline, text_width
        v = specimen_id.removeprefix("rail-")
        scene, segs = _segment_rects(v)
        w, h = img.size
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        runs = []
        for k, (r, text, raw) in enumerate(segs):
            x0, y0 = int(r.left()), int(r.top())
            x1, y1 = int(r.right()), int(r.bottom())
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            pts[f"top-{k}"] = (cx, y0)
            pts[f"left-{k}"] = (x0, cy)
            pts[f"bottom-{k}"] = (cx, y1 - 1)
            pts[f"shadow-{k}"] = (cx, y1)
            pts[f"inside-{k}"] = (x0 + 6, y0 + 6)
            base = baseline(raw.y() + 1 + 14, 20, 14.0, 400)
            runs.append((14.0, text_width(text, 14.0, 400), raw.x() + 1 + 14, base,
                         probe_flags(14.0, 400)))
        for k, (spec, lay) in enumerate(zip(scene.specs, scene.layouts, strict=True)):
            s = R.resolve(spec)
            r = R.snap(lay.rect)
            cy = int(r.top() + r.height() / 2)
            if s.border[1]:
                pts[f"rule-{k}"] = (int(r.right()) - 1, cy)
            if s.border[0]:
                pts[f"rule-{k}"] = (int(r.left()), cy)
        pts.update(run_probes(img, runs))
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("rail probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.rail import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.rail import RailScene
        return RailScene(parent=parent, **_scene_kwargs(specimen.variant))

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return "default"

    def qt_measure(self, widget):
        return _measure(widget)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import rail as R
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import css_colour

    text = css_colour(R.colour("rgba(0, 0, 0, 0.87)"))
    seg_css = widget.segment_style.part_css()
    parts = {"seg": {"rect": _rect(widget.segment_rect),
                     "style": {**seg_css, "position": "relative",
                               "width": _px(widget.segment_rect.width())}}}
    for k, (spec, lay) in enumerate(zip(widget.specs, widget.layouts, strict=True), start=1):
        s = R.resolve(spec)
        rule = css_colour(R.colour(R.TOKENS["borderColor"]))
        parts[f"rail{k}"] = {"rect": _rect(lay.rect), "style": plain_part({
            "color": text, "position": "absolute", "fontSize": _px(s.font_px),
            "width": _px(s.width), "height": _px(lay.rect.height()),
            "marginLeft": _px(s.margin[0]), "marginRight": _px(s.margin[1]),
            "paddingLeft": _px(s.padding[0]), "paddingRight": _px(s.padding[1]),
            "borderLeftWidth": _px(s.border[0]), "borderRightWidth": _px(s.border[1]),
            "borderLeftColor": rule if s.border[0] else text,
            "borderRightColor": rule if s.border[1] else text})}
        parts[f"in{k}"] = {"rect": _rect(lay.segment), "style": {
            **seg_css, "position": "relative", "width": _px(lay.segment.width())}}
    style = {**Box(background=QColor(0, 0, 0, 0), color=R.colour("rgba(0, 0, 0, 0.87)"),
                   font_px=14.0, padding=widget.pad).css(), "display": "block"}
    return {"style": style, "parts": parts,
            "box": {"x": 0.0, "y": 0.0, "width": widget.width(), "height": widget.height()}}


COMPONENT = RailComponent(
    name="rail",
    fomantic_type="element",
    fomantic_name="rail",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "segment", "rail"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    mutations=MUTATIONS,
)

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.breadcrumb`: link and plain `.section`s, the `.active.section`,
text dividers (`/`) and icon dividers (`right angle`, `right chevron`), the sizes mini to
massive, `inverted`, and a link section under the pointer.

Own markup (the markup policy in harness.component): one breadcrumb per specimen, its inner
HTML generated from the same ``Section`` / ``Divider`` list the Qt widget is built from, a
single space between children (what the documented examples collapse to). An inverted
breadcrumb is light text, so it sits on an inline `background-color: #1b1c1d` of its own
element, which the Qt side paints too.

Compared: the root's box, display, vertical alignment, line height; every child's rect (the
n-th child that is not an icon is part ``c<n>``, the n-th icon divider is ``i<n>``, whose
glyph shape is not compared: Phosphor against Font Awesome), font size, weight, margins,
colour and opacity; and pixel probes on every text run (the darkest pixel inside it, a stem's
foot and the pixel under the baseline), the runs too small for a fully covered pixel at 1x
probed at 4x (``probe_scales_for``).
"""

from __future__ import annotations

import dataclasses

from harness.component import (Component, Mutation, Observable, Part, Specimen, TokenSpec)
from harness.components._ink import probe_flags, run_probes, scaled_run_probes

VIEWPORT_W = 480
PAGE_PAD = 40
CELL = 60
DARK = "#1b1c1d"
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")


def _sections():
    from fomantic_qt.breadcrumb import Divider, Section
    return Section, Divider


def _items(name: str):
    Section, Divider = _sections()
    if name == "default":
        return [Section("Home", link=True), Divider("/"), Section("Store", link=True),
                Divider("/"), Section("T-Shirt", active=True)]
    if name == "plain":
        return [Section("Home"), Divider("/"), Section("Store"), Divider("/"),
                Section("T-Shirt", active=True)]
    if name == "icon":
        return [Section("Home", link=True), Divider(icon="right angle"),
                Section("Registration", link=True), Divider(icon="right angle"),
                Section("Personal Information", active=True)]
    if name == "chevron":
        return [Section("Home", link=True), Divider(icon="right chevron"),
                Section("Store", active=True)]
    return [Section("Home", link=True), Divider(icon="right angle"),
            Section("Store", link=True), Divider("/"), Section("T-Shirt", active=True)]


# variant -> (Fomantic class list, items name, size, inverted, states)
VARIANTS: dict[str, tuple[str, str, str | None, bool, tuple[str, ...]]] = {
    "default": ("ui breadcrumb", "default", None, False, ("default", "hover")),
    "plain": ("ui breadcrumb", "plain", None, False, ("default",)),
    "icon": ("ui breadcrumb", "icon", None, False, ("default", "hover")),
    "chevron": ("ui breadcrumb", "chevron", None, False, ("default",)),
    "inverted": ("ui inverted breadcrumb", "default", None, True, ("default", "hover")),
    **{s: (f"ui {s} breadcrumb", "mixed", s, False,
           ("default", "hover") if s == "massive" else ("default",)) for s in SIZES},
}


def inner_html(items) -> str:
    Section, _ = _sections()
    out = []
    for it in items:
        if isinstance(it, Section):
            cls = "active section" if it.active else "section"
            tag = "a" if it.link else "div"
            out.append(f'<{tag} class="{cls}">{it.text}</{tag}>')
        elif it.icon is None:
            out.append(f'<div class="divider">{it.text}</div>')
        else:
            out.append(f'<i class="{it.icon} icon divider"></i>')
    return " ".join(out)


MARKUP = "\n".join(f'<div class="{cls}">{inner_html(_items(n))}</div>'
                   for cls, n, _, _, _ in VARIANTS.values())


def _token_specs() -> tuple[TokenSpec, ...]:
    from fomantic_qt.breadcrumb import TOKENS
    text = {"display", "verticalAlign", "dividerVerticalAlign", "iconDividerVerticalAlign"}
    out = []
    for name in TOKENS:
        if name in text:
            kind = "text"
        elif name.endswith("Color"):
            kind = "colour"
        elif name == "activeFontWeight":
            kind = "weight"
        elif name == "dividerOpacity":
            kind = "number"
        else:
            kind = "length"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

CHILD_DECLARED = ("fontSize", "fontWeight", "lineHeight", "marginLeft", "marginRight",
                  "display", "verticalAlign")
ROOT_EXTRA = ("display", "verticalAlign", "marginTop", "marginBottom", "lineHeight")
MAX_CHILDREN = 5


def _parts() -> tuple[Part, ...]:
    out = []
    for k in range(1, MAX_CHILDREN + 1):
        out.append(Part(f"c{k}", f":scope > :nth-child({k}):not(i.icon)",
                        declared=CHILD_DECLARED))
    for k in (1, 2):
        out.append(Part(f"i{k}", f":scope > i.icon:nth-of-type({k})", kind="icon",
                        declared=CHILD_DECLARED))
    return tuple(out)


PARTS = _parts()
SCENARIO_PARTS = {"link1": ":scope > a.section:nth-of-type(1)",
                  "link2": ":scope > a.section:nth-of-type(2)",
                  "active": ":scope > .active.section",
                  "divider1": ":scope > .divider:nth-of-type(1)"}


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import breadcrumb
        old = breadcrumb.TOKENS[name]
        breadcrumb.TOKENS[name] = value
        return f"breadcrumb.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _inverted_active_dim() -> str:
    """A cascade bug no token reveals: an inverted `.active.section` keeps the inherited colour
    instead of turning white."""
    from fomantic_qt import breadcrumb
    original = breadcrumb.section_colour

    def section_colour(style, s, hover=False):
        if style.inverted and s.active and not s.link:
            return style.colour
        return original(style, s, hover)
    breadcrumb.section_colour = section_colour
    return "section_colour: an inverted active section keeps the inherited colour"


def _baseline_low() -> str:
    """Paint-only bug: every text is drawn 1 px low; declared values, boxes and the probes'
    layout are unchanged."""
    from fomantic_qt import breadcrumb
    original_paint = breadcrumb.paint_breadcrumb

    def paint(p, style, lay, items, hover, background=None):
        p.translate(0, 1)
        original_paint(p, style, lay, items, hover, background)
        p.translate(0, -1)
    breadcrumb.paint_breadcrumb = paint
    return "paint_breadcrumb: the text is drawn 1 px lower than its boxes say"


def _divider_not_faded() -> str:
    """Paint-only bug: the dividers are drawn without their 0.7 opacity."""
    from fomantic_qt import breadcrumb
    original = breadcrumb.paint_breadcrumb

    def paint(p, style, lay, items, hover, background=None):
        original(p, dataclasses.replace(style, divider_opacity=1.0), lay, items, hover,
                 background)
    breadcrumb.paint_breadcrumb = paint
    return "paint_breadcrumb: the dividers are painted at full opacity"


def _small_paint(colour=None, weight=None, grow=0.0):
    """Paint-only bug on text under 14 px (the runs only the scaled probes see): the pen
    colour, the weight or the size is off while the declared values, the layout and the
    boxes stay right."""
    def apply() -> str:
        from fomantic_qt import breadcrumb
        original_font, original_colour = breadcrumb.font, breadcrumb.section_colour
        original_paint = breadcrumb.paint_breadcrumb

        def font(px_, w, *a, **k):
            if px_ < 14:
                px_, w = px_ + grow, (weight or w)
            return original_font(px_, w, *a, **k)

        def section_colour(style, s, hover=False):
            c = original_colour(style, s, hover)
            if colour and style.font_px < 14 and not s.active:   # regular runs only
                from PySide6.QtGui import QColor
                c = QColor(c)
                c.setRgb(*(min(255, v + colour) for v in (c.red(), c.green(), c.blue())),
                         c.alpha())
            return c

        def paint(*a, **k):   # the pen alone: what qt_measure reports stays right
            breadcrumb.section_colour = section_colour
            try:
                original_paint(*a, **k)
            finally:
                breadcrumb.section_colour = original_colour
        breadcrumb.font, breadcrumb.paint_breadcrumb = font, paint
        what = (f"pen +{colour} levels" if colour else f"weight {weight}" if weight
                else f"size +{grow} px")
        return f"breadcrumb.font / section_colour: text under 14 px is painted with {what}"
    return apply


def _no_hover() -> str:
    from fomantic_qt import breadcrumb
    breadcrumb.Breadcrumb.mouseMoveEvent = lambda self, event: None
    return "Breadcrumb.mouseMoveEvent: the pointer no longer hovers a section"


def _no_activation() -> str:
    from fomantic_qt import breadcrumb
    breadcrumb.Breadcrumb.mouseReleaseEvent = lambda self, event: None
    return "Breadcrumb.mouseReleaseEvent: a click is no activation"


def _hover_everything() -> str:
    """A plain section also takes the link's hover colour."""
    from fomantic_qt import breadcrumb
    original = breadcrumb.Breadcrumb.colour_of

    def colour_of(self, i):
        it = self.items[i]
        if isinstance(it, breadcrumb.Section) and self._hover == i:
            return breadcrumb.colour(breadcrumb.TOKENS["linkHoverColor"])
        return original(self, i)
    breadcrumb.Breadcrumb.colour_of = colour_of
    return "Breadcrumb.colour_of: a non-link section also turns the hover colour"


MUTATIONS = (
    Mutation("token-colour", 1, _token("linkHoverColor", "#1e70c0")),
    Mutation("token-size", 1, _token("dividerSize", "0.93em")),
    Mutation("token-opacity", 1, _token("dividerOpacity", "0.8")),
    Mutation("divider-spacing", 2, _token("dividerSpacing", "0.25rem"),
             "every divider's margins grow by 0.5 px: everything after the first moves"),
    Mutation("divider-size", 2, _token("dividerSize", "1em"),
             "the divider is 14 px, not 13: its width, its baseline and the line box move"),
    Mutation("icon-size", 2, _token("iconDividerSize", "1em"),
             "the icon divider is 14 px, not 12"),
    Mutation("active-weight", 2, _token("activeFontWeight", "normal"),
             "the active section is regular: narrower, lighter"),
    Mutation("link-colour", 2, _token("linkColor", "#4183c5")),
    Mutation("inverted-active", 2, _inverted_active_dim,
             "a cascade bug no token reveals"),
    Mutation("paint-baseline", 2, _baseline_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-divider-opacity", 2, _divider_not_faded,
             "the declared opacity is right: only the pixels under a divider see it"),
    Mutation("paint-small-colour", 2, _small_paint(colour=12),
             "small sections painted 12 levels lighter: only the @4x probes see it"),
    Mutation("paint-small-weight", 2, _small_paint(weight=700),
             "text under 14 px painted bold: only the @4x probes see it"),
    Mutation("paint-small-size", 2, _small_paint(grow=1.0),
             "text under 14 px painted 1 px larger: only the @4x probes see it"),
    Mutation("hover-ignored", 4, _no_hover, "a link never turns the hover colour"),
    Mutation("click-ignored", 4, _no_activation, "a click is no activation"),
    Mutation("hover-everything", 4, _hover_everything,
             "a non-link section also turns the hover colour"),
)


def _breadcrumb_kwargs(v: str) -> dict:
    cls, name, size, inverted, _ = VARIANTS[v]
    kw = {"items": _items(name), "size": size, "inverted": inverted}
    if inverted:
        from PySide6.QtGui import QColor
        kw["background"] = QColor(DARK)
    return kw


def _runs(v: str):
    """[(font px, text width, x, baseline, flags)] of every text run of a specimen, from the library's
    layout, relative to the breadcrumb's own box."""
    from fomantic_qt import breadcrumb as B
    from fomantic_qt._box import text_width
    kw = _breadcrumb_kwargs(v)
    style = B.resolve(kw["size"], kw["inverted"])
    lay = B.layout(style, kw["items"])
    out = []
    for it, box in zip(kw["items"], lay.boxes, strict=True):
        if isinstance(it, B.Section) or it.icon is None:
            thin = isinstance(it, B.Divider)       # a `/`: a thin diagonal stroke
            out.append((box.font_px, text_width(it.text, box.font_px, box.weight), box.text_x,
                        box.baseline, probe_flags(box.font_px, box.weight, thin)))
    return out


class BreadcrumbComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for v, (cls, name, _, inverted, states) in VARIANTS.items():
            out.append(Specimen(id=f"breadcrumb-{v}", variant=v, tag="div", classes=cls,
                                inner_html=inner_html(_items(name)), text="", states=states,
                                attrs={"style": f"background-color: {DARK}"} if inverted
                                else {}))
        return out

    def probe_points_for(self, specimen_id, img, style):
        v = specimen_id.removeprefix("breadcrumb-")
        w, h = img.size
        pts = {"corner-top-left": (0, 0), "corner-bottom-right": (w - 1, h - 1)}
        pts.update(run_probes(img, _runs(v)))
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("breadcrumb probes depend on the specimen: probe_points_for")

    # Small-text pixels (spec, decided 2026-12-07): the runs that get no ink probe at 1x (regular
    # text under 14 px, a small `/`) are probed at SMALL_TEXT_SCALE x instead. 4 is the smallest
    # at which every section's box holds a flat inked pixel on both sides (at 3x `tiny`'s 12 px
    # stems hold none in Chromium; measured at 3x and 4x) and every probe agrees (ink equal
    # within dE2000 0.93, an inverted divider's alpha rounding; means within 0.3). A `/` never
    # holds a flat pixel at these scales (a diagonal 3 to 4 device px across): its ink probe is
    # the darkest pixel, which from 3x on is the divider's full colour on both sides.
    SMALL_TEXT_SCALE = 4

    def _small_runs(self, v: str) -> set[int]:
        return {i for i, r in enumerate(_runs(v)) if "i" not in r[4]}

    def probe_scales_for(self, specimen_id):
        v = specimen_id.removeprefix("breadcrumb-")
        return (self.SMALL_TEXT_SCALE,) if self._small_runs(v) else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        v = specimen_id.removeprefix("breadcrumb-")
        return scaled_run_probes(img, _runs(v), scale, select=self._small_runs(v))

    def qt_tokens(self):
        from fomantic_qt.breadcrumb import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.breadcrumb import Breadcrumb
        return Breadcrumb(parent=parent, **_breadcrumb_kwargs(specimen.variant))

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover":
            widget.set_hover(next(i for i in range(len(widget.items)) if widget._is_link(i)))
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        from fomantic_qt.breadcrumb import Divider, Section
        links = [i for i, it in enumerate(widget.items) if isinstance(it, Section) and it.link]
        boxes = widget.layout_now().boxes
        if part.startswith("link"):
            i = links[int(part[4:]) - 1]
        elif part == "active":
            i = next(i for i, it in enumerate(widget.items)
                     if isinstance(it, Section) and it.active)
        elif part == "divider1":
            i = next(i for i, it in enumerate(widget.items) if isinstance(it, Divider))
        else:
            raise KeyError(part)
        c = boxes[i].rect.center()
        from PySide6.QtCore import QPoint
        return widget, QPoint(round(c.x()), round(c.y()))

    def qt_hover_section(self, widget):
        from fomantic_qt.breadcrumb import Section
        i = widget.hover_index()
        if i < 0 or not isinstance(widget.items[i], Section):
            return -1
        return sum(isinstance(it, Section) for it in widget.items[:i])

    def qt_section_colours(self, widget):
        from fomantic_qt.breadcrumb import Section
        out = []
        for i, it in enumerate(widget.items):
            if isinstance(it, Section):
                c = widget.colour_of(i)
                out.append(f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}")
        return "|".join(out)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import breadcrumb as B
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import css_colour

    s = widget.style_now()
    lay = widget.layout_now()
    lh = _px(float(B.TOKENS["lineHeight"][:-2]) * s.font_px)   # computed, not the LayoutUnit
    parts = {}
    n_icon = 0
    for i, (it, box) in enumerate(zip(widget.items, lay.boxes, strict=True), start=1):
        divider = isinstance(it, B.Divider)
        style = {"color": css_colour(widget.colour_of(i - 1)), "fontSize": _px(box.font_px),
                 "fontWeight": str(box.weight), "lineHeight": lh,
                 "marginLeft": _px(s.divider_margin if divider else 0.0),
                 "marginRight": _px(s.divider_margin if divider else 0.0),
                 "display": "inline-block", "verticalAlign": "baseline"}
        if divider:
            style["opacity"] = f"{s.divider_opacity:g}"
        if divider and it.icon is not None:
            n_icon += 1
            style["lineHeight"] = _px(box.font_px)        # `i.icon { line-height: 1 }`
            parts[f"i{n_icon}"] = {"rect": _rect(box.rect), "style": plain_part(style)}
        else:
            parts[f"c{i}"] = {"rect": _rect(box.rect), "style": plain_part(style)}
    bg = widget.background if widget.background is not None else QColor(0, 0, 0, 0)
    style = {**Box(background=bg, color=s.colour, font_px=s.font_px).css(),
             "display": "inline-block", "verticalAlign": "middle", "marginTop": "0px",
             "marginBottom": "0px", "lineHeight": lh}
    return {"style": style, "parts": parts,
            "box": {"x": 0.0, "y": 0.0, "width": lay.width, "height": lay.height}}


COMPONENT = BreadcrumbComponent(
    name="breadcrumb",
    fomantic_type="collection",
    fomantic_name="breadcrumb",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "breadcrumb", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    state_selector={"hover": "a.section"},
    scenario_parts=SCENARIO_PARTS,
    observables=(
        Observable("hover-section",
                   "[...el.querySelectorAll(':scope > .section')].findIndex(s => "
                   "s.matches(':hover'))", "qt_hover_section"),
        Observable("section-colours",
                   "[...el.querySelectorAll(':scope > .section')].map(h => { const m = "
                   "getComputedStyle(h).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_section_colours"),
    ),
    mutations=MUTATIONS,
)

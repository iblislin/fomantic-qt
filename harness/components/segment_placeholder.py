# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `ui placeholder segment` (GitHub issue 17): the empty-state block, a flex
column with a `ui icon header` and actions in it.

Own markup (the markup policy in harness.component): one placeholder segment per specimen,
written from Fomantic's class names, with Latin and CJK text:

- an icon header only; an icon header and a primary button; an icon header with a sub header
  and two `.inline` actions;
- the combinations whose rules come after the placeholder's in segment.css (`basic`, `raised`,
  `stacked`, `padded`, `top attached`, `bottom attached`);
- a narrow container (a viewport of 320, 360 and 420 px: the box is that less the page's padding),
  where the header wraps, a row of three inline actions wraps and the box grows taller than its
  18rem;
- a drop zone: a blue and a red segment with an icon header of the same colour and its sub header,
  and one with a disabled icon header, also in the narrow containers. The rows of the coloured line
  are probed, and at 4x the ink of each line of the title and of the sub header (``_header_runs``).
  The icon's pixels are not compared (another icon set): its box and its colour are.

The Qt side is ``Segment(variant="placeholder")`` with ``set_header``, ``add_action`` and
``add_actions``, resized to the border box's width and to its ``heightForWidth`` there (what a
layout of that width does). Compared per part: the header, its icon, `.content` and `.sub.header`,
the button, the `.inline` row and its buttons (rects to +-1 px, colours, font sizes exactly), the
box (padding, min-height, background, the inset shadow, borders) and pixel probes inside the
inset shadow's gradient.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from harness.component import Mutation, Part, Specimen, at_widths
from harness.components import segment as _segment
from harness.components._ink import scaled_run_probes

HEADER_SCALE = 4           # the text of a coloured or a disabled header is probed at this ratio
OUTSET = _segment.OUTSET
# The Qt widget (outset included) sits at the page's padding. One more than the outset: an
# attached segment overhangs its container by 1 px, and the capture then reaches the page's edge.
PAGE_PAD = OUTSET + 1
VIEWPORT_W = 400
WIDTHS = (320, 360, 420)   # viewport widths of the narrow specimens
SLACK_PX = 60              # under the tallest, in a gallery cell

TEXT = "No documents are listed for this customer."
SUB = "Add the first one, or import a whole folder."
CJK_TEXT = "這位客戶還沒有任何文件。"
CJK_SUB = "新增第一份文件，或匯入整個資料夾。"
LONG = "We don't have any documents matching your query, so there is nothing to show."
CJK_LONG = "目前沒有任何文件符合你的搜尋條件，所以這裡沒有東西可以顯示。"


@dataclass(frozen=True)
class Variant:
    id: str
    classes: str
    header: str
    icon: str = "search"
    sub: str | None = None
    action: tuple[str, str] | None = None            # (text, "primary" | "default")
    inline: tuple[tuple[str, str], ...] = ()
    variant: str = "placeholder"                     # the Segment's variant
    attached: str | None = None
    narrow: bool = False
    colour: str | None = None
    head_colour: str | None = None                   # `ui red icon header`
    head_disabled: bool = False

    @property
    def inner(self) -> str:
        look = f"{self.head_colour + ' ' if self.head_colour else ''}" \
            f"{'disabled ' if self.head_disabled else ''}"
        head = f'<i class="{self.icon} icon"></i>'
        if self.sub:
            head += f'<div class="content">{self.header}<div class="sub header">{self.sub}</div></div>'
        else:
            head += self.header
        html = f'<div class="ui {look}icon header">{head}</div>'
        if self.action:
            html += _button(*self.action)
        if self.inline:
            html += '<div class="inline">' + "".join(_button(*b) for b in self.inline) + "</div>"
        return html


def _button(text: str, kind: str) -> str:
    return f'<div class="ui {"primary " if kind == "primary" else ""}button">{text}</div>'


ADD = ("Add Document", "primary")
OTHER = ("Import folder", "default")
THIRD = ("Scan again", "default")
# The buttons of the CJK specimens keep Latin labels. A button's text is bold, and the system's
# CJK fallback font has no Bold face: Qt then synthesises one that is 1 px wider per glyph where
# Chromium keeps the advance (measured: 4 glyphs at 14 px, 98 px in the browser, 102 in Qt). That
# is the text's metrics in this environment, not this port's layout, and it is the same for the
# bold header text, whose CJK specimens are therefore chosen so that every line count agrees (see
# CJK_LONG).
CJK_ADD, CJK_OTHER, CJK_THIRD = ("Add", "primary"), ("Import", "default"), ("Scan", "default")

PLACEHOLDER = "ui placeholder segment"
VARIANTS: tuple[Variant, ...] = (
    Variant("header", PLACEHOLDER, TEXT),
    Variant("header-cjk", PLACEHOLDER, CJK_TEXT, icon="folder"),
    Variant("button", PLACEHOLDER, TEXT, action=ADD),
    Variant("button-cjk", PLACEHOLDER, CJK_TEXT, icon="folder", action=CJK_ADD),
    Variant("inline", PLACEHOLDER, TEXT, sub=SUB, inline=(ADD, OTHER)),
    Variant("inline-cjk", PLACEHOLDER, CJK_TEXT, icon="folder", sub=CJK_SUB,
            inline=(CJK_ADD, CJK_OTHER)),
    Variant("basic", "ui basic placeholder segment", TEXT, action=ADD, variant="basic"),
    Variant("raised", "ui raised placeholder segment", TEXT, action=ADD, variant="raised"),
    Variant("stacked", "ui stacked placeholder segment", TEXT, action=ADD, variant="stacked"),
    Variant("padded", "ui padded placeholder segment", TEXT, action=ADD, variant="padded"),
    Variant("top-attached", "ui top attached placeholder segment", TEXT, attached="top"),
    Variant("bottom-attached", "ui bottom attached placeholder segment", TEXT, attached="bottom"),
    Variant("coloured", "ui blue placeholder segment", TEXT, action=ADD, colour="blue"),
    Variant("coloured-basic", "ui red basic placeholder segment", TEXT, action=ADD, variant="basic",
            colour="red"),
    Variant("header-blue", "ui blue placeholder segment", TEXT, sub=SUB, colour="blue",
            head_colour="blue"),
    Variant("header-red", "ui red placeholder segment", TEXT, sub=SUB, colour="red", head_colour="red"),
    Variant("header-disabled", PLACEHOLDER, TEXT, sub=SUB, head_disabled=True),
    Variant("header-red-disabled", PLACEHOLDER, TEXT, head_colour="red", head_disabled=True),
    Variant("narrow-blue", "ui blue placeholder segment", LONG, sub=SUB, colour="blue",
            head_colour="blue", narrow=True),
    Variant("narrow-red", "ui red placeholder segment", LONG, sub=SUB, colour="red", head_colour="red",
            narrow=True),
    Variant("narrow-disabled", PLACEHOLDER, LONG, sub=SUB, head_disabled=True, narrow=True),
    Variant("narrow",PLACEHOLDER, LONG, sub=SUB, inline=(ADD, OTHER, THIRD), narrow=True),
    Variant("narrow-cjk", PLACEHOLDER, CJK_LONG, icon="folder", sub=CJK_SUB,
            inline=(CJK_ADD, CJK_OTHER, CJK_THIRD), narrow=True),
    Variant("narrow-button", PLACEHOLDER, LONG, action=ADD, narrow=True),
)
BY_ID = {v.id: v for v in VARIANTS}
MARKUP = "\n".join(f'<div class="{v.classes}">{v.inner}</div>' for v in VARIANTS)
EXTRA = _segment.EXTRA + ("minHeight",)
CELL_PX = 330              # a fixed-width specimen: 252 + the outset + room for a taller one

# Declared on the parts: font size, weight and line height in the header, the icon's size and the
# 0.5rem under it
HEADER_DECLARED = ("fontSize", "fontWeight", "lineHeight", "marginTop", "marginBottom")


def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the specimen at EVERY width."""
    from harness import qt_driver
    qt_driver.app()
    return max(_height(spec, w) for w in WIDTHS) + SLACK_PX


def _height(spec: Specimen, viewport_w: int) -> int:
    """The widget's height the Qt side gives a specimen at a viewport width."""
    w = _build(BY_ID[spec.variant], viewport_w, None)
    try:
        return w.height()
    finally:
        w.deleteLater()


def _build(v: Variant, viewport_w: int, parent):
    from fomantic_qt.button import Button
    from fomantic_qt.segment import Segment
    box = viewport_w - 2 * PAGE_PAD + (2 if v.attached else 0)   # `calc(100% + 2px)`
    seg = Segment(variant=v.variant, placeholder=v.variant != "placeholder", width=None,
                  attached=v.attached, parent=parent, colour=v.colour)
    head = seg.set_header(v.header, v.icon, v.sub)
    head.set_colour(v.head_colour)
    head.set_disabled(v.head_disabled)
    if v.action:
        seg.add_action(Button(v.action[0], v.action[1]))
    if v.inline:
        seg.add_actions(*(Button(t, k) for t, k in v.inline))
    total = round(box + seg.margins[1] + seg.margins[3])
    seg.resize(total, seg.content_layout.heightForWidth(total))
    seg.content_layout.activate()
    return seg


def _header_runs(v: Variant, viewport_w: int) -> list[tuple[float, float, float, float]]:
    """The lines of the title and of the sub header, (font px, width, x, baseline) in the capture's
    CSS px, from the library's own layout."""
    from harness import qt_driver
    qt_driver.app()
    from fomantic_qt import header
    from fomantic_qt._box import baseline
    seg = _build(v, viewport_w, None)
    try:
        head = seg.header()
        lay, s = head.layout_now(), head.style_now()
        sub_px, sub_line = header._icon_header_fonts()[2:]
        x0 = OUTSET - seg.margins[3] + head.x()
        y0 = OUTSET - seg.margins[0] + head.y()
        title = [(s.font_px, r.width(), x0 + r.x(),
                  y0 + baseline(r.y(), s.line_height, s.font_px, s.box.font_weight)) for _, r in lay.lines]
        return title + [(sub_px, r.width(), x0 + r.x(), y0 + baseline(r.y(), sub_line, sub_px, 400))
                        for _, r in lay.sub_lines]
    finally:
        seg.deleteLater()


def _token(name: str, value: str):
    return _segment._token(name, value)


def _header_token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import header
        old = header.TOKENS[name]
        header.TOKENS[name] = value
        return f"header.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _paint_inset(alpha_scale: float):
    """A paint bug no declared value shows: the inset shadow is drawn at ``alpha_scale`` times
    the alpha the segment declares."""
    def apply() -> str:
        from dataclasses import replace

        from PySide6.QtGui import QColor

        from fomantic_qt import segment
        original = segment._inset_shadow

        def inset(w, h, radius, sh):
            c = QColor(sh.colour)
            c.setAlphaF(min(1.0, c.alphaF() * alpha_scale))
            return original(w, h, radius, replace(sh, colour=c))
        segment._inset_shadow = inset
        return f"segment._inset_shadow: painted at {alpha_scale} x the declared alpha"
    return apply


def _top_aligned() -> str:
    """A layout bug: the content starts at the top instead of being centred."""
    from fomantic_qt.segment import PlaceholderLayout
    PlaceholderLayout._free_top = staticmethod(lambda free: 0.0)
    return "PlaceholderLayout._free_top: 0 (content not centred vertically)"


def _row_never_wraps() -> str:
    """A layout bug: a row of inline actions is as wide as it needs, however narrow the box."""
    from fomantic_qt.segment import PlaceholderLayout
    original = PlaceholderLayout._arrange_row

    def row(self, slots, width, cap, y, placed, boxes):
        return original(self, slots, 1e6, cap, y, placed, boxes)
    PlaceholderLayout._arrange_row = row
    return "PlaceholderLayout._arrange_row: never wraps"


def _one_line_header() -> str:
    """A layout bug: the header's height at any width is its one-line height."""
    from fomantic_qt import header
    original = header.IconHeader.heightForWidth

    def hfw(self, width):
        return original(self, 100000)
    header.IconHeader.heightForWidth = hfw
    return "IconHeader.heightForWidth: the one-line height at every width"


def _basic_keeps_the_placeholder_background() -> str:
    """A cascade bug: `basic` leaves the placeholder's background."""
    from fomantic_qt import segment
    original = segment.resolve

    def resolve(variant="default", *args, **kwargs):
        s = original(variant, *args, **kwargs)
        if variant == "basic":
            s.box.background = segment.colour(segment.TOKENS["placeholderBackground"])
        return s
    segment.resolve = resolve
    return "resolve: a basic placeholder segment keeps the placeholder background"


def _raised_keeps_the_inset_shadow() -> str:
    """A cascade bug: `raised` does not replace the inset shadow."""
    from fomantic_qt import segment
    original = segment.resolve

    def resolve(variant="default", *args, **kwargs):
        s = original(variant, *args, **kwargs)
        if variant == "raised":
            s.box.shadows = segment.shadows(segment.TOKENS["placeholderBoxShadow"])
        return s
    segment.resolve = resolve
    return "resolve: a raised placeholder segment keeps the inset shadow, not the raised one"


def _header_painted_plain() -> str:
    """Declared right, painted wrong: the header reports its colour and its disabled look, and paints
    neither. Only the ink of its text shows it."""
    from fomantic_qt import header
    original = header.IconHeader.paintEvent

    def paint(self, event):
        look, self._look = self._look, {"colour": None, "disabled": False}
        try:
            original(self, event)
        finally:
            self._look = look
    header.IconHeader.paintEvent = paint
    return "IconHeader.paintEvent: the usual look, whatever the colour"


def _sub_header_coloured() -> str:
    """A cascade bug: the sub header takes the colour of the icon header."""
    from fomantic_qt import header
    original = header.IconHeader.style_now

    def style_now(self):
        s = original(self)
        s.sub_color = header.QColor(s.box.color)
        return s
    header.IconHeader.style_now = style_now
    return "IconHeader.style_now: the sub header has the colour of the title"


def _line_painted_thin() -> str:
    """Declared right, painted wrong: the coloured line is painted 1 px high."""
    from dataclasses import replace

    from fomantic_qt import segment
    original = segment.paint_box

    def paint_box(p, rect, box, *a, **kw):
        if box.border_width[0] == 2:
            box = replace(box, border_width=(1.0, *box.border_width[1:]))
        original(p, rect, box, *a, **kw)
    segment.paint_box = paint_box
    return "Segment.paintEvent: the coloured line is painted 1 px high"


MUTATIONS = (
    Mutation("header-painted-plain", 2, _header_painted_plain, "only the ink of the text shows it"),
    Mutation("header-sub-coloured", 2, _sub_header_coloured),
    Mutation("header-disabled", 2, _header_token("disabledOpacity", "0.55")),
    Mutation("line-painted-thin", 2, _line_painted_thin, "only the rows of the line show it"),
    Mutation("token-background", 1, _token("placeholderBackground", "#f9fafc")),
    Mutation("min-height", 2, _token("placeholderMinHeight", "250px"),
             "the box is 2 px shorter than 18rem"),
    Mutation("inset-token", 2, _token(
        "placeholderBoxShadow", "0px 2px 18px 0px rgba(34, 36, 38, 0.05) inset"),
        "the declared shadow: its blur is 18 px"),
    # A 5 % shadow: a change of its blur (25 -> 18 px) or of its offset (2 -> 0 px) moves the
    # alpha of a probe pixel by at most 1 of 255 (measured on the probe rows), far under the
    # dE2000 <= 1 the probes allow (both mutations survived), so those are caught by the declared
    # value above only. What the probes do see is the shadow missing or twice as strong.
    Mutation("inset-missing", 2, _paint_inset(0.0),
             "the shadow is declared and not painted: the probes inside its gradient see it"),
    Mutation("inset-strong", 2, _paint_inset(2.0),
             "the shadow painted at twice its alpha, declared as it is"),
    Mutation("icon-margin", 2, _header_token("iconHeaderMargin", "9px"),
             "the text 2 px lower under the icon"),
    Mutation("header-margin", 2, _header_token("iconHeaderBottomMargin", "16px"),
             "the actions 2 px lower under the header"),
    Mutation("inline-gap", 2, _token("placeholderContentInlineButtonMargin", "0 8px 0 0"),
             "the second inline action 3 px further right"),
    Mutation("not-centred", 2, _top_aligned, "the content at the top of the box"),
    Mutation("row-never-wraps", 2, _row_never_wraps,
             "a row of three actions stays on one line in a narrow box"),
    Mutation("header-one-line", 2, _one_line_header,
             "a wrapped header is given the height of one line"),
    Mutation("basic-cascade", 2, _basic_keeps_the_placeholder_background,
             "a cascade bug no token reveals"),
    Mutation("raised-cascade", 2, _raised_keeps_the_inset_shadow,
             "a cascade bug no token reveals"),
)


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


class SegmentPlaceholderComponent(_segment.SegmentComponent):
    def specimens(self) -> list[Specimen]:
        from harness import gallery
        self.extract()      # the unknown-class check over the whole markup
        out: list[Specimen] = []
        for v in VARIANTS:
            el = gallery.extract_elements(f'<div class="{v.classes}">{v.inner}</div>',
                                          {v.id: v.classes})[v.id]
            out.append(Specimen(id=f"segment-placeholder-{v.id}", variant=v.id, tag=el.tag,
                                classes=v.classes, inner_html=el.inner_html, text=v.header,
                                states=("default",), cell_px=CELL_PX))
        fixed = [s for s in out if not BY_ID[s.variant].narrow]
        narrow = [s for s in out if BY_ID[s.variant].narrow]
        return fixed + at_widths(narrow, WIDTHS, _cell)

    def probe_points_for(self, specimen_id, img, style):
        """Points of the inset shadow's gradient (the top edge, where it is strongest, the
        bottom edge and the left one), the padding beside the content, and what the base
        component probes (the outer shadow below the box, an attached segment's corners)."""
        v = BY_ID[re.sub(r"-w\d+$", "", specimen_id.removeprefix("segment-placeholder-"))]
        o = OUTSET
        w, h = img.size[0] - 2 * o, img.size[1] - 2 * o
        points = {"background": (o + 6, o + h // 2),
                  "below-1": (o + w // 2, o + h + 1), "below-6": (o + w // 2, o + h + 6),
                  "inset-top-1": (o + 6, o + 1), "inset-top-4": (o + 6, o + 4),
                  "inset-top-9": (o + 6, o + 9), "inset-top-16": (o + 6, o + 16),
                  "inset-bottom-9": (o + 6, o + h - 10),
                  "inset-left-2": (o + 2, o + h // 2), "inset-left-8": (o + 8, o + h // 2),
                  "edge-left": (o, o + h // 2)}
        if v.variant != "stacked":      # its page strip hangs over the bottom edge
            points["inset-bottom-2"] = (o + 6, o + h - 3)
        if v.attached:
            points.update(super().probe_points_for(f"segment-{v.attached}-attached", img, style))
        if v.colour:                    # the two rows of the line, the row under it, and its left end
            points.update({"line-1": (o + w // 2, o), "line-2": (o + w // 2, o + 1),
                           "line-3": (o + w // 2, o + 2), "line-end": (o + 5, o + 1)})
        return points

    def _probed_header(self, specimen_id) -> tuple[Variant, int] | None:
        """The variant and the viewport's width of a specimen whose header has a look of its own."""
        name, _, width = specimen_id.removeprefix("segment-placeholder-").partition("-w")
        v = BY_ID[name]
        return (v, int(width or VIEWPORT_W)) if v.head_colour or v.head_disabled else None

    def probe_scales_for(self, specimen_id):
        return (HEADER_SCALE,) if self._probed_header(specimen_id) else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        v, width = self._probed_header(specimen_id)
        ref = img.getpixel(((OUTSET + 6) * scale, img.height // 2))
        return scaled_run_probes(img, _header_runs(v, width), scale, ref=ref)

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        v = BY_ID[re.sub(r"-w\d+$", "", specimen.variant)]
        return _build(v, specimen.viewport_w or VIEWPORT_W, parent)

    def qt_measure(self, widget):
        from fomantic_qt import header as _header
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px, px
        out = super().qt_measure(widget)
        style = widget.style_now()
        out["style"]["minHeight"] = fmt_px(style.min_height)
        parts = out["parts"]
        head = widget.header()
        if head is not None:
            hs = head.style_now()
            text = css_colour(hs.box.color)
            sub_fs, sub_lh = _header._icon_header_fonts()[2:]
            g = head.geometry()
            rects = head.part_rects()

            def at(name):
                return _rect(rects[name].translated(g.x(), g.y()))
            bottom = px(_header.TOKENS["iconHeaderBottomMargin"])
            parts["header"] = {"rect": _rect(g), "style": plain_part({
                "color": text, "opacity": f"{hs.box.opacity:g}", "fontSize": fmt_px(hs.font_px),
                "fontWeight": str(hs.box.font_weight), "lineHeight": fmt_px(hs.line_height_css),
                "marginTop": "0px", "marginBottom": fmt_px(bottom)})}
            if "icon" in rects:
                size = head.layout_now().icon.height()
                parts["icon"] = {"rect": at("icon"), "style": plain_part({
                    "color": text, "fontSize": fmt_px(size), "lineHeight": fmt_px(size),
                    "marginBottom": fmt_px(px(_header.TOKENS["iconHeaderMargin"]))})}
            if "content" in rects:
                parts["content"] = {"rect": at("content"), "style": plain_part({
                    "color": text, "fontSize": fmt_px(hs.font_px),
                    "fontWeight": str(hs.box.font_weight),
                    "lineHeight": fmt_px(hs.line_height_css), "marginTop": "0px",
                    "marginBottom": "0px"})}
                parts["sub"] = {"rect": at("sub"), "style": plain_part({
                    "color": css_colour(hs.sub_color), "fontSize": fmt_px(sub_fs),
                    "fontWeight": "400",
                    "lineHeight": fmt_px(_header._len(_header.TOKENS["subHeaderLineHeight"],
                                                       sub_fs, px(_header.TOKENS["emSize"]))),
                    "marginTop": "0px", "marginBottom": "0px"})}
        lay = widget.content_layout
        actions, inline = lay.widgets("action"), lay.widgets("inline")
        if actions:
            parts["action"] = _button_part(actions[0])
        for kind, rect in lay.boxes():
            if kind == "inline":
                parts["inline"] = {"rect": _rect(rect), "style": plain_part(
                    {"color": css_colour(style.box.color)})}
        for name, w in zip(("inline-first", "inline-second", "inline-third"), inline):
            parts[name] = _button_part(w)
        if inline:
            parts["inline-last"] = _button_part(inline[-1])
        return out


def _button_part(button) -> dict:
    """A button's rect (in the segment) and the declared style the harness compares."""
    from fomantic_qt._css import css_colour, fmt_px
    s = button.style_now()
    g = button.geometry()
    return {"rect": _rect(g), "style": {
        "color": css_colour(s.color), "backgroundColor": css_colour(s.background),
        "backgroundImage": "none", "borderTopWidth": "0px", "borderTopColor": css_colour(s.color),
        "borderTopLeftRadius": fmt_px(button.corner_radius(0)),
        "borderTopRightRadius": fmt_px(button.corner_radius(1)),
        "boxShadow": ", ".join(sh.css() for sh in s.shadows) or "none",
        "opacity": f"{s.opacity:g}"}}


COMPONENT = SegmentPlaceholderComponent(
    name="segment-placeholder",
    fomantic_type="element",
    fomantic_name="segment",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "segment", "header", "icon", "button"),
    viewport=(VIEWPORT_W, 900),
    cell_px=CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=_segment.TOKEN_SPECS,
    parts=(Part("header", ".ui.icon.header", declared=HEADER_DECLARED),
           Part("icon", ".ui.icon.header > i.icon", kind="icon",
                declared=("fontSize", "lineHeight", "marginBottom")),
           Part("content", ".content", declared=HEADER_DECLARED),
           Part("sub", ".sub.header", declared=HEADER_DECLARED),
           Part("action", ":scope > .button"),
           Part("inline", ".inline"),
           Part("inline-first", ".inline > .button:first-child"),
           Part("inline-second", ".inline > .button:nth-child(2)"),
           Part("inline-third", ".inline > .button:nth-child(3)"),
           Part("inline-last", ".inline > .button:last-child"),
           Part("page", "", pseudo="::after",
                declared=("borderTopWidth", "borderTopColor", "bottom"),
                measured=("width", "height"))),
    declared_extra=EXTRA,
    capture_outset=OUTSET,
    mutations=MUTATIONS,
    lazy_page=True,
)

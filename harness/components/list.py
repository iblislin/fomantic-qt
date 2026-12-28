# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.list`: plain, bulleted, ordered, divided, relaxed
and selection lists of three text items, and a list of items with an icon and a
content block (header and description).

Own markup (the markup policy in harness.component): one fragment per
specimen. `ui list` is both the plain list and the icon list, which the
class-set extractor cannot tell apart, so each fragment is extracted on its
own; ``self.extract()`` still runs once over the whole markup, which checks
that every class is one the component's css files name. Every gallery list is
its cell's only child (list.css's first / last child margins). The selection
list has one item `.active` (the second); the browser forces `:hover` /
`:active` on the first.

A bulleted or ordered list's markers hang in its `margin-left`, outside the
list's own box, so the capture is widened by ``capture_outset`` to include
them.
"""

from __future__ import annotations

import re

from harness.component import (BrowserState, Component, FrameValue, Mutation, Part, Specimen,
                               TokenSpec, TransitionSample)


ITEMS = ("Apples", "Pears", "Oranges")
ICON_ITEMS = (("folder", "src", "Source files"), ("file", "README", "Docs"))
ACTIVE = 1          # the selection list's `.active` item
OUTSET = 20
CELL = 120
VIEWPORT_W = 400
PAGE_PAD = 24      # more than OUTSET: the capture stays inside the page


def _text_list(cls: str, active: int | None = None) -> str:
    items = "".join(f'<div class="item{" active" if i == active else ""}">{t}</div>'
                    for i, t in enumerate(ITEMS))
    return f'<div class="{cls}">{items}</div>'


def _icon_list() -> str:
    items = "".join(
        f'<div class="item"><i class="{ic} icon"></i><div class="content">'
        f'<div class="header">{h}</div><div class="description">{d}</div></div></div>'
        for ic, h, d in ICON_ITEMS)
    return f'<div class="ui list">{items}</div>'


# Floated content (#109): a box of one colour at an end of the item. (side, text or (icon, header, description))
FLOAT_SIZE, FLOAT_COLOUR = (60, 36), "#2185d0"
FLOAT_CELL = 240
LONG = ("A longer text that has to go on more than one line beside the box, and then goes on under it with "
        "all the room there is, up to the other end of the item, as a text goes round a picture")
FLOATED = {
    "floated": ("plain", (("right", "Apples"), ("right", LONG), ("left", ("folder", "src", "Source files")))),
    "floated-left": ("plain", (("left", "Apples"), ("left", LONG), ("right", ("file", "README", LONG)))),
    "floated-selection": ("selection", (("right", "Apples"), ("left", "Pears"), ("right", LONG))),
}


def _floated_list(variant: str, items) -> str:
    cls = "ui list" if variant == "plain" else f"ui {variant} list"
    w, h = FLOAT_SIZE
    out = []
    for side, body in items:
        if not isinstance(body, str):
            ic, head, about = body
            body = (f'<i class="{ic} icon"></i><div class="content"><div class="header">{head}</div>'
                    f'<div class="description">{about}</div></div>')
        out.append(f'<div class="item"><div class="{side} floated content" style="width: {w}px; '
                   f'height: {h}px; background-color: {FLOAT_COLOUR}"></div>{body}</div>')
    return f'<div class="{cls}">{"".join(out)}</div>'


# variant -> (fragment, states)
SELECTION_STATES = ("default", "hover-1", "pressed-1")
VARIANTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "plain": (_text_list("ui list"), ("default",)),
    "bulleted": (_text_list("ui bulleted list"), ("default",)),
    "ordered": (_text_list("ui ordered list"), ("default",)),
    "divided": (_text_list("ui divided list"), ("default",)),
    "relaxed": (_text_list("ui relaxed list"), ("default",)),
    "selection": (_text_list("ui selection list", ACTIVE), SELECTION_STATES),
    "icons": (_icon_list(), ("default",)),
    **{name: (_floated_list(*of), SELECTION_STATES[:2] if of[0] == "selection" else ("default",))
       for name, of in FLOATED.items()},
}
MARKUP = "\n".join(frag for frag, _ in VARIANTS.values())
WANTED = {"plain": "ui list", "bulleted": "ui bulleted list", "ordered": "ui ordered list",
          "divided": "ui divided list", "relaxed": "ui relaxed list",
          "selection": "ui selection list"}
QT_VARIANT = {"plain": "plain", "icons": "plain"}   # specimen variant -> List variant

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("defaultDuration", "duration"),
    TokenSpec("defaultEasing", "easing"),
    TokenSpec("textColor", "colour"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("itemVerticalPadding", "length"),
    TokenSpec("itemLineHeight", "length"),
    TokenSpec("iconDistance", "length"),
    TokenSpec("contentDistance", "length"),
    TokenSpec("floatDistance", "length"),
    TokenSpec("contentColor", "colour"),
    TokenSpec("itemHeaderFontWeight", "weight"),
    TokenSpec("itemHeaderColor", "colour"),
    TokenSpec("itemDescriptionColor", "colour"),
    TokenSpec("dividedBorderWidth", "length"),
    TokenSpec("relaxedItemVerticalPadding", "length"),
    TokenSpec("bulletDistance", "length"),
    TokenSpec("bulletOpacity", "number"),
    TokenSpec("orderedCountColor", "colour"),
    TokenSpec("orderedCountDistance", "length"),
    TokenSpec("orderedCountOpacity", "number"),
    TokenSpec("selectionListItemMargin", "length"),
    TokenSpec("selectionListItemBorderRadius", "length"),
    TokenSpec("selectionListItemVerticalPadding", "length"),
    TokenSpec("selectionListItemHorizontalPadding", "length"),
    TokenSpec("selectionListColor", "colour"),
    TokenSpec("selectionListHoverBackground", "colour"),
    TokenSpec("selectionListHoverColor", "colour"),
    TokenSpec("selectionListDownBackground", "colour"),
    TokenSpec("selectionListDownColor", "colour"),
    TokenSpec("selectionListActiveBackground", "colour"),
    TokenSpec("selectionListActiveColor", "colour"),
)

ITEM_DECLARED = ("paddingTop", "paddingBottom", "paddingLeft", "paddingRight", "lineHeight",
                 "display")
PARTS = (
    *(Part(f"item{k}", f".item:nth-child({k})", declared=ITEM_DECLARED) for k in (1, 2, 3)),
    *(Part(f"icon{k}", f".item:nth-child({k}) > i.icon", kind="icon",
           declared=("fontSize", "display", "minWidth", "paddingRight")) for k in (1, 2, 3)),
    *(Part(f"content{k}", f".item:nth-child({k}) > .content:not(.floated)",
           declared=("paddingLeft", "display")) for k in (1, 2, 3)),
    *(Part(f"header{k}", f".item:nth-child({k}) .header",
           declared=("fontWeight", "fontSize", "lineHeight", "display")) for k in (1, 2, 3)),
    *(Part(f"desc{k}", f".item:nth-child({k}) .description",
           declared=("fontSize", "lineHeight", "display")) for k in (1, 2, 3)),
    *(Part(f"float{k}", f".item:nth-child({k}) > .floated") for k in (1, 2, 3)),
    *(Part(f"bullet{k}", f".item:nth-child({k})", pseudo="::before",
           declared=("marginLeft", "position")) for k in (1, 2, 3)),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import list as lst
        old = lst.TOKENS[name]
        lst.TOKENS[name] = value
        return f"list.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _divided_first_rule() -> str:
    """A cascade bug: the first item of a divided list keeps a top rule too."""
    from fomantic_qt import list as lst
    original = lst.resolve_item

    def resolve_item(variant, i, n, active=False, state="default"):
        s = original(variant, i, n, active, state)
        if variant == "divided" and i == 0:
            s.border_top = lst.px(lst.TOKENS["dividedBorderWidth"])
            s.border_colour = lst.colour(lst.TOKENS["borderColor"])
        return s
    lst.resolve_item = resolve_item
    return "resolve_item: the first item of a divided list has a top rule"


def _square_items() -> str:
    """Declared values right, painting wrong: selection items are painted square."""
    from fomantic_qt import list as lst
    original = lst.paint_box

    def paint_box(p, rect, box, background=None, border=None):
        box.radius = 0.0
        return original(p, rect, box, background, border)
    lst.paint_box = paint_box
    return "paint_box: the items' 7 px radius is not painted (declared values unchanged)"


def _active_dims() -> str:
    """A cascade bug: `.item.active` loses to `:hover` on the other items' colour only."""
    from fomantic_qt import list as lst
    original = lst.resolve_item

    def resolve_item(variant, i, n, active=False, state="default"):
        s = original(variant, i, n, active, state)
        if variant == "selection" and active:
            s.color = lst.colour(lst.TOKENS["selectionListColor"])
        return s
    lst.resolve_item = resolve_item
    return "resolve_item: the active selection item keeps the resting text colour"


def _text_under() -> str:
    """The text does not go round a floated widget: each line has all the room."""
    from fomantic_qt import list as lst
    lst.Floats.room = lambda self, y, width: (0.0, width, None)
    return "Floats.room: the floated widgets take no room from the text"


MUTATIONS = (
    Mutation("float-distance", 2, _token("floatDistance", "2em"), "the text keeps 2 em from a floated widget"),
    Mutation("float-room", 2, _text_under, "the text goes on under a floated widget"),
    Mutation("token-colour", 1, _token("selectionListActiveColor", "rgba(0, 0, 0, 0.96)")),
    Mutation("padding", 2, _token("itemVerticalPadding", "0.28571429em"),
             "taller items in every list"),
    Mutation("relaxed", 2, _token("relaxedItemVerticalPadding", "0.5em")),
    Mutation("bullet-distance", 2, _token("bulletDistance", "20px"),
             "the bulleted list's margin-left and its marker both move"),
    Mutation("divided-first", 2, _divided_first_rule, "a cascade bug no token reveals"),
    Mutation("active-colour", 2, _active_dims, "a cascade bug no token reveals"),
    Mutation("square-items", 2, _square_items,
             "only the pixel probes at an item's corner can see it"),
    Mutation("duration", 3, _token("defaultDuration", "150ms")),
    Mutation("easing", 3, _token("defaultEasing", "linear")),
)


class ListComponent(Component):
    def specimens(self) -> list[Specimen]:
        from harness import gallery
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for variant, (fragment, states) in VARIANTS.items():
            classes = re.match(r'<\w+ class="([^"]*)"', fragment).group(1)
            el = gallery.extract_elements(fragment, {variant: classes})[variant]
            out.append(Specimen(id=f"list-{variant}", variant=variant, tag=el.tag,
                                classes=classes, inner_html=el.inner_html, text=el.text,
                                states=states, cell_px=FLOAT_CELL if variant in FLOATED else None))
        return out

    def browser_state(self, state: str) -> BrowserState:
        if state == "default":
            return BrowserState()
        kind, _, n = state.partition("-")
        pseudo = ("hover", "active") if kind == "pressed" else ("hover",)
        return BrowserState(force=((f".item:nth-child({n})", pseudo),))

    def probe_points(self, img, style):
        o = OUTSET
        w = img.size[0] - 2 * o
        return {"right": (o + w - 3, o + 4)}

    def probe_points_for(self, specimen_id, img, style):
        """Image coordinates: the list's border box starts at (OUTSET, OUTSET). A
        divided list's two rules; a selection list's item corners (outside the
        7 px radius) and interiors; a bulleted list's first bullet."""
        o = OUTSET
        w = img.size[0] - 2 * o
        pts = self.probe_points(img, style)
        if specimen_id == "list-divided":   # items are 19, 23 px tall: rules at y 19 and 42
            pts.update({"rule-2": (o + w // 2, o + 19), "rule-3": (o + w // 2, o + 42)})
        if specimen_id == "list-selection":  # items are 30 px tall
            pts.update({"corner-1": (o, o), "inside-1": (o + 3, o + 15),
                        "corner-2": (o, o + 30), "inside-2": (o + 3, o + 45),
                        "corner-2-right": (o + w - 1, o + 30),
                        "inside-3": (o + 3, o + 75)})
        if specimen_id.startswith("list-floated"):      # in the first item's box, and beside it
            pts.update({"right": (o + w - 12, o + 40)} if "selection" in specimen_id else {
                "float-1": (o + (w - 30 if specimen_id == "list-floated" else 30), o + 18),
                "beside-1": (o + (w - 64 if specimen_id == "list-floated" else 64), o + 18)})
        if specimen_id == "list-bulleted":   # the dot sits in the margin, left of the box
            pts.update({"bullet": BULLET_PROBE})
        return pts

    def qt_tokens(self):
        from fomantic_qt.list import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.list import ItemSpec, List
        kind = QT_VARIANT.get(specimen.variant, specimen.variant)
        if specimen.variant == "icons":
            items = [ItemSpec(icon=ic, header=h, description=d) for ic, h, d in ICON_ITEMS]
        elif specimen.variant in FLOATED:
            kind, items = FLOATED[specimen.variant]
            items = [ItemSpec(**({"text": body} if isinstance(body, str) else
                                 dict(zip(("icon", "header", "description"), body, strict=True))),
                              **{f"{side}_floated": _coloured_box()}) for side, body in items]
        else:
            items = [ItemSpec(t) for t in ITEMS]
        w = List(items, kind,
                 active=ACTIVE if specimen.variant == "selection" else None,
                 width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication

        from harness import qt_driver
        if state == "default":
            return
        kind, _, n = state.partition("-")
        c = widget.item_rect(int(n) - 1).center()
        pos = QPointF(c.x(), c.y())
        QApplication.sendEvent(widget, QMouseEvent(
            QEvent.Type.MouseMove, pos, widget.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        if kind == "pressed":
            qt_driver.press(widget, pos.toPoint())

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px
        from fomantic_qt.list import ICON_MIN_WIDTH_EM, TOKENS, _len, resolve_root

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        root = resolve_root(widget.variant)
        lay = widget.layout_now()
        ml = widget.margins[3]
        fs = root.font_px
        style = {"backgroundColor": "rgba(0, 0, 0, 0)", "color": css_colour(root.color),
                 "boxShadow": "none", "borderTopLeftRadius": "0px",
                 "paddingTop": "0px", "paddingRight": "0px", "paddingBottom": "0px",
                 "paddingLeft": "0px", "fontSize": fmt_px(fs), "fontWeight": "400",
                 "opacity": "1", "marginLeft": fmt_px(root.margin_left),
                 "marginTop": "0px", "marginBottom": "0px", "display": "block"}
        parts = {}
        for i, (it, spec) in enumerate(zip(lay.items, widget._specs)):
            k = i + 1
            s = widget.item_style(i)
            fg, bg = widget._fg[i].value, widget._bg[i].value   # mid-transition values
            pt, pr, pb, pl = s.padding
            r = fmt_px(s.radius)
            parts[f"item{k}"] = {"rect": rect(it.rect.translated(ml, 0.0)), "style": plain_part({
                "color": css_colour(fg), "backgroundColor": css_colour(bg),
                "borderTopWidth": fmt_px(s.border_top),
                "borderTopColor": css_colour(s.border_colour),
                "borderTopLeftRadius": r, "borderTopRightRadius": r,
                "paddingTop": fmt_px(pt), "paddingRight": fmt_px(pr),
                "paddingBottom": fmt_px(pb), "paddingLeft": fmt_px(pl),
                "lineHeight": fmt_px(s.line_height_css), "display": "list-item"})}
            if (floated := it.left or it.right) is not None:
                parts[f"float{k}"] = {"rect": rect(floated.translated(ml, 0.0)), "style": plain_part({
                    "color": css_colour(colour_of(TOKENS["contentColor"])),       # (a `.content` has its own)
                    "backgroundColor": css_colour(colour_of(FLOAT_COLOUR))})}
            if root.marker is not None:
                ordered = root.marker == "number"
                parts[f"bullet{k}"] = {"style": plain_part({
                    "color": css_colour(colour_of(TOKENS["orderedCountColor"]) if ordered
                                        else fg),
                    "opacity": TOKENS["orderedCountOpacity"] if ordered
                    else TOKENS["bulletOpacity"],
                    "marginLeft": fmt_px(-root.margin_left), "position": "absolute"})}
            if it.icon is not None:
                gap = _len("iconDistance", fs)
                parts[f"icon{k}"] = {"rect": rect(it.icon.translated(ml, 0.0)),
                                     "style": plain_part({
                    "color": css_colour(fg), "fontSize": fmt_px(fs), "display": "table-cell",
                    "minWidth": fmt_px(ICON_MIN_WIDTH_EM * fs), "paddingRight": fmt_px(gap)})}
                parts[f"content{k}"] = {"rect": rect(it.content.translated(ml, 0.0)),
                                        "style": plain_part({
                    "color": css_colour(fg),
                    "paddingLeft": fmt_px(_len("contentDistance", fs)),
                    "display": "table-cell"})}
                parts[f"header{k}"] = {"rect": rect(it.header.translated(ml, 0.0)),
                                       "style": plain_part({
                    "color": css_colour(colour_of(TOKENS["itemHeaderColor"])),
                    "fontWeight": "700", "fontSize": fmt_px(fs),
                    "lineHeight": fmt_px(s.line_height_css), "display": "block"})}
                if it.description is not None:
                    parts[f"desc{k}"] = {"rect": rect(it.description.translated(ml, 0.0)),
                                         "style": plain_part({
                        "color": css_colour(colour_of(TOKENS["itemDescriptionColor"])),
                        "fontSize": fmt_px(fs), "lineHeight": fmt_px(s.line_height_css),
                        "display": "block"})}
        return {"style": style, "parts": parts, "box": widget.box_dict()}

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.list import declared_transitions
        return declared_transitions(widget)

    def qt_frame_values(self, widget):
        from PySide6.QtGui import QColor
        out = {}
        for i in range(widget.count()):
            out[f"i{i + 1}-bg"] = widget._bg[i].value.name(QColor.NameFormat.HexArgb)
            out[f"i{i + 1}-color"] = widget._fg[i].value.name(QColor.NameFormat.HexArgb)
        return out


def _coloured_box():
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QWidget
    w = QWidget()
    w.setFixedSize(*FLOAT_SIZE)
    palette = w.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(FLOAT_COLOUR))
    w.setPalette(palette)
    w.setAutoFillBackground(True)
    return w


def colour_of(text: str):
    from fomantic_qt._css import colour
    return colour(text)


# The dot is 6 px wide (columns 4-9 of the browser's capture, 3-8 of Qt's: the box is
# at x = 41.5, which the browser crops down and Qt rounds up, one pixel apart) and
# rows 26-31; this point is inside it in both.
BULLET_PROBE = (6, 28)

COMPONENT = ListComponent(
    name="list",
    fomantic_type="element",
    fomantic_name="list",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "list", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * (len(VARIANTS) - len(FLOATED)) + FLOAT_CELL * len(FLOATED)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=("marginLeft", "marginTop", "marginBottom", "display"),
    capture_outset=OUTSET,
    transitions=(TransitionSample("list-selection", "hover-1"),),
    timing_specimen="list-selection",
    timing_parts=("item1", "item2", "item3"),
    frame_values=tuple(FrameValue(f"i{k}-{n}", f"item{k}", prop, "colour")
                       for k in (1, 2, 3)
                       for n, prop in (("bg", "backgroundColor"), ("color", "color"))),
    mutations=MUTATIONS,
)

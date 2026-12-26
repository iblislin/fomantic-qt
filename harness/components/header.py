# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.header`: h1-h5, the content sizes mini to massive,
dividing, `sub header`, a header with an icon and content (with and without a
`sub header`), and disabled.

Own markup (the markup policy in harness.component): one fragment per
specimen, written from header.css's class names. Several specimens share a
class set (`ui header` is h1-h5 and the icon headers), which the class-set
extractor cannot tell apart, so each fragment is extracted on its own;
``self.extract()`` still runs once over the whole markup, which is what
checks that every class is one the component's css files name. Every gallery
header is its cell's only child, so header.css's `:first-child` and
`:last-child` margins apply (the Qt widget assumes the same).
"""

from __future__ import annotations

from harness.component import Component, Mutation, Part, Specimen, TokenSpec

from fomantic_qt import header as _header

TEXT = "Header"
ICON_TEXT, SUB_TEXT = "Account Settings", "Manage your preferences"
ICON = '<i class="settings icon"></i>'
COLOURS = ("primary", "secondary", "red", "orange", "yellow", "olive", "green", "teal", "blue",
           "violet", "purple", "pink", "brown", "grey", "black")

# variant -> (fragment, Header kwargs, states)
VARIANTS: dict[str, tuple[str, dict, tuple[str, ...]]] = {
    **{t: (f'<{t} class="ui header">{TEXT}</{t}>', {"tag": t}, ("default",))
       for t in _header.TAGS},
    **{s: (f'<div class="ui {s} header">{TEXT}</div>', {"size": s}, ("default",))
       for s in _header.SIZES},
    "dividing": (f'<h1 class="ui dividing header">{TEXT}</h1>',
                 {"tag": "h1", "dividing": True}, ("default",)),
    "dividing-h3": (f'<h3 class="ui dividing header">{TEXT}</h3>',
                    {"tag": "h3", "dividing": True}, ("default",)),
    "sub": (f'<div class="ui sub header">{TEXT}</div>', {"sub": True}, ("default",)),
    "icon": (f'<h2 class="ui header">{ICON}<div class="content">{ICON_TEXT}</div></h2>',
             {"tag": "h2", "icon": "settings"}, ("default",)),
    "icon-sub": (f'<h2 class="ui header">{ICON}<div class="content">{ICON_TEXT}'
                 f'<div class="sub header">{SUB_TEXT}</div></div></h2>',
                 {"tag": "h2", "icon": "settings", "sub_text": SUB_TEXT}, ("default",)),
    "disabled": (f'<div class="ui disabled header">{TEXT}</div>',
                 {"disabled": True}, ("disabled",)),
    # `ui red header`: each colour, and the forms that a colour meets
    **{c: (f'<div class="ui {c} header">{TEXT}</div>', {"colour": c}, ("default",)) for c in COLOURS},
    "red-dividing": (f'<h1 class="ui red dividing header">{TEXT}</h1>',
                     {"tag": "h1", "dividing": True, "colour": "red"}, ("default",)),
    "teal-icon-sub": (f'<h2 class="ui teal header">{ICON}<div class="content">{ICON_TEXT}'
                      f'<div class="sub header">{SUB_TEXT}</div></div></h2>',
                      {"tag": "h2", "icon": "settings", "sub_text": SUB_TEXT, "colour": "teal"},
                      ("default",)),
    "orange-sub": (f'<div class="ui orange sub header">{TEXT}</div>', {"sub": True, "colour": "orange"},
                   ("default",)),
    "blue-disabled": (f'<div class="ui blue disabled header">{TEXT}</div>',
                      {"disabled": True, "colour": "blue"}, ("disabled",)),
}
MARKUP = "\n".join(frag for frag, _, _ in VARIANTS.values())
# One class set per element of MARKUP that self.extract() can find.
WANTED = {"header": "ui header", "dividing": "ui dividing header", "sub": "ui sub header",
          "disabled": "ui disabled header", **{s: f"ui {s} header" for s in _header.SIZES},
          **{c: f"ui {c} header" for c in COLOURS}}
TEXTS = {"icon": ICON_TEXT, "icon-sub": ICON_TEXT, "teal-icon-sub": ICON_TEXT}
BORDERS = tuple(f"border{s}{k}" for k in ("Width", "Color")
                for s in ("Top", "Right", "Bottom", "Left"))
VIEWPORT_W = 400
PAGE_PAD = 16

TOKEN_SPECS: tuple[TokenSpec, ...] = (
    TokenSpec("emSize", "length"),
    TokenSpec("fontWeight", "weight"),
    TokenSpec("lineHeight", "length"),
    TokenSpec("bottomMargin", "length"),
    TokenSpec("firstMargin", "length"),
    TokenSpec("textColor", "colour"),
    TokenSpec("mutedTextColor", "colour"),
    TokenSpec("borderColor", "colour"),
    TokenSpec("disabledOpacity", "number"),
    *(TokenSpec(t, "length") for t in _header.TAGS),
    *(TokenSpec(f"{s}FontSize", "length") for s in _header.SIZES),
    *(TokenSpec(f"{t}SubHeaderFontSize", "length") for t in _header.TAGS),
    TokenSpec("subHeadingFontSize", "length"),
    TokenSpec("subHeadingDistance", "length"),
    TokenSpec("subHeadingFontWeight", "weight"),
    TokenSpec("subHeaderLineHeight", "length"),
    TokenSpec("iconSize", "length"),
    TokenSpec("iconMargin", "length"),
    TokenSpec("dividedBorderWidth", "length"),
    TokenSpec("dividedBorderPadding", "length"),
    # `ui icon header`, compared inside the `segment-placeholder` component's specimens
    TokenSpec("iconHeaderSize", "length"),
    TokenSpec("iconHeaderMargin", "length"),
    TokenSpec("iconHeaderOpacity", "number"),
    TokenSpec("iconHeaderTopMargin", "length"),
    TokenSpec("iconHeaderBottomMargin", "length"),
    TokenSpec("iconHeaderFirstMargin", "length"),
    TokenSpec("subHeaderFontSize", "length"),
    TokenSpec("dividedColoredBorderWidth", "length"),
    TokenSpec("primaryColor", "colour"),
    TokenSpec("secondaryColor", "colour"),
    *(TokenSpec(c, "colour") for c in COLOURS[2:]),
)


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import header
        old = header.TOKENS[name]
        header.TOKENS[name] = value
        return f"header.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _sub_keeps_case() -> str:
    """A cascade bug: `.ui.sub.header` loses its `text-transform: uppercase`."""
    from fomantic_qt import header
    original = header.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        s.text_transform = "none"
        return s
    header.resolve = resolve
    return "resolve: the standalone sub header is not uppercased"


def _sub_header_coloured() -> str:
    """A cascade bug: the `.sub.header` inside a coloured header takes its colour."""
    from fomantic_qt import header
    original = header.resolve

    def resolve(*a, **kw):
        s = original(*a, **kw)
        if kw.get("colour"):
            s.sub_color = header.QColor(s.box.color)
        return s
    header.resolve = resolve
    return "resolve: the sub header has the colour of the header"


MUTATIONS = (
    Mutation("token-red", 1, _token("red", "#db2829")),
    Mutation("coloured-rule", 2, _token("dividedColoredBorderWidth", "1px")),
    Mutation("coloured-sub", 2, _sub_header_coloured),
    Mutation("token-colour", 1, _token("borderColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("line-height", 2, _token("lineHeight", "1.4em"), "taller lines, every header"),
    Mutation("dividing-padding", 2, _token("dividedBorderPadding", "4px")),
    Mutation("disabled-opacity", 2, _token("disabledOpacity", "0.5")),
    Mutation("cascade", 2, _sub_keeps_case, "a cascade bug no token reveals"),
    Mutation("icon-margin", 2, _token("iconMargin", "13px"),
             "the content cell starts 2.5 px later: only the part rects see it"),
)


class HeaderComponent(Component):
    def specimens(self) -> list[Specimen]:
        import re

        from harness import gallery
        self.extract()  # the unknown-class check over the whole markup
        out = []
        for variant, (fragment, _, states) in VARIANTS.items():
            classes = re.match(r'<\w+ class="([^"]*)"', fragment).group(1)
            el = gallery.extract_elements(fragment, {variant: classes})[variant]
            out.append(Specimen(
                id=f"header-{variant}", variant=variant, tag=el.tag, classes=classes,
                inner_html=el.inner_html, text=TEXTS.get(variant, TEXT), states=states,
                disabled=variant == "disabled"))
        return out

    def probe_points(self, img, style):
        """Right of the text (white), and for a dividing header the padding row
        above the rule and the rule's own row."""
        w, h = img.size
        pts = {"right": (w - 3, h // 2)}
        if style["borderBottomWidth"] != "0px":
            pts.update({"padding": (w // 2, h - 3), "rule": (w // 2, h - 1)})
        return pts

    def probe_points_for(self, specimen_id, img, style):
        """The rule's row is probed on the h1 dividing header only: the h3's box is
        23.14 + 3 + 1 px tall at a fractional offset (its first-child margin is
        -2.57 px), so the browser snaps the rule to a row below the cropped image
        and Qt, at a whole pixel, cannot reproduce that. Its declared border and
        padding are still compared exactly."""
        pts = self.probe_points(img, style)
        if specimen_id == "header-dividing-h3":
            pts.pop("rule", None)
        return pts

    def qt_tokens(self):
        from fomantic_qt.header import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.header import Header
        w = Header(specimen.text, width=VIEWPORT_W - 2 * PAGE_PAD, parent=parent,
                   **VARIANTS[specimen.variant][1])
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        pass

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import plain_part
        from fomantic_qt._css import css_colour, fmt_px

        def rect(r):
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        s = widget.style_now()
        lay = widget.layout_now()
        b = s.box
        style = {**b.css(), **b.border_css(), "marginTop": fmt_px(s.margin_top),
                 "marginBottom": fmt_px(s.margin_bottom), "lineHeight": fmt_px(s.line_height_css),
                 "textTransform": s.text_transform}
        parts = {}
        text = css_colour(b.color)
        if lay.icon is not None:
            parts["icon"] = {"rect": rect(lay.icon), "style": plain_part(
                {"color": text, "fontSize": fmt_px(s.icon_font_px)})}
            parts["content"] = {"rect": rect(lay.content), "style": plain_part(
                {"color": text, "fontSize": fmt_px(s.font_px), "fontWeight": str(b.font_weight)})}
        if lay.sub is not None:
            parts["sub"] = {"rect": rect(lay.sub), "style": plain_part(
                {"color": css_colour(s.sub_color), "fontSize": fmt_px(s.sub_font_px),
                 "fontWeight": "400", "lineHeight": fmt_px(s.sub_line_height_css),
                 "textTransform": "none"})}
        return {"style": style, "parts": parts, "box": widget.box_dict()}


COMPONENT = HeaderComponent(
    name="header",
    fomantic_type="element",
    fomantic_name="header",
    markup=MARKUP,
    wanted=WANTED,
    css=("reset", "site", "header", "icon"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + 60 * len(VARIANTS)),
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("icon", "i.icon", kind="icon", declared=("fontSize",)),
           Part("content", ".content", declared=("fontSize", "fontWeight")),
           Part("sub", ".sub.header", declared=("fontSize", "fontWeight", "lineHeight",
                                                "textTransform"))),
    declared_extra=BORDERS + ("marginTop", "marginBottom", "lineHeight", "textTransform"),
    mutations=MUTATIONS,
)

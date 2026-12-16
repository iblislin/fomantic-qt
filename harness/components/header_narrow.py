# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: a `.ui.header` wrapped by a narrow container (issue #21).

Long Latin and CJK headers, each at three widths (an inline `width` on the header, which as a
block takes it as it would take its container's). A plain header wraps at the width. A header
with an icon is a table of two cells: the icon cell keeps its width, the content cell takes what
is left and its text and `sub header` wrap in it. On the Qt side the widget is
``Header(width=None)``, resized to the width with its ``heightForWidth`` there, so what is
compared is the box, the cells' and the sub header's rects and, on the plain header, the ink of
every line.

The widths keep every word narrower than its block: a browser lets a longer word overflow, a
layout does not give a widget less than its ``minimumSizeHint()`` (tests/test_text_wrap.py).
"""

from __future__ import annotations

from harness.component import Mutation, Specimen
from harness.components import _ink
from harness.components import header as base

WIDTHS = (180, 230, 300)
TEXT = "The recordings of the last meeting"
SUB = "Choose which of them are kept on this computer"
CJK = "上次會議的錄音檔案與逐字稿"
CJK_SUB = "選擇要把哪些檔案保存在這台電腦上"
ICON = '<i class="settings icon"></i>'


def _content(text: str, sub: str | None = None) -> str:
    sub_div = f'<div class="sub header">{sub}</div>' if sub else ""
    return f'{ICON}<div class="content">{text}{sub_div}</div>'


# variant -> (tag, classes, inner markup, Header kwargs)
VARIANTS = {
    "h1": ("h1", "ui header", TEXT, {"text": TEXT, "tag": "h1"}),
    "h3": ("h3", "ui header", TEXT, {"text": TEXT, "tag": "h3"}),
    "dividing": ("h1", "ui dividing header", TEXT, {"text": TEXT, "tag": "h1", "dividing": True}),
    "sub": ("div", "ui sub header", TEXT, {"text": TEXT, "sub": True}),
    "icon": ("h2", "ui header", _content(TEXT), {"text": TEXT, "tag": "h2", "icon": "settings"}),
    "icon-sub": ("h2", "ui header", _content(TEXT, SUB),
                 {"text": TEXT, "tag": "h2", "icon": "settings", "sub_text": SUB}),
    "cjk": ("h1", "ui header", CJK, {"text": CJK, "tag": "h1"}),
    "cjk-icon-sub": ("h2", "ui header", _content(CJK, CJK_SUB),
                     {"text": CJK, "tag": "h2", "icon": "settings", "sub_text": CJK_SUB}),
}
MARKUP = "\n".join(f'<{tag} class="{cls}">{inner}</{tag}>'
                   for tag, cls, inner, _ in VARIANTS.values())
WANTED = {"header": "ui header", "dividing": "ui dividing header", "sub": "ui sub header"}
CELL = 340      # the tallest, the header with an icon and a sub header in 180 px


def _split(specimen_id: str) -> tuple[str, int]:
    variant, _, width = specimen_id.removeprefix("header-narrow-").rpartition("-w")
    return variant, int(width)


def _one_line_height() -> str:
    from fomantic_qt import header
    header.Header.heightForWidth = lambda self, width: self.sizeHint().height()
    return "Header.heightForWidth: the one-line height at every width"


def _floor_is_max_content() -> str:
    from fomantic_qt import header
    header.Header.min_layout_width = lambda self: self.natural_width()
    return "Header.min_layout_width: the max-content width (issue #21)"


def _icon_cell_forgotten() -> str:
    """The content cell wraps at the header's width, as if the icon took none of it."""
    from fomantic_qt import header
    original = header.layout

    def layout(style, width, text, icon, sub_text):
        more = header._icon.cell_width(icon, style.icon_font_px) if icon else 0.0
        return original(style, width + more, text, icon, sub_text)
    header.layout = layout
    return "header.layout: the icon cell's width is not taken off the content cell's"


def _lines_all_on_the_first() -> str:
    from fomantic_qt import header
    original = header.layout

    def layout(*args):
        lay = original(*args)
        lay.lines = lay.lines[:1]
        return lay
    header.layout = layout
    return "header.layout: the lines after the first are laid out and not painted"


MUTATIONS = (
    Mutation("token-colour", 1, base._token("borderColor", "rgba(34, 36, 38, 0.16)")),
    Mutation("one-line-height", 2, _one_line_height,
             "a wrapped header is given the height of one line"),
    Mutation("min-is-max", 2, _floor_is_max_content,
             "the box never gets narrower than the text on one line"),
    Mutation("icon-cell", 2, _icon_cell_forgotten, "only the cells' rects see it"),
    Mutation("unpainted-lines", 2, _lines_all_on_the_first,
             "the boxes are right: only the ink of the second line sees it"),
)


class HeaderNarrowComponent(base.HeaderComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()      # the unknown-class check over the whole markup
        return [Specimen(id=f"header-narrow-{v}-w{w}", variant=v, tag=tag, classes=cls,
                         inner_html=inner, text=kw["text"], states=("default",),
                         attrs={"style": f"width: {w}px"})
                for v, (tag, cls, inner, kw) in VARIANTS.items() for w in WIDTHS]

    def probe_points_for(self, specimen_id, img, style):
        """What the base component probes on a header at a whole px (h1; the others sit at a
        fractional offset), and every line's ink of the Latin one: its colour, and the last row
        of its stems, which a line at another height does not have there."""
        variant, width = _split(specimen_id)
        if variant not in ("h1", "dividing", "cjk"):
            return {}
        points = super().probe_points(img, style)
        points.pop("right")                     # a line of text may reach it
        if variant == "cjk":                    # the CJK face is the machine's
            return points
        from fomantic_qt import header
        from fomantic_qt._box import baseline, text_width
        kw = {k: v for k, v in VARIANTS[variant][3].items() if k != "text"}
        s = header.resolve(**kw)
        lay = header.layout(s, float(width), TEXT, None, None)
        runs = []
        for k, line in enumerate(header.wrap(TEXT, float(width), s.font_px, 700)):
            y = baseline(lay.text.y() + k * s.line_height, s.line_height, s.font_px, 700)
            runs.append((s.font_px, text_width(line, s.font_px, 700), lay.text.x(), y, "ifb"))
        return {**points, **_ink.run_probes(img, runs, ref=(255, 255, 255))}

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.header import Header
        variant, width = _split(specimen.id)
        w = Header(width=None, parent=parent, **VARIANTS[variant][3])
        w.resize(width, w.heightForWidth(width))    # what a layout of that width does
        return w


COMPONENT = HeaderNarrowComponent(
    name="header-narrow",
    fomantic_type="element",
    fomantic_name="header",
    markup=MARKUP,
    wanted=WANTED,
    css=base.COMPONENT.css,
    viewport=(400, 2 * base.PAGE_PAD + CELL * len(VARIANTS) * len(WIDTHS)),
    cell_px=CELL,
    page_pad_px=base.PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.COMPONENT.parts,
    declared_extra=base.COMPONENT.declared_extra,
    mutations=MUTATIONS,
)

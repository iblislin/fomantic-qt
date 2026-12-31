# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for the `a` of Fomantic-UI (``fomantic_qt.link``): a link alone, links in a
paragraph, a link over the end of a line, a larger text, and a link in an `.inverted.segment`.

Own markup (the markup policy in harness.component): an `a` needs no class. A link alone is in a
`span`, so that each specimen is a root with its links as parts. The inverted one is a real
`ui inverted segment` without its padding, margin and corners: its rules give the colour of the text
and the background, and there is no rule of it for an `a`.

States of the first link of a specimen: default, hover, active (under the pointer and pressed) and
focus (`:focus-visible`, the ring that Chromium draws). Compared: the root, each link's box, colour,
font, line height, decoration and cursor, pixel probes on each text run, and on the ring at the
left, above and below each line of the first link (all of them page or background without focus).
"""

from __future__ import annotations

from harness.component import BrowserState, Component, Mutation, Observable, Part, Specimen, TokenSpec
from harness.components._ink import probe_flags, run_probes

VIEWPORT_W = 420
PAGE_PAD = 16
CELL = 70
DARK = (27, 28, 29)             # #1b1c1d
OUTSET = 3
FLAT = "margin: 0; padding: 0; border-radius: 0"


def _link(text: str, target: str):
    from fomantic_qt.link import TextLink
    return TextLink(text, target)


def _parts_of(name: str) -> tuple:
    if name == "default":
        return (_link("Read the manual", "#a"),)
    if name == "wrap":
        return ("Some text with ", _link("a link that goes over the end of a line", "#c"), " and more.")
    if name == "inverted":
        return ("Some text with ", _link("a link", "#d"), " on a dark segment.")
    return ("Read the ", _link("manual", "#a"), " first, then ask ", _link("the forum", "#b"), ".")


# variant -> (root tag, class list, style, width, context px, states)
STATES = ("default", "hover", "active", "focus")
VARIANTS = {
    "default": ("span", "", "", None, None, STATES),
    "text": ("p", "", "margin: 0; width: 300px", 300.0, None, STATES),
    "wrap": ("p", "", "margin: 0; width: 200px", 200.0, None, STATES),
    "large": ("p", "", "margin: 0; width: 300px; font-size: 18px", 300.0, 18.0, ("default", "focus")),
    "inverted": ("div", "ui inverted segment", f"{FLAT}; width: 300px", 300.0, None, STATES),
}


def inner_html(parts) -> str:
    return "".join(p if isinstance(p, str) else f'<a href="{p.target}">{p.text}</a>' for p in parts)


MARKUP = "\n".join(f'<{tag} class="{cls}">{inner_html(_parts_of(n))}</{tag}>'
                   for n, (tag, cls, *_) in VARIANTS.items())


def _token_specs() -> tuple[TokenSpec, ...]:
    from fomantic_qt.link import TOKENS
    return tuple(TokenSpec(n, "colour" if n.endswith("Color") else
                           "text" if n.endswith("Underline") else "length") for n in TOKENS)


LINK_DECLARED = ("fontSize", "fontWeight", "lineHeight", "textDecorationLine", "cursor")
PARTS = tuple(Part(f"link{k}", f":scope > a:nth-of-type({k})", declared=LINK_DECLARED) for k in (1, 2))


# -- mutations -------------------------------------------------------------------------------

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import link
        old = link.TOKENS[name]
        link.TOKENS[name] = value
        return f"link.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _constant(name: str, value):
    def apply() -> str:
        from fomantic_qt import link
        old = getattr(link, name)
        setattr(link, name, value)
        return f"link.{name}: {old} -> {value}"
    return apply


def _no_ring() -> str:
    from fomantic_qt import link
    link._paint_ring = lambda *args: None
    return "link._paint_ring: a focused link has no ring"


def _ring_after_a_click() -> str:
    from fomantic_qt import link
    original = link._Anchor.focusInEvent

    def focus_in(self, event):
        original(self, event)
        self.ring = True
    link._Anchor.focusInEvent = focus_in
    return "_Anchor.focusInEvent: a click shows the ring too"


def _text_low() -> str:
    from fomantic_qt import link
    original = link.draw_text

    def draw_text(p, pos, text):
        pos.setY(pos.y() + 1)
        original(p, pos, text)
    link.draw_text = draw_text
    return "link.draw_text: the text is 1 px lower than its boxes"


def _hover_paints_nothing() -> str:
    """A paint-only bug: the declared colour of the hovered link is right, its pixels are not."""
    from fomantic_qt import link
    original = link.resolve

    def resolve(*args, **kw):
        import dataclasses
        s = original(*args, **kw)
        return dataclasses.replace(s, hover=s.link)
    link.resolve = resolve
    return "link.resolve: the hover colour is the colour at rest"


def _no_enter() -> str:
    from fomantic_qt import link
    link._Anchor.keyPressEvent = lambda self, event: None
    return "_Anchor.keyPressEvent: Enter opens nothing"


def _no_click() -> str:
    from fomantic_qt import link
    link._Anchor.mouseReleaseEvent = lambda self, event: None
    return "_Anchor.mouseReleaseEvent: a click opens nothing"


def _no_hover() -> str:
    from fomantic_qt import link
    link._Anchor.enterEvent = lambda self, event: None
    return "_Anchor.enterEvent: the pointer changes no link"


def _one_tab_stop() -> str:
    from PySide6.QtCore import Qt

    from fomantic_qt import link
    original = link._Anchor.__init__

    def init(self, parent, index):
        original(self, parent, index)
        if index:
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
    link._Anchor.__init__ = init
    return "_Anchor: Tab goes to the first link only"


MUTATIONS = (
    Mutation("token-colour", 1, _token("linkColor", "#4183c5")),
    Mutation("token-hover", 1, _token("linkHoverColor", "#1e70c0")),
    Mutation("link-colour", 2, _token("linkColor", "#4183c9")),
    Mutation("hover-colour", 2, _hover_paints_nothing),
    Mutation("line-height", 2, _token("lineHeight", "1.6em"), "the lines of a paragraph move"),
    Mutation("no-ring", 2, _no_ring, "only the pixels of the ring see it"),
    Mutation("ring-colour", 2, _constant("RING", "#3b99fc")),
    Mutation("ring-halo", 2, _constant("RING_HALO", "#808080")),
    Mutation("text-low", 2, _text_low),
    Mutation("enter-ignored", 4, _no_enter),
    Mutation("click-ignored", 4, _no_click),
    Mutation("hover-ignored", 4, _no_hover),
    Mutation("one-tab-stop", 4, _one_tab_stop),
    Mutation("ring-after-a-click", 4, _ring_after_a_click),
)


class LinkComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"link-{v}", variant=v, tag=tag, classes=cls, inner_html=inner_html(_parts_of(v)),
                         text="", states=states, attrs={"style": style} if style else {})
                for v, (tag, cls, style, _, _, states) in VARIANTS.items()]

    def browser_state(self, state: str) -> BrowserState:
        pseudo = {"default": (), "hover": ("hover",), "active": ("hover", "active"),
                  "focus": ("focus", "focus-visible")}[state]
        return BrowserState(force=(("a", pseudo),))

    def probe_points_for(self, specimen_id, img, style):
        from fomantic_qt import link as L
        v = specimen_id.removeprefix("link-")
        _, cls, _, width, context_px, _ = VARIANTS[v]
        st = L.resolve(False, context_px)
        parts = _parts_of(v)
        if width is None:
            width = 1000.0
        lay = L.layout(st, width, parts, inline=v == "default")
        ref = DARK if "inverted" in cls else (255, 255, 255)
        # (``run_probes`` looks 1 px left and 2 px right of a run: the runs here touch, so each is
        # probed inside itself. A full stop alone has no fully covered pixel at this size.)
        runs = [(st.font_px, f.rect.width() - 3, OUTSET + f.rect.x() + 1, OUTSET + int(f.baseline + 0.5),
                 probe_flags(st.font_px, 400) if any(c.isalnum() for c in f.text) else "")
                for f in lay.fragments]
        pts = run_probes(img, runs, ref)
        for i, r in enumerate(lay.rects(0)):
            left, top, bottom = OUTSET + round(r.left()), OUTSET + round(r.top()), OUTSET + round(r.bottom())
            middle = (top + bottom) // 2
            for name, at in (("left", (left - 2, middle)), ("halo-left", (left - 3, middle)),
                             ("top", (left + 5, top - 2)), ("halo-top", (left + 5, top - 3)),
                             ("bottom", (left + 5, bottom + 1)), ("halo-bottom", (left + 5, bottom + 2))):
                # (the ring of the next line lies over the edge between two lines)
                if (name.endswith("bottom") and i < len(lay.rects(0)) - 1) or (name.endswith("top") and i):
                    continue
                if 0 <= at[0] < img.width and 0 <= at[1] < img.height:
                    pts[f"ring-{name}-{i}"] = at
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("link probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.link import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.link import Link, LinkText
        v = specimen.variant
        _, cls, _, width, context_px, _ = VARIANTS[v]
        if v == "default":
            link = _parts_of(v)[0]
            w = Link(link.text, link.target, parent=parent)
        else:
            make = _on_dark(LinkText) if "inverted" in cls else LinkText
            w = make(_parts_of(v), width=width, context_px=context_px, inverted="inverted" in cls,
                     parent=parent)
        w.resize(w.sizeHint())
        return w

    def qt_set_state(self, widget, state):
        from PySide6.QtCore import Qt
        widget.harness_state = state
        widget.set_hover(0 if state in ("hover", "active") else None)
        anchor = widget.link_widget(0)
        if state == "focus":
            anchor.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            anchor.clearFocus()

    def qt_state(self, widget):
        state = widget.state()
        return "active" if state == "hover" and getattr(widget, "harness_state", "") == "active" else state

    def qt_measure(self, widget):
        from PySide6.QtCore import Qt

        from fomantic_qt import link as L
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px

        s = widget.style_now()
        lay = widget.layout_now()
        line_height = fmt_px(float(L.TOKENS["lineHeight"][:-2]) * s.font_px)   # computed, not the LayoutUnit
        parts = {}
        for i in range(len(widget.links())):
            rects = lay.rects(i)
            union = rects[0]
            for r in rects[1:]:
                union = union.united(r)
            union = union.translated(OUTSET, OUTSET)
            hand = widget.link_widget(i).cursor().shape() == Qt.CursorShape.PointingHandCursor
            parts[f"link{i + 1}"] = {
                "rect": {"x": union.x(), "y": union.y(), "width": union.width(), "height": union.height()},
                "style": plain_part({
                    "color": css_colour(widget.link_colour(i)), "fontSize": fmt_px(s.font_px),
                    "fontWeight": "400", "lineHeight": line_height,
                    "textDecorationLine": L.TOKENS["linkHoverUnderline" if i == widget.hover_index()
                                                   else "linkUnderline"],
                    "cursor": "pointer" if hand else "auto"})}
        background = getattr(widget, "background", None)
        from PySide6.QtGui import QColor
        style = {**Box(background=background or QColor(0, 0, 0, 0), color=s.colour, font_px=s.font_px).css(),
                 "lineHeight": line_height, "textDecorationLine": "none", "cursor": "auto"}
        return {"style": style, "parts": parts, "box": widget.box_dict()}

    def qt_activated(self, widget):
        return widget.linkActivated

    def qt_part_at(self, widget, part):
        anchor = widget.link_widget(int(part.removeprefix("link")) - 1)
        first = widget.layout_now().rects(anchor.index)[0].translated(OUTSET, OUTSET)
        return anchor, first.center().toPoint() - anchor.pos()

    def qt_focused_link(self, widget):
        return widget.focused_link()

    def qt_hover_link(self, widget):
        return widget.hover_index()

    def qt_ring(self, widget):
        return any(a.hasFocus() and a.ring for a in map(widget.link_widget, range(len(widget.links()))))

    def qt_link_colours(self, widget):
        out = []
        for i in range(len(widget.links())):
            c = widget.link_colour(i)
            out.append(f"{c.red()},{c.green()},{c.blue()}")
        return "|".join(out)


def _on_dark(base):
    """``base`` on the background of the `.inverted.segment`, which the specimen is in the browser."""
    from PySide6.QtGui import QColor, QPainter

    class OnDark(base):
        background = QColor(*DARK)

        def paintEvent(self, event):  # noqa: N802
            p = QPainter(self)
            p.fillRect(self.box_rect(), self.background)
            p.end()
            super().paintEvent(event)

    return OnDark


COMPONENT = LinkComponent(
    name="link",
    fomantic_type="global",
    fomantic_name="site",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "segment"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=_token_specs(),
    parts=PARTS,
    declared_extra=("lineHeight", "textDecorationLine", "cursor"),
    capture_outset=OUTSET,
    scenario_parts={"link1": ":scope > a:nth-of-type(1)", "link2": ":scope > a:nth-of-type(2)"},
    observables=(
        Observable("focused-link", "[...el.querySelectorAll('a')].indexOf(document.activeElement)",
                   "qt_focused_link"),
        Observable("hover-link", "[...el.querySelectorAll('a')].findIndex(a => a.matches(':hover'))",
                   "qt_hover_link"),
        Observable("ring", "!!el.querySelector('a:focus-visible')", "qt_ring"),
        Observable("link-colours", "[...el.querySelectorAll('a')].map(a => getComputedStyle(a).color"
                   ".match(/\\d+/g).slice(0, 3).join(',')).join('|')", "qt_link_colours"),
    ),
    mutations=MUTATIONS,
)

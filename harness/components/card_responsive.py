# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: `.ui.cards` at several viewport widths (issue #4).

`ui stackable cards` and `ui <count> doubling cards`, each rendered once per width of
``WIDTHS``: the browser's viewport is resized to the width and the Qt cards are laid out at the
same one. card.css's media queries end at 767.98 px (`stackable`, the mobile `doubling`) and at
991.98 px (the tablet `doubling`), so the widths sit on both sides of 768 and 992 (767 / 768
and 991 / 992), plus 375, 1024 and 1440. Every row is named after its specimen
(``card-doubling-four-w768``), so a failure says which width.

The cards are those of ``harness.components.card`` (a card with an image, a content and an
extra line, a plain one, short ones), their markup, parts and measuring are that component's;
the page is 24 px padded instead of 100, so that a 375 px viewport leaves a card some room.
Compared: every card's box, margins and width, the image, content, header, meta, description
and extra rects, their declared text style, and pixel probes on each card's body, ring and
shadow.
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen, at_widths
from harness.components import card as base
from harness.components.card import (COMPACT, FULL, OUTSET, PLAIN, CardComponent, _card_html, _cls,
                                     _measure, card)

PAGE_PAD = 24                   # more than the 18 px a shadow reaches
WIDTHS = (375, 767, 768, 991, 992, 1024, 1440)
SLACK_PX = 2 * OUTSET + 40

# variant -> dict(cls, cards, opts): the root `ui` element's classes, the cards and fomantic_qt's
# options. The doubling counts are the ones card.css has a rule for (the tablet block has no
# `seven`, and writes `eight` twice).
VARIANTS: dict[str, dict] = {
    "stackable": {"cls": "ui stackable cards", "cards": [FULL, PLAIN, COMPACT],
                  "opts": {"stackable": True}},
    "stackable-three": {"cls": "ui three stackable cards", "cards": [COMPACT] * 4,
                        "opts": {"stackable": True, "count": "three"}},
}
for _count, _n in (("two", 3), ("three", 4), ("four", 5), ("five", 6), ("six", 7),
                   ("seven", 8), ("eight", 9), ("ten", 11)):
    VARIANTS[f"doubling-{_count}"] = {
        "cls": f"ui {_count} doubling cards", "cards": [COMPACT] * _n,
        "opts": {"doubling": True, "count": _count}}
# (no `meta` line in the narrowest cards: a meta line that does not fit wraps between its inline
# spans in a browser, and fomantic_qt.card lays it out as one line, a limit of `card` itself)
VARIANTS["doubling-image"] = {
    "cls": "ui three doubling cards",
    "cards": [card(image=True, meta=(), extra=base.EXTRA), COMPACT,
              card(image=True, meta=(), description=base.SHORT, extra=()), COMPACT],
    "opts": {"doubling": True, "count": "three"}}


# `horizontal` (the image beside the content, `width: 400px` held to `max-width: 100%`): a single
# card, which is its own specimen root, and a group of two equally tall cards (a card shorter
# than its row would be stretched, and a horizontal one shares the extra height among its flex
# lines: not ported). The short description keeps the meta line, which has to fit the 177 px
# content a 375 px viewport leaves it, in one line.
_HORIZONTAL = card(image=True, description=base.SHORT)
VARIANTS["horizontal-card"] = {"cls": "ui horizontal card", "cards": [_HORIZONTAL],
                               "opts": {"group": False, "horizontal": True}}
VARIANTS["horizontal-plain"] = {"cls": "ui horizontal card",
                                "cards": [card(description=base.SHORT)],
                                "opts": {"group": False, "horizontal": True}}
VARIANTS["horizontal-cards"] = {"cls": "ui horizontal cards", "cards": [_HORIZONTAL] * 2,
                                "opts": {"horizontal": True}}


def _is_group(v: dict) -> bool:
    return v["opts"].get("group", True)


def _cards_html(v: dict) -> str:
    return "".join(f'<div class="{" ".join(x for x in ("card", _cls(c)) if x)}">'
                   f'{_card_html(c)}</div>' for c in v["cards"])


def inner_html(v: dict) -> str:
    """The specimen root's content: the cards in their `ui cards` group, or a single card's
    own parts (the root is the card)."""
    if not _is_group(v):
        return _card_html(v["cards"][0])
    return f'<div class="{v["cls"]}">{_cards_html(v)}</div>'


MARKUP = "\n".join(f'<div class="{v["cls"]}">{_cards_html(v) if _is_group(v) else inner_html(v)}'
                   f'</div>' for v in VARIANTS.values())


def _avail(width: int) -> float:
    return float(width - 2 * PAGE_PAD)


def _options(variant: str, width: int) -> dict:
    return {"group": True, **VARIANTS[variant]["opts"], "avail": _avail(width),
            "viewport_width": float(width)}


def specs_of(variant: str):
    from fomantic_qt.card import CardSpec
    out = []
    for c in VARIANTS[variant]["cards"]:
        out.append(CardSpec(header=c["header"], image=base._qt_image() if c["image"] else None,
                            header_link=c["header_link"], meta=tuple(c["meta"]),
                            description=tuple(c["description"]), extra=tuple(c["extra"]),
                            colour=c["colour"], raised=c["raised"]))
    return out


def arrangement(variant: str, width: int):
    """The Qt arrangement of a variant at a width (no widget): what the probes are placed from."""
    from fomantic_qt.card import arrange
    return arrange(specs_of(variant), **_options(variant, width))


@functools.lru_cache(maxsize=None)
def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the variant at EVERY width: the page holds all the specimens at
    once and the viewport is resized under all of them (cards stack tallest at 375 px)."""
    from harness import qt_driver
    qt_driver.app()   # measuring text needs the application, and the plan is made before it
    return int(max(arrangement(spec.variant, w).box.height() for w in WIDTHS)) + SLACK_PX


# -- mutations: each edits the live library before any widget is built -----

def _edge(token: str, value: str):
    def apply() -> str:
        from fomantic_qt import card as K
        old = K.TOKENS[token]
        K.TOKENS[token] = value
        return f"card.TOKENS[{token!r}]: {old} -> {value}"
    return apply


def _stack_ignored() -> str:
    from fomantic_qt import card as K
    original = K.arrange

    def arrange(specs, **kw):
        kw["stackable"] = False
        return original(specs, **kw)
    K.arrange = arrange
    return "arrange: a `stackable` group is laid out as a flex row"


def _doubling_ignored() -> str:
    from fomantic_qt import card as K
    original = K.arrange

    def arrange(specs, **kw):
        kw["doubling"] = False
        return original(specs, **kw)
    K.arrange = arrange
    return "arrange: a `doubling` group is laid out as its plain `ui <count> cards`"


def _doubling_table(device: str, count: str, value: tuple):
    def apply() -> str:
        from fomantic_qt import card as K
        table = getattr(K, f"DOUBLING_{device.upper()}")
        old = table[count]
        table[count] = value
        return f"card.DOUBLING_{device.upper()}[{count!r}]: {old} -> {value}"
    return apply


def _stack_gap() -> str:
    """A margin bug: the margins between stacked cards do not collapse (2em, not 1em)."""
    from fomantic_qt import card as K
    original = K._arrange_stacked

    def stacked(specs, avail, gm, gml, group_w, font_px, link, flags):
        a = original(specs, avail, gm, gml, group_w, font_px, link, flags)
        for k, pl in enumerate(a.cards):
            pl.rect.translate(0.0, k * font_px)
        return a
    K._arrange_stacked = stacked
    return "_arrange_stacked: the margins between stacked cards add up"


def _horizontal_overflows() -> str:
    """A cascade bug: a horizontal card ignores its `max-width: 100%`."""
    from fomantic_qt import card as K
    K.horizontal_width = lambda container: float(K.px(K.TOKENS["horizontalWidth"]))
    return "horizontal_width: a horizontal card is 400 px wide whatever its container"


MUTATIONS = (
    Mutation("token-edge", 1, _edge("largestMobileScreen", "768.98px")),
    Mutation("horizontal-image", 2, _edge("horizontalImageWidth", "140px"),
             "a horizontal card's image is 10 px narrower and its content 10 px wider"),
    Mutation("horizontal-max-width", 2, _horizontal_overflows,
             "a horizontal card is 400 px wide in a 327 px container: only the w375 rows see it"),
    Mutation("stackable-edge-up", 2, _edge("largestMobileScreen", "768.98px"),
             "768 px is laid out as a mobile screen: only the w768 rows see it"),
    Mutation("stackable-edge-down", 2, _edge("largestMobileScreen", "766.98px"),
             "767 px is laid out as a tablet: only the w767 rows see it"),
    Mutation("tablet-edge-up", 2, _edge("largestTabletScreen", "992.98px"),
             "992 px is laid out as a tablet: only the w992 rows see it"),
    Mutation("tablet-edge-down", 2, _edge("largestTabletScreen", "990.98px"),
             "991 px is laid out as a computer: only the w991 rows see it"),
    Mutation("stack-ignored", 2, _stack_ignored, "a cascade bug no token reveals"),
    Mutation("doubling-ignored", 2, _doubling_ignored, "a cascade bug no token reveals"),
    Mutation("doubling-tablet-five", 2,
             _doubling_table("tablet", "five", ("-1em", "calc(50% - 2em)", "1em")),
             "five doubling cards show two per line on a tablet"),
    Mutation("doubling-mobile-seven", 2,
             _doubling_table("mobile", "seven", ("-1em", "calc(25% - 2em)", "1em")),
             "seven doubling cards show four per line on a mobile screen"),
    Mutation("stack-gap", 2, _stack_gap, "a margin bug no token reveals"),
    Mutation("paint-ring", 2, base._paint_no_ring,
             "the declared box-shadow of the root is untouched: the pixels around it see it"),
)


class CardResponsiveComponent(CardComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        specs = []
        for n, v in VARIANTS.items():
            if _is_group(v):    # the root is a block around the group (see harness.components.card)
                specs.append(Specimen(id=f"card-{n}", variant=n, tag="div", classes="",
                                      inner_html=inner_html(v), text="", states=("default",),
                                      attrs={"style": "display: flow-root"}))
            else:               # a single card is its own root
                specs.append(Specimen(id=f"card-{n}", variant=n, tag="div", classes=v["cls"],
                                      inner_html=inner_html(v), text="", states=("default",)))
        return at_widths(specs, WIDTHS, _cell)

    def probe_points_for(self, specimen_id, img, style):
        """Per card (the first six): a point of its body, the ring at its sides and top and
        below it, and the mean of the shadow's strips. Placed from the Qt arrangement at the
        specimen's width: the rect rows say where the cards are, these say what is painted
        there."""
        stem, _, width = specimen_id.removeprefix("card-").rpartition("-w")
        arr = arrangement(stem, int(width))
        single = not _is_group(VARIANTS[stem])
        o = OUTSET
        pts = {}
        for k, pl in enumerate(arr.cards[:6]):
            ox = o + (0.0 if single else pl.rect.x())      # a single card is the root
            oy = o + (0.0 if single else pl.rect.y())
            x0, y0 = base.round_half_up(ox), base.round_half_up(oy)
            x1 = base.round_half_up(ox + pl.rect.width())
            y1 = base.round_half_up(oy + pl.rect.height())
            mx = (x0 + x1) // 2
            pts[f"c{k}-body"] = (x0 + 7, y1 - 6)
            if pl.layout.horizontal and pl.layout.img is not None:
                # the picture's three bands (the band colours are flat well inside), and the
                # image box's tint below it, where the content is taller than the picture
                img = pl.layout.img
                for b in range(3):
                    pts[f"c{k}-band{b}"] = (x0 + 75, base.round_half_up(oy + img.height() * (
                        b + 0.5) / 3))
                if pl.layout.image.height() > img.height() + 6:
                    pts[f"c{k}-tint"] = (x0 + 75, base.round_half_up(oy + img.height()) + 4)
            pts[f"c{k}-left"] = (x0 - 1, (y0 + y1) // 2)
            pts[f"c{k}-right"] = (x1, (y0 + y1) // 2)
            pts[f"c{k}-top"] = (mx, y0 - 1)
            pts[f"c{k}-ring-below"] = (mx, y1)
            pts[f"c{k}-shadow-near"] = (mx - 20, y1 + 1, mx + 20, y1 + 3)
            pts[f"c{k}-shadow-far"] = (mx - 20, y1 + 3, mx + 20, y1 + 6)
        return pts

    def probe_scales_for(self, specimen_id):
        return ()

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.card import Cards
        return Cards(specs_of(specimen.variant), parent=parent,
                     **_options(specimen.variant, specimen.viewport_w))

    def qt_measure(self, widget):
        from fomantic_qt.card import device
        m = _measure(widget)
        if widget._opts["stackable"] and device(widget._opts["viewport_width"]) == "mobile":
            # the group and its cards are `display: block !important` in a stacked group
            for name, part in m["parts"].items():
                if name == "group" or name.startswith("card"):
                    part["style"]["display"] = "block"
        return m


COMPONENT = CardResponsiveComponent(
    name="card-responsive",
    fomantic_type="view",
    fomantic_name="card",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "card"),
    viewport=(max(WIDTHS), 900),
    cell_px=300,
    page_pad_px=PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.PARTS,
    declared_extra=base.ROOT_EXTRA,
    capture_outset=OUTSET,
    mutations=MUTATIONS,
    lazy_page=True,
)

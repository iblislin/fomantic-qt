# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: `.ui.container` at several viewport widths (issue #4).

The same eight containers as ``harness.components.container`` (plain, `fluid`, `wide`, `text`
and the four aligned text containers around one paragraph), each rendered once per width of
``WIDTHS``: the browser's viewport is resized to the width and the Qt widget is laid out at
the same one. container.css's four media queries (``max-width: 767.98px``, 768 to 991.98,
992 to 1199.98, ``min-width: 1200px``) decide a container's width and centring margins, so
the widths sit on both sides of each edge: 767 / 768, 991 / 992 and 1199 / 1200, plus 375, 1024,
1440 and 1919 / 1920 (container.css has no rule at 1920; the pair shows that nothing changes).

Every row is named after its specimen (``container-wide-w768``), so a failure says which width.
Compared exactly as the single-viewport component compares them: the used width, the centring
margins, the box and the paragraph's and the marker word's rects, the declared text properties
and the blank-corner and blank-strip pixels.
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen, at_widths
from harness.components import container as base
from harness.components.container import PAGE_PAD, TEXT_CONTAINER_MAX, VARIANTS, ContainerComponent

# One on each side of every media query edge (container.css), and a width inside each range
WIDTHS = (375, 767, 768, 991, 992, 1024, 1199, 1200, 1440, 1919, 1920)
SLACK_PX = 48       # room under a specimen, so the next cell never overlaps it


def _height(spec: Specimen, width: int) -> float:
    from fomantic_qt import container
    kwargs = base.VARIANTS[spec.variant][1]
    style = container.resolve(available_width=width - 2 * PAGE_PAD, viewport_width=width,
                              **{k: v for k, v in kwargs.items() if k != "align"})
    return container.layout(style, spec.text, kwargs.get("align")).box.height()


@functools.lru_cache(maxsize=None)
def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the specimen at EVERY width: the page holds all the specimens at
    once and the viewport is resized under all of them, so the paragraph that is tallest at
    375 px must not spill into the next cell when another specimen is measured there."""
    from harness import qt_driver
    qt_driver.app()   # measuring text needs the application, and the plan is made before it
    return int(max(_height(spec, w) for w in WIDTHS)) + SLACK_PX


def _edge(token: str, value: str):
    """A mutation: one of the media query's edges moves by one pixel (a token the Qt
    ``breakpoint`` reads)."""
    def apply() -> str:
        from fomantic_qt import container
        old = container.TOKENS[token]
        container.TOKENS[token] = value
        return f"container.TOKENS[{token!r}]: {old} -> {value}"
    return apply


MUTATIONS = (
    Mutation("token-edge", 1, _edge("largestMobileScreen", "768.98px")),
    Mutation("mobile-edge-up", 2, _edge("largestMobileScreen", "768.98px"),
             "768 px is laid out as a mobile screen: only the w768 rows see it"),
    Mutation("mobile-edge-down", 2, _edge("largestMobileScreen", "766.98px"),
             "767 px is laid out as a tablet: only the w767 rows see it"),
    Mutation("tablet-edge-up", 2, _edge("largestTabletScreen", "992.98px"),
             "992 px is laid out as a tablet: only the w992 rows see it"),
    Mutation("tablet-edge-down", 2, _edge("largestTabletScreen", "990.98px"),
             "991 px is laid out as a small monitor: only the w991 rows see it"),
    Mutation("computer-edge-up", 2, _edge("largestSmallMonitor", "1200.98px"),
             "1200 px is laid out as a small monitor: only the w1200 rows see it"),
    Mutation("computer-edge-down", 2, _edge("largestSmallMonitor", "1198.98px"),
             "1199 px is laid out as a large monitor: only the w1199 rows see it"),
)


class ContainerResponsiveComponent(ContainerComponent):
    def specimens(self) -> list[Specimen]:
        return at_widths(super().specimens(), WIDTHS, _cell)

    def probe_points(self, img, style):
        """The single-viewport probes, but the strips beside a line only where the first line
        is short of the container's full width: the 700 px text container of a viewport that
        leaves it its 700 px (a narrow one wraps the first line right up to the edge)."""
        pts = super().probe_points(img, style)
        if float(style["width"][:-2]) != TEXT_CONTAINER_MAX:
            pts = {k: v for k, v in pts.items() if not k.startswith("blank-")}
        return pts

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.container import Container
        w = Container(specimen.text, available_width=specimen.viewport_w - 2 * PAGE_PAD,
                      viewport_width=specimen.viewport_w, parent=parent,
                      **VARIANTS[specimen.variant][1])
        w.resize(w.sizeHint())
        return w


COMPONENT = ContainerResponsiveComponent(
    name="container-responsive",
    fomantic_type="element",
    fomantic_name="container",
    markup=base.MARKUP,
    wanted=base.WANTED,
    css=base.COMPONENT.css,
    viewport=(max(WIDTHS), 900),
    cell_px=base.CELL_PX,
    page_pad_px=PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.COMPONENT.parts,
    declared_extra=base.COMPONENT.declared_extra,
    mutations=MUTATIONS,
    lazy_page=True,
)

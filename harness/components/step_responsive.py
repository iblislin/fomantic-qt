# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: `.ui.steps` at several viewport widths (issue #4).

step.css stacks the steps on a mobile screen (`max-width: 767.98px`): the row becomes a column
as wide as its widest step, each step has its icon (or counter) over its content, both
centred, the arrow moves to the middle of the bottom edge and points down. Each variant is
rendered once per width of ``WIDTHS``: the browser's viewport is resized to the width and the Qt
steps are laid out at the same one. The widths sit on both sides of the 768 px edge (767 / 768),
plus 375, 991 / 992 (nothing changes there: `tablet stackable` is not ported), 1024 and 1440.
Every row is named after its specimen (``steps-icons-w767``), so a failure says which width.

Steps wrap in a browser when their row is wider than its container, which ``fomantic_qt.step``
does not model; the steps here are short enough to fit the narrowest desktop width (768 px).
Compared as ``harness.components.step`` compares: the root's box and style, every step's rect,
paddings, rules and colours, the icon, content, title and description boxes and fonts, the
arrow's declared size and transform, and pixel probes on backgrounds, rules, arrows and text.
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen, at_widths
from harness.components import step as base
from harness.components.step import OUTSET, StepComponent, _spec

PAGE_PAD = 24
WIDTHS = (375, 767, 768, 991, 992, 1024, 1440)
SLACK_PX = 2 * OUTSET + 40


def _table() -> dict[str, tuple[list, dict, str]]:
    """variant -> (StepSpecs, fomantic_qt options, the root's classes)."""
    return {
        "plain": ([_spec(text="Shipping"), _spec(text="Billing"), _spec(text="Confirm")],
                  {}, "ui steps"),
        "icons": ([_spec(icon="truck", title="Shipping"), _spec(icon="credit card", title="Billing"),
                   _spec(icon="info", title="Confirm")], {}, "ui steps"),
        "states": ([_spec(icon="truck", title="Shipping", description="Choose options",
                          completed=True),
                    _spec(icon="credit card", title="Billing", description="Enter details",
                          active=True),
                    _spec(icon="info", title="Confirm", description="Verify", disabled=True)],
                   {}, "ui steps"),
        "ordered": ([_spec(title="Shipping", description="Choose options"),
                     _spec(title="Billing", description="Enter details", active=True),
                     _spec(title="Confirm")], {"ordered": True}, "ui ordered steps"),
        "small": ([_spec(icon="truck", title="Shipping"),
                   _spec(icon="credit card", title="Billing", active=True)],
                  {"size": "small"}, "ui small steps"),
    }


TABLE = _table()
VARIANTS = tuple(TABLE)
MARKUP = "\n".join(f'<div class="{TABLE[v][2]}">{base.inner_html(v, TABLE[v][0])}</div>'
                   for v in VARIANTS)


def _avail(width: int) -> float:
    return float(width - 2 * PAGE_PAD)


def _layout_at(variant: str, width: int):
    from fomantic_qt import step
    specs, opts, _ = TABLE[variant]
    return step.layout(specs, available_width=_avail(width), viewport_width=float(width), **opts)


@functools.lru_cache(maxsize=None)
def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the variant at EVERY width: the page holds all the specimens at
    once and the viewport is resized under all of them (stacked steps are tallest, at 375 px)."""
    from harness import qt_driver
    qt_driver.app()   # measuring text needs the application, and the plan is made before it
    return int(max(_layout_at(spec.variant, w).box.height() for w in WIDTHS)) + SLACK_PX


# -- mutations: each edits the live library before any widget is built -----

def _edge(token: str, value: str):
    def apply() -> str:
        from fomantic_qt import step
        old = step.TOKENS[token]
        step.TOKENS[token] = value
        return f"step.TOKENS[{token!r}]: {old} -> {value}"
    return apply


def _stack_never() -> str:
    from fomantic_qt import step
    step.is_stacked = lambda viewport_width, unstackable=False: False
    return "is_stacked: the steps are never stacked"


def _arrow_up() -> str:
    """A cascade bug: a stacked step's arrow is turned like a row's (-45 degrees, pointing
    right instead of down)."""
    from fomantic_qt import step
    original = step._layout_stacked

    def stacked(*a, **kw):
        lay = original(*a, **kw)
        for st in lay.steps:
            if st.arrow is not None:
                st.arrow.angle = -45.0
        return lay
    step._layout_stacked = stacked
    return "_layout_stacked: the arrows are turned -45 degrees"


def _left_aligned() -> str:
    """A layout bug: the stacked steps' contents are left aligned in the column, not centred."""
    from fomantic_qt import step
    original_center, original_stacked = step._center, step._layout_stacked
    inside = {"stacked": False}
    step._center = lambda outer, inner: (0.0 if inside["stacked"]
                                         else original_center(outer, inner))

    def stacked(*a, **kw):
        inside["stacked"] = True
        try:
            return original_stacked(*a, **kw)
        finally:
            inside["stacked"] = False
    step._layout_stacked = stacked
    return "_center: a stacked step's content starts at its left padding"


def _paint_arrow_left() -> str:
    """Paint-only bug: a stacked arrow is painted 6 px left of where its rect says."""
    from fomantic_qt import step
    original = step.paint_arrow

    def paint(p, a, background, rule):
        from PySide6.QtCore import QPointF
        if a.angle == 45.0:
            a.centre = QPointF(a.centre.x() - 6.0, a.centre.y())
        original(p, a, background, rule)
    step.paint_arrow = paint
    return "paint_arrow: a stacked step's arrow is 6 px to the left"


MUTATIONS = (
    Mutation("token-edge", 1, _edge("largestMobileScreen", "768.98px")),
    Mutation("stack-edge-up", 2, _edge("largestMobileScreen", "768.98px"),
             "768 px is laid out as a mobile screen: only the w768 rows see it"),
    Mutation("stack-edge-down", 2, _edge("largestMobileScreen", "766.98px"),
             "767 px is laid out as a tablet: only the w767 rows see it"),
    Mutation("stack-never", 2, _stack_never, "a cascade bug no token reveals"),
    Mutation("arrow-direction", 2, _arrow_up, "a cascade bug no token reveals"),
    Mutation("content-left", 2, _left_aligned, "a layout bug no token reveals"),
    Mutation("padding-h", 2, _edge("horizontalPadding", "2.5em"),
             "a stacked step is 14 px wider"),
    Mutation("paint-arrow", 2, _paint_arrow_left,
             "declared values and rects are right: only the arrow's pixels see it"),
)


class StepResponsiveComponent(StepComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        specs = [Specimen(id=f"steps-{v}", variant=v, tag="div", classes=TABLE[v][2],
                          inner_html=base.inner_html(v, TABLE[v][0]), text="",
                          states=("default",))
                 for v in VARIANTS]
        return at_widths(specs, WIDTHS, _cell)

    def layout_of(self, specimen_id: str):
        stem, _, width = specimen_id.removeprefix("steps-").rpartition("-w")
        return stem, _layout_at(stem, int(width)), TABLE[stem][0]

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.step import Steps
        specs, opts, _ = TABLE[specimen.variant]
        return Steps(specs, available_width=_avail(specimen.viewport_w),
                     viewport_width=float(specimen.viewport_w), parent=parent, **opts)


COMPONENT = StepResponsiveComponent(
    name="step-responsive",
    fomantic_type="element",
    fomantic_name="step",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "step", "icon"),
    viewport=(max(WIDTHS), 900),
    cell_px=200,
    page_pad_px=PAGE_PAD,
    capture_outset=OUTSET,
    token_specs=base.TOKEN_SPECS,
    parts=base.PARTS,
    declared_extra=base.ROOT_EXTRA,
    mutations=MUTATIONS,
    lazy_page=True,
)

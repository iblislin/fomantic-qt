# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, sidebar.css and the sidebar
# module's default settings (MIT); see NOTICE.
"""Fomantic `.ui.sidebar` and its `.pushable` / `.pusher` page: the sidebar module.

``Pushable(parent, direction, transition, ...)`` is the context: ``pusher`` is the page's
widget (put the page's children in it), ``sidebar`` is the panel. ``show_sidebar()`` /
``hide_sidebar()`` / ``toggle_sidebar()`` are the module's `show` / `hide` / `toggle`: the
panel slides in, the pusher is dimmed (and, per transition, pushed or scaled down) in a
500 ms `ease` transition, and while the panel is visible a click on the pusher or on the
context hides it (`closable: true`). There is no keyboard handling: the sidebar module has
none.

Every visual value comes from ``TOKENS`` (the sidebar's LESS scope: site.variables then
sidebar.variables) and the module's settings from ``SETTINGS``. The sidebar has no
background of its own (a menu or a segment gives it one): ``Sidebar(background=...)`` takes
the colour the page's own styling would.

Not ported: the `blurring` dimmer, `scrollLock` / `returnScroll`, several sidebars in one
context (`exclusive`, `othersActive`), the `visible`-on-load rules, `fixed` page elements,
the `dimPage: false` and `closable: false` settings.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._box import Shadow
from fomantic_qt._css import bezier_of, colour, css_colour, fmt_px, ms, px, mark_px
from fomantic_qt._timing import Chosen, Timing, timing
from fomantic_qt.config import root_px
from fomantic_qt._pushable import (DIRECTIONS, OUTSET, SCALE_DOWN, TRANSITIONS, Context, Panel,
                                   paint_panel, parse_shadow)

__all__ = ["Pushable", "Sidebar", "TOKENS", "SETTINGS", "DEFAULT_TRANSITION", "DIRECTIONS",
           "TRANSITIONS", "WIDTHS", "declared_transitions", "measure"]

# sidebar.variables (site.variables first), resolved.
TOKENS: dict[str, str] = {
    "perspective": "1500px",
    "duration": "500ms",
    "easing": "ease",
    "dimmerColor": "rgba(0, 0, 0, 0.4)",
    "dimmerTransition": "all 500ms",
    "blurredBackgroundColor": "rgba(0, 0, 0, 0.6)",
    "blurredEndFilter": "blur(5px) grayscale(0.7)",
    "canvasBackground": "#545454",
    "boxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "horizontalBoxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "verticalBoxShadow": "0 0 20px rgba(34, 36, 38, 0.15)",
    "bottomLayer": "1",
    "middleLayer": "2",
    "fixedLayer": "101",
    "topLayer": "102",
    "dimmerLayer": "1000",
    "veryThinWidth": "60px",
    "thinWidth": "150px",
    "width": "260px",
    "wideWidth": "350px",
    "veryWideWidth": "475px",
    "height": "36px",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "blurredEndFilter", "boxShadow", "height", "horizontalBoxShadow", "perspective",
        "thinWidth", "verticalBoxShadow", "veryThinWidth", "veryWideWidth", "wideWidth",
        "width")

# The sidebar module's defaults (`transition: 'auto'`, `closable: true`) and the transition's
# duration and easing (sidebar.css: `transition: transform 500ms ease`).
SETTINGS: dict = {"duration": 500, "easing": "ease", "closable": True}

# `defaultTransition` of the module's settings, computer and mobile alike.
DEFAULT_TRANSITION = {"left": "uncover", "right": "uncover", "top": "overlay", "bottom": "overlay"}


def panel_timing() -> Timing:
    """How the panel, the page and the dimmer move: ``SETTINGS``, or the theme variables
    `sidebar.duration` and `sidebar.easing` of the application."""
    duration, easing = TOKENS["duration"], TOKENS["easing"]
    return timing("sidebar.panel",
                  ms(duration) if isinstance(duration, Chosen) else float(SETTINGS["duration"]),
                  easing if isinstance(easing, Chosen) else SETTINGS["easing"])


WIDTHS = {"": "width", "thin": "thinWidth", "very thin": "veryThinWidth",
          "wide": "wideWidth", "very wide": "veryWideWidth"}


class Sidebar(Panel):
    """The `.ui.sidebar` element: ``extent`` is its height for a top / bottom sidebar (the
    height of its content: `height: auto !important`), its width for a left / right one comes
    from the variation (`thin`, `wide`, ...)."""

    def __init__(self, parent: QWidget | None = None, background: QColor | str = "#ffffff",
                 width: str = "", extent: float = 0.0):
        super().__init__(parent)
        if width not in WIDTHS:
            raise ValueError(f"unknown sidebar width {width!r}; known: {sorted(WIDTHS)}")
        self._width_key, self._extent = width, float(extent)
        self.background = QColor(background)

    def box_size(self, ctx_w: float, ctx_h: float, direction: str) -> tuple[float, float]:
        if direction in ("left", "right"):
            return px(TOKENS[WIDTHS[self._width_key]]), ctx_h     # `height: 100% !important`
        return ctx_w, self._extent                                 # `width: 100% !important`

    def shadow(self) -> Shadow:
        return parse_shadow(TOKENS["boxShadow"])

    @paints
    def paintEvent(self, event) -> None:
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_panel(p, self.box_rect(), self.background,
                    self.shadow() if self.visible_class() else None)
        p.end()


class Pushable(Context):
    """A `.pushable` context with a sidebar. ``transition`` is one of ``TRANSITIONS`` or
    ``"auto"`` (the module's default for the direction)."""

    def __init__(self, parent: QWidget | None = None, direction: str = "left",
                 transition: str = "auto", background: QColor | str = "#ffffff",
                 sidebar_background: QColor | str = "#f9fafb", width: str = "",
                 extent: float = 0.0):
        if direction not in DIRECTIONS:
            raise ValueError(f"unknown direction {direction!r}; known: {DIRECTIONS}")
        if transition == "auto":
            transition = DEFAULT_TRANSITION[direction]
        self.sidebar = Sidebar(None, sidebar_background, width, extent)
        super().__init__(parent, direction, transition, self.sidebar, SETTINGS,
                         panel_timing, QColor(background), colour(TOKENS["dimmerColor"]))

    def show_sidebar(self) -> None:
        self.show_panel()

    def hide_sidebar(self) -> None:
        self.hide_panel()

    def toggle_sidebar(self) -> None:
        self.toggle_panel()


def declared_transitions(widget: Context) -> list[dict]:
    """The transitions that exist while the sidebar is hidden (what a hidden page declares):
    the pusher's `transform 500ms ease` and the dimmer's `all 500ms`. The sidebar's own
    `transition: transform` comes with the `push` / `overlay` / ... class the module adds when
    it shows, so a hidden sidebar declares none; the sampled frames cover it."""
    now = panel_timing()
    curve = now.curve
    common = {"duration_ms": float(round(now.ms)), "delay_ms": 0.0,
              "easing_type": curve.type().name, "bezier": bezier_of(curve)}
    return [{"part": "pusher", "property": "transform", **common},
            {"part": "dimmer", "property": "all", **common}]


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Pushable, button=None) -> dict:
    """Root style and the sidebar / pusher / dimmer parts (context coordinates)."""
    from fomantic_qt._box import Box, plain_part
    ctx = widget
    body = colour("rgba(0, 0, 0, 0.87)")
    root = Box(background=ctx.background, color=body, font_px=root_px()).css()
    sb = ctx.panel_box()
    shadow = ctx.sidebar.shadow().css() if ctx.sidebar.visible_class() else "none"
    parts = {
        "sidebar": {"rect": _rect(sb), "style": plain_part({
            "color": css_colour(body), "backgroundColor": css_colour(ctx.sidebar.background),
            "boxShadow": shadow, "transform": ctx.panel_transform()})},
        "pusher": {"rect": _rect(ctx.pusher_box()), "style": plain_part({
            "color": css_colour(body), "backgroundColor": css_colour(ctx.background),
            "transform": ctx.pusher_transform()})},
    }
    dw, dh = ctx.dimmer_size()
    parts["dimmer"] = {"style": plain_part({
        "color": css_colour(body), "backgroundColor": css_colour(ctx.dim_colour),
        "opacity": f"{round(ctx.dimmer_opacity(), 6):g}", "width": fmt_px(dw),
        "height": fmt_px(dh)})}
    return {"style": root, "parts": parts}


_ = SCALE_DOWN, OUTSET  # re-exported for the harness

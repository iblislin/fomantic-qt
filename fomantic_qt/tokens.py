# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Token table: Fomantic LESS variables the button uses, as resolved values.

Keys are the LESS variable names *in the button's scope* (site.variables
followed by button.variables, so later definitions win: for example the
button scope redefines ``@invertedTextColor`` as ``@white``).

Value forms, which the Tier 1 checker normalises before comparing:
  colour    -> "#rrggbb" or "rgba(r, g, b, a)"
  length    -> "<n>px" (em resolved at the button font size, rem at @emSize)
  duration  -> "<n>ms"
  easing    -> CSS keyword or "cubic-bezier(x1, y1, x2, y2)"
  weight    -> CSS keyword ("bold", "normal")
  number    -> plain number
"""

from fomantic_qt._css import mark_px

TOKENS: dict[str, str] = {
    # Site
    "emSize": "14px",
    "medium": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "disabledOpacity": "0.45",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "selectedBorderColor": "rgba(34, 36, 38, 0.35)",
    "hoveredTextColor": "rgba(0, 0, 0, 0.8)",
    "pressedTextColor": "rgba(0, 0, 0, 0.9)",
    "primaryColor": "#2185d0",
    "primaryColorHover": "#1678c2",
    "primaryColorFocus": "#0d71bb",
    "primaryColorDown": "#1a69a4",
    # Button element
    "backgroundColor": "#e0e1e2",
    "textColor": "rgba(0, 0, 0, 0.6)",
    "fontWeight": "bold",
    "lineHeight": "14px",
    "verticalPadding": "11px",
    "horizontalPadding": "21px",
    "borderRadius": "4px",
    "hoverBackgroundColor": "#cacbcd",
    "hoverColor": "rgba(0, 0, 0, 0.8)",
    "focusBackgroundColor": "#cacbcd",
    "focusColor": "rgba(0, 0, 0, 0.8)",
    "downBackgroundColor": "#babbbc",
    "downColor": "rgba(0, 0, 0, 0.9)",
    "activeBackgroundColor": "#c0c1c2",
    "activeColor": "rgba(0, 0, 0, 0.95)",
    "invertedTextColor": "#ffffff",
    "primaryTextColor": "#ffffff",
    "basicFontWeight": "normal",
    "basicBorderSize": "1px",
    "basicHoverBackground": "#ffffff",
    "basicDownBackground": "#f8f8f8",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "basicBorderSize")

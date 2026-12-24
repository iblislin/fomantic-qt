# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables, segment.css, menu.css and
# the tab module (MIT); see NOTICE.
"""Fomantic tabs: the tab module over a `ui top attached tabular menu` and its
`ui bottom attached tab segment` panes.

``Tab(tabs)`` is a menu row (``fomantic_qt.menu.Menu``, tabular and top attached)
over the active pane. The module's behaviour: a click on a menu item makes it
`.active` and shows its pane, hiding the others, at once (the pane has no
animation; the menu item's colour and background fade over the menu's 100 ms).
The items are `a` elements without an `href`, so they are not focusable and no
key does anything, as in the browser.

The pane is a bottom attached segment: no top border (the menu's bottom border is
its top), `border-radius: 0 0 r r`, `box-shadow: 0 2px 1px -1px`, `padding: 1em`.
Its values are the segment's and the site's; the menu row's are ``menu.TOKENS``.

Not ported: loading panes, history, `bottom` / `vertical` tabular menus, nested
tabs, panes holding anything but one line of text.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from fomantic_qt._alive import holds_window
from fomantic_qt._painting import open_painter, paints
from fomantic_qt import menu as _menu
from fomantic_qt._box import (Box, BoxWidget, baseline, draw_text, font, paint_box, plain_part,
                              shared_style)
from fomantic_qt._css import colour, fmt_px, px, mark_px
from fomantic_qt.config import css_px
from fomantic_qt.segment import shadows as parse_shadows

__all__ = ["Tab", "TOKENS", "layout", "pane_box", "measure", "frame_colours"]

# Fomantic LESS variables in the tab module's scope (site.variables, then
# tab.variables), as far as the pane needs them; the menu row's own are
# ``fomantic_qt.menu.TOKENS`` and the segment's ``fomantic_qt.segment.TOKENS``.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "white": "#ffffff",
    "solidBorderColor": "#d4d4d5",
    "defaultBorderRadius": "4px",
    "bottomShadow": "0px 2px 1px -1px rgba(34, 36, 38, 0.15)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "bottomShadow")
T = TOKENS

# Literals of segment.less / segment.css that are not tab variables: the pane's
# padding is `@verticalPadding` / `@horizontalPadding` (1em each) of the segment's
# own scope, its border `@borderWidth` (1px).
PANE_PADDING_EM = 1.0
PANE_BORDER_PX = 1.0
PARAGRAPH_LINE = 20.0   # `line-height: 1.4285em`: 19.999 px, a 20 px line
PAINT_OUTSET = 4        # px: the pane's 2 px shadow offset plus its 1 px blur


def _c(name: str) -> QColor:
    return colour(T[name])


def _px(name: str) -> float:
    return px(T[name])


def pane_box() -> Box:
    """The active `.ui.bottom.attached.tab.segment`'s box."""
    r = _px("defaultBorderRadius")
    p = PANE_PADDING_EM * _px("emSize")
    bw = PANE_BORDER_PX
    return Box(background=_c("white"), color=_c("textColor"), padding=(p, p, p, p),
               border_width=(0.0, bw, bw, bw), border_color=_c("solidBorderColor"),
               radius=(0.0, 0.0, r, r), shadows=parse_shadows(T["bottomShadow"]),
               font_px=_px("emSize"), font_weight=400)


def pane_height() -> float:
    b = shared_style(pane_box, (TOKENS,))       # (lengths only: a layout asks many times)
    return (b.border_width[0] + b.padding[0] + css_px(PARAGRAPH_LINE) + b.padding[2]
            + b.border_width[2])


def layout(menu_height: float, width: float, margin: float = PAINT_OUTSET):
    """(menu rect, pane rect, whole border box) in widget coordinates."""
    m = float(margin)
    menu = QRectF(m, m, width, menu_height)
    pane = QRectF(m, m + menu_height, width, pane_height())
    return menu, pane, QRectF(m, m, width, menu_height + pane.height())


class Tab(BoxWidget):
    """The tab module: ``tabs`` is a list of (label, pane text)."""

    _margins_are_ink = True

    clicked = Signal()         # any click inside the tab (the harness counts it)
    tabChanged = Signal(int)

    def __init__(self, tabs, active: int = 0, width: float = 300.0,
                 parent: QWidget | None = None):
        super().__init__(parent)
        if not tabs:
            raise ValueError("a tab needs at least one pane")
        self._texts = [t for _, t in tabs]
        self._active = active
        self._width = width
        o = float(PAINT_OUTSET)
        self.margins = (o, o, o, o)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # `a.item` and `div.tab`: not focusable
        self.menu = _menu.Menu([_menu.ItemSpec(label) for label, _ in tabs], "tabular",
                               active=active, parent=self, attached=True)
        self.menu.itemClicked.connect(self.set_active)
        self.menu.clicked.connect(self._menu_clicked)
        self._relayout()

    def _menu_clicked(self, *_index) -> None:
        self.clicked.emit()

    # -- state ----------------------------------------------------------------
    def count(self) -> int:
        return len(self._texts)

    def active_index(self) -> int:
        return self._active

    def set_active(self, index: int, animate: bool = True) -> None:
        """`changeTab`: the item becomes `.active` and its pane is shown, at once."""
        if index == self._active:
            return
        self._active = index
        self.menu.set_active_index(index, animate=animate)
        self._relayout()
        self.tabChanged.emit(index)

    def state(self) -> str:
        m = self.menu.state()
        if self._active == 0:
            return m
        return f"tab-{self._active + 1}" if m == "default" else f"tab-{self._active + 1}-{m}"

    # -- geometry -----------------------------------------------------------------
    def menu_rect(self) -> QRectF:
        return layout(self.menu.sizeHint().height(), self._width)[0]

    def pane_rect(self) -> QRectF:
        return layout(self.menu.sizeHint().height(), self._width)[1]

    def _relayout(self) -> None:
        mr = self.menu_rect()
        self.menu.setGeometry(round(mr.x()), round(mr.y()), round(mr.width()),
                              round(mr.height()))
        box = layout(self.menu.sizeHint().height(), self._width)[2]
        m = self.margins
        self.resize(round(box.width() + m[1] + m[3]), round(box.height() + m[0] + m[2]))
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        box = layout(self.menu.sizeHint().height(), self._width)[2]
        m = self.margins
        return QSize(round(box.width() + m[1] + m[3]), round(box.height() + m[0] + m[2]))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    # -- events ---------------------------------------------------------------------
    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if (event.button() == Qt.MouseButton.LeftButton
                and self.pane_rect().contains(event.position())):
            self.clicked.emit()   # a click on the pane (the menu emits its own)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    # -- painting ---------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        box = pane_box()
        pane = self.pane_rect()
        paint_box(p, pane, box)
        t, _, _, left = box.padding
        y = baseline(pane.y() + box.border_width[0] + t, css_px(PARAGRAPH_LINE), box.font_px, 400)
        p.setFont(font(box.font_px, 400))
        p.setPen(box.color)
        draw_text(p, QPointF(pane.x() + box.border_width[3] + left, y),
                     self._texts[self._active])
        p.end()


# -- what the harness reads ------------------------------------------------------------

def _rect(r: QRectF) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def measure(widget: Tab) -> dict:
    """Root style, the menu / item / pane parts and the border box (widget coordinates)."""
    menu_rect = widget.menu_rect()
    pane_rect = widget.pane_rect()
    inner = _menu.measure(widget.menu)
    dx, dy = widget.menu.x(), widget.menu.y()
    parts = {}
    for name, part in inner["parts"].items():
        if name[0] != "m":
            continue  # tabular items have no divider and no icon here
        r = part["rect"]
        parts[name] = {"rect": {**r, "x": r["x"] + dx, "y": r["y"] + dy}, "style": part["style"]}
    parts["menu"] = {"rect": _rect(menu_rect), "style": plain_part(inner["style"])}
    b = pane_box()
    border = b.border_css()
    parts["pane"] = {"rect": _rect(pane_rect), "style": plain_part({
        **b.css(), **border,
        "borderBottomRightRadius": fmt_px(b.radius[2]), "borderBottomLeftRadius": fmt_px(b.radius[3]),
        "marginBottom": fmt_px(_px("emSize"))})}
    root = Box(background=QColor(0, 0, 0, 0), color=_c("textColor"), font_px=_px("emSize"))
    box_rect = layout(widget.menu.sizeHint().height(), widget._width)[2]
    return {"style": root.css(), "parts": parts, "box": _rect(box_rect)}


def frame_colours(widget: Tab) -> dict:
    out = {}
    for i in range(widget.count()):
        out[f"m{i + 1}-bg"] = widget.menu._bg[i].value.name(QColor.NameFormat.HexArgb)
        out[f"m{i + 1}-color"] = widget.menu._fg[i].value.name(QColor.NameFormat.HexArgb)
    return out


# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.list`: plain, bulleted, ordered, divided, relaxed and
selection lists of text items, and items made of an icon and a content block
(`.header` and `.description`).

Every visual value comes from ``TOKENS`` (the list's LESS scope: site.variables
then list.variables) and the selection items' transition from ``TRANSITIONS``;
``resolve_root`` / ``resolve_item`` flatten list.css's cascade.

The list is a block (its width is the container's, less a bulleted or
ordered list's `margin-left`, which the widget keeps as its own left margin so
the markers, which hang in that margin, stay inside it). It is assumed to be
its container's only child (`:first-child` / `:last-child` margins). An item
with an icon is a two-cell table: the icon cell (`min-width: 1.55em`, its
glyph at the top) and the content cell (`width: 100%`, `padding-left: 0.5em`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt import icon as _icon
from fomantic_qt._box import (Box, BoxWidget, Exposed, baseline, draw_text, font, paint_box,
                              shared_style)
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px
from fomantic_qt._timing import timing
from fomantic_qt._textflow import kept_lines, lu_floor, lu_round, max_content, min_content

__all__ = ["List", "ItemSpec", "TOKENS", "TRANSITIONS", "VARIANTS", "resolve_root",
           "resolve_item", "layout", "declared_transitions"]

VARIANTS = ("plain", "bulleted", "ordered", "divided", "relaxed", "selection")
BULLET = "•"
ICON_MIN_WIDTH_EM = 1.55   # a literal in list.less (`min-width: 1.55em`), not a variable

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "textColor": "rgba(0, 0, 0, 0.87)",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "itemVerticalPadding": "0.21428571em",
    "itemLineHeight": "1.14285714em",
    "iconDistance": "0.28571429em",
    "contentDistance": "0.5em",
    "contentColor": "rgba(0, 0, 0, 0.87)",
    "itemHeaderFontWeight": "bold",
    "itemHeaderColor": "rgba(0, 0, 0, 0.87)",
    "itemDescriptionColor": "rgba(0, 0, 0, 0.7)",
    "dividedBorderWidth": "1px",
    "relaxedItemVerticalPadding": "0.42857143em",
    "bulletDistance": "17.5px",             # 1.25rem
    "bulletOpacity": "1",
    "orderedCountColor": "rgba(0, 0, 0, 0.87)",
    "orderedCountDistance": "17.5px",       # 1.25rem
    "orderedCountOpacity": "0.8",
    "selectionListItemMargin": "0",
    "selectionListItemBorderRadius": "0.5em",
    "selectionListItemVerticalPadding": "0.5em",
    "selectionListItemHorizontalPadding": "0.5em",
    "selectionListColor": "rgba(0, 0, 0, 0.4)",
    "selectionListHoverBackground": "rgba(0, 0, 0, 0.03)",
    "selectionListHoverColor": "rgba(0, 0, 0, 0.8)",
    "selectionListDownBackground": "rgba(0, 0, 0, 0.05)",
    "selectionListDownColor": "rgba(0, 0, 0, 0.9)",
    "selectionListActiveBackground": "rgba(0, 0, 0, 0.05)",
    "selectionListActiveColor": "rgba(0, 0, 0, 0.95)",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "dividedBorderWidth")

# Machine-readable animation table (tier 3): `.ui.selection.list > .item
# { transition: color, padding-left, background-color }`, each
# @defaultDuration @defaultEasing.
TRANSITIONS: list[dict] = [
    {"property": "color", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
    {"property": "padding-left", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
    {"property": "background-color", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
]
_WEIGHTS = {"bold": 700, "normal": 400}
CLEAR = QColor(0, 0, 0, 0)


def _len(name: str, font_px: float | None = None) -> float:
    """A token length in px (``em`` relative to ``font_px``, default the list's)."""
    v = TOKENS[name].strip()
    em = px(TOKENS["emSize"]) if font_px is None else font_px
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return float(v[:-3]) * px(TOKENS["emSize"])
    if v.endswith("em"):
        return float(v[:-2]) * em
    return px(v)


@dataclass
class ItemSpec:
    """An item: ``text`` alone, or ``icon`` + ``header`` (+ ``description``)."""
    text: str | None = None
    icon: str | None = None
    header: str | None = None
    description: str | None = None

    def __post_init__(self):
        if (self.text is None) == (self.header is None):
            raise ValueError("an item has text, or an icon with a header, not both")
        if self.icon is not None:
            _icon.require(self.icon)
        if self.icon is None and self.header is not None:
            raise ValueError("a header item needs an icon (the ported icon + content item)")


@dataclass
class RootStyle:
    font_px: float
    color: QColor
    margin_left: float          # `.ui.bulleted.list` / `.ui.ordered.list`: 1.25rem
    marker: str | None          # None, "bullet" or "number"


@dataclass
class ItemStyle:
    padding: tuple[float, float, float, float]    # t r b l
    border_top: float
    border_colour: QColor
    radius: float
    background: QColor
    color: QColor
    line_height: float
    line_height_css: float


def resolve_root(variant: str = "plain") -> RootStyle:
    if variant not in VARIANTS:
        raise ValueError(f"unknown list variant {variant!r}")
    ml = _len("bulletDistance") if variant == "bulleted" else (
        _len("orderedCountDistance") if variant == "ordered" else 0.0)
    return RootStyle(px(TOKENS["emSize"]), colour(TOKENS["textColor"]), ml,
                     {"bulleted": "bullet", "ordered": "number"}.get(variant))


def resolve_item(variant: str, i: int, n: int, active: bool = False,
                 state: str = "default") -> ItemStyle:
    """list.css's cascade for item ``i`` of ``n`` in one variant x state, flattened.

    ``state``: default | hover | pressed (the last two only change a selection list).
    """
    if variant not in VARIANTS:
        raise ValueError(f"unknown list variant {variant!r}")
    if state not in ("default", "hover", "pressed"):
        raise ValueError(f"unknown item state {state!r}")
    fs = px(TOKENS["emSize"])
    # em paddings are layout units (1/64 px) in the browser: 0.21428571em is 3 px
    v = lu_round(_len("itemVerticalPadding", fs))
    pt, pb, pl = (0.0 if i == 0 else v), (0.0 if i == n - 1 else v), 0.0
    if variant == "relaxed":
        r = lu_round(_len("relaxedItemVerticalPadding", fs))
        pt, pb = (r if i > 0 else 0.0), (r if i < n - 1 else 0.0)
    border, bcol = 0.0, CLEAR
    if variant == "divided" and i > 0:
        border, bcol = px(TOKENS["dividedBorderWidth"]), colour(TOKENS["borderColor"])
    bg, fg, radius = CLEAR, colour(TOKENS["contentColor"]), 0.0
    if variant == "selection":
        pt = pb = _len("selectionListItemVerticalPadding", fs)
        pl = _len("selectionListItemHorizontalPadding", fs)
        radius = _len("selectionListItemBorderRadius", fs)
        bg, fg = CLEAR, colour(TOKENS["selectionListColor"])
        if state == "hover":
            bg, fg = (colour(TOKENS["selectionListHoverBackground"]),
                      colour(TOKENS["selectionListHoverColor"]))
        if state == "pressed":
            bg, fg = (colour(TOKENS["selectionListDownBackground"]),
                      colour(TOKENS["selectionListDownColor"]))
        if active:   # `.item.active` follows `:active` in list.css with equal specificity
            bg, fg = (colour(TOKENS["selectionListActiveBackground"]),
                      colour(TOKENS["selectionListActiveColor"]))
    lh = _len("itemLineHeight", fs)
    return ItemStyle((pt, pl, pb, pl), border, bcol, radius, bg, fg, lu_round(lh), lh)


def _item_lengths(variant: str, n: int) -> list[ItemStyle]:
    """The styles of ``n`` items to read lengths from (``_box.shared_style``): an item differs from
    another in a length only when it is the first or the last. Read them only, and no colour."""
    def of(i: int, count: int) -> ItemStyle:
        return shared_style(resolve_item, (TOKENS,), variant, i, count)
    if n == 1:
        return [of(0, 1)]
    return [of(0, 3), *[of(1, 3)] * (n - 2), of(2, 3)]


@dataclass
class ItemLayout:
    """One item's boxes in CSS px from the list's border box."""
    rect: QRectF
    text_x: float = 0.0               # text-only item: where the text starts
    top: float = 0.0                  # y of the item's first content line
    icon: QRectF | None = None        # the icon table cell
    content: QRectF | None = None
    header: QRectF | None = None
    description: QRectF | None = None
    lines: list[str] = field(default_factory=list)   # text-only item: its wrapped lines


@dataclass
class ListLayout:
    width: float
    height: float
    items: list[ItemLayout] = field(default_factory=list)


def layout(variant: str, specs: list[ItemSpec], width: float, active: int | None = None
           ) -> ListLayout:
    """Stack the items of one list (``width``: the list's border-box width).

    A text item wraps at the item's content width (``white-space: normal``: breaks at
    spaces and between CJK characters); every line is a line box of the item's
    line-height."""
    fs = px(TOKENS["emSize"])
    out = ListLayout(width, 0.0)
    y = 0.0
    for s, spec in zip(_item_lengths(variant, len(specs)), specs):
        pt, pr, pb, pl = s.padding
        top = y + s.border_top + pt
        if spec.icon is None:
            lines = kept_lines(spec.text, width - pl - pr, fs, 400) or [""]
            h = s.border_top + pt + s.line_height * len(lines) + pb
            out.items.append(ItemLayout(QRectF(0, y, width, h), pl, top, lines=lines))
        else:
            lines = 1 + (spec.description is not None)
            row = s.line_height * lines
            glyph = _icon.advance_em(spec.icon) * fs
            icon_w = max(lu_floor(ICON_MIN_WIDTH_EM * fs),
                         float(int(glyph + 0.5)) + _len("iconDistance", fs))
            content_x = pl + icon_w
            pad = _len("contentDistance", fs)
            inner = width - content_x - pad - pr
            h = s.border_top + pt + row + pb
            it = ItemLayout(QRectF(0, y, width, h), content_x + pad, top,
                            QRectF(pl, top, icon_w, row),
                            QRectF(content_x, top, width - content_x - pr, row),
                            QRectF(content_x + pad, top, inner, s.line_height))
            if spec.description is not None:
                it.description = QRectF(content_x + pad, top + s.line_height, inner,
                                        s.line_height)
            out.items.append(it)
        y += out.items[-1].rect.height()
    out.height = y
    return out


class List(BoxWidget):
    """A `.ui` list of one of ``VARIANTS``; ``items`` are strings or ``ItemSpec``s.

    ``active`` marks one item `.active` (a selection list shows it). The widget's
    left margin is a bulleted / ordered list's `margin-left`.

    ``width`` is the container's width (the widget's own). ``width=None``: the list takes
    the width its geometry gives, and answers a shrink-to-fit container (``popup.Popup``,
    a layout with height-for-width) with ``preferred_width()`` (max-content),
    ``minimum_width()`` (min-content) and ``height_for_width(w)``; text items wrap.
    """

    def __init__(self, items, variant: str = "plain", active: int | None = None,
                 width: float | None = 368.0, parent: QWidget | None = None):
        super().__init__(parent)
        root = resolve_root(variant)   # validates the variant
        self.variant = variant
        self._specs = [i if isinstance(i, ItemSpec) else ItemSpec(i) for i in items]
        if not self._specs:
            raise ValueError("a list needs at least one item")
        self._active = active
        self._given_width = width      # the container's width; the list's is less its margin
        self.margins = (0.0, 0.0, 0.0, root.margin_left)
        if width is None:
            policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            self.setSizePolicy(policy)
        self._hover = -1
        self._pressed = -1
        self._bg: list[Track] = []
        self._fg: list[Track] = []
        self._pl: list[Track] = []
        if variant == "selection":
            self.setMouseTracking(True)
            self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._build_tracks()

    # -- items --------------------------------------------------------------
    def count(self) -> int:
        return len(self._specs)

    def item_style(self, i: int) -> ItemStyle:
        state = "default"
        if i == self._pressed and i == self._hover:
            state = "pressed"
        elif i == self._hover:
            state = "hover"
        return resolve_item(self.variant, i, self.count(), i == self._active, state)

    @property
    def _width(self) -> float:
        """The container's width: the one given, else the geometry's once placed, else the
        preferred (max-content) width."""
        if self._given_width is not None:
            return self._given_width
        if self.testAttribute(Qt.WidgetAttribute.WA_Resized):
            return float(self.width())
        return self.preferred_width()

    def _item_widths(self, fit) -> float:
        """The widest item by ``fit(text, px, weight)`` (max- or min-content), plus its
        padding, its icon cell and the marker margin."""
        fs = px(TOKENS["emSize"])
        hw = _WEIGHTS[TOKENS["itemHeaderFontWeight"]]
        widest = 0.0
        for s, spec in zip(_item_lengths(self.variant, self.count()), self._specs):
            _, pr, _, pl = s.padding
            if spec.icon is None:
                w = fit(spec.text, fs, 400)
            else:
                glyph = _icon.advance_em(spec.icon) * fs
                icon_w = max(lu_floor(ICON_MIN_WIDTH_EM * fs),
                             float(int(glyph + 0.5)) + _len("iconDistance", fs))
                w = icon_w + _len("contentDistance", fs) + max(
                    fit(spec.header, fs, hw), fit(spec.description or "", fs, 400))
            widest = max(widest, pl + w + pr)
        return self.margins[3] + widest

    def preferred_width(self) -> float:
        """The widget's width with every item on one line (CSS max-content, plus the marker
        margin)."""
        return self._item_widths(max_content)

    def minimum_width(self) -> float:
        """The widget's width with every item broken at each opportunity (CSS min-content)."""
        return self._item_widths(min_content)

    def height_for_width(self, width: float) -> float:
        """The list's height when the widget is ``width`` px wide (text items wrap)."""
        return layout(self.variant, self._specs, width - self.margins[3], self._active).height

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self._given_width is None

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return round(self.height_for_width(float(width)))

    def _box_width(self) -> float:
        return self._width - self.margins[3]

    def layout_now(self) -> ListLayout:
        return layout(self.variant, self._specs, self._box_width(), self._active)

    def item_rect(self, i: int) -> QRectF:
        r = self.layout_now().items[i].rect
        return r.translated(self.margins[3], 0.0)

    # -- transitions ----------------------------------------------------------
    def _build_tracks(self) -> None:
        fg, pl, bg = (timing(name, ms(TOKENS["defaultDuration"]), TOKENS["defaultEasing"])
                      for name in ("list.color", "list.padding-left", "list.background-color"))
        for i in range(self.count()):
            s = self.item_style(i)
            self._fg.append(Track(self, "color", s.color, fg, self.update))
            self._pl.append(Track(self, "padding-left", s.padding[3], pl, self.update))
            self._bg.append(Track(self, "background-color", s.background, bg, self.update))

    def tracks(self) -> list[Track]:
        return [t for triple in zip(self._fg, self._pl, self._bg) for t in triple]

    def _restyle(self) -> None:
        for i in range(self.count()):
            s = self.item_style(i)
            self._fg[i].retarget(s.color)
            self._pl[i].retarget(s.padding[3])
            self._bg[i].retarget(s.background)
        self.update()

    # -- state ------------------------------------------------------------------
    def state(self) -> str:
        if self._pressed >= 0 and self._pressed == self._hover:
            return f"pressed-{self._pressed + 1}"
        if self._hover >= 0:
            return f"hover-{self._hover + 1}"
        return "default"

    # -- geometry ------------------------------------------------------------------
    def box_dict(self) -> dict:
        lay = self.layout_now()
        return {"x": self.margins[3], "y": 0.0, "width": lay.width, "height": lay.height}

    def sizeHint(self) -> QSize:
        lay = self.layout_now()
        return QSize(round(self._width), round(lay.height))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def item_at(self, pos) -> int:
        for i in range(self.count()):
            if self.item_rect(i).contains(QPointF(pos)):
                return i
        return -1

    # -- events ------------------------------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        i = self.item_at(event.position()) if self.variant == "selection" else -1
        if i != self._hover:
            self._hover = i
            self._restyle()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self._restyle()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.variant == "selection" and event.button() == Qt.MouseButton.LeftButton:
            i = self.item_at(event.position())
            self._hover = self._pressed = i
            self._restyle()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self.variant == "selection" and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = -1
            self._hover = self.item_at(event.position())
            self._restyle()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- painting ------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        root = resolve_root(self.variant)
        lay = self.layout_now()
        ml = self.margins[3]
        fs = root.font_px
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        exposed = Exposed(event.region())

        def row(y: float, h: float) -> QRectF:
            return QRectF(0.0, y, self.width(), h)      # (a long word can leave the item's width)
        for i, (it, spec) in enumerate(zip(lay.items, self._specs)):
            if not exposed.meets(row(it.rect.y(), it.rect.height()), fs):
                continue
            s = self.item_style(i)
            fg, bg = self._fg[i].value, self._bg[i].value
            rect = it.rect.translated(ml, 0.0)
            paint_box(p, rect, Box(background=CLEAR, color=fg,
                                   border_width=(s.border_top, 0.0, 0.0, 0.0),
                                   border_color=s.border_colour, radius=s.radius),
                      background=bg)
            y = baseline(it.top, s.line_height, fs, 400)
            if root.marker is not None:
                self._paint_marker(p, root, i, ml, y, fs)
            if spec.icon is None:
                p.setFont(font(fs, 400))
                p.setPen(fg)
                for n, line in enumerate(it.lines):
                    if not exposed.meets(row(it.top + n * s.line_height, s.line_height), fs):
                        continue
                    draw_text(p, QPointF(ml + self._pl[i].value, y + n * s.line_height), line)
                continue
            # the glyph is centred in the icon cell less its padding-right, at the top
            ic = it.icon.translated(ml, 0.0)
            size = max(round(fs), 1)
            cx = ic.x() + (ic.width() - _len("iconDistance", fs)) / 2
            p.drawImage(QPointF(cx - size / 2, ic.y()), _icon.render(spec.icon, size, fg))
            hd = it.header.translated(ml, 0.0)
            p.setFont(font(fs, _WEIGHTS[TOKENS["itemHeaderFontWeight"]]))
            p.setPen(colour(TOKENS["itemHeaderColor"]))
            draw_text(p, QPointF(hd.x(), baseline(hd.y(), s.line_height, fs,
                                                  _WEIGHTS[TOKENS["itemHeaderFontWeight"]])),
                         spec.header)
            if it.description is not None:
                ds = it.description.translated(ml, 0.0)
                p.setFont(font(fs, 400))
                p.setPen(colour(TOKENS["itemDescriptionColor"]))
                draw_text(p, QPointF(ds.x(), baseline(ds.y(), s.line_height, fs, 400)),
                             spec.description)
        p.end()

    def _paint_marker(self, p: QPainter, root: RootStyle, i: int, ml: float, y: float,
                      fs: float) -> None:
        """A bulleted list's `•` or an ordered list's counter: the item's `::before`,
        absolutely positioned at the item's content edge less `margin-left`."""
        if root.marker == "bullet":
            text, col, op = BULLET, self._fg[i].value, float(TOKENS["bulletOpacity"])
        else:
            text, col, op = str(i + 1), colour(TOKENS["orderedCountColor"]), float(
                TOKENS["orderedCountOpacity"])
        p.save()
        p.setOpacity(op)
        p.setFont(font(fs, 400))
        p.setPen(col)
        draw_text(p, QPointF(0.0, y), text)
        p.restore()


def declared_transitions(widget: List) -> list[dict]:
    """Per item (``part`` item<i>), the timing read back from the live animations."""
    out = []
    for i in range(widget.count()):
        for spec, track in zip(TRANSITIONS, (widget._fg[i], widget._pl[i], widget._bg[i]),
                               strict=True):
            curve = track.anim.easingCurve()
            out.append({"part": f"item{i + 1}", "property": spec["property"],
                        "duration_ms": float(track.anim.duration()),
                        "delay_ms": spec["delay_ms"], "easing_type": curve.type().name,
                        "bezier": bezier_of(curve)})
    return out

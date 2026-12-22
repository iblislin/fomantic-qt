# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables (MIT); see NOTICE.
"""Fomantic `.ui.input`: default, focus, error, disabled, icon input (right
icon), labeled input (a label on the left, a `right labeled` one on the right,
holding text or only an icon) and `fluid` input.

The widget is the `.ui.input` wrapper. It paints the `<input>` box, the
adjacent label and the icon itself, and hosts a frameless, transparent
editor (``field``, a ``QLineEdit``; ``fomantic_qt.number_input`` swaps in a
spin box) over the text area for editing, focus and the caret. Values come
from ``TOKENS`` (input scope); the labeled input's label takes its colours and
horizontal padding from ``fomantic_qt.label.TOKENS``.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap, QRawFont
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLineEdit, QSizePolicy, QWidget

from fomantic_qt._painting import open_painter, paints
from fomantic_qt._alive import FOCUS, Watch
from fomantic_qt import form as _form
from fomantic_qt._editor import neutralise as _neutralise
from fomantic_qt import icon as _icon
from fomantic_qt import label as _label
from fomantic_qt._box import (Box, BoxWidget, Memo, baseline, draw_text, font, font_key, paint_box,
                              shared_style, text_width)
from fomantic_qt._css import Track, bezier_of, colour, ms, px, mark_px

__all__ = ["Input", "TOKENS", "TRANSITIONS", "resolve", "intrinsic_width"]

TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    "verticalPadding": "11px",           # 0.78571429em
    "horizontalPadding": "14px",         # 1em
    "lineHeight": "17px",                # 1.21428571em
    "background": "#ffffff",
    "borderWidth": "1px",
    "borderColor": "rgba(34, 36, 38, 0.15)",
    "borderRadius": "4px",               # 0.28571429rem
    "textColor": "rgba(0, 0, 0, 0.87)",
    "iconWidth": "37.4px",               # 2 x verticalPadding + glyphWidth (1.1em)
    "iconOpacity": "0.5",
    "iconFocusOpacity": "1",
    "focusBorderColor": "#85b7d9",
    "focusBackground": "#ffffff",
    "focusColor": "rgba(0, 0, 0, 0.8)",
    "disabledOpacity": "0.45",
    "negativeBackgroundColor": "#fff6f6",
    "negativeBorderColor": "#e0b4b4",
    "negativeTextColor": "#9f3a38",
    # Placeholder colours, reference/node_modules/fomantic-ui 2.9.4, dist/components/input.css:
    # 65-67 `.ui.input > input::placeholder`, 154-157 `.ui.input > input:focus::placeholder`,
    # 180-182 `.ui.input.error > input::placeholder`, 194-196 its `:focus` one (LESS:
    # src/definitions/elements/input.less 75-77, 165-168, 205-207, 213-215; values from
    # site.variables 194-195 and 1534-1535). A disabled input has no placeholder rule: its
    # `opacity: 0.45` (input.css 84-87) fades the default colour; a disabled `.error` input
    # keeps the error one.
    "placeholderColor": "rgba(191, 191, 191, 0.87)",
    "placeholderFocusColor": "rgba(115, 115, 115, 0.87)",
    "inputErrorPlaceholderColor": "#e7bdbc",
    "inputErrorPlaceholderFocusColor": "#da9796",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "borderWidth")

# Tier 3 tables. `.ui.input > input { transition: box-shadow, border-color }`
# and `.ui.icon.input > i.icon { transition: opacity 0.3s @defaultEasing }`
# (0.3s is a literal in input.variables' @iconTransition).
TRANSITIONS: list[dict] = [
    {"property": "box-shadow", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
    {"property": "border-color", "duration": "defaultDuration", "easing": "defaultEasing",
     "delay_ms": 0.0},
]
ICON_TRANSITION = {"property": "opacity", "duration": "300ms", "easing": "defaultEasing",
                   "delay_ms": 0.0}
SIZE_ATTRIBUTE = 20  # an <input>'s default `size`


def snap(x: float) -> int:
    """Chromium's pixel snapping: halves go up (Python's ``round`` goes to the even pixel)."""
    return math.floor(x + 0.5)


@dataclass
class InputStyle:
    root: Box                 # the `.ui.input` wrapper
    field: Box                # the <input>
    line_height: float
    icon_opacity: float | None
    label: Box | None         # the labeled input's `.ui.label`
    placeholder: QColor       # the <input>'s `::placeholder` colour
    right_label: Box | None = None   # a second `.ui.label`, last child of a `right labeled` input


def _t(name: str) -> str:
    return TOKENS[name]


def resolve(state: str = "default", error: bool = False, icon: str | None = None,
            label: bool = False, label_side: str = "left", in_form: bool = False, *,
            right_label: bool = False, right_basic: bool = False) -> InputStyle:
    """input.css's cascade for one variant x state, flattened.

    ``state``: default | focus | disabled. `.ui.input.error > input` comes
    after `.ui.input > input:focus` in input.css with equal specificity, so
    an error input keeps its error look when focused. ``label_side``: the side
    of the adjacent `.ui.label` (`left`: `.ui.labeled.input`, `right`:
    `.ui.right.labeled.input`). ``in_form``: the input sits in a `.ui.form .field`,
    whose `.ui.form input:focus` colours the focused text (form.css 0.95) instead of
    input.css's 0.8.

    ``right_label``: a label as the last child of a `right labeled` input, after the <input>
    (with a ``label`` on the left, both ends are labels); ``right_basic`` is a `.basic` one
    (white, with the border of the input) instead of the grey fill.
    """
    if state not in ("default", "focus", "disabled"):
        raise ValueError(f"unknown input state {state!r}")
    if label_side not in ("left", "right"):
        raise ValueError(f"unknown label side {label_side!r}")
    if icon is not None:
        _icon.require(icon)
    text = colour(_t("textColor"))
    em = px(_t("emSize"))
    line = px(_t("lineHeight"))
    vpad = px(_t("verticalPadding")) - (line - em) / 2
    hpad = px(_t("horizontalPadding"))
    bw = px(_t("borderWidth"))
    bg, fg, border = colour(_t("background")), QColor(text), colour(_t("borderColor"))
    border_normal = QColor(border)
    if state == "focus":
        bg, fg, border = (colour(_t("focusBackground")),
                          colour(_form.TOKENS["inputFocusColor"] if in_form
                                 else _t("focusColor")),
                          colour(_t("focusBorderColor")))
    placeholder = colour(_t("placeholderFocusColor" if state == "focus" else "placeholderColor"))
    if error:
        bg, fg, border = (colour(_t("negativeBackgroundColor")),
                          colour(_t("negativeTextColor")), colour(_t("negativeBorderColor")))
        placeholder = colour(_t("inputErrorPlaceholderFocusColor" if state == "focus"
                                else "inputErrorPlaceholderColor"))
    right_pad = px(_t("iconWidth")) if icon else hpad
    field = Box(background=bg, color=fg, padding=(vpad, right_pad, vpad, hpad),
                border_width=(bw,) * 4, border_color=border, radius=px(_t("borderRadius")),
                font_px=em, font_weight=400)
    lab = None
    right_lab = None
    r = px(_t("borderRadius"))
    # `.label:first-child + input` (0,6,1) / `... + input:focus` (0,7,1)
    # outrank `.ui.input.error > input` (0,3,1) and so does the right
    # labeled input's `!important`: the side next to a label is
    # transparent, or the focus colour when focused, even in error.
    seam = colour(_t("focusBorderColor")) if state == "focus" else QColor(0, 0, 0, 0)
    left_seam = label and label_side == "left"
    right_seam = (label and label_side == "right") or right_label
    if left_seam or right_seam:
        field.radius = (0.0 if left_seam else r, 0.0 if right_seam else r,
                        0.0 if right_seam else r, 0.0 if left_seam else r)
        field.side_colors = (border, seam if right_seam else border, border,
                             seam if left_seam else border)
    L = _label.TOKENS
    if right_label:
        lhp_r = px(L["horizontalPadding"]) * em / px(L["medium"])
        lvp_r = px(_t("verticalPadding"))
        weight = {"bold": 700, "normal": 400}[L["fontWeight"]]
        if right_basic:
            # `.ui.basic.label`: white, the input's border all round, its padding less the border
            right_lab = Box(background=colour(_t("background")), color=QColor(text),
                            padding=(lvp_r, lhp_r - bw, lvp_r, lhp_r - bw),
                            border_width=(bw,) * 4, border_color=QColor(border),
                            radius=(0.0, r, r, 0.0), font_px=em, font_weight=weight)
        else:
            right_lab = Box(background=colour(L["backgroundColor"]), color=colour(L["color"]),
                            padding=(lvp_r, lhp_r, lvp_r, lhp_r), radius=(0.0, r, r, 0.0),
                            font_px=em, font_weight=weight, border_color=colour(L["color"]))
    if label:
        label_radius = (r, 0.0, 0.0, r) if label_side == "left" else (0.0, r, r, 0.0)
        lhp = px(L["horizontalPadding"]) * em / px(L["medium"])  # .833em at 1em = 14px
        lvp = px(_t("verticalPadding"))
        lab = Box(background=colour(L["backgroundColor"]), color=colour(L["color"]),
                  padding=(lvp, lhp, lvp, lhp), radius=label_radius, font_px=em,
                  font_weight={"bold": 700, "normal": 400}[L["fontWeight"]],
                  border_color=colour(L["color"]))
    if error:
        # `.ui.labeled.input.error > .ui.label`: a border of the error colour on top and bottom,
        # and on the outer side (the left of the first label, the right of the last one, which
        # a non-`right` input also gives its last label on the left). Each adds to the label's width.
        err = colour(_t("negativeBorderColor"))
        if lab is not None:
            lab.border_width = (bw, 0.0, bw, bw) if label_side == "left" else (bw, bw, bw, 0.0)
            lab.border_color = QColor(err)
        if right_lab is not None:
            if right_basic:            # its own border all round, in the error colour but the left
                right_lab.side_colors = (QColor(err), QColor(err), QColor(err), QColor(border_normal))
                right_lab.border_color = QColor(err)
            else:
                right_lab.border_width = (bw, bw, bw, 0.0)
                right_lab.border_color = QColor(err)
    root = Box(background=QColor(0, 0, 0, 0), color=text, font_px=em, font_weight=400,
               opacity=float(_t("disabledOpacity")) if state == "disabled" else 1.0)
    icon_opacity = None
    if icon:
        icon_opacity = float(_t("iconFocusOpacity" if state == "focus" else "iconOpacity"))
    return InputStyle(root, field, line, icon_opacity, lab, placeholder, right_lab)


def intrinsic_width(font_px: float, size: int = SIZE_ATTRIBUTE) -> float:
    """Content width Chromium gives `<input size=N>` in Lato Regular.

    LayoutTextControlSingleLine: ceil(N x avgCharWidth) + maxCharWidth -
    avgCharWidth, where avgCharWidth is the OS/2 xAvgCharWidth and
    maxCharWidth the head-table bbox width, both rounded to whole pixels.
    """
    avg, max_w = _char_widths.get(font_key(font_px, 400), lambda: _read_char_widths(font_px))
    return float(avg * size + max_w - avg)  # avg is whole, so the ceil is exact


_char_widths = Memo(64)


def _read_char_widths(font_px: float) -> tuple[int, int]:
    """(avgCharWidth, maxCharWidth) of the text font at ``font_px``, from its tables."""
    raw = QRawFont.fromFont(font(font_px, 400))
    head, os2 = bytes(raw.fontTable("head")), bytes(raw.fontTable("OS/2"))
    upem = struct.unpack(">H", head[18:20])[0]
    x_min, _, x_max, _ = struct.unpack(">hhhh", head[36:44])
    return (round(struct.unpack(">h", os2[2:4])[0] * font_px / upem),
            round((x_max - x_min) * font_px / upem))


class _FocusWatch(Watch):
    TYPES = FOCUS | {QEvent.Type.MouseButtonRelease}

    def act(self, owner, obj, event) -> None:
        if event.type() in FOCUS:
            owner._restyle()
        else:
            owner.clicked.emit()


class Input(BoxWidget):
    """`.ui.input`; ``icon`` (a Fomantic icon name) on the right, ``label``
    text for a labeled input.

    ``label_side`` is `left` (`.ui.labeled.input`) or `right`
    (`.ui.right.labeled.input`, a unit after the value). ``label_icon`` gives a label holding
    only an icon (`<div class="ui icon label">`) instead of text: a Fomantic icon name, or a
    ``QIcon`` or ``QPixmap`` of the application's own, drawn in a 1 em square (a ``QIcon`` is
    painted at the device's pixel ratio, so a coloured icon keeps its physical-pixel weight).
    ``right_label`` is a second label, text, after the value (`.ui.right.labeled.input` with a
    label as its first and its last child): the first label is then on the left, whatever
    ``label_side`` was left as, and ``right_label_basic`` makes the second one a `.basic` label. ``fluid`` is
    `.ui.fluid.input`: the `<input>` takes the width its layout gives, less the
    label's, instead of the `size=20` width. ``placeholder`` is the `<input
    placeholder>` text, drawn in Fomantic's placeholder colour for the state.
    """

    clicked = Signal()  # a pointer click on the text field (DOM `click`)

    def __init__(self, icon: str | None = None, label: str | None = None,
                 error: bool = False, disabled: bool = False,
                 parent: QWidget | None = None, *, label_side: str = "left",
                 label_icon: str | QIcon | QPixmap | None = None, fluid: bool = False,
                 placeholder: str | None = None, right_label: str | None = None,
                 right_label_basic: bool = False):
        super().__init__(parent)
        if label and label_icon is not None:
            raise ValueError("a label holds text or an icon, not both")
        if right_label and label_side == "right":
            raise ValueError("right_label goes with a label on the left")
        if isinstance(label_icon, QPixmap):
            label_icon = QIcon(label_icon)
        if isinstance(label_icon, str):
            _icon.require(label_icon)
        self.icon, self.label_text, self.error = icon, label, error
        self.label_icon, self.label_side = label_icon, label_side
        self.right_label_text, self.right_label_basic = right_label or None, bool(right_label_basic)
        self.fluid = fluid
        self.in_form = False
        resolve(icon=icon, label=self.has_label(), label_side=label_side,
                right_label=self.has_right_label())  # validate early
        if fluid:
            self.set_fluid(True)
        self.field = self._make_editor()
        self.field.setFont(font(px(_t("emSize")), 400))
        self.field.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        # Tab reaches the wrapper, which forwards focus to the editor (with
        # NoFocus, Qt's tab chain skipped the proxied editor entirely:
        # measured). No click focus: a click on the label must not focus.
        # setFocusPolicy propagates to the focus proxy, so the editor's own
        # policy is set after it.
        self.setFocusProxy(self.field)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        watch = _FocusWatch(self)
        for source in self._focus_sources():
            source.installEventFilter(watch)
        s = self.style_now()
        self._tracks = [
            Track(self, t["property"], s.field.border_color if t["property"] == "border-color"
                  else 0.0, ms(_t(t["duration"])), _t(t["easing"]), self.update)
            for t in TRANSITIONS]
        if icon:
            self._tracks.append(Track(self, "opacity", s.icon_opacity,
                                      ms(ICON_TRANSITION["duration"]),
                                      _t(ICON_TRANSITION["easing"]), self.update))
        if disabled:
            self.setEnabled(False)
        self.set_placeholder(placeholder)
        self._apply()

    def _make_editor(self) -> QWidget:
        """The frameless, transparent editor over the text area (a subclass may use another
        widget that has ``hasFocus``, ``setFont`` and ``setGeometry`` and paints its own text)."""
        editor = QLineEdit(self)
        editor.setFrame(False)
        return editor

    def _focus_sources(self) -> list[QWidget]:
        """The widgets whose focus events restyle the box (the editor, and any child of it
        that takes the focus in its place)."""
        return [self.field]

    # -- state ------------------------------------------------------------
    def has_label(self) -> bool:
        return bool(self.label_text) or self.label_icon is not None

    def has_right_label(self) -> bool:
        return bool(self.right_label_text)

    def _labels_changed(self) -> None:
        """A label came, went or changed: the corners and borders of the <input>, the size hint
        and the editor follow (the widget keeps its size: a layout asks for the new hint)."""
        self.updateGeometry()
        self._restyle()
        self.update()

    def set_label(self, text: str | None) -> None:
        """Set the label's text (``None`` or '' removes the label); it replaces an icon label."""
        text = text or None
        if text == self.label_text and self.label_icon is None:
            return
        self.label_text, self.label_icon = text, None
        self._labels_changed()

    def set_label_icon(self, icon: "str | QIcon | QPixmap | None") -> None:
        """Set the label's icon: a Fomantic icon name, a ``QIcon`` or a ``QPixmap`` (``None``
        removes the label); it replaces a text label. A wrong name raises ``ValueError`` and
        changes nothing."""
        if isinstance(icon, QPixmap):
            icon = QIcon(icon)
        if isinstance(icon, str):
            _icon.require(icon)
        self.label_text, self.label_icon = None, icon
        self._labels_changed()

    def set_right_label(self, text: str | None) -> None:
        """Set the second label's text, after the value (``None`` or '' removes it). It goes
        with a label on the left: an input whose one label is on the right raises ``ValueError``."""
        text = text or None
        if text and self.label_side == "right":
            raise ValueError("right_label goes with a label on the left")
        if text == self.right_label_text:
            return
        self.right_label_text = text
        self._labels_changed()

    def state(self) -> str:
        if not self.isEnabled():
            return "disabled"
        return "focus" if self.field.hasFocus() else "default"

    def style_now(self) -> InputStyle:
        return resolve(self.state(), self.error, self.icon, self.has_label(), self.label_side,
                       self.in_form, right_label=self.has_right_label(),
                       right_basic=self.right_label_basic)

    def _editor_colours(self, state: str) -> tuple[QColor, QColor]:
        """The text and the placeholder in ``state``. (In a form the text fades to its new colour
        with the border. The editor takes it at once: each step would be a new stylesheet.)"""
        s = shared_style(resolve, (TOKENS, _label.TOKENS, _form.TOKENS), state, self.error,
                         in_form=self.in_form)
        return s.field.color, s.placeholder

    def _geometry_style(self) -> InputStyle:
        """``style_now()`` to read lengths and fonts from (``_box.shared_style``)."""
        return shared_style(resolve, (TOKENS, _label.TOKENS, _form.TOKENS), self.state(),
                            self.error, self.icon, self.has_label(), self.label_side,
                            self.in_form, right_label=self.has_right_label(),
                            right_basic=self.right_label_basic)

    def set_error(self, error: bool) -> None:
        """Toggle the `error` class (the colours and the border colour transition)."""
        self.error = bool(error)
        self._restyle()

    def set_in_form(self, in_form: bool = True) -> None:
        """The input sits in a `.ui.form .field` (a ``FormField`` sets this on its control).

        form.css restyles the <input>: its focused text is .95 black, and it transitions
        `color` and `border-color` (`.ui.form input { transition: color, border-color }`)
        where input.css transitions `box-shadow` and `border-color`; the text colour then
        fades like the border does."""
        in_form = bool(in_form)
        if in_form == self.in_form:
            return
        self.in_form = in_form
        old, new = ("box-shadow", "color") if in_form else ("color", "box-shadow")
        index = next(i for i, t in enumerate(self._tracks) if t.prop == old)
        self._tracks[index].anim.stop()
        s = self.style_now()
        self._tracks[index] = Track(
            self, new, s.field.color if new == "color" else 0.0, ms(_t("defaultDuration")),
            _t("defaultEasing"), self._apply if new == "color" else self.update)
        self._restyle()

    def _text_colour(self, style: InputStyle) -> QColor:
        """The <input>'s text colour now: animated when a form transitions `color`."""
        return self._track("color").value if self.in_form else style.field.color

    def set_fluid(self, fluid: bool = True) -> None:
        """`.ui.fluid.input`: the `<input>` takes the width the layout gives, less the label's."""
        self.fluid = bool(fluid)
        policy = self.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding if fluid
                                   else QSizePolicy.Policy.Preferred)
        self.setSizePolicy(policy)
        if hasattr(self, "field"):
            self._place_field()
            self.update()

    def value(self) -> str:
        return self.field.text()

    def _line_edit(self) -> QLineEdit:
        """The ``QLineEdit`` that shows the text (a spin box hosts one)."""
        return self.field if isinstance(self.field, QLineEdit) else self.field.lineEdit()

    def set_placeholder(self, text: str | None) -> None:
        """Set the `placeholder` attribute; ``None`` or an empty string removes it. Its colour
        follows the state (``_apply`` sets the ``PlaceholderText`` palette role)."""
        self._line_edit().setPlaceholderText(text or "")

    def placeholder(self) -> str:
        return self._line_edit().placeholderText()

    def tracks(self) -> list[Track]:
        return list(self._tracks)

    def _track(self, prop: str) -> Track:
        return next(t for t in self._tracks if t.prop == prop)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._restyle()

    def mousePressEvent(self, event) -> None:
        # The editor covers only the text area: a press on the <input>'s
        # padding or border focuses it too, as in the browser. A press on the
        # label does not (a `div.ui.label` is not focusable).
        if self.field_rect().contains(event.position()):
            self.field.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def _restyle(self) -> None:
        s = self.style_now()
        self._track("border-color").retarget(s.field.border_color)
        if self.in_form:
            self._track("color").retarget(s.field.color)
        if self.icon:
            self._track("opacity").retarget(s.icon_opacity)
        self._apply()

    def _apply(self) -> None:
        s = self.style_now()
        rest = self._editor_colours("default" if self.isEnabled() else "disabled")
        focus = self._editor_colours("focus")
        for editor in self._focus_sources():
            _neutralise(editor, rest, focus)        # (a new sheet sets the palette: so before it)
            pal = editor.palette()
            for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive,
                          QPalette.ColorGroup.Disabled):
                pal.setColor(group, QPalette.ColorRole.Text, self._text_colour(s))
                pal.setColor(group, QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
                pal.setColor(group, QPalette.ColorRole.Window, QColor(0, 0, 0, 0))
                pal.setColor(group, QPalette.ColorRole.PlaceholderText, s.placeholder)
            editor.setPalette(pal)
        if s.root.opacity < 1.0:
            effect = QGraphicsOpacityEffect(self)
            effect.setOpacity(s.root.opacity)
            self.setGraphicsEffect(effect)
        else:
            self.setGraphicsEffect(None)
        self._place_field()
        self.update()

    # -- geometry ---------------------------------------------------------
    def label_content_width(self) -> float:
        """The label's content: the text's advance, or the icon glyph's (`width: auto`)."""
        b = self._geometry_style().label
        if isinstance(self.label_icon, QIcon):
            return b.font_px                      # the application's icon: a 1 em square
        if self.label_icon is not None:
            return _icon.advance_em(self.label_icon, 1.0) * b.font_px
        return text_width(self.label_text, b.font_px, b.font_weight)

    def label_width(self) -> float:
        s = self._geometry_style()
        if s.label is None:
            return 0.0
        b = s.label
        bw = b.border_width
        return round(bw[3] + b.padding[3] + self.label_content_width() + b.padding[1] + bw[1])

    def right_label_width(self) -> float:
        """The second label's border box width: its border, its padding and its text."""
        b = self._geometry_style().right_label
        if b is None:
            return 0.0
        bw = b.border_width
        return round(bw[3] + b.padding[3] + text_width(self.right_label_text, b.font_px,
                                                       b.font_weight) + b.padding[1] + bw[1])

    def _size_chars(self) -> int:
        """The `<input size>` the intrinsic width counts: the default 20."""
        return SIZE_ATTRIBUTE

    def _decoration_width(self) -> float:
        """Room at the right of the text area that the browser reserves for the control's own
        decoration (a number input's spin button); counted in the width and left out of the
        text area."""
        return 0.0

    def _paint_decoration(self, p: QPainter, style: InputStyle) -> None:
        """Paint that the browser draws inside the <input> (hook for the spin button)."""

    def field_size(self, natural: bool = False) -> tuple[float, float]:
        """The `<input>` box: its `size=20` width, or (fluid, once placed) what the layout gives.
        ``natural`` asks for the former (sizeHint must not feed the geometry back)."""
        s = self._geometry_style()
        f = s.field
        t, r, b, left = f.padding
        w = (2 * f.border_width[1] + left
             + intrinsic_width(f.font_px, self._size_chars()) + self._decoration_width() + r)
        h = 2 * f.border_width[0] + t + s.line_height + b
        if self.fluid and not natural and self.testAttribute(Qt.WidgetAttribute.WA_Resized):
            # `.ui.fluid.input > input { width: 0 !important; flex: 1 0 auto }`: it takes
            # what the label leaves over (never less than its own padding and borders).
            floor = 2 * f.border_width[1] + left + self._decoration_width() + r
            w = max(float(self.width()) - self.label_width() - self.right_label_width(), floor)
        return w, h

    def field_rect(self) -> QRectF:
        w, h = self.field_size()
        x = self.label_width() if self.label_side == "left" else 0.0
        return QRectF(x, 0.0, round(w), round(h))

    def label_rect(self) -> QRectF | None:
        if not self.has_label():
            return None
        x = 0.0 if self.label_side == "left" else self.field_rect().right()
        return QRectF(x, 0.0, self.label_width(), self.field_rect().height())

    def right_label_rect(self) -> QRectF | None:
        if not self.has_right_label():
            return None
        return QRectF(self.field_rect().right(), 0.0, self.right_label_width(),
                      self.field_rect().height())

    def label_icon_rect(self) -> QRectF | None:
        """The icon glyph's box inside an icon-only label (`.ui.icon.label > .icon`: `width:
        auto`, 1em tall, centred by `margin: 0 auto`)."""
        lr = self.label_rect()
        if lr is None or self.label_icon is None:
            return None
        b = self._geometry_style().label
        w = self.label_content_width()
        return QRectF(lr.left() + b.border_width[3] + b.padding[3],
                      lr.top() + b.border_width[0] + b.padding[0], w, b.font_px)

    def icon_rect(self) -> QRectF | None:
        if not self.icon:
            return None
        fr, iw = self.field_rect(), px(_t("iconWidth"))
        return QRectF(fr.right() - iw, fr.top(), iw, fr.height())

    def text_rect(self) -> QRectF:
        s = self._geometry_style()
        f, fr = s.field, self.field_rect()
        t, r, b, left = f.padding
        bw = f.border_width
        return QRectF(fr.left() + bw[3] + left, fr.top() + bw[0] + t,
                      fr.width() - bw[3] - left - r - bw[1] - self._decoration_width(),
                      s.line_height)

    def _place_field(self) -> None:
        # QLineEdit keeps a 2 px horizontal / 1 px vertical inner margin
        # (QLineEditPrivate): widen the editor by it so the text starts at
        # the CSS content edge. A content edge on a half pixel (the 17 px line box starts at
        # 10.5) is snapped up, as Chromium does when it paints the text: Python's round() goes
        # to the even pixel, which put the text a pixel above Chromium's (measured on a number
        # input's value: ink rows 15-24 there, 14-23 here).
        tr = self.text_rect()
        self.field.setGeometry(snap(tr.left()) - 2, snap(tr.top()) - 1,
                               snap(tr.width()) + 4, snap(tr.height()) + 2)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_field()

    def sizeHint(self) -> QSize:
        w, h = self.field_size(natural=True)
        return QSize(round(round(w) + self.label_width() + self.right_label_width()), round(h))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def box_dict(self) -> dict:
        return {"x": 0.0, "y": 0.0, "width": float(self.width()),
                "height": float(self.height())}

    # -- painting ---------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:
        s = self.style_now()
        p = open_painter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        lr = self.label_rect()
        if lr is not None:
            b = s.label
            paint_box(p, lr, b)
            if isinstance(self.label_icon, QIcon):
                ir = self.label_icon_rect()
                size = round(b.font_px)
                x, y = round(ir.center().x() - size / 2), round(ir.center().y() - size / 2)
                # the pixmap of the device's pixel ratio, drawn 1:1 on physical pixels (an icon
                # drawn for that ratio keeps the weight of its strokes)
                dpr = abs(p.deviceTransform().m11())     # physical pixels per logical one
                p.drawPixmap(QPointF(x, y), self.label_icon.pixmap(QSize(size, size), dpr))
            elif self.label_icon is not None:
                ir = self.label_icon_rect()
                size = round(b.font_px)
                img = _icon.render(self.label_icon, size, b.color)
                p.drawImage(QPointF(round(ir.center().x() - size / 2),
                                    round(ir.center().y() - size / 2)), img)
            else:
                y = baseline(lr.top() + b.border_width[0] + b.padding[0], b.font_px, b.font_px,
                             b.font_weight)
                # a stretched flex item: the line box sits at the top padding edge
                p.setFont(font(b.font_px, b.font_weight))
                p.setPen(b.color)
                draw_text(p, QPointF(lr.left() + b.border_width[3] + b.padding[3], y),
                          self.label_text)
        rr = self.right_label_rect()
        if rr is not None:
            rb = s.right_label
            paint_box(p, rr, rb)
            top = rr.top() + rb.border_width[0] + rb.padding[0]
            p.setFont(font(rb.font_px, rb.font_weight))
            p.setPen(rb.color)
            draw_text(p, QPointF(rr.left() + rb.border_width[3] + rb.padding[3],
                                 baseline(top, rb.font_px, rb.font_px, rb.font_weight)),
                      self.right_label_text)
        paint_box(p, self.field_rect(), s.field, border=self._track("border-color").value)
        self._paint_decoration(p, s)
        ir = self.icon_rect()
        if ir is not None:
            size = round(s.field.font_px)
            img = _icon.render(self.icon, size, s.root.color)
            p.setOpacity(self._track("opacity").value)
            p.drawImage(QPointF(round(ir.center().x() - size / 2),
                                round(ir.center().y() - size / 2)), img)
            p.setOpacity(1.0)
        p.end()


def declared_transitions(widget: Input) -> list[dict]:
    """Timing read back from the live animations of the <input> (tier 3)."""
    out = []
    # the <input>'s own transitions: `.ui.input > input`'s, or the form's when it is in one
    names = ("color", "border-color") if widget.in_form else tuple(
        spec["property"] for spec in TRANSITIONS)
    for prop in names:
        anim = widget._track(prop).anim
        curve = anim.easingCurve()
        out.append({"part": "field", "property": prop,
                    "duration_ms": float(anim.duration()),
                    "delay_ms": 0.0, "easing_type": curve.type().name,
                    "bezier": bezier_of(curve)})
    return out

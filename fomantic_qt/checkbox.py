# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
#
# Values derived from Fomantic-UI 2.9.4 theme variables and checkbox.css (MIT);
# see NOTICE.
"""Fomantic `.ui.checkbox` and `.ui.toggle.checkbox`.

One widget, two variants:

- ``"checkbox"``: a 17 px box with Fomantic's own check / dash glyphs (the
  ``Checkbox`` icon font that checkbox.css embeds as WOFF, unpacked to TrueType by
  tools/vendor_checkbox.py: ``fomantic_qt/assets/fonts/fomantic/Checkbox.ttf``); checked, unchecked or
  indeterminate.
- ``"toggle"``: a 49 x 21 px lane with a 21 px knob that slides in 300 ms.

Behaviour follows Fomantic's checkbox module: a click anywhere on the widget
toggles it and then focuses it; Space and Enter toggle the focused widget;
Escape removes focus; on a toggle, Left unchecks and Right checks.
Indeterminate becomes checked on the next toggle. Keyboard toggles are not
clicks (the module changes the input without a click event), so ``clicked``
fires for the pointer only; ``toggled`` / ``stateChanged`` fire for both.
A disabled widget is neither focusable nor activatable (Qt's model; the
project's ``disabled-follows-qt`` decision).

``paint_checkbox(p, rect, value, state)`` paints a box with its check or dash with a painter, and
``paint_toggle(p, rect, checked, state)`` a toggle's lane and knob, for an item delegate that has no
widget; the ``Checkbox`` widget draws through the same code.

Every visual value comes from ``TOKENS`` (Fomantic's checkbox-scope LESS
variables) and every animation from ``TRANSITIONS``; the harness reads both.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import (QAccessible, QAccessibleStateChangeEvent, QColor, QFont, QFontMetricsF, QImage,
                           QLinearGradient, QPainter, QPainterPath)
from PySide6.QtWidgets import QAbstractButton, QWidget

from fomantic_qt._accessible import CheckInterface, answer_screen_readers
from fomantic_qt._painting import Layer, open_painter, paints
from fomantic_qt._alive import LateAnimation, holds_window, while_alive
from fomantic_qt._box import (ComputedMargins, Memo, _logical_dpi, draw_aligned,
                              take_margins_method)
from fomantic_qt._css import mark_px, px_unit
from fomantic_qt._timing import easing_curve, ms, timing
from fomantic_qt.button import _mix, colour
from fomantic_qt.config import state_key, text_font
from fomantic_qt.fonts import families_of

CheckState = Qt.CheckState

# Fomantic LESS variables in the checkbox scope (site.variables, then
# checkbox.variables), resolved. Same value forms as fomantic_qt.tokens.
TOKENS: dict[str, str] = {
    "emSize": "14px",
    "defaultDuration": "100ms",
    "defaultEasing": "ease",
    # Box
    "checkboxSize": "17px",
    "checkboxLineHeight": "17px",
    "labelDistance": "26px",
    "checkboxBackground": "#ffffff",
    "solidBorderColor": "#d4d4d5",
    "checkboxBorderRadius": "3px",
    "checkboxCheckFontSize": "14px",
    "checkboxColor": "rgba(0, 0, 0, 0.87)",
    "labelFontSize": "14px",
    "labelColor": "rgba(0, 0, 0, 0.87)",
    # States
    "checkboxHoverBackground": "#ffffff",
    "checkboxHoverBorderColor": "rgba(34, 36, 38, 0.35)",
    "labelHoverColor": "rgba(0, 0, 0, 0.8)",
    "checkboxPressedBackground": "#f9fafb",
    "checkboxPressedBorderColor": "rgba(34, 36, 38, 0.35)",
    "checkboxPressedColor": "rgba(0, 0, 0, 0.95)",
    "labelPressedColor": "rgba(0, 0, 0, 0.95)",
    "checkboxFocusBackground": "#ffffff",
    "checkboxFocusBorderColor": "#96c8da",
    "checkboxFocusCheckColor": "rgba(0, 0, 0, 0.95)",
    "labelFocusColor": "rgba(0, 0, 0, 0.95)",
    "checkboxActiveBackground": "#ffffff",
    "checkboxActiveBorderColor": "rgba(34, 36, 38, 0.35)",
    "checkboxActiveCheckColor": "rgba(0, 0, 0, 0.95)",
    "checkboxActiveCheckOpacity": "1",
    "checkboxActiveFocusBackground": "#ffffff",
    "checkboxActiveFocusBorderColor": "#96c8da",
    "checkboxActiveFocusCheckColor": "rgba(0, 0, 0, 0.95)",
    "checkboxIndeterminateBackground": "#ffffff",
    "checkboxIndeterminateBorderColor": "rgba(34, 36, 38, 0.35)",
    "checkboxIndeterminateCheckOpacity": "1",
    "checkboxIndeterminateCheckColor": "rgba(0, 0, 0, 0.95)",
    "disabledCheckboxOpacity": "0.5",
    "disabledCheckboxLabelColor": "#000000",
    # Toggle
    "toggleLaneWidth": "49px",
    "toggleHandleSize": "21px",
    "toggleTransitionDuration": "300ms",
    "toggleLaneBackground": "rgba(0, 0, 0, 0.05)",
    "toggleOffOffset": "-0.7px",
    "toggleOnOffset": "30.1px",
    "toggleLabelDistance": "63px",
    "toggleLabelOffset": "2.1px",
    "toggleFocusColor": "rgba(0, 0, 0, 0.15)",
    "toggleHoverColor": "rgba(0, 0, 0, 0.15)",
    "toggleOffLabelColor": "rgba(0, 0, 0, 0.87)",
    "toggleOnLabelColor": "rgba(0, 0, 0, 0.95)",
    "toggleOnLaneColor": "#2185d0",
    "toggleOnFocusLaneColor": "#0d71bb",
}
# Written in px in Fomantic's CSS: not scaled with the root em (see _css.CssPx).
mark_px(TOKENS, "checkboxCheckFontSize", "checkboxLineHeight", "checkboxSize")
T = TOKENS
_hints = Memo(1024)         # Checkbox.sizeHint
_ink_margins = Memo(8)      # Checkbox.margins of a toggle

# The toggle knob's compound values (@handleBackground = @white
# @subtleGradient, @handleBoxShadow = @subtleShadow, 0 0 0 1px @borderColor
# inset). Tier 1 has no kind for a gradient or a shadow list; tier 2 compares
# them as declared values.
KNOB_BACKGROUND = "#ffffff"
KNOB_GRADIENT = ("rgba(0, 0, 0, 0)", "rgba(0, 0, 0, 0.05)")
KNOB_SHADOWS = ("rgba(34, 36, 38, 0.15) 0px 1px 2px 0px",
                "rgba(34, 36, 38, 0.15) 0px 0px 0px 1px inset")
LANE_RADIUS = "7000px"  # @circularRadius (500rem): clamped to a semicircle

# Machine-readable animation table (tier 3 "declared timing"), per variant
# and per part, mirroring the CSS `transition` lists: label `color`; box
# (label::before) `border, opacity, transform, box-shadow`; mark
# (label::after) the same as the box on a checkbox, `background, left` on a
# toggle. `duration` / `easing` name a token (or hold a literal).
_BOX = ("border", "opacity", "transform", "box-shadow")
TRANSITIONS: dict[str, list[dict]] = {
    variant: (
        [{"part": "label", "property": "color", "duration": "defaultDuration",
          "easing": "defaultEasing", "delay_ms": 0.0}]
        + [{"part": "box", "property": p, "duration": "defaultDuration",
            "easing": "defaultEasing", "delay_ms": 0.0} for p in _BOX]
        + ([{"part": "mark", "property": p, "duration": "defaultDuration",
             "easing": "defaultEasing", "delay_ms": 0.0} for p in _BOX]
           if variant == "checkbox" else
           [{"part": "mark", "property": p, "duration": "toggleTransitionDuration",
             "easing": "defaultEasing", "delay_ms": 0.0} for p in ("background", "left")])
    )
    for variant in ("checkbox", "toggle")
}

VARIANTS = ("checkbox", "toggle")
GLYPHS = {"checked": ("", "checkboxCheckFontSize"), "indeterminate": ("", None)}
INDETERMINATE_GLYPH_PX = 12  # checkbox.css theme override: `font-size: 12px` (CSS px)
CHECK_FONT = Path(__file__).resolve().parent / "assets" / "fonts" / "fomantic" / "Checkbox.ttf"


def _px(name: str) -> float:
    v = T[name]
    assert v.endswith("px"), (name, v)
    return float(v[:-2]) * px_unit(v)


# The property of a track -> its animation (the handle takes the lane's colour with it).
_ANIMATIONS = {"color": "checkbox.color", "border": "checkbox.border", "left": "checkbox.toggle"}


def _css(c: QColor) -> str:
    if c.alpha() == 255:
        return f"rgb({c.red()}, {c.green()}, {c.blue()})"
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(c.alphaF(), 4):g})"


# The two glyphs of the font as outlines, for a system where Qt does not load it (#110): (advance, points),
# in units of 1/1024 em with y up; two numbers are a line, four a quadratic curve. The font's ascent is 960
# and its descent 64. ``tests/test_checkbox_assets.py`` compares them with the file.
OUTLINES: dict[str, tuple[int, tuple[tuple[int, ...], ...]]] = {
    "checked": (1024, (
        (955, 627), (955, 605, 939, 589), (447, 97), (431, 81, 409, 81), (386, 81, 370, 97), (85, 382),
        (69, 398, 69, 421), (69, 443, 85, 459), (163, 537), (179, 553, 202, 553), (225, 553, 241, 537),
        (409, 369), (783, 744), (799, 760, 822, 760), (845, 760, 861, 744), (939, 666),
        (955, 650, 955, 627))),
    "indeterminate": (805, (
        (805, 530), (805, 421), (805, 398, 789, 382), (773, 366, 750, 366), (55, 366), (32, 366, 16, 382),
        (0, 398, 0, 421), (0, 530), (0, 553, 16, 569), (32, 585, 55, 585), (750, 585),
        (773, 585, 789, 569), (805, 553, 805, 530))),
}
_EM, _ASCENT, _DESCENT = 1024, 960, 64


def _outline(mark: str, font_px: int) -> QPainterPath:
    """The glyph of ``mark`` at that font size, from its origin on the baseline."""
    k, path = font_px / _EM, QPainterPath()
    first, *rest = OUTLINES[mark][1]
    path.moveTo(first[0] * k, -first[1] * k)
    for points in rest:
        scaled = [v * k if i % 2 == 0 else -v * k for i, v in enumerate(points)]
        (path.lineTo if len(scaled) == 2 else path.quadTo)(*scaled)
    path.closeSubpath()
    return path


# -- the cascade ---------------------------------------------------------------

@dataclass
class Style:
    """Declared style of one variant x state, in CSS terms (what tier 2 reads)."""
    label_color: QColor
    label_opacity: float
    box_background: QColor
    box_border: QColor            # a toggle's lane has a 0 px border: declared only
    mark_color: QColor
    mark: str | None              # checkbox glyph state, or None when not rendered
    mark_left: float              # toggle knob offset; 0 on a checkbox
    lane: bool                    # toggle


def split_state(state: str) -> tuple[str, str]:
    """'checked-hover' -> ('checked', 'hover'); 'hover' -> ('unchecked', 'hover')."""
    for value in ("checked", "indeterminate"):
        if state == value:
            return value, "default"
        if state.startswith(value + "-"):
            return value, state[len(value) + 1:]
    return "unchecked", state


def resolve_style(variant: str, state: str) -> Style:
    """Fomantic's checkbox cascade for one state, flattened.

    ``state`` is ``[checked-|indeterminate-]<interaction>`` (see
    harness/components/checkbox.py); interaction is default, hover, focus,
    active (pressed, which is also hovered) or disabled.
    """
    value, i = split_state(state)
    on = value != "unchecked"
    if variant == "checkbox":
        label = {"disabled": "disabledCheckboxLabelColor", "focus": "labelFocusColor",
                 "hover": "labelHoverColor", "active": "labelHoverColor",
                 "default": "labelColor"}[i]
        if value == "unchecked":
            bg = {"default": "checkboxBackground", "hover": "checkboxHoverBackground",
                  "focus": "checkboxFocusBackground", "active": "checkboxPressedBackground",
                  "disabled": "checkboxBackground"}[i]
            border = {"default": "solidBorderColor", "hover": "checkboxHoverBorderColor",
                      "focus": "checkboxFocusBorderColor",
                      "active": "checkboxPressedBorderColor",
                      "disabled": "solidBorderColor"}[i]
        elif value == "checked":
            bg = "checkboxActiveFocusBackground" if i == "focus" else "checkboxActiveBackground"
            border = ("checkboxActiveFocusBorderColor" if i == "focus"
                      else "checkboxActiveBorderColor")
        else:
            bg = ("checkboxActiveFocusBackground" if i == "focus"
                  else "checkboxIndeterminateBackground")
            border = ("checkboxActiveFocusBorderColor" if i == "focus"
                      else "checkboxIndeterminateBorderColor")
        mark = {"checked": ("checkboxActiveFocusCheckColor" if i == "focus"
                            else "checkboxActiveCheckColor"),
                "indeterminate": ("checkboxActiveFocusCheckColor" if i == "focus"
                                  else "checkboxIndeterminateCheckColor"),
                "unchecked": "checkboxColor"}[value]
        return Style(colour(T[label]), float(T["disabledCheckboxOpacity"]) if i == "disabled"
                     else 1.0, colour(T[bg]), colour(T[border]), colour(T[mark]),
                     value if on else None, 0.0, lane=False)
    if variant == "toggle":
        if value == "checked":
            label = "toggleOnLabelColor"
        else:
            label = {"disabled": "disabledCheckboxLabelColor", "focus": "labelFocusColor",
                     "hover": "labelHoverColor", "active": "labelHoverColor",
                     "default": "toggleOffLabelColor"}[i]
        if value == "checked":
            lane = "toggleOnFocusLaneColor" if i == "focus" else "toggleOnLaneColor"
        else:
            lane = {"hover": "toggleHoverColor", "active": "toggleHoverColor",
                    "focus": "toggleFocusColor"}.get(i, "toggleLaneBackground")
        # The lane's border is `none` (0 px): its colour is currentColor except
        # where the checked rule names one; declared, never painted.
        border = (colour(T["checkboxActiveBorderColor"])
                  if value == "checked" and i in ("default", "disabled") else colour(T[label]))
        knob = {"focus": "checkboxFocusCheckColor",
                "active": "checkboxPressedColor"}.get(
            i, "checkboxActiveCheckColor" if value == "checked" else "checkboxColor")
        left = _px("toggleOnOffset") if value == "checked" else _px("toggleOffOffset")
        return Style(colour(T[label]), float(T["disabledCheckboxOpacity"]) if i == "disabled"
                     else 1.0, colour(T[lane]), border, colour(T[knob]), "knob", left,
                     lane=True)
    raise ValueError(variant)


# -- animation ------------------------------------------------------------------

class _Track(LateAnimation):
    """One animated value driven by a QVariantAnimation 0..1."""

    def __init__(self, owner: QWidget, spec: dict, value):
        self.spec = spec
        self.start = self.end = self.value = value
        duration, easing = spec["duration"], spec["easing"]     # names of tokens, or literals
        self._plan(owner, timing(_ANIMATIONS[spec["property"]], ms(T.get(duration, duration)),
                                 T.get(easing, easing)))

    def retarget(self, value) -> None:
        if self._equal(value, self.end):
            return
        self.start, self.end = self.value, value
        self.anim.stop()
        self.anim.setCurrentTime(0)
        self.anim.start()

    def jump(self, value) -> None:
        self.halt()
        self.start = self.end = self.value = value

    @staticmethod
    def _equal(a, b) -> bool:
        return a.rgba() == b.rgba() if isinstance(a, QColor) else a == b

    def _step(self, t) -> None:
        t = float(t)
        if isinstance(self.start, QColor):
            self.value = _mix(self.start, self.end, t)
        else:
            self.value = self.start + (self.end - self.start) * t
        self.owner.update()


def _spec(variant: str, part: str, prop: str) -> dict:
    return next(t for t in TRANSITIONS[variant] if t["part"] == part and t["property"] == prop)


# -- the widget -------------------------------------------------------------------

class Checkbox(QAbstractButton):
    """`.ui.checkbox` (variant 'checkbox') or `.ui.toggle.checkbox` ('toggle')."""

    stateChanged = Signal(int)

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        take_margins_method(cls)

    def __init__(self, text: str = "", variant: str = "checkbox",
                 parent: QWidget | None = None):
        super().__init__(parent)
        if variant not in VARIANTS:
            raise ValueError(variant)
        self.variant = variant
        self.setText(text)
        self.setCheckable(True)
        # Tab focuses; a press does not (the module focuses after the click).
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hovered = False
        self._indeterminate = self._told_dash = False
        self._notified = False
        answer_screen_readers()
        font = text_font()
        font.setPixelSize(round(_px("labelFontSize")))
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        self.setFont(font)
        s = self.style_now()
        self._label = _Track(self, _spec(variant, "label", "color"), s.label_color)
        self._border = _Track(self, _spec(variant, "box", "border"), s.box_border)
        self._left = (_Track(self, _spec(variant, "mark", "left"), s.mark_left)
                      if variant == "toggle" else None)
        self.toggled.connect(self._on_toggled)
        self.pressed.connect(self._restyle)
        self.released.connect(self._restyle)

    # -- value --------------------------------------------------------------
    def checkState(self) -> Qt.CheckState:  # noqa: N802 - Qt naming
        if self._indeterminate:
            return CheckState.PartiallyChecked
        return CheckState.Checked if self.isChecked() else CheckState.Unchecked

    def setCheckState(self, state) -> None:  # noqa: N802 - Qt naming
        # ``setChecked`` emits ``toggled`` when ``isChecked()`` changes, and ``_on_toggled`` then
        # calls ``_changed``. A change that leaves ``isChecked()`` as it was (unchecked <->
        # indeterminate) emits no ``toggled``, so ``_changed`` runs here. Each way, once.
        before = self.checkState()
        self._indeterminate = state == CheckState.PartiallyChecked
        self._notified = False
        self.setChecked(state == CheckState.Checked)
        if self.checkState() != before and not self._notified:
            self._changed()

    def is_checked(self) -> bool:
        return self.isChecked() and not self._indeterminate

    def is_indeterminate(self) -> bool:
        return self._indeterminate

    def nextCheckState(self) -> None:  # noqa: N802 - Qt naming
        # The module's toggle(): indeterminate or unchecked -> checked.
        if self._indeterminate or not self.isChecked():
            self.setCheckState(CheckState.Checked)
        else:
            self.setCheckState(CheckState.Unchecked)

    def _on_toggled(self, checked) -> None:
        if checked:         # (``toggle()``, also from C++, on the dash: checked, as after a click)
            self._indeterminate = False
        self._changed()

    def _changed(self) -> None:
        self._notified = True
        self._restyle()
        if self._indeterminate != self._told_dash:
            # (Qt itself tells a screen reader only when ``isChecked()`` changes. The dash is "checked" and
            # "mixed" for it, and the bridge of Linux passes on the change of "checked" alone.)
            self._told_dash = self._indeterminate
            change = QAccessible.State()
            change.checkStateMixed = change.checked = True
            QAccessible.updateAccessibility(QAccessibleStateChangeEvent(self, change))
        self.stateChanged.emit(int(self.checkState().value))

    def accessible_interface(self) -> CheckInterface:
        """What a screen reader gets (``_accessible``): a check box that can be "mixed"."""
        return CheckInterface(self)

    # -- state ----------------------------------------------------------------
    def interaction(self) -> str:
        """The CSS interaction state, in cascade priority (focus wins)."""
        if not self.isEnabled():
            return "disabled"
        if self.hasFocus():
            return "focus"
        if self.isDown():
            return "active"
        if self._hovered:
            return "hover"
        return "default"

    def state(self) -> str:
        value = {CheckState.Checked: "checked", CheckState.PartiallyChecked: "indeterminate",
                 CheckState.Unchecked: ""}[self.checkState()]
        i = self.interaction()
        if not value:
            return i
        return value if i == "default" else f"{value}-{i}"

    def style_now(self) -> Style:
        return resolve_style(self.variant, self.state())

    def tracks(self) -> list[_Track]:
        return [t for t in (self._label, self._border, self._left) if t is not None]

    def _restyle(self) -> None:
        s = self.style_now()
        self._label.retarget(s.label_color)
        self._border.retarget(s.box_border)
        if self._left is not None:
            self._left.retarget(s.mark_left)
        self.update()

    # -- events -----------------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self._restyle()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self._restyle()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._restyle()

    @while_alive
    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._restyle()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == event.Type.EnabledChange:
            self._restyle()

    @holds_window
    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        was_down = self.isDown()
        super().mouseReleaseEvent(event)
        if was_down and self.hitButton(event.position().toPoint()):
            # The module focuses the input after toggling on a click.
            self.setFocus(Qt.FocusReason.MouseFocusReason)

    @holds_window
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            super().keyPressEvent(event)
            return
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat() or key != Qt.Key.Key_Space:
                self.nextCheckState()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            event.accept()
            return
        if self.variant == "toggle" and key == Qt.Key.Key_Left and self.is_checked():
            self.setCheckState(CheckState.Unchecked)
            event.accept()
            return
        if self.variant == "toggle" and key == Qt.Key.Key_Right and not self.isChecked():
            self.setCheckState(CheckState.Checked)
            event.accept()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            # A browser checkbox has no arrow-key action; QAbstractButton
            # would move focus to a neighbouring button instead.
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Space:
            event.accept()  # the module prevents the native keyup click
            return
        super().keyReleaseEvent(event)

    # -- geometry -----------------------------------------------------------------
    def _label_x(self) -> float:
        return _px("toggleLabelDistance" if self.variant == "toggle" else "labelDistance")

    def _height(self) -> float:
        return _px("toggleHandleSize" if self.variant == "toggle" else "checkboxSize")

    def _text_top(self) -> float:
        return _px("toggleLabelOffset") if self.variant == "toggle" else 0.0

    def _layout_font(self) -> QFont:
        # Integer advances, as headless Chromium lays text out (see button).
        f = QFont(self.font())
        f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        return f

    def _text_height(self) -> float:
        """The height of one line of the label (0 when there is no text)."""
        if not self.text():
            return 0.0
        return float(math.ceil(QFontMetricsF(self._layout_font()).height() - 1e-6))

    def _text_centre(self) -> float:
        """The middle of the label's line, from the top of the box.

        The line is ``checkboxLineHeight`` (CSS px) tall and starts ``_text_top()`` from the top.
        A label of that height or less sits as Fomantic draws it. A taller label would be off the
        middle of a box that grows with the root em (the line stays in px), so it is centred on
        the box.
        """
        if self._text_height() <= _px("checkboxLineHeight"):
            return self._text_top() + _px("checkboxLineHeight") / 2
        return self._height() / 2

    def _pad_y(self) -> float:
        """The space above and below the box, when the label is taller than the box.

        A browser draws a text that is taller than its line over the edges of the line. A widget
        clips to its rectangle, so it is as tall as it needs to be to hold the text (issue #27).
        A label of the default size, and a widget without text, have no space: the height is the
        CSS height.
        """
        half, centre = self._text_height() / 2, self._text_centre()
        return max(0.0, half - centre, centre + half - self._height())

    def sizeHint(self) -> QSize:  # noqa: N802
        """Remembered: a layout asks for it many times. The key holds all that it depends on, so no
        setter has to forget anything (no state and no check mark changes the size)."""
        f = self.font()
        key = (type(self), self.text(), f.key(), f.kerning(), self.variant, self.margins,
               _logical_dpi(), state_key(), tuple(T.values()))
        return QSize(_hints.get(key, self._make_size_hint))     # a copy: the caller's own

    def _make_size_hint(self) -> QSize:
        # The label is laid out with full-hinting (integer) advances, as Chromium does, but it is
        # PAINTED with no hinting, whose advances can be wider (up to 3 px at a root em that is not
        # 14 px): the widget holds whichever is wider, or the last glyph is cut (issue #36). At the
        # default root em the hinted advance is the wider for most labels, and the width is then
        # Chromium's; "Toggle" is 2 px wider (see ``known`` in harness/components/checkbox.py).
        text = self.text()
        advance = max(QFontMetricsF(self._layout_font()).horizontalAdvance(text),
                      QFontMetricsF(self.font()).horizontalAdvance(text))
        t, r, b, left = self.margins
        w = self._label_x() + advance
        # Both sizes round up: a lane of 25.5 px in a widget of 25 px, or a label 0.4 px wider
        # than the widget, loses its edge.
        return QSize(math.ceil(w - 1e-6) + left + r,
                     math.ceil(self._height() + 2 * self._pad_y() - 1e-6) + t + b)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    @ComputedMargins
    def margins(self) -> tuple[int, int, int, int]:
        """The ink margin (top, right, bottom, left), in whole px: the room inside the widget's
        rectangle for what a toggle paints outside its label box. Fomantic's knob starts 0.05rem
        left of the lane and has a `0 1px 2px` shadow, and a browser shows all of it
        (`overflow: visible`) while a widget cannot paint outside its rectangle (issue #45).
        A checkbox has none. The label box starts at ``(margins[3], margins[0])`` in the
        widget: move the widget by that much to put the box where a layout wants it."""
        if self.variant != "toggle":
            return (0, 0, 0, 0)
        return _ink_margins.get((type(self), state_key(), tuple(T.values())),
                                lambda: toggle_ink_margins(self._label_x()))

    def ink_margins(self) -> tuple[int, int, int, int]:
        """``margins``, by the name that ``FormField`` asks a control for."""
        return self.margins

    def box_rect(self) -> QRectF:
        """The label's border box (Fomantic's `.ui.toggle.checkbox`) in widget coordinates:
        the widget without its ink margin."""
        t, r, b, left = self.margins
        return QRectF(left, t, self.width() - left - r, self.height() - t - b)

    def baseline(self) -> float:
        """The distance from the top of the label box (`box_rect()`) to the baseline of the
        text, for aligning the widget with text beside it. Without text: the middle of the box."""
        if not self.text():
            return self._height() / 2
        fm = QFontMetricsF(self.font())
        return self._pad_y() + self._text_centre() - fm.height() / 2 + fm.ascent()

    def hitButton(self, pos) -> bool:  # noqa: N802
        """A press toggles inside the label box, not in the ink margin (the shadow)."""
        return self.box_rect().contains(QPointF(pos))

    def knob_rest_left(self) -> float:
        return _px("toggleOffOffset")

    def _paint_knob_left(self) -> float:
        return self._left.value if self._left is not None else 0.0

    def part_rect(self, part: str) -> QRectF:
        """A part's box in widget coordinates (label, box, mark)."""
        t, r, _, x0 = self.margins
        h, y = self._height(), self._pad_y() + t
        if part == "label":
            return QRectF(x0, y, self.width() - x0 - r, h)
        if part in ("box", "input"):  # the native input sits under the box / lane
            return QRectF(x0, y, _px("toggleLaneWidth") if self.variant == "toggle"
                          else _px("checkboxSize"), h)
        if part == "mark":
            if self.variant == "toggle":
                size = _px("toggleHandleSize")
                return QRectF(x0 + self._paint_knob_left(), y, size, size)
            return QRectF(x0, y, _px("checkboxSize"), _px("checkboxSize"))
        raise KeyError(part)

    # -- what the harness reads -------------------------------------------------
    def measure(self) -> dict:
        """Declared root and part styles plus part boxes in widget coordinates."""
        s = self.style_now()
        root = {"backgroundColor": "rgba(0, 0, 0, 0)", "color": T["labelColor"],
                "boxShadow": "none", "borderTopLeftRadius": "0px",
                "paddingTop": "0px", "paddingRight": "0px", "paddingBottom": "0px",
                "paddingLeft": "0px", "fontSize": T["labelFontSize"], "fontWeight": "400",
                "opacity": "1",
                "minHeight": T["toggleHandleSize" if s.lane else "checkboxSize"]}

        def rect(part):
            r = self.part_rect(part)
            if part == "mark" and s.lane:
                r = QRectF(self.margins[3] + s.mark_left, r.y(), r.width(), r.height())
            return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}

        label = _css(s.label_color)
        parts = {
            "label": {"rect": rect("label"), "style": {
                "color": label, "backgroundColor": "rgba(0, 0, 0, 0)",
                "backgroundImage": "none", "borderTopWidth": "0px",
                "borderTopColor": label, "borderTopLeftRadius": "0px",
                "boxShadow": "none", "opacity": f"{s.label_opacity:g}"}},
            "box": {"rect": rect("box"), "style": {
                "color": label, "backgroundColor": _css(s.box_background),
                "backgroundImage": "none",
                "borderTopWidth": "0px" if s.lane else "1px",
                "borderTopColor": _css(s.box_border),
                "borderTopLeftRadius": LANE_RADIUS if s.lane else T["checkboxBorderRadius"],
                "boxShadow": "none", "opacity": "1"}},
        }
        if s.mark is not None:
            mark = _css(s.mark_color)
            if s.lane:
                style = {"color": mark, "backgroundColor": _css(colour(KNOB_BACKGROUND)),
                         "backgroundImage": f"linear-gradient({KNOB_GRADIENT[0]}, "
                                            f"{KNOB_GRADIENT[1]})",
                         "borderTopWidth": "0px", "borderTopColor": mark,
                         "borderTopLeftRadius": LANE_RADIUS,
                         "boxShadow": ", ".join(KNOB_SHADOWS), "opacity": "1"}
            else:
                opacity = T["checkboxIndeterminateCheckOpacity" if s.mark == "indeterminate"
                            else "checkboxActiveCheckOpacity"]
                style = {"color": mark, "backgroundColor": "rgba(0, 0, 0, 0)",
                         "backgroundImage": "none", "borderTopWidth": "0px",
                         "borderTopColor": mark, "borderTopLeftRadius": "0px",
                         "boxShadow": "none", "opacity": opacity}
            parts["mark"] = {"rect": rect("mark"), "style": style}
        for part in parts.values():  # every corner of every part is the same
            part["style"]["borderTopRightRadius"] = part["style"]["borderTopLeftRadius"]
        b = self.box_rect()
        return {"style": root, "parts": parts,
                "box": {"x": b.x(), "y": b.y(), "width": b.width(), "height": b.height()}}

    def frame_values(self) -> dict:
        out = {"label-color": self._label.value.name(QColor.NameFormat.HexArgb)}
        if self._left is not None:
            out["mark-left"] = self._left.value
        elif self.style_now().mark is not None:
            out["mark-left"] = 0.0
        return out

    # -- painting -------------------------------------------------------------------
    @paints
    def paintEvent(self, event) -> None:  # noqa: N802
        s = self.style_now()
        p = open_painter(self)
        if s.label_opacity >= 1.0:
            self._paint_label(p, s)
        else:
            # CSS opacity on the label applies to the label and its
            # ::before / ::after as ONE group: composite them first, then
            # fade the result (painting each at 0.5 would let the lane show
            # through the knob).
            layer = Layer(p, self.size())
            self._paint_label(layer.painter, s)
            p.setOpacity(s.label_opacity)
            layer.draw()
        p.end()

    def _paint_label(self, p: QPainter, s: Style) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        p.save()
        t, _, _, left = self.margins
        p.translate(float(left), t + self._pad_y())     # the ink margin; the space of a taller label
        if s.lane:
            self._paint_toggle(p, s)
        else:
            self._paint_box(p, s)
        p.setFont(self.font())
        p.setPen(self._label.value)
        line = max(_px("checkboxLineHeight"), self._text_height())
        draw_aligned(p, QRectF(self._label_x(), self._text_centre() - line / 2, self.width(), line),
                     Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
        p.restore()

    def _paint_box(self, p: QPainter, s: Style) -> None:
        _draw_box(p, 0.0, 0.0, s, self._border.value)

    def _paint_toggle(self, p: QPainter, s: Style) -> None:
        _draw_toggle(p, 0.0, 0.0, s, self._paint_knob_left())


def _draw_box(p: QPainter, x: float, y: float, s: Style, border: QColor) -> None:
    """The box of a checkbox at (x, y) with its check or dash: what ``label::before`` and
    ``label::after`` paint, at full opacity (the caller fades the group)."""
    size, radius = _px("checkboxSize"), _px("checkboxBorderRadius")
    outer = QPainterPath()
    outer.addRoundedRect(QRectF(x, y, size, size), radius, radius)
    inner = QPainterPath()
    inner.addRoundedRect(QRectF(x + 1, y + 1, size - 2, size - 2), radius - 1, radius - 1)
    p.fillPath(outer, s.box_background)  # background-clip: border-box
    p.fillPath(outer.subtracted(inner), border)
    if s.mark is None:
        return
    glyph, size_token = GLYPHS[s.mark]
    font_px = round(_px(size_token) if size_token else INDETERMINATE_GLYPH_PX)
    family = families_of(CHECK_FONT)
    if family:
        f = QFont(family[0])
        f.setPixelSize(font_px)
        f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
        fm = QFontMetricsF(f)
        ascent, descent, advance = fm.ascent(), fm.descent(), fm.horizontalAdvance(glyph)
    else:
        k = font_px / _EM
        ascent, descent, advance = _ASCENT * k, _DESCENT * k, OUTLINES[s.mark][0] * k
    # Where Chromium puts a centred glyph in a 17 px line box: integer
    # ascent/descent, the half-leading floored, the x offset rounded
    # half up (fitted against the reference pixels: 14 px check at
    # (2, 14), 12 px dash at (4, 13)).
    ascent, descent = round(ascent), round(descent)
    baseline = y + math.floor((_px("checkboxLineHeight") - ascent - descent) / 2) + ascent
    x += math.floor((size - advance) / 2 + 0.5)
    p.save()
    p.setOpacity(p.opacity() * float(T["checkboxActiveCheckOpacity"]
                                     if s.mark == "checked"
                                     else T["checkboxIndeterminateCheckOpacity"]))
    if family:
        p.setFont(f)
        p.setPen(s.mark_color)
        p.drawText(QPointF(x, baseline), glyph)
    else:
        p.translate(x, baseline)
        p.fillPath(_outline(s.mark, font_px), s.mark_color)
    p.restore()


def _draw_toggle(p: QPainter, x: float, y: float, s: Style, knob_left: float) -> None:
    """The lane and the knob of a toggle whose border box starts at (x, y), the knob ``knob_left``
    px from the lane's left edge: what ``label::before`` and ``label::after`` paint, at full
    opacity (the caller fades the group)."""
    w, h = _px("toggleLaneWidth"), _px("toggleHandleSize")
    lane = QPainterPath()
    lane.addRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
    p.fillPath(lane, s.box_background)
    size = _px("toggleHandleSize")
    knob_r = QRectF(x + knob_left, y, size, size)
    knob = QPainterPath()
    knob.addEllipse(knob_r)
    # Outer shadow (0 1px 2px 0): outside the border box only.
    p.save()
    outside = QPainterPath()
    outside.addRect(knob_r.adjusted(-10, -10, 10, 10))
    p.setClipPath(outside.subtracted(knob), Qt.ClipOperation.IntersectClip)
    shadow = _outer_shadow(size, colour(KNOB_SHADOWS[0].split(" 0px")[0]))
    p.drawImage(QPointF(knob_r.x() - _SHADOW_PAD, knob_r.y() + 1 - _SHADOW_PAD), shadow)
    p.restore()
    p.fillPath(knob, colour(KNOB_BACKGROUND))
    g = QLinearGradient(knob_r.topLeft(), knob_r.bottomLeft())
    g.setColorAt(0.0, colour(KNOB_GRADIENT[0]))
    g.setColorAt(1.0, colour(KNOB_GRADIENT[1]))
    p.fillPath(knob, g)
    ring = QPainterPath()
    ring.addEllipse(knob_r.adjusted(1, 1, -1, -1))
    p.fillPath(knob.subtracted(ring), colour(KNOB_SHADOWS[1].split(" 0px")[0]))


INTERACTIONS = ("default", "hover", "focus", "active", "disabled")


def toggle_size() -> QSizeF:
    """The size of a toggle's lane (``toggleLaneWidth`` x ``toggleHandleSize``), in px."""
    return QSizeF(_px("toggleLaneWidth"), _px("toggleHandleSize"))


def paint_toggle(p: QPainter, rect: QRectF, checked: bool, state: str = "default") -> None:
    """Paint a toggle's lane and knob (no text) with ``p``, for an item delegate.

    It paints what ``Checkbox(variant="toggle")`` paints for its lane and knob (the widget draws
    through the same code), at rest: no slide is animated. ``state`` is the interaction, one of
    ``INTERACTIONS`` (``"default"``, ``"hover"``, ``"focus"``, ``"active"`` for pressed,
    ``"disabled"``); anything else raises ``ValueError``. A lane is always ``toggle_size()``,
    whatever ``rect``: it is centred in ``rect`` (on whole pixels), so a ``rect`` of that size
    paints exactly in it. A disabled toggle is faded as one group (a knob does not show the
    lane through it). ``p``'s state, hints and clip are left as found.
    """
    s = _style_at_rest("toggle", "checked" if checked else "", state)
    _paint_at_rest(p, rect, toggle_size(), _SHADOW_PAD + 1, s,
                   lambda q, x, y: _draw_toggle(q, x, y, s, s.mark_left))


def checkbox_size() -> QSizeF:
    """The size of a checkbox's box without a label (``checkboxSize``, both ways), in px."""
    return QSizeF(_px("checkboxSize"), _px("checkboxSize"))


def paint_checkbox(p: QPainter, rect: QRectF, value: Qt.CheckState | bool, state: str = "default") -> None:
    """Paint the box of a checkbox with its check or dash (no text) with ``p``, for an item delegate.

    It paints what ``Checkbox`` paints for its box (the widget draws through the same code), at rest.
    ``value`` is a ``Qt.CheckState`` (``PartiallyChecked`` is the dash) or a bool. ``state``, ``rect`` and
    what happens to ``p`` are as for ``paint_toggle``; the size is always ``checkbox_size()``.
    """
    mark = {CheckState.Checked: "checked", CheckState.PartiallyChecked: "indeterminate",
            CheckState.Unchecked: "", True: "checked", False: ""}[value]
    s = _style_at_rest("checkbox", mark, state)
    _paint_at_rest(p, rect, checkbox_size(), 1, s, lambda q, x, y: _draw_box(q, x, y, s, s.box_border))


def _style_at_rest(variant: str, value: str, state: str) -> Style:
    if state not in INTERACTIONS:
        raise ValueError(f"unknown {variant} state {state!r}; one of {INTERACTIONS}")
    if value:
        state = value if state == "default" else f"{value}-{state}"
    return resolve_style(variant, state)


def _paint_at_rest(p: QPainter, rect: QRectF, size: QSizeF, pad: int, s: Style, draw) -> None:
    """``draw(painter, x, y)`` centred in ``rect`` on whole pixels, with the opacity of ``s``. ``pad`` is the
    room for ink outside of ``size``."""
    x = math.floor(rect.x() + (rect.width() - size.width()) / 2 + 0.5)
    y = math.floor(rect.y() + (rect.height() - size.height()) / 2 + 0.5)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    if s.label_opacity >= 1.0:
        draw(p, x, y)
    else:
        # Opacity applies to all of it as ONE group (see Checkbox.paintEvent).
        p.translate(x - pad, y - pad)
        layer = Layer(p, QSize(math.ceil(size.width()) + 2 * pad, math.ceil(size.height()) + 2 * pad))
        layer.painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        layer.painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        draw(layer.painter, pad, pad)
        p.setOpacity(p.opacity() * s.label_opacity)
        layer.draw()
    p.restore()


_SHADOW_PAD = 4
_SHADOW_CACHE: dict[tuple, QImage] = {}


def _outer_shadow(size: float, c: QColor) -> QImage:
    """A circle of diameter ``size`` blurred with sigma 1 (CSS blur 2px), in ``c``."""
    key = (size, c.rgba())
    if key in _SHADOW_CACHE:
        return _SHADOW_CACHE[key]
    import numpy as np
    pad = _SHADOW_PAD
    n = int(math.ceil(size)) + 2 * pad
    mask = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    mask.fill(QColor(0, 0, 0, 0))
    mp = open_painter(mask)
    mp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addEllipse(QRectF(pad, pad, size, size))
    mp.fillPath(path, QColor(0, 0, 0, 255))
    mp.end()
    a = np.frombuffer(bytes(mask.constBits()), dtype=np.uint8).reshape(
        n, mask.bytesPerLine() // 4, 4)[:, :n, 3].astype(np.float64) / 255.0
    sigma = 1.0
    k = 3
    xs = np.arange(-k, k + 1)
    gk = np.exp(-(xs ** 2) / (2 * sigma ** 2))
    gk /= gk.sum()
    a = np.pad(a, k, mode="constant")
    a = np.apply_along_axis(lambda v: np.convolve(v, gk, mode="valid"), 1, a)
    a = np.apply_along_axis(lambda v: np.convolve(v, gk, mode="valid"), 0, a)
    a = a * c.alphaF()
    out = np.empty((n, n, 4), dtype=np.uint8)
    out[..., 0] = np.round(c.blue() * a)
    out[..., 1] = np.round(c.green() * a)
    out[..., 2] = np.round(c.red() * a)
    out[..., 3] = np.round(255 * a)
    img = QImage(out.tobytes(), n, n, 4 * n, QImage.Format.Format_ARGB32_Premultiplied).copy()
    _SHADOW_CACHE[key] = img
    return img


_REACH_CACHE: dict[float, tuple[float, float, float, float]] = {}


def _shadow_reach(size: float) -> tuple[float, float, float, float]:
    """How far the knob's shadow image has ink (alpha 1/255 or more) beyond the knob's circle:
    (left, top, right, bottom) in px, before the shadow's 1 px offset down."""
    if size not in _REACH_CACHE:
        img = _outer_shadow(size, colour(KNOB_SHADOWS[0].split(" 0px")[0]))
        pad, n = _SHADOW_PAD, img.width()
        cols = [x for x in range(n) if any(img.pixelColor(x, y).alpha() >= 1 for y in range(n))]
        rows = [y for y in range(n) if any(img.pixelColor(x, y).alpha() >= 1 for x in range(n))]
        end = pad + size
        _REACH_CACHE[size] = (pad - min(cols), pad - min(rows), max(cols) + 1 - end,
                              max(rows) + 1 - end)
    return _REACH_CACHE[size]


def toggle_ink_margins(label_x: float | None = None) -> tuple[int, int, int, int]:
    """The room (top, right, bottom, left), in whole px, that a toggle's knob and its shadow need
    outside the label box, at the current root em: the knob is ``toggleOffOffset`` from the lane
    at rest (left of it) and ``toggleOnOffset`` when checked, and its shadow is `0 1px 2px`. The
    right side is what reaches past ``label_x`` (the label's start)."""
    size, lane = _px("toggleHandleSize"), _px("toggleLaneWidth")
    reach_l, reach_t, reach_r, reach_b = _shadow_reach(size)
    knob_min = min(_px("toggleOffOffset"), _px("toggleOnOffset"))
    knob_max = max(_px("toggleOffOffset"), _px("toggleOnOffset"))
    edge = lane if label_x is None else max(lane, label_x)
    left = math.ceil(max(0.0, reach_l - knob_min) - 1e-6)
    top = math.ceil(max(0.0, reach_t - 1.0) - 1e-6)
    bottom = math.ceil(max(0.0, 1.0 + reach_b) - 1e-6)
    right = math.ceil(max(0.0, knob_max + size + reach_r - edge) - 1e-6)
    return (top, right, bottom, left)


def declared_transitions(widget: Checkbox) -> list[dict]:
    """The timing the widget declares, read back from live animations where
    one exists (so a mutated table reaches both the declaration and the
    motion). A checkbox's mark (label::after) is only rendered while checked
    or indeterminate, so its transitions are declared only then."""
    live = {(t.spec["part"], t.spec["property"]): t for t in widget.tracks()}
    live[("box", "border")] = widget._border
    rendered = widget.style_now().mark is not None
    out = []
    for spec in TRANSITIONS[widget.variant]:
        if spec["part"] == "mark" and not rendered:
            continue
        track = live.get((spec["part"], spec["property"]))
        if track is not None:
            curve = track.anim.easingCurve()
            duration = float(track.anim.duration())
        else:
            curve = easing_curve(T.get(spec["easing"], spec["easing"]))
            duration = float(round(ms(T.get(spec["duration"], spec["duration"]))))
        pts = curve.toCubicSpline()
        bez = (pts[0].x(), pts[0].y(), pts[1].x(), pts[1].y()) if len(pts) >= 2 else None
        out.append({"part": spec["part"], "property": spec["property"],
                    "duration_ms": duration, "delay_ms": spec["delay_ms"],
                    "easing_type": curve.type().name, "bezier": bez})
    return out


__all__ = ["CheckState", "Checkbox", "INTERACTIONS", "TOKENS", "TRANSITIONS",
           "checkbox_size", "declared_transitions", "paint_checkbox", "paint_toggle", "resolve_style",
           "toggle_ink_margins", "toggle_size"]

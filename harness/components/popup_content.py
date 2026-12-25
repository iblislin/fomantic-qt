# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for a `.ui.popup` holding HTML: the popup as a container (GitHub issue 8).

Fomantic's popup module shows any element, so its content may be any markup; the Qt
``Popup`` holds any QWidget (``Popup(widget=...)``). Every specimen is a scene as in the
``popup`` component (a target block, an empty corner, the popup initialised on the target
with ``$(target).popup({popup, position, ...})``), and the popup's content is a
`.ui.bulleted.list` of three items, the second long enough to wrap:
``<div class="content"><div class="ui bulleted list">...</div></div>``, under a `.header`
in one scene. On the Qt side the content is ``fomantic_qt.list.List(width=None)``.

What this adds to ``popup``: the shrink-to-fit width of a block of content (its
max-content, at most the popup's max width: 250 px, `wide` 350 px, `very wide` 550 px)
and the content's height at that width (the list's items wrap), compared through the
popup's box, the list's box and every item's box; the scale transition of a popup whose
content is a widget (painted into the scaled layer); and in tier 4 the module's
``hoverable`` setting and the ``on: 'click'`` trigger with its click-away.

The viewport is 800 px wide: popup.css caps the `wide` popups at 250 px on a viewport of
767.98 px or less.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QRectF, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from fomantic_qt import popup as _popup
from fomantic_qt._textflow import lu_floor
from fomantic_qt.list import List
from fomantic_qt.popup import Popup
from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TransitionSample)
from harness.components.popup import (ARROW_MEASURED, AWAY, FONT_WARMUP, POPUP_DECLARED,
                                      TARGET_BG, TOKEN_SPECS, _Block, _rect, _setting,
                                      _token)

SCENE_W, CELL = 600, 250
VIEWPORT_W = 800
PAD = 16
TARGET = (10, 10, 80, 31)       # the popup opens below it, to the right (`bottom left`)
HEADER = "Recording mode"
ITEMS = ("Short item",
         "A longer item whose text is long enough to wrap onto a second line even inside "
         "the very wide popup, which is 550 px",
         "Last item")
SHORT_ITEMS = ("Continuous", "Push to talk", "Voice activity")


@dataclass(frozen=True)
class Scene:
    id: str
    classes: str                 # popup.css class list
    width: str = "default"       # the Qt Popup's ``width``
    header: str = ""
    items: tuple[str, ...] = ITEMS
    settings: str = ""           # extra popup module settings (JS object members)
    hoverable: bool = False
    on: str = "hover"
    edges: bool = True           # probe the box's edge and shadow (a half-pixel height: no)


SCENES = (
    Scene("pc-list", "ui bottom left popup"),
    Scene("pc-short", "ui bottom left popup", items=SHORT_ITEMS),
    Scene("pc-wide", "ui wide bottom left popup", width="wide"),
    Scene("pc-very-wide", "ui very wide bottom left popup", width="very wide"),
    # 159.5 px tall: the half pixel Chromium rounds one way composited and the other way
    # not (see popup.pop-header), so only the interior and the arrow are probed.
    Scene("pc-header", "ui bottom left popup", header=HEADER, edges=False),
    Scene("pc-hoverable", "ui bottom left popup", settings="hoverable: true",
          hoverable=True),
    Scene("pc-click", "ui bottom left popup", settings="on: 'click'", on="click"),
)
_EXTRACTED = {s.classes: s for s in SCENES}


def _inner_html(s: Scene) -> str:
    head = f'<div class="header">{s.header}</div>' if s.header else ""
    items = "".join(f'<div class="item">{t}</div>' for t in s.items)
    return f'{head}<div class="content"><div class="ui bulleted list">{items}</div></div>'


MARKUP = "\n".join(f'<div class="{s.classes}">{_inner_html(s)}</div>'
                   for s in _EXTRACTED.values())

LIST_DECLARED = ("marginLeft",)
ITEM_DECLARED = ("paddingTop", "paddingBottom", "lineHeight")


# -- mutations: each edits the live library before any widget is built -----

def _max_width_ignored() -> str:
    """Content mode ignores the max width: a block of wrapping text makes the popup as wide
    as its longest line."""
    from fomantic_qt import popup
    popup.max_width = lambda width="default", viewport_w=None: float("inf")
    return "popup.max_width: always none (every popup is `flowing`)"


def _height_at_max_content() -> str:
    """The content's height is asked at its max-content width, not at the width the popup
    gives it: a wrapped list is measured as one line per item."""
    from fomantic_qt import popup
    original = popup.content_height

    def content_height(widget, width):
        return original(widget, popup.content_widths(widget)[1])
    popup.content_height = content_height
    return "popup.content_height: measured at the widget's max-content width"


def _wide_unknown() -> str:
    """`wide` is not ported: the variation falls back to the default 250 px."""
    from fomantic_qt import popup
    original = popup.max_width
    popup.max_width = lambda width="default", viewport_w=None: original("default", viewport_w)
    return "popup.max_width: every variation is the default 250 px"


def _hoverable_ignored() -> str:
    """The `hoverable` setting does nothing: the pointer over the popup does not keep it."""
    from PySide6.QtWidgets import QWidget as _W

    from fomantic_qt import popup
    popup.Popup.enterEvent = _W.enterEvent
    popup.Popup.mouseMoveEvent = _W.mouseMoveEvent
    return "Popup.enterEvent: the popup's own mouseenter is not bound"


def _no_clickaway() -> str:
    """An interactive popup ignores clicks outside it."""
    from fomantic_qt import popup
    popup.Popup._watch_clicks = lambda self, on: None
    return "Popup._watch_clicks: no click-away"


MUTATIONS = (
    Mutation("token-very-wide", 1, _token("veryWideWidth", "551px"),
             "off-by-one `very wide` max width in the token table"),
    Mutation("max-width-ignored", 2, _max_width_ignored,
             "the 250 / 350 / 550 px cap is gone: the wrapping list stretches the popup"),
    Mutation("height-at-max-content", 2, _height_at_max_content,
             "the content's height is asked at the wrong width: the wrapped item is short"),
    Mutation("wide-unknown", 2, _wide_unknown,
             "`wide` and `very wide` popups are 250 px"),
    Mutation("duration", 3, _setting("duration", 300),
             "the scale transition of a widget popup takes 300 ms instead of 200 ms"),
    Mutation("hoverable-ignored", 4, _hoverable_ignored,
             "the pointer over a hoverable popup does not keep it open"),
    Mutation("no-clickaway", 4, _no_clickaway,
             "a click outside an interactive popup leaves it open"),
)


class PopupContentComponent(Component):
    def _scene_html(self, s: Scene) -> str:
        x, y, w, h = TARGET
        ax, ay, aw, ah = AWAY
        return (
            f'<div id="{s.id}-target" data-role="target" style="position:absolute;'
            f'left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:{TARGET_BG}"></div>'
            f'<div data-role="away" style="position:absolute;left:{ax + 300}px;top:{ay}px;'
            f'width:{aw}px;height:{ah}px;color:transparent">{FONT_WARMUP}</div>'
            f'<div id="{s.id}-popup" class="{s.classes}">{_inner_html(s)}</div>')

    def specimens(self) -> list[Specimen]:
        found = self.extract()
        out = []
        for s in SCENES:
            assert s.classes in found, s.classes   # the class set is in MARKUP (the policy)
            out.append(Specimen(
                id=s.id, variant=s.id.removeprefix("pc-"), tag="div", classes="",
                inner_html=self._scene_html(s), text="", states=("visible",),
                attrs={"style": f"position:relative;width:{SCENE_W}px;height:{CELL - 20}px"}))
        return out

    def browser_state(self, state):
        if state != "visible":
            return BrowserState()
        target = "$(el).find('[data-role=target]')"
        popup = "$(el).find('.ui.popup')"
        return BrowserState(enter_js=f"{target}.popup('show');",
                            leave_js=f"{target}.popup('hide'); {popup}.transition('complete');")

    # -- probes -----------------------------------------------------------------
    def _geometry(self, specimen_id: str):
        """(Scene, position in use, popup border box) in scene coordinates, from the
        library's own placement and content layout."""
        popup = _popup
        index = [s.id for s in SCENES].index(specimen_id)
        s = SCENES[index]
        window = QRectF(-PAD, -(PAD + index * CELL), self.viewport[0], self.viewport[1])
        content = List(list(s.items), "bulleted", width=None)

        def measure(position):
            style = popup.resolve(position)
            style.max_width = popup.max_width(s.width, self.viewport[0])
            lay = popup.widget_layout(style, content, s.header)
            return style, lay.width, lay.height
        x, y, w, h = TARGET
        position, box = popup.find_box(QRectF(x, y, w, h), window, "bottom left", measure)
        content.deleteLater()
        l, t = popup.snap(box.left()), popup.snap(box.top())
        box = QRectF(l, t, popup.snap(box.right()) - l, popup.snap(box.bottom()) - t)
        return s, position, box

    def probe_points_for(self, specimen_id, img, style):
        """The padding strip by the arrow, a border pixel and the outer shadow below the box,
        the arrow's body, and the padding strip at the box's right end; never the text."""
        popup = _popup
        s, position, box = self._geometry(specimen_id)
        st = popup.resolve(position)
        bw = st.box.border_width[0]
        left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
        acx = popup.arrow_centre(st, box, position)
        pts = {"padding": (box.center().x(), top + bw + 5),
               "padding-right": (right - bw - 6, box.center().y()),
               "arrow-body": (acx.x(), top - 3),
               "edge": (box.center().x(), top),
               "shadow": (left + 40, bottom + 3)}
        if not s.edges:
            pts.pop("edge"), pts.pop("shadow")
        return {k: (popup.snap(x), popup.snap(y)) for k, (x, y) in pts.items()}

    def frame_probe_points_for(self, specimen_id, img, style):
        """Tier 3 frames: the static probes but the arrow's body. A `bottom left` popup scales
        about its top-left corner, so mid-way the arrow, 20 px from that corner, has moved a
        fraction of a pixel and the probe 3 px into its tip lands on the tip's anti-aliased
        diagonal (measured: dE2000 1.07 at 25 %, from a re-rasterised layer in the browser
        and a resampled one in Qt). The static capture still probes the arrow."""
        pts = self.probe_points_for(specimen_id, img, style)
        pts.pop("arrow-body")
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("popup probes depend on the specimen: probe_points_for")

    def qt_tokens(self):
        from fomantic_qt.popup import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        return _Scene(next(s for s in SCENES if s.id == specimen.id), parent)

    def qt_set_state(self, widget, state):
        if state == "visible":
            widget.popup.show_popup()

    def qt_state(self, widget):
        return widget.popup.state()

    def qt_measure(self, widget):
        from fomantic_qt._box import Box, plain_part
        from fomantic_qt._css import css_colour, fmt_px
        popup = _popup
        pop = widget.popup
        text = css_colour(popup.resolve().box.color)
        root = Box(background=QColor(0, 0, 0, 0), color=popup.resolve().box.color,
                   font_px=14.0).css()
        parts = {"target": {"rect": _rect(widget.target.geometry()),
                            "style": plain_part({"color": text,
                                                 "backgroundColor": css_colour(QColor(TARGET_BG))})}}
        if pop.phase() != "hidden":
            st = pop.style_now()
            g = pop.geometry()
            o = popup.PAINT_OUTSET
            rect = {"x": g.x() + o, "y": g.y() + o, "width": g.width() - 2 * o,
                    "height": g.height() - 2 * o}
            box_rect = QRectF(0, 0, rect["width"], rect["height"])
            style = {**st.box.part_css(), "lineHeight": fmt_px(st.line_height),
                     **pop.frame_values()}
            parts["popup"] = {"rect": rect, "style": style}
            arrow = popup.arrow_metrics(st, box_rect, pop.position())
            a = st.arrow
            parts["arrow"] = {"style": plain_part({
                "color": css_colour(st.box.color), "backgroundColor": css_colour(a.background),
                "boxShadow": a.shadow.css() if a.shadow else "none", **arrow})}
            lay = pop.layout()
            if lay.header_lines:
                parts["header"] = {"rect": {
                    "x": rect["x"] + lay.content.x(),
                    "y": rect["y"] + st.box.border_width[0] + lu_floor(st.box.padding[0]),
                    "width": lay.content.width(),
                    "height": len(lay.header_lines) * lu_floor(st.header_line_height)},
                    "style": plain_part({"color": text})}
            items = widget.content
            cx = g.x() + items.x()      # the widget's own position: whole pixels
            cy = g.y() + items.y()
            ml = items.margins[3]
            ll = items.layout_now()
            parts["list"] = {"rect": {"x": cx + ml, "y": cy, "width": ll.width,
                                      "height": ll.height},
                             "style": plain_part({"color": text, "marginLeft": fmt_px(ml)})}
            for k, it in enumerate(ll.items, 1):
                s = items.item_style(k - 1)
                r = it.rect
                parts[f"item{k}"] = {"rect": {"x": cx + ml + r.x(), "y": cy + r.y(),
                                              "width": r.width(), "height": r.height()},
                                     "style": plain_part({
                                         "color": css_colour(s.color),
                                         "paddingTop": fmt_px(s.padding[0]),
                                         "paddingBottom": fmt_px(s.padding[2]),
                                         "lineHeight": fmt_px(s.line_height_css)})}
        return {"style": root, "parts": parts}

    def qt_animations(self, widget):
        return widget.popup.animations()

    def qt_declared_transitions(self, widget):
        from fomantic_qt.popup import declared_transitions
        return declared_transitions(widget.popup)

    def qt_frame_parts(self, widget):
        return {"popup": widget.popup.frame_values()}

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        if part == "popup":
            pop = widget.popup
            return pop, pop.box_rect().center().toPoint()
        target = {"target": widget.target, "away": widget.away}.get(part)
        if target is None:
            return super().qt_part_at(widget, part)
        return target, QPoint(target.width() // 2, target.height() // 2)

    def qt_phase(self, widget):
        return widget.popup.phase()

    def qt_position(self, widget):
        return widget.popup.position()


class _Scene(QWidget):
    """The Qt scene: a target block, an empty corner and the popup holding a List."""

    activated = Signal()  # nothing in a popup scene is activatable; the harness connects it

    def __init__(self, scene: Scene, parent):
        super().__init__(parent)
        self.setFixedSize(SCENE_W, CELL - 20)
        x, y, w, h = TARGET
        self.target = _Block(self)
        self.target.setGeometry(QRect(x, y, w, h))
        ax, ay, aw, ah = AWAY
        self.away = QWidget(self)
        self.away.setGeometry(QRect(ax + 300, ay, aw, ah))
        self.content = List(list(scene.items), "bulleted", width=None)
        self.popup = Popup(self.target, header=scene.header, position="bottom left",
                           parent=self, widget=self.content, width=scene.width,
                           hoverable=scene.hoverable, on=scene.on)


def _init_js() -> str:
    out = ["$.fn.transition.settings.useFailSafe = false;"]
    for s in SCENES:
        extra = f", {s.settings}" if s.settings else ""
        out.append(f"$('#{s.id}-target').popup({{popup: '#{s.id}-popup', "
                   f"position: 'bottom left'{extra}}});")
    return "\n".join(out)


COMPONENT = PopupContentComponent(
    name="popup-content",
    fomantic_type="module",
    fomantic_name="popup",
    markup=MARKUP,
    wanted={s.classes: s.classes for s in _EXTRACTED.values()},
    css=("reset", "site", "popup", "transition", "list"),
    scripts=("transition", "popup"),
    init_js=_init_js(),
    viewport=(VIEWPORT_W, 2 * PAD + CELL * len(SCENES)),
    cell_px=CELL,
    page_pad_px=PAD,
    token_specs=TOKEN_SPECS,
    parts=(Part("popup", ".ui.popup", declared=POPUP_DECLARED),
           Part("arrow", ".ui.popup", pseudo="::before",
                declared=("marginLeft", "marginTop"), measured=ARROW_MEASURED),
           Part("target", "[data-role='target']"),
           Part("header", ".ui.popup > .header"),
           Part("list", ".ui.popup .ui.list", declared=LIST_DECLARED),
           *(Part(f"item{k}", f".ui.popup .ui.list > .item:nth-child({k})",
                  declared=ITEM_DECLARED) for k in (1, 2, 3))),
    scenario_parts={"target": "[data-role='target']", "away": "[data-role='away']",
                    "popup": ".ui.popup"},
    transitions=(TransitionSample("pc-list", "visible"),),
    timing_specimen="pc-list",
    timing_parts=("popup",),
    observables=(
        Observable("phase", qt="qt_phase", js="""(() => {
          const p = el.querySelector('.ui.popup');
          if (getComputedStyle(p).display === 'none') return 'hidden';
          if (p.classList.contains('in')) return 'in';
          if (p.classList.contains('out')) return 'out';
          return 'shown'; })()"""),
        Observable("position", qt="qt_position", js="""(() => {
          const c = el.querySelector('.ui.popup').classList;
          return ['top left', 'top center', 'top right', 'bottom left', 'bottom center',
                  'bottom right', 'left center', 'right center']
            .find(s => s.split(' ').every(w => c.contains(w))) || null; })()"""),
    ),
    mutations=MUTATIONS,
)

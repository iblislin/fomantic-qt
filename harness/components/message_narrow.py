# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in: a `.ui.message` wrapped by a narrow container (issue #18).

The messages of ``harness.components.message`` with long text, each in a container of three
narrow widths: 288, 328 and 388 px (the browser's viewport of 320, 360 and 420 px, less the
page's padding, is the container). In the
browser a `ui message` is a block and wraps its header, paragraph and list items to the width
it is given; a `ui compact message` is an inline-block that shrinks to its max-content width
and wraps once the container is narrower than that. On the Qt side the widget is
``Message(width=None)``: it takes the width its parent gives it (``resize``) and its height is
its ``heightForWidth`` there, so the comparison is the message's box, header, paragraph, list
items, icon and close rects, their declared text properties and the pixel probes at each width,
for Latin and for CJK text.

The widths are chosen so that no word is wider than its block: a block does not narrow below
the min-content width in a browser either (it overflows), but a layout does not give a Qt
widget less than its ``minimumSizeHint()``, which is unit-tested (tests/test_message_wrap.py).
Every row is named after its specimen (``message-narrow-icon-w260``).
"""

from __future__ import annotations

import functools

from harness.component import Mutation, Specimen, at_widths
from harness.components import message as base
from harness.components.message import PAGE_PAD, MessageComponent, Variant

# The container is this less the page's padding on both sides. (Chromium's viewport is never
# narrower than 320 px: a 300 px one measured 320.)
WIDTHS = (320, 360, 420)
SLACK_PX = 2 * 14 + 40        # the message's 1em margins, and room under a specimen

HEADER = "Changes could not be saved to the server"
TEXT = ("The connection was lost while the changes were being saved, so they are kept on this "
        "computer until it is back.")
ITEMS = ("Check that the network cable is plugged in", "Then try saving the changes again later")
SHORT = "A compact message."
CJK_HEADER ="變更無法儲存到伺服器"
CJK_TEXT = "儲存變更時連線中斷了，所以變更會先保存在這台電腦上，等連線恢復之後再試一次。"


def _hp(header: str, text: str) -> str:
    return f'<div class="header">{header}</div><p>{text}</p>'


_LIST = ('<div class="header">%s</div><ul class="list"><li>%s</li><li>%s</li></ul>'
         % (HEADER, *ITEMS))
VARIANTS: tuple[Variant, ...] = (
    Variant("default", "ui message", _hp(HEADER, TEXT), {"header": HEADER, "text": TEXT}),
    Variant("warning", "ui warning message", _hp(HEADER, TEXT),
            {"header": HEADER, "text": TEXT, "kind": "warning"}),
    Variant("list", "ui message", _LIST, {"header": HEADER, "items": ITEMS}),
    Variant("icon", "ui icon message",
            f'<i class="inbox icon"></i><div class="content">{_hp(HEADER, TEXT)}</div>',
            {"header": HEADER, "text": TEXT, "icon": "inbox"}),
    Variant("close", "ui message", f'<i class="close icon"></i>{_hp(HEADER, TEXT)}',
            {"header": HEADER, "text": TEXT, "closable": True}),
    Variant("compact", "ui compact message", f"<p>{TEXT}</p>", {"text": TEXT, "compact": True}),
    # an inline-block that fits its container: it keeps its max-content width
    Variant("compact-short", "ui compact message", f"<p>{SHORT}</p>",
            {"text": SHORT, "compact": True}),
    Variant("cjk", "ui message", _hp(CJK_HEADER, CJK_TEXT),
            {"header": CJK_HEADER, "text": CJK_TEXT}),
)
BY_ID = {v.id: v for v in VARIANTS}
MARKUP = "\n".join(f'<div class="{v.classes}">{v.inner}</div>' for v in VARIANTS)
# the class sets the extractor can tell apart (the plain, list, close and CJK ones share one,
# and so do the two compact ones)
WANTED = {v.id: v.classes for v in VARIANTS
          if v.id not in ("list", "close", "cjk", "compact-short")}


def _avail(width: int) -> float:
    return float(width - 2 * PAGE_PAD)


@functools.lru_cache(maxsize=None)
def _cell(spec: Specimen, width: int) -> int:
    """A cell tall enough for the specimen at EVERY width (see ``at_widths``)."""
    from harness import qt_driver
    qt_driver.app()   # measuring text needs the application, and the plan is made before it
    from fomantic_qt import message
    kwargs = {**BY_ID[spec.variant].qt, "compact": False}
    kwargs.pop("kind", None)
    return int(max(message.layout(width=_avail(w), **kwargs).height for w in WIDTHS)) + SLACK_PX


def _one_line_height() -> str:
    """A layout bug: the height a message has at a width is its one-line height, so a wrapped
    message is given a box too short for its text."""
    from fomantic_qt import message
    message.Message.heightForWidth = lambda self, width: self.sizeHint().height()
    return "Message.heightForWidth: the one-line height at every width"


def _floor_is_max_content() -> str:
    """The defect of issue #18: the layout cannot make the message narrower than its one line."""
    from fomantic_qt import message
    message.Message.min_layout_width = lambda self: self.natural_width()
    return "Message.min_layout_width: the max-content width"


MUTATIONS = (
    Mutation("token-border", 1, base._token("positiveBorderColor", "#a3c294"),
             "off-by-one border colour in the token table"),
    Mutation("padding", 2, base._token("horizontalPadding", "22px"),
             "the declared padding: the wrapped text's width and its lines"),
    Mutation("one-line-height", 2, _one_line_height,
             "a wrapped message is given the height of one line"),
    Mutation("min-is-max", 2, _floor_is_max_content,
             "the box never gets narrower than the text on one line"),
)


class MessageNarrowComponent(MessageComponent):
    def specimens(self) -> list[Specimen]:
        self.extract()   # validates every class of MARKUP against message.css
        specs = [Specimen(id=f"message-narrow-{v.id}", variant=v.id, tag="div", classes=v.classes,
                          inner_html=v.inner, text=" ".join((HEADER, TEXT)), states=v.states)
                 for v in VARIANTS]
        return at_widths(specs, WIDTHS, _cell)

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.message import Message
        v = BY_ID[specimen.variant]
        avail = int(_avail(specimen.viewport_w))
        w = Message(width=None, parent=parent, **v.qt)
        w.resize(avail, w.heightForWidth(avail))    # what a layout of that width does
        return w


COMPONENT = MessageNarrowComponent(
    name="message-narrow",
    fomantic_type="collection",
    fomantic_name="message",
    markup=MARKUP,
    wanted=WANTED,
    css=base.COMPONENT.css,
    viewport=(max(WIDTHS), 900),
    cell_px=base.CELL,
    page_pad_px=PAGE_PAD,
    token_specs=base.TOKEN_SPECS,
    parts=base.COMPONENT.parts,
    declared_extra=base.COMPONENT.declared_extra,
    mutations=MUTATIONS,
    lazy_page=True,
)

# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Harness plug-in for `.ui.comments`: comments with an avatar, author, metadata, text and
actions; replies nested two deep; a comment without an avatar and with two metadata spans;
`threaded`, `collapsed` and `minimal` comments; the sizes mini to massive; and the author and an
action link under the pointer.

Own markup (the markup policy in harness.component): every specimen is described once, as a tree
of comment dicts, and both its HTML and the Qt side's ``CommentSpec`` tree are made from that, so
the two cannot drift. The avatar is a generated 35 x 35 PNG (a data URI), 2.5em at 14 px, so it is
shown at its natural size at the default size and both sides copy its pixels (0.25rem corner
rounding aside); at the other sizes it is scaled and only the interiors of its three bands are
probed.

The page is 1000 px wide with a 100 px margin: `.ui.comments` is 650 px wide whatever the room.

Compared: every comment's box, margins, padding and line height; its avatar, content, author,
metadata, text, actions and the nested `.comments` rects; text declarations and colours; pixel
probes on the avatar's bands and corner, the author's ink (bold, darkest pixel), and strips above
and below the baseline of every regular run (metadata, text, actions), and on a threaded line.
"""

from __future__ import annotations

import base64
import io

from PIL import Image
from PySide6.QtCore import QPoint

from harness.component import (BrowserState, Component, Mutation, Observable, Part, Specimen,
                               TokenSpec, TransitionSample)
from harness.components._ink import paint_text_mutation, scaled_run_probes

VIEWPORT_W = 1000
PAGE_PAD = 100
AVAIL = VIEWPORT_W - 2 * PAGE_PAD     # 800: more than the 650 px a `ui comments` is wide
CELL = 340                            # a threaded comment with two replies is 325 px tall
SIZES = ("mini", "tiny", "small", "large", "big", "huge", "massive")

DATE = "Today at 5:42PM"
TEXT = "How artistic!"
LONG = ("Dude, this is awesome. Thanks so much for the walk-through, I could not have found "
        "that setting without it, and the rest of the team will be glad of it too.")


def _png() -> bytes:
    """A 35 x 35 generated avatar: three coloured bands."""
    img = Image.new("RGB", (35, 35), (33, 133, 208))
    for y in range(12, 24):
        for x in range(35):
            img.putpixel((x, y), (251, 189, 8))
    for y in range(24, 35):
        for x in range(35):
            img.putpixel((x, y), (33, 186, 69))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


PNG = _png()
DATA_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()


def C(author="Matt", metadata=(DATE,), text=TEXT, actions=("Reply",), avatar=True, replies=(),
      collapsed=False) -> dict:
    return {"author": author, "metadata": tuple(metadata), "text": text, "actions": tuple(actions),
            "avatar": avatar, "replies": list(replies), "collapsed": collapsed}


REPLY = C(author="Elliot Fu", metadata=("Yesterday at 12:30AM",), text="Yeah!")


def V(cls, comments, states=("default",), **opts):
    return {"cls": cls, "comments": comments, "states": states, "opts": opts}


VARIANTS: dict[str, dict] = {
    "comments": V("ui comments", [C(replies=[REPLY]), C(author="Joe Henderson")]),
    "no-avatar": V("ui comments", [C(avatar=False, metadata=("Today", "at 5:42PM"), text=LONG,
                                     actions=("Reply", "Save"))]),
    "long-text": V("ui comments", [C(text=LONG, actions=("Reply", "Save"))]),
    "links": V("ui comments", [C(actions=("Reply", "Save"))],
               ("default", "hover-author", "hover-action")),
    "threaded": V("ui threaded comments", [C(replies=[C(author="Elliot Fu", text="Yeah!",
                                                        replies=[C(author="Jenny Hess",
                                                                   text="Me too.")])]),
                                           C(author="Joe Henderson")], threaded=True),
    "collapsed": V("ui comments", [C(), C(author="Elliot Fu", collapsed=True),
                                   C(author="Joe Henderson")]),
    "minimal": V("ui minimal comments", [C(actions=("Reply", "Save")),
                                         C(author="Joe Henderson")],
                 ("default", "hover-content"), minimal=True),
}
for _s in SIZES:
    VARIANTS[f"size-{_s}"] = V(f"ui {_s} comments", [C(actions=("Reply", "Save"))], size=_s)


def _comment_html(c: dict) -> str:
    cls = "collapsed comment" if c["collapsed"] else "comment"
    av = f'<a class="avatar"><img src="{DATA_URI}"></a>' if c["avatar"] else ""
    content = [f'<a class="author">{c["author"]}</a>']
    if c["metadata"]:
        content.append('<div class="metadata">' + "".join(f"<span>{m}</span>"
                                                          for m in c["metadata"]) + "</div>")
    content.append(f'<div class="text">{c["text"]}</div>')
    if c["actions"]:
        content.append('<div class="actions">' + "".join(f"<a>{a}</a>" for a in c["actions"])
                       + "</div>")
    rep = ('<div class="comments">' + "".join(_comment_html(r) for r in c["replies"])
           + "</div>") if c["replies"] else ""
    return f'<div class="{cls}">{av}<div class="content">{"".join(content)}</div>{rep}</div>'


def inner_html(variant: str) -> str:
    return "".join(_comment_html(c) for c in VARIANTS[variant]["comments"])


MARKUP = "\n".join(f'<div class="{d["cls"]}">{inner_html(v)}</div>' for v, d in VARIANTS.items())


def _token_specs() -> tuple[TokenSpec, ...]:
    """Every token of the library's table, classified by its value."""
    import re

    from fomantic_qt.comment import TOKENS
    out = []
    for name, v in TOKENS.items():
        if re.fullmatch(r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)", v):
            kind = "colour"
        elif re.match(r"(?:-?[\d.]+(?:px)?\s+){2,4}(?:#|rgb)", v):
            kind = "shadow"
        elif name == "bold" or name.endswith("FontWeight"):
            kind = "weight"
        elif "Easing" in name:
            kind = "easing"
        elif name.endswith(("Duration", "Delay")):
            kind = "duration"
        elif re.fullmatch(r"-?[\d.]+(px|em|rem)|0", v):
            kind = "length"
        elif re.fullmatch(r"-?[\d.]+", v):
            kind = "number"
        else:
            kind = "text"
        out.append(TokenSpec(name, kind))
    return tuple(out)


TOKEN_SPECS = _token_specs()

# the comments whose inner parts are compared: `nth-child` paths from the root
PATHS = {"c1": (1,), "c2": (2,), "c3": (3,), "r1": (1, 1), "r2": (1, 2), "rr1": (1, 1, 1)}
TEXTP = ("fontSize", "fontWeight", "lineHeight", "marginTop", "marginBottom", "display")


def _sel(path: tuple[int, ...]) -> str:
    """The comment at ``path``; a `collapsed` one is `display: none`, which the browser still
    measures (a zero box), so it is left out: a part is absent while it is hidden."""
    return ":scope > " + " > .comments > ".join(f".comment:nth-child({n}):not(.collapsed)"
                                                  for n in path)


def _parts() -> tuple[Part, ...]:
    out = []
    for name, path in PATHS.items():
        s = _sel(path)
        out += [
            Part(name, s, declared=("display", "marginTop", "paddingTop", "lineHeight",
                                    "position")),
            Part(f"{name}-avatar", f"{s} > .avatar",
                 declared=("display", "float", "marginTop", "width")),
            Part(f"{name}-img", f"{s} > .avatar > img", declared=("display", "width")),
            Part(f"{name}-content", f"{s} > .content", declared=("display", "marginLeft")),
            Part(f"{name}-author", f"{s} > .content > .author",
                 declared=("fontSize", "fontWeight", "lineHeight", "display")),
            Part(f"{name}-meta", f"{s} > .content > .metadata",
                 declared=("fontSize", "lineHeight", "marginLeft", "display")),
            Part(f"{name}-mspan", f"{s} > .content > .metadata > span:nth-child(1)",
                 declared=("display", "marginRight")),
            Part(f"{name}-text", f"{s} > .content > .text", declared=TEXTP),
            Part(f"{name}-actions", f"{s} > .content > .actions",
                 declared=("fontSize", "lineHeight", "display", "position", "opacity")),
            Part(f"{name}-alink", f"{s} > .content > .actions > a:nth-child(1)",
                 declared=("display", "marginRight")),
            Part(f"{name}-nested", f"{s} > .comments",
                 declared=("display", "marginTop", "marginBottom", "marginLeft", "paddingTop",
                           "paddingBottom", "paddingLeft")),
        ]
    return tuple(out)


PARTS = _parts()
ROOT_EXTRA = ("display", "width", "maxWidth", "marginTop", "marginBottom", "lineHeight")
SCENARIO_PARTS = {"a1": ".author", "l1": ".actions a", "k1": ".comment:nth-child(1) > .content",
                  "k2": ".comment:nth-child(2) > .content"}


# -- mutations: each edits the live library before any widget is built -----

def _token(name: str, value: str):
    def apply() -> str:
        from fomantic_qt import comment
        old = comment.TOKENS[name]
        comment.TOKENS[name] = value
        return f"comment.TOKENS[{name!r}]: {old} -> {value}"
    return apply


def _no_collapse() -> str:
    """A layout bug: adjacent vertical margins add instead of collapsing."""
    from fomantic_qt import comment
    comment.collapse = lambda a, b: a + b
    return "collapse: adjacent margins add"


def _line_rounds() -> str:
    """A rounding bug: a unitless line height rounds to the nearest 1/64 px, not truncates."""
    from fomantic_qt import comment
    comment.line_height = lambda number, px: round(number * px * 64) / 64
    return "line_height: a number times the font size rounds instead of truncating"


def _author_always_blue() -> str:
    """A cascade bug: the author is the hover colour without a pointer."""
    from fomantic_qt import comment
    comment.Comments.author_colour = lambda self, i: comment.colour(
        comment.TOKENS["authorHoverColor"])
    return "Comments.author_colour: an author is always the hover colour"


def _no_delay() -> str:
    """A cascade bug: the minimal actions start fading at once (no 0.1 s delay)."""
    from fomantic_qt import comment
    original = comment.Comments.set_hover
    comment.Comments.set_hover = lambda self, c, part="content", link=0, delay=True: original(
        self, c, part, link, False)
    return "Comments.set_hover: the delay is never waited"


def _minimal_always() -> str:
    """A cascade bug: `.content:hover > .actions` never applies, the actions stay hidden."""
    from fomantic_qt import comment
    comment.Comments._target = lambda self, i: 0.0
    return "Comments._target: the minimal actions are never shown"


def _paint_author_low() -> str:
    """Paint-only bug: the widget draws the author 1 px low while its boxes, declared values
    and the layout function the probes use are unchanged."""
    from fomantic_qt import comment
    original = comment.Comments.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for lay in self._flat:
            for r in lay.runs:
                if r.role == "author":
                    r.baseline += 1
    comment.Comments.__init__ = init
    return "Comments.__init__: the author text is drawn 1 px lower than its box"


def _paint_text_low() -> str:
    """Paint-only bug: the widget draws the comment text 1 px low."""
    from fomantic_qt import comment
    original = comment.Comments.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for lay in self._flat:
            for r in lay.runs:
                if r.role == "text":
                    r.baseline += 1
    comment.Comments.__init__ = init
    return "Comments.__init__: the comment text is drawn 1 px lower than its box"


def _paint_square_avatar() -> str:
    """Paint-only bug: the avatar's corners are square."""
    from fomantic_qt import comment
    original = comment.rounded
    comment.rounded = lambda rect, radius: original(rect, 0.0)
    return "rounded: the avatar has square corners"


def _paint_thread_right() -> str:
    """Paint-only bug: the threaded line is drawn 1 px to the right of its box."""
    from fomantic_qt import comment
    original = comment.Comments.__init__

    def init(self, *a, **kw):
        original(self, *a, **kw)
        for lay in self._flat:
            if lay.thread is not None:
                lay.thread.translate(1.0, 0.0)
    comment.Comments.__init__ = init
    return "Comments.__init__: the threaded line is drawn 1 px to the right"


MUTATIONS = (
    Mutation("token-author-hover", 1, _token("authorHoverColor", "#1e70c0")),
    Mutation("token-text-margin", 1, _token("textMargin", "0.3em 0 0.5em")),
    Mutation("token-delay", 1, _token("minimalTransitionDelay", "0.2s")),
    Mutation("avatar-width", 2, _token("avatarWidth", "2.6em"),
             "the avatar is 1.4 px wider"),
    Mutation("content-margin", 2, _token("contentMargin", "3.6em"),
             "every line of content starts 1.4 px right"),
    Mutation("text-margin", 2, _token("textMargin", "0.3em 0 0.5em"),
             "the text is 0.7 px lower"),
    Mutation("action-distance", 2, _token("actionContentDistance", "0.9em"),
             "the second action link is 1.8 px right"),
    Mutation("metadata-spacing", 2, _token("metadataSpacing", "0.7em"),
             "the metadata is 2.4 px right"),
    Mutation("nested-padding", 2, _token("nestedCommentsPadding", "1.2em 0 1em 1em"),
             "a nested comment is 2.8 px lower"),
    Mutation("threaded-padding", 2, _token("threadedCommentPadding", "3em 0 2em 2.5em"),
             "the replies of a threaded comment are 3.5 px right"),
    Mutation("collapse", 2, _no_collapse, "a layout bug no token reveals"),
    Mutation("line-rounds", 2, _line_rounds, "a rounding bug no token reveals"),
    Mutation("paint-author", 2, _paint_author_low,
             "boxes and declared values are right: only the baseline probes see it"),
    Mutation("paint-text", 2, _paint_text_low,
             "boxes and declared values are right: only the strips around the baseline see it"),
    Mutation("paint-avatar-corner", 2, _paint_square_avatar,
             "declared radius and boxes are right: only the pixel at the corner sees it"),
    Mutation("paint-thread", 2, _paint_thread_right,
             "the declared box-shadow and boxes are right: only the pixels on and beside the "
             "line see it"),
    Mutation("paint-regular-colour", 2, paint_text_mutation("comment", lighter=12),
             "regular runs painted 12 levels lighter: only the @4x ink sees it (the 1x "
             "strips do not)"),
    Mutation("paint-regular-weight", 2, paint_text_mutation("comment", weight=700),
             "regular runs painted bold: the 1x strips and the @4x means see it"),
    Mutation("fade-duration", 3, _token("minimalDuration", "0.3s"),
             "the minimal actions fade in 0.3 s, not 0.2 s"),
    Mutation("author-always-blue", 4, _author_always_blue,
             "the author is blue without a pointer"),
    Mutation("no-delay", 4, _no_delay, "the minimal actions fade without waiting 0.1 s"),
    Mutation("minimal-hidden", 4, _minimal_always, "the minimal actions never appear"),
)


def round_half_up(v: float) -> int:
    import math
    return math.floor(v + 0.5)


def _darkest(img, box, ref):
    left, top, right, bottom = box
    right, bottom = min(right, img.width), min(bottom, img.height)
    best, at = -1, (max(left, 0), max(top, 0))
    for y in range(max(top, 0), bottom):
        for x in range(max(left, 0), right):
            c = img.getpixel((x, y))
            d = sum(abs(a - b) for a, b in zip(c, ref, strict=True))
            if d > best:
                best, at = d, (x, y)
    return at


def _flat_foot(img, box, ref):
    """The column of a flat-bottomed stem in ``box`` (the baseline is its bottom), or None; see
    harness.components.statistic for why only a flat stem is a fair probe under the baseline."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:
        return None

    def dist(p):
        return sum(abs(a - b) for a, b in zip(p, ref, strict=True))

    above = {x: dist(img.getpixel((x, base - 1))) for x in xs}
    below = {x: dist(img.getpixel((x, base))) for x in xs}
    peak = max(above.values())
    flat = [x for x in xs if above[x] >= 0.85 * peak and below[x] <= 6]
    return flat[0] if flat else None


def _qt_image():
    from PySide6.QtGui import QImage
    return QImage.fromData(PNG)


def specs_of(variant: str):
    from fomantic_qt.comment import CommentSpec

    def build(c: dict):
        return CommentSpec(author=c["author"], metadata=tuple(c["metadata"]), text=c["text"],
                           actions=tuple(c["actions"]),
                           avatar=_qt_image() if c["avatar"] else None,
                           replies=[build(r) for r in c["replies"]], collapsed=c["collapsed"])
    return [build(c) for c in VARIANTS[variant]["comments"]]


def qt_options(variant: str) -> dict:
    return {"width": float(AVAIL), **VARIANTS[variant]["opts"]}


def layouts(variant: str):
    from fomantic_qt.comment import flatten, layout_comments
    o = qt_options(variant)
    tops, height, width = layout_comments(specs_of(variant), o["width"], size=o.get("size"),
                                          threaded=o.get("threaded", False),
                                          minimal=o.get("minimal", False))
    return flatten(tops), height, width


class CommentComponent(Component):
    def specimens(self) -> list[Specimen]:
        self.extract()  # the unknown-class check over the whole markup
        return [Specimen(id=f"comment-{v}", variant=v, tag="div", classes=d["cls"],
                         inner_html=inner_html(v), text="", states=d["states"])
                for v, d in VARIANTS.items()]

    def browser_state(self, state):
        if state == "hover-author":
            return BrowserState(force=((".author", ("hover",)),))
        if state == "hover-action":
            return BrowserState(force=((".actions a", ("hover",)),))
        if state == "hover-content":
            return BrowserState(force=((".comment > .content", ("hover",)),))
        return BrowserState()

    def probe_points_for(self, specimen_id, img, style):
        """The avatar's three band interiors and its corner, the threaded line, the bold author's
        darkest pixel and a strip above and below the baseline of every regular run."""
        from fomantic_qt._box import text_width
        v = specimen_id.removeprefix("comment-")
        flat, _, _ = layouts(v)
        minimal = bool(VARIANTS[v]["opts"].get("minimal"))
        pts = {}
        for k, lay in enumerate(flat):
            if lay.avatar is not None:
                r = lay.avatar
                x0, y0 = round_half_up(r.left()), round_half_up(r.top())
                x1, y1 = round_half_up(r.right()), round_half_up(r.bottom())
                mx, h = (x0 + x1) // 2, y1 - y0
                for b, f in enumerate((1 / 6, 1 / 2, 5 / 6)):
                    pts[f"k{k}-band{b}"] = (mx, y0 + int(h * f))
                pts[f"k{k}-corner"] = (x0, y0)
            if lay.thread is not None:
                t = lay.thread
                pts[f"k{k}-thread"] = (round_half_up(t.left()),
                                       round_half_up((t.top() + t.bottom()) / 2))
                mid = round_half_up((t.top() + t.bottom()) / 2)
                pts[f"k{k}-beside-thread"] = (round_half_up(t.left()) - 1, mid)
                pts[f"k{k}-inside-thread"] = (round_half_up(t.left()) + 1, mid)
            for n, run in enumerate(lay.runs):
                base = round_half_up(run.baseline)
                left = max(int(run.x) - 1, 0)
                right = min(int(run.x + text_width(run.text, run.px, run.weight)) + 2,
                            img.width)
                if run.role == "author":
                    box = (left, base - round(0.7 * run.px), right, base)
                    pts[f"k{k}-ink{n}"] = _darkest(img, box, (255, 255, 255))
                    # a flat stem's foot; tier 3 samples both sides at the browser's points, where
                    # Qt's glyph may leave a faint pixel (the minimal fade is sampled there)
                    x = None if minimal else _flat_foot(img, box, (255, 255, 255))
                    if x is not None:
                        pts[f"k{k}-below-ink{n}"] = (x, base)
                    continue
                if run.role == "action" and VARIANTS[v]["opts"].get("minimal"):
                    continue      # an action that may be invisible has no stable ink
                pts[f"k{k}-foot{n}"] = (left, base - 2, right, base)
                pts[f"k{k}-under{n}"] = (left, base, right, base + 2)
        return pts

    def probe_points(self, img, style):
        raise NotImplementedError("comment probes depend on the specimen: probe_points_for")

    # Small-text pixels (spec, decided 2026-12-07): the regular runs are compared at 1x by the
    # mean of a strip above and one below the baseline (which keeps their position), not by a
    # pixel of their ink, which the two rasterisers do not agree on at 1x. Their ink is
    # compared at SMALL_TEXT_SCALE x: each run's solid ink pixel and its padded box's mean.
    # 4 is the smallest at which every run's box holds a flat inked pixel on both sides
    # (measured: 11 of 172 boxes hold none at 3x, 0 at 4x; every probe agrees at both, at 4x
    # within dE2000 0.36).
    SMALL_TEXT_SCALE = 4

    def _strip_runs(self, v: str):
        """[(px, width, x, baseline)] of the runs the 1x probes compare by strips."""
        from fomantic_qt._box import text_width
        flat, _, _ = layouts(v)
        minimal = bool(VARIANTS[v]["opts"].get("minimal"))
        out = []
        for lay in flat:
            for run in lay.runs:
                if run.role == "author" or (run.role == "action" and minimal):
                    continue
                out.append((run.px, text_width(run.text, run.px, run.weight), run.x,
                            round_half_up(run.baseline)))
        return out

    def probe_scales_for(self, specimen_id):
        v = specimen_id.removeprefix("comment-")
        return (self.SMALL_TEXT_SCALE,) if self._strip_runs(v) else ()

    def scaled_probe_points_for(self, specimen_id, scale, img, style):
        return scaled_run_probes(img, self._strip_runs(specimen_id.removeprefix("comment-")),
                                 scale, ref=(255, 255, 255))

    def qt_tokens(self):
        from fomantic_qt.comment import TOKENS
        return TOKENS

    # -- Qt adapter -------------------------------------------------------
    def qt_build(self, specimen, parent):
        from fomantic_qt.comment import Comments
        o = qt_options(specimen.variant)
        return Comments(specs_of(specimen.variant), width=o.pop("width"), parent=parent, **o)

    def qt_set_state(self, widget, state):
        if state == "default":
            widget.set_hover(None)
        elif state == "hover-author":
            widget.set_hover(0, "author")
        elif state == "hover-action":
            widget.set_hover(0, "action", 0)
        elif state == "hover-content":
            widget.set_hover(0, "content", delay=False)
        else:
            raise ValueError(state)

    def qt_state(self, widget):
        return widget.state()

    def qt_measure(self, widget):
        return _measure(widget)

    def qt_animations(self, widget):
        return [t.anim for t in widget.tracks()]

    def qt_declared_transitions(self, widget):
        from fomantic_qt.comment import declared_transitions
        names = {i: _name(lay.path) for i, lay in enumerate(widget.flat(), start=1)}
        out = []
        for d in declared_transitions(widget):
            i = int(d["part"].removeprefix("actions"))
            out.append({**d, "part": f"{names[i]}-actions"})
        return out

    def qt_frame_parts(self, widget):
        out = {}
        for i, lay in enumerate(widget.flat()):
            name = _name(lay.path)
            if lay.spec.actions and name in PATHS:
                out[f"{name}-actions"] = {"opacity": f"{round(widget.actions_opacity(i), 4):g}"}
        return out

    def qt_activated(self, widget):
        return widget.activated

    def qt_part_at(self, widget, part):
        flat = widget.flat()
        if part == "a1":
            r = flat[0].author
        elif part == "l1":
            r = flat[0].action_links[0]
        elif part in ("k1", "k2"):
            r = flat[int(part[1]) - 1].content
        else:
            raise KeyError(part)
        return widget, QPoint(round(r.center().x()), round(r.center().y()))

    def qt_hover_comment(self, widget):
        return widget.hover_comment()

    def qt_author_colours(self, widget):
        return "|".join(_rgba(widget.author_colour(i)) for i in range(len(widget.flat())))

    def qt_action_colours(self, widget):
        out = []
        for i, lay in enumerate(widget.flat()):
            out += [_rgba(widget.action_colour(i, k)) for k in range(len(lay.action_links))]
        return "|".join(out)

    def qt_actions_opacity(self, widget):
        return "|".join(f"{round(widget.actions_opacity(i), 4):g}"
                        for i, lay in enumerate(widget.flat()) if lay.spec.actions)


def _rgba(c) -> str:
    return f"{c.red()},{c.green()},{c.blue()},{round(c.alphaF(), 4):g}"


def _name(path: tuple[int, ...]) -> str:
    return next((n for n, p in PATHS.items() if p == path), "?")


def _rect(r) -> dict:
    return {"x": r.x(), "y": r.y(), "width": r.width(), "height": r.height()}


def _px(v: float) -> str:
    from fomantic_qt._css import fmt_px
    return fmt_px(v)


def _computed(value: str, em: float = 14.0) -> str:
    """A token length as a browser reports the computed value: the float32 product, not the
    LayoutUnit the layout uses (0.3em of 14 px is 4.2px, laid out as 4.1875)."""
    import numpy as np
    v = value.strip()
    if v == "0":
        return "0px"
    if v.endswith("rem"):
        return _px(float(np.float32(v[:-3]) * np.float32(14.0)))
    if v.endswith("em"):
        return _px(float(np.float32(v[:-2]) * np.float32(em)))
    return v


def _measure(widget):
    from PySide6.QtGui import QColor

    from fomantic_qt import comment as K
    from fomantic_qt._box import Box, plain_part
    from fomantic_qt._css import colour, css_colour

    T = K.TOKENS
    em = K.font_size(widget.size_name)
    text = css_colour(colour(T["textColor"]))
    parts = {}
    minimal = widget.minimal
    for i, lay in enumerate(widget.flat()):
        name = _name(lay.path)
        if name not in PATHS:
            continue
        e = lay.font_px
        # computed (not LayoutUnit) lengths
        lh_c = _px(float(K.f32(K.f32(float(T["commentLineHeight"])) * K.f32(e))))
        first = lay.first
        parts[name] = {"rect": _rect(lay.rect), "style": plain_part({
            "color": text, "display": "block", "lineHeight": lh_c, "position": "relative",
            "marginTop": "0px" if first else _computed("0.5em", e),
            "paddingTop": "0px" if first else _computed("0.5em", e)})}
        if lay.avatar is not None:
            r = K.length(T["avatarBorderRadius"])
            parts[f"{name}-avatar"] = {"rect": _rect(lay.avatar), "style": plain_part({
                "color": css_colour(colour("#4183c4")), "display": "block", "float": "left",
                "marginTop": _computed("0.2em", e), "width": _px(lay.avatar.width())})}
            parts[f"{name}-img"] = {"rect": _rect(lay.avatar), "style": plain_part({
                "color": css_colour(colour("#4183c4")), "display": "block",
                "width": _px(lay.avatar.width()),
                "borderTopLeftRadius": _px(r), "borderTopRightRadius": _px(r)})}
        parts[f"{name}-content"] = {"rect": _rect(lay.content), "style": plain_part({
            "color": text, "display": "block",
            "marginLeft": _computed("3.5em", e) if lay.avatar is not None else "0px"})}
        parts[f"{name}-author"] = {"rect": _rect(lay.author), "style": plain_part({
            "color": css_colour(widget.author_colour(i)), "fontSize": _px(e), "fontWeight": "700",
            "lineHeight": lh_c, "display": "inline"})}
        if lay.metadata is not None:
            mpx = float(K.f32(K.f32(0.875) * K.f32(e)))
            mc = css_colour(colour(T["metadataColor"]))
            parts[f"{name}-meta"] = {"rect": _rect(lay.metadata), "style": plain_part({
                "color": mc, "fontSize": _px(mpx),
                "lineHeight": _px(float(K.f32(K.f32(1.2) * K.f32(mpx)))),
                "marginLeft": _computed("0.5em", mpx), "display": "inline-block"})}
            parts[f"{name}-mspan"] = {"rect": _rect(lay.meta_spans[0]), "style": plain_part({
                "color": mc, "display": "inline-block",
                "marginRight": _computed("0.5em", mpx) if len(lay.meta_spans) > 1 else "0px"})}
        tlh = _px(float(K.f32(K.f32(1.3) * K.f32(e))))
        parts[f"{name}-text"] = {"rect": _rect(lay.text), "style": plain_part({
            "color": text, "fontSize": _px(e), "fontWeight": "400", "lineHeight": tlh,
            "marginTop": _computed("0.25em", e), "marginBottom": _computed("0.5em", e),
            "display": "block"})}
        if lay.actions is not None:
            apx = float(K.f32(K.f32(0.875) * K.f32(e)))
            parts[f"{name}-actions"] = {"rect": _rect(lay.actions), "style": plain_part({
                "color": text, "fontSize": _px(apx),
                "lineHeight": _px(float(K.f32(K.f32(1.2) * K.f32(apx)))), "display": "block",
                "position": "absolute" if minimal else "static",
                "opacity": f"{round(widget.actions_opacity(i), 4):g}"})}
            parts[f"{name}-alink"] = {"rect": _rect(lay.action_links[0]), "style": plain_part({
                "color": css_colour(widget.action_colour(i, 0)), "display": "inline-block",
                "marginRight": _computed("0.75em", apx) if len(lay.action_links) > 1 else "0px"})}
        if lay.nested is not None:
            nm = K.box4(T["threadedCommentMargin" if widget.threaded else "nestedCommentsMargin"],
                        e)
            npad = K.box4(T["threadedCommentPadding" if widget.threaded
                            else "nestedCommentsPadding"], e)
            style = {"color": text, "display": "block",
                     "marginTop": _px(nm[0]), "marginBottom": _px(nm[2]),
                     "marginLeft": _px(nm[3]), "paddingTop": _px(npad[0]),
                     "paddingBottom": _px(npad[2]), "paddingLeft": _px(npad[3])}
            if widget.threaded:
                style["boxShadow"] = "-1px 0px 0px 0px rgba(34, 36, 38, 0.15)"
            parts[f"{name}-nested"] = {"rect": _rect(lay.nested), "style": plain_part(style)}
    style = {**Box(background=QColor(0, 0, 0, 0), color=colour(T["textColor"]),
                   font_px=em).css(), "color": text, "display": "block",
             "width": _px(widget.width_now()), "maxWidth": T["maxWidth"],
             "marginTop": "0px", "marginBottom": "0px", "lineHeight": _px(19.999)}
    return {"style": style, "parts": parts}


COMPONENT = CommentComponent(
    name="comment",
    fomantic_type="view",
    fomantic_name="comment",
    markup=MARKUP,
    wanted={},
    css=("reset", "site", "comment"),
    viewport=(VIEWPORT_W, 2 * PAGE_PAD + CELL * len(VARIANTS)),
    cell_px=CELL,
    page_pad_px=PAGE_PAD,
    token_specs=TOKEN_SPECS,
    parts=PARTS,
    declared_extra=ROOT_EXTRA,
    transitions=(TransitionSample("comment-minimal", "hover-content"),),
    timing_specimen="comment-minimal",
    timing_parts=("c1-actions", "c2-actions"),
    observables=(
        Observable("hover-comment",
                   "[...el.querySelectorAll('.comment > .content')].findIndex("
                   "c => c.matches(':hover'))", "qt_hover_comment"),
        Observable("author-colours",
                   "[...el.querySelectorAll('.author')].map(a => { const m = "
                   "getComputedStyle(a).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_author_colours"),
        Observable("action-colours",
                   "[...el.querySelectorAll('.actions a')].map(a => { const m = "
                   "getComputedStyle(a).color.match(/[\\d.]+/g); return m[0] + ',' + m[1] + ',' "
                   "+ m[2] + ',' + (m[3] === undefined ? '1' : m[3]); }).join('|')",
                   "qt_action_colours"),
        Observable("actions-opacity",
                   "[...el.querySelectorAll('.actions')].map(a => "
                   "String(+getComputedStyle(a).opacity)).join('|')", "qt_actions_opacity"),
    ),
    scenario_parts=SCENARIO_PARTS,
    mutations=MUTATIONS,
)

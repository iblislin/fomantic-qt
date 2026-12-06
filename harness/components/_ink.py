# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Pixel probes on text for the step and breadcrumb harness modules (not a component: the
registry skips modules whose name starts with an underscore).

Text anti-aliasing differs between Chromium and Qt, so a probe never samples a glyph's edge: it
takes the darkest pixel inside each text run (its painted colour), the darkest pixel of the
last row above the baseline (a stem's foot) and, where a flat-bottomed stem exists, the pixel
just under the baseline, which a text drawn one pixel low makes inked. The same functions pick
the probe points on both sides' images from the library's own layout, so a run that moved shows
as a difference in the pixels there.
"""

from __future__ import annotations


def darkest(img, box, ref):
    """(x, y) of the pixel farthest from ``ref`` in ``box`` (left, top, right, bottom)."""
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


def flat_foot(img, box, ref):
    """The column of a flat-bottomed stem in ``box`` (``box``'s bottom is the baseline), or None:
    the leftmost column whose last row above the baseline is nearly as inked as any and whose
    pixel under the baseline is blank. A round glyph's overshoot paints a faint pixel under the
    baseline that Qt and Chromium anti-alias differently, so only a flat stem is a fair probe.
    A text drawn a pixel low has no such stem (every glyph's ink reaches the row under the
    baseline): its image then has no probe, which fails the row the reference has."""
    left, _, right, base = box
    xs = range(max(left, 0), min(right, img.width))
    if not xs or not 1 <= base < img.height:      # a run laid out outside the capture
        return None

    def dist(p):
        return sum(abs(a - b) for a, b in zip(p, ref, strict=True))

    above = {x: dist(img.getpixel((x, base - 1))) for x in xs}
    below = {x: dist(img.getpixel((x, base))) for x in xs}
    peak = max(above.values())
    flat = [x for x in xs if above[x] >= 0.85 * peak and below[x] <= 6]
    return flat[0] if flat else None


def probe_flags(px_: float, weight: int, thin: bool = False) -> str:
    """Which probes a text run gets: ``i`` (ink), ``f`` (a stem's foot), ``b`` (the pixel under a
    flat stem). Only where Chromium and Qt both paint a pixel that is fully covered: Skia
    darkens the partly covered pixels of a thin stroke (text gamma and contrast) and Qt does not,
    so a regular 11 to 13 px stem, or the diagonal of a small `/` (``thin``), has no pixel the
    two agree on, and a diagonal has no flat foot at any size. Regular text of 14 px or more has an inked pixel; its foot and the pixel
    under it are fair only from 20 px, and a bold run (a stem two pixels wide) is probed
    whole."""
    if thin:
        return "i" if (weight >= 700 or px_ >= 20) else ""
    if weight >= 700:
        return "ifb"
    if px_ >= 20:
        return "ifb"
    return "i" if px_ >= 14 else ""


def solid_ink(img, box, ref):
    """(x, y) of the pixel farthest from ``ref`` in ``box`` among those whose 3 x 3
    neighbourhood is flat (every channel within 2 levels): a stroke's interior, its painted
    colour. Where two glyphs overlap, Chromium composites each glyph on its own and the overlap
    is darker than the colour, a thin seam Qt does not paint; flatness leaves it out. A box with
    no flat inked pixel (a scale too small for its stems) falls back to the darkest pixel, so
    the row is compared, never dropped."""
    import numpy as np
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    h, w = a.shape[:2]
    left, top = max(box[0], 1), max(box[1], 1)
    right, bottom = min(box[2], w - 1), min(box[3], h - 1)
    if right <= left or bottom <= top:
        return darkest(img, box, ref)
    c = a[top:bottom, left:right]
    flat = np.ones(c.shape[:2], dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            n = a[top + dy:bottom + dy, left + dx:right + dx]
            flat &= (np.abs(n - c) <= 2).all(axis=2)
    d = np.abs(c - np.asarray(ref, dtype=np.int16)).sum(axis=2)
    if not (flat & (d > 0)).any():
        return darkest(img, box, ref)
    d = np.where(flat, d, -1)
    y, x = np.unravel_index(int(np.argmax(d)), d.shape)
    return int(left + x), int(top + y)


# How far a scaled run's box reaches beyond the run's text box, in CSS px: Chromium lays a
# page out again at its deviceScaleFactor and snaps text to that finer grid, while Qt renders
# the 1x layout finer, so a glyph lands up to 1 CSS px away vertically and up to ~2 CSS px
# along a run (measured on breadcrumb at 3x and 4x); the box holds it on both sides.
SCALED_PAD_X, SCALED_PAD_Y = 2.0, 1.0


def scaled_run_probes(img, runs, scale, ref=None, prefix="", select=None):
    """{name: point or region} for ``runs`` ([(font px, text width, x, baseline)], CSS px in the
    1x capture's coordinates) on a capture at ``scale`` x: per run ``ink-<i>`` (``solid_ink``,
    the painted colour) and ``cover-<i>`` (the mean colour of the run's padded box: how much ink the
    run lays down, so a heavier or larger run reads darker, wherever its glyphs sit in it).
    ``select``: the indices of the runs probed (default: all); names keep the run's index."""
    ref = img.getpixel((0, 0)) if ref is None else ref
    pts = {}
    for i, (px_, tw, x, base, *_) in enumerate(runs):
        if select is not None and i not in select:
            continue
        box = (int((x - SCALED_PAD_X) * scale), int((base - 0.8 * px_ - SCALED_PAD_Y) * scale),
               int((x + tw + SCALED_PAD_X) * scale) + 1,
               int((base + 0.25 * px_ + SCALED_PAD_Y) * scale) + 1)
        pts[f"{prefix}ink-{i}"] = solid_ink(img, box, ref)
        pts[f"{prefix}cover-{i}"] = (max(box[0], 0), max(box[1], 0), min(box[2], img.width),
                                     min(box[3], img.height))
    return pts


def paint_text_mutation(module: str, lighter: int = 0, weight: int | None = None,
                        select=lambda px_, w: w < 600):
    """A paint-only mutation of ``fomantic_qt.<module>``'s text: every run ``select(px, weight)``
    picks (default: the regular ones) is painted with a pen ``lighter`` levels lighter, or at
    ``weight``. It wraps the module's ``font`` (what the paint code calls per run) and
    QPainter's pen; layout, declared values and boxes are untouched, so only pixel probes on
    those runs can see it. Mutations run in a process of their own, so patching QPainter is
    contained."""
    def apply() -> str:
        import importlib

        from PySide6.QtGui import QColor, QPainter
        mod = importlib.import_module(f"fomantic_qt.{module}")
        original_font = mod.font
        set_pen, draw_text = QPainter.setPen, QPainter.drawText
        state = {"on": False}

        def font(px_, w, *a, **k):
            state["on"] = select(px_, w)
            return original_font(px_, (weight or w) if state["on"] else w, *a, **k)

        def setPen(self, c):  # noqa: N802
            if lighter and state["on"] and isinstance(c, QColor):
                c = QColor(c)
                c.setRgb(*(min(255, v + lighter) for v in (c.red(), c.green(), c.blue())),
                         c.alpha())
            set_pen(self, c)

        def drawText(self, *a):  # noqa: N802
            draw_text(self, *a)
            state["on"] = False
        mod.font, QPainter.setPen, QPainter.drawText = font, setPen, drawText
        what = f"a pen {lighter} levels lighter" if lighter else f"weight {weight}"
        return f"{module}: the selected text runs are painted with {what}"
    return apply


def run_probes(img, runs, ref=None, prefix=""):
    """{name: (x, y)} for ``runs``: [(font px, text width, x, baseline, flags)] in the image's
    own coordinates (the root's border box at (0, 0)); ``flags`` as ``probe_flags``."""
    ref = img.getpixel((0, 0)) if ref is None else ref
    pts = {}
    for i, (px_, tw, x, base, flags) in enumerate(runs):
        base = int(base)
        box = (int(x) - 1, base - round(0.7 * px_), int(x + tw) + 2, base)
        if "i" in flags:
            pts[f"{prefix}ink-{i}"] = darkest(img, box, ref)
        if "f" in flags:
            pts[f"{prefix}foot-{i}"] = darkest(img, (box[0], base - 1, box[2], base), ref)
        if "b" in flags:
            col = flat_foot(img, box, ref)
            if col is not None:
                pts[f"{prefix}below-{i}"] = (col, base)
    return pts

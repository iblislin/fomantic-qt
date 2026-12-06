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

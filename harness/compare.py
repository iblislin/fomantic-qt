# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Comparator for Tier 2 (static) and Tier 3 (transitions)."""

from __future__ import annotations

import re

import numpy as np
from PIL import Image

from harness.component import FrameValue, Part  # noqa: F401  (FrameValue re-exported)
from harness.values import (delta_e2000, is_colour, parse_box_shadow, parse_colour, parse_easing,
                            parse_ms, parse_px, parse_weight, split_top_level,
                            visible_shadows)

DE_MAX = 1.0      # spec: dE2000 <= 1.0, for SAMPLED PIXELS only
PX_TOL = 1.0      # spec: +-1 px, for MEASURED GEOMETRY only (outer box, part rects)
# Declared values (colours, paddings, radius, shadows, font size/weight,
# opacity) are compared exactly: they carry no sampling noise (spike T1/T2).
DECLARED_LENGTHS = ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
                    "borderTopLeftRadius", "fontSize")


def _row(metric, browser, qt, passed, detail="", na=False):
    return {"metric": metric, "browser": str(browser), "qt": str(qt),
            "pass": bool(passed), "detail": detail, "na": na}


def _colour_equal(a: str, b: str) -> bool:
    ca, cb = parse_colour(a), parse_colour(b)
    if ca[3] == 0 and cb[3] == 0:
        return True  # fully transparent: the channels paint nothing
    return ca == cb


def _declared_equal(a: str | None, b: str | None) -> bool:
    """Exact comparison of a declared value of unknown kind.

    Colours exactly (``_colour_equal``), lengths to 0.001 px, anything else as
    text. A value missing on either side is never equal.
    """
    if a is None or b is None:
        return False
    if is_colour(a) and is_colour(b):
        return _colour_equal(a, b)
    try:
        return round(parse_px(a), 3) == round(parse_px(b), 3)
    except ValueError:
        pass
    try:
        return round(float(a), 4) == round(float(b), 4)
    except ValueError:
        return a.strip() == b.strip()


def _declared_rows(label: str, bst: dict, qst: dict, props) -> list[dict]:
    return [_row(f"{label}declared {p}", bst.get(p), qst.get(p),
                 _declared_equal(bst.get(p), qst.get(p)), "exact") for p in props]


def _measured_rows(label: str, bst: dict, qst: dict, props) -> list[dict]:
    rows = []
    for p in props:
        bv, qv = bst.get(p), qst.get(p)
        try:
            d = parse_px(qv) - parse_px(bv)
            rows.append(_row(f"{label}{p}", bv, qv, abs(d) <= PX_TOL,
                             f"measured, d={d:+.2f}px"))
        except (TypeError, ValueError, AttributeError):
            rows.append(_row(f"{label}{p}", bv, qv, False, "missing or not a length"))
    return rows


def _inside(img, point) -> bool:
    """A point ``(x, y)`` or a region ``(x0, y0, x1, y1)`` (half-open) lies in the image."""
    if len(point) == 4:
        x0, y0, x1, y1 = point
        return 0 <= x0 < x1 <= img.width and 0 <= y0 < y1 <= img.height
    x, y = point
    return 0 <= x < img.width and 0 <= y < img.height


def _sample(img, point) -> tuple:
    """The pixel at a point, or the mean colour of a region (``(x0, y0, x1, y1)``): the mean
    of a strip of text is steady where its darkest pixel is not (11 px text anti-aliases
    differently in Chromium and in Qt) and still moves when the text moves a pixel."""
    if len(point) == 4:
        x0, y0, x1, y1 = point
        arr = np.asarray(img.convert("RGB").crop((x0, y0, x1, y1)), dtype=np.float64)
        return tuple(round(float(v), 2) for v in arr.mean(axis=(0, 1)))
    return img.getpixel(point)


def _pixel_rows(b_img, q_img, bp, qp, label: str = "pixel") -> list[dict]:
    rows = []
    for name in bp:
        # A probe that falls outside either capture (e.g. a mutated layout moved the part
        # it was derived from) is a failing row, never an exception: an exception makes the
        # tier ERROR, which a mutation run cannot count as caught.
        if name not in qp or not _inside(b_img, bp[name]) or not _inside(q_img, qp[name]):
            rows.append(_row(f"{label} {name}", bp.get(name), qp.get(name), False,
                             "probe outside the capture"))
            continue
        bc, qc = _sample(b_img, bp[name]), _sample(q_img, qp[name])
        de = delta_e2000(bc, qc)
        rows.append(_row(f"{label} {name}", bc, qc, de <= DE_MAX, f"dE2000={de:.2f}"))
    return rows


RING_MIN_TRACK = 0.9     # the share of the circumference the arc leaves that must show the track
RING_ARC_TOL = 0.06      # how far the arc's share of the circumference may stray from its declared one
RING_SAMPLES = 720       # angles sampled along the circle
RING_OFFSETS = (-0.5, 0.0, 0.5)   # radial offsets (px) tried at each angle: the strongest pixel counts


def _over(bg, colour_text: str) -> np.ndarray:
    """``colour_text`` composited over the opaque ``bg``."""
    r, g, b, a = parse_colour(colour_text)
    return np.asarray(bg, dtype=np.float64) * (1 - a) + np.asarray((r, g, b), dtype=np.float64) * a


def ring_scan(img, probe) -> dict:
    """Walk the circle of ``probe`` in ``img`` and classify every angle as arc, track or missing.

    The reference colour is the pixel at the ring's centre (what lies under the track). An angle
    is *missing* when no pixel within half a pixel of the band's centre line departs from it by
    half of what the track does, an *arc* when one departs by more than half way from the
    track to the arc, and *track* otherwise. Returns the counts and the two shares:
    ``track_share`` = track / (track + missing) (the arc is not counted against the track) and
    ``arc_share`` = arc / angles read. ``n`` is 0 when the ring does not lie in the image.
    """
    rgb = np.asarray(img.convert("RGB"), dtype=np.float64)
    h, w, _ = rgb.shape
    out = {"n": 0, "track": 0, "arc": 0, "missing": 0, "track_share": 0.0, "arc_share": 0.0}
    if not (0 <= probe.cx < w and 0 <= probe.cy < h):
        return out
    bg = rgb[int(probe.cy), int(probe.cx)]
    d_track = float(np.linalg.norm(_over(bg, probe.track) - bg))
    d_arc = float(np.linalg.norm(_over(bg, probe.arc) - bg))
    if d_track <= 0 or d_arc <= d_track:
        raise ValueError(f"ring {probe.name}: over {tuple(bg)} the track ({d_track:.1f}) must "
                         f"differ from the background and the arc ({d_arc:.1f}) from the track")
    for k in range(RING_SAMPLES):
        a = 2 * np.pi * k / RING_SAMPLES
        best, seen = 0.0, False
        for off in RING_OFFSETS:
            x, y = probe.cx + (probe.radius + off) * np.cos(a), probe.cy + (probe.radius + off) * np.sin(a)
            if 0 <= x < w and 0 <= y < h:
                seen = True
                best = max(best, float(np.linalg.norm(rgb[int(y), int(x)] - bg)))
        if not seen:
            continue
        out["n"] += 1
        if best < d_track / 2:
            out["missing"] += 1
        elif best >= (d_track + d_arc) / 2:
            out["arc"] += 1
        else:
            out["track"] += 1
    covered = out["track"] + out["missing"]
    out["track_share"] = out["track"] / covered if covered else 0.0
    out["arc_share"] = out["arc"] / out["n"] if out["n"] else 0.0
    return out


def compare_rings(b_img, q_img, bprobes, qprobes, label: str = "ring") -> list[dict]:
    """Tier 2 rows for the ring probes of a capture: per side, the track colour over at least
    ``RING_MIN_TRACK`` of the circumference the arc does not cover, and the arc over its
    declared share. A side that reads nothing (the ring is outside the capture, or no probe
    was declared) fails: an empty read must never look like a pass."""
    rows = []
    bmap, qmap = {p.name: p for p in bprobes}, {p.name: p for p in qprobes}
    if not bmap and not qmap:
        return []              # the component draws no ring in this specimen
    if not bmap or not qmap:
        return [_row(f"{label} probes", len(bmap), len(qmap), False,
                     "a ring probe set is empty on a side: nothing was compared")]
    for name in sorted(set(bmap) | set(qmap)):
        if name not in bmap or name not in qmap:
            rows.append(_row(f"{label} {name}", name in bmap, name in qmap, False,
                             "the ring probe exists on one side only"))
            continue
        b, q = ring_scan(b_img, bmap[name]), ring_scan(q_img, qmap[name])
        if not b["n"] or not q["n"]:
            rows.append(_row(f"{label} {name} read", b["n"], q["n"], False,
                             "no angle of the ring lies in the capture on a side"))
            continue
        ok = b["track_share"] >= RING_MIN_TRACK and q["track_share"] >= RING_MIN_TRACK
        rows.append(_row(f"{label} {name} track", f"{b['track_share']:.3f}",
                         f"{q['track_share']:.3f}", ok,
                         f">= {RING_MIN_TRACK} of the circumference the arc leaves "
                         f"({b['track'] + b['missing']}/{q['track'] + q['missing']} angles)"))
        want = bmap[name].arc_share
        ok = (abs(b["arc_share"] - want) <= RING_ARC_TOL
              and abs(q["arc_share"] - qmap[name].arc_share) <= RING_ARC_TOL)
        rows.append(_row(f"{label} {name} arc", f"{b['arc_share']:.3f}", f"{q['arc_share']:.3f}",
                         ok, f"{want} +- {RING_ARC_TOL} of the circumference"))
    return rows


def compare_scaled(b: dict, q: dict, scales, probe_fn, ring_fn=None) -> list[dict]:
    """Pixel probes on the captures at a larger device pixel ratio (spec: small-text pixels).

    ``b['scaled']`` / ``q['scaled']`` map a scale to that side's image of the same area;
    ``probe_fn(scale, img, style) -> {name: point}`` is the component's
    ``scaled_probe_points_for``, called on each side's own image. Same DE_MAX as every other
    probe; a scale captured on one side only, or a scale with no probe at all (the browser
    side's probe set is empty, so nothing would be compared), is a failing row.
    ``ring_fn(scale, img, style) -> RingProbe`` tuple, when given, adds ``compare_rings`` rows.
    """
    rows = []
    for s in scales:
        bi, qi = b.get("scaled", {}).get(s), q.get("scaled", {}).get(s)
        if bi is None or qi is None:
            rows.append(_row(f"capture @{s}x", bi is not None, qi is not None, False,
                             "the scaled capture is missing on a side"))
            continue
        bp, qp = probe_fn(s, bi, b["style"]), probe_fn(s, qi, q["style"])
        if not bp:
            rows.append(_row(f"probes @{s}x", 0, len(qp), False,
                             "a declared scale with no probe compares nothing"))
            continue
        rows += _pixel_rows(bi, qi, bp, qp, label=f"pixel @{s}x")
        if ring_fn is not None:
            rows += compare_rings(bi, qi, ring_fn(s, bi, b["style"]), ring_fn(s, qi, q["style"]),
                                  label=f"ring @{s}x")
    return rows


def compare_static(b: dict, q: dict, probe_fn, parts: tuple[Part, ...] = (),
                   declared_extra: tuple[str, ...] = (), ring_fn=None) -> list[dict]:
    """Tier 2 metrics for one specimen x state.

    ``probe_fn(img, style) -> {name: (x, y)}`` is the component's probe points;
    ``declared_extra`` names further root properties compared exactly; ``ring_fn(img, style)``
    returns the capture's ``RingProbe`` tuple (``compare_rings`` rows), none by default.
    """
    bs, qs = b["style"], q["style"]
    rows = _pixel_rows(b["image"], q["image"], probe_fn(b["image"], bs),
                       probe_fn(q["image"], qs))
    if ring_fn is not None:
        rows += compare_rings(b["image"], q["image"], ring_fn(b["image"], bs),
                              ring_fn(q["image"], qs))
    for prop in ("backgroundColor", "color"):
        rows.append(_row(f"declared {prop}", bs[prop], qs[prop],
                         _colour_equal(bs[prop], qs[prop]), "exact"))
    # Box shadow: declared values, ignoring shadows that paint nothing (F3).
    bsh = visible_shadows(parse_box_shadow(bs["boxShadow"]))
    qsh = visible_shadows(parse_box_shadow(qs["boxShadow"]))
    rows.append(_row("box-shadow (visible, declared)", bsh, qsh, bsh == qsh, "exact"))
    for prop in DECLARED_LENGTHS:
        bv, qv = round(parse_px(bs[prop]), 3), round(parse_px(qs[prop]), 3)
        rows.append(_row(prop, bv, qv, bv == qv, f"exact, d={qv - bv:+.2f}px"))
    for dim in ("width", "height"):
        bv, qv = b["rect"][dim], q["rect"][dim]
        rows.append(_row(f"outer {dim}", bv, qv, abs(bv - qv) <= PX_TOL,
                         f"measured, d={qv - bv:+.2f}px"))
    rows.append(_row("fontWeight", bs["fontWeight"], qs["fontWeight"],
                     parse_weight(bs["fontWeight"]) == parse_weight(qs["fontWeight"]), "exact"))
    rows.append(_row("opacity", bs["opacity"], qs["opacity"],
                     round(float(bs["opacity"]), 4) == round(float(qs["opacity"]), 4), "exact"))
    rows += _declared_rows("", bs, qs, declared_extra)
    rows += compare_parts(b, q, parts)
    return rows


def apply_known(rows: list[dict], specimen: str, known) -> list[dict]:
    """``rows`` with each ``KnownDifference`` of ``specimen`` in force: its row passes when both
    sides have exactly the values of the entry, and fails otherwise (also when they have become
    equal: then the entry must go). An entry whose row does not exist adds a failing one."""
    out = [dict(r) for r in rows]
    for k in known:
        if specimen not in k.specimens:
            continue
        found = [r for r in out if r["metric"] == k.metric]
        if not found:
            out.append(_row(k.metric, k.browser, k.qt, False,
                            f"known difference #{k.issue}: no such row"))
        for r in found:
            try:
                same = [float(r[side].removesuffix("px")) for side in ("browser", "qt")] == [k.browser, k.qt]
            except ValueError:
                same = False
            r["pass"] = same
            r["detail"] = (f"known difference #{k.issue}: {k.why}" if same else
                           f"the known difference #{k.issue} is {k.browser} against {k.qt}")
    return out


# Declared part styles tier 2 compares exactly, whenever either side reports
# them (the browser driver reports every one, so the Qt side must too).
PART_DECLARED = ("color", "backgroundColor", "backgroundImage", "borderTopWidth",
                 "borderTopColor", "borderTopLeftRadius", "borderTopRightRadius", "boxShadow",
                 "opacity")


def _part_prop_equal(prop: str, bst: dict, qst: dict) -> bool:
    b, q = bst[prop], qst[prop]
    if prop == "borderTopColor":
        widths = [parse_px(s["borderTopWidth"]) for s in (bst, qst) if "borderTopWidth" in s]
        if widths and max(widths) == 0:
            return True  # a zero-width border paints nothing
        return _colour_equal(b, q)
    if prop in ("color", "backgroundColor"):
        return _colour_equal(b, q)
    if prop in ("borderTopWidth", "borderTopLeftRadius", "borderTopRightRadius"):
        if "%" in b or "%" in q:  # `border-radius: 100%` stays a percentage when computed
            return b.strip() == q.strip()
        return round(parse_px(b), 3) == round(parse_px(q), 3)
    if prop == "boxShadow":
        return visible_shadows(parse_box_shadow(b)) == visible_shadows(parse_box_shadow(q))
    if prop == "opacity":
        return round(float(b), 4) == round(float(q), 4)
    if prop == "backgroundImage":
        return re.sub(r"\s+", " ", b.strip()) == re.sub(r"\s+", " ", q.strip())
    raise KeyError(prop)


def _rel(side: dict, part: str) -> dict:
    """A part's rect relative to its specimen root."""
    r, root = side["parts"][part]["rect"], side["rect"]
    return {"x": r["x"] - root["x"], "y": r["y"] - root["y"],
            "width": r["width"], "height": r["height"]}


def compare_parts(b: dict, q: dict, parts: tuple[Part, ...]) -> list[dict]:
    """Measured part geometry (+-1 px) and declared part colours (exact).

    Icon parts: Phosphor on the Qt side, Font Awesome in the reference, so
    the glyph shape is n/a; box, colour and vertical alignment are compared.
    """
    rows = []
    for part in parts:
        n = part.name
        have_b, have_q = n in b.get("parts", {}), n in q.get("parts", {})
        if not (have_b and have_q):
            # Not rendered on either side (a ::after with content: none, a label
            # without `pointing`) is agreement; rendered on one side only fails.
            rows.append(_row(f"{n} present", have_b, have_q, have_b == have_q,
                             "absent on both sides" if have_b == have_q else ""))
            continue
        bst, qst = b["parts"][n].get("style", {}), q["parts"][n].get("style", {})
        if not part.has_rect:
            rows.append(_row(f"{n} rect", "-", "-", True,
                             "n/a: a pseudo-element has no DOM rect; its size is compared "
                             "through the part's measured properties", na=True))
            rows += _part_declared_rows(n, bst, qst)
            rows += _declared_rows(f"{n} ", bst, qst,
                                   [p for p in part.declared if p not in PART_DECLARED])
            rows += _measured_rows(f"{n} ", bst, qst, part.measured)
            continue
        rb, rq = _rel(b, n), _rel(q, n)
        for key, label in (("x", "x"), ("y", "y"), ("width", "width"), ("height", "height")):
            rows.append(_row(f"{n} {label}", rb[key], rq[key],
                             abs(rb[key] - rq[key]) <= PX_TOL, "measured"))
        if part.kind == "icon":
            bc = rb["y"] + rb["height"] / 2 - b["rect"]["height"] / 2
            qc = rq["y"] + rq["height"] / 2 - q["rect"]["height"] / 2
            rows.append(_row(f"{n} vertical centre", round(bc, 2), round(qc, 2),
                             abs(bc - qc) <= PX_TOL, "offset from root centre, measured"))
        rows += _part_declared_rows(n, bst, qst)
        rows += _declared_rows(f"{n} ", bst, qst,
                               [p for p in part.declared if p not in PART_DECLARED])
        rows += _measured_rows(f"{n} ", bst, qst, part.measured)
        if part.kind == "icon":
            ref_set, qt_set, why = part.shape_na
            rows.append(_row(f"{n} glyph shape", ref_set, qt_set, True, f"n/a: {why}", na=True))
    return rows


def _part_declared_rows(n: str, bst: dict, qst: dict) -> list[dict]:
    """PART_DECLARED, exact, whenever either side reports the property."""
    rows = []
    for prop in PART_DECLARED:
        if prop in bst or prop in qst:
            both = prop in bst and prop in qst
            rows.append(_row(f"{n} declared {prop}", bst.get(prop), qst.get(prop),
                             both and _part_prop_equal(prop, bst, qst), "exact"))
    return rows


def icon_rects(side: dict, parts: tuple[Part, ...], outset: int = 0) -> list[dict]:
    """Icon part rects in the side's image coordinates (for masking).

    ``outset``: the image extends that many px beyond the root on each side.
    """
    out = []
    for p in parts:
        if p.kind == "icon" and p.name in side.get("parts", {}):
            r = _rel(side, p.name)
            out.append({**r, "x": r["x"] + outset, "y": r["y"] + outset})
    return out


def mask_rects(img: Image.Image, rects: list[dict], fill=(128, 128, 128)) -> Image.Image:
    """Copy of img with each rect filled (icons are masked out of pixel diffs)."""
    out = img.copy()
    for r in rects:
        x, y = int(r["x"]), int(r["y"])
        out.paste(fill, (x, y, x + int(round(r["width"])), y + int(round(r["height"]))))
    return out


def ssim(a: Image.Image, b: Image.Image) -> float:
    """Advisory whole-image SSIM (grey, 7x7 uniform windows, common area)."""
    w, h = min(a.width, b.width), min(a.height, b.height)
    x = np.asarray(a.convert("L").crop((0, 0, w, h)), dtype=np.float64)
    y = np.asarray(b.convert("L").crop((0, 0, w, h)), dtype=np.float64)
    k = 7
    if w < k or h < k:
        return float("nan")
    from numpy.lib.stride_tricks import sliding_window_view as win
    xw, yw = win(x, (k, k)), win(y, (k, k))
    mx, my = xw.mean(axis=(-1, -2)), yw.mean(axis=(-1, -2))
    vx, vy = xw.var(axis=(-1, -2)), yw.var(axis=(-1, -2))
    cov = ((xw - mx[..., None, None]) * (yw - my[..., None, None])).mean(axis=(-1, -2))
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    s = ((2 * mx * my + c1) * (2 * cov + c2)) / ((mx ** 2 + my ** 2 + c1) * (vx + vy + c2))
    return float(s.mean())


def diff_image(a: Image.Image, b: Image.Image) -> Image.Image:
    """Heat-map of |a-b| on the union canvas (missing area shows as magenta)."""
    w, h = max(a.width, b.width), max(a.height, b.height)
    ca = Image.new("RGB", (w, h), (255, 0, 255))
    cb = Image.new("RGB", (w, h), (255, 0, 255))
    ca.paste(a, (0, 0))
    cb.paste(b, (0, 0))
    d = np.abs(np.asarray(ca, dtype=np.int16) - np.asarray(cb, dtype=np.int16)).max(axis=2)
    d = np.clip(d * 4, 0, 255).astype(np.uint8)
    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[..., 0] = 255  # white = identical, red = differs
    out[..., 1] = 255 - d
    out[..., 2] = 255 - d
    return Image.fromarray(out)


# -- Tier 3 -----------------------------------------------------------------

def browser_transitions(style: dict) -> dict[str, dict]:
    props = split_top_level(style["transitionProperty"])
    n = len(props)

    def expand(key):
        vals = split_top_level(style[key])
        return [vals[i % len(vals)] for i in range(n)]

    durs, eas, dels = (expand(k) for k in ("transitionDuration", "transitionTimingFunction",
                                           "transitionDelay"))
    # `transition: all 0s` (the initial value) animates nothing: a zero
    # duration with a zero delay is no transition, on either side.
    return {p: {"duration_ms": parse_ms(d), "delay_ms": parse_ms(dl),
                "bezier": tuple(round(v, 4) for v in parse_easing(e)), "css": e}
            for p, d, e, dl in zip(props, durs, eas, dels)
            if parse_ms(d) != 0 or parse_ms(dl) != 0}


def qt_transitions(declared: list[dict]) -> dict[str, dict]:
    return {d["property"]: {"duration_ms": d["duration_ms"], "delay_ms": d["delay_ms"],
                            "bezier": tuple(round(v, 4) for v in d["bezier"]) if d["bezier"] else None,
                            "css": d["easing_type"]}
            for d in declared}


def compare_declared_timing(b_style: dict, q_declared: list[dict]) -> list[dict]:
    bt, qt = browser_transitions(b_style), qt_transitions(q_declared)
    rows = [_row("animated property set", sorted(bt), sorted(qt), set(bt) == set(qt))]
    for p in sorted(set(bt) | set(qt)):
        if p not in bt or p not in qt:
            continue
        for key in ("duration_ms", "delay_ms", "bezier"):
            rows.append(_row(f"{p} {key}", bt[p][key], qt[p][key], bt[p][key] == qt[p][key]))
    return rows


FRAME_ALPHA_TOL = 0.01
# Interpolated lengths: both sides evaluate the same bezier at the same time,
# so only float noise and Chromium's LayoutUnit (1/64 px) separate them.
FRAME_PX_TOL = 0.25


def _qt_colour(v: str) -> tuple[int, int, int, float]:
    """A Qt frame colour: '#AARRGGBB' (QColor HexArgb) or CSS rgb()/rgba()."""
    s = v.strip()
    if s.startswith("#") and len(s) == 9:
        a, r, g, b = (int(s[i:i + 2], 16) for i in (1, 3, 5, 7))
        return r, g, b, round(a / 255, 4)
    return parse_colour(s)


def _frame_value_row(fv: FrameValue, b: dict, q: dict) -> dict:
    label = f"interpolated {fv.name} ({fv.kind})"
    src = b["style"] if fv.part is None else b["parts"].get(fv.part, {}).get("style", {})
    bv, qv = src.get(fv.prop), q.get("values", {}).get(fv.name)
    if bv is None and qv is None and fv.part is not None:
        # The part is not rendered on this frame (e.g. ::after with
        # content: none) and Qt reports no value for it either.
        return _row(label, None, None, True, "part absent on both sides")
    if bv is None or qv is None:
        return _row(label, bv, qv, False, "missing on one side")
    if fv.kind == "px":
        bn, qn = parse_px(bv), float(qv)
        return _row(label, bn, round(qn, 3), abs(bn - qn) <= FRAME_PX_TOL, f"d={qn - bn:+.3f}px")
    bc, qc = parse_colour(bv), _qt_colour(qv)
    if fv.kind == "alpha":
        return _row(label, bc[3], round(qc[3], 3), abs(bc[3] - qc[3]) <= FRAME_ALPHA_TOL,
                    f"d={qc[3] - bc[3]:+.3f}")
    de = delta_e2000(bc[:3], qc[:3])
    ok = de <= DE_MAX and abs(bc[3] - qc[3]) <= FRAME_ALPHA_TOL
    return _row(label, bv, qv, ok, f"dE2000={de:.2f}, d alpha={qc[3] - bc[3]:+.3f}")


FRAME_CHANNEL_TOL = 1    # interpolated part colour channel, 0-255
# Interpolated part lengths: measured geometry, PX_TOL.


def _matrix(text: str) -> list[float] | None:
    # `transform: none` is the identity: a browser reports it once an animation is gone
    # and the matrix while one is held at its end, and a frame sought to 100 % (or a
    # finished animation) can be either.
    if text.strip() == "none":
        return [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    m = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", text)
    return [float(v) for v in m.group(1).split(",")] if m else None


def _interpolated_equal(bv: str, qv: str) -> tuple[bool, str]:
    mb, mq = _matrix(bv), _matrix(qv)
    if mb is not None and mq is not None:  # a 2D transform: every coefficient
        d = max(abs(x - y) for x, y in zip(mb, mq, strict=True))
        return d <= FRAME_ALPHA_TOL, f"max coefficient d={d:.3f}"
    if is_colour(bv) and is_colour(qv):
        cb, cq = parse_colour(bv), parse_colour(qv)
        ok = (all(abs(x - y) <= FRAME_CHANNEL_TOL for x, y in zip(cb[:3], cq[:3]))
              and abs(cb[3] - cq[3]) <= FRAME_ALPHA_TOL) or (cb[3] == 0 and cq[3] == 0)
        return ok, "channels +-1, alpha +-0.01"
    try:
        d = parse_px(qv) - parse_px(bv)
        return abs(d) <= PX_TOL, f"d={d:+.2f}px"
    except ValueError:
        d = float(qv) - float(bv)
        return abs(d) <= FRAME_ALPHA_TOL, f"d={d:+.3f}"


def compare_frame(b: dict, q: dict, probe_fn,
                  frame_values: tuple[FrameValue, ...] = (),
                  parts: tuple[Part, ...] = ()) -> list[dict]:
    """Tier 2 pixel probes on one animation frame, plus interpolated values.

    Both sides are probed at the reference's probe points; each declared
    ``FrameValue`` compares the browser's computed value with Qt's.
    ``q['frame_parts']`` (``qt_frame_parts``) is compared with the browser's
    computed values of the same parts; a part or property the component does
    not declare is an error (KeyError), never a silent skip. A part Qt reports
    that the browser does not render in this frame (a menu that has finished
    sliding out is `display: none`) is a failing row, not an error.
    """
    bp = probe_fn(b["image"], b["style"])
    rows = _pixel_rows(b["image"], q["image"], bp, bp)
    rows += [_frame_value_row(fv, b, q) for fv in frame_values]
    by_name = {p.name: p for p in parts}
    for name, props in sorted(q.get("frame_parts", {}).items()):
        part = by_name[name]
        for prop in props:
            if prop not in part.declared and prop not in part.measured:
                raise KeyError(f"part {name!r} does not declare {prop!r}")
        if name not in b["parts"]:
            rows.append(_row(f"{name} present in frame", False, True, False,
                             "Qt reports the part, the browser does not render it"))
            continue
        for prop, value in sorted(props.items()):
            bv = b["parts"][name]["style"][prop]
            ok, detail = _interpolated_equal(bv, value)
            rows.append(_row(f"{name} interpolated {prop}", bv, value, ok, detail))
    return rows

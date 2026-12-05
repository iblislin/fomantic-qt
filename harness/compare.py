# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Comparator for Tier 2 (static) and Tier 3 (transitions)."""

from __future__ import annotations

import numpy as np
from PIL import Image

from harness.values import (delta_e2000, parse_box_shadow, parse_colour, parse_easing,
                            parse_ms, parse_px, parse_weight, split_top_level,
                            visible_shadows)

DE_MAX = 1.0      # spec: ΔE2000 <= 1.0
PX_TOL = 1.0      # spec: lengths within ±1 px


def probe_points(img: Image.Image, padding_left: float) -> dict[str, tuple[int, int]]:
    """Part-specific probes; the text area is never sampled."""
    w, h = img.size
    return {
        "background": (max(int(padding_left // 2), 2), h // 2),
        "edge-top": (w // 2, 0),
        "edge-left": (0, h // 2),
    }


def _row(metric, browser, qt, passed, detail=""):
    return {"metric": metric, "browser": str(browser), "qt": str(qt),
            "pass": bool(passed), "detail": detail}


def compare_static(b: dict, q: dict) -> list[dict]:
    rows = []
    bs, qs = b["style"], q["style"]
    # Pixel probes (composited on the white page).
    pl = parse_px(bs["paddingLeft"])
    bp = probe_points(b["image"], pl)
    qp = probe_points(q["image"], parse_px(qs["paddingLeft"]))
    for name in bp:
        bc, qc = b["image"].getpixel(bp[name]), q["image"].getpixel(qp[name])
        de = delta_e2000(bc, qc)
        rows.append(_row(f"pixel {name}", bc, qc, de <= DE_MAX, f"ΔE2000={de:.2f}"))
    # Declared colours (text colour is never pixel-probed).
    for prop in ("backgroundColor", "color"):
        bc, qc = parse_colour(bs[prop]), parse_colour(qs[prop])
        if bc[3] == 0 and qc[3] == 0:
            ok, de = True, 0.0
        else:
            de = delta_e2000(bc, qc)
            ok = de <= DE_MAX and abs(bc[3] - qc[3]) <= 0.005
        rows.append(_row(f"declared {prop}", bs[prop], qs[prop], ok, f"ΔE2000={de:.2f}"))
    # Box shadow: declared values, ignoring shadows that paint nothing.
    bsh = visible_shadows(parse_box_shadow(bs["boxShadow"]))
    qsh = visible_shadows(parse_box_shadow(qs["boxShadow"]))
    rows.append(_row("box-shadow (visible, declared)", bsh, qsh, bsh == qsh))
    # Lengths.
    for prop in ("paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
                 "borderTopLeftRadius", "fontSize"):
        bv, qv = parse_px(bs[prop]), parse_px(qs[prop])
        tol = 0.0 if prop in ("borderTopLeftRadius", "fontSize") else PX_TOL
        rows.append(_row(prop, bv, qv, abs(bv - qv) <= tol, f"Δ={qv - bv:+.2f}px"))
    for dim in ("width", "height"):
        bv, qv = b["rect"][dim], q["rect"][dim]
        rows.append(_row(f"outer {dim}", bv, qv, abs(bv - qv) <= PX_TOL, f"Δ={qv - bv:+.2f}px"))
    rows.append(_row("fontWeight", bs["fontWeight"], qs["fontWeight"],
                     parse_weight(bs["fontWeight"]) == parse_weight(qs["fontWeight"])))
    rows.append(_row("opacity", bs["opacity"], qs["opacity"],
                     abs(float(bs["opacity"]) - float(qs["opacity"])) < 1e-6))
    return rows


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
    return {p: {"duration_ms": parse_ms(d), "delay_ms": parse_ms(dl),
                "bezier": tuple(round(v, 4) for v in parse_easing(e)), "css": e}
            for p, d, e, dl in zip(props, durs, eas, dels)}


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


def compare_frame(b: dict, q: dict) -> list[dict]:
    """Tier 2 pixel probes on one animation frame, plus interpolated colours."""
    rows = []
    pl = parse_px(b["style"]["paddingLeft"])
    bp, qp = probe_points(b["image"], pl), probe_points(q["image"], pl)
    for name in bp:
        bc, qc = b["image"].getpixel(bp[name]), q["image"].getpixel(qp[name])
        de = delta_e2000(bc, qc)
        rows.append(_row(f"pixel {name}", bc, qc, de <= DE_MAX, f"ΔE2000={de:.2f}"))
    bcol = parse_colour(b["style"]["color"])
    qv = q["values"]["color"]  # '#AARRGGBB'
    qcol = (int(qv[3:5], 16), int(qv[5:7], 16), int(qv[7:9], 16), round(int(qv[1:3], 16) / 255, 3))
    rows.append(_row("interpolated text alpha", bcol[3], qcol[3], abs(bcol[3] - qcol[3]) <= 0.01,
                     f"Δ={qcol[3] - bcol[3]:+.3f}"))
    return rows

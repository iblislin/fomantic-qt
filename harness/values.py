# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Parsing and normalising CSS-style values, plus CIEDE2000."""

from __future__ import annotations

import math
import re

# CSS easing keywords as exact cubic-bezier control points (CSS Easing L1).
EASING_KEYWORDS: dict[str, tuple[float, float, float, float]] = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
}

WEIGHT_KEYWORDS = {"normal": 400, "bold": 700}

_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"


def parse_colour(text: str) -> tuple[int, int, int, float]:
    """Return (r, g, b, alpha) with alpha rounded to 4 decimals."""
    s = text.strip().lower()
    named = {"transparent": (0, 0, 0, 0.0), "white": (255, 255, 255, 1.0),
             "black": (0, 0, 0, 1.0)}
    if s in named:
        return named[s]
    if s.startswith("#"):
        h = s[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return r, g, b, round(a, 4)
    m = re.fullmatch(r"rgba?\(([^)]*)\)", s)
    if m:
        parts = [p.strip() for p in re.split(r"[,\s/]+", m.group(1)) if p.strip()]
        r, g, b = (round(float(p)) for p in parts[:3])
        a = float(parts[3]) if len(parts) > 3 else 1.0
        return r, g, b, round(a, 4)
    raise ValueError(f"not a colour: {text!r}")


def is_colour(text: str) -> bool:
    try:
        parse_colour(text)
        return True
    except ValueError:
        return False


def parse_px(text: str, font_px: float = 14.0, root_px: float = 14.0) -> float:
    s = text.strip()
    if s in ("0", "0px"):
        return 0.0
    m = re.fullmatch(rf"({_NUM})(px|em|rem)", s)
    if not m:
        raise ValueError(f"not a length: {text!r}")
    v, unit = float(m.group(1)), m.group(2)
    return v * {"px": 1.0, "em": font_px, "rem": root_px}[unit]


def parse_ms(text: str) -> float:
    m = re.fullmatch(rf"({_NUM})(ms|s)", text.strip())
    if not m:
        raise ValueError(f"not a duration: {text!r}")
    v = float(m.group(1))
    return v * 1000.0 if m.group(2) == "s" else v


def parse_easing(text: str) -> tuple[float, float, float, float]:
    s = text.strip().lower()
    if s in EASING_KEYWORDS:
        return EASING_KEYWORDS[s]
    m = re.fullmatch(r"cubic-bezier\(([^)]*)\)", s)
    if not m:
        raise ValueError(f"not an easing: {text!r}")
    vals = tuple(float(p) for p in m.group(1).split(","))
    if len(vals) != 4:
        raise ValueError(f"not an easing: {text!r}")
    return vals  # type: ignore[return-value]


def parse_weight(text: str) -> int:
    s = text.strip().lower()
    return WEIGHT_KEYWORDS[s] if s in WEIGHT_KEYWORDS else int(float(s))


def normalise(text: str, kind: str):
    """Normalise a value of a known kind into a comparable Python value."""
    if kind == "colour":
        return parse_colour(text)
    if kind == "length":
        return round(parse_px(text), 3)
    if kind == "duration":
        return round(parse_ms(text), 3)
    if kind == "easing":
        return tuple(round(v, 4) for v in parse_easing(text))
    if kind == "weight":
        return parse_weight(text)
    if kind == "number":
        return round(float(text), 4)
    if kind == "shadow":  # a box-shadow list, every shadow in order
        return tuple(parse_box_shadow(text))
    if kind == "percent":  # `20%`, or the bare `0` of a zero percentage
        return round(float(text.strip().removesuffix("%")), 4)
    if kind == "text":  # a value compared as written (a gradient), whitespace folded
        return " ".join(text.split())
    raise ValueError(f"unknown kind {kind}")


def split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split on `sep` outside parentheses."""
    out, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == sep and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def parse_box_shadow(text: str) -> list[tuple]:
    """Parse a computed box-shadow into [(inset, x, y, blur, spread, rgba)]."""
    s = text.strip()
    if s in ("none", ""):
        return []
    shadows = []
    for part in split_top_level(s):
        inset = "inset" in part.split()
        part = part.replace("inset", " ")
        cm = re.search(r"rgba?\([^)]*\)|#[0-9a-fA-F]{3,8}|transparent", part)
        colour = parse_colour(cm.group(0)) if cm else (0, 0, 0, 1.0)
        rest = (part[:cm.start()] + part[cm.end():]) if cm else part
        lengths = [parse_px(t) for t in rest.split()]
        lengths += [0.0] * (4 - len(lengths))
        x, y, blur, spread = lengths[:4]
        shadows.append((inset, x, y, blur, spread, colour))
    return shadows


def visible_shadows(shadows: list[tuple]) -> list[tuple]:
    """Drop shadows that paint nothing (fully transparent, or zero size)."""
    out = []
    for inset, x, y, blur, spread, colour in shadows:
        if colour[3] == 0:
            continue
        if x == 0 and y == 0 and blur == 0 and spread == 0:
            continue
        out.append((inset, x, y, blur, spread, colour))
    return out


# --- CIEDE2000 -------------------------------------------------------------

def _srgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    def lin(c: float) -> float:
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(c) for c in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e2000(rgb1, rgb2) -> float:
    L1, a1, b1 = _srgb_to_lab(rgb1[:3])
    L2, a2, b2 = _srgb_to_lab(rgb2[:3])
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lbp, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2
    else:
        hbp = (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hbp - 30)) + 0.24 * math.cos(math.radians(2 * hbp))
         + 0.32 * math.cos(math.radians(3 * hbp + 6)) - 0.20 * math.cos(math.radians(4 * hbp - 63)))
    dtheta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7))
    Sl = 1 + (0.015 * (Lbp - 50) ** 2) / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                     + Rt * (dCp / Sc) * (dHp / Sh))

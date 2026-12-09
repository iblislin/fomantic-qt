# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""CSS lengths as Chromium computes them, shared by the step, breadcrumb, rail and reveal ports.

A token such as ``0.78571429rem`` or ``-0.5em`` is a float32 product (Chromium computes lengths
in single precision) that layout then stores as a LayoutUnit, a multiple of 1/64 px rounded
down.
"""

from __future__ import annotations

import math

import numpy as np

from fomantic_qt._css import px
from fomantic_qt.config import root_px   # `@emSize`, the page's font size: what a `rem` is


def lu(v: float) -> float:
    """A length as a LayoutUnit: a multiple of 1/64 px, floored (a negative -21 stays -21)."""
    return math.floor(v * 64 + 1e-6) / 64


def length(value: str, em: float | None = None, root: float | None = None) -> float:
    """A token length in px: `0`, `px`, `em` (of ``em``) or `rem` (of ``root``); both default
    to the configured root em."""
    em = root_px() if em is None else em
    root = root_px() if root is None else root
    v = value.strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return lu(float(np.float32(v[:-3]) * np.float32(root)))
    if v.endswith("em"):
        return lu(float(np.float32(v[:-2]) * np.float32(em)))
    return px(v)


def computed(value: str, em: float | None = None, root: float | None = None) -> float:
    """The same length as ``getComputedStyle`` reports it: the float32 product, which is not
    the LayoutUnit layout uses (0.6em of 14 px computes to 8.4 and is laid out as 8.390625)."""
    em = root_px() if em is None else em
    root = root_px() if root is None else root
    v = value.strip()
    if v == "0":
        return 0.0
    if v.endswith("rem"):
        return float(np.float32(v[:-3]) * np.float32(root))
    if v.endswith("em"):
        return float(np.float32(v[:-2]) * np.float32(em))
    return px(v)


def box4(value: str, em: float | None = None, root: float | None = None
         ) -> tuple[float, float, float, float]:
    """A `margin` / `padding` shorthand (1 to 4 lengths) as top, right, bottom, left."""
    v = [length(p, em, root) for p in value.split()]
    if len(v) == 1:
        return (v[0],) * 4
    if len(v) == 2:
        return v[0], v[1], v[0], v[1]
    if len(v) == 3:
        return v[0], v[1], v[2], v[1]
    return v[0], v[1], v[2], v[3]

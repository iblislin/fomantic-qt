# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Repository paths shared by the harness."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "reference"
FOMANTIC = REFERENCE / "node_modules" / "fomantic-ui"
LESSC = REFERENCE / "node_modules" / "less" / "bin" / "lessc"
GALLERY_DIR = REFERENCE / "gallery"
SCENARIOS = ROOT / "scenarios"
FONTS = ROOT / "fomantic_qt" / "assets" / "fonts" / "lato"
COVERAGE = ROOT / "coverage.yaml"
DEVIATIONS = ROOT / "deviations.yaml"
REPORT = ROOT / "report"


def pinned_version() -> str:
    return (REFERENCE / "VERSION").read_text().strip()

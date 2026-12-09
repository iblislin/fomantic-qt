# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""fomantic-qt: an unofficial one-to-one port of Fomantic-UI to Qt Widgets.

Spike state: only the button element exists, as a measurement target for the
acceptance harness (see docs/acceptance-spec.md and docs/spike-report.md).
"""

__all__ = ["configure", "load_fonts"]

from fomantic_qt.config import configure
from fomantic_qt.fonts import load_fonts

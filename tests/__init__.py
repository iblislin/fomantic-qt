# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the harness's own logic: python -m unittest discover -s tests -t .

The pixel tests expect grey antialiasing of text. Many computers, and the Linux runner of GitHub, have
subpixel antialiasing: a pixel at the edge of a letter then has another colour (#117). So the tests set
grey antialiasing for their process and for each process that they start. ``tests/test_subpixel_text.py``
tests with subpixel text. ``FQT_TEST_SYSTEM_FONTS=1`` keeps the font settings of the computer.
"""

import atexit
import os
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape


def _grey_text() -> None:
    """Point fontconfig (Linux) at the grey settings, before the first application is made."""
    conf = Path(__file__).with_name("fonts_grey.conf")
    theirs = os.environ.get("FONTCONFIG_FILE")
    if theirs and Path(theirs).resolve() != conf:        # (their fonts stay, only the antialiasing changes)
        text = conf.read_text().replace("/etc/fonts/fonts.conf", escape(str(Path(theirs).resolve())))
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as made:
            made.write(text)
        atexit.register(os.unlink, made.name)
        conf = made.name
    os.environ["FONTCONFIG_FILE"] = str(conf)


if not os.environ.get("FQT_TEST_SYSTEM_FONTS"):
    _grey_text()

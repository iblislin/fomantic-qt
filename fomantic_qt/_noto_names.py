# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Which Fomantic emoji and flag names the bundled Noto assets cover.

Plain data, no Qt: ``tools/vendor_noto.py`` reads it to decide what to subset and extract, and
``fomantic_qt.emoji`` / ``fomantic_qt.flag`` read it to draw. The mapping is the one Fomantic's
own CSS makes (emoji.variables' ``@emoji-map`` and the selectors of flag.css): a name selects
the code point, or the pair of regional indicators, whose Twemoji image Fomantic would draw;
tests/test_emoji.py and tests/test_flag.py check every entry against the pinned package.
"""

# `<em data-emoji="smile">`: Fomantic name -> Unicode code point.
EMOJI: dict[str, int] = {
    "smile": 0x1F604, "heart": 0x2764, "star": 0x2B50, "warning": 0x26A0,
    "coffee": 0x2615, "sunny": 0x2600, "fire": 0x1F525, "rocket": 0x1F680,
    "umbrella": 0x2614, "zap": 0x26A1, "tm": 0x2122,
}

# `<i class="us flag">`: the flag's class names (the class list with spaces, as `united states`
# for `.united.states`) -> ISO 3166-1 alpha-2 code.
FLAG_CLASSES: dict[str, str] = {
    "us": "us", "united states": "us",
    "tw": "tw", "taiwan": "tw",
    "jp": "jp", "japan": "jp",
    "de": "de", "germany": "de",
    "fr": "fr", "france": "fr",
    "gb": "gb", "united kingdom": "gb", "uk": "gb",
    "kr": "kr", "south korea": "kr",
    "cn": "cn", "china": "cn",
    "br": "br", "brazil": "br",
    "ca": "ca", "canada": "ca",
}
FLAG_CODES: tuple[str, ...] = tuple(dict.fromkeys(FLAG_CLASSES.values()))


def twemoji_flag_file(code: str) -> str:
    """The Twemoji file stem Fomantic names for a country code: its two regional indicator
    letters, `us` -> `1f1fa-1f1f8`."""
    return "-".join(f"{0x1F1E6 + ord(c) - ord('a'):x}" for c in code)

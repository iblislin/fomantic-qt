# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""Fail if a built distribution's long description still has a relative link or image.

    python tools/check_dist_description.py [DIST_DIR]      # default: dist

PyPI renders the description (README.md) on a page of its own, where ``docs/api.md`` points
nowhere and ``docs/images/quickstart.png`` is a broken image. ``pyproject.toml`` rewrites them to
absolute, tag-pinned GitHub URLs at build time (hatch-fancy-pypi-readme); this reads the
``METADATA`` of every wheel and the ``PKG-INFO`` of every sdist in DIST_DIR and exits 1 if one is
left, or if DIST_DIR holds no distribution at all. Standard library only.
"""

from __future__ import annotations

import email
import re
import sys
import tarfile
import zipfile
from pathlib import Path

# A target that is not an absolute URL (any scheme), a protocol-relative URL or an anchor.
_TARGET = r"(?!(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#))"
_LINK = re.compile(
    r"\]\(\s*<?" + _TARGET + r"(?P<md>[^\s)>]+)"  # [text](target) and ![alt](target)
    r"|\b(?:src|href)\s*=\s*[\"']" + _TARGET + r"(?P<html>[^\"']+)[\"']"  # <img src="...">
    r"|^[ ]{0,3}\[[^\]]+\]:\s*<?" + _TARGET + r"(?P<ref>[^\s>]+)",  # [ref]: target
    re.MULTILINE)
_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")


def relative_links(description: str) -> list[str]:
    """The relative link and image targets of a Markdown/HTML description, in order."""
    text = _INLINE_CODE.sub("", _FENCE.sub("", description))
    return [m.group("md") or m.group("html") or m.group("ref") for m in _LINK.finditer(text)]


def _description(metadata: bytes) -> str:
    return email.message_from_bytes(metadata).get_payload()


def _wheel_description(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        names = [n for n in zf.namelist() if n.endswith(".dist-info/METADATA")]
        if len(names) != 1:
            raise ValueError(f"expected one *.dist-info/METADATA, found {names}")
        return _description(zf.read(names[0]))


def _sdist_description(path: Path) -> str:
    with tarfile.open(path) as tf:
        names = [n for n in tf.getnames() if n.count("/") == 1 and n.endswith("/PKG-INFO")]
        if len(names) != 1:
            raise ValueError(f"expected one top-level PKG-INFO, found {names}")
        return _description(tf.extractfile(names[0]).read())


def check(dist_dir: Path) -> list[str]:
    """One message per problem; an empty list means every distribution is clean."""
    readers = [(path, _wheel_description) for path in sorted(dist_dir.glob("*.whl"))]
    readers += [(path, _sdist_description) for path in sorted(dist_dir.glob("*.tar.gz"))]
    if not readers:
        return [f"{dist_dir}: no wheel or sdist to check"]
    problems = []
    for path, read in readers:
        try:
            links = relative_links(read(path))
        except (ValueError, OSError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
            problems.append(f"{path.name}: cannot read the description: {error}")
            continue
        problems.extend(f"{path.name}: relative link in the description: {link}"
                        for link in links)
    return problems


def main(argv: list[str]) -> int:
    problems = check(Path(argv[1] if len(argv) > 1 else "dist"))
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print("ok: no relative link in any distribution's description")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

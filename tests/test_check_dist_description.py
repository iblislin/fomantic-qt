# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""PyPI renders README.md as the project description, where a relative link or image is broken.

``pyproject.toml`` rewrites them at build time (hatch-fancy-pypi-readme) and
``tools/check_dist_description.py`` fails CI if one is left in a built distribution (#15).
"""

import importlib.util
import re
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = None

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://github.com/iblislin/fomantic-qt/blob/v0.3.1/"
RAW = "https://raw.githubusercontent.com/iblislin/fomantic-qt/v0.3.1/"


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "check_dist_description", ROOT / "tools" / "check_dist_description.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = _load_tool()

METADATA = "Metadata-Version: 2.4\nName: fomantic-qt\nVersion: 0.3.1\n\n{}"


class RelativeLinks(unittest.TestCase):
    def test_absolute_links_and_anchors_are_not_relative(self):
        text = ("[a](https://x.org/a.md) ![b](https://x.org/b.png) [c](#top) [d](mailto:a@b.c)\n"
                '<a href="https://x.org">e</a> <img src="//cdn.x.org/f.png">\n'
                "[g]: https://x.org/g\n")
        self.assertEqual(tool.relative_links(text), [])

    def test_a_relative_markdown_link_image_html_and_reference_are_found(self):
        text = ("[api](docs/api.md) ![shot](docs/images/q.png)\n"
                '<img src="docs/images/q.png" width="360"> <a href="LICENSE">l</a>\n'
                "[ref]: ./docs/harness.md\n")
        self.assertEqual(tool.relative_links(text),
                         ["docs/api.md", "docs/images/q.png", "docs/images/q.png", "LICENSE",
                          "./docs/harness.md"])

    def test_a_badge_wrapped_in_a_relative_link_is_found(self):
        text = "[![License](https://img.shields.io/pypi/l/x)](LICENSE)"
        self.assertEqual(tool.relative_links(text), ["LICENSE"])

    def test_a_link_in_a_code_block_is_not_a_link(self):
        text = "```\nprint(a[0](1))\n[x](docs/api.md)\n```\n"
        self.assertEqual(tool.relative_links(text), [])


class Distributions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dist = Path(self._tmp.name)

    def _wheel(self, description):
        with zipfile.ZipFile(self.dist / "fomantic_qt-0.3.1-py3-none-any.whl", "w") as zf:
            zf.writestr("fomantic_qt-0.3.1.dist-info/METADATA", METADATA.format(description))

    def _sdist(self, description):
        source = self.dist / "PKG-INFO"
        source.write_text(METADATA.format(description), encoding="utf-8")
        with tarfile.open(self.dist / "fomantic_qt-0.3.1.tar.gz", "w:gz") as tf:
            tf.add(source, arcname="fomantic_qt-0.3.1/PKG-INFO")
        source.unlink()

    def test_clean_distributions_pass(self):
        self._wheel("[api](" + BASE + "docs/api.md)\n")
        self._sdist("[api](" + BASE + "docs/api.md)\n")
        self.assertEqual(tool.check(self.dist), [])

    def test_a_relative_link_in_the_wheel_or_the_sdist_fails(self):
        self._wheel("[api](docs/api.md)\n")
        self._sdist("![shot](docs/images/q.png)\n")
        problems = tool.check(self.dist)
        self.assertEqual(len(problems), 2)
        self.assertIn("docs/api.md", problems[0])
        self.assertIn("docs/images/q.png", problems[1])

    def test_no_distribution_is_an_error_not_a_pass(self):
        self.assertEqual(len(tool.check(self.dist)), 1)


@unittest.skipIf(tomllib is None, "tomllib needs Python 3.11 (CI builds on 3.12)")
class ReadmeRewrite(unittest.TestCase):
    """The substitutions of pyproject.toml, applied to the real README.md as the build does."""

    @classmethod
    def setUpClass(cls):
        with open(ROOT / "pyproject.toml", "rb") as f:
            config = tomllib.load(f)
        hook = config["tool"]["hatch"]["metadata"]["hooks"]["fancy-pypi-readme"]
        text = "".join((ROOT / fragment["path"]).read_text(encoding="utf-8")
                       for fragment in hook["fragments"])
        for sub in hook["substitutions"]:
            text = re.sub(sub["pattern"], sub["replacement"], text)
        cls.config = config
        cls.text = text.replace("$HFPR_VERSION", "0.3.1")

    def test_the_readme_keeps_its_relative_links_for_github(self):
        self.assertTrue(tool.relative_links((ROOT / "README.md").read_text(encoding="utf-8")))

    def test_no_relative_link_is_left(self):
        self.assertEqual(tool.relative_links(self.text), [])

    def test_files_are_blob_links_pinned_to_the_release_tag(self):
        for target in ("docs/api.md", "docs/harness.md", "docs/acceptance-spec.md",
                       "docs/spike-report.md", "docs/releasing.md", "docs/testing.md",
                       "examples/quickstart.py",
                       "LICENSE"):
            self.assertIn("](" + BASE + target + ")", self.text)

    def test_the_screenshot_is_a_raw_link_pinned_to_the_release_tag(self):
        self.assertIn('<img src="' + RAW + 'docs/images/quickstart.png"', self.text)

    def test_the_absolute_links_are_untouched(self):
        self.assertIn("(https://pypi.org/project/fomantic-qt/)", self.text)
        self.assertIn("(https://img.shields.io/pypi/v/fomantic-qt)", self.text)

    def test_the_sidebar_links_documentation_and_changelog(self):
        urls = self.config["project"]["urls"]
        self.assertEqual(urls["Documentation"],
                         "https://github.com/iblislin/fomantic-qt/blob/main/docs/api.md")
        self.assertEqual(urls["Changelog"],
                         "https://github.com/iblislin/fomantic-qt/blob/main/CHANGELOG.md")


if __name__ == "__main__":
    unittest.main()

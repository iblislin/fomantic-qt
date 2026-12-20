# Copyright 2026 Iblis Lin <iblis@apache.org>
# SPDX-License-Identifier: Apache-2.0
"""The milestone gate of a release: tools/release_milestone.py and its place in publish.yml."""

import importlib.util
import json
import unittest
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:
    yaml = None

ROOT = Path(__file__).resolve().parent.parent


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "release_milestone", ROOT / "tools" / "release_milestone.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = _load_tool()

REPO = "owner/name"
MILESTONES = [
    {"number": 1, "title": "0.7.0", "state": "closed", "html_url": "https://example/m/1"},
    {"number": 2, "title": "0.8.0", "state": "open", "html_url": "https://example/m/2"},
    {"number": 3, "title": "0.8.1", "state": "open", "html_url": "https://example/m/3"},
]
ISSUES = {2: [{"number": 30, "title": "first"}, {"number": 28, "title": "100% done\nsecond"}],
          3: []}


class FakeGh:
    """Stands in for ``gh api``: answers from the tables above and records every call."""

    def __init__(self, milestones=MILESTONES, issues=ISSUES):
        self.milestones = milestones
        self.issues = issues
        self.calls = []

    def __call__(self, *args):
        self.calls.append(args)
        endpoint = next(a for a in args if a.startswith("repos/"))
        if "--method" in args:
            return ""
        if endpoint.startswith(f"repos/{REPO}/milestones?"):
            assert "state=all" in endpoint and "--paginate" in args
            return "".join(json.dumps(m) + "\n" for m in self.milestones)
        number = int(endpoint.split("milestone=")[1].split("&")[0])
        assert "state=open" in endpoint and "--paginate" in args
        return "".join(json.dumps(i) + "\n" for i in self.issues[number])

    def writes(self):
        return [c for c in self.calls if "--method" in c]


def run(function, tag, gh=None, **kwargs):
    gh = gh or FakeGh()
    lines = []
    status = function(REPO, tag, gh=gh, out=lines.append, **kwargs)
    return status, lines, gh


class VersionFromTag(unittest.TestCase):
    def test_strips_the_v(self):
        self.assertEqual(tool.version_from_tag("v0.8.0"), "0.8.0")
        self.assertEqual(tool.version_from_tag("v0.8.0-rc.1"), "0.8.0-rc.1")

    def test_rejects_another_form(self):
        for tag in ("0.8.0", "v", "", "win-v0.8.0"):
            with self.assertRaises(ValueError, msg=tag):
                tool.version_from_tag(tag)

    def test_prerelease_has_a_hyphen(self):
        self.assertTrue(tool.is_prerelease("0.8.0-rc.1"))
        self.assertFalse(tool.is_prerelease("0.8.0"))


class Check(unittest.TestCase):
    def test_open_issues_fail_and_are_listed(self):
        status, lines, _ = run(tool.check, "v0.8.0")
        self.assertEqual(status, 1)
        self.assertTrue(lines[0].startswith("::error::Milestone 0.8.0 has 2 open issues."))
        self.assertIn("https://example/m/2", lines[0])
        self.assertEqual(lines[1], "::error::#30 first")
        # A newline or a percent sign in a title cannot end or change the annotation.
        self.assertEqual(lines[2], "::error::#28 100%25 done%0Asecond")
        self.assertEqual(len(lines), 3)

    def test_one_open_issue_is_singular(self):
        gh = FakeGh(issues={2: [{"number": 5, "title": "x"}], 3: []})
        _, lines, _ = run(tool.check, "v0.8.0", gh)
        self.assertIn("has 1 open issue.", lines[0])

    def test_no_open_issue_passes(self):
        status, lines, _ = run(tool.check, "v0.8.1")
        self.assertEqual(status, 0)
        self.assertFalse(any(line.startswith("::error::") for line in lines))

    def test_a_closed_milestone_without_open_issues_passes(self):
        gh = FakeGh(issues={1: [], 2: [], 3: []})
        status, _, _ = run(tool.check, "v0.7.0", gh)
        self.assertEqual(status, 0)

    def test_a_missing_milestone_warns_and_passes(self):
        status, lines, _ = run(tool.check, "v9.9.9")
        self.assertEqual(status, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("::warning::No milestone is named 9.9.9"))

    def test_a_prerelease_skips_the_gate(self):
        status, lines, gh = run(tool.check, "v0.8.0-rc.1")
        self.assertEqual(status, 0)
        self.assertTrue(lines[0].startswith("::notice::"))
        self.assertEqual(gh.calls, [])

    def test_title_must_equal_the_version(self):
        # "0.8" is not "0.8.0": no prefix match.
        status, lines, _ = run(tool.check, "v0.8")
        self.assertEqual(status, 0)
        self.assertTrue(lines[0].startswith("::warning::"))


class Close(unittest.TestCase):
    def test_closes_an_open_milestone(self):
        status, _, gh = run(tool.close, "v0.8.1")
        self.assertEqual(status, 0)
        self.assertEqual(gh.writes(), [
            ("--method", "PATCH", f"repos/{REPO}/milestones/3", "-f", "state=closed")])

    def test_a_closed_milestone_is_left_alone(self):
        status, lines, gh = run(tool.close, "v0.7.0")
        self.assertEqual(status, 0)
        self.assertEqual(gh.writes(), [])
        self.assertIn("already closed", lines[0])

    def test_a_missing_milestone_is_left_alone(self):
        status, _, gh = run(tool.close, "v9.9.9")
        self.assertEqual(status, 0)
        self.assertEqual(gh.writes(), [])

    def test_a_prerelease_is_left_alone(self):
        status, _, gh = run(tool.close, "v0.8.1-rc.1")
        self.assertEqual(status, 0)
        self.assertEqual(gh.calls, [])

    def test_dry_run_changes_nothing(self):
        status, lines, gh = run(tool.close, "v0.8.1", dry_run=True)
        self.assertEqual(status, 0)
        self.assertEqual(gh.writes(), [])
        self.assertTrue(lines[0].startswith("Dry run:"))


@unittest.skipIf(yaml is None, "PyYAML is not installed")
class PublishWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = yaml.safe_load(
            (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8"))["jobs"]

    @staticmethod
    def needs(job):
        needs = job.get("needs", [])
        return {needs} if isinstance(needs, str) else set(needs)

    def test_the_gate_runs_the_script_and_reads_issues(self):
        gate = self.jobs["milestone-gate"]
        self.assertEqual(gate["permissions"].get("issues"), "read")
        self.assertNotIn("needs", gate)
        runs = [step.get("run", "") for step in gate["steps"]]
        self.assertTrue(any("tools/release_milestone.py check" in r for r in runs))

    def test_the_build_waits_for_the_gate(self):
        self.assertIn("milestone-gate", self.needs(self.jobs["build"]))

    def test_the_close_job_is_the_last_and_needs_success(self):
        close = self.jobs["milestone-close"]
        others = set(self.jobs) - {"milestone-close"}
        self.assertEqual(self.needs(close), others)
        self.assertEqual(close["if"], "success()")
        self.assertEqual(close["permissions"].get("issues"), "write")
        runs = [step.get("run", "") for step in close["steps"]]
        self.assertTrue(any("tools/release_milestone.py close" in r for r in runs))

    def test_only_the_close_job_can_write_issues(self):
        for name, job in self.jobs.items():
            if name != "milestone-close":
                self.assertNotEqual(job.get("permissions", {}).get("issues"), "write", name)


if __name__ == "__main__":
    unittest.main()

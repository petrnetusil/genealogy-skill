"""Unit tests for tools/new_project.py — --sample, symlink escape guard (#193), WebFetch matcher, v0.1.0 upgrade."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import SKILL, load_tool

np = load_tool("new_project")


def run_new_project(project_dir, *args):
    return subprocess.run(
        [sys.executable, "-I", "-X", "utf8", os.path.join(SKILL, "tools", "new_project.py"), project_dir, *args],
        capture_output=True, text=True, timeout=60,
    )


class TestNewProject(unittest.TestCase):
    def test_matcher_includes_webfetch(self):
        self.assertIn("WebFetch", np.MATCHER)
        for tool in ("Bash", "PowerShell", "Monitor", "WebFetch"):
            self.assertIn(tool, np.MATCHER.split("|"))

    def test_sample_project_creation_and_guard_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, "sample_proj")
            r = run_new_project(proj, "--sample", "--guard")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel in (
                "data/people.py",
                "data/records.json",
                "data/website.json",
                ".skill_version",
                ".skill_template/tools/polite.py",
                ".claude/settings.json",
                "CLAUDE.md",
            ):
                self.assertTrue(os.path.isfile(os.path.join(proj, rel)), rel)
            for d in ("crops", "sources", "documents", "work"):
                self.assertTrue(os.path.isdir(os.path.join(proj, d)), d)

            cfg = json.load(open(os.path.join(proj, ".claude", "settings.json"), encoding="utf-8"))
            pre = cfg["hooks"]["PreToolUse"]
            self.assertTrue(any("WebFetch" in h.get("matcher", "") for h in pre), pre)

    def test_symlink_escape_guards_193(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = os.path.join(tmp, "outside")
            os.makedirs(outside)
            secret = os.path.join(outside, "secret.txt")
            with open(secret, "w", encoding="utf-8") as f:
                f.write("untouched\n")

            proj = os.path.join(tmp, "proj")
            os.makedirs(proj)

            # .claude as symlink outside project: settings() and launch.json must not write into outside/
            claude_link = os.path.join(proj, ".claude")
            try:
                os.symlink(outside, claude_link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not permitted in this environment")

            # Also point .skill_version and CLAUDE.md at secret via symlink
            ver_link = os.path.join(proj, ".skill_version")
            claude_md_link = os.path.join(proj, "CLAUDE.md")
            os.symlink(secret, ver_link)
            os.symlink(secret, claude_md_link)

            r = run_new_project(proj, "--guard")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(open(secret, encoding="utf-8").read(), "untouched\n")
            self.assertEqual(os.listdir(outside), ["secret.txt"])
            self.assertIn("WARNING", r.stdout)

    def test_v010_legacy_upgrade_updates_matcher_and_preserves_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = os.path.join(tmp, "v010_proj")
            os.makedirs(os.path.join(proj, "data"))
            os.makedirs(os.path.join(proj, "tools"))
            os.makedirs(os.path.join(proj, "web", "src"))
            os.makedirs(os.path.join(proj, ".claude"))

            with open(os.path.join(proj, ".skill_version"), "w", encoding="utf-8") as f:
                f.write("0.1.0\n")
            with open(os.path.join(proj, "data", "people.py"), "w", encoding="utf-8") as f:
                f.write("P = {1: {'n': 'Jan Novak', 'st': 'doc', 'f': []}}\n")
            with open(os.path.join(proj, "tools", "check.py"), "w", encoding="utf-8") as f:
                f.write("# custom v0.1.0 edit\n")
            with open(os.path.join(proj, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "hooks": {
                        "PreToolUse": [{
                            "matcher": "Bash|PowerShell|Monitor",
                            "hooks": [{"type": "command", "command": "old", "timeout": 10}],
                        }],
                    },
                }, f)

            # Note: fake/legacy project has no .skill_template/ (matches v0.1.0 before .skill_template existed, or upgrades matcher)
            r = run_new_project(proj)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            skill_ver = open(os.path.join(SKILL, "VERSION"), encoding="utf-8").read().strip()
            self.assertEqual(open(os.path.join(proj, ".skill_version"), encoding="utf-8").read().strip(), skill_ver)
            self.assertIn("Jan Novak", open(os.path.join(proj, "data", "people.py"), encoding="utf-8").read())
            self.assertTrue(os.path.isdir(os.path.join(proj, ".skill_template")))

            # Update existing net_guard.py hook matcher to include WebFetch
            with open(os.path.join(proj, ".claude", "settings.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "hooks": {
                        "PreToolUse": [{
                            "matcher": "Bash|PowerShell|Monitor",
                            "hooks": [{"type": "command", "command": "python3 -I -c \"tools/net_guard.py\"", "timeout": 10}],
                        }],
                    },
                }, f)
            r2 = run_new_project(proj)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            cfg = json.load(open(os.path.join(proj, ".claude", "settings.json"), encoding="utf-8"))
            self.assertEqual(cfg["hooks"]["PreToolUse"][0]["matcher"], np.MATCHER)


if __name__ == "__main__":
    unittest.main()

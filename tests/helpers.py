"""Shared test helpers: temporary synthetic project fixture and isolated tool loader.

Tests never read or modify real user data — each test builds a minimal deterministic
synthetic dataset in a temporary directory and loads a fresh isolated module copy from
`skills/genealogy/tools/` so path overrides (`ROOT`, `DATA`, etc.) do not leak.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(REPO, "skills", "genealogy")
TOOLS = os.path.join(SKILL, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)


def load_tool(name):
    """Load `skills/genealogy/tools/<name>.py` as a fresh module so path overrides stay isolated."""
    path = os.path.join(TOOLS, f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"{name}_test_{id(object())}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SyntheticData:
    """Context manager creating a temporary project directory with `data/` (cleaned up on exit).

    Usage:
        with SyntheticData() as d:
            d.file("data/records.json", [...])
            d.people({1: {"n": "Jan Novak", "st": "doc", "f": []}})
    """

    def __enter__(self):
        self.root = tempfile.mkdtemp(prefix="genealogy_test_")
        os.makedirs(os.path.join(self.root, "data"))
        return self

    def __exit__(self, *args):
        shutil.rmtree(self.root, ignore_errors=True)

    @property
    def data(self):
        return os.path.join(self.root, "data")

    def file(self, rel, content):
        """Write text or JSON-serializable content to a path relative to `self.root`."""
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=1))
        return path

    def people(self, P, SAME=None, SIDE=None, LINES=None, ISSUES=None, HYPOTHESES=None):
        """Write `data/people.py` from Python dicts/lists."""
        lines = [
            f"P = {P!r}",
            f"SAME = {SAME or {}!r}",
            f"SIDE = {SIDE or []!r}",
        ]
        if LINES is not None:
            lines.append(f"LINES = {LINES!r}")
        if ISSUES is not None:
            lines.append(f"ISSUES = {ISSUES!r}")
        if HYPOTHESES is not None:
            lines.append(f"HYPOTHESES = {HYPOTHESES!r}")
        return self.file("data/people.py", "\n".join(lines) + "\n")

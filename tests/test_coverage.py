"""Meta-test enforcing that every check module in skills/genealogy/tools/ has a test file with >= 2 tests."""
import ast
import glob
import os
import unittest

from helpers import REPO, TOOLS

TESTS_DIR = os.path.join(REPO, "tests")
CHECK_TEST_MAP = {
    "check": "test_check_rules.py",
    "polite": "test_polite.py",
}


def check_modules():
    """Return sorted module names for every `*_checks.py`, `*_check.py`, plus `check` and `polite`."""
    names = set(CHECK_TEST_MAP)
    for path in glob.glob(os.path.join(TOOLS, "*.py")):
        base = os.path.basename(path)[:-3]
        if base.endswith("_checks") or base.endswith("_check"):
            names.add(base)
    return sorted(names)


def test_file_for(module_name):
    if module_name in CHECK_TEST_MAP:
        candidate = os.path.join(TESTS_DIR, CHECK_TEST_MAP[module_name])
        if os.path.exists(candidate):
            return candidate
    return os.path.join(TESTS_DIR, f"test_{module_name}.py")


def count_tests(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=path)
    return sum(1 for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"))


class TestCoverage(unittest.TestCase):
    def test_every_check_module_has_test_file(self):
        missing = [m for m in check_modules() if not os.path.exists(test_file_for(m))]
        self.assertEqual(missing, [], f"check modules missing a test file: {missing}")

    def test_every_check_test_has_at_least_two_cases(self):
        too_few = [
            m for m in check_modules()
            if os.path.exists(test_file_for(m)) and count_tests(test_file_for(m)) < 2
        ]
        self.assertEqual(too_few, [], f"check test files with fewer than 2 tests: {too_few}")

    def test_discovery_finds_expected_checks(self):
        found = set(check_modules())
        for expected in ("check", "polite", "crop_checks", "evidence_check", "fact_checks", "family_checks", "text_checks"):
            self.assertIn(expected, found)


if __name__ == "__main__":
    unittest.main()

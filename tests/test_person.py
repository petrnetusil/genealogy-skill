"""Unit tests for skills/genealogy/tools/person.py."""
import ast
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import TOOLS

TOOL = pathlib.Path(TOOLS) / "person.py"
SAMPLE_DICT = """# header
P = {
 2: dict(n='Peter', y='', st='fam', f=[]),
 10: dict(n='John Smith', y='* 1850', st='doc', f=['* 1850 Oakham'], r=['oakham_baptism_john_1850'], ged='@I10@', uid='ABC-1', children=['Alice']),
 40: dict(n='Joseph Smith', y='', st='doc', f=[]),
}

SIDE = [
 dict(n='Anna', k=10),
]
"""

SAMPLE_BRACE = """# brace style
P = {
 1: {'n': 'Jane Doe', 'y': '* 1980', 'st': 'fam', 'f': ['* 1980 York']},
 4: {'n': 'Thomas Doe', 'y': '1920–1990', 'st': 'doc', 'f': ['* 1920 York'], 'r': ['york_1920']},
}
"""


class TestPersonTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="genealogy_person_")
        (pathlib.Path(self.tmp) / "data").mkdir()
        self.people_file = pathlib.Path(self.tmp) / "data" / "people.py"
        self.people_file.write_text(SAMPLE_DICT, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(TOOL), *args],
            cwd=self.tmp,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def load_P(self, path=None):
        sys.path.insert(0, TOOLS)
        import data_io
        return data_io.load_people(path=str(path or self.people_file))["P"]

    def test_edit_preserves_other_lines_and_unknown_fields(self):
        r = self.run_cli("10", "f+=× 1875 Oakham, Mary", "occ=blacksmith", "ss+=Parish register")
        self.assertEqual(r.returncode, 0, r.stderr)
        p10 = self.load_P()[10]
        self.assertEqual(p10["f"], ["* 1850 Oakham", "× 1875 Oakham, Mary"])
        self.assertEqual(p10["occ"], "blacksmith")
        self.assertEqual(p10["summary_sources"], ["Parish register"])
        # Unknown fields preserved
        self.assertEqual(p10["ged"], "@I10@")
        self.assertEqual(p10["uid"], "ABC-1")
        self.assertEqual(p10["children"], ["Alice"])
        # Other lines untouched
        lines = self.people_file.read_text(encoding="utf-8").split("\n")
        orig = SAMPLE_DICT.split("\n")
        self.assertEqual([x for x in lines if not x.startswith(" 10:")], [x for x in orig if not x.startswith(" 10:")])

    def test_preserves_brace_style(self):
        self.people_file.write_text(SAMPLE_BRACE, encoding="utf-8")
        r = self.run_cli("4", "occ=miller", "f+=miller in York")
        self.assertEqual(r.returncode, 0, r.stderr)
        line4 = [l for l in self.people_file.read_text(encoding="utf-8").splitlines() if l.startswith(" 4:")][0]
        self.assertIn("4: {", line4)
        self.assertNotIn("dict(", line4)
        self.assertEqual(self.load_P()[4]["occ"], "miller")

    def test_r_add_remove_and_ss_add_remove(self):
        r1 = self.run_cli("10", "r+=oakham_marriage_1875", "ss+=Census 1880")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(self.load_P()[10]["r"], ["oakham_baptism_john_1850", "oakham_marriage_1875"])
        self.assertEqual(self.load_P()[10]["summary_sources"], ["Census 1880"])

        r2 = self.run_cli("10", "r-=oakham_baptism_john_1850", "ss-=Census 1880")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(self.load_P()[10]["r"], ["oakham_marriage_1875"])
        self.assertNotIn("summary_sources", self.load_P()[10])

        r_bad = self.run_cli("10", "r-=nonexistent")
        self.assertNotEqual(r_bad.returncode, 0)

    def test_new_person_sorted_and_default_prob(self):
        r = self.run_cli("21", "--new", "n=Mary Smith", "st=doc", "f+=× John Smith", "r+=oakham_baptism_john_1850")
        self.assertEqual(r.returncode, 0, r.stderr)
        P = self.load_P()
        self.assertEqual(P[21], dict(n="Mary Smith", y="", st="doc", f=["× John Smith"], r=["oakham_baptism_john_1850"]))
        nums = [
            int(l.split(":")[0]) for l in self.people_file.read_text(encoding="utf-8").splitlines()
            if l.startswith(" ") and ": dict(" in l
        ]
        self.assertEqual(nums, [2, 10, 21, 40])

        r2 = self.run_cli("99", "--new", "n=William Smith")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(self.load_P()[99]["st"], "prob")

    def test_new_in_empty_P_and_data_flag(self):
        alt = pathlib.Path(self.tmp) / "custom_people.py"
        alt.write_text("P = {}\nSAME = {}\n", encoding="utf-8")
        r = self.run_cli("--data", str(alt), "1", "--new", "n=Root Person", "no_record=family knowledge")
        self.assertEqual(r.returncode, 0, r.stderr)
        P = self.load_P(alt)
        self.assertEqual(P[1]["n"], "Root Person")
        self.assertEqual(P[1]["no_record"], "family knowledge")

    def test_missing_without_new_and_invalid_field_names(self):
        r = self.run_cli("21", "n=Mary")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--new", r.stderr)
        self.assertEqual(self.people_file.read_text(encoding="utf-8"), SAMPLE_DICT)

        for bad in ("foo-bar=1", "123=x", "class=farmer"):
            with self.subTest(arg=bad):
                rb = self.run_cli("10", bad)
                self.assertNotEqual(rb.returncode, 0)
                self.assertEqual(self.people_file.read_text(encoding="utf-8"), SAMPLE_DICT)

    def test_no_eval_or_exec_in_tool(self):
        tree = ast.parse(TOOL.read_text(encoding="utf-8"))
        calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertNotIn("eval", calls)
        self.assertNotIn("exec", calls)

    def test_atomic_write_and_help(self):
        r_help = self.run_cli("--help")
        self.assertEqual(r_help.returncode, 0, r_help.stderr)
        self.assertIn("--new", r_help.stdout)

        r = self.run_cli("10", "occ=farmer")
        self.assertEqual(r.returncode, 0, r.stderr)
        files = [p.name for p in (pathlib.Path(self.tmp) / "data").iterdir()]
        self.assertEqual(files, ["people.py"])


if __name__ == "__main__":
    unittest.main()

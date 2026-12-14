"""Offline unit tests for tools/site_variants.py (config-driven variants, filtering, leak checks, slugs)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import SKILL, SyntheticData, load_tool

sv = load_tool("site_variants")


def _page(root_dir, slug, redirect_to=None):
    os.makedirs(os.path.join(root_dir, slug))
    html = (
        f'<!doctype html><title>Redirecting to: /person/{redirect_to}/</title>'
        f'<meta http-equiv="refresh" content="2;url=/person/{redirect_to}/">'
        if redirect_to
        else "<html><body>person page</body></html>"
    )
    with open(os.path.join(root_dir, slug, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


class TestLeakAndRedirects(unittest.TestCase):
    P = {1: {"n": "Mary Smith", "y": "1950"}, 2: {"n": "Charles Smith", "y": "1925–2020"}}
    PEOPLE = {
        "mary-smith-1950": {"name": "Mary Smith", "y": "1950"},
        "charles-smith-1925": {"name": "Charles Smith", "y": "1925–2020"},
    }

    def test_valid_people_pass(self):
        self.assertIsNone(sv.check_leak(self.P, self.PEOPLE, 2))

    def test_leaked_person_detected(self):
        extra = dict(self.PEOPLE, john={"name": "John Novak", "y": "1850–1910"})
        err = sv.check_leak(self.P, extra, 3)
        self.assertTrue(err and "John Novak" in err, err)

    def test_same_name_different_years_detected(self):
        bad = dict(self.PEOPLE, charles={"name": "Charles Smith", "y": "1801–1860"})
        self.assertTrue(sv.check_leak(self.P, bad, 2))

    def test_extra_page_count_detected(self):
        self.assertTrue(sv.check_leak(self.P, self.PEOPLE, 3))

    def test_person_pages_ignores_valid_redirects(self):
        with tempfile.TemporaryDirectory() as d:
            _page(d, "john-baker-1873")
            _page(d, "anna-white-1873")
            _page(d, "john-baker", "john-baker-1873")
            self.assertEqual(sv.person_pages(d), (2, []))

    def test_person_pages_flags_redirect_outside_variant(self):
        with tempfile.TemporaryDirectory() as d:
            _page(d, "john-baker-1873")
            _page(d, "john-novak", "john-novak-1894")
            count, bad = sv.person_pages(d)
            self.assertEqual(count, 1)
            self.assertEqual(bad, ["john-novak → john-novak-1894"])


class TestFiltersAndChecks(unittest.TestCase):
    def test_filter_same_keeps_alias_not_in_P0(self):
        # Alias 16 in branch of root=2 (16 >> 3 == 2) points to canonical 8 (in P0)
        P0 = {2, 4, 8}
        res = sv.filter_same({16: 8, 24: 12}, root=2, P0=P0)
        self.assertEqual(res, {sv.new_number(16, 2): sv.new_number(8, 2)})

    def test_filter_signatures_renumbers(self):
        sigs = [
            {"img": "sig_a", "person": 4, "record": "r1", "year": 1890},
            {"img": "sig_b", "person": 6, "record": "r2", "year": 1900},
        ]
        res = sv.filter_signatures(sigs, {4}, root=2)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["img"], "sig_a")
        self.assertEqual(res[0]["person"], sv.new_number(4, 2))

    def test_filter_houses_preserves_dict_photos_and_drops_other_branch_docs(self):
        houses = [
            {
                "slug": "holice-112", "side": "father", "village": "Holice",
                "people": [4, 6], "records": ["r1", "r_other"],
                "photos": [
                    "doc_father",
                    "doc_mother",
                    {"img": "house_inline_photo", "caption": "Inline photo"},
                    {"img": "doc_mother", "caption": "Should drop (belongs to other branch doc)"},
                ],
            },
            {"slug": "other-house", "side": "mother", "village": "Other", "people": [6], "records": [], "photos": []},
        ]
        res = sv.filter_houses(
            houses, name="father", P0={2, 4}, excluded={3, 6}, recs={"r1"},
            doc_imgs={"doc_father"}, all_doc_imgs={"doc_father", "doc_mother"},
            renumber_fn=lambda k: sv.new_number(k, 2),
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["people"], [2])
        self.assertEqual(res[0]["records"], ["r1"])
        self.assertEqual(res[0]["photos"], ["doc_father", {"img": "house_inline_photo", "caption": "Inline photo"}])

    def test_filter_villages_verified_and_branch_only(self):
        with SyntheticData() as d:
            d.file("data/villages/holice.json", {"village": "Holice", "events": [{"status": "verified", "from": 1900, "title": "A"}]})
            d.file("data/villages/slatinany.json", {"village": "Slatinany", "events": [{"status": "verified", "from": 1900, "title": "B"}]})
            d.file("data/villages/other.json", {"village": "Other", "events": [{"status": "verified", "from": 1900, "title": "C"}]})
            d.file("data/villages/draft.json", {"village": "DraftTown", "events": [{"status": "draft", "from": 1900, "title": "D"}]})
            places = {"Holice": {"re": "Holice"}, "Other": {"re": "Other"}}
            P = {1: {"n": "John Novak", "f": ["* 1862 Holice no. 112"]}}
            houses = [{"village": "Slatinany", "slug": "slatinany-5"}]
            res = sv.filter_villages(os.path.join(d.root, "data", "villages"), places, P, houses)
            self.assertEqual(res, ["holice.json", "slatinany.json"])

    def test_filter_news_from_version_and_empty_marker(self):
        news = [
            {
                "version": 12, "date": "2026-12-04", "title": "Novaks and Smiths",
                "titles": {"father": "Novak updates", "mother": "Smith updates"},
                "points": [
                    {"text": "Found Novak birth.", "sites": ["father"]},
                    {"text": "Found Smith birth.", "sites": ["mother"]},
                ],
                "people": [{"k": 4, "records": ["r1"]}],
            },
            {"version": 11, "date": "2026-12-03", "title": "Map fixes", "points": [{"text": "Map fixes.", "sites": ["all"]}], "people": []},
            {"version": 9, "date": "2026-12-01", "title": "Old", "points": ["Old entry."], "people": []},
        ]
        # father with from_version=10
        res_f = sv.filter_news(news, "father", {4}, {"r1"}, root=2, foreign={"smit"}, from_version=10)
        self.assertEqual([x["version"] for x in res_f], [12, 11])
        self.assertEqual(res_f[0]["title"], "Novak updates")
        self.assertEqual(res_f[0]["points"], ["Found Novak birth."])
        self.assertEqual(res_f[0]["people"][0]["k"], sv.new_number(4, 2))
        self.assertNotIn("empty", res_f[0])

        # third variant gets empty placeholder for v12 without foreign title
        res_u = sv.filter_news(news, "uncle", {6}, set(), root=3, foreign={"nova", "smit"}, from_version=10)
        self.assertTrue(res_u[0]["empty"])
        self.assertEqual(res_u[0]["points"], [])
        self.assertNotIn("title", res_u[0])

    def test_build_gate_clean_dict_and_multi_answer(self):
        main = {"intro": "Family only.", "question": "Main?", "answer": ["A", "B"], "secret": "NO"}
        g = sv.build_gate(main, {"question": "Branch?", "answer": ["one", "two"]}, "father")
        self.assertEqual(g, {"intro": "Family only.", "question": "Branch?", "answer": ["one", "two"]})
        self.assertNotIn("secret", g)
        with self.assertRaises(ValueError):
            sv.build_gate(main, {"question": "Branch?", "answer": ["", "?!"]}, "father")

    def test_check_questions_validation(self):
        with SyntheticData() as d:
            mod = load_tool("site_variants")
            mod.DATA = d.data
            fq = {
                "callout": {"heading": "Help?", "paragraphs": ["Share photos."]},
                "sides": {"father": {"name": "Father's side", "questions": [{"title": "Q1", "text": "Plain text.", "lines": ["novaks"]}]}},
            }
            d.file("data/family_questions.json", fq)
            d.file("data/variants.json", [{"name": "father", "root": 2, "title": "Father", "gate": {"question": "Q", "answer": "a"}}])
            self.assertEqual(mod.check_questions(), [])

            # Too many questions
            fq_many = json.loads(json.dumps(fq))
            fq_many["sides"]["father"]["questions"] = [{"title": f"Q{i}", "text": "T", "lines": []} for i in range(4)]
            d.file("data/family_questions.json", fq_many)
            self.assertTrue(any("1–3 questions" in w for w in mod.check_questions()))

            # Technical jargon
            fq_jargon = json.loads(json.dumps(fq))
            fq_jargon["sides"]["father"]["questions"][0]["text"] = "Check Chrome DevTools MCP."
            d.file("data/family_questions.json", fq_jargon)
            self.assertTrue(any("technical jargon" in w for w in mod.check_questions()))

    def test_16_line_variant_lines_via_kekule(self):
        ns = {
            "LINES": {16: ("Novaks", "Blacksmiths"), 24: ("Smiths", "Millers")},
        }
        P0 = {2: {"n": "Father"}, 16: {"n": "Old Novak"}, 18: {"n": "Old Baker"}}
        lines = sv.variant_lines(ns, P0, root=2, conf={})
        # In variant rooted at 2, old_number(8, 2) == 16 -> inherits Novaks!
        self.assertEqual(lines[8], ("Novaks", "Blacksmiths"))
        # old_number(9, 2) == 17 (not in P0), old_number(9) etc.; old_number(10, 2) == 18 -> Baker
        self.assertEqual(lines[10], ("Baker", ""))


class TestBuildEndToEnd(unittest.TestCase):
    def test_build_variant_isolation_symlink_repair_and_slug_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = os.path.join(tmp, "proj")
            r = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", os.path.join(SKILL, "tools", "new_project.py"), project, "--sample"],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)

            # Configure a config-driven variant in data/variants.json
            data_dir = os.path.join(project, "data")
            with open(os.path.join(data_dir, "variants.json"), "w", encoding="utf-8") as fh:
                json.dump([
                    {
                        "name": "paternal",
                        "root": 2,
                        "title": "The Paternal Tree",
                        "gate": {"question": "Trade?", "answer": ["blacksmith", "smith"]},
                        "worker": "genealogy-paternal",
                        "from_version": 1,
                    }
                ], fh)
            # Seed a stale broken symlink to verify repair
            var_dir = os.path.join(project, "variants", "paternal")
            os.makedirs(var_dir, exist_ok=True)
            os.symlink("/nonexistent/old/path/tools", os.path.join(var_dir, "tools"))

            # Build variant
            r = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", os.path.join(project, "tools", "site_variants.py"), "paternal"],
                capture_output=True, text=True, cwd=project,
            )
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)

            # Broken symlink repaired to real project tools/
            self.assertEqual(os.readlink(os.path.join(var_dir, "tools")), os.path.join(project, "tools"))

            # Run export_web.py inside the variant with --deploy
            r2 = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", os.path.join(var_dir, "tools", "export_web.py"), "--deploy"],
                capture_output=True, text=True, cwd=var_dir,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

            # Per-worker slugs isolation + merge back to main data/slugs.json
            with open(os.path.join(var_dir, "data", "slugs.json"), encoding="utf-8") as fh:
                var_slugs = json.load(fh)
            self.assertIn("genealogy-paternal", var_slugs)
            sv.merge_variant_slugs(
                os.path.join(data_dir, "slugs.json"),
                os.path.join(var_dir, "data", "slugs.json"),
                "genealogy-paternal",
                2,
            )
            with open(os.path.join(data_dir, "slugs.json"), encoding="utf-8") as fh:
                main_slugs = json.load(fh)
            # Variant person 1 is global person 2!
            self.assertIn("2", main_slugs["genealogy-paternal"])
            self.assertEqual(main_slugs["genealogy-paternal"]["2"], var_slugs["genealogy-paternal"]["1"])


if __name__ == "__main__":
    unittest.main()

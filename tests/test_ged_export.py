"""Offline unit tests for tools/ged_export.py and tools/ged_import.py (GEDCOM 5.5.1)."""
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

from helpers import SKILL, SyntheticData, load_tool

ge = load_tool("ged_export")
gi = load_tool("ged_import")


class TestDatesAndFactParsing(unittest.TestCase):
    def test_ged_date_english_and_numeric(self):
        self.assertEqual(ge.ged_date("14 Feb 1890"), ("14 FEB 1890", True))
        self.assertEqual(ge.ged_date("14 February 1890"), ("14 FEB 1890", True))
        self.assertEqual(ge.ged_date("14. 2. 1890"), ("14 FEB 1890", True))
        self.assertEqual(ge.ged_date("about 1850"), ("ABT 1850", True))
        self.assertEqual(ge.ged_date("c. 1850"), ("ABT 1850", True))
        self.assertEqual(ge.ged_date("≈1720"), ("ABT 1720", True))
        self.assertEqual(ge.ged_date("before 1785"), ("BEF 1785", True))
        self.assertEqual(ge.ged_date("after 1920"), ("AFT 1920", True))
        self.assertEqual(ge.ged_date("between 1850 and 1855"), ("BET 1850 AND 1855", True))
        self.assertEqual(ge.ged_date("1890–1895"), ("BET 1890 AND 1895", True))
        self.assertEqual(ge.ged_date("31 Feb 1890"), ("(31 Feb 1890)", False))

    def test_parse_fact_comma_spouse_and_english_cause(self):
        places = ge.Places({
            "Holice": {"re": "Holice", "lat": 50.066, "lon": 15.986, "osm": "Holice, Pardubice, Czechia"},
        })
        b = ge.parse_fact("* 14 Feb 1890 Holice no. 112 (baptism)", places)
        self.assertEqual(b["tag"], "BIRT")
        self.assertEqual(b["date"], "14 FEB 1890")
        self.assertEqual(b["addr"], "no. 112")
        self.assertEqual(b["plac"], "Holice, Pardubice, Czechia")
        self.assertEqual(b["notes"], ["baptism"])

        d = ge.parse_fact("† 5 Mar 1960 Holice no. 112, cause: cholera, aged 70", places)
        self.assertEqual(d["tag"], "DEAT")
        self.assertEqual(d["cause"], "cholera")
        self.assertEqual(d["extra"], "aged 70")

        m = ge.parse_fact("× 10 May 1915 Holice, Mary Kucera, widow", places, partner_names=["Mary Kucera"])
        self.assertEqual(m["tag"], "MARR")
        self.assertEqual(m["plac"], "Holice, Pardubice, Czechia")
        self.assertEqual(m["extra"], "widow")
        self.assertFalse(m["unclear"])

        # Unknown place without comma before spouse -> unclear flagged, place stays empty
        m_unc = ge.parse_fact("× 1734 Nowhereville Dorota", places)
        self.assertTrue(m_unc["unclear"])
        self.assertEqual(m_unc["plac"], "")


class TestExportFeatures(unittest.TestCase):
    def _build_fixture(self, d):
        d.people(
            P={
                1: {
                    "n": "Alice and Bob Novak", "y": "* 2010", "st": "fam", "f": [], "r": [],
                    "children": [
                        {"n": "Alice Novak", "y": "* 2010", "sex": "F"},
                        {"n": "Bob Novak", "y": "* 2012", "sex": "M"},
                    ],
                },
                2: {"n": "John Novak", "y": "1940–2015", "st": "fam", "f": ["* 1940 Holice", "† 2015 Holice, cause: stroke"], "r": ["rec_recent"]},
                3: {"n": "Mary Smith", "y": "* 1945", "st": "fam", "f": ["* 1945 Holice"], "r": []},
                4: {
                    "n": "Joseph Novak", "y": "1860–1910", "st": "doc", "occ": "blacksmith",
                    "f": ["* 14 Feb 1860 Holice no. 112", "× 5 May 1885 Holice, Anna Kucera", "† 10 Jan 1910 Holice, cause: pneumonia"],
                    "r": ["rec_b4", "rec_m45"], "note": "Master smith.",
                },
                5: {"n": "Anna Kucera", "y": "1862–1915", "st": "doc", "f": ["* 1862 Holice", "† 1915 Holice"], "r": ["rec_m45"]},
                8: {"n": "Martin Novak", "y": "1830–1890", "st": "doc", "f": ["* 1830 Holice", "† 1890 Holice"], "r": []},
            },
            # SAME alias 10 (father of 5) has NO row in P — points to canonical 8!
            SAME={10: 8},
            SIDE=[{"k": 4, "n": "Peter Novak (1858–1900)", "t": "Older brother."}],
        )
        d.file("data/places.json", {"Holice": {"lat": 50.066, "lon": 15.986, "re": "Holice", "osm": "Holice, Czechia"}})
        d.file("data/volumes.json", {"vol1": {"archive": "SRA Zamrsk", "title": "Holice B, sign. 123", "portal": "ARON", "url": "https://example.org/v1"}})
        d.file("data/records.json", [
            {"key": "rec_b4", "kind": "B", "date": "14 Feb 1860", "title": "Birth of Joseph Novak", "summary": "Born in Holice.", "volume": "vol1", "image": "10"},
            {"key": "rec_m45", "kind": "M", "date": "5 May 1885", "title": "Marriage Novak-Kucera", "summary": "Married in Holice.", "volume": "vol1", "image": "22"},
            {"key": "rec_recent", "kind": "D", "date": "2015", "title": "Death 2015", "summary": "Recent death.", "volume": "vol1", "image": "1"},
        ])
        d.file("data/transcripts.json", {"rec_b4": {"orig": "Josephus", "translation": "Joseph"}})
        d.file("data/documents.json", [
            {"img": "portrait_joseph", "people": [4], "caption": "Joseph portrait"},
        ])
        os.makedirs(os.path.join(d.root, "crops"), exist_ok=True)
        os.makedirs(os.path.join(d.root, "sources"), exist_ok=True)
        for fn in ("rec_b4.jpg", "rec_m45.jpg", "portrait_joseph.jpg"):
            with open(os.path.join(d.root, "crops", fn), "wb") as fh:
                fh.write(b"\xff\xd8\xff\xd9")
        with open(os.path.join(d.root, "sources", "rec_b4.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8\xff\xd9FULL")

    def _run_export(self, d, *args):
        mod = load_tool("ged_export")
        mod.ROOT = d.root
        mod.DATA = d.data
        mod.CROPS = os.path.join(d.root, "crops")
        mod.SOURCES = os.path.join(d.root, "sources")
        mod.main(list(args))
        return mod

    def test_privacy_sibling_proband_same_alias_and_house_in_place(self):
        with SyntheticData() as d:
            self._build_fixture(d)
            out_ged = os.path.join(d.root, "work", "out.ged")
            self._run_export(d, "--no-images", "--house-in-place", "--output", out_ged)
            with open(out_ged, encoding="utf-8") as fh:
                text = fh.read()
            # Sibling probands expanded to @I1@ and @I1B@
            self.assertIn("0 @I1@ INDI", text)
            self.assertIn("0 @I1B@ INDI", text)
            # Living person (Alice/Bob/Mary) and 30-year protected person (John, died 2015)
            self.assertIn("1 NAME Living person", text)
            self.assertIn("1 NAME Protected person", text)
            self.assertNotIn("Alice Novak", text)
            self.assertNotIn("John Novak", text)
            self.assertNotIn("stroke", text)
            # Historical ancestor Joseph exported fully with cause, house in place, and SAME alias 10->8 linked as father of 5!
            self.assertIn("1 NAME Joseph /Novak/", text)
            self.assertIn("2 PLAC Holice no. 112, Czechia", text)
            self.assertIn("2 ADDR no. 112", text)
            self.assertIn("2 CAUS pneumonia", text)
            self.assertIn("1 OCCU blacksmith", text)
            # Person 5's father is alias 10 -> canonical 8 (@I8@), sharing family @F3@ with child 4
            self.assertRegex(text, r"1 HUSB @I8@\n1 CHIL @I4@\n1 CHIL @I5@")

    def test_living_flag_includes_living_names(self):
        with SyntheticData() as d:
            self._build_fixture(d)
            out_ged = os.path.join(d.root, "work", "living.ged")
            self._run_export(d, "--no-images", "--living", "--output", out_ged)
            with open(out_ged, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("1 NAME Alice /Novak/", text)
            self.assertIn("1 NAME Bob /Novak/", text)
            self.assertIn("1 NAME John /Novak/", text)

    def test_folder_and_zip_and_overwrite_guard(self):
        with SyntheticData() as d:
            self._build_fixture(d)
            # ZIP mode
            out_zip = os.path.join(d.root, "work", "tree.zip")
            self._run_export(d, "--output", out_zip)
            with zipfile.ZipFile(out_zip) as z:
                names = set(z.namelist())
                self.assertIn("tree.ged", names)
                self.assertIn("media/rec_b4.jpg", names)
                self.assertIn("media/portrait_joseph.jpg", names)

            # Folder mode (UTF-8 BOM + CRLF + absolute FILE + personal photo cutout + prefer full res)
            out_dir = os.path.join(d.root, "work", "ftb_tree")
            self._run_export(d, "--folder", "--output", out_dir)
            with open(os.path.join(out_dir, "tree.ged"), "rb") as fh:
                raw = fh.read()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertIn(b"\r\n", raw)
            ged_txt = raw.decode("utf-8-sig")
            self.assertIn("_PRIM_CUTOUT Y", ged_txt)
            self.assertIn("_PARENTRIN @P", ged_txt)
            self.assertIn("1 RIN MH:I4", ged_txt)
            self.assertIn(os.path.join(out_dir, "media", "rec_b4.jpg"), ged_txt)
            with open(os.path.join(out_dir, "media", "rec_b4.jpg"), "rb") as fh:
                self.assertEqual(fh.read(), b"\xff\xd8\xff\xd9FULL")

            with open(os.path.join(out_dir, "unrelated.txt"), "w", encoding="utf-8") as fh:
                fh.write("keep me")
            with self.assertRaises(SystemExit) as ctx:
                self._run_export(d, "--folder", "--overwrite", "--output", out_dir)
            self.assertIn("other files", str(ctx.exception))

            # Refuses writing inside web/
            with self.assertRaises(SystemExit) as ctx2:
                self._run_export(d, "--no-images", "--output", os.path.join(d.root, "web", "bad.ged"))
            self.assertIn("web/", str(ctx2.exception))

    def test_root_subtree_follows_same_alias(self):
        with SyntheticData() as d:
            self._build_fixture(d)
            out_ged = os.path.join(d.root, "work", "sub.ged")
            # Root 5 (Anna Kucera) has father 10 -> SAME 8 (Martin Novak), so @I8@ MUST be included!
            self._run_export(d, "--no-images", "--root", "5", "--output", out_ged)
            with open(out_ged, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("0 @I5@ INDI", text)
            self.assertIn("0 @I8@ INDI", text)
            self.assertNotIn("0 @I4@ INDI", text)


class TestGedImportAndDiffExport(unittest.TestCase):
    SAMPLE_GED = """0 HEAD
1 CHAR UTF-8
0 @I500001@ INDI
1 NAME John /Novak/
1 SEX M
1 _UID UID-111
1 BIRT
2 DATE 14 FEB 1890
2 PLAC Holice, Pardubice, Czechia
1 FAMC @F1@
1 FAMS @F2@
0 @I500002@ INDI
1 NAME Joseph /Novak/
1 SEX M
1 _UID UID-222
1 BIRT
2 DATE 1860
2 PLAC Holice, Czechia
1 FAMS @F1@
0 @I500003@ INDI
1 NAME Anna /Kucera/
1 SEX F
1 BIRT
2 DATE 1862
1 FAMS @F1@
0 @I500004@ INDI
1 NAME Mary /Smith/
1 SEX F
1 FAMS @F2@
0 @F1@ FAM
1 HUSB @I500002@
1 WIFE @I500003@
1 CHIL @I500001@
0 @F2@ FAM
1 HUSB @I500001@
1 WIFE @I500004@
1 MARR
2 DATE 10 MAY 1915
2 PLAC Holice, Pardubice, Czechia
0 TRLR
"""

    def test_ged_import_people_format_and_ged_id_write_and_diff(self):
        with SyntheticData() as d:
            ged_path = d.file("documents/tree.ged", self.SAMPLE_GED)

            # 1) --people outputs village-only place, comma before spouse, and ged/uid fields
            r = subprocess.run(
                [sys.executable, "-I", "-X", "utf8", os.path.join(SKILL, "tools", "ged_import.py"),
                 ged_path, "John Novak", "--people"],
                capture_output=True, text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("'* 14 Feb 1890 Holice'", r.stdout)
            self.assertIn("'× 10 May 1915 Holice, Mary Smith'", r.stdout)
            self.assertIn("ged='@I500001@'", r.stdout)
            self.assertIn("uid='UID-111'", r.stdout)

            # 2) --ged-id --write links existing data/people.py atomically
            d.people(
                P={
                    1: {"n": "John Novak", "y": "* 1890", "st": "doc", "f": ["* 14 Feb 1890 Holice"], "r": []},
                    2: {"n": "Joseph Novak", "y": "1860–1910", "st": "doc", "f": ["* 1860 Holice", "† 1910 Holice"], "r": ["rec_b2"]},
                    3: {"n": "Anna Kucera", "y": "* 1862", "st": "doc", "f": ["* 1862 Holice"], "r": []},
                    4: {"n": "Martin Novak", "y": "1830–1890", "st": "doc", "f": ["* 1830 Holice", "† 1890 Holice"], "r": []},
                }
            )
            d.file("data/records.json", [{"key": "rec_b2", "kind": "B", "date": "1860", "title": "Birth Joseph"}])

            recs = gi.read(ged_path)
            tree = gi.ancestors(recs, gi.find(recs, "John Novak"))
            matched = gi.ged_id(recs, tree, write_flag=True, data_dir=d.data)
            self.assertEqual({m[0] for m in matched}, {1, 2, 3})

            # Verify people.py now has ged & uid
            import data_io
            ns = data_io.load_people(data_dir=d.data)
            self.assertEqual(ns["P"][1]["ged"], "@I500001@")
            self.assertEqual(ns["P"][1]["uid"], "UID-111")
            self.assertEqual(ns["P"][2]["ged"], "@I500002@")
            self.assertNotIn("ged", ns["P"][4])

            # 3) ged_export.py --diff exports only new person 4 + anchor 2 + changes report
            mod = load_tool("ged_export")
            mod.ROOT = d.root
            mod.DATA = d.data
            mod.CROPS = os.path.join(d.root, "crops")
            mod.SOURCES = os.path.join(d.root, "sources")
            out_diff = os.path.join(d.root, "work", "diff.ged")
            mod.main(["--no-images", "--diff", ged_path, "--output", out_diff])

            with open(out_diff, encoding="utf-8") as fh:
                diff_txt = fh.read()
            self.assertIn("0 @I4@ INDI", diff_txt)
            self.assertIn("0 @I2@ INDI", diff_txt)
            self.assertIn("ANCHOR for merging", diff_txt)
            self.assertNotIn("0 @I3@ INDI", diff_txt)

            report_path = os.path.join(d.root, "work", "diff_changes.md")
            self.assertTrue(os.path.exists(report_path))
            with open(report_path, encoding="utf-8") as fh:
                report = fh.read()
            self.assertIn("## 1. Anchors", report)
            self.assertIn("Martin Novak", report)
            self.assertIn("ged_import.py", report)
            self.assertIn("--ged-id --write", report)


if __name__ == "__main__":
    unittest.main()

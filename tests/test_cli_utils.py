"""Offline unit tests for Wave 3 CLI utilities and upgrades (14 tools + --help smoke checks)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from helpers import REPO, TOOLS, SyntheticData, load_tool


class TestFolio(unittest.TestCase):
    def test_order_and_estimate(self):
        folio = load_tool("folio")
        self.assertEqual(folio.order("12r"), 24)
        self.assertEqual(folio.order("12v"), 25)
        self.assertEqual(folio.order("12"), 24)
        self.assertEqual(folio.order("37", page=True), 37)
        with self.assertRaises(ValueError):
            folio.order("12r", page=True)

        # Single pair -> 2 pages/scan
        s1, w1 = folio.estimate([(10, folio.order("5r"))], folio.order("7r"))
        self.assertAlmostEqual(s1, 12.0)
        self.assertIsNotNone(w1)

        # Linear interpolation
        s2, w2 = folio.estimate([(14, folio.order("5r")), (31, folio.order("13v"))], folio.order("9r"))
        self.assertAlmostEqual(s2, 22.0)
        self.assertIsNone(w2)

        # Extrapolation warning
        _, w3 = folio.estimate([(14, folio.order("5r")), (31, folio.order("13v"))], folio.order("20r"))
        self.assertIn("outside known range", w3)

    def test_main_cli_and_reversed_warning(self):
        folio = load_tool("folio")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = folio.main(["50=5r", "10=15r", "10r"])
        self.assertEqual(rc, 0)
        self.assertIn("WARNING: scans run opposite", buf.getvalue())
        with self.assertRaises(ValueError):
            folio.main(["10=5r", "20=5r", "6r"])


class TestLog(unittest.TestCase):
    def test_rows_and_cli_filters(self):
        with SyntheticData() as d:
            d.file(
                "data/research_log.md",
                "# Research log\n\n"
                "| # | date | source | range | searched | result | citation |\n"
                "|---|---|---|---|---|---|---|\n"
                "| 10 | 2026-11-10 | Old book | Holice | baptism | Next: older line | — |\n"
                "| 50 | 2026-12-01 | ARON | img 1-10 | Jan Novak | Next: check img 11-20. | — |\n"
                "| 51 | 2026-12-02 | MZA | img 1-50 | Anna Mala | " + ("x" * 350) + " | key_1 |\n",
            )
            mod = load_tool("log")
            mod.ROOT = d.root
            r = mod.rows()
            self.assertEqual([x[0] for x in r], [10, 50, 51])

            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1), contextlib.redirect_stderr(io.StringIO()):
                mod.main(["--row", "50"])
            self.assertIn("row 50", buf1.getvalue())
            self.assertNotIn("row 51", buf1.getvalue())

            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2), contextlib.redirect_stderr(io.StringIO()):
                mod.main(["--search", "mza", "mala"])
            self.assertIn("row 51", buf2.getvalue())
            self.assertNotIn("row 50", buf2.getvalue())

            buf3 = io.StringIO()
            with contextlib.redirect_stdout(buf3), contextlib.redirect_stderr(io.StringIO()):
                mod.main(["--next-steps", "--since", "20"])
            self.assertIn("row 50", buf3.getvalue())
            self.assertNotIn("row 10", buf3.getvalue())

            buf4 = io.StringIO()
            with contextlib.redirect_stdout(buf4), contextlib.redirect_stderr(io.StringIO()):
                mod.main(["--row", "51", "--short"])
            self.assertIn("…", buf4.getvalue())
            self.assertNotIn("x" * 320, buf4.getvalue())


class TestFindMentions(unittest.TestCase):
    def test_separates_texts_from_sources_and_skips_generated(self):
        with SyntheticData() as d:
            d.file("data/villages/holice.json", {"events": [{"text": "Church in Stračov"}]})
            d.file("data/people.py", "P = {\n 15: {'n': 'Marie Novak', 'f': ['* 1850 Stračov']},\n}\n")
            d.file("data/records.json", [{"key": "rec1", "summary": "Stračov baptism"}])
            d.file("data/research_log.md", "| 1 | Stračov |\n")
            d.file("web/src/generated/x.json", {"t": "Stračov"})
            d.file("web/src/news.json", [{"title": "Stračov"}])
            d.file("web/src/pages/about.astro", "<p>Stračov</p>")

            mod = load_tool("find_mentions")
            mod.ROOT = d.root
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.main(["stracov"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("data/villages/holice.json", out)
            self.assertIn("[15 Marie Novak]", out)
            self.assertIn("web/src/pages/about.astro", out)
            self.assertIn("data/records.json 1×", out)
            self.assertIn("data/research_log.md 1×", out)
            self.assertNotIn("generated", out)
            self.assertNotIn("news.json", out)
            self.assertIn("Searched 5 files", out)

            buf_all = io.StringIO()
            with contextlib.redirect_stdout(buf_all):
                mod.main(["stracov", "--all"])
            self.assertIn("== data/records.json", buf_all.getvalue())


class TestCleanWork(unittest.TestCase):
    def test_dry_run_protections_and_cleanup(self):
        with SyntheticData() as d:
            d.file("data/STATUS.md", "Keep `work/scans/keep_dir/img1.jpg` and `work/helpers/h1/note.png`.\n")
            d.file("work/index.sqlite", "db")
            d.file("work/.cuzk_token", "tok")
            d.file("work/frame_rec1.jpg", "frame")
            d.file("work/scans/keep_dir/img1.jpg", "keep")
            d.file("work/scans/old_dir/img2.jpg", "old")
            d.file("work/helpers/h1/note.png", "protected")
            d.file("work/helpers/h1/old_scan.jpg", "oldscan")
            d.file("work/helpers/h1/findings.md", "# findings")
            d.file("work/scripts/fs_film_abc.js", "js")
            d.file("work/scripts/tmp.py", "py")
            d.file(".playwright-mcp/snap.png", "pw")

            old_ts = time.time() - 10 * 86400
            for rel in (
                "work/scans/old_dir/img2.jpg",
                "work/helpers/h1/old_scan.jpg",
                "work/scripts/tmp.py",
            ):
                p = os.path.join(d.root, rel)
                os.utime(p, (old_ts, old_ts))

            mod = load_tool("clean_work")
            mod.ROOT = d.root

            with contextlib.redirect_stdout(io.StringIO()):
                mod.main(["--dry-run"])
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/frame_rec1.jpg")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/helpers/h1/old_scan.jpg")))

            with contextlib.redirect_stdout(io.StringIO()):
                mod.main(["--helpers-archive", "--days", "5"])
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/helpers/h1/old_scan.jpg")))

            with contextlib.redirect_stdout(io.StringIO()):
                mod.main(["--days", "2"])
            self.assertFalse(os.path.exists(os.path.join(d.root, "work/frame_rec1.jpg")))
            self.assertFalse(os.path.exists(os.path.join(d.root, "work/scans/old_dir/img2.jpg")))
            self.assertFalse(os.path.exists(os.path.join(d.root, "work/helpers/h1/old_scan.jpg")))
            self.assertFalse(os.path.exists(os.path.join(d.root, "work/scripts/tmp.py")))
            self.assertFalse(os.path.exists(os.path.join(d.root, ".playwright-mcp/snap.png")))
            # Protected files intact
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/index.sqlite")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/.cuzk_token")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/scans/keep_dir/img1.jpg")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/helpers/h1/note.png")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/helpers/h1/findings.md")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "work/scripts/fs_film_abc.js")))


class TestWeakLinks(unittest.TestCase):
    def test_certainty_and_output_16_lines(self):
        wl = load_tool("weak_links")
        self.assertIsNone(wl.certainty({"f": ["* 1750"], "note": ""}))
        self.assertEqual(wl.certainty({"f": ["~55 %", "~70 %"], "note": "uncertain ~40 %"}), 40)
        self.assertEqual(wl.certainty({"f": ["~45 %"], "note": "AUDIT 1 ~50 %; AUDIT 2 ~78 %"}), 78)

        with SyntheticData() as d:
            P = {
                1: dict(n="Child", st="prob", f=["~30 %"], r=[]),
                2: dict(n="Doc Father", st="doc", f=["~40 %"], r=[]),
                16: dict(n="Jan Novak", y="1720–1780", st="prob", f=["~50 %"], r=[]),
                20: dict(n="Josef Kral", y="1740–1800", st="prob", f=["~60 %"], r=[]),
                32: dict(n="Audited", y="1690–1750", st="prob", f=["~45 %"], note="AUDIT ~75 %", r=[]),
                34: dict(n="High", y="1700–1760", st="prob", f=["~65 %"], r=[]),
            }
            LINES = {16: ("Novak", "Holice"), 20: ("Kral", "Brno")}
            d.people(P, LINES=LINES)
            mod = load_tool("weak_links")
            mod.ROOT = d.root
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.main([])
            self.assertEqual(rc, 0)
            out_path = os.path.join(d.root, "work", "weak_links.md")
            self.assertTrue(os.path.exists(out_path))
            with open(out_path, encoding="utf-8") as f:
                txt = f.read()
            self.assertIn("| 5 | 16 | Jan Novak | 1720–1780 | Novak | ~50 % |", txt)
            self.assertIn("| 5 | 20 | Josef Kral | 1740–1800 | Kral | ~60 % |", txt)
            self.assertNotIn("Audited", txt)
            self.assertNotIn("Doc Father", txt)
            self.assertNotIn("Child", txt)
            self.assertIn("Total 2; by generation: 5: 2", txt)


class TestPrepareNews(unittest.TestCase):
    def _git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)

    def test_dynamic_variants_and_fallback_all(self):
        pn = load_tool("prepare_news")
        with SyntheticData() as d:
            d.people({1: dict(n="Child", st="fam", f=[], r=[])})
            d.file("data/records.json", [])
            d.file("data/houses.json", [])
            d.file("web/src/news.json", [{"version": 1, "date": "1 Jan 2026", "points": ["Init"]}])
            self._git(d.root, "init")
            self._git(d.root, "config", "user.email", "test@example.com")
            self._git(d.root, "config", "user.name", "Tester")
            self._git(d.root, "add", ".")
            self._git(d.root, "commit", "-m", "init")

            # Add person 4 (father's father) and record
            d.people({
                1: dict(n="Child", st="fam", f=[], r=[]),
                4: dict(n="Jan Novak", y="1820–1890", st="doc", f=[], r=["rec_novak"]),
            })
            d.file("data/records.json", [{"key": "rec_novak", "title": "Baptism Jan Novak", "date": "1820", "kind": "B", "volume": "v1"}])

            # Without variants.json -> fallback ["all"]
            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                rc1 = pn.main(["--repo", d.root, "--format", "json"])
            self.assertEqual(rc1, 0)
            res1 = json.loads(buf1.getvalue())
            self.assertEqual(res1["version"], 2)
            self.assertEqual(res1["stats"]["added_people"][0]["sites"], ["all"])

            # With dynamic variants.json -> tagged to branch "paternal"
            d.file("data/variants.json", [
                {"name": "paternal", "root": 2, "title": "Paternal"},
                {"name": "maternal", "root": 3, "title": "Maternal"},
            ])
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = pn.main(["--repo", d.root, "--format", "json"])
            self.assertEqual(rc2, 0)
            res2 = json.loads(buf2.getvalue())
            self.assertEqual(res2["stats"]["added_people"][0]["sites"], ["paternal"])
            self.assertEqual(res2["stats"]["added_records"][0]["sites"], ["paternal"])
            self.assertEqual(res2["points"][0]["sites"], ["paternal"])


class TestNewsPeople(unittest.TestCase):
    def test_delta_compact_backward_compatible(self):
        with SyntheticData() as d:
            d.people({
                1: dict(n="Child", st="fam", f=[], r=[]),
                2: dict(n="Father", st="doc", f=["* 1900"], r=["r1", "r2"]),
            })
            d.file("data/records.json", [{"key": "r1"}, {"key": "r2"}])
            # Existing full v1 snapshot
            d.file("data/news_state.json", {
                "1": {
                    "records": ["r1"],
                    "people": {"1": "000000000000"},
                    "synthetic": False,
                }
            })
            d.file("web/src/news.json", [
                {"version": 1, "date": "1 Jan 2026", "points": ["v1"]},
                {"version": 2, "date": "2 Jan 2026", "points": ["v2"]},
            ])
            mod = load_tool("news_people")
            mod.ROOT = d.root
            with contextlib.redirect_stdout(io.StringIO()):
                rc = mod.main([])
            self.assertEqual(rc, 0)

            with open(os.path.join(d.root, "data/news_state.json"), encoding="utf-8") as f:
                state = json.load(f)
            self.assertNotIn("delta", state["1"])
            self.assertEqual(state["2"]["delta"], "1")
            self.assertEqual(state["2"]["records_plus"], ["r2"])

            with open(os.path.join(d.root, "web/src/news.json"), encoding="utf-8") as f:
                news = json.load(f)
            v2 = next(x for x in news if x["version"] == 2)
            self.assertIn({"k": 2, "new": True, "records": ["r2"]}, v2["people"])

            # --compact keeps delta format idempotently
            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = mod.main(["--compact"])
            self.assertEqual(rc2, 0)


class TestMaintenance(unittest.TestCase):
    def _run_tidy(self, files):
        with SyntheticData() as d:
            os.makedirs(os.path.join(d.root, "tools"), exist_ok=True)
            shutil.copy(os.path.join(TOOLS, "maintenance.sh"), os.path.join(d.root, "tools", "maintenance.sh"))
            for rel in files:
                d.file(rel, "x")
            return subprocess.run(
                ["bash", os.path.join(d.root, "tools", "maintenance.sh"), "--tidy-only"],
                capture_output=True,
                text=True,
                timeout=30,
            )

    def test_tidy_only_checks_root_documents_and_optional_variants(self):
        res_clean = self._run_tidy(["CLAUDE.md", "documents/README.md", "documents/photos/a.jpg"])
        self.assertEqual(res_clean.returncode, 0)
        self.assertIn("== 4) Tidiness", res_clean.stdout)
        self.assertNotIn("CLUTTER", res_clean.stdout)
        self.assertNotIn("variants", res_clean.stdout)

        res_clutter = self._run_tidy(["documents/README.md", "documents/loose.jpg", "variants/v1/x.txt"])
        self.assertEqual(res_clutter.returncode, 0)
        self.assertIn("CLUTTER: loose.jpg", res_clutter.stdout)
        self.assertIn("variants", res_clutter.stdout)


class TestFanChart(unittest.TestCase):
    def test_16_lines_siblings_no_empty_wedges_and_preview(self):
        with SyntheticData() as d:
            P = {
                1: dict(n="Jan & Eva", y="2005–", st="fam", children=[{"n": "Jan Novak"}, {"n": "Eva Novak"}], f=[], r=[]),
                2: dict(n="Petr Novak", y="1975–", st="doc", f=[], r=[]),
                3: dict(n="Marie Kral", y="1978–", st="doc", f=[], r=[]),
                16: dict(n="Karel Novak", y="1850–1910", st="doc", f=[], r=[]),
                256: dict(n="Old Ancestor", y="1700–1760", st="prob", f=[], r=[]),
                512: dict(n="Far Ancestor", y="1670–1730", st="prob", f=[], r=[]),
            }
            # Put 16 and 256 via intermediate chain
            for k in (4, 8, 32, 64, 128):
                P[k] = dict(n=f"Person {k}", y="1800–1860", st="doc", f=[], r=[])
            LINES = {16: ("Novak", "Holice origin."), 20: ("Kral", "Brno origin.")}
            d.people(P, LINES=LINES)
            d.file("data/website.json", {"title": "Test Tree"})
            d.file("data/records.json", [])
            hrefs_path = d.file("work/hrefs.json", {"1": "/person/jan-eva/", "256": "/person/old/"})
            fan_svg = os.path.join(d.root, "work", "fan.svg")
            preview_svg = os.path.join(d.root, "work", "fan-preview.svg")

            mod = load_tool("fan_chart")
            mod.ROOT = d.root
            with contextlib.redirect_stdout(io.StringIO()):
                rc = mod.main([fan_svg, "--web", hrefs_path, "--preview", preview_svg])
            self.assertEqual(rc, 0)

            with open(fan_svg, encoding="utf-8") as f:
                svg_txt = f.read()
            with open(preview_svg, encoding="utf-8") as f:
                prev_txt = f.read()
            self.assertIn('class="fan-far"', svg_txt)
            self.assertIn('<g class="fan-links">', svg_txt)
            self.assertNotIn("#E4DDD1", svg_txt)   # no empty grey wedges for missing parents
            self.assertIn("<style>.fan-far{display:none}</style>", prev_txt)
            self.assertNotIn('<g class="fan-links">', prev_txt)

            # Poster SVG includes sibling probands in legend and 16-line palette
            poster_dir = os.path.join(d.root, "work", "poster")
            with mock.patch.object(mod, "_find_chrome", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                rc_p = mod.main([poster_dir])
            self.assertEqual(rc_p, 0)
            with open(os.path.join(poster_dir, "fan_chart.svg"), encoding="utf-8") as f:
                poster_svg = f.read()
            self.assertIn("Jan &amp; Eva in the centre", poster_svg)
            self.assertIn("Novak", poster_svg)


class TestSearchQueue(unittest.TestCase):
    def test_kekule_16_lines_queue_closed_and_all(self):
        with SyntheticData() as d:
            d.file("data/website.json", {"queue_closed": [20]})
            P = {
                1: dict(n="Child", st="fam", f=[], r=[]),
                16: dict(n="Jan Novak", y="1790–1850", st="doc", f=["* 1790 Holice no. 5", "son of Josef Novak"], r=[]),
                17: dict(n="Anna Mala", y="1792–1860", st="prob", f=["× 1815 Jan Novak, daughter of Karel Maly"], r=[]),
                20: dict(n="Zdenek Kral", y="1800–1870", st="doc", f=["* 1800 Brno no. 1"], r=[]),
                33: dict(n="Unknown", st="unk", f=[], r=[]),
                34: dict(n="Alias", st="doc", f=[], r=[]),
            }
            SAME = {34: 16}
            LINES = {16: ("Novak", "Holice"), 20: ("Kral", "Brno")}
            d.people(P, SAME=SAME, LINES=LINES)

            mod = load_tool("search_queue")
            mod.ROOT = d.root
            with contextlib.redirect_stdout(io.StringIO()):
                rc = mod.main([])
            self.assertEqual(rc, 0)
            with open(os.path.join(d.root, "work", "search_queue.md"), encoding="utf-8") as f:
                txt = f.read()
            self.assertIn("| 9 | 16 | Jan Novak | 1790 | Novak | father missing", txt)
            self.assertIn("| 2 | 17 | Anna Mala | 1792 | ? | mother missing", txt)
            self.assertNotIn("Zdenek Kral", txt)
            self.assertNotIn("Unknown", txt)

            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = mod.main(["--all", "--line", "20"])
            self.assertEqual(rc2, 0)
            with open(os.path.join(d.root, "work", "search_queue.md"), encoding="utf-8") as f:
                txt2 = f.read()
            self.assertIn("| 1 | 20 | Zdenek Kral | 1800 | Kral |", txt2)
            self.assertNotIn("Jan Novak", txt2)


class TestIdeas(unittest.TestCase):
    def test_ignores_parenthesized_source_dates_and_uses_kekule(self):
        ideas = load_tool("ideas")
        p = {"f": ["* 12 Mar 1850 Holice (source, 17 Nov 2026)", "† 1880 (checked 1873)"]}
        ev_b = ideas.event(p, "*")
        self.assertEqual(len(ev_b), 1)
        self.assertEqual(ev_b[0][0].year, 1850)
        self.assertEqual(ideas.year_of({"f": ["† c. 1880", "† 1885 (note 1873)"]}, "†"), 1885)

        P = {
            1: dict(n="Child", st="fam", f=[], r=[]),
            16: dict(n="Jan Novak", y="1800–1886", st="doc", f=["* 1 Jan 1800", "† 1 Jan 1886", "miller"], r=[]),
        }
        LINES = {16: ("Novak", "Holice")}
        out = ideas.collect_ideas(P, LINES=LINES, SAME={})
        self.assertIn("Longevity", out)
        self.assertTrue(any("Novak: miller" in x for x in out["Trades and status in the lines"]))


class TestAudit(unittest.TestCase):
    def test_children_root_and_ast_loading(self):
        with SyntheticData() as d:
            d.people({
                1: dict(n="Jan & Eva", y="2005–", st="fam", children=[{"n": "Jan"}, {"n": "Eva"}], f=[], r=["r1"]),
            })
            d.file("data/records.json", [{"key": "r1", "volume": "v1", "title": "Birth"}])
            d.file("data/volumes.json", {"v1": {"archive": "SOA", "title": "Vol 1"}})
            d.file("data/transcripts.json", {"r1": {"orig": "text", "translation": "text"}})

            mod = load_tool("audit")
            mod.ROOT = d.root
            with contextlib.redirect_stdout(io.StringIO()):
                rc = mod.main(["brief", "r1", "--name", "test_r1"])
            self.assertEqual(rc, 0)
            with open(os.path.join(d.root, "work", "audit", "test_r1_brief.md"), encoding="utf-8") as f:
                brief = f.read()
            self.assertIn("Kekulé `1` Jan & Eva (children,", brief)

            ans = {
                "decision": "ok",
                "reasoning": "All matches.",
                "discrepancies": [],
                "alternative_readings": [],
                "where_to_search": [],
                "questions_for_user": [],
                "viewed": ["crops/r1.jpg"],
            }
            ans_path = d.file("work/ans.json", ans)
            with contextlib.redirect_stdout(io.StringIO()):
                rc2 = mod.main(["load", ans_path, "--name", "res1"])
            self.assertEqual(rc2, 0)
            self.assertTrue(os.path.exists(os.path.join(d.root, "work", "audit", "res1.json")))


class TestNewsWatch(unittest.TestCase):
    def test_atomic_write_github_only(self):
        with SyntheticData() as d:
            d.file("data/watched.json", {"github": ["owner/repo"], "aron": {}, "pages": {}})
            mod = load_tool("news_watch")
            mod.ROOT = d.root
            fake_proc = subprocess.CompletedProcess(args=[], returncode=0, stdout="abcdef1234567890\tHEAD\n", stderr="")
            with mock.patch.object(mod.subprocess, "run", return_value=fake_proc):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = mod.main(["--github-only"])
            self.assertEqual(rc, 0)
            self.assertIn("recorded for the first time (abcdef1)", buf.getvalue())
            with open(os.path.join(d.root, "data", "watch_state.json"), encoding="utf-8") as f:
                state = json.load(f)
            self.assertEqual(state["github"]["owner/repo"], "abcdef1")


class TestVerify(unittest.TestCase):
    def test_bounds_check_and_auto_makedirs(self):
        verify = load_tool("verify")
        with self.assertRaises(SystemExit):
            verify.parse_box("0.5,0.2,0.3,0.8")
        with self.assertRaises(SystemExit):
            verify.parse_box("0.1,0.2,1.2,0.8")
        with self.assertRaises(SystemExit):
            verify.parse_box("0.1,0.2,0.8")
        self.assertEqual(verify.parse_box("0.1,0.2,0.8,0.9"), (0.1, 0.2, 0.8, 0.9))

        with SyntheticData() as d:
            img = d.file("sources/scan.jpg", "jpg")
            prefix = os.path.join(d.root, "work", "verify", "nested", "test_rec")
            dim_res = subprocess.CompletedProcess(args=[], returncode=0, stdout="2000 1000\n", stderr="")
            crop_res = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            with mock.patch.object(verify.subprocess, "run", side_effect=[dim_res, crop_res, crop_res]) as m_run:
                with contextlib.redirect_stdout(io.StringIO()):
                    outs = verify.verify_crop(img, "0.1,0.2,0.9,0.8", prefix, mode="h", contrast=True, magick_bin="magick")
            self.assertTrue(os.path.isdir(os.path.dirname(prefix)))
            self.assertEqual(outs, [f"{prefix}_0.jpg", f"{prefix}_1.jpg"])
            self.assertEqual(m_run.call_count, 3)


class TestHelpSmoke(unittest.TestCase):
    ALL_14 = [
        "folio.py",
        "log.py",
        "find_mentions.py",
        "clean_work.py",
        "weak_links.py",
        "prepare_news.py",
        "news_people.py",
        "maintenance.sh",
        "fan_chart.py",
        "search_queue.py",
        "ideas.py",
        "audit.py",
        "news_watch.py",
        "verify.py",
    ]

    def test_all_14_tools_help_exit_zero(self):
        for name in self.ALL_14:
            path = os.path.join(TOOLS, name)
            cmd = ["bash", path, "--help"] if name.endswith(".sh") else [sys.executable, "-I", path, "--help"]
            res = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=20)
            self.assertEqual(res.returncode, 0, f"{name} --help failed: {res.stderr}\n{res.stdout}")


if __name__ == "__main__":
    unittest.main()

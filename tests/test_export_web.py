"""Offline unit tests for tools/export_web.py (v0.2.0 features + v0.1.0 compatibility)."""
import hashlib
import json
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import unittest

from helpers import SKILL, SyntheticData, load_tool

ew = load_tool("export_web")


def _rtext(path):
    return pathlib.Path(path).read_text(encoding="utf-8")


def _rjson(path):
    return json.loads(_rtext(path))


def _wtext(path, content):
    pathlib.Path(path).write_text(content, encoding="utf-8")


def _minimal_jpeg(width, height):
    """Build a minimal valid JPEG byte stream with SOF0 header encoding (width, height)."""
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    return b"\xff\xd8" + sof0 + b"\xff\xd9"


def _run_export(project, *args):
    return subprocess.run(
        [sys.executable, "-I", "-X", "utf8", os.path.join(project, "tools", "export_web.py"), *args],
        capture_output=True, text=True, cwd=project,
    )


class TestGateAndSecurity(unittest.TestCase):
    def test_check_gate_single_and_multi(self):
        self.assertIsNone(ew.check_gate({"question": "Trade?", "answer": "blacksmith"}, True))
        self.assertIsNone(ew.check_gate({"question": "Trade?", "answer": ["blacksmith", "smith"]}, True))
        self.assertIsNone(ew.check_gate({"open": True}, True))
        self.assertIsNone(ew.check_gate({}, False))
        err_empty = ew.check_gate({"question": "Trade?"}, True)
        self.assertTrue(err_empty and "open to anyone" in err_empty, err_empty)
        err_sym = ew.check_gate({"answer": ["–?!", "Москва"]}, True)
        self.assertTrue(err_sym and "Latin" in err_sym, err_sym)

    def test_multi_answer_across_all_four_hosts_and_workers_dev(self):
        with SyntheticData() as d:
            mod = load_tool("export_web")
            mod.ROOT = d.root
            mod.DATA = d.data
            mod.WEB = os.path.join(d.root, "web")
            mod.CROPS = os.path.join(d.root, "crops")
            mod.SOURCES = os.path.join(d.root, "sources")

            d.file("web/login.template.html", "<html><title>{{TITLE}}</title><p>{{INTRO}}</p><label>{{QUESTION}}</label><p>{{HINT}}</p><script>'genealogy:' + v</script></html>")
            d.file("web/netlify/gate.template.js", "const HASHES = {{HASHES}};\n")
            d.file("web/nginx.template.conf", "map $cookie_genealogy $genealogy_ok {\n  default 0;\n{{ANSWER}}\n}\n")
            d.file("web/apache.template.htaccess", "RewriteEngine On\n{{GATE}}\n")
            d.file("web/cloudflare/worker.template.js", "const HASHES = {{HASHES}};\nconst WORKER_SECRET = '{{WORKER_SECRET}}';\nconst OPEN = {{OPEN}};\n")

            cfg = {
                "title": "Test Tree",
                "gate": {"question": "Trade?", "answer": ["Blacksmith", "Smith"]},
                "cloudflare": {"worker": "test-tree", "domain": "tree.example.org"},
            }
            gated = mod.login_files(cfg)
            self.assertTrue(gated)

            d1 = hashlib.sha256(b"genealogy:blacksmith").hexdigest()
            d2 = hashlib.sha256(b"genealogy:smith").hexdigest()

            worker_js = _rtext(os.path.join(mod.WEB, "cloudflare", "worker.js"))
            self.assertIn(d1, worker_js)
            self.assertIn(d2, worker_js)
            self.assertNotIn("{{", worker_js)
            secrets_path = os.path.join(d.root, "work", ".worker_secrets.json")
            self.assertTrue(os.path.exists(secrets_path))
            sec_data = _rjson(secrets_path)
            self.assertRegex(sec_data["tree.example.org"], r"^[0-9a-f]{64}$")
            self.assertIn(sec_data["tree.example.org"], worker_js)

            wrangler = json.loads("".join(
                l for l in _rtext(os.path.join(mod.WEB, "wrangler.jsonc")).splitlines(True)
                if not l.lstrip().startswith("//")
            ))
            self.assertFalse(wrangler["workers_dev"])
            self.assertEqual(wrangler["name"], "test-tree")
            self.assertTrue(wrangler["ratelimits"])

            cfg_nodom = dict(cfg, cloudflare={"worker": "test-tree", "domain": ""})
            mod.login_files(cfg_nodom)
            wrangler2 = json.loads("".join(
                l for l in _rtext(os.path.join(mod.WEB, "wrangler.jsonc")).splitlines(True)
                if not l.lstrip().startswith("//")
            ))
            self.assertTrue(wrangler2["workers_dev"])

            edge_js = _rtext(os.path.join(mod.WEB, "netlify", "edge-functions", "gate.js"))
            self.assertIn(d1, edge_js)
            self.assertIn(d2, edge_js)

            nginx_conf = _rtext(os.path.join(mod.WEB, "nginx.conf"))
            self.assertIn(f'"{d1}" 1;', nginx_conf)
            self.assertIn(f'"{d2}" 1;', nginx_conf)

            apache_ht = _rtext(os.path.join(mod.WEB, "apache.htaccess"))
            self.assertIn(f"genealogy={d1}", apache_ht)
            self.assertIn(f"genealogy={d2}", apache_ht)
            self.assertIn("RewriteRule ^ - [R=401,L]", apache_ht)

            mod.login_files({"title": "Open Tree", "gate": {"open": True}})
            self.assertFalse(os.path.exists(os.path.join(mod.WEB, "netlify", "edge-functions", "gate.js")))
            nginx_open = _rtext(os.path.join(mod.WEB, "nginx.conf"))
            self.assertEqual(nginx_open.count("default"), 1)
            self.assertIn("default 1;", nginx_open)
            apache_open = _rtext(os.path.join(mod.WEB, "apache.htaccess"))
            self.assertNotIn("RewriteCond", apache_open)


class TestPureHelpers(unittest.TestCase):
    def test_death_cause_and_fact_for_web(self):
        fact = "† 1866 Holice no. 50, cause: cholera, aged 60"
        self.assertEqual(ew.fact_for_web(fact), "† 1866 Holice no. 50, cholera, aged 60")
        self.assertEqual(ew.death_cause(["* 1806 Holice", fact]), "cholera")
        self.assertEqual(ew.death_cause(["† 1900 Holice, aged 58"]), "")

    def test_frozen_slugs_and_redirects(self):
        P = {1: {"n": "John Smith", "y": "* 1990"}, 2: {"n": "Mary", "y": "?"}, 4: {"n": "Mary", "y": "?"}}
        old = ew.person_slugs(P, {})
        self.assertEqual(old[4], "mary-4")
        shift = lambda k: k + (1 << (k.bit_length() - 1))
        P2 = {shift(k): p for k, p in P.items()}
        pinned = {shift(k): s for k, s in old.items()}
        self.assertEqual(ew.person_slugs(P2, {}, pinned), pinned)
        moved = {}
        P3 = {**P, 1: {"n": "John Smyth", "y": "* 1990"}}
        new_slugs = ew.person_slugs(P3, {}, {1: "john-smith-1990"}, moved)
        self.assertEqual(new_slugs[1], "john-smyth-1990")
        self.assertEqual(moved, {"john-smith-1990": "john-smyth-1990"})

    def test_clean_source_and_footnotes(self):
        s = "*Chronicle* (1965), p. 170 (`uuid:7459604d-d9eb-4a62-b11b-514e1389b7ff`); *Times*, 14 Jun 1890 (`ANNO_bbb18900614`)."
        self.assertEqual(ew.clean_source(s), "*Chronicle* (1965), p. 170; *Times*, 14 Jun 1890.")
        url = "Text (https://example.org/?id=uuid:12345678-1234-1234-1234-1234567890ab)."
        self.assertEqual(ew.clean_source(url), url)
        md = "Paragraph[^1].\n\n[^1]: Book, p. 5 (`uuid:12345678-1234-1234-1234-1234567890ab`); Paper (`ANNO_abc19000101`).\n"
        self.assertEqual(ew.clean_md_footnotes(md), "Paragraph[^1].\n\n[^1]: Book, p. 5; Paper.\n")

    def test_birthplace_map_and_witness_filtering(self):
        rx = [
            (n, re.compile(r))
            for n, r in [
                ("Prague", "Prague"),
                ("Holice", "Holice"),
                ("Chrudim", "Chrudim"),
                ("Upper Mill", "Upper Mill"),
                ("Mill", "Mill"),
            ]
        ]
        facts = [
            "apprentice in Prague",
            "* 18 Jun 1907 Holice no. 17",
            "× 16 Apr 1932 Chrudim, Anna; witnesses from Prague",
            "† 23 Jan 1988 Chrudim",
        ]
        self.assertNotIn("Prague", ew.person_places_text([facts[2]]))
        self.assertEqual(ew.place_on_map(facts, rx), ("Holice", "birth"))
        self.assertEqual(ew.place_on_map(facts[2:], rx), ("Chrudim", "marriage"))
        self.assertEqual(ew.place_on_map(["† 1950 Chrudim", "1920 miller in Holice"], rx), ("Holice", "residence"))
        self.assertEqual(ew.place_on_map(["† 1950 Chrudim"], rx), ("Chrudim", "death"))
        self.assertEqual(ew.place_on_map(["* 1838 Holice (?)"], rx), ("Holice", "birth_uncertain"))
        self.assertEqual(ew.place_on_map(["* 1850 Upper Mill"], rx), ("Upper Mill", "birth"))
        f2 = ["× 1857 Chrudim, Anna", "1880 farmer in Prague", "1850 smith in Holice"]
        self.assertEqual(ew.place_on_map(f2, rx, male=True), ("Holice", "residence"))
        self.assertEqual(ew.place_on_map(f2, rx, male=False), ("Chrudim", "marriage"))
        self.assertTrue(ew.birthplace_uncertain("* 1 Mar 1790 Holice – ~75%"))
        self.assertFalse(ew.birthplace_uncertain("* 26 Mar 1799 Holice no. 12, son of Peter, innkeeper (?)"))
        self.assertFalse(ew.birthplace_uncertain("* 3 (?) May 1717 Holice, daughter of Paul"))
        self.assertEqual(ew.place_on_map(["* c. 1820", "× 1857, godparents from Prague"], rx), (None, None))

    def test_siblings_from_side_filters_groups(self):
        bad = [
            {"n": "Siblings of Jane Smith (1901–1918)", "t": "Older sister Mary (* 1901)."},
            {"n": "Children of Charles Novak", "t": "Brother Joseph."},
            {"n": "John Smith and Mary Jones", "t": "Older brother of Anne."},
            {"n": "John, Peter and Anna Smith", "t": "Brother of Paul."},
            {"n": "The Smiths of Holice", "t": "Sister of Jane."},
        ]
        self.assertEqual(ew.siblings_from_side(bad), [])
        good = [
            {"n": "Mary Smith, married Brown (* 1901)", "t": "Eldest sister of Jane – * 1 Oct 1901 Holice."},
            {"n": "Joseph Smith (* 1918)", "t": "Younger brother of Jane – * 25 Nov 1918 Holice."},
        ]
        res = ew.siblings_from_side(good)
        self.assertEqual(
            [(x["name"], x["year"], x["sex"]) for x in res],
            [("Mary Smith, married Brown", 1901, "F"), ("Joseph Smith", 1918, "M")],
        )

    def test_broken_links_includes_house(self):
        targets = {"person": {"john-1850": 1}, "source": {"rec1": 1}, "line": {}, "family": {}, "house": {"holice-112": 1}}
        texts = {
            "story.md": "[John](/person/john-1850/) [forge](/house/holice-112/) [missing](/house/no-such-house/)",
            "family_questions.json": '{"text": "See /person/gone/"}',
        }
        self.assertEqual(
            ew.broken_links(texts, targets),
            [("story.md", "/house/no-such-house"), ("family_questions.json", "/person/gone")],
        )

    def test_copy_image_cow_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod = load_tool("export_web")
            src = pathlib.Path(tmp) / "src.jpg"
            dst = pathlib.Path(tmp) / "dst.jpg"
            payload = os.urandom(8192)
            src.write_bytes(payload)
            os.utime(src, (1_000_000_000, 1_000_000_000))
            mod.copy_image(str(src), str(dst))
            self.assertEqual(dst.read_bytes(), payload)
            self.assertEqual(os.path.getmtime(dst), os.path.getmtime(src))
            with open(dst, "r+b") as f:
                f.write(b"XXXX")
            self.assertEqual(src.read_bytes(), payload)

            def _boom(s, d):
                raise OSError("no clone")

            mod._clone_file = _boom
            mod.copy_image(str(src), str(dst))
            self.assertEqual(dst.read_bytes(), payload)


class TestEndToEndExports(unittest.TestCase):
    def _new_project(self, tmp, *extra_args):
        project = os.path.join(tmp, "proj")
        r = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", os.path.join(SKILL, "tools", "new_project.py"), project, *extra_args],
            capture_output=True, text=True,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return project

    def test_empty_template_data_exports_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._new_project(tmp)
            r = _run_export(project)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            web = os.path.join(project, "web")
            site = _rjson(os.path.join(web, "src", "data", "site.json"))
            self.assertIsNone(site["root"])
            self.assertEqual(site["people"], {})
            self.assertEqual(site["houses"], [])
            self.assertEqual(site["villages"], {})
            self.assertEqual(site["signatures"], [])
            self.assertTrue(os.path.exists(os.path.join(web, "src", "generated", "offline_sources.md")))
            self.assertTrue(os.path.exists(os.path.join(web, "src", "generated", "questions.md")))
            self.assertTrue(os.path.exists(os.path.join(web, "public", "fan-preview.svg")))

    def test_sample_project_exports_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = self._new_project(tmp, "--sample")
            r = _run_export(project)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            web = os.path.join(project, "web")
            site = _rjson(os.path.join(web, "src", "data", "site.json"))
            self.assertGreater(len(site["people"]), 20)
            self.assertGreater(len(site["mapPlaces"]), 0)
            self.assertTrue(os.path.exists(os.path.join(web, "public", "fan-preview.svg")))
            preview = _rtext(os.path.join(web, "public", "fan-preview.svg"))
            self.assertNotIn("fan-links", preview)

    def test_v020_full_feature_export(self):
        """Tests rootChildren, occ, summarySources, withoutRecord, deathCause, houses + overlayMaps,
        villages (verified only), signatures, customs.md, family_questions.json, /img/ in md, /full/,
        frozen slugs on --deploy, and 3-tuple ISSUES."""
        with tempfile.TemporaryDirectory() as tmp:
            project = self._new_project(tmp)
            data_dir = os.path.join(project, "data")
            crops_dir = os.path.join(project, "crops")
            sources_dir = os.path.join(project, "sources")
            os.makedirs(os.path.join(data_dir, "villages"), exist_ok=True)
            os.makedirs(crops_dir, exist_ok=True)
            os.makedirs(sources_dir, exist_ok=True)

            jpg_sq = _minimal_jpeg(200, 200)
            for name in ("b_p2_1890", "sig_p2", "map_1840", "map_today", "house_old", "house_now", "clip_story"):
                pathlib.Path(crops_dir, name + ".jpg").write_bytes(jpg_sq)
            for name in ("b_p2_1890", "map_1840", "house_old"):
                pathlib.Path(sources_dir, name + ".jpg").write_bytes(jpg_sq)

            people_src = """
P = {
 1: dict(n="Alice and Bob Novak", y="* 2010", st="fam", f=[], r=[],
         children=[dict(n="Alice Novak", y="* 2010", sex="F"), dict(n="Bob Novak", y="* 2012", sex="M")]),
 2: dict(n="John Novak", y="1890–1960", st="doc", occ="blacksmith",
         f=["* 10 Feb 1890 Holice no. 112", "† 5 Mar 1960 Holice, cause: pneumonia"],
         r=["b_p2_1890"], summary="Worked at the forge.", summary_sources=["Chronicle (`uuid:12345678-1234-1234-1234-1234567890ab`)"]),
 3: dict(n="Mary Kucera", y="1892–1970", st="prob", no_record="destroyed parish book",
         f=["* c. 1892 Holice (?)"], r=[]),
 4: dict(n="Joseph Novak", y="1860–1920", st="doc", f=["* 1860 Holice"], r=[]),
 8: dict(n="Martin Novak", y="1830–1895", st="doc", f=["* 1830 Holice"], r=[]),
}
LINES = {8: ("Novaks", "Blacksmiths of Holice.")}
SIDE = []
ISSUES = [("Oldest Novak?", "Open question.", [8])]
HYPOTHESES = []
SAME = {}
"""
            _wtext(os.path.join(data_dir, "people.py"), people_src)
            _wtext(os.path.join(data_dir, "volumes.json"), json.dumps({
                "holice_b": {"archive": "SRA", "title": "Holice B 1880-1900", "portal": "ARON", "url": "https://example.org/vol"}
            }))
            _wtext(os.path.join(data_dir, "records.json"), json.dumps([
                {"key": "b_p2_1890", "kind": "B", "date": "10 Feb 1890", "title": "Birth of John Novak",
                 "summary": "Son of Joseph Novak and Mary Kucera in Holice.", "volume": "holice_b", "image": "12"}
            ]))
            _wtext(os.path.join(data_dir, "places.json"), json.dumps({
                "Holice": {"lat": 50.066, "lon": 15.986, "re": "Holice"}
            }))
            _wtext(os.path.join(data_dir, "signatures.json"), json.dumps([
                {"person": 2, "record": "b_p2_1890", "year": 1915, "kind": "signature", "img": "sig_p2", "text": "John Novak", "caption": "Signed"}
            ]))
            _wtext(os.path.join(data_dir, "villages", "holice.json"), json.dumps({
                "village": "Holice",
                "intro": "A market town.",
                "emblem": {"title": "Forge", "svg": "<svg/>"},
                "events": [
                    {"from": 1848, "title": "End of serfdom", "text": "Verified event.", "w": 3, "status": "verified",
                     "sources": ["Book (`uuid:aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee`)"]},
                    {"from": 1900, "title": "Unverified draft", "text": "Draft.", "w": 1, "status": "draft", "sources": []},
                ],
            }))
            ext = {"crs": "EPSG:5514", "bbox": [-660100.0, -1080100.0, -659900.0, -1079900.0]}
            _wtext(os.path.join(data_dir, "houses.json"), json.dumps([
                {
                    "slug": "holice-112", "village": "Holice", "house_no": "112", "alt_house_no": [],
                    "title": "The Novak Forge", "line": "Novaks", "building_type": "brick",
                    "standing_today": True, "status": "verified", "lat": 50.066, "lon": 15.986,
                    "address": "Holice 112", "description": "Old forge.", "architectural_note": "",
                    "people": [2], "records": ["b_p2_1890"],
                    "photos": [
                        {"img": "house_old", "caption": "1910", "date": "1910", "source": "Archive", "pair": "house_now"},
                        {"img": "house_now", "caption": "2026", "date": "2026", "source": "Author"},
                    ],
                    "maps": [
                        {"layer": "cadastre_1840", "year": 1840, "img": "map_1840", "caption": "1840", "source": "CUZK", "extent": ext},
                        {"layer": "orthophoto_today", "year": 2026, "img": "map_today", "caption": "2026", "source": "CUZK", "extent": ext},
                    ],
                },
                {"slug": "draft-house", "village": "Holice", "house_no": "99", "status": "draft", "people": [2]},
            ]))
            _wtext(
                os.path.join(data_dir, "customs.md"),
                "---\ntitle: Period Customs\nlead: Context\n---\n\n## Forges\n\nText[^1].\n\n[^1]: Book (`ANNO_xyz19000101`).\n",
            )
            _wtext(
                os.path.join(data_dir, "story.md"),
                "---\ntitle: Story\nlead: Intro\n---\n\n![Clip](/img/clip_story.jpg)\n",
            )
            _wtext(os.path.join(data_dir, "family_questions.json"), json.dumps({
                "callout": {"heading": "Have old photos?", "paragraphs": ["Please share."]},
                "sides": {"main": {"name": "Novaks", "questions": [{"title": "Forge photo?", "text": "Looking for photos.", "lines": ["novaks"]}]}},
            }))
            _wtext(os.path.join(data_dir, "website.json"), json.dumps({
                "title": "Novak Test",
                "gate": {"question": "Trade?", "answer": ["blacksmith", "smith"]},
                "cloudflare": {"worker": "novak-test"},
            }))

            r = _run_export(project, "--deploy")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)

            web = os.path.join(project, "web")
            site = _rjson(os.path.join(web, "src", "data", "site.json"))

            root_p = site["people"][site["root"]]
            self.assertEqual(root_p["sex"], "X")
            self.assertIn("rootChildren", root_p)
            self.assertNotIn("deti", root_p)
            self.assertEqual([c["name"] for c in root_p["rootChildren"]], ["Alice Novak", "Bob Novak"])

            p2 = site["people"]["john-novak-1890"]
            self.assertEqual(p2["occupation"], "blacksmith")
            self.assertEqual(p2["deathCause"], "pneumonia")
            self.assertIn("† 5 Mar 1960 Holice, pneumonia", p2["facts"])
            self.assertEqual(p2["summarySources"], ["Chronicle"])
            self.assertEqual(len(p2["signatures"]), 1)
            self.assertEqual(p2["houses"], ["holice-112"])
            self.assertEqual(p2["villages"], ["holice"])

            p3 = site["people"]["mary-kucera-1892"]
            self.assertEqual(p3["withoutRecord"], "destroyed parish book")
            self.assertIn("b_p2_1890", p3["mentions"])

            self.assertEqual(list(site["villages"].keys()), ["holice"])
            self.assertEqual(len(site["villages"]["holice"]["events"]), 1)
            self.assertNotIn("uuid:", site["villages"]["holice"]["events"][0]["sources"][0])
            self.assertEqual(site["villages"]["holice"]["houses"], ["holice-112"])

            self.assertEqual([h["slug"] for h in site["houses"]], ["holice-112"])
            h = site["houses"][0]
            self.assertEqual(h["people"], ["john-novak-1890"])
            self.assertEqual(h["villageSlug"], "holice")
            self.assertEqual(h["lineSlug"], "novaks")
            self.assertEqual(h["overlayMaps"], ["map_1840", "map_today"])
            self.assertTrue(h["maps"][0]["full"])
            self.assertEqual(len(h["photos"]), 1)
            self.assertEqual(h["photos"][0]["pair"]["img"], "house_now")

            self.assertEqual(len(site["signatures"]), 1)
            self.assertEqual(site["signatures"][0]["person"], "john-novak-1890")
            self.assertIn("callout", site["family_questions"])
            customs_gen = _rtext(os.path.join(web, "src", "generated", "customs.md"))
            self.assertNotIn("ANNO_", customs_gen)

            self.assertTrue(os.path.exists(os.path.join(web, "public", "img", "clip_story.jpg")))
            self.assertTrue(os.path.exists(os.path.join(web, "public", "full", "b_p2_1890.jpg")))
            self.assertTrue(os.path.exists(os.path.join(web, "public", "full", "map_1840.jpg")))
            self.assertFalse(os.path.exists(os.path.join(web, "public", "zdroje")))

            slugs_file = _rjson(os.path.join(data_dir, "slugs.json"))
            self.assertIn("novak-test", slugs_file)
            self.assertEqual(slugs_file["novak-test"]["2"], "john-novak-1890")
            self.assertEqual(site["issues"][0]["people"], ["martin-novak-1830"])


if __name__ == "__main__":
    unittest.main()

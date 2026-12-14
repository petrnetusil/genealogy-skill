"""Offline unit tests for tools/kramerius.py (ČDK + 5 regional libraries, MODS authors, pages, titles, books, UTF-16 OCR)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse

from helpers import TOOLS, load_tool


MODS_PUBLIC = """<?xml version="1.0" encoding="UTF-8"?>
<mods xmlns="http://www.loc.gov/mods/v3">
  <name type="personal">
    <namePart>Sedláček, August</namePart>
    <namePart type="date">1843-1926</namePart>
    <role><roleTerm>aut</roleTerm></role>
  </name>
  <originInfo><dateIssued>1895</dateIssued></originInfo>
</mods>
"""

MODS_PROTECTED = """<modsCollection xmlns="http://www.loc.gov/mods/v3"><mods>
<name type="personal"><namePart>Dubový, Ladislav</namePart><role><roleTerm type="code">aut</roleTerm></role></name>
<name type="personal"><namePart>Promberger, Romuald</namePart><namePart type="date">1893-1974</namePart></name>
<originInfo><dateIssued>[1946]</dateIssued></originInfo></mods></modsCollection>"""

SAMPLE_PAGE = {
    "pid": "uuid:00000000-0000-0000-0000-000000000001",
    "root.title": "Reichenberger Zeitung",
    "date.str": "1885",
    "page.number": "3",
    "licenses.facet": ["public"],
}


class TestKrameriusCore(unittest.TestCase):
    def setUp(self):
        self.k = load_tool("kramerius")

    def test_nk_query_expands_datum_begin_for_periodicals(self):
        self.assertEqual(
            self.k.nk_query('text_ocr:"Holice" AND datum_begin:[1860 TO 1920]'),
            'text_ocr:"Holice" AND (datum_begin:[1860 TO 1920] OR rok:[1860 TO 1920])',
        )
        self.assertEqual(self.k.nk_query("datum_begin:1911"), "(datum_begin:1911 OR rok:1911)")
        self.assertEqual(self.k.nk_query('text_ocr:"Holice"'), 'text_ocr:"Holice"')

    def test_cdk_query_translates_k5_fields_to_k7(self):
        self.assertEqual(
            self.k.cdk_query('root_title:"Národní listy" AND datum_begin:[1880 TO 1900] AND dostupnost:public'),
            'root.title:"Národní listy" AND date_range_start.year:[1880 TO 1900] AND accessibility:public',
        )

    def test_five_regional_libraries_outside_cdk(self):
        for code in ("kvkli", "kkvhb", "cbvk", "svkpk", "svkos"):
            self.assertIn(code, self.k.OUTSIDE_CDK)

    def test_text_url_prefers_nkp_against_cdk_403(self):
        pid = "uuid:46a59f60-b54f-4e45-a437-1e97a96ee41b"
        self.assertEqual(
            self.k.text_url(pid, ["mzk", "nkp"]),
            f"https://kramerius5.nkp.cz/search/api/v5.0/item/{pid}/streams/TEXT_OCR",
        )
        self.assertEqual(
            self.k.text_url(pid, ["vkol"]),
            f"https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0/items/{pid}/ocr/text",
        )

    def test_k7_api_from_url(self):
        self.assertEqual(
            self.k.k7_api_from_url("https://kramerius.msvk.cz/uuid/uuid:61f204ba-11c1-11e6-b8b1-001b63bd97ba"),
            self.k.OUTSIDE_CDK["svkos"][0],
        )
        self.assertEqual(self.k.k7_api_from_url("https://www.ceskadigitalniknihovna.cz/uuid/uuid:abc"), self.k.CDK)
        self.assertIsNone(self.k.k7_api_from_url("https://kramerius5.nkp.cz/view/uuid:abc"))
        self.assertIsNone(self.k.k7_api_from_url("uuid:61f204ba-11c1-11e6-b8b1-001b63bd97ba"))

    def test_authors_from_mods_and_copyright_end(self):
        authors, issued = self.k.authors_from_mods(MODS_PUBLIC)
        self.assertEqual(authors, [("Sedláček, August", "1843-1926", "aut")])
        self.assertEqual(issued, "1895")
        self.assertEqual(self.k.copyright_end(authors, issued)[0], 1926 + 71)

        authors2, issued2 = self.k.authors_from_mods(MODS_PROTECTED)
        self.assertEqual(authors2, [("Dubový, Ladislav", "", "aut"), ("Promberger, Romuald", "1893-1974", "")])
        self.assertEqual(issued2, "[1946]")
        year2, why2 = self.k.copyright_end(authors2, issued2)
        self.assertEqual(year2, 2045)
        self.assertIn("missing", why2)

        self.assertIsNone(self.k.copyright_end([("A", "", ""), ("B", "1800-1850", "")], None)[0])
        self.assertEqual(self.k.copyright_end([], "1890")[0], 1961)

    def test_death_year(self):
        self.assertEqual(self.k.death_year("1843-1903"), 1903)
        self.assertIsNone(self.k.death_year("1907-"))
        self.assertIsNone(self.k.death_year(""))
        self.assertEqual(self.k.death_year("zemř. 1932"), 1932)
        self.assertEqual(self.k.death_year("d. 1915"), 1915)
        self.assertEqual(self.k.death_year("† 1899"), 1899)

    def test_decode_ocr_utf16_and_utf8(self):
        text = "Jan Novák, Dlouhá 12, no. 24"
        for raw in (
            text.encode("utf-16"),
            text.encode("utf-16-le"),
            text.encode("utf-16-be"),
            text.encode("utf-8"),
            "\ufeff".encode("utf-8") + text.encode("utf-8"),
        ):
            self.assertEqual(self.k.decode_ocr(raw), text)

    def test_parse_server_and_page_uuid(self):
        args = ["--army", "text_ocr:Novak"]
        self.assertEqual(self.k.parse_server(args), (self.k.ARMY, True))
        self.assertEqual(args, ["text_ocr:Novak"])

        args2 = ["--server", "https://kramerius.army.cz/", "text_ocr:Novak"]
        self.assertEqual(self.k.parse_server(args2), ("https://kramerius.army.cz", True))

        for bad in ("http://kramerius.army.cz", "https://127.0.0.1", "https://example.org/path"):
            with self.assertRaises(SystemExit):
                self.k.parse_server(["--server", bad])

        self.assertEqual(
            self.k.page_uuid("https://kramerius5.nkp.cz/view/uuid:11111111-1111-1111-1111-111111111111?page=uuid:22222222-2222-2222-2222-222222222222"),
            "uuid:22222222-2222-2222-2222-222222222222",
        )
        with self.assertRaises(SystemExit):
            self.k.page_uuid("uuid:11111111-1111-1111-1111-111111111111@5")

    def test_cli_help_exits_zero(self):
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(TOOLS, "kramerius.py"), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn("--library", r.stdout)
        self.assertIn("--army", r.stdout)
        self.assertIn("--titles", r.stdout)


class TestKrameriusK7Mocked(unittest.TestCase):
    def setUp(self):
        self.k = load_tool("kramerius")
        self.kvk = self.k.OUTSIDE_CDK["kvkli"][0]
        self.queries = []

    def stub_k7(self, responses):
        def fake_get_k7(url):
            self.queries.append(url)
            for prefix, resp in responses:
                if url.startswith(prefix):
                    if isinstance(resp, int):
                        raise urllib.error.HTTPError(url, resp, "err", {}, None)
                    return resp if isinstance(resp, bytes) else json.dumps(resp).encode()
            raise AssertionError(f"Unexpected URL: {url}")

        self.k.get_k7 = fake_get_k7

    def run_capture(self, fn, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            res = fn(*args)
        return res, out.getvalue(), err.getvalue()

    def test_cdk_outage_warns_unsearched(self):
        self.stub_k7([(self.k.CDK, 500)])
        ok, _, err = self.run_capture(self.k.search_library, "text_ocr:Gablonz", "5", "vkol")
        self.assertFalse(ok)
        self.assertIn("UNSEARCHED", err)
        self.assertIn("--library kvkli", err)

    def test_all_searches_regional_libraries_when_cdk_fails(self):
        self.stub_k7(
            [(self.k.CDK, 500)]
            + [(api, {"response": {"numFound": 1, "docs": [SAMPLE_PAGE]}}) for api, _ in self.k.OUTSIDE_CDK.values()]
        )
        ok, out, err = self.run_capture(self.k.search_library, "text_ocr:Gablonz", "5", "all")
        self.assertFalse(ok)
        self.assertIn(SAMPLE_PAGE["pid"], out)
        self.assertIn("https://kramerius.kvkli.cz/uuid/<pid>", out)
        self.assertIn("UNSEARCHED", err)

    def test_direct_regional_library_omits_cdk_collection_filter(self):
        self.stub_k7([(self.kvk, {"response": {"numFound": 0, "docs": []}})])
        ok, _, _ = self.run_capture(self.k.search_library, "text_ocr:Gablonz", "5", "kvkli")
        self.assertTrue(ok)
        self.assertEqual(len(self.queries), 1)
        self.assertNotIn("cdk.collection%3A", self.queries[0])

    def test_text_falls_back_from_nkp_403_to_regional_library(self):
        pid = SAMPLE_PAGE["pid"]
        self.stub_k7([
            (self.k.CDK, {"response": {"docs": [{"pid": pid, "cdk.collection": ["nkp"]}]}}),
            (self.k.NK_API, 403),
            (self.kvk + f"items/{pid}/ocr/text", "Gablonz am Neisse".encode()),
        ])
        _, out, _ = self.run_capture(self.k.text_k7, pid, "Gablonz")
        self.assertIn('1 matches for "Gablonz"', out)

    def test_pages_breakdown_and_pid_output(self):
        book = "uuid:00000000-0000-0000-0000-00000000000a"
        docs = [
            {
                "pid": f"uuid:00000000-0000-0000-0000-00000000000{i}",
                "page.number": str(i + 1),
                "rels_ext_index.sort": i,
                "own_parent.pid": book,
                "own_parent.title": "Fire Register",
            }
            for i in (0, 1, 2, 5)
        ]
        counts = {
            "response": {"numFound": 6},
            "facet_counts": {"facet_queries": {self.k.PUBLIC_FILTER: 4, self.k.DNNT_FILTER: 0}},
        }
        self.stub_k7([
            (self.kvk + "search?q=root.pid%3A%22" + book.replace(":", "%3A") + "%22+AND+model%3Apage&rows=0", counts),
            (self.kvk, {"response": {"docs": docs}}),
        ])
        self.k.find_pid = lambda pid, fl: (self.kvk, {"pid": book, "root.pid": book})
        _, out, _ = self.run_capture(self.k.pages, book)
        self.assertIn("pages 6: public 4, after login at ndk.cz (DNNT) 0, library-only 2", out)
        self.assertIn("Fire Register: p. 1–3, 6", out)
        self.assertIn(f'root.pid:"{book}" AND text_ocr:Word\' 50 --library kvkli', out)

    def test_page_ranges_double_scanned_volume(self):
        docs = [
            {"page.number": n, "rels_ext_index.sort": i, "page.index": i % 2 + 1, "own_parent.pid": "v", "own_parent.title": "Book"}
            for i, n in enumerate(["1", "2", "1", "2"])
        ]
        self.assertEqual(self.k.page_ranges(docs), [("Book", [("1", "2")])])

    def test_titles_and_books(self):
        self.stub_k7([(
            self.k.CDK,
            {"response": {"numFound": 393}, "facet_counts": {"facet_fields": {"root.title": ["Prager Zeitung", 274, "Bohemia", 96]}}},
        )])
        ok, out, _ = self.run_capture(self.k.titles, "text_ocr:Gablonz", "30")
        self.assertTrue(ok)
        self.assertIn("    274 | Prager Zeitung", out)

        self.stub_k7([(
            self.k.CDK,
            {"response": {"numFound": 1, "docs": [{"pid": "uuid:1", "title.search": "Paměti žamberské.", "licenses.facet": ["public"]}]}},
        )])
        ok2, out2, _ = self.run_capture(self.k.books, ["Žamber", "senftenb"], "50")
        self.assertTrue(ok2)
        self.assertIn("titles.search:žamber* OR titles.search:senftenb*", urllib.parse.unquote_plus(self.queries[-1]))
        self.assertIn("Paměti žamberské. | uuid:1 | public", out2)

    def test_download_image_refuses_overwrite_and_saves_jpeg(self):
        jpg = b"\xff\xd8\xff\xe0" + b"\x00" * 16 + b"\xff\xd9"
        self.k.fetch_k5 = lambda base, url: jpg
        with tempfile.TemporaryDirectory() as tmp:
            out_file = os.path.join(tmp, "page.jpg")
            _, out, _ = self.run_capture(
                self.k.download_image, self.k.NKP, "uuid:11111111-1111-1111-1111-111111111111", out_file
            )
            self.assertIn("saved:", out)
            self.assertTrue(os.path.exists(out_file))
            with self.assertRaises(SystemExit):
                self.k.download_image(self.k.NKP, "uuid:11111111-1111-1111-1111-111111111111", out_file)


if __name__ == "__main__":
    unittest.main()

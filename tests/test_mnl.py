"""Offline unit tests for tools/mnl.py (search, card parsing, 1828 32-char hex IDs & HTR, cache, local search).

Origin: adapted from dano6/rodokmen-skill (MIT licence).
Zero live HTTP requests: `mnl.fetch` is mocked and `POLITE_STATE` / `CACHE_DIR` use temporary directories.
"""
import atexit
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from helpers import SKILL, TOOLS, load_tool

_POLITE_TMP = tempfile.mkdtemp(prefix="mnl_polite_")
os.environ["POLITE_STATE"] = _POLITE_TMP
atexit.register(lambda: shutil.rmtree(_POLITE_TMP, ignore_errors=True))

mnl = load_tool("mnl")

SEARCH_HTML_P1 = r"""
<html><body>
<script>
var results = [
  {"resultTileFile":"Tasz\u00e1r","itemAttribute":"Somogy","datasheetURL":"\/adatbazis\/az-1715_-evi-orszagos-osszeiras\/adatlap\/2484?search=1"},
  {"resultTileFile":"Tasz\u00e1r (dupl)","datasheetURL":"\/adatbazis\/az-1715_-evi-orszagos-osszeiras\/adatlap\/2484?search=2"},
  {"title":"Tasz\u00e1rpuszta","helyseg":"Somogy","datasheetURL":"\/adatbazis\/az-1715_-evi-orszagos-osszeiras\/adatlap\/2485"}
];
</script>
<a href="/adatbazis/az-1715_-evi-orszagos-osszeiras/kereses?page=2" class="pager next">Next</a>
</body></html>
"""

SEARCH_HTML_P2 = r"""
<html><body>
<script>
var results = [
  {"resultTileFile":"Tasz\u00e1r","datasheetURL":"\/adatbazis\/az-1715_-evi-orszagos-osszeiras\/adatlap\/2484"},
  {"resultTileFile":"Kis-Tasz\u00e1r","datasheetURL":"\/adatbazis\/az-1715_-evi-orszagos-osszeiras\/adatlap\/3001"}
];
</script>
<a href="javascript:void(0)" class="next">Next</a>
</body></html>
"""

SEARCH_HTML_FALLBACK = """
<html><body>
  <a href="/adatbazis/az-1720_-evi-orszagos-osszeiras/adatlap/501">Card 501</a>
  <a href="/adatbazis/az-1720_-evi-orszagos-osszeiras/adatlap/501">Duplicate</a>
  <a href="/adatbazis/az-1720_-evi-orszagos-osszeiras/adatlap/502">Card 502</a>
</body></html>
"""

CARD_HTML = """
<table>
  <tr><th>Helység:</th><td>Taszár</td></tr>
  <tr><th>Kötet:</th><td>Somogy</td></tr>
  <tr><th>Kötet:</th><td>III. kötet</td></tr>
  <tr><th>Személynév:</th><td>Kovács János; 123; Lipták István ; Horváth Pál</td></tr>
</table>
<div>
  <a href="/imgview/az-1715_-evi-orszagos-osszeiras/2484/10">10</a>
  <a href="/imgview/az-1715_-evi-orszagos-osszeiras/2484/2">2</a>
  <a href="/imgview/az-1715_-evi-orszagos-osszeiras/2484/2">2 dup</a>
</div>
"""


class TestMnl(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_mnl_"))
        self.orig_cache = mnl.CACHE_DIR
        mnl.CACHE_DIR = self.tmp / "mnl_cache"

    def tearDown(self):
        mnl.CACHE_DIR = self.orig_cache
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_norm_clean_and_search_url(self):
        self.assertTrue(self.orig_cache.is_absolute())
        self.assertEqual(self.orig_cache, Path(SKILL) / "work" / "mnl")
        self.assertEqual(mnl.norm("Kovács-Tóth Ágnes"), "kovacs-toth agnes")
        self.assertEqual(mnl.clean("<div>Hello&nbsp; <b>World</b></div>"), "Hello World")

        u = mnl._search_url("1715", "Taszár")
        parsed = urllib.parse.urlsplit(u)
        self.assertEqual(parsed.path, "/adatbazis/az-1715_-evi-orszagos-osszeiras/kereses")
        term = urllib.parse.parse_qs(parsed.query)["term"][0]
        payload = json.loads(base64.b64decode(term).decode("utf-8"))
        self.assertEqual(payload["q"], "Taszár")
        self.assertEqual(payload["sort"], "score")
        self.assertEqual(payload["fq"]["db_id"], mnl.DBS["1715"][1])

    def test_parse_search_hits_pager_and_search_db(self):
        hits1 = mnl._parse_search_hits(SEARCH_HTML_P1, "1715")
        self.assertEqual([h["id"] for h in hits1], ["2484", "2485"])
        self.assertEqual(hits1[0]["label"], "Taszár — Somogy")
        self.assertEqual(hits1[1]["label"], "Taszárpuszta — Somogy")

        hits_fb = mnl._parse_search_hits(SEARCH_HTML_FALLBACK, "1720")
        self.assertEqual([h["id"] for h in hits_fb], ["501", "502"])

        self.assertEqual(
            mnl._next_page_url(SEARCH_HTML_P1, "https://adatbazisokonline.mnl.gov.hu/kereses"),
            "https://adatbazisokonline.mnl.gov.hu/adatbazis/az-1715_-evi-orszagos-osszeiras/kereses?page=2",
        )
        self.assertIsNone(mnl._next_page_url(SEARCH_HTML_P2, "https://adatbazisokonline.mnl.gov.hu/x"))
        html_kov = '<a href="/kereses?page=3"><span>Következő</span></a>'
        self.assertEqual(
            mnl._next_page_url(html_kov, "https://adatbazisokonline.mnl.gov.hu/x"),
            "https://adatbazisokonline.mnl.gov.hu/kereses?page=3",
        )

        with mock.patch.object(mnl, "fetch", side_effect=[SEARCH_HTML_P1, SEARCH_HTML_P2]):
            all_hits = mnl.search_db("1715", "Taszár", max_pages=2)
        self.assertEqual([h["id"] for h in all_hits], ["2484", "2485", "3001"])

        with mock.patch.object(mnl, "fetch", side_effect=[SEARCH_HTML_P1, SEARCH_HTML_P2]):
            one_page = mnl.search_db("1715", "Taszár", max_pages=1)
        self.assertEqual([h["id"] for h in one_page], ["2484", "2485"])

    def test_parse_card_html_ref_and_match_surnames(self):
        card = mnl.parse_card_html("1715", "2484", CARD_HTML)
        self.assertEqual(card["fields"]["Helység"], "Taszár")
        self.assertEqual(card["fields"]["Kötet"], "Somogy | III. kötet")
        self.assertEqual(card["taxpayers"], ["Kovács János", "Lipták István", "Horváth Pál"])
        self.assertEqual(
            card["imgviews"],
            [
                "https://adatbazisokonline.mnl.gov.hu/imgview/az-1715_-evi-orszagos-osszeiras/2484/2",
                "https://adatbazisokonline.mnl.gov.hu/imgview/az-1715_-evi-orszagos-osszeiras/2484/10",
            ],
        )

        self.assertEqual(mnl.parse_card_ref("1715", "2484"), ("1715", "2484"))
        self.assertEqual(
            mnl.parse_card_ref("https://adatbazisokonline.mnl.gov.hu/adatbazis/urbaria-et-conscriptiones/adatlap/99"),
            ("e156", "99"),
        )
        for bad in (("9999", "1"), ("1715", "abc"), ("https://example.com/nope", None)):
            with self.assertRaises(SystemExit):
                mnl.parse_card_ref(*bad)

        matches = mnl.match_surnames(card, ["Kovacs", "Liptak"])
        self.assertEqual(matches, [("Kovacs", "Kovács János"), ("Liptak", "Lipták István")])

        card_no_tp = {"fields": {"Helység": "Felsőszeli", "Tárgy": "Urbárium Horváth"}, "taxpayers": []}
        self.assertEqual(len(mnl.match_surnames(card_no_tp, ["Horvath"])), 1)

    def test_fetch_blocks_static(self):
        with self.assertRaises(SystemExit) as ctx:
            mnl.fetch("https://adatbazisokonline.mnl.gov.hu/static/test.jpg")
        self.assertIn("robots.txt", str(ctx.exception))

    def test_cache_download_and_local_search(self):
        with mock.patch.object(mnl, "fetch", return_value=CARD_HTML) as m_fetch:
            c1, cached1 = mnl.load_or_fetch_card("1715", "2484")
            self.assertFalse(cached1)
            self.assertEqual(m_fetch.call_count, 1)

            c2, cached2 = mnl.load_or_fetch_card("1715", "2484")
            self.assertTrue(cached2)
            self.assertEqual(c2["id"], c1["id"])
            self.assertEqual(m_fetch.call_count, 1)

            _, cached3 = mnl.load_or_fetch_card("1715", "2484", refresh=True)
            self.assertFalse(cached3)
            self.assertEqual(m_fetch.call_count, 2)

        report = self.tmp / "report.md"
        args_dl = SimpleNamespace(
            db="1715",
            query="Taszár",
            pages=1,
            limit=5,
            surnames="Kovacs",
            output=str(report),
            refresh=False,
        )
        card_html_2 = CARD_HTML.replace("Taszár", "Kis-Taszár").replace("2484", "2485")
        with mock.patch.object(mnl, "fetch", side_effect=[SEARCH_HTML_P1, card_html_2]):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                mnl.cmd_download(args_dl)

        rep_txt = report.read_text(encoding="utf-8")
        self.assertIn('# MNL 1715 National Tax Census — query "Taszár"', rep_txt)
        self.assertIn("`Kovács János`", rep_txt)
        self.assertIn("[p. 1](https://adatbazisokonline.mnl.gov.hu/imgview/az-1715_-evi-orszagos-osszeiras/2484/2)", rep_txt)

        out_loc = io.StringIO()
        with redirect_stdout(out_loc):
            mnl.cmd_local(SimpleNamespace(term="liptak", db="1715"))
        self.assertIn("[1715:2484]", out_loc.getvalue())
        self.assertIn("Lipták István", out_loc.getvalue())

        out_other = io.StringIO()
        with redirect_stdout(out_other), redirect_stderr(io.StringIO()):
            mnl.cmd_local(SimpleNamespace(term="liptak", db="1828"))
        self.assertEqual(out_other.getvalue(), "")

        cp = mnl.cache_path("1715", "2484")
        cp.write_text("{broken-json", encoding="utf-8")
        with mock.patch.object(mnl, "fetch", return_value=CARD_HTML) as m_refetch:
            c_rec, cached_rec = mnl.load_or_fetch_card("1715", "2484")
        self.assertFalse(cached_rec)
        self.assertEqual(m_refetch.call_count, 1)
        self.assertEqual(c_rec["id"], "2484")
        self.assertEqual(json.loads(cp.read_text(encoding="utf-8"))["id"], "2484")

    def test_1828_hex_id_search_card_htr_and_local(self):
        hex1 = "D2D2FB1E8BBD4F1B24E2650E85A87DA0"
        hex2 = "E6A6F108ABAA4C893B8B1E22A4FCE217"
        search_1828 = (
            '{"docSRC":"\\/hwrview\\/1828\\/' + hex1 + '\\/?search=Kakas",'
            '"resultTileFile":"Szepes - Kakas-Lomnicz (41)",'
            '"datasheetURL":"\\/adatbazis\\/az-1828-evi-orszagos-osszeiras\\/adatlap\\/' + hex1 + '?search=Kakas"}'
        )
        hits = mnl._parse_search_hits(search_1828, "1828")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], hex1)
        self.assertEqual(hits[0]["label"], "Szepes - Kakas-Lomnicz (41)")

        hits_fb = mnl._parse_search_hits(f'<a href="/hwrview/1828/{hex2}/">page</a>', "1828")
        self.assertEqual([h["id"] for h in hits_fb], [hex2])

        self.assertEqual(mnl.parse_card_ref("1828", hex1), ("1828", hex1))
        self.assertEqual(
            mnl.parse_card_ref(f"https://adatbazisokonline.mnl.gov.hu/hwrview/1828/{hex1}/"),
            ("1828", hex1),
        )
        self.assertEqual(
            mnl.parse_card_ref(f"https://adatbazisokonline.mnl.gov.hu/adatbazis/az-1828-evi-orszagos-osszeiras/adatlap/{hex1}"),
            ("1828", hex1),
        )
        with self.assertRaises(SystemExit):
            mnl.parse_card_ref("1715", hex1)

        adatlap_1828 = (
            "<table>"
            "<tr><th>Megye:</th><td>Szepes vármegye</td></tr>"
            "<tr><th>Település:</th><td>Kakas-Lomnicz</td></tr>"
            "</table>"
            f'<a href="/hwrview/1828/{hex1}/">HTR</a>'
        )
        htr_json = json.dumps(
            {
                "866-582-164-72": {"80.0": "Lukatsch", "19.3": "Lukatssch"},
                "868-444-108-71": {"68.0": "Georgius", "29.9": "Georg"},
                "1719-421-85-71": {"47.5": "Sohannes", "37.2": "Johannes"},
                "1721-538-144-72": {"60.3": "Stunyak", "39.6": "Szunyak", "8.7": "Stunyák"},
            },
            ensure_ascii=False,
        )
        hwrview_1828 = (
            '<div class="hwr-docTitle"><a href="#">AOL • Szepes vármegye/Kakas-Lomnicz (41) – 8</a></div>'
            f"<script>const o = JSON.parse('{htr_json}');</script>"
        )

        with mock.patch.object(mnl, "fetch", side_effect=[adatlap_1828, hwrview_1828]) as m_fetch:
            card, cached = mnl.load_or_fetch_card("1828", hex1)
        self.assertFalse(cached)
        self.assertEqual(
            [c.args[0] for c in m_fetch.call_args_list],
            [
                f"https://adatbazisokonline.mnl.gov.hu/adatbazis/az-1828-evi-orszagos-osszeiras/adatlap/{hex1}",
                f"https://adatbazisokonline.mnl.gov.hu/hwrview/1828/{hex1}/",
            ],
        )
        self.assertEqual(card["fields"]["Település"], "Kakas-Lomnicz")
        self.assertEqual(card["fields"]["Cím"], "Szepes vármegye/Kakas-Lomnicz (41) – 8")
        self.assertEqual(card["taxpayers"], ["Georgius Lukatsch", "Sohannes Stunyak"])
        self.assertEqual(card["imgviews"], [f"https://adatbazisokonline.mnl.gov.hu/hwrview/1828/{hex1}/"])

        self.assertEqual(mnl.match_surnames(card, ["Stunyak"]), [("Stunyak", "Sohannes Stunyak")])
        self.assertEqual(mnl.match_surnames(card, ["Szunyak"]), [("Szunyak", "Sohannes Stunyak (HTR alt: Szunyak)")])

        out_loc = io.StringIO()
        with redirect_stdout(out_loc):
            mnl.cmd_local(SimpleNamespace(term="szunyak", db="1828"))
        self.assertIn(f"[1828:{hex1}] Kakas-Lomnicz", out_loc.getvalue())
        self.assertIn("Sohannes Stunyak (HTR alt: Szunyak)", out_loc.getvalue())

        out_card = io.StringIO()
        with redirect_stdout(out_card):
            mnl.cmd_card(SimpleNamespace(ref="1828", id=hex1, surnames="Stunyak", scans=False, refresh=False))
        self.assertIn("Kakas-Lomnicz (Szepes vármegye)", out_card.getvalue())
        self.assertIn("Sohannes Stunyak", out_card.getvalue())

    def test_cli_help_exits_zero(self):
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(TOOLS, "mnl.py"), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn("mnl.py search", r.stdout)
        self.assertIn("mnl.py card", r.stdout)
        self.assertIn("mnl.py local", r.stdout)


if __name__ == "__main__":
    unittest.main()

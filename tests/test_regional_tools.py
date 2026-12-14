"""Offline unit tests for regional & pan-European tools + --help smoke tests (zero live network calls)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from helpers import SyntheticData, TOOLS, load_tool

commons = load_tool("commons")
europeana = load_tool("europeana")
akon = load_tool("akon")
ddb = load_tool("ddb")
heimatbuch = load_tool("heimatbuch")
geolab = load_tool("geolab")
narp = load_tool("narp")
prague_police = load_tool("prague_police")
anno_snap = load_tool("anno_snap")
dnnt = load_tool("dnnt")
health = load_tool("health")


OWNED_TOOLS = (
    "aron_search", "aron_img", "portafontium", "dnnt", "prague_police", "anno_snap", "health",
    "commons", "europeana", "akon", "ddb", "heimatbuch", "geolab", "libraries", "narp", "bernirula",
)


class _FakeHttpResp:
    def __init__(self, body):
        self._body = body if isinstance(body, bytes) else body.encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestHelpSmoke(unittest.TestCase):
    def test_all_owned_tools_respond_to_help_without_network(self):
        for name in OWNED_TOOLS:
            path = os.path.join(TOOLS, f"{name}.py")
            with self.subTest(tool=name):
                res = subprocess.run(
                    [sys.executable, "-I", path, "--help"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                )
                out = res.stdout + res.stderr
                self.assertIn(f"{name}.py", out)
                self.assertNotIn("Traceback", out)


class TestCommons(unittest.TestCase):
    def test_place_category_disambiguates_via_places_json_and_walks_history_first(self):
        with SyntheticData() as d:
            d.file("data/places.json", {"Gent": {"lat": 51.0543, "lon": 3.7174}})
            coords = commons.place_coords("Gent", data_dir=d.data)
            self.assertEqual(coords, (51.0543, 3.7174))

            def fake_api(url, **par):
                if par.get("action") == "wbsearchentities":
                    return {"search": [{"id": "Q1", "label": "Gent"}, {"id": "Q2", "label": "Gent"}]}
                if par.get("action") == "wbgetentities":
                    return {
                        "entities": {
                            "Q1": {
                                "claims": {
                                    "P373": [{"mainsnak": {"datavalue": {"value": "Ghent"}}}],
                                    "P625": [{"mainsnak": {"datavalue": {"value": {"latitude": 51.054, "longitude": 3.717}}}}],
                                },
                                "descriptions": {"en": {"value": "city in Belgium"}},
                            },
                            "Q2": {
                                "claims": {
                                    "P373": [{"mainsnak": {"datavalue": {"value": "Gent (Minnesota)"}}}],
                                    "P625": [{"mainsnak": {"datavalue": {"value": {"latitude": 43.7, "longitude": -92.9}}}}],
                                },
                                "descriptions": {"en": {"value": "unincorporated community in USA"}},
                            },
                        }
                    }
                cat = par.get("gcmtitle")
                if cat == "Category:Ghent":
                    return {
                        "query": {
                            "pages": [
                                {"title": "Category:People of Ghent"},
                                {"title": "Category:History of Ghent"},
                                {"title": "File:Modern_2020.jpg", "imageinfo": [{"extmetadata": {"DateTimeOriginal": {"value": "2020"}}}]},
                            ]
                        }
                    }
                return {
                    "query": {
                        "pages": [
                            {"title": "File:Ghent_1905.jpg", "imageinfo": [{"extmetadata": {
                                "DateTimeOriginal": {"value": "1905"},
                                "LicenseShortName": {"value": "CC BY 4.0"},
                            }}]},
                        ]
                    }
                }

            with mock.patch.object(commons, "api", side_effect=fake_api):
                cat, desc = commons.place_category("Gent", data_dir=d.data)
                self.assertEqual(cat, "Category:Ghent")
                self.assertIn("Belgium", desc)
                seen, found = commons.walk(cat, 1000, 1960, 10)
            self.assertIn("Category:History of Ghent", seen)
            self.assertNotIn("Category:People of Ghent", seen)
            self.assertEqual([f[1] for f in found], ["File:Ghent_1905.jpg"])


class TestEuropeanaAndAkon(unittest.TestCase):
    def test_europeana_geocoding_fallback_places_json_and_nominatim(self):
        with SyntheticData() as d:
            d.file("data/places.json", {"Bruges": {"lat": 51.2093, "lon": 3.2247, "osm": "Brugge, Belgium"}})
            lat, lon, desc = europeana.resolve_location("Bruges", data_dir=d.data)
            self.assertEqual((lat, lon, desc), (51.2093, 3.2247, "Brugge, Belgium"))

            with mock.patch("places.geocode", return_value=(48.2082, 16.3738, "Wien, Austria", True)), \
                 mock.patch("places.default_query", return_value="Wien, Austria"):
                lat2, lon2, desc2 = europeana.resolve_location("Wien", data_dir=d.data)
            self.assertEqual((lat2, lon2, desc2), (48.2082, 16.3738, "Wien, Austria"))

        q = europeana.build_query(["Wien"], 48.2082, 16.3738, radius_km=2)
        self.assertIn("pl_wgs84_pos_lat:", q)
        self.assertEqual(europeana.short_licence("http://creativecommons.org/publicdomain/mark/1.0/"), "PDM")

    def test_akon_fallback_geohash_and_search(self):
        with SyntheticData() as d:
            d.file("data/places.json", {"Graz": {"lat": 47.0707, "lon": 15.4395}})
            lat, lon, _ = akon.resolve_location("Graz", data_dir=d.data)
            self.assertEqual((lat, lon), (47.0707, 15.4395))
            self.assertEqual(len(akon.geohash(lat, lon)), 12)
        cards = [
            {"akon_id": "AK1", "city": "Graz", "year": "1905", "latitude": "47.071", "longitude": "15.440", "date": "gelaufen 1905"},
            {"akon_id": "AK2", "city": "Salzburg", "year": "1910", "latitude": "47.809", "longitude": "13.055", "date": "vor 1910"},
        ]
        hits = akon.find_cards(cards, lat=47.0707, lon=15.4395, place="Graz", radius_km=3)
        self.assertEqual([k["akon_id"] for _, k in hits], ["AK1"])
        self.assertEqual(akon.card_date(cards[0]), "postmarked 1905")
        self.assertEqual(akon.card_date(cards[1]), "before 1910")


class TestDdbAndHeimatbuch(unittest.TestCase):
    def test_ddb_query_dates_and_detail(self):
        q = ddb.build_query(["Eger", "Cheb"], (1900, 1920))
        self.assertIn('place:"Eger"', q)
        self.assertIn("begin_time:[", q)
        item = {"id": "DDB1", "label": ["Marktplatz"], "place": ["Cheb", "Eger"], "begin_time": [ddb.day_ordinal(1910, 5, 1)],
                "dataprovider_fct": ["Foto Marburg"], "license": ["http://creativecommons.org/licenses/by-sa/4.0/"]}
        self.assertEqual(ddb.item_year(item), 1910)
        self.assertEqual(ddb.item_place(item, ["Eger"]), "Eger")
        with mock.patch.object(ddb, "api", return_value={"response": {"docs": [item]}}):
            lines = ddb.detail("DDB1")
        self.assertTrue(any("CC BY-SA" in r for r in lines))

    def test_heimatbuch_sru_threshold_and_house_marker(self):
        xml_45 = (
            '<?xml version="1.0"?><srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/" '
            'xmlns:oai="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<srw:numberOfRecords>45</srw:numberOfRecords></srw:searchRetrieveResponse>'
        )
        xml_2 = (
            '<?xml version="1.0"?><srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/" '
            'xmlns:oai="http://www.openarchives.org/OAI/2.0/oai_dc/" xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<srw:numberOfRecords>2</srw:numberOfRecords><srw:records><srw:record><srw:recordData><oai:dc>'
            '<dc:title>Häuserverzeichnis Eger</dc:title><dc:date>1980</dc:date>'
            '<dc:identifier xsi:type="dnb:IDN">999</dc:identifier>'
            '</oai:dc></srw:recordData></srw:record></srw:records></srw:searchRetrieveResponse>'
        )
        with mock.patch.object(heimatbuch, "sru", side_effect=[xml_45, xml_2]):
            books, total, local_only = heimatbuch.search(["Eger"])
        self.assertTrue(local_only)
        self.assertEqual(total, 2)
        self.assertTrue(heimatbuch.format_row(books[0]).startswith("⌂"))
        self.assertIn("data/archive_requests.md", heimatbuch.where_to_borrow(["Eger"]))


class TestGeolabAndNarp(unittest.TestCase):
    def test_geolab_parse_tiles_and_citation(self):
        html = '{"tilesBase":"https://geolab.cz/t/","index":{"src":"/idx.png"},"sheets":[{"code":"O_10_I","width":"1000","height":"800","tileSize":"256"}]}'
        base, idx, sheets = geolab.parse_series(html)
        self.assertEqual(base, "https://geolab.cz/t/")
        self.assertEqual(idx, "/idx.png")
        self.assertIn("O_10_I", sheets)
        tiles, size = geolab.tiles_for_crop(1000, 800, 256, 0, 0.0, 0.0, 0.5, 0.5)
        self.assertGreater(len(tiles), 0)
        self.assertEqual(size[:2], (500, 400))
        self.assertIn("Kriegsarchiv", geolab.citation("2vm-mo", "O_10_I"))

    def test_narp_search_and_detail(self):
        with mock.patch.object(narp.aron_search, "post", return_value={"count": 1, "items": [{"id": "f1", "name": "SOkA Písek: Archiv obce"}]}):
            items, count = narp.search("Test")
        self.assertEqual(count, 1)
        self.assertIn("SOkA Písek", "\n".join(narp.format_fonds(items)))
        detail_doc = {
            "id": "f1",
            "name": "SOkA Písek: Archiv obce",
            "parts": [{"items": [
                {"type": "TITLE", "value": "Archiv obce"},
                {"type": "UNIT~DATE", "value": json.dumps({"from": 1850, "to": 1945})},
                {"type": "CISLO~NAD", "value": "42"},
            ]}],
        }
        lines = narp.describe_fonds(detail_doc)
        self.assertIn("NAD no.: 42", "\n".join(lines))
        self.assertIn("1850–1945", lines[0])


class TestUpgradedRegionalFixes(unittest.TestCase):
    def test_prague_police_accepts_uppercase_jpg(self):
        card_html = (
            '<div>záznam č. 1</div>'
            '<div class="seznam_lidi"><div><strong>Novak Jan (1870)</strong></div></div>'
            '<img src="images/123-45.JPG">'
        )
        with SyntheticData() as d:
            out_jpg = os.path.join(d.root, "card.jpg")
            with mock.patch.object(prague_police, "get", return_value=card_html), \
                 mock.patch.object(prague_police._op, "open", return_value=_FakeHttpResp(b"\xff\xd8\xff\xe0JPEG")), \
                 contextlib.redirect_stdout(io.StringIO()):
                prague_police.card("sess1", "1", out_jpg, ("Novak", "Jan", "1860", "1880", None))
            self.assertTrue(os.path.exists(out_jpg))

    def test_anno_snap_empty_snippet_pages_and_missing_iiif_messages(self):
        with mock.patch.object(anno_snap.urllib.request, "urlopen", return_value=_FakeHttpResp('{"snippetPages": []}')):
            with self.assertRaises(SystemExit) as ctx1:
                anno_snap.main(["ANNO_1", "Novak", "out.jpg"])
        self.assertIn("was not found in issue ANNO_1", str(ctx1.exception))

        no_iiif = '{"snippetPages": [{"page": 1, "snippets": [{"imageURL": "https://example.org/no_iiif"}]}]}'
        with mock.patch.object(anno_snap.urllib.request, "urlopen", return_value=_FakeHttpResp(no_iiif)):
            with self.assertRaises(SystemExit) as ctx2:
                anno_snap.main(["ANNO_1", "Novak", "out.jpg"])
        self.assertIn("usable page crop", str(ctx2.exception))

    def test_dnnt_utf16_decode_js_unpack_and_address(self):
        self.assertEqual(dnnt.decode_ocr("Český text".encode("utf-16-le")), "Český text")
        self.assertEqual(dnnt.decode_ocr("Český text".encode("utf-16")), "Český text")
        self.assertEqual(dnnt.decode_ocr("Český text".encode("utf-8")), "Český text")

        with SyntheticData() as d:
            ocr_dir = os.path.join(d.root, "ocr")
            js_file = d.file("js_out.json", json.dumps({"p1": {"status": 200, "text": "Dlou-\nhá čp. 14 Jan Novák"}}))
            with contextlib.redirect_stdout(io.StringIO()):
                dnnt.unpack(js_file, ocr_dir)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                dnnt.address(ocr_dir, "Dlouhá", ["14"])
            self.assertIn("1 hits.", buf.getvalue())

    def test_health_removes_ahmp_and_checks_new_portals(self):
        portals = [c[0] for c in health.CHECKS]
        self.assertNotIn("ahmp", portals)
        for expected in ("cuzk", "narp", "mnl", "libraries"):
            self.assertIn(expected, portals)
        self.assertIn("--quick", health.__doc__)


if __name__ == "__main__":
    unittest.main()

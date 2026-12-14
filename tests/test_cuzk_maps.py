"""Offline unit tests for tools/cuzk_maps.py (ArcGIS sheets/rasters/export/series/LMS, CENIA, orthophoto, RÚIAN, HTTP error handling)."""
import contextlib
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from helpers import SyntheticData, TOOLS, load_tool


def make_jpeg(mg, rgb):
    return subprocess.check_output([mg, "-size", "20x20", f"xc:{rgb}", "jpg:-"])


class TestCuzkMaps(unittest.TestCase):
    def setUp(self):
        self.c = load_tool("cuzk_maps")

    def run_capture(self, fn, *args, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            res = fn(*args, **kwargs)
        return res, out.getvalue()

    def test_urls_and_sql_safe(self):
        self.assertTrue(self.c.RUIAN.startswith("https://ags.cuzk.gov.cz/"))
        self.assertEqual(self.c._sql_safe("B2_a_4C_518"), "B2_a_4C_518")
        cleaned = self.c._sql_safe("abc'; DROP TABLE x; -- /* comment */")
        for forbidden in ("'", ";", "--", "/*", "*/"):
            self.assertNotIn(forbidden, cleaned)
        self.assertEqual(cleaned, "abc DROP TABLE x   comment")
        self.assertEqual(self.c._sql_safe("line1\r\nline2\x00"), "line1line2")
        self.assertEqual(self.c._sql_safe(None), "")

    def test_get_handles_incomplete_read_http_exception_oserror_and_bad_json(self):
        class BrokenResp:
            def __init__(self, exc=None, data=b""):
                self._exc = exc
                self._data = data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                if self._exc is not None:
                    raise self._exc
                return self._data

        for exc in (
            http.client.IncompleteRead(b"partial"),
            http.client.RemoteDisconnected("closed"),
            OSError("timed out"),
        ):
            with mock.patch.object(
                self.c.urllib.request, "urlopen", return_value=BrokenResp(exc=exc)
            ):
                with self.assertRaises(SystemExit) as ctx:
                    self.c.get("https://ags.cuzk.gov.cz/test")
                msg = str(ctx.exception)
                self.assertIn(type(exc).__name__, msg)
                self.assertIn("do not retry in a loop", msg)

        with mock.patch.object(
            self.c.urllib.request, "urlopen", return_value=BrokenResp(data=b"<html>502 Bad Gateway</html>")
        ):
            with self.assertRaises(SystemExit) as ctx:
                self.c.get("https://gis.cenia.cz/test", binary=False)
            self.assertIn("invalid JSON", str(ctx.exception))

    def test_viewer_types_and_viewer_url(self):
        self.assertIn(("B2_d_1", "vykazyPloch"), self.c.VIEWER_TYPES)
        self.assertIn(("D7_", "topo1952"), self.c.VIEWER_TYPES)
        self.assertIn(("D8_", "zm"), self.c.VIEWER_TYPES)
        self.assertEqual(
            self.c.viewer_url("D7_2__M-33-114-C-a-2"),
            "https://ags.cuzk.gov.cz/archiv/openmap.html?typ=topo1952&idrastru=D7_2__M-33-114-C-a-2",
        )
        self.assertEqual(
            self.c.viewer_url("D8_1_1_32-24-05_2018"),
            "https://ags.cuzk.gov.cz/archiv/openmap.html?typ=zm&idrastru=D8_1_1_32-24-05_2018",
        )
        self.assertEqual(
            self.c.viewer_url("B2_d_1C_518"),
            "https://ags.cuzk.gov.cz/archiv/openmap.html?typ=vykazyPloch&idrastru=B2_d_1C_518",
        )
        self.assertEqual(self.c.viewer_url("UNKNOWN_RASTER"), self.c.REFERER)

    def test_export_writes_jpeg_and_prints_viewer_link(self):
        jpg = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"

        def fake_archive(path, params, binary=False):
            if path.endswith("query"):
                return {
                    "features": [{
                        "attributes": {"OBJECTID": 42, "Name": "D7_2__M-33-114-C-a-2"},
                        "geometry": {"rings": [[[0, 0], [100, 0], [100, 100], [0, 100]]]},
                    }]
                }
            return jpg

        self.c.archive = fake_archive
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "sheet.jpg")
            _, out = self.run_capture(self.c.export, "nonstable", "42", out_path, "0,0,1,1", "200")
            self.assertTrue(os.path.exists(out_path))
            self.assertIn("200×200", out)
            self.assertIn("openmap.html?typ=topo1952&idrastru=D7_2__M-33-114-C-a-2", out)

    def test_sheets_prints_land_summary_register_map_and_moravia_note(self):
        self.c.archive = lambda path, params, binary=False: {
            "results": [{
                "attributes": {
                    "NAZ_PUV_CS": "Horní Lhota",
                    "NAZ_PUV_NE": "Ober-Lhota",
                    "om_SIGN_INV": "B2_a_4C_518",
                    "cio_SIGN_INV": "B2_a_6C_518",
                    "kme_SIGN_NOMEN": "B2_a_14C_518",
                    "S0X": "c|MOR1234",
                    "vp_SIGN_NOMEN": "B2_d_1C_518",
                }
            }]
        }
        _, out = self.run_capture(self.c.sheets, "49.5,15.5")
        self.assertIn('land summary (1845 and 1948 land-use totals for the whole cadastre, not per parcel) → rasters nonstable "B2_d_1C_518"', out)
        self.assertIn("register map (changes to 20th c.):", out)
        self.assertIn("Moravia is not in the skici service", out)

    def test_rasters_sanitises_and_excludes_longer_numeric_prefix(self):
        captured = {}

        def fake_archive(path, params, binary=False):
            captured["where"] = params["where"]
            return {
                "features": [
                    {
                        "attributes": {"OBJECTID": 1, "Name": "B2_a_4C_518_1"},
                        "geometry": {"rings": [[[0, 0], [10, 0], [10, 20], [0, 20]]]},
                    },
                    {
                        "attributes": {"OBJECTID": 2, "Name": "B2_a_4C_5180_1"},
                        "geometry": {"rings": [[[0, 0], [10, 0], [10, 20], [0, 20]]]},
                    },
                ]
            }

        self.c.archive = fake_archive
        _, out = self.run_capture(self.c.rasters, "stable", "B2_a_4C_518")
        self.assertEqual(captured["where"], "Name LIKE 'B2_a_4C_518%'")
        self.assertIn("1 | B2_a_4C_518_1 | 10.0 × 20.0", out)
        self.assertNotIn("B2_a_4C_5180_1", out)

    def test_series_s1952_zm10_and_smaller_scales(self):
        def fake_archive(path, params, binary=False):
            if path.startswith("klady/"):
                return {
                    "results": [
                        {
                            "layerId": 4,
                            "layerName": "archiv_nespojene_s1952",
                            "attributes": {"MERITKO": "1 : 10 000", "SIGN_NOMEN": "D7_2__M-33-114", "ROKY": "1955"},
                        },
                        {
                            "layerId": 4,
                            "layerName": "archiv_nespojene_s1952",
                            "attributes": {"MERITKO": "1:50000", "SIGN_NOMEN": "D7_5__M-33", "NAZEV_JEDNOTKY": "S-1952 1:50000"},
                        },
                        {
                            "layerId": 15,
                            "layerName": "archiv_nespojene_zm",
                            "attributes": {"VRSTVA": "ZM10", "SIGNATURA": "D8_1_1", "SKENY": "32-24-05", "MERITKO": "ZM 1:10000"},
                        },
                        {
                            "layerId": 15,
                            "layerName": "archiv_nespojene_zm",
                            "attributes": {"VRSTVA": "ZM25", "NAZEV_JEDNOTKY": "ZM 1:25000"},
                        },
                        {
                            "layerId": 7,
                            "layerName": "archiv_nespojene_men",
                            "attributes": {"NAZEV_JEDNOTKY": "Missing scan"},
                        },
                    ]
                }
            where = params["where"]
            if "D7_2__M-33-114" in where:
                return {"features": [{"attributes": {"OBJECTID": 101, "Name": "D7_2__M-33-114-C-a-2"}}]}
            if "D8_1_1_32-24-05_" in where:
                return {"features": [{"attributes": {"OBJECTID": 202, "Name": "D8_1_1_32-24-05_2018"}}]}
            return {"features": []}

        self.c.archive = fake_archive
        _, out = self.run_capture(self.c.series, "49.5,15.5")
        self.assertIn("S-1952 topographic map: 1 : 10 000 1955", out)
        self.assertIn("→ export nonstable 101 D7_2__M-33-114-C-a-2", out)
        self.assertIn("Base Map: ZM 1:10000", out)
        self.assertIn("→ export nonstable 202 D8_1_1_32-24-05_2018", out)
        self.assertIn("→ sheet is not scanned", out)
        self.assertIn("smaller scales (houses not visible, viewer only): S-1952 1:50000; ZM 1:25000", out)

    def test_cenia50_orthophoto_and_map_layer_offline(self):
        jpg = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
        self.c.sjtsk = lambda lat, lon: (-650000.0, -1080000.0)
        self.c.is_blank_image = lambda _p: False

        def fake_get(url, params=None, binary=False):
            if binary:
                return jpg
            if "ortofotomapa_historicka_roky" in url:
                return {"features": [{"properties": {"rok": 1953}}]}
            return {}

        self.c.get = fake_get
        self.c.archive = lambda path, params, binary=False: jpg

        with tempfile.TemporaryDirectory() as tmp:
            p1 = os.path.join(tmp, "cenia.jpg")
            _, out1 = self.run_capture(self.c.cenia50, "49.5,15.5", p1, "150", "800")
            self.assertTrue(os.path.exists(p1))
            self.assertIn("1953", out1)
            self.assertIn("CENIA", out1)
            self.assertIn('"EPSG:5514"', out1)

            p2 = os.path.join(tmp, "orto.jpg")
            _, out2 = self.run_capture(self.c.orthophoto, "49.5,15.5", p2, "150", "800")
            self.assertTrue(os.path.exists(p2))
            self.assertIn("current ČÚZK orthophoto", out2)

            p3 = os.path.join(tmp, "pk.jpg")
            _, out3 = self.run_capture(self.c.map_layer, "pk", "49.5,15.5", p3, "150", "800")
            self.assertTrue(os.path.exists(p3))
            self.assertIn('"EPSG:5514"', out3)

    def test_ruian_info_coords(self):
        self.c.sjtsk = lambda lat, lon: (-650123.45, -1080456.78)
        _, out = self.run_capture(self.c.ruian_info, "49.5,15.5")
        self.assertIn("WGS84: 49.500000,15.500000", out)
        self.assertIn("S-JTSK: -650123.45,-1080456.78", out)

    def test_brightness_ratio_and_lms_preview(self):
        mg = self.c.magick()
        if not mg:
            self.skipTest("ImageMagick not installed")
        black = make_jpeg(mg, "rgb(0,0,0)")
        white = make_jpeg(mg, "rgb(255,255,255)")
        gray = make_jpeg(mg, "rgb(128,128,128)")

        self.assertGreater(self.c.brightness_ratio(black, 0, self.c.BLACK), 0.99)
        self.assertEqual(self.c.brightness_ratio(gray, 0, self.c.BLACK), 0.0)
        self.assertTrue(self.c.is_blank(white))
        self.assertFalse(self.c.is_blank(gray))
        self.assertEqual(self.c.brightness_ratio(b"<html>err</html>", 0, self.c.BLACK), 0)
        self.assertEqual(self.c.brightness_ratio(b"", self.c.WHITE), 0)

        def square(cx, oid, year):
            return {
                "attributes": {"OBJECTID": oid, "Name": f"M.{year}.R.{oid}"},
                "geometry": {"rings": [[[cx - 500, -500], [cx + 500, -500], [cx + 500, 500], [cx - 500, 500]]]},
            }

        exports = []
        black_oids = {2}

        def fake_archive(path, params, binary=False):
            if path.endswith("query"):
                return {
                    "features": [
                        square(400, 1, 1949),
                        square(100, 2, 1952),
                        square(300, 3, 1952),
                        square(450, 4, 1966),
                    ]
                }
            oid = json.loads(params["mosaicRule"])["lockRasterIds"][0]
            exports.append(str(oid))
            return black if oid in black_oids else gray

        with SyntheticData() as d:
            self.c.ROOT = d.root
            self.c.sjtsk = lambda lat, lon: (0.0, 0.0)
            self.c.archive = fake_archive
            _, out = self.run_capture(self.c.lms, "49.0,15.0", True)
            self.assertEqual(exports, ["1", "2", "3", "4"])
            saved = sorted(os.listdir(os.path.join(d.root, "work", "lms")))
            self.assertEqual(saved, ["lms_1949_M.1949.R.1.jpg", "lms_1952_M.1952.R.3.jpg", "lms_1966_M.1966.R.4.jpg"])
            self.assertIn("not for PDF or public web", out)

    def test_require_project_root_checks_status_md(self):
        with SyntheticData() as d:
            self.c.ROOT = d.root
            with self.assertRaises(SystemExit) as ctx:
                self.c.require_project_root()
            self.assertIn("data/STATUS.md", str(ctx.exception))
            d.file("data/STATUS.md", "# Status\n")
            self.c.require_project_root()

    def test_cli_help_exits_zero_and_shows_usage(self):
        r = subprocess.run(
            [sys.executable, "-I", os.path.join(TOOLS, "cuzk_maps.py"), "--help"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn("cuzk_maps.py sheets", r.stdout)
        self.assertIn("cuzk_maps.py lms", r.stdout)
        self.assertIn("cuzk_maps.py cenia50", r.stdout)


if __name__ == "__main__":
    unittest.main()

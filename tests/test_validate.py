"""Tests for tools/validate.py — URL safety, JPEG dimensions, map extents, dates, and syntax errors."""
import os
import struct
import unittest

from helpers import SyntheticData, load_tool

val = load_tool("validate")


def make_jpeg(width, height, marker=0xC0):
    """Build minimal valid JPEG bytes containing a SOF0/SOF2 frame header."""
    sof_payload = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    sof = b"\xff" + bytes([marker]) + struct.pack(">H", len(sof_payload) + 2) + sof_payload
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


class TestValidate(unittest.TestCase):
    def test_url_error_k56(self):
        for ok in ("", None, "https://example.org/a", "http://example.org", "/person/jan-novak/", "#notes"):
            self.assertIsNone(val.url_error(ok), ok)
        for bad in ("javascript:alert(1)", "data:text/html,hi", "ftp://archive.org/1", "example.org/page"):
            self.assertIsNotNone(val.url_error(bad), bad)

    def test_gate_and_answer_helpers(self):
        self.assertTrue(val.no_gate({}))
        self.assertTrue(val.no_gate({"open": True, "answer": "blacksmith"}))
        self.assertFalse(val.no_gate({"answer": "blacksmith"}))
        self.assertFalse(val.no_gate({"answer": ["", "smith"]}))
        self.assertIsNone(val.answer_error({"answer": ["blacksmith", "smith"]}))
        err = val.answer_error({"answer": "Москва"})
        self.assertIsNotNone(err)
        self.assertIn("Latin", err)

    def test_location_and_houses(self):
        self.assertIsNone(val.location_error({}))
        self.assertIsNone(val.location_error({"lat": 50.0, "lon": 15.9}))
        self.assertIsNotNone(val.location_error({"lat": 50.0}))
        self.assertIsNotNone(val.location_error({"lat": 91.0, "lon": 15.0}))
        self.assertIsNotNone(val.location_error({"lat": True, "lon": 15.0}))
        self.assertIsNotNone(val.location_error({"lat": float("nan"), "lon": 15.0}))

        self.assertEqual(val.house_slug_errors(["holice-112", "slatinany-5"]), [])
        self.assertEqual(len(val.house_slug_errors(["Holice 1", "holice-1"])), 1)
        self.assertEqual(len(val.house_slug_errors(["!!!"])), 1)

        errs, warns = val.house_number_errors([
            {"slug": "a", "house_no": 12, "village": "Holice"},
            {"slug": "b", "house_no": "12", "village": "Slatiňany"},
        ])
        self.assertEqual(len(errs), 1)
        self.assertEqual(len(warns), 0)

        errs, warns = val.house_number_errors([
            {"slug": "a", "house_no": "12", "village": "Holice"},
            {"slug": "b", "house_no": "12", "village": "Holice"},
        ])
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 1)

        errs, warns = val.house_number_errors([
            {"slug": "a", "house_no": "12", "village": "Holice", "alt_house_no": ["old 5"]},
            {"slug": "b", "house_no": "12", "village": "Holice", "alt_house_no": ["new 12"]},
        ])
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_jpeg_dimensions(self):
        self.assertEqual(val.jpeg_dimensions(make_jpeg(1800, 1200)), (1800, 1200))
        self.assertEqual(val.jpeg_dimensions(make_jpeg(640, 480, marker=0xC2)), (640, 480))
        self.assertIsNone(val.jpeg_dimensions(b"\x89PNG\r\n\x1a\n"))
        self.assertIsNone(val.jpeg_dimensions(b"\xff\xd8\xff\xe0\x00\x00\x00\x00\x00\x00"))
        with SyntheticData() as d:
            p = os.path.join(d.root, "sample.jpg")
            with open(p, "wb") as f:
                f.write(make_jpeg(800, 600))
            self.assertEqual(val.image_dimensions(p), (800, 600))
            self.assertIsNone(val.image_dimensions(os.path.join(d.root, "missing.jpg")))

    def test_extent_and_maps_overlap(self):
        self.assertEqual(val.extent_sjtsk((1.04, 2.04, 3.04, 4.04)), {"crs": "EPSG:5514", "bbox": [1.0, 2.0, 3.0, 4.0]})
        self.assertIsNone(val.extent_error(None))
        self.assertIsNone(val.extent_error({"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}))
        for bad in (
            {"crs": "", "bbox": [0, 0, 10, 10]},
            {"crs": "EPSG:5514", "bbox": [10, 0, 10, 10]},
            {"crs": "EPSG:5514", "bbox": [0, 10, 10, 5]},
            {"crs": "EPSG:5514", "bbox": [0, 0, True, 10]},
        ):
            self.assertIsNotNone(val.extent_error(bad), bad)

        with SyntheticData() as d:
            crops = os.path.join(d.root, "crops")
            os.makedirs(crops)
            for name, w, h in (("m1", 400, 200), ("m2", 800, 400), ("bad_ratio", 400, 400)):
                with open(os.path.join(crops, f"{name}.jpg"), "wb") as f:
                    f.write(make_jpeg(w, h))

            good = [
                {"img": "m1", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}},
                {"img": "m2", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}},
            ]
            self.assertTrue(val.maps_overlap_ok(good, crops))
            self.assertIsNone(val.maps_overlap_error(good, crops))

            diff_bbox = [
                {"img": "m1", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}},
                {"img": "m2", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 300, 100]}},
            ]
            self.assertFalse(val.maps_overlap_ok(diff_bbox, crops))

            cropped = [
                {"img": "m1", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}},
                {"img": "bad_ratio", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}},
            ]
            self.assertFalse(val.maps_overlap_ok(cropped, crops))
            self.assertIn("aspect ratio", val.maps_overlap_error(cropped, crops))

            missing_ext = [{"img": "m1"}, {"img": "m2", "extent": {"crs": "EPSG:5514", "bbox": [0, 0, 200, 100]}}]
            self.assertFalse(val.maps_overlap_ok(missing_ext, crops))

    def test_impossible_dates_and_reversed_spans(self):
        self.assertEqual(val.impossible_dates("* 12 Mar 1873, † 29 Feb 1904"), [])
        self.assertEqual(val.impossible_dates("* 31 Feb 1873, † 29 Feb 1900, 31. 4. 1880"), ["31. 4. 1880", "31 Feb 1873", "29 Feb 1900"])
        self.assertTrue(val.reversed_span("1850-1820"))
        self.assertTrue(val.reversed_span("1850–1820"))
        self.assertFalse(val.reversed_span("1820–1850"))
        self.assertTrue(val.reversed_interval("1850", "1820"))
        self.assertFalse(val.reversed_interval("1820", "1850"))

    def test_load_json_friendly_errors_and_caret(self):
        with SyntheticData() as d:
            data, err = val.load_json(os.path.join(d.data, "missing.json"), [])
            self.assertEqual(data, [])
            self.assertIsNone(err)

            good = d.file("data/good.json", {"ok": True})
            data, err = val.load_json(good, {})
            self.assertEqual(data, {"ok": True})
            self.assertIsNone(err)

            broken = d.file("data/broken.json", '{\n  "title": "Baptism"\n  "date": "1900"\n}\n')
            data, err = val.load_json(broken, {})
            self.assertIsNone(data)
            self.assertIn("data/broken.json", err)
            self.assertIn("line 3", err)
            self.assertIn("missing comma", err)
            self.assertIn("^", err)

            non_utf8 = os.path.join(d.data, "latin.json")
            with open(non_utf8, "wb") as f:
                f.write(b'{"a": "\xff"}\n')
            data, err = val.load_json(non_utf8, {})
            self.assertIsNone(data)
            self.assertIn("not UTF-8", err)
            self.assertIn("^", err)

    def test_load_py_friendly_errors(self):
        with SyntheticData() as d:
            good_py = d.people({1: {"n": "Jan Novak", "st": "doc", "f": []}})
            ns, err = val.load_py(good_py)
            self.assertIsNone(err)
            self.assertIn(1, ns["P"])

            bad_py = d.file("data/people.py", "P = {\n  1: {'n': 'Jan'}\n  2: {'n': 'Eva'}\n}\n")
            ns, err = val.load_py(bad_py)
            self.assertIsNone(ns)
            self.assertIn("data/people.py", err)
            self.assertIn("^", err)

            name_err_py = d.file("data/people.py", "P = {1: {'n': Jan}}\n")
            ns, err = val.load_py(name_err_py)
            self.assertIsNone(ns)
            self.assertIn("unknown identifier", err)
            self.assertIn("^", err)


if __name__ == "__main__":
    unittest.main()

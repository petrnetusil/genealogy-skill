"""Offline unit tests for tools/houses.py."""
import contextlib
import io
import os
import unittest

from helpers import SyntheticData, load_tool


class TestHousesTool(unittest.TestCase):
    def setUp(self):
        self.houses = load_tool("houses")

    def test_normalize_village_international_and_places_regex(self):
        places = {
            "Greenfield": {"re": "Greenf"},
            "Dolní Roveň": {"re": "Doln[íi]\\s+Rov"},
            "Sint-Martens-Latem": {"re": "Sint-Martens"},
        }
        rx = self.houses.compile_place_regexes(places)
        self.assertEqual(self.houses.normalize_village("In Greenfield", rx), "Greenfield")
        self.assertEqual(self.houses.normalize_village("from Dolní Rovni", rx), "Dolní Roveň")
        self.assertEqual(self.houses.normalize_village("V Dolní Roveň", rx), "Dolní Roveň")
        self.assertEqual(self.houses.normalize_village("te Sint-Martens-Latem", rx), "Sint-Martens-Latem")
        self.assertEqual(self.houses.normalize_village("Aus Oakville", rx), "Oakville")

    def test_analyze_matches_international_house_numbers_and_variants(self):
        with SyntheticData() as d:
            d.people(
                P={
                    2: {"n": "Jan Novak", "st": "doc", "f": ["* 1920 Greenfield no. 12"]},
                    4: {"n": "Josef Novak", "st": "doc", "f": ["* 1890 in Greenfield nr. 12"]},
                    8: {"n": "Vaclav Novak", "st": "doc", "f": ["* 1860 Greenfield house 12", "† 1915 Greenfield čp. 12"]},
                    16: {"n": "Dup Novak", "st": "doc", "f": ["* 1860 Greenfield no. 12"]},
                    3: {"n": "Anna Kral", "st": "doc", "f": ["* 1922 Riverdale no. 5"]},
                },
                SAME={16: 8},
                SIDE=[{"k": 4, "n": "Karel Novak", "t": "Born in Greenfield no. 12"}],
            )
            d.file("data/places.json", {"Greenfield": {"re": "Greenf", "lat": 50.0, "lon": 15.0}})
            d.file("data/records.json", [
                {"key": "rec1", "title": "Birth in Greenfield no. 12", "summary": "Josef Novak", "date": "1890"}
            ])
            d.file("data/documents.json", [])
            d.file("data/variants.json", [{"name": "father", "root": 2, "title": "Father", "gate": {"question": "?", "answer": "a"}}])

            ranked = self.houses.analyze_houses(min_people=3, data_dir=d.data)
            self.assertEqual(len(ranked), 1)
            (village, hno), info = ranked[0]
            self.assertEqual((village, hno), ("Greenfield", "12"))
            self.assertEqual(sorted(info["people"]), [2, 4, 8])  # SAME 16 excluded
            self.assertIn("rec1", info["records"])
            self.assertEqual(min(info["years"]), 1860)
            self.assertEqual(max(info["years"]), 1920)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = self.houses.analyze(min_people=3, data_dir=d.data)
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("Greenfield no. 12", out)
            self.assertIn(" F ", out)

    def test_validate_and_build_houses_json(self):
        with SyntheticData() as d:
            d.people(P={
                2: {"n": "Jan Novak", "st": "doc", "f": ["* 1920 Greenfield no. 12"]},
                4: {"n": "Josef Novak", "st": "doc", "f": ["* 1890 Greenfield no. 12"]},
            })
            d.file("data/places.json", {"Greenfield": {"re": "Greenf", "lat": 50.0, "lon": 15.0}})
            d.file("data/records.json", [
                {"key": "rec1", "title": "Birth Greenfield no. 12", "summary": "Jan", "date": "1920"},
                {"key": "rec2", "title": "Birth Greenfield no. 12", "summary": "Josef", "date": "1890"},
            ])
            d.file("data/documents.json", [{"img": "photo_h12"}])
            d.file("crops/map_h12.jpg", "dummy")
            d.file("data/houses.json", [
                {
                    "slug": "greenfield-12",
                    "village": "Greenfield",
                    "house_no": "12",
                    "title": "Greenfield no. 12",
                    "status": "verified",
                    "lat": 50.0,
                    "lon": 15.0,
                    "people": [2],
                    "records": ["rec1"],
                    "photos": [{"img": "photo_h12", "caption": "House"}],
                    "maps": [{"layer": "orthophoto_today", "year": 2024, "img": "map_h12", "extent": {"crs": "EPSG:5514", "bbox": [-700000, -1050000, -699800, -1049800]}}],
                }
            ])
            report, errors, warnings = self.houses.validate_houses(data_dir=d.data, root_dir=d.root)
            self.assertEqual(errors, [])
            self.assertEqual(warnings, [])
            joined = "\n".join(report)
            self.assertIn("greenfield-12", joined)
            self.assertIn("+1 in data: [4]", joined)
            self.assertIn("(+1)", joined)

            # Broken links & invalid coordinates/extent fail validation
            d.file("data/houses.json", [
                {
                    "slug": "bad-house",
                    "village": "Greenfield",
                    "house_no": "99",
                    "lat": 95.0,
                    "lon": 15.0,
                    "people": [],
                    "records": ["no_such_rec"],
                    "photos": ["missing_photo"],
                    "maps": [{"img": "missing_map", "extent": {"crs": "EPSG:5514", "bbox": [10, 10, 5, 5]}}],
                }
            ])
            _, bad_errors, _ = self.houses.validate_houses(data_dir=d.data, root_dir=d.root)
            err_txt = "\n".join(bad_errors)
            self.assertIn("lat", err_txt)
            self.assertIn("extent", err_txt)
            self.assertIn("missing_photo", err_txt)
            self.assertIn("no_such_rec", err_txt)


if __name__ == "__main__":
    unittest.main()

"""Offline unit tests for tools/ellipse.py."""
import os
import shutil
import subprocess
import unittest
from unittest import mock

from helpers import SyntheticData, load_tool


SAMPLE_WFS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0" xmlns:cp="http://inspire.ec.europa.eu/schemas/cp/4.0" xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:xlink="http://www.w3.org/1999/xlink">
  <wfs:member>
    <cp:CadastralParcel>
      <cp:label>st. 12</cp:label>
      <cp:zoning xlink:title="Greenfield"/>
      <gml:exterior><gml:LinearRing><gml:posList>-700050 -1050050 -700030 -1050050 -700030 -1050030 -700050 -1050030</gml:posList></gml:LinearRing></gml:exterior>
    </cp:CadastralParcel>
  </wfs:member>
  <wfs:member>
    <cp:CadastralParcel>
      <cp:label>st. 13</cp:label>
      <cp:zoning xlink:title="Greenfield"/>
      <gml:exterior><gml:LinearRing><gml:posList>-700030 -1050050 -700020 -1050050 -700020 -1050030 -700030 -1050030</gml:posList></gml:LinearRing></gml:exterior>
    </cp:CadastralParcel>
  </wfs:member>
</wfs:FeatureCollection>
"""


class TestEllipseTool(unittest.TestCase):
    def setUp(self):
        self.el = load_tool("ellipse")

    def test_compute_ellipse_encloses_inside_and_checks_outside(self):
        inside = [(100, 100), (140, 100), (140, 120), (100, 120)]
        far_outside = [(250, 250), (10, 10)]
        cx, cy, a, b, angle, margin = self.el.compute_ellipse(inside, far_outside)
        self.assertGreater(margin, 1.1)
        for pt in inside:
            self.assertLessEqual(self.el.distance(pt, cx, cy, a, b, angle), 1.05)

        # Colliding outside point right inside the rectangle -> margin < 1
        colliding_outside = [(120, 110)]
        _, _, _, _, _, bad_margin = self.el.compute_ellipse(inside, colliding_outside)
        self.assertLess(bad_margin, 1.0)

    def test_wfs_gml_parsing_and_parcel_points(self):
        parcels = self.el.parcels_from_xml(SAMPLE_WFS_XML)
        self.assertEqual(len(parcels), 2)
        self.assertEqual(parcels[0][0], "st. 12")
        self.assertEqual(parcels[0][1], "Greenfield")

        house, neighbours = self.el.parcel_points(parcels, "st. 12")
        self.assertEqual(len(house), 4)
        # Shared wall vertices (-700030, -1050050) and (-700030, -1050030) are within 1m -> excluded;
        # nearby neighbour vertices (-700020, ...) are kept
        self.assertEqual(len(neighbours), 2)
        self.assertTrue(all(pt[0] == -700020.0 for pt in neighbours))

        bbox = [-700100.0, -1050100.0, -700000.0, -1050000.0]
        px = self.el.to_pixels([(-700050.0, -1050050.0)], bbox, 1000, 1000)
        self.assertEqual(px, [(500.0, 500.0)])

    def test_map_bbox_from_houses_json(self):
        with SyntheticData() as d:
            d.file("data/houses.json", [
                {
                    "slug": "greenfield-12",
                    "maps": [
                        {"img": "map_h12_cadastre", "extent": {"crs": "EPSG:5514", "bbox": [-700100, -1050100, -700000, -1050000]}}
                    ],
                }
            ])
            self.assertEqual(
                self.el.map_bbox("map_h12_cadastre", root=d.root),
                [-700100, -1050100, -700000, -1050000],
            )
            self.assertIsNone(self.el.map_bbox("unknown_map", root=d.root))

    def test_cli_guards_and_force_flag(self):
        with SyntheticData() as d:
            self.el.ROOT = d.root
            src = d.file("work/raw_map.jpg", "placeholder")
            # Missing STATUS.md -> exits
            with self.assertRaises(SystemExit) as cm:
                self.el.main([src, "map_test", "100,100,40,20"])
            self.assertIn("STATUS.md", str(cm.exception))

            d.file("data/STATUS.md", "# Status\n")
            # Self-overwrite guard
            out_crop = d.file("crops/map_test.jpg", "placeholder")
            with self.assertRaises(SystemExit) as cm2:
                self.el.main([out_crop, "map_test", "100,100,40,20"])
            self.assertIn("output file", str(cm2.exception))

            # Neighbour collision refused without --force, allowed with --force
            with mock.patch.object(self.el, "image_dimensions_magick", return_value=(400, 400)), \
                 mock.patch.object(self.el, "draw_ellipse_magick") as mock_draw:
                with self.assertRaises(SystemExit) as cm3:
                    self.el.main([src, "map_col", "--inside", "100,100 140,100 140,120 100,120", "--outside", "120,110"])
                self.assertIn("--force", str(cm3.exception))
                mock_draw.assert_not_called()

                self.el.main([src, "map_col", "--inside", "100,100 140,100 140,120 100,120", "--outside", "120,110", "--force", "--color", "blue", "--label", "no. 12"])
                mock_draw.assert_called_once()

    def test_real_imagemagick_draw_if_available(self):
        mg = shutil.which("magick") or (os.name != "nt" and shutil.which("convert"))
        if not mg:
            self.skipTest("ImageMagick not installed")
        with SyntheticData() as d:
            self.el.ROOT = d.root
            d.file("data/STATUS.md", "# Status\n")
            src = os.path.join(d.root, "work", "base.jpg")
            os.makedirs(os.path.dirname(src), exist_ok=True)
            subprocess.run([mg, "-size", "600x400", "xc:#e8e0d0", src], check=True)
            self.el.main([src, "map_real", "300,200,80,50,15", "--label", "no. 12"])
            self.assertTrue(os.path.isfile(os.path.join(d.root, "sources", "map_real.jpg")))
            self.assertTrue(os.path.isfile(os.path.join(d.root, "crops", "map_real.jpg")))


if __name__ == "__main__":
    unittest.main()

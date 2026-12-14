"""Tests for tools/crop_checks.py: clean crops pass, tiny crops and dark UI/minimap borders warn, cache works."""
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import load_tool

cc = load_tool("crop_checks")
MAGICK = shutil.which("magick") or (os.name != "nt" and shutil.which("convert"))


class TestCropChecksMetrics(unittest.TestCase):
    def test_clean_metrics_pass_and_bad_metrics_warn(self):
        self.assertIsNone(cc.check_metrics("clean.jpg", 1200, 950, 0.7, 0.7, 0.7))
        small = cc.check_metrics("tiny.jpg", 300, 120, 0.7, 0.7, 0.7)
        self.assertIsNotNone(small)
        self.assertIn("suspiciously small", small)
        border = cc.check_metrics("ui.jpg", 1400, 1000, 0.05, 0.04, 0.75)
        self.assertIsNotNone(border)
        self.assertIn("dark left/top border", border)


@unittest.skipUnless(MAGICK, "ImageMagick missing")
class TestCropChecksImages(unittest.TestCase):
    def test_clean_crop_passes(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "clean.jpg")
            subprocess.run([MAGICK, "-size", "1200x950", "xc:#c8c4bc", p], check=True)
            self.assertIsNone(cc.check_image(p))

    def test_dark_ui_border_and_minimap_warns(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "minimap.jpg")
            subprocess.run(
                [
                    MAGICK, "-size", "1400x1000", "xc:#c8c4bc",
                    "-fill", "#101015", "-draw", "rectangle 0,0 180,999",
                    p,
                ],
                check=True,
            )
            msg = cc.check_image(p)
            self.assertIsNotNone(msg)
            self.assertIn("dark left/top border", msg)

    def test_tiny_crop_warns(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tiny.jpg")
            subprocess.run([MAGICK, "-size", "300x120", "xc:#c8c4bc", p], check=True)
            msg = cc.check_image(p)
            self.assertIsNotNone(msg)
            self.assertIn("suspiciously small", msg)

    def test_check_uses_cache_and_skips_prefixes(self):
        with tempfile.TemporaryDirectory() as td:
            crops = os.path.join(td, "crops")
            work = os.path.join(td, "work")
            os.makedirs(crops)
            os.makedirs(work)
            # map_*, photo_*, sig_*, doc_* are skipped even when small
            for prefix in ("map_", "photo_", "sig_", "doc_"):
                subprocess.run(
                    [MAGICK, "-size", "200x50", "xc:#c8c4bc", os.path.join(crops, f"{prefix}item.jpg")],
                    check=True,
                )
            small = os.path.join(crops, "rec_small.jpg")
            subprocess.run([MAGICK, "-size", "300x120", "xc:#c8c4bc", small], check=True)

            mod = load_tool("crop_checks")
            mod.ROOT = td
            mod.WORK = work
            mod.CROPS = crops
            mod.CACHE = os.path.join(work, ".cache_crops.json")

            errors, warnings = mod.check()
            self.assertEqual(errors, [])
            self.assertEqual(len(warnings), 1)
            self.assertIn("rec_small.jpg", warnings[0])
            self.assertTrue(os.path.exists(mod.CACHE))

            orig_measure = mod._measure_batch
            mod._measure_batch = lambda *_: (_ for _ in ()).throw(AssertionError("should not invoke magick on warm cache"))
            try:
                errors2, warnings2 = mod.check()
            finally:
                mod._measure_batch = orig_measure
            self.assertEqual((errors2, warnings2), ([], warnings))


if __name__ == "__main__":
    unittest.main()

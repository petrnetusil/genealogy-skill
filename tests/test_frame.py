"""Tests for tools/frame.py: box validation, edge proximity warnings, key checks, and work/frame_<key>.jpg output."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import load_tool

fr = load_tool("frame")
MAGICK = shutil.which("magick") or (os.name != "nt" and shutil.which("convert"))


class TestFrameChecks(unittest.TestCase):
    def test_valid_boxes_pass_without_errors_or_warnings(self):
        boxes = [[0.03, 0.12, 0.95, 0.88]]
        self.assertEqual(fr.check_boxes(boxes), [])
        self.assertEqual(fr.check_edges(boxes), [])

    def test_invalid_coordinates_rejected(self):
        self.assertTrue(fr.check_boxes([[0.5, 0.1, 0.4, 0.9]]))      # x0 >= x1
        self.assertTrue(fr.check_boxes([[-0.01, 0.1, 0.5, 0.9]]))    # outside 0..1
        self.assertTrue(fr.check_boxes([[0.1, 0.2, 0.3]]))           # missing coordinate

    def test_tight_crop_edge_warns(self):
        warnings = fr.check_edges([[0.002, 0.2, 0.998, 0.85]])
        self.assertEqual(len(warnings), 1)
        self.assertIn("left", warnings[0])
        self.assertIn("right", warnings[0])

    def test_invalid_key_rejected(self):
        with self.assertRaises(SystemExit):
            fr.main(["../escape", "0.1,0.1,0.9,0.9"])


@unittest.skipUnless(MAGICK, "ImageMagick missing")
class TestFramePreviewAndWrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="genealogy_frame_")
        self.mod = load_tool("frame")
        self.mod.ROOT = self.tmp
        os.makedirs(os.path.join(self.tmp, "crops"))
        os.makedirs(os.path.join(self.tmp, "data"))
        subprocess.run([MAGICK, "-size", "600x400", "xc:white", os.path.join(self.tmp, "crops", "rec1.jpg")], check=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_writes_highlights_and_creates_work_frame_preview(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.mod.main(["rec1", "0.002,0.1,0.9,0.9", "--note", "ok"])
        out = buf.getvalue()
        self.assertIn("WARNING:", out)
        self.assertIn("left", out)
        preview = os.path.join(self.tmp, "work", "frame_rec1.jpg")
        self.assertTrue(os.path.exists(preview))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "work", "check")))
        with open(os.path.join(self.tmp, "data", "highlights.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["rec1"]["boxes"], [[0.002, 0.1, 0.9, 0.9]])
        self.assertEqual(data["rec1"]["note"], "ok")

        os.remove(preview)
        with contextlib.redirect_stdout(io.StringIO()):
            self.mod.main(["rec1", "--preview"])
        self.assertTrue(os.path.exists(preview))


if __name__ == "__main__":
    unittest.main()

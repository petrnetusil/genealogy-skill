"""Tests for tools/crop.py: single crop, multi-crop, --batch, key validation, and self-overwrite guard."""
import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import load_tool

cr = load_tool("crop")
MAGICK = shutil.which("magick") or (os.name != "nt" and shutil.which("convert"))


class TestCropValidation(unittest.TestCase):
    def test_parse_args_single_and_multi(self):
        self.assertEqual(cr.parse_args(["s.jpg", "key1"]), [("s.jpg", "key1", None, False)])
        self.assertEqual(
            cr.parse_args(["s.jpg", "key1", "0.1,0.2,0.9,0.5", "--contrast"]),
            [("s.jpg", "key1", (0.1, 0.2, 0.9, 0.5), True)],
        )
        tasks = cr.parse_args(["s.jpg", "a:0,0,0.5,0.5", "b:0.5,0.5,1,1"])
        self.assertEqual([t[1] for t in tasks], ["a", "b"])
        self.assertEqual(tasks[1][2], (0.5, 0.5, 1.0, 1.0))

    def test_parse_args_rejects_bad_coordinates(self):
        for bad in (
            ["s.jpg", "a", "10,20,300,400"],
            ["s.jpg", "a:0.5,0,0.4,1"],
            ["s.jpg", "a", "0,0,1,1", "extra"],
            ["s.jpg", "a:0,0,1,1", "b"],
        ):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                cr.parse_args(bad)

    def test_self_overwrite_and_bad_keys_refused(self):
        with tempfile.TemporaryDirectory(prefix="crop_val_") as tmp:
            mod = load_tool("crop")
            mod.ROOT = tmp
            os.makedirs(os.path.join(tmp, "sources"))
            os.makedirs(os.path.join(tmp, "crops"))
            src_full = os.path.join(tmp, "sources", "k1.jpg")
            src_small = os.path.join(tmp, "crops", "k1.jpg")
            for path in (src_full, src_small):
                with open(path, "wb") as f:
                    f.write(b"x")

            for bad_key in ("..", ".", "a/b", "bad key"):
                with self.subTest(bad_key=bad_key), self.assertRaises(SystemExit):
                    mod.validate_tasks([(src_full, bad_key, None, False)])

            with self.assertRaises(SystemExit) as ctx1:
                mod.validate_tasks([(src_full, "k1", None, False)])
            self.assertIn("overwrite", str(ctx1.exception))

            with self.assertRaises(SystemExit) as ctx2:
                mod.validate_tasks([(src_small, "k1", None, False)])
            self.assertIn("overwrite", str(ctx2.exception))


@unittest.skipUnless(MAGICK, "ImageMagick missing")
class TestCropImages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="genealogy_crop_")
        self.mod = load_tool("crop")
        self.mod.ROOT = self.tmp
        self.scan = os.path.join(self.tmp, "scan.jpg")
        subprocess.run([MAGICK, "-size", "1000x800", "xc:white", self.scan], check=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def dims(self, key):
        out = subprocess.run(
            [MAGICK, os.path.join(self.tmp, "sources", key + ".jpg"), "-format", "%w %h", "info:"],
            capture_output=True, text=True, check=True,
        ).stdout
        return tuple(int(v) for v in out.split())

    def test_single_multi_and_batch(self):
        batch = os.path.join(self.tmp, "batch.txt")
        with open(batch, "w", encoding="utf-8") as f:
            f.write(f"# comment\n\n{self.scan} d 0,0,0.25,0.5\n{self.scan} e:0,0,1,1 f:0.5,0,1,0.5\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.mod.main([self.scan, "c", "0.1,0.1,0.2,0.3"])
            self.mod.main([self.scan, "a:0,0,0.5,0.5", "b:0.5,0.5,1,1"])
            self.mod.main(["--batch", batch])
        self.assertEqual(self.dims("c"), (100, 160))
        self.assertEqual(self.dims("a"), (500, 400))
        self.assertEqual(self.dims("b"), (500, 400))
        self.assertEqual(self.dims("d"), (250, 400))
        self.assertEqual(self.dims("e"), (1000, 800))
        self.assertEqual(self.dims("f"), (500, 400))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "crops", "f.jpg")))

    def test_error_in_batch_saves_nothing(self):
        batch = os.path.join(self.tmp, "batch.txt")
        with open(batch, "w", encoding="utf-8") as f:
            f.write(f"{self.scan} dup 0,0,0.5,0.5\n{self.scan} dup 0.5,0,1,0.5\n")
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            self.mod.main(["--batch", batch])
        with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
            self.mod.main([os.path.join(self.tmp, "missing.jpg"), "h:0,0,0.5,0.5"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "sources", "dup.jpg")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "sources", "h.jpg")))


if __name__ == "__main__":
    unittest.main()

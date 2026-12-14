"""Offline unit tests for info.py, prepare_brief.py, check_findings.py, and cache.py (from-chrome / AHMP)."""
import contextlib
import io
import os
import struct
import tempfile
import unittest
from unittest import mock

from helpers import SyntheticData, load_tool


def _make_png(path, width, height):
    """Write a minimal valid PNG header + IEND chunk (>= 64 bytes) with exact dimensions."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr = struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"
    pad_data = b"\x00" * 32
    idat = struct.pack(">I", len(pad_data)) + b"IDAT" + pad_data + b"\x00\x00\x00\x00"
    iend = struct.pack(">I", 0) + b"IEND" + b"\x00\x00\x00\x00"
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + ihdr + idat + iend)


def _make_jpeg_bytes(width=640, height=480):
    """Minimal JPEG byte stream with SOF0 dimensions and EOI marker (>= 64 bytes)."""
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    pad = b"\xff\xfe" + struct.pack(">H", 50) + (b"x" * 48)
    return b"\xff\xd8" + sof0 + pad + b"\xff\xd9"


class TestInfoTool(unittest.TestCase):
    def setUp(self):
        self.info = load_tool("info")

    def _populate(self, d):
        d.people(
            P={
                1: {"n": "Anna Novak", "y": "* 1990", "st": "fam", "f": ["* 1990 Greenfield"], "children": [{"n": "Leo", "y": "* 2020"}]},
                2: {"n": "Jan Novak", "y": "1955–2020", "st": "doc", "occ": "blacksmith", "f": ["* 10 May 1955 Greenfield no. 12"], "r": ["rec_b_1955"]},
                3: {"n": "Marie Kral", "y": "1958–2022", "st": "doc", "f": ["* 1958 Riverdale no. 4"], "r": []},
                8: {"n": "Tomas Novak", "y": "1880–1940", "st": "doc", "occ": "miller", "f": ["* 1880 Greenfield no. 12", "miller in Greenfield"], "r": ["rec_b_1955"], "note": "Long research note about Greenfield mill.", "summary": "Short public summary."},
                9: {"n": "Eva Dvorak", "y": "1884–1950", "st": "prob", "f": ["* 1884 Hilltop no. 3"], "r": []},
            },
            SAME={16: 8},
            SIDE=[{"k": 8, "n": "Karel Novak", "t": "Brother, lived in Greenfield no. 12", "r": ["rec_b_1955"]}],
            LINES={8: ("Novak", "Millers in Greenfield"), 9: ("Dvorak", "Farmers in Hilltop")},
            ISSUES=[
                ["Novak baptism 1880", "Check Greenfield register", [8]],
                ["Dvorak marriage", "Resolved: found in Hilltop register", [9]],
            ],
            HYPOTHESES=[{"line": 8, "title": "Novak origin in Greenfield"}],
        )
        d.file("data/volumes.json", {
            "vol_green_01": {
                "archive": "State Archive Alpha",
                "portal": "ARON",
                "title": "Births Greenfield 1875-1900, sign. 12-4",
                "description": "Parish of Greenfield and Millbrook",
                "images": 120,
                "url": "https://example.org/vol_green_01",
                "orientation": ["img. 1-60: 1875-1888", "img. 61-120: 1889-1900"],
            },
            "vol_hill_02": {
                "archive": "State Archive Beta",
                "portal": "MZA",
                "title": "Marriages Hilltop 1870-1900, sign. 99-1",
                "description": "Parish of Hilltop",
                "images": 80,
                "url": "https://example.org/vol_hill_02",
            },
        })
        d.file("data/records.json", [
            {
                "key": "rec_b_1955",
                "volume": "vol_green_01",
                "image": 42,
                "kind": "B",
                "date": "10 May 1955",
                "title": "Baptism of Jan Novak",
                "summary": "Jan, son of Tomas Novak in Greenfield no. 12.",
                "link": "https://example.org/img/42",
                "read_by": "Test model",
                "verified_by": ["Reviewer A"],
            }
        ])
        d.file("data/transcripts.json", {
            "rec_b_1955": {"orig": "10. Maii 1955 Joannes Novak", "translation": "10 May 1955 Jan Novak"}
        })
        d.file("data/highlights.json", {
            "rec_b_1955": {"boxes": [[0.1, 0.2, 0.9, 0.4]], "status": "ok", "note": ""}
        })
        d.file("data/research_log.md", (
            "# Research log\n\n"
            "| # | date | source | range | searched | result | citation |\n"
            "|---|---|---|---|---|---|---|\n"
            "| 1 | 2026-01-10 | ARON sign. 12-4 Greenfield | img. 1-50 | Jan Novak | Found baptism img. 42. Next: check img. 51-80 for siblings | rec_b_1955 |\n"
            "| 2 | 2026-01-11 | MZA sign. 99-1 Hilltop | img. 1-20 | Eva Dvorak | NOT FOUND | — |\n"
        ))
        d.file("data/STATUS.md", "# Status\n\n### Novak line\n- Actively researching Greenfield mill.\n\n### Dvorak line\n- Completed.\n")
        d.file("plans/README.md", "# Plans\n\n### Novak\n- Inspect Greenfield births 1875-1885.\n")

    def test_person_record_volume_overview(self):
        with SyntheticData() as d:
            self._populate(d)
            txt = self.info.format_person(8, data_dir=d.data, root_dir=d.root)
            self.assertIn("Person 8: Tomas Novak", txt)
            self.assertIn("occ=miller", txt)
            self.assertIn("SAME aliases in tree: 16", txt)
            self.assertIn("rec_b_1955", txt)
            self.assertIn("ISSUES (1):", txt)

            # SAME alias resolution
            alias_txt = self.info.format_person(16, data_dir=d.data, root_dir=d.root)
            self.assertIn("SAME alias: 16 → 8", alias_txt)

            # --short compact mode <= 600 chars
            short_txt = self.info.format_person(8, data_dir=d.data, root_dir=d.root, short=True)
            self.assertLessEqual(len(short_txt), 600)
            self.assertIn("Person 8: Tomas Novak", short_txt)

            # Record full and short
            rec_txt = self.info.format_record("rec_b_1955", data_dir=d.data, root_dir=d.root)
            self.assertIn("10. Maii 1955 Joannes Novak", rec_txt)
            self.assertIn("Reviewer A", rec_txt)
            rec_short = self.info.format_record("rec_b_1955", data_dir=d.data, root_dir=d.root, short=True)
            self.assertLessEqual(len(rec_short), 600)

            # Volume lookup by call number
            vol_txt = self.info.format_volume("12-4", data_dir=d.data)
            self.assertIn("Volume: vol_green_01", vol_txt)
            self.assertIn("img. 1-60: 1875-1888", vol_txt)
            self.assertIn("#1 (2026-01-10)", vol_txt)

            # Overview
            ov_txt = self.info.format_overview(data_dir=d.data)
            self.assertIn("People (P): 5 unique", ov_txt)
            self.assertIn("8 Novak", ov_txt)
            self.assertIn("open ISSUES=1/2", ov_txt)

    def test_index_and_fts_vs_memory_search(self):
        with SyntheticData() as d:
            self._populate(d)
            db = os.path.join(d.root, "work", "index.sqlite")
            res1 = self.info.build_index(db_path=db, data_dir=d.data, root_dir=d.root)
            self.assertTrue(res1["rebuilt"])
            self.assertEqual(res1["counts"]["people"], 5)
            self.assertTrue(os.path.exists(db))

            # Second call is a fast cache hit
            res2 = self.info.build_index(db_path=db, data_dir=d.data, root_dir=d.root)
            self.assertFalse(res2["rebuilt"])

            # Force rebuild works
            res3 = self.info.build_index(db_path=db, data_dir=d.data, root_dir=d.root, force=True)
            self.assertTrue(res3["rebuilt"])

            # FTS5 search and memory search both find Greenfield
            fts_out = self.info.format_search("Greenfield", data_dir=d.data, db_path=db, root_dir=d.root)
            mem_out = self.info.format_search("Greenfield", data_dir=d.data, db_path=db, root_dir=d.root, no_cache=True)
            self.assertIn("SQLite FTS5", fts_out)
            self.assertIn("memory", mem_out)
            self.assertIn("Tomas Novak", fts_out)
            self.assertIn("Tomas Novak", mem_out)
            self.assertIn("rec_b_1955", fts_out)

    def test_dynamic_line_status(self):
        with SyntheticData() as d:
            self._populate(d)
            # By name
            st = self.info.format_status("Novak", data_dir=d.data, root_dir=d.root)
            self.assertIn("STATUS.md:", st)
            self.assertIn("Actively researching Greenfield mill", st)
            self.assertIn("Plans (plans/README.md):", st)
            self.assertIn("Open ISSUES (1):", st)
            self.assertIn("Open next steps in log (1", st)
            self.assertNotIn("Dvorak marriage", st)

            # By Kekulé number
            st_num = self.info.format_status("8", data_dir=d.data, root_dir=d.root)
            self.assertIn("Novak", st_num)
            self.assertIn("Open ISSUES (1):", st_num)


class TestPrepareBrief(unittest.TestCase):
    def setUp(self):
        self.pb = load_tool("prepare_brief")

    def test_generate_brief_aron_and_browser_portal(self):
        with SyntheticData() as d:
            d.people(
                P={
                    4: {"n": "Josef Smith", "y": "1900–1970", "st": "doc", "f": ["* 1900 Oakville no. 5"], "r": ["oak_b_1900"]},
                    5: {"n": "Anna Brown", "y": "1902–1980", "st": "doc", "f": ["* 1902 Oakville"]},
                    2: {"n": "Peter Smith", "y": "1930–2000", "st": "doc", "f": ["* 1930 Oakville"]},
                },
                SIDE=[{"k": 4, "n": "Martin Smith", "t": "Brother born 1903"}],
            )
            d.file("data/volumes.json", {
                "vol_aron_1": {
                    "archive": "Regional Archive X",
                    "portal": "ARON",
                    "title": "Births Oakville 1890-1910, sign. 77-2",
                    "description": "Oakville births",
                    "images": 90,
                    "url": "https://example.org/vol_aron_1",
                    "orientation": ["img. 1-45: 1890-1900"],
                },
                "vol_mza_1": {
                    "archive": "MZA Brno",
                    "portal": "MZA",
                    "title": "Marriages Oakville 1880-1910, sign. 1020",
                    "description": "Oakville marriages",
                    "images": 110,
                    "url": "https://example.org/vol_mza_1",
                },
            })
            d.file("data/records.json", [
                {"key": "oak_b_1900", "volume": "vol_aron_1", "image": 35, "kind": "B", "date": "1900", "title": "Birth of Josef Smith", "summary": "Oakville no. 5"},
                {"key": "oak_other", "volume": "vol_aron_1", "image": 10, "kind": "B", "date": "1892", "title": "Other birth", "summary": "Oakville no. 1"},
            ])
            d.file("data/highlights.json", {"oak_b_1900": {"boxes": [[0.1, 0.2, 0.8, 0.4]], "status": "ok"}})
            d.file("data/research_log.md", (
                "| # | date | source | range | searched | result | citation |\n"
                "|---|---|---|---|---|---|---|\n"
                "| 1 | 2026-02-01 | ARON sign. 77-2 Oakville | img. 1-30 | Josef Smith | Checked 1890-1898 | — |\n"
            ))

            brief_aron = self.pb.generate_brief(4, "77-2", round_id="3", folder="oak_r3", image_range="31-60", data_dir=d.data, root_dir=d.root)
            self.assertIn("work/helpers/oak_r3/findings.md", brief_aron)
            self.assertIn("oak_b_1900", brief_aron)
            self.assertIn("img. 1-45: 1890-1900", brief_aron)
            self.assertIn("img. 1-30", brief_aron)
            self.assertIn("tools/aron_img.py vol_aron_1", brief_aron)
            self.assertIn("10–15 images/day", brief_aron)
            self.assertIn("## Control entry", brief_aron)
            self.assertIn("## Image status", brief_aron)

            brief_mza = self.pb.generate_brief(4, "vol_mza_1", data_dir=d.data, root_dir=d.root)
            self.assertIn("MZA Brno (Actapublica): max. 10–15 images/day", brief_mza)
            self.assertIn("SINGLE tab", brief_mza)


class TestCheckFindings(unittest.TestCase):
    def setUp(self):
        self.cf = load_tool("check_findings")

    def test_valid_and_invalid_findings(self):
        with SyntheticData() as d:
            helper_dir = os.path.join(d.root, "work", "helpers", "h1")
            img_ok = os.path.join(helper_dir, "scan_42.png")
            img_small = os.path.join(helper_dir, "tiny.png")
            _make_png(img_ok, 1200, 800)
            _make_png(img_small, 200, 40)

            good_md = os.path.join(helper_dir, "findings.md")
            with open(good_md, "w", encoding="utf-8") as f:
                f.write(
                    "# Findings\n\n"
                    "## Control entry\n"
                    "Found on img. 42: Jan Novak born 10 May 1955.\n\n"
                    "## Findings\n"
                    "- Image: `work/helpers/h1/scan_42.png` (1200×800)\n"
                    "- Coordinates: `0.10, 0.20, 0.85, 0.55`\n\n"
                    "## Image status\n"
                    "- img. 42: first entry 1 Jan 1955, last entry 30 Dec 1955\n"
                )
            res = self.cf.check_findings("h1", root_dir=d.root, use_magick=False)
            self.assertEqual(res["errors"], [])
            self.assertEqual(res["warnings"], [])
            self.assertEqual(res["stats"]["coords_valid"], 1)
            self.assertEqual(res["stats"]["images_existing"], 1)

            # Invalid findings: control not found, bad coords, missing image, tiny image, dim mismatch
            bad_md = os.path.join(helper_dir, "bad.md")
            with open(bad_md, "w", encoding="utf-8") as f:
                f.write(
                    "## Control entry\n"
                    "NOT FOUND on img. 42.\n\n"
                    "## Findings\n"
                    "- Coordinates: `0.8, 0.2, 0.4, 1.2`\n"
                    "- Image: `work/helpers/h1/missing.jpg`\n"
                    "- Image: `work/helpers/h1/tiny.png` (500x300)\n"
                )
            res_bad = self.cf.check_findings(bad_md, root_dir=d.root, use_magick=False)
            joined = "\n".join(res_bad["errors"])
            self.assertIn("not found", joined.lower())
            self.assertIn("Image status", joined)
            self.assertIn("out of range or inverted", joined)
            self.assertIn("does not exist", joined)
            self.assertIn("suspiciously small", joined)
            self.assertIn("dimension mismatch", joined)

    def test_crop_checks_border_integration(self):
        with SyntheticData() as d:
            helper_dir = os.path.join(d.root, "work", "helpers", "h2")
            img_dark = os.path.join(helper_dir, "scan_border.png")
            _make_png(img_dark, 1400, 1000)
            md = os.path.join(helper_dir, "findings.md")
            with open(md, "w", encoding="utf-8") as f:
                f.write(
                    "## Control entry\nFound on img. 10.\n\n"
                    "## Findings\n- Image: `work/helpers/h2/scan_border.png`\n"
                    "- Coordinates: `0.002, 0.2, 0.8, 0.6`\n\n"
                    "## Image status\n- img. 10: verified.\n"
                )
            with mock.patch.object(self.cf, "_has_magick", return_value=True), \
                 mock.patch.object(self.cf.cc, "_measure_batch", return_value={img_dark: (1400, 1000, 0.05, 0.03, 0.70)}):
                res = self.cf.check_findings(md, root_dir=d.root, use_magick=True)
            self.assertTrue(any("dark left/top border" in e for e in res["errors"]), res["errors"])
            self.assertTrue(any("very close to the edge" in w for w in res["warnings"]), res["warnings"])


class TestCacheFromChrome(unittest.TestCase):
    def setUp(self):
        self.cache = load_tool("cache")

    def test_ahmp_url_and_zoomify_levels(self):
        url = "https://digi.ahmp.cz/pragapublica/showZoomifySeparate?myImageUuid=AABBCCDD-1122-3344-5566-77889900AABB"
        res = self.cache.from_browser(url)
        self.assertEqual(res, ("ahmp/aabbccdd11223344556677889900aabb.jpg", self.cache.AHMP_WEB))
        dims = self.cache.zoomify_levels(1000, 800)
        self.assertEqual(dims[-1], (1000, 800))
        self.assertEqual(dims[-2], (500, 400))
        self.assertLessEqual(dims[0][0], 256)
        self.assertLessEqual(dims[0][1], 256)

    def test_simple_and_blockfile_cache_parsers(self):
        jpg = _make_jpeg_bytes(256, 256)
        tile_key = "1/0/_dk_https://images.archives.cz/ximage/book1/p001.jpg/TileGroup0/2-0-0.jpg"
        with tempfile.TemporaryDirectory(prefix="chrome_cache_") as tmp:
            # 1. Chrome "simple" cache entry
            simple_dir = os.path.join(tmp, "simple")
            os.makedirs(simple_dir)
            magic = (0xfcfb6d1ba7725c30).to_bytes(8, "little")
            eof = (0xf4fa6f45970d41d8).to_bytes(8, "little")
            key_b = tile_key.encode("utf-8")
            header = magic + (5).to_bytes(4, "little") + len(key_b).to_bytes(4, "little") + (0).to_bytes(8, "little")
            with open(os.path.join(simple_dir, "abcd1234_0"), "wb") as f:
                f.write(header + key_b + jpg + eof + b"\x00" * 16)
            entries = list(self.cache._simple(simple_dir, "/ximage/book1/p001.jpg"))
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0][1], jpg)

            # 2. Chrome "blockfile" cache entry pointing to external f_000001
            bf_dir = os.path.join(tmp, "blockfile")
            os.makedirs(bf_dir)
            with open(os.path.join(bf_dir, "f_000001"), "wb") as f:
                f.write(jpg)
            d1 = bytearray(8192 + 512)
            o = 8192
            d1[o + 32:o + 36] = len(key_b).to_bytes(4, "little")
            d1[o + 44:o + 48] = len(jpg).to_bytes(4, "little")
            # addr: bit 31 = 1 (initialized), type = 0 (external file), file_num = 1
            addr = (1 << 31) | 1
            d1[o + 60:o + 64] = addr.to_bytes(4, "little")
            d1[o + 96:o + 96 + len(key_b)] = key_b
            with open(os.path.join(bf_dir, "data_1"), "wb") as f:
                f.write(d1)
            bf_entries = list(self.cache._blockfile(bf_dir, "/ximage/book1/p001.jpg"))
            self.assertEqual(len(bf_entries), 1)
            self.assertEqual(bf_entries[0][1], jpg)

            # assemble_from_browser reports missing tiles cleanly
            with mock.patch.object(self.cache, "_browser_cache_dirs", return_value=[simple_dir]):
                w, h, missing, formats = self.cache.assemble_from_browser(
                    "/ximage/book1/p001.jpg", 1000, 800, os.path.join(tmp, "out.jpg"), full=False
                )
            self.assertEqual((w, h), (500, 400))
            self.assertIn("simple", formats)
            # 500x400 needs 2x2 tiles = 4 tiles at level 1; we only put level 2 tile (2,0,0)
            self.assertEqual(len(missing), 4)


if __name__ == "__main__":
    unittest.main()

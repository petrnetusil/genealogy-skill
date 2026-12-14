"""Offline unit tests for tools/aron_search.py and tools/aron_img.py (zero live network calls)."""
import contextlib
import http.client
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from helpers import load_tool

aron_search = load_tool("aron_search")
aron_img = load_tool("aron_img")


class _FakeStreamResponse:
    def __init__(self, chunks, fail_after=None):
        self._chunks = list(chunks)
        self._fail_after = fail_after
        self._reads = 0

    def read(self, n=-1):
        if self._fail_after is not None and self._reads >= self._fail_after:
            raise http.client.IncompleteRead(b"".join(self._chunks[:self._reads]), expected=600000)
        if self._reads >= len(self._chunks):
            return b""
        chunk = self._chunks[self._reads]
        self._reads += 1
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestAronSearch(unittest.TestCase):
    def test_place_sort_key_strips_register_prefix(self):
        self.assertEqual(
            aron_search.place("římskokatolická matrika NAROZENÝCH, farnost Dolní Bělá"),
            "Dolní Bělá",
        )
        self.assertEqual(aron_search.place("index narozených, (farnost Holice)"), "Holice)")

    def test_search_paginates_and_handles_empty_fonds_name(self):
        calls = []

        def fake_post(path, body, tries=3, api=None):
            calls.append((path, body))
            if body["offset"] == 0:
                return {"count": 2, "items": [{"id": "id1", "name": "Fond: Book 1", "description": "desc 1"}]}
            return {"count": 2, "items": [{"id": "id2", "name": "Fond: Book 2", "description": "desc 2"}]}

        with mock.patch.object(aron_search, "post", side_effect=fake_post):
            items, cnt = aron_search.search("Horní Lhota", name="", maxn=10)
        self.assertEqual(cnt, 2)
        self.assertEqual([i["id"] for i in items], ["id1", "id2"])
        self.assertFalse(any(f.get("field") == "name" for f in calls[0][1]["filters"]))

    def test_census_including_1921_and_incomplete_warning(self):
        def fake_search(desc, name="", maxn=500):
            if name == "1921":
                return (
                    [
                        {
                            "id": "apu-1921",
                            "name": "Okresní úřad Pardubice, Sčítací operáty, 1921",
                            "description": "Horní Lhota: obvod č. I",
                        }
                    ],
                    600,   # > YEAR_LIMIT triggers stderr warning
                )
            return [], 0

        def fake_detail(apu_id):
            return {
                "id": apu_id,
                "parent": {
                    "description": "Sčítání lidu 1921",
                    "parent": {"description": "Soudní okres Pardubice"},
                },
                "digitalObjects": [
                    {"files": [{"type": "TILE", "order": 1}, {"type": "TILE", "order": 2}]}
                ],
            }

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(aron_search, "search", side_effect=fake_search), \
             mock.patch.object(aron_search, "detail", side_effect=fake_detail), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            aron_search.census("Horní Lhota")

        self.assertIn("apu-1921 | 1921 |", out.getvalue())
        self.assertIn("scans 2", out.getvalue())
        self.assertIn("1921 (1 of 600)", err.getvalue())


class TestAronImg(unittest.TestCase):
    def test_get_retries_on_incomplete_read_for_large_volume_json(self):
        large_payload = json.dumps({"id": "vol1", "name": "Test Vol", "pad": "x" * 520000}).encode("utf-8")
        half = len(large_payload) // 2
        attempts = [
            _FakeStreamResponse([large_payload[:half], large_payload[half:]], fail_after=1),
            _FakeStreamResponse([large_payload[:half], large_payload[half:]]),
        ]
        with mock.patch.object(aron_img.urllib.request, "urlopen", side_effect=attempts), \
             mock.patch.object(aron_img.time, "sleep"):
            text = aron_img.get("https://aron.example/api/aron/apu/vol1", tries=3)
        parsed = json.loads(text)
        self.assertEqual(parsed["id"], "vol1")
        self.assertGreater(len(text), 490000)

    def test_get_exhausted_incomplete_read_triggers_friendly_archive_error(self):
        err = http.client.IncompleteRead(b"{}", expected=500000)
        with tempfile.TemporaryDirectory() as tmp:
            old_cache = aron_img.CACHE
            aron_img.CACHE = os.path.join(tmp, ".cache_aron")
            try:
                with mock.patch.object(aron_img.urllib.request, "urlopen", side_effect=err), \
                     mock.patch.object(aron_img.time, "sleep"):
                    with self.assertRaises(SystemExit) as ctx:
                        aron_img.main(["vol1", "info"])
                self.assertIn("IncompleteRead", str(ctx.exception))
                self.assertIn("large", str(ctx.exception))
            finally:
                aron_img.CACHE = old_cache

    def test_volume_atomic_cache_does_not_persist_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cache = aron_img.CACHE
            aron_img.CACHE = os.path.join(tmp, ".cache_aron")
            try:
                with mock.patch.object(aron_img, "get", return_value="{truncated"):
                    with self.assertRaises(ValueError):
                        aron_img.volume("badvol")
                self.assertFalse(os.path.exists(os.path.join(aron_img.CACHE, "badvol.json")))

                good = json.dumps({"id": "goodvol", "name": "Fonds: Book", "digitalObjects": []})
                with mock.patch.object(aron_img, "get", return_value=good) as mget:
                    v1 = aron_img.volume("goodvol")
                    v2 = aron_img.volume("goodvol")
                self.assertEqual(mget.call_count, 1)
                self.assertEqual(v1, v2)
            finally:
                aron_img.CACHE = old_cache


if __name__ == "__main__":
    unittest.main()

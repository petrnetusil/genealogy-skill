"""Offline unit tests for tools/bernirula.py (zero live network calls)."""
import contextlib
import io
import json
import os
import unittest
from unittest import mock

from helpers import SyntheticData, load_tool

br = load_tool("bernirula")


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestBerniRula(unittest.TestCase):
    def test_root_filter_and_helpers(self):
        self.assertEqual(br.root_filter(None), 'root_title:"Berní rula"')
        self.assertIn("uuid:471d2010-451f-11e2-9b88-005056827e51", br.root_filter("BR10"))
        self.assertEqual(br.root_filter("uuid:custom-123"), 'root_pid:"uuid:custom-123"')
        self.assertEqual(br.clean_snippet("\ufeff  <em>Novák</em>   Jan  "), "«Novák» Jan")
        self.assertEqual(br.page_num(["417 ##"]), "417")

    def test_search_and_disk_cache(self):
        sample_resp = {
            "response": {
                "numFound": 1,
                "docs": [{"PID": "uuid:page-1", "root_pid": br.VOLUMES["GR"][0], "details": ["120"]}],
            },
            "highlighting": {
                "uuid:page-1": {"text_ocr": ["Sedlák Jan Novák z obce <em>Lhoty</em>, Berní rula"]},
            },
        }
        with SyntheticData() as d:
            old_cache = br.CACHE
            br.CACHE = os.path.join(d.root, "work", "br", "cache")
            try:
                with mock.patch.object(br.urllib.request, "urlopen", side_effect=[_FakeResp(sample_resp), _FakeResp(sample_resp)]) as mopen:
                    tot1, out1 = br.search("Lhoty", vol="GR")
                    tot2, out2 = br.search("Lhoty", vol="GR")
                    self.assertEqual(mopen.call_count, 1)
                    self.assertEqual(tot1, 1)
                    self.assertEqual(tot2, 1)
                    self.assertEqual(out1[0][0], "GR")
                    self.assertEqual(out1[0][1], "120")
                    self.assertIn("«Lhoty»", out1[0][3][0])
                    self.assertEqual(out1, out2)

                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        br.main(["village", "Lhoty"])
                    self.assertEqual(mopen.call_count, 2)
                    self.assertIn("p.120 |", buf.getvalue())
                    self.assertIn("Lhoty", buf.getvalue())
            finally:
                br.CACHE = old_cache

    def test_volumes_and_batch_command(self):
        with SyntheticData() as d:
            batch_file = d.file("work/batch.txt", "# comment\nFamily A | Novák\n")
            buf = io.StringIO()
            with mock.patch.object(br, "search", return_value=(1, [("BR12", "45", "uuid:p1", ["«Novák»"])])), \
                 contextlib.redirect_stdout(buf):
                br.main(["volumes"])
                br.main(["batch", batch_file, "BR12"])
            out = buf.getvalue()
            self.assertIn("BR12 | Vol. 12", out)
            self.assertIn("## Family A  (1 pages)", out)
            self.assertIn("BR12 p.45 | «Novák»", out)


if __name__ == "__main__":
    unittest.main()

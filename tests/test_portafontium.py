"""Offline unit tests for tools/portafontium.py (zero live network calls)."""
import json
import os
import ssl
import tempfile
import unittest
from unittest import mock

from helpers import SyntheticData, load_tool

pf = load_tool("portafontium")


SAMPLE_BOOK_HTML = """
<html><body>
<div class="field-label">Signatura:</div><div class="field-items">17</div></div>
<div class="field-label">Typ:</div><div class="field-items">N O Z</div></div>
<div class="field-label">Místo:</div><div class="field-items">Dolní Bělá, Bučí</div></div>
<a href="/iipimage/12345/page_0001"><img data-iip-path="/var/iip/page_0001.jp2"></a>
<a href="/iipimage/12345/page_0002"><img data-iip-path="/var/iip/page_0002.jp2"></a>
</body></html>
"""

SAMPLE_AMTSBUCH_HTML = """
<html><body>
<div class="field-label">Archiv:</div><div class="field-items">SOA Plzeň</div></div>
<div class="field-label">Název fondu:</div><div class="field-items">Archiv městečka Kolinec</div></div>
<div class="field-label">Signatura – ev./ukl. j. č.:</div><div class="field-items">kniha 5</div></div>
<div class="field-label">Typ knihy:</div><div class="field-items">pozemková kniha</div></div>
<div class="field-label">Datace:</div><div class="field-items">1750–1810</div></div>
<div class="field-label">Místo:</div><div class="field-items">Kolinec</div></div>
<a href="/iipimage/99/am_0001"><img data-iip-path="/var/iip/am_0001.jp2"></a>
</body></html>
"""


class TestPortafontium(unittest.TestCase):
    def test_ssl_context_loads_embedded_geant_cert(self):
        self.assertIn("BEGIN CERTIFICATE", pf.GEANT_TLS_RSA_1)
        self.assertIsInstance(pf.SSL_CTX, ssl.SSLContext)
        partial = getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
        if partial:
            self.assertEqual(pf.SSL_CTX.verify_flags & partial, 0)

    def test_address_supports_registers_and_amtsbuch(self):
        self.assertEqual(pf.address("dolni-bela-17"), ("dolni-bela-17", "/register/soap-pn/dolni-bela-17"))
        self.assertEqual(
            pf.address("https://www.portafontium.eu/amtsbuch/soap-kt/am-kolinec/k05?page=1#top"),
            ("soap-kt/am-kolinec/k05", "/amtsbuch/soap-kt/am-kolinec/k05"),
        )
        self.assertEqual(
            pf.address("soap-kt/am-kolinec/k05"),
            ("soap-kt/am-kolinec/k05", "/amtsbuch/soap-kt/am-kolinec/k05"),
        )
        with self.assertRaises(SystemExit):
            pf.address("https://www.portafontium.eu/amtsbuch/bad-path")

    def test_info_scan_and_atomic_cache_for_amtsbuch(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_cache = pf.CACHE
            pf.CACHE = os.path.join(tmp, ".cache_pf")
            try:
                with mock.patch.object(pf, "get", return_value=SAMPLE_AMTSBUCH_HTML) as mget:
                    book, fields, scans, links = pf.info("soap-kt/am-kolinec/k05")
                    book2, _, _, _ = pf.info("soap-kt/am-kolinec/k05")
                self.assertEqual(mget.call_count, 1)
                self.assertEqual(book, "soap-kt/am-kolinec/k05")
                self.assertEqual(book2, "soap-kt/am-kolinec/k05")
                self.assertTrue(os.path.exists(os.path.join(pf.CACHE, "soap-kt_am-kolinec_k05.html")))
                self.assertEqual(scans, ["/var/iip/am_0001.jp2"])
                self.assertEqual(links, ["/iipimage/99/am_0001"])

                _, _, path, link = pf.scan("soap-kt/am-kolinec/k05", 1)
                self.assertEqual(path, "/var/iip/am_0001.jp2")
                self.assertEqual(link, "/iipimage/99/am_0001")
            finally:
                pf.CACHE = old_cache

    def test_volume_writes_register_and_amtsbuch_to_volumes_json(self):
        with SyntheticData() as d:
            old_root, old_cache = pf.ROOT, pf.CACHE
            pf.ROOT = d.root
            pf.CACHE = os.path.join(d.root, "work", ".cache_pf")
            try:
                def fake_get(url, binary=False):
                    return SAMPLE_AMTSBUCH_HTML if "/amtsbuch/" in url else SAMPLE_BOOK_HTML

                with mock.patch.object(pf, "get", side_effect=fake_get):
                    pf.volume("dolni-bela-17")
                    pf.volume("soap-kt/am-kolinec/k05")
                vols = json.loads(open(os.path.join(d.data, "volumes.json"), encoding="utf-8").read())
                self.assertEqual(vols["pf_dolni-bela-17"]["images"], 2)
                self.assertIn("/register/soap-pn/dolni-bela-17", vols["pf_dolni-bela-17"]["url"])
                self.assertEqual(vols["pf_soap-kt_am-kolinec_k05"]["archive"], "SOA Plzeň – Archiv městečka Kolinec")
                self.assertIn("/amtsbuch/soap-kt/am-kolinec/k05", vols["pf_soap-kt_am-kolinec_k05"]["url"])
            finally:
                pf.ROOT, pf.CACHE = old_root, old_cache


if __name__ == "__main__":
    unittest.main()

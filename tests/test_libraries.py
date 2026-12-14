"""Offline unit tests for tools/libraries.py (zero live network calls, mocks macOS SSLError fallback)."""
import contextlib
import io
import json
import ssl
import unittest
from unittest import mock

from helpers import load_tool

libraries = load_tool("libraries")


class _FakeHeaders:
    def __init__(self, content_type):
        self._ct = content_type

    def get_content_type(self):
        return self._ct


class _FakeHttpResp:
    def __init__(self, body=b"", content_type="application/json"):
        self._body = body
        self._pos = 0
        self.headers = _FakeHeaders(content_type)

    def read(self, n=-1):
        if n is None or n < 0:
            chunk = self._body[self._pos:]
            self._pos = len(self._body)
            return chunk
        chunk = self._body[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


SAMPLE_SRU_XML = """<?xml version="1.0" encoding="UTF-8"?>
<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/"
    xmlns:oai="http://www.openarchives.org/OAI/2.0/oai_dc/"
    xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <srw:numberOfRecords>1</srw:numberOfRecords>
  <srw:records><srw:record><srw:recordData>
    <oai:dc>
      <dc:title>Ortschronik Krummau</dc:title>
      <dc:creator>Max Mustermann</dc:creator>
      <dc:publisher>Heimatverlag</dc:publisher>
      <dc:date>1972</dc:date>
      <dc:identifier xsi:type="dnb:IDN">123456789</dc:identifier>
    </oai:dc>
  </srw:recordData></srw:record></srw:records>
</srw:searchRetrieveResponse>"""


class TestLibraries(unittest.TestCase):
    def test_holding_libraries_filters_union_catalog(self):
        rec = {
            "id": "caslin.SKC01-0001",
            "dedupIds": ["caslin.SKC01-0001", "vkol.SVK01-0002", "mzk.MZK01-0003", "vkol.SVK01-0009"],
            "authors": {"primary": {"Novák, Jan": "aut"}, "secondary": []},
            "publicationDates": ["1985"],
            "placesOfPublication": ["Praha :"],
            "title": "Dějiny obce",
        }
        self.assertEqual(libraries.holding_libraries(rec), ["vkol", "mzk"])
        row = libraries.format_knihovny_row(rec)
        self.assertIn("libraries: vkol, mzk", row)
        self.assertIn("https://www.knihovny.cz/Record/caslin.SKC01-0001", row)

    def test_macos_ssl_error_fallback_prints_once_and_does_not_abort(self):
        libraries._toc_warning_printed = False
        ssl_err = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] self-signed certificate")
        url_err = libraries.urllib.error.URLError(ssl_err)

        knih_data = json.dumps({
            "resultCount": 1,
            "records": [{
                "id": "nkp.NKC01-1",
                "title": "Ortschronik Krummau",
                "authors": {"primary": {"Max Mustermann": "aut"}},
                "publicationDates": ["1972"],
                "placesOfPublication": ["München"],
                "dedupIds": ["nkp.NKC01-1"],
            }],
        }).encode("utf-8")

        def fake_urlopen(req, timeout=60):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "d-nb.info/" in url:
                raise url_err
            if "services.dnb.de" in url:
                return _FakeHttpResp(SAMPLE_SRU_XML.encode("utf-8"), "application/xml")
            return _FakeHttpResp(knih_data, "application/json")

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(libraries.urllib.request, "urlopen", side_effect=fake_urlopen), \
             mock.patch.object(libraries.heimatbuch.urllib.request, "urlopen", side_effect=fake_urlopen), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            libraries.main(["Ortschronik Krummau"])

        self.assertIn("Knihovny.cz: 1 matching title", out.getvalue())
        self.assertIn("DNB: 1", out.getvalue())
        self.assertIn("https://d-nb.info/123456789", out.getvalue())
        self.assertIn("Warning: DNB TOC check failed", err.getvalue())

    def test_has_toc_true_when_application_pdf(self):
        with mock.patch.object(
            libraries.urllib.request,
            "urlopen",
            return_value=_FakeHttpResp(b"", content_type="application/pdf"),
        ):
            self.assertTrue(libraries.has_toc("123456789"))


if __name__ == "__main__":
    unittest.main()

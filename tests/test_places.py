"""Offline unit tests for new v0.2.0 features of tools/places.py (--coords, retry, search, Czech RÚIAN)."""
import contextlib
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

from helpers import SyntheticData, load_tool


class TestPlacesV020(unittest.TestCase):
    def setUp(self):
        self.places = load_tool("places")

    def _run_main(self, d, argv, nom_fn=None):
        self.places.OUT = os.path.join(d.data, "places.json")
        self.places.WEBSITE = os.path.join(d.data, "website.json")
        buf = io.StringIO()
        patches = [mock.patch.object(sys, "argv", ["places.py", *argv])]
        if nom_fn is not None:
            patches.append(mock.patch.object(self.places, "nominatim", side_effect=nom_fn))
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            with contextlib.redirect_stdout(buf):
                self.places.main()
        if os.path.exists(self.places.OUT):
            with open(self.places.OUT, encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = None
        return buf.getvalue(), data

    def test_manual_coords_add_and_validation(self):
        with SyntheticData() as d:
            d.file("data/website.json", {"country": "Czechia"})
            d.file("data/places.json", {})
            out, data = self._run_main(d, ["add", "Small Hamlet", "Hamlet", "--coords", "50.30426,15.67091"])
            self.assertEqual(data["Small Hamlet"]["lat"], 50.3043)
            self.assertEqual(data["Small Hamlet"]["lon"], 15.6709)
            self.assertEqual(data["Small Hamlet"]["osm"], "coordinates entered manually")
            self.assertIn("Small Hamlet", out)

            # Out-of-range coords rejected
            with self.assertRaises(SystemExit):
                self._run_main(d, ["add", "Bad Place", "--coords", "95.0,15.0"])

            # --coords without add rejected
            with self.assertRaises(SystemExit):
                self._run_main(d, ["--coords", "50.0,15.0"])

    def test_search_does_not_write_places_json(self):
        with SyntheticData() as d:
            d.file("data/website.json", {"country": "Czechia"})
            hit = [{"class": "place", "type": "village", "lat": "50.1234", "lon": "15.5678", "display_name": "Greenfield, Czechia"}]
            out, data = self._run_main(d, ["search", "Greenfield"], nom_fn=lambda par: hit)
            self.assertIn("lat=50.1234, lon=15.5678", out)
            self.assertIn("Greenfield, Czechia", out)
            self.assertIsNone(data)  # places.json was never created

    def test_nominatim_retry_and_save_progress_on_failure(self):
        # 1. Transient 503 retries once and succeeds
        fake_resp = mock.MagicMock()
        fake_resp.__enter__.return_value = io.StringIO('[{"class":"place","type":"village","lat":"50.0","lon":"15.0","display_name":"A"}]')
        err_503 = urllib.error.HTTPError("https://nominatim.openstreetmap.org/search", 503, "Busy", {}, None)
        with mock.patch.object(self.places.polite, "install"), \
             mock.patch.object(self.places.time, "sleep"), \
             mock.patch.object(self.places.urllib.request, "urlopen", side_effect=[err_503, fake_resp]):
            res = self.places.nominatim({"q": "A", "format": "json"})
        self.assertEqual(len(res), 1)

        # 2. HTTP 429 fails immediately without retry
        err_429 = urllib.error.HTTPError("https://nominatim.openstreetmap.org/search", 429, "Too Many", {}, None)
        with mock.patch.object(self.places.polite, "install"), \
             mock.patch.object(self.places.time, "sleep") as mock_sleep, \
             mock.patch.object(self.places.urllib.request, "urlopen", side_effect=err_429):
            with self.assertRaises(self.places.Unavailable):
                self.places.nominatim({"q": "A", "format": "json"})
            mock_sleep.assert_not_called()

        # 3. Mid-batch Unavailable saves already finished places cleanly
        with SyntheticData() as d:
            d.file("data/website.json", {"country": "Czechia"})
            d.file("data/places.json", {"Alpha": {"re": "Alpha"}, "Beta": {"re": "Beta"}})

            def flaky_nom(par):
                if "Alpha" in par["q"]:
                    return [{"class": "place", "type": "village", "lat": "50.1", "lon": "15.1", "display_name": "Alpha, Czechia"}]
                raise self.places.Unavailable("HTTP 503")

            with self.assertRaises(SystemExit) as cm:
                self._run_main(d, [], nom_fn=flaky_nom)
            self.assertIn("finished places saved", str(cm.exception))
            with open(os.path.join(d.data, "places.json"), encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["Alpha"]["lat"], 50.1)
            self.assertNotIn("lat", saved["Beta"])

    def test_czech_ruian_helpers_and_subcommands_offline(self):
        self.assertEqual(self.places.parcel_number({"kmenovecislo": 12, "poddelenicisla": 3, "druhcislovanikod": 1}), "st. 12/3")
        self.assertEqual(self.places.parcel_number({"kmenovecislo": 45, "druhcislovanikod": 2}), "45")

        pats, fb = self.places.address_patterns("Osada ev. 7")
        self.assertTrue(any("č.ev. 7" in p for p in pats))
        self.assertEqual(fb, "Osada č.ev. 7")
        self.assertTrue(self.places.in_municipality("Hlavní 12, 53401 Holice", "Holice"))
        self.assertFalse(self.places.in_municipality("Hlavní 12, 53401 Holice", "Chrudim"))

        # Mocked `ruian` subcommand
        def fake_ruian_q(layer, where, fields, geo=False):
            if layer == 1:
                return [{"attributes": {"adresa": "Hlavní 12, 53401 Holice", "stavebniobjekt": 1001}, "geometry": {"x": 15.98, "y": 50.06}}]
            if layer == 3:
                return [{"attributes": {"identifikacniparcela": 5001}}]
            if layer == 5:
                return [{"attributes": {"kmenovecislo": 12, "poddelenicisla": None, "druhcislovanikod": 1, "katastralniuzemi": 641001}}]
            if layer == 7:
                return [{"attributes": {"nazev": "Holice v Čechách"}}]
            return []

        buf = io.StringIO()
        with mock.patch.object(self.places, "ruian_query", side_effect=fake_ruian_q), \
             contextlib.redirect_stdout(buf):
            self.places.ruian("Hlavní 12, Holice")
        out = buf.getvalue()
        self.assertIn("Hlavní 12, 53401 Holice", out)
        self.assertIn("parcel st. 12", out)
        self.assertIn("Holice v Čechách", out)

        # Mocked `nearby` with two addresses sharing one building object
        nearby_feats = [
            {"attributes": {"adresa": "Hlavní 12, 53401 Holice", "stavebniobjekt": 1001}, "geometry": {"x": 15.9800, "y": 50.0600}},
            {"attributes": {"adresa": "Boční 12/2, 53401 Holice", "stavebniobjekt": 1001}, "geometry": {"x": 15.9801, "y": 50.0600}},
        ]
        buf2 = io.StringIO()
        with mock.patch.object(self.places, "in_box", return_value=nearby_feats), \
             contextlib.redirect_stdout(buf2):
            self.places.nearby("50.0600,15.9800", 80)
        self.assertIn("multiple addresses on one building", buf2.getvalue())


if __name__ == "__main__":
    unittest.main()

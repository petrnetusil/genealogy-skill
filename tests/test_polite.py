"""Unit tests for tools/polite.py — UTF-8 block detection, Windows curl 429, Kramerius item 403, limits, shell guard."""
import os
import subprocess
import tempfile
import unittest

from helpers import TOOLS, load_tool

OPAVA = "digi.archives.cz"
ARON = "aron.vychodoceskearchivy.cz"


class TestPoliteUnit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prev_state = os.environ.get("POLITE_STATE")
        os.environ["POLITE_STATE"] = self.tmp.name
        self.p = load_tool("polite")
        self.stopped = []
        self.p.stop = lambda host, reason, at_least=0: self.stopped.append((host, reason, at_least))
        self.p.rate_limit_headers = lambda host, header: None

    def tearDown(self):
        if self.prev_state is None:
            os.environ.pop("POLITE_STATE", None)
        else:
            os.environ["POLITE_STATE"] = self.prev_state
        self.tmp.cleanup()

    def test_utf8_blocked_page_detected_at_200(self):
        for text in ("Vaše IP adresa byla zablokována", "Přístup zablokován", "Access blocked"):
            with self.subTest(text=text):
                self.stopped.clear()
                self.p.check_response(OPAVA, 200, False, text.encode("utf-8"))
                self.assertEqual(len(self.stopped), 1)
        self.stopped.clear()
        self.p.check_response(OPAVA, 200, False, "Matrika N 1850-1870, image 12".encode("utf-8"))
        self.assertEqual(self.stopped, [])

    def test_kramerius_item_403_does_not_stop_domain(self):
        for url in (
            "https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0/items/uuid:12345678-1234-1234-1234-123456789abc/ocr/text",
            "https://kramerius.kvkli.cz/search/api/client/v7.0/items/uuid:abcd/info",
        ):
            with self.subTest(url=url):
                self.stopped.clear()
                self.p.check_response("api.ceskadigitalniknihovna.cz", 403, False, url=url)
                self.assertEqual(self.stopped, [])
        self.p.check_response(
            "api.ceskadigitalniknihovna.cz",
            403,
            False,
            url="https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0/search?q=test",
        )
        self.assertEqual(len(self.stopped), 1)

    def test_limits_budget_and_forbidden_hosts(self):
        for host in (
            "api.ceskadigitalniknihovna.cz",
            "kramerius.msvk.cz",
            "kramerius.kkvysociny.cz",
            "kramerius.kvkli.cz",
            "images.soalitomerice.cz",
        ):
            self.assertIn(host, self.p.LIMITS)
        self.assertEqual(self.p.LIMITS["knihovny.cz"], (30.0, 30.0))
        self.assertEqual(self.p.LIMITS["adatbazisokonline.mnl.gov.hu"], (3.0, 3.0))
        self.assertIn("images.soalitomerice.cz", self.p.BUDGET)
        for host in ("hungaricana.hu", "digitalnibadatelna.nacr.cz", "digi.ahmp.cz", "familysearch.org", "archives.cz"):
            self.assertIn(host, self.p.FORBIDDEN)

    def test_tile_limit_and_429_retry_after(self):
        self.p.tile_limit(self.p.MAX_TILES, "test")
        with self.assertRaises(SystemExit):
            self.p.tile_limit(self.p.MAX_TILES + 1, "test")

        self.p.check_response(ARON, 429, False, header=lambda k: "120" if k == "Retry-After" else None)
        self.assertEqual(self.stopped[0][2], 120)
        self.assertIn("Retry-After 120", self.stopped[0][1])

    def test_windows_crlf_curl_429_stops_host(self):
        fake = os.path.join(self.tmp.name, "fakecurl.py")
        with open(fake, "w", encoding="utf-8") as f:
            f.write(
                "import sys\n"
                "a = sys.argv[1:]\n"
                "if a == ['--version']:\n"
                "    print('curl 8.5.0 (fake)'); sys.exit(0)\n"
                "w = ''\n"
                "for i, x in enumerate(a):\n"
                "    if x in ('-w', '--write-out'): w = a[i + 1]\n"
                "url = next((x for x in a if '://' in x), '')\n"
                "out = w.replace('%{http_code}', '429').replace('%{url_effective}', url)\n"
                "out = out.replace('\\\\n', '\\r\\n')\n"
                "for i, part in enumerate(out.split('%{stderr}')):\n"
                "    (sys.stdout if i == 0 else sys.stderr).write(part)\n"
            )
        if os.name == "nt":
            curl_bin = os.path.join(self.tmp.name, "fakecurl.cmd")
            with open(curl_bin, "w", encoding="utf-8") as f:
                f.write(f'@"{os.sys.executable}" "{fake}" %*\n')
        else:
            curl_bin = os.path.join(self.tmp.name, "fakecurl")
            with open(curl_bin, "w", encoding="utf-8") as f:
                f.write(f'#!/bin/sh\nexec "{os.sys.executable}" "{fake}" "$@"\n')
            os.chmod(curl_bin, 0o755)

        env = dict(os.environ, POLITE_CURL=curl_bin, POLITE_STATE=os.path.join(self.tmp.name, "curl_state"))
        polite_py = os.path.join(TOOLS, "polite.py")
        r = subprocess.run(
            [os.sys.executable, "-I", polite_py, "curl", "-s", "https://search.example.org/api/item"],
            capture_output=True, text=True, env=env, timeout=20,
        )
        self.assertEqual(r.returncode, self.p.EXIT_CODE, r.stderr)
        self.assertIn("429", r.stderr)

    def test_shell_true_bypass_blocked(self):
        for cmd in ("/usr/bin/curl https://example.com", "wget https://example.com"):
            with self.subTest(cmd=cmd):
                with self.assertRaises(SystemExit) as cm:
                    subprocess.Popen(cmd, shell=True)
                self.assertEqual(cm.exception.code, self.p.EXIT_CODE)
        r = subprocess.run("echo ok_shell", shell=True, capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "ok_shell")


if __name__ == "__main__":
    unittest.main()

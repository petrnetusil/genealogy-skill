"""Unit tests for tools/net_guard.py — WebFetch, Antigravity hooks, and bypass detection."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from helpers import load_tool

ng = load_tool("net_guard")


def run_stdin(payload):
    buf = io.StringIO()
    with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), contextlib.redirect_stdout(buf):
        rc = ng.main()
    return rc, buf.getvalue()


class TestNetGuard(unittest.TestCase):
    def test_webfetch_and_antigravity_read_url_content(self):
        for url in (
            "https://digi.archives.cz/da/permalink?xid=123",
            "https://kramerius5.nkp.cz/search/api/v5.0/item/uuid:1",
            "https://anno.onb.ac.at/cgi-content/anno?aid=ptb",
            "https://ags.cuzk.gov.cz/archiv/",
            "https://digiarchiv.brno.cz/",
            "https://www.familysearch.org/ark:/61903/1:1:ABCD",
            "https://www.knihovny.cz/Record/123",
        ):
            with self.subTest(url=url):
                self.assertIsNotNone(ng.judge("WebFetch", "", ".", url))
                self.assertIsNotNone(ng.judge("read_url_content", "", ".", url))
                rc, out = run_stdin({"toolCall": {"name": "read_url_content", "args": {"Url": url}}})
                self.assertEqual(rc, 0)
                self.assertEqual(json.loads(out)["decision"], "deny")

        for ok_url in ("https://example.org/doc", "https://en.wikipedia.org/wiki/Genealogy"):
            self.assertIsNone(ng.judge("WebFetch", "", ".", ok_url))
            rc, out = run_stdin({"toolCall": {"name": "read_url_content", "args": {"Url": ok_url}}})
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["decision"], "allow")

    def test_antigravity_run_command_and_claude_webfetch(self):
        rc, out = run_stdin({"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -s https://digi.archives.cz/"}}})
        self.assertEqual(rc, 0)
        res = json.loads(out)
        self.assertEqual(res["decision"], "deny")
        self.assertIn("polite.py", res["reason"])

        rc, out = run_stdin({"toolCall": {"name": "run_command", "args": {"CommandLine": "python3 -I tools/check.py"}}})
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["decision"], "allow")

        rc, out = run_stdin({
            "tool_name": "WebFetch",
            "tool_input": {"url": "https://anno.onb.ac.at/cgi-content/anno?aid=ptb"},
            "hook_event_name": "PreToolUse",
        })
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

        # Malformed stdin fails open (must not block work)
        buf = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("{not json")), contextlib.redirect_stdout(buf):
            rc = ng.main()
        self.assertEqual(rc, 0)

    def test_importlib_node_base64_and_script_bypasses(self):
        with tempfile.TemporaryDirectory() as tmp:
            # importlib / __import__ / dynamic URL + exempt decoy / base64
            for cmd in (
                "python3 -c \"import importlib; importlib.import_module('urllib.request').urlopen('https://aron.vychodoceskearchivy.cz')\"",
                "python3 -c \"__import__('requests').get('https://example.org')\"",
                "python3 -c \"import urllib.request; ok='https://github.com/x'; urllib.request.urlopen('https://' + 'aron.vychodoceskearchivy.cz')\"",
                "python3 -c \"import urllib.request, base64; u=base64.b64decode('aHR0cHM6Ly9leGFtcGxlLm9yZw==').decode(); urllib.request.urlopen(u)\"",
                "python3 -c \"import http.client; ok='https://github.com/x'; http.client.HTTPSConnection(host).request('GET','/')\"",
            ):
                with self.subTest(cmd=cmd):
                    self.assertIsNotNone(ng.judge("Bash", cmd, tmp), cmd)

            # Python -m network modules vs -m unittest
            for mod in ("http.client", "http.server", "urllib.request"):
                self.assertIsNotNone(ng.judge("Bash", f"python3 -I -m {mod}", tmp), mod)
            self.assertIsNone(ng.judge("Bash", "python3 -I -m unittest tests/test_polite.py", tmp))

            # AST check for `import polite` (comment does not fool it; real import passes)
            comment_py = os.path.join(tmp, "comment.py")
            with open(comment_py, "w", encoding="utf-8") as f:
                f.write("# import polite\nimport urllib.request\nurllib.request.urlopen('https://aron.vychodoceskearchivy.cz')\n")
            self.assertIsNotNone(ng.judge("Bash", f"python3 {comment_py}", tmp))

            semicolon_py = os.path.join(tmp, "semi.py")
            with open(semicolon_py, "w", encoding="utf-8") as f:
                f.write("import os, sys; sys.path.insert(0, '.'); import polite\nimport urllib.request\n")
            self.assertIsNone(ng.judge("Bash", f"python3 {semicolon_py}", tmp))

            # Node inline vs JS test file
            self.assertIsNotNone(ng.judge("Bash", "node -e \"fetch('https://aron.vychodoceskearchivy.cz')\"", tmp))
            self.assertIsNotNone(ng.judge("Bash", "node --eval \"require('https').get('https://example.org')\"", tmp))
            self.assertIsNone(ng.judge("Bash", "node --test web/tests/worker.test.mjs", tmp))

            # curl bypasses vs allowed curl
            self.assertIsNotNone(ng.judge("Bash", "/usr/bin/curl https://aron.vychodoceskearchivy.cz/api", tmp))
            self.assertIsNotNone(ng.judge("Bash", "curl -sK cfg.txt", tmp))
            self.assertIsNone(ng.judge("Bash", "curl -o preview.jpg https://github.com/org/repo", tmp))

            # source <script.sh>
            sh_path = os.path.join(tmp, "hidden.sh")
            with open(sh_path, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\ncurl https://aron.vychodoceskearchivy.cz/api\n")
            self.assertIsNotNone(ng.judge("Bash", f"source {sh_path}", tmp))


if __name__ == "__main__":
    unittest.main()

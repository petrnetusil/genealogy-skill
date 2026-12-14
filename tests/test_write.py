"""Tests for tools/write.py: JSON add/merge/replace, houses/signatures, link, ged, and document --rename."""
import contextlib
import io
import json
import os
import unittest

from helpers import SyntheticData, load_tool


def _quiet(fn, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        fn(*args, **kwargs)
    return buf.getvalue()


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class TestWriteJson(unittest.TestCase):
    def test_records_houses_signatures_and_volumes(self):
        with SyntheticData() as d:
            d.file("data/records.json", [{"key": "rec1", "year": "1850", "note": "keep"}])
            d.file("data/volumes.json", {"v1": {"archive": "SOA", "places": ["Holice"]}})
            w = load_tool("write")
            w.ROOT = d.root

            # Add new house and signature (optional v0.2.0 files)
            house_in = d.file("work/house.json", {"village": "Holice", "house_no": "12", "status": "draft"})
            out = _quiet(w.main, ["houses", "holice-12", house_in])
            self.assertIn("added", out)
            houses = _read_json(os.path.join(d.data, "houses.json"))
            self.assertEqual(houses, [{"village": "Holice", "house_no": "12", "status": "draft", "slug": "holice-12"}])

            sig_in = d.file("work/sig.json", {"person": 1, "record": "rec1", "year": 1850, "kind": "signature"})
            _quiet(w.main, ["signatures", "sig_1", sig_in])
            sigs = _read_json(os.path.join(d.data, "signatures.json"))
            self.assertEqual(sigs[0]["img"], "sig_1")

            # Replacement missing existing field fails unless --merge or --replace is passed
            rec_partial = d.file("work/rec_partial.json", {"key": "rec1", "year": "1851"})
            with self.assertRaises(SystemExit) as ctx:
                w.main(["records", "rec1", rec_partial])
            self.assertIn("note", str(ctx.exception))

            # --merge preserves untouched fields
            _quiet(w.main, ["records", "rec1", rec_partial, "--merge"])
            recs = _read_json(os.path.join(d.data, "records.json"))
            self.assertEqual(recs, [{"key": "rec1", "year": "1851", "note": "keep"}])

            # --replace drops missing fields
            _quiet(w.main, ["records", "rec1", rec_partial, "--replace"])
            recs = _read_json(os.path.join(d.data, "records.json"))
            self.assertEqual(recs, [{"key": "rec1", "year": "1851"}])

            # Dict append preserves existing entry
            vol_in = d.file("work/vol.json", {"archive": "MZA"})
            _quiet(w.main, ["volumes", "v2", vol_in])
            vols = _read_json(os.path.join(d.data, "volumes.json"))
            self.assertEqual(set(vols), {"v1", "v2"})
            self.assertEqual(vols["v1"]["places"], ["Holice"])

    def test_rename_document_preview_and_apply(self):
        with SyntheticData() as d:
            d.file("data/documents.json", [{"img": "old_doc", "title": "Old"}])
            d.file("data/records.json", [{"key": "rec_1"}])
            d.file("data/highlights.json", {"old_doc": {"boxes": [[0.1, 0.1, 0.5, 0.5]], "status": "ok", "note": ""}})
            d.file("data/website.json", {"home": {"photo": "old_doc"}, "gate": {"answer": "old_doc"}})
            d.file("data/story.md", "See [doc](/img/old_doc.jpg) and (crops/old_doc.jpg) and /full/old_doc.jpg here.\n")
            d.file("crops/old_doc.jpg", "CROP")
            d.file("sources/old_doc.jpg", "SRC")
            d.file("web/public/img/old_doc.jpg", "PUB_IMG")
            d.file("web/public/full/old_doc.jpg", "PUB_FULL")

            w = load_tool("write")
            w.ROOT = d.root

            # --preview changes nothing
            out = _quiet(w.main, ["documents", "old_doc", "--rename", "new_doc", "--preview"])
            self.assertIn("Preview", out)
            self.assertTrue(os.path.exists(os.path.join(d.root, "crops", "old_doc.jpg")))

            # Actual rename moves files, updates links, keeps gate untouched
            _quiet(w.main, ["documents", "old_doc", "--rename", "new_doc"])
            self.assertFalse(os.path.exists(os.path.join(d.root, "crops", "old_doc.jpg")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "crops", "new_doc.jpg")))
            self.assertTrue(os.path.exists(os.path.join(d.root, "web", "public", "full", "new_doc.jpg")))
            docs = _read_json(os.path.join(d.data, "documents.json"))
            self.assertEqual(docs[0]["img"], "new_doc")
            hl = _read_json(os.path.join(d.data, "highlights.json"))
            self.assertIn("new_doc", hl)
            web = _read_json(os.path.join(d.data, "website.json"))
            self.assertEqual(web["home"]["photo"], "new_doc")
            self.assertEqual(web["gate"]["answer"], "old_doc")
            with open(os.path.join(d.data, "story.md"), encoding="utf-8") as f:
                story = f.read()
            self.assertIn("/img/new_doc.jpg", story)
            self.assertIn("crops/new_doc.jpg", story)
            self.assertIn("/full/new_doc.jpg", story)


class TestWritePeople(unittest.TestCase):
    def test_link_and_ged_on_dict_and_brace_styles(self):
        with SyntheticData() as d:
            d.file("data/records.json", [{"key": "bap_1850"}, {"key": "mar_1875"}])
            people_src = (
                "P = {\n"
                "    1: dict(n='Jan Novak', st='doc', f=['* 1850'], r=[]),\n"
                "    2: {'n': 'Tomas Novak', 'st': 'doc', 'f': ['* 1820']},\n"
                "}\n"
                "SIDE = [\n"
                "    dict(n='Anna Novak', st='doc', r=[]),\n"
                "    {'n': 'Josef Smith', 'st': 'doc'},\n"
                "]\n"
                "LINES = {}\n"
                "ISSUES = []\n"
                "HYPOTHESES = []\n"
                "SAME = {}\n"
            )
            d.file("data/people.py", people_src)
            w = load_tool("write")
            w.ROOT = d.root

            # link on P (dict(...) style) and P (brace style without r)
            _quiet(w.main, ["link", "1", "bap_1850"])
            _quiet(w.main, ["link", "2", "mar_1875"])
            # link on SIDE (both dict(...) and brace style)
            _quiet(w.main, ["link", "Anna", "bap_1850"])
            _quiet(w.main, ["link", "Josef", "mar_1875"])

            # ged on P[1] (adds ged + uid) and P[2] (brace style, then updates ged)
            _quiet(w.main, ["ged", "1", "@I500001@", "UID-123"])
            _quiet(w.main, ["ged", "2", "@I500002@"])
            _quiet(w.main, ["ged", "2", "@I500999@"])

            with open(os.path.join(d.data, "people.py"), "rb") as f:
                parsed = w.load_people(f.read())
            self.assertEqual(parsed["P"][1]["r"], ["bap_1850"])
            self.assertEqual(parsed["P"][1]["ged"], "@I500001@")
            self.assertEqual(parsed["P"][1]["uid"], "UID-123")
            self.assertEqual(parsed["P"][2]["r"], ["mar_1875"])
            self.assertEqual(parsed["P"][2]["ged"], "@I500999@")
            self.assertEqual(parsed["SIDE"][0]["r"], ["bap_1850"])
            self.assertEqual(parsed["SIDE"][1]["r"], ["mar_1875"])

    def test_ged_and_link_reject_invalid_inputs(self):
        with SyntheticData() as d:
            d.file("data/records.json", [{"key": "rec1"}])
            d.people({1: {"n": "Jan Novak", "st": "doc", "f": []}})
            w = load_tool("write")
            w.ROOT = d.root

            for bad in (["ged", "1", "I500001"], ["ged", "abc", "@I1@"], ["ged", "99", "@I1@"],
                        ["link", "1", "missing_rec"], ["link", "Nobody", "rec1"]):
                with self.subTest(bad=bad), self.assertRaises(SystemExit):
                    w.main(bad)


if __name__ == "__main__":
    unittest.main()

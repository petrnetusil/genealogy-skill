"""Tests for every rule (# K01 .. # K56) in skills/genealogy/tools/check.py.

Principles:
- `base()` is a minimal synthetic dataset where check.py reports zero errors and zero warnings ("All OK.").
- `RULES` maps each rule ID (`K01`..`K56`) to a single mutation of `base()` and its expected message.
- `test_every_rule_has_a_test` verifies 1:1 correspondence between `# Kxx` tags in check.py and `RULES`.
- `test_every_rule_test_can_fail` automatically disables each `# Kxx` line in turn and asserts that its
  test stops matching — catching misplaced tags or ineffective tests.
"""
import copy
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import SKILL, TOOLS, SyntheticData

KEY = "oakham_baptism_john_smith_1850"
COPY_TOOLS = [
    "check.py", "data_io.py", "validate.py", "kekule.py", "frame.py",
    "evidence_check.py", "family_checks.py", "fact_checks.py", "text_checks.py",
]


def run_check(d, break_subcheck=None, check_src=None):
    """Copy tools into `d.root/tools` and run check.py via subprocess."""
    tools_dst = os.path.join(d.root, "tools")
    os.makedirs(tools_dst, exist_ok=True)
    extra = [os.path.basename(p) for p in glob.glob(os.path.join(TOOLS, "*_checks.py"))]
    for name in dict.fromkeys(COPY_TOOLS + extra):
        src = os.path.join(TOOLS, name)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(tools_dst, name))
    if check_src is not None:
        d.file("tools/check.py", check_src)
    if break_subcheck:
        d.file(
            f"tools/{break_subcheck}.py",
            "def warnings():\n    raise RuntimeError('synthetic crash')\n"
            "def check():\n    raise RuntimeError('synthetic crash')\n",
        )
    r = subprocess.run(
        [sys.executable, "-I", os.path.join(tools_dst, "check.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=d.root,
    )
    return r.returncode, r.stdout + r.stderr


def base():
    return {
        "P": {
            1: dict(
                n="John Smith",
                y="1850–1900",
                st="doc",
                occ="farmer",
                f=["* 1 Jan 1850 Oakham", "† 1 Jan 1900 Oakham"],
                r=[KEY],
            )
        },
        "SAME": {},
        "SIDE": [],
        "LINES": {},
        "ISSUES": [],
        "HYPOTHESES": [],
        "records": [
            {
                "key": KEY,
                "kind": "B",
                "date": "1 Jan 1850",
                "title": "Baptism of John Smith 1850",
                "summary": "Baptism of John Smith in Oakham.",
                "link": "https://example.org/image/1",
            }
        ],
        "transcripts": {KEY: {"orig": "Joannes Smith", "translation": "John Smith"}},
        "highlights": {KEY: [0.1, 0.1, 0.9, 0.9]},
        "places": {"Oakham": {"lat": 52.67, "lon": -0.73}},
        "files": {
            "data/curiosities.md": "# Curiosities\n",
            "crops/" + KEY + ".jpg": "jpg",
        },
        "people_py": None,
        "break_subcheck": None,
    }


def write_state(d, s):
    if s["people_py"] is not None:
        d.file("data/people.py", s["people_py"])
    else:
        d.file(
            "data/people.py",
            "".join(f"{k} = {s[k]!r}\n" for k in ("P", "SAME", "SIDE", "LINES", "ISSUES", "HYPOTHESES")),
        )
    for name in ("records", "transcripts", "highlights", "places"):
        d.file(f"data/{name}.json", s[name])
    for rel, content in s["files"].items():
        d.file(rel, content)


def run_state(s, check_src=None):
    with SyntheticData() as d:
        write_state(d, s)
        return run_check(d, break_subcheck=s["break_subcheck"], check_src=check_src)


def without_rule(kid):
    """Return check.py source with rule `kid`'s append/sys.exit disabled."""
    with open(os.path.join(TOOLS, "check.py"), encoding="utf-8") as f:
        lines = f.read().split("\n")
    idx = next(i for i, line in enumerate(lines) if re.search(rf"#\s*{kid}\b", line))
    lines[idx], count = re.subn(
        r"\b(?:err|warn|info)\.append\(|\bsys\.exit\(",
        "(lambda *a: None)(",
        lines[idx],
        count=1,
    )
    assert count == 1, f"{kid}: no append or sys.exit on the tagged line – tag is on the wrong line"
    return "\n".join(lines)


# ---- Mutations: one per rule K01..K56 ----
def _p(people):
    def f(s):
        s["P"].update(people)
    return f


def _vol_no_image(s):
    s["records"][0]["volume"] = "v1"
    s["files"]["data/volumes.json"] = json.dumps(
        {"v1": {"archive": "County Archive", "portal": "ARON", "title": "Vol 1", "url": "https://example.org/v1"}}
    )


def _summary_uncovered(s):
    s["P"][1]["summary"] = (
        "Farmed in Oakham, built a stone barn, purchased the riverside meadow, and planted an apple orchard."
    )
    s["files"]["data/memories.json"] = json.dumps(
        {"1": [{"kind": "memory", "text": "Farmed in Oakham.", "sources": []}]}
    )


def _dup_record(s): s["records"].append(copy.deepcopy(s["records"][0]))
def _no_person_1(s): s["P"] = {2: s["P"].pop(1)}
def _key_zero(s): s["P"][0] = dict(n="Zero Smith", st="fam")
def _bad_status(s): s["P"][1]["st"] = "certain"
def _missing_rec_ref(s): s["P"][1]["r"].append("nonexistent_record")
def _side(**kw):
    def f(s):
        s["SIDE"] = [dict(dict(n="Anna Smith", k=1, t="Sister of John."), **kw)]
    return f
def _same_nowhere(s): s["SAME"] = {3: 99}
def _same_placeholder(s): s["P"][2] = dict(n="father unknown", st="unk"); s["SAME"] = {3: 2}
def _lines(L): return lambda s: s.__setitem__("LINES", L)
def _doc(**kw): return lambda s: s["files"].__setitem__("data/documents.json", json.dumps([kw]))
def _bad_issue(s): s["ISSUES"] = [123]
def _open_issue(*ids):
    return lambda s: s.__setitem__("ISSUES", [("Who was the father?", "Open: unknown.", *([list(ids)] if ids else []))])
def _tr(val): return lambda s: s["transcripts"].__setitem__(KEY, val)
def _missing_field(s): del s["records"][0]["kind"]
def _bad_volume(s): s["records"][0]["volume"] = "missing_vol"
def _no_link(s): del s["records"][0]["link"]
def _no_crop(s): del s["files"]["crops/" + KEY + ".jpg"]
def _no_hl(s): s["highlights"] = {}
def _no_tr(s): s["transcripts"] = {}
def _uncited_rec(s): s["records"].append(dict(s["records"][0], key="uncited_record"))
def _missing_line(s):
    s["P"].update({
        2: dict(n="Charles Smith", st="fam"),
        4: dict(n="Joseph Smith", st="fam"),
        8: dict(n="William Smith", st="prob"),
    })
def _off_map(s): s["P"][1]["f"] = ["* 1 Jan 1850 Nowhere", "† 1 Jan 1900 Nowhere"]
def _bad_ged(s): s["P"][1]["ged"] = "I12"
def _dup_ged(s): s["P"][1]["ged"] = "@I1@"; s["P"][2] = dict(n="Charles Smith", st="fam", ged="@I1@")
def _missing_ged(s): s["P"][1]["ged"] = "@I1@"; s["P"][2] = dict(n="Charles Smith", st="fam")
def _wrong_partner(s):
    s["P"].update({
        2: dict(n="Charles Smith", st="fam", f=["× 1849 Oakham, Mary Taylor"]),
        3: dict(n="Anna Brown", st="fam"),
    })
def _house_no(s): s["P"][1]["f"].append("lived in Oakham no. 23")
def _place(e): return lambda s: s["places"].__setitem__("Rutland", e)
def _sample_web(s): s["files"]["data/website.json"] = '{"title": "The Novák Family Tree"}'
def _sensitive(s): s["files"]["data/curiosities.md"] = "# Curiosities\n\n## Uncle\n\nIn 1990 he was in prison.\n"
def _six_gens(s): s["P"][32] = dict(n="William Smith", st="fam")
def _broken_sub(s): s["break_subcheck"] = "family_checks"
def _broken_people(s): s["people_py"] = "P = {1: \n"
def _marriage_fmt(fact):
    return lambda s: s["P"].update({
        2: dict(n="Charles Smith", st="fam", f=[fact]),
        3: dict(n="Mary Taylor", st="fam"),
    })
def _death_fmt(fact): return lambda s: s["P"][1].__setitem__("f", ["* 1 Jan 1850 Oakham", fact])


def _dup_person_key(s):
    p1 = repr(s["P"][1])
    s["people_py"] = (
        f"P = {{1: {p1}, 1: {p1}}}\n"
        + "".join(f"{k} = {s[k]!r}\n" for k in ("SAME", "SIDE", "LINES", "ISSUES", "HYPOTHESES"))
    )


def _house_missing_crop(s):
    s["files"]["data/houses.json"] = json.dumps([{
        "slug": "smith-1",
        "maps": [{"layer": "1vm_1764", "img": "map_missing"}],
    }])


def _house_missing_layer(s):
    s["files"]["data/website.json"] = json.dumps({"country": "Czechia"})
    s["files"]["crops/map_ok.jpg"] = "jpg"
    s["files"]["data/houses.json"] = json.dumps([{
        "slug": "smith-2",
        "maps": [
            {"layer": "otisk_1840", "img": "map_ok"},
            {"layer": "letecka_1954", "img": "map_ok"},
            {"layer": "ortofoto_dnes", "img": "map_ok"},
        ],
    }])


RULES = {
    "K01": (_dup_record, "ERROR: records with the same key"),
    "K02": (_no_person_1, "ERROR: person 1 is missing"),
    "K03": (_key_zero, "ERROR: person 0: the number must be a positive integer"),
    "K04": (_p({6: dict(n="Charles Smith", st="fam")}), "their child 3 is missing in the tree"),
    "K05": (_bad_status, "ERROR: person 1: unknown status 'certain'"),
    "K06": (_missing_rec_ref, "ERROR: person 1 (John Smith) cites a non-existent record 'nonexistent_record'"),
    "K07": (_p({2: dict(n="Charles Smith", st="doc")}), "is 'doc' (documented) but cites no record"),
    "K08": (_side(k=99), "ERROR: side relative 'Anna Smith' belongs to non-existent person 99"),
    "K09": (_side(r=["missing_rec"]), "ERROR: side relative 'Anna Smith' cites a non-existent record 'missing_rec'"),
    "K10": (_side(t=""), "side relative 'Anna Smith' has no text (t)"),
    "K11": (_same_nowhere, "ERROR: SAME: 3 -> 99, but person 99 does not exist"),
    "K12": (_same_placeholder, "ERROR: SAME: 3 -> 2, but person 2 is a placeholder"),
    "K13": (_lines({5: ("Smith",)}), "ERROR: LINES: line 5"),
    "K14": (_lines({8: ("Smith",), 9: ("smith",)}), "ERROR: LINES: lines 8, 9 have the same name"),
    "K15": (_doc(img="doc1", caption=""), "document doc1 has no caption"),
    "K16": (_doc(img="doc1", caption="Marriage certificate"), "document doc1: crops/doc1.jpg is missing"),
    "K17": (_bad_issue, "ERROR: ISSUES[0]: must be a text"),
    "K18": (_tr("just text"), f"ERROR: transcripts.json \"{KEY}\": must be"),
    "K19": (_tr({"orig": "a", "translation": "b", "extra": "c"}), f"transcripts.json \"{KEY}\": unknown key extra"),
    "K20": (_tr({"orig": "a"}), f"transcripts.json \"{KEY}\": translation is missing"),
    "K21": (_missing_field, f"ERROR: record {KEY}: field 'kind' is missing"),
    "K22": (_bad_volume, f"ERROR: record {KEY}: volume 'missing_vol' is not in data/volumes.json"),
    "K23": (_no_link, f"record {KEY}: link to the image is missing"),
    "K24": (_no_crop, f"record {KEY}: crop crops/{KEY}.jpg is missing"),
    "K25": (_no_hl, f"record {KEY}: highlight box is missing"),
    "K26": (_no_tr, f"record {KEY}: transcription and translation are missing"),
    "K27": (_uncited_rec, "record uncited_record: no person cites it"),
    "K28": (_missing_line, "LINES: line missing for 8 (William Smith)"),
    "K29": (_off_map, "map: 1 documented ancestors have no place from data/places.json"),
    "K30": (_bad_ged, "ERROR: person 1: ged 'I12' is not a GEDCOM person ID"),
    "K31": (_dup_ged, "people 1, 2 share the same ged @I1@"),
    "K32": (_missing_ged, "info: 1 people without a GEDCOM link (ged)"),
    "K33": (_wrong_partner, "person 2 (Charles Smith): no marriage (×) names partner 3"),
    "K34": (_house_no, "person 1 (John Smith): house no. 23 is in no cited record"),
    "K35": (_place({"re": "Rutland"}), "place Rutland: has no coordinates"),
    "K36": (_place({"re": "(", "lat": 52, "lon": -1}), "ERROR: place Rutland: bad expression '('"),
    "K37": (_sample_web, "website.json: still contains sample texts"),
    "K38": (_sensitive, "SENSITIVE (curiosities.md)"),
    "K39": (_six_gens, "the Smith line already has 6 generations"),
    "K40": (_broken_sub, "ERROR: check tools/family_checks.py did not run (crashed)"),
    "K41": (_broken_people, "ERROR: data/people.py cannot be read"),
    "K42": (_marriage_fmt("× 1849 Oakham Mary Taylor"), "1 marriages without a comma between place and partner"),
    "K43": (_marriage_fmt("× 1849 Rutland, Mary Taylor"), "1 marriages with a place not in places.json"),
    "K44": (_death_fmt("† 1 Jan 1900 Oakham tuberculosis"), "1 facts (*, †) with a complement after the place without a comma"),
    "K45": (_open_issue(), "ISSUES[0] \"Who was the father?\": open question has no person numbers"),
    "K46": (_open_issue(99), "ERROR: ISSUES[0] \"Who was the father?\": person 99 is not in data/people.py"),
    "K47": (lambda s: s["P"][1]["f"].append("† before 1901"), "1× multiple birth (*) or death (†) facts on one person"),
    "K48": (_dup_person_key, "ERROR: data/people.py: key 1 appears twice in P"),
    "K49": (
        lambda s: s["files"].__setitem__(
            "data/signatures.json",
            json.dumps([{"img": "sig_x", "person": 1, "record": KEY, "year": 1850, "text": "John Smith"}]),
        ),
        "ERROR: signatures.json[0] \"John Smith\": missing crop crops/sig_x.jpg",
    ),
    "K50": (_summary_uncovered, "1 people have details in summary missing from memories.json"),
    "K51": (_vol_no_image, "has volume 'v1', but image number is missing"),
    "K52": (
        lambda s: s["P"][1]["f"].append("lived in Oakham (see report.pdf)"),
        "1× raw filename in public person text",
    ),
    "K53": (
        lambda s: s["files"].__setitem__("data/curiosities.md", "# Curiosities\nScans in work/chronicle/.\n"),
        "1× work note or project path in public web text",
    ),
    "K54": (_house_missing_crop, "ERROR: houses.json (smith-1): missing crop crops/map_missing.jpg"),
    "K55": (_house_missing_layer, "houses.json (smith-2): missing base map layer (1st Military Survey)"),
    "K56": (
        lambda s: s["records"][0].__setitem__("link", "javascript:alert(1)"),
        f"ERROR: record {KEY}: link 'javascript:alert(1)' must start with http(s)://",
    ),
}


class TestBaseAndMeta(unittest.TestCase):
    def test_base_passes_cleanly(self):
        code, out = run_state(base())
        self.assertEqual(code, 0, out)
        self.assertIn("All OK.", out)

    def test_every_rule_has_a_test(self):
        with open(os.path.join(TOOLS, "check.py"), encoding="utf-8") as f:
            tags = re.findall(r"#\s*(K\d\d)\b", f.read())
        self.assertEqual(len(tags), len(set(tags)), "duplicate # Kxx tag in check.py")
        self.assertEqual(
            sorted(set(tags) ^ set(RULES)),
            [],
            "mismatch between # Kxx tags in check.py and RULES in test_check_rules.py",
        )


class TestCheckRules(unittest.TestCase):
    def test_every_rule_test_can_fail(self):
        """Disabling each rule # Kxx must cause its test assertion to stop matching."""
        did_not_fail = []
        for kid, (mutate, expected) in RULES.items():
            s = base()
            mutate(s)
            if expected in run_state(s, check_src=without_rule(kid))[1]:
                did_not_fail.append(kid)
        self.assertEqual(did_not_fail, [], "these rule tests still matched even with the rule disabled")


def _make_rule_test(kid, mutate, expected):
    def test(self):
        s = base()
        mutate(s)
        code, out = run_state(s)
        self.assertIn(expected, out, f"{kid}: expected message not found:\n{out}")
        if expected.startswith("ERROR"):
            self.assertEqual(code, 1, f"{kid}: ERROR must exit with code 1")
    test.__doc__ = f"{kid}: {expected}"
    return test


for _kid, (_mut, _exp) in RULES.items():
    setattr(TestCheckRules, f"test_{_kid}", _make_rule_test(_kid, _mut, _exp))


class TestCheckEdgeCases(unittest.TestCase):
    def test_k18_non_dict_transcript_does_not_crash_house_check(self):
        s = base()
        s["P"][1]["f"].append("lived in Oakham no. 12")
        s["transcripts"][KEY] = "broken string transcript"
        code, out = run_state(s)
        self.assertEqual(code, 1, out)
        self.assertIn("ERROR: transcripts.json", out)
        self.assertIn("house no. 12 is in no cited record", out)
        self.assertNotIn("Traceback", out)

    def test_k40_isolated_subcheck_does_not_skip_other_subchecks(self):
        s = base()
        s["break_subcheck"] = "family_checks"
        s["files"]["data/curiosities.md"] = "## Chapter\n\nClaim.[^1]\n"
        code, out = run_state(s)
        self.assertEqual(code, 1, out)
        self.assertIn("did not run (crashed)", out)
        self.assertIn("[^1]", out)   # text_checks still ran after family_checks crashed

    def test_k42_k44_valid_formats_and_exceptions(self):
        s = base()
        s["P"].update({
            2: dict(n="Charles Smith", st="fam", f=["× 1849 Oakham, Mary Taylor"]),
            3: dict(n="Mary Taylor", st="fam", f=["† 1890 Oakham, cause: cholera, aged 60"]),
            4: dict(n="Edward Smith", st="fam", f=["× Dorothy"]),   # partner without place
            5: dict(n="Dorothy Grey", st="fam", f=["* 1820 Stratford upon Avon"]),
        })
        s["places"]["Stratford upon Avon"] = {"lat": 52.19, "lon": -1.71}
        code, out = run_state(s)
        self.assertEqual(code, 0, out)
        self.assertNotIn("marriages without a comma", out)
        self.assertNotIn("marriages with a place not in places.json", out)
        self.assertNotIn("complement after the place", out)

    def test_k38_sensitive_exceptions_and_everywhere(self):
        def check_sens(text, website=None):
            s = base()
            s["files"]["data/curiosities.md"] = f"# Curiosities\n\n## Note\n\n{text}\n"
            if website is not None:
                s["files"]["data/website.json"] = json.dumps(website)
            return "SENSITIVE" in run_state(s)[1]

        self.assertFalse(check_sens("In 1790 he was in prison."))
        self.assertFalse(check_sens("In 1990 he had no debts."))
        self.assertFalse(check_sens("In 1990 he was in prison.", {"sensitive_approved": ["was in prison"]}))
        self.assertTrue(check_sens("In 1990 he was in prison. Then divorce.", {"sensitive_approved": ["was in prison"]}))
        self.assertFalse(check_sens("In 1930 illegitimate birth.", {"sensitive_everywhere": ["illegitim"]}))

    def test_k23_k51_offline_portals_exempt(self):
        for portal in ("registry office", "official extract", "archive – ordered scan"):
            with self.subTest(portal=portal):
                s = base()
                del s["records"][0]["link"]
                s["records"][0]["volume"] = "off1"
                s["files"]["data/volumes.json"] = json.dumps(
                    {"off1": {"archive": "Office", "portal": portal, "title": "Extract", "url": ""}}
                )
                code, out = run_state(s)
                self.assertEqual(code, 0, out)
                self.assertNotIn("link to the image is missing", out)
                self.assertNotIn("image number is missing", out)

    def test_k52_filename_allowed_in_note_only(self):
        s = base()
        s["P"][1]["note"] = "Extracted from scan_1850.pdf."
        code, out = run_state(s)
        self.assertEqual(code, 0, out)
        self.assertNotIn("raw filename", out)

    def test_k53_villages_json_scanned_and_comments_urls_ignored(self):
        s = base()
        s["files"]["data/curiosities.md"] = (
            "# Curiosities\n\n"
            "<!-- scans in sources/chronicle, do not publish -->\n"
            "Catalogue https://example.org/data/work/x.json\n"
        )
        code, out = run_state(s)
        self.assertEqual(code, 0, out)
        self.assertNotIn("work note or project path", out)

        s["files"]["data/villages/oakham.json"] = json.dumps({
            "village": "Oakham",
            "intro": "See tools/chronicle.py (not for web).",
            "events": [],
        })
        code2, out2 = run_state(s)
        self.assertEqual(code2, 0, out2)
        self.assertIn("work note or project path", out2)
        self.assertIn("villages/oakham.json", out2)

    def test_k55_gated_behind_country_czechia(self):
        # Non-Czech house with 1 map layer gets ZERO K55 warnings!
        s = base()
        s["files"]["data/website.json"] = json.dumps({"country": "England"})
        s["files"]["crops/map_ok.jpg"] = "jpg"
        s["files"]["data/houses.json"] = json.dumps([{
            "slug": "oakham-1",
            "maps": [{"layer": "ordnance_1880", "img": "map_ok"}],
        }])
        code, out = run_state(s)
        self.assertEqual(code, 0, out)
        self.assertNotIn("missing base map layer", out)

        # Czech house with all 4 base layers also passes cleanly
        s2 = base()
        s2["files"]["data/website.json"] = json.dumps({"country": "Czechia"})
        for suf in ("1vm", "1840", "1954", "today", "photo"):
            s2["files"][f"crops/map_h_{suf}.jpg"] = "jpg"
        s2["files"]["data/houses.json"] = json.dumps([{
            "slug": "holice-1",
            "maps": [
                {"layer": "1vm_1764", "img": "map_h_1vm"},
                {"layer": "otisk_1840", "img": "map_h_1840"},
                {"layer": "letecka_1954", "img": "map_h_1954"},
                {"layer": "ortofoto_dnes", "img": "map_h_today"},
            ],
            "photos": [{"img": "map_h_photo"}],
        }])
        code2, out2 = run_state(s2)
        self.assertEqual(code2, 0, out2)
        self.assertNotIn("houses.json", out2)

    def test_k56_unsafe_volume_url(self):
        s = base()
        s["files"]["data/volumes.json"] = json.dumps(
            {"v1": {"archive": "A", "portal": "ARON", "title": "1", "url": "javascript:void(0)"}}
        )
        code, out = run_state(s)
        self.assertEqual(code, 1, out)
        self.assertIn("ERROR: volume v1: link 'javascript:void(0)' must start with http(s)://", out)

    def test_excluded_record_and_new_kinds_and_hypotheses_and_16_lines(self):
        s = base()
        s["records"].append(dict(s["records"][0], key="rec_idx", kind="I", excluded="different family"))
        s["records"].append(dict(s["records"][0], key="rec_urb", kind="U", excluded="unmatched"))
        s["files"]["crops/rec_idx.jpg"] = "jpg"
        s["files"]["crops/rec_urb.jpg"] = "jpg"
        s["highlights"]["rec_idx"] = [0.1, 0.1, 0.9, 0.9]
        s["highlights"]["rec_urb"] = [0.1, 0.1, 0.9, 0.9]
        s["transcripts"]["rec_idx"] = {"orig": "x", "translation": "y"}
        s["transcripts"]["rec_urb"] = {"orig": "x", "translation": "y"}
        s["LINES"] = {16: ("Smith", "desc"), 17: ("Brown", "desc")}
        code, out = run_state(s)
        self.assertEqual(code, 0, out)
        self.assertIn("All OK.", out)

        # Non-dict HYPOTHESES is an ERROR (upstream 0.10.2)
        s_bad_h = base()
        s_bad_h["HYPOTHESES"] = ["not a dict"]
        code_h, out_h = run_state(s_bad_h)
        self.assertEqual(code_h, 1, out_h)
        self.assertIn("ERROR: HYPOTHESES[0]: must be a dict", out_h)

        # Unknown kind is an ERROR
        s_bad_k = base()
        s_bad_k["records"][0]["kind"] = "Z"
        code_k, out_k = run_state(s_bad_k)
        self.assertEqual(code_k, 1, out_k)
        self.assertIn("unknown kind 'Z'", out_k)

    def test_friendly_syntax_errors_without_traceback(self):
        s = base()
        s["people_py"] = 'P = {1: dict(n="John" st="doc")}\n'
        code, out = run_state(s)
        self.assertEqual(code, 1, out)
        self.assertIn("ERROR: data/people.py cannot be read", out)
        self.assertNotIn("Traceback", out)

        s2 = base()
        s2["files"]["data/volumes.json"] = '{\n  "v1": {"url": "x"\n  "portal": "ARON"}\n}\n'
        code2, out2 = run_state(s2)
        self.assertEqual(code2, 1, out2)
        self.assertIn("ERROR: data/volumes.json cannot be read", out2)
        self.assertNotIn("Traceback", out2)

    def test_templates_empty_data_and_untouched_sample(self):
        # Empty template/data/ -> 0 errors and 0 warnings
        tmp_empty = tempfile.mkdtemp(prefix="genealogy_tpl_empty_")
        try:
            shutil.copytree(os.path.join(SKILL, "template", "data"), os.path.join(tmp_empty, "data"))
            shutil.copytree(TOOLS, os.path.join(tmp_empty, "tools"))
            r = subprocess.run(
                [sys.executable, "-I", os.path.join(tmp_empty, "tools", "check.py")],
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=tmp_empty,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("All OK.", r.stdout)
        finally:
            shutil.rmtree(tmp_empty, ignore_errors=True)

        # Untouched v0.1.0 template/sample/ -> 0 errors (exit code 0)
        tmp_sample = tempfile.mkdtemp(prefix="genealogy_tpl_sample_")
        try:
            shutil.copytree(os.path.join(SKILL, "template", "sample"), os.path.join(tmp_sample, "data"))
            shutil.copytree(os.path.join(SKILL, "template", "sample_crops"), os.path.join(tmp_sample, "crops"))
            shutil.copytree(TOOLS, os.path.join(tmp_sample, "tools"))
            r = subprocess.run(
                [sys.executable, "-I", os.path.join(tmp_sample, "tools", "check.py")],
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=tmp_sample,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("ERROR:", r.stdout + r.stderr)
        finally:
            shutil.rmtree(tmp_sample, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

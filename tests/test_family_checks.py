"""Unit tests for skills/genealogy/tools/family_checks.py."""
import os
import unittest

from helpers import SyntheticData, load_tool


def run_check(P, SAME=None, records=(), transcripts=None, log="", website=None):
    with SyntheticData() as d:
        d.people(P, SAME)
        d.file("data/records.json", list(records))
        d.file("data/transcripts.json", transcripts or {})
        d.file("data/research_log.md", log)
        if website is not None:
            d.file("data/website.json", website)
        mod = load_tool("family_checks")
        mod.DATA = os.path.join(d.root, "data")
        return mod.warnings()


class TestFamilyChecks(unittest.TestCase):
    def test_clean_data_passes(self):
        P = {1: dict(n="John Smith", st="doc", f=["* 1850", "† 1900"], r=[])}
        self.assertEqual(run_check(P), [])

    def test_a_baptism_names_parent_missing_r(self):
        P = {
            1: dict(n="John Smith", st="doc", f=["* 1850"], r=["bapt_john"]),
            2: dict(n="Thomas Smith", st="doc", f=["* 1820"], r=[]),
        }
        out = run_check(
            P,
            records=[{"key": "bapt_john", "kind": "B"}],
            transcripts={"bapt_john": {"translation": "John, son of Thomas Smith, farmer."}},
        )
        self.assertTrue(any("bapt_john" in o and "parent 2" in o for o in out), out)

    def test_a_multilingual_godparent_and_witness_filter(self):
        P = {
            1: dict(n="Tobias Miller", st="doc", f=["* 1680"], r=["bapt_other"]),
            2: dict(n="John Miller", st="prob", f=["* 1648"], r=[]),
            3: dict(n="Dorothy Baker", st="prob", f=[], r=[]),
        }
        cases = [
            "Baptised Francis, son of James Turner; godfather John Miller, witnesses Matthew Baker and Dorothy Baker.",
            "Baptizatus Franciscus, filius Jacobi; patrinus John Miller, testes Dorothy Baker.",
            "Getauft Franz, Sohn des Jakob; Taufpate John Miller, Zeugen Dorothy Baker.",
            "Pokřtěn František, syn Jakuba; kmotr John Miller, svědci Dorothy Baker.",
        ]
        for text in cases:
            with self.subTest(text=text[:30]):
                out = run_check(
                    P,
                    records=[{"key": "bapt_other", "kind": "B"}],
                    transcripts={"bapt_other": {"translation": text}},
                )
                self.assertEqual(out, [], f"False positive for: {text}")

    def test_a_parent_after_godparent_in_new_sentence_is_reported(self):
        P = {
            1: dict(n="John Smith", st="doc", f=["* 1850"], r=["bapt_john"]),
            2: dict(n="Thomas Smith", st="doc", f=["* 1820"], r=[]),
        }
        out = run_check(
            P,
            records=[{"key": "bapt_john", "kind": "B"}],
            transcripts={"bapt_john": {"translation": "Baptised by priest Joseph Brown; godfather Peter Grey. Father Thomas Smith, farmer."}},
        )
        self.assertTrue(any("bapt_john" in o for o in out), out)

    def test_a_website_not_parent_exclusion(self):
        P = {
            1: dict(n="John Smith", st="doc", f=["* 1850"], r=["bapt_john"]),
            2: dict(n="Thomas Smith", st="doc", f=["* 1820"], r=[]),
        }
        out = run_check(
            P,
            records=[{"key": "bapt_john", "kind": "B"}],
            transcripts={"bapt_john": {"translation": "Father Thomas Smith, farmer."}},
            website={"not_parent": [["bapt_john", 2]]},
        )
        self.assertEqual(out, [])

    def test_b_fact_after_death_and_burial_exception(self):
        P = {1: dict(n="John Smith", st="doc", f=["* 1720", "† 1773", "farmer 1790"], r=[])}
        out = run_check(P)
        self.assertTrue(any("later year" in o for o in out), out)

        P_ok = {1: dict(n="John Smith", st="doc", f=["* 1720", "† 1773", "buried 1774"], r=[])}
        self.assertEqual(run_check(P_ok), [])

    def test_c_living_person_full_dob_in_log(self):
        P = {1: dict(n="Peter Smith", st="fam", y="* 1986", f=[], r=[])}
        out = run_check(P, log="| 5 | 2026-01-01 | Peter Smith * 3 Apr 1986 |\n")
        self.assertTrue(any(o.startswith("PRIVACY") for o in out), out)

    def test_d_duplicate_ancestor_and_same(self):
        P = {
            4: dict(n="John Smith", st="doc", f=["* 1800"], r=[]),
            10: dict(n="John Smith", st="doc", f=["* 1800"], r=[]),
        }
        out = run_check(P)
        self.assertTrue(any("same name" in o for o in out), out)
        self.assertEqual(run_check(P, SAME={10: 4}), [])


if __name__ == "__main__":
    unittest.main()

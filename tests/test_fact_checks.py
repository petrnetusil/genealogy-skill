"""Unit tests for skills/genealogy/tools/fact_checks.py."""
import unittest

from helpers import SyntheticData, load_tool


def run_check(P, SAME=None, records=("r1",), places=None):
    with SyntheticData() as d:
        d.file("data/records.json", [{"key": k} for k in records])
        d.file("data/places.json", places if places is not None else {"Oakham": {}})
        mod = load_tool("fact_checks")
        mod.ROOT = d.root
        mod._people = lambda: (P, SAME or {})
        return mod.check()


def person(**kw):
    base = dict(n="John Smith", st="doc", f=["* 1 Jan 1850 Oakham"], r=["r1"])
    base.update(kw)
    return base


class TestFactChecks(unittest.TestCase):
    def test_valid_person_passes(self):
        errs, warns = run_check({1: person(occ="farmer")})
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_a_invalid_occupation_word_and_too_long(self):
        errs, _ = run_check({1: person(occ="siblings: Anna")})
        self.assertTrue(any("not an occupation" in e for e in errs), errs)

        errs_de, _ = run_check({1: person(occ="katholisch")})
        self.assertTrue(any("not an occupation" in e for e in errs_de), errs_de)

        long_occ = "farmer and blacksmith and wheelwright and innkeeper in Oakham"
        self.assertGreater(len(long_occ), 40)
        errs_long, _ = run_check({1: person(occ=long_occ)})
        self.assertTrue(any("not an occupation" in e for e in errs_long), errs_long)

    def test_b_exact_duplicate_fact(self):
        errs, _ = run_check({1: person(f=["* 1 Jan 1850 Oakham", "farmer", "farmer"])})
        self.assertTrue(any("duplicate fact" in e for e in errs), errs)

    def test_c_abbreviated_duplicate_marriage(self):
        errs, _ = run_check({1: person(f=["* 1 Jan 1850 Oakham", "× Anna White", "× 3 Mar 1875 Oakham, Anna White"])})
        self.assertTrue(any("abbreviated duplicate" in e for e in errs), errs)

    def test_d_repeated_occupation_warning(self):
        _, warns = run_check({1: person(occ="farmer", f=["* 1 Jan 1850 Oakham", "farmer", "farmer (census 1880)"])})
        self.assertTrue(any("merge into one fact" in w for w in warns), warns)

    def test_e_missing_occ_suggestion(self):
        P = {
            1: person(f=["* 1 Jan 1850 Oakham", "farmer, Oakham no. 12"]),
            2: person(n="Joseph Smith", occ="farmer", f=["* 1 Jan 1820 Oakham"]),
        }
        _, warns = run_check(P)
        self.assertTrue(any("person 1" in w and "has no occ" in w for w in warns), warns)

    def test_f_missing_record_doc_error_and_prob_warning(self):
        errs, warns = run_check({1: person(st="doc", r=[])})
        self.assertTrue(any("cites no record" in e for e in errs), errs)

        errs_p, warns_p = run_check({1: person(st="prob", r=[])})
        self.assertEqual(errs_p, [])
        self.assertTrue(any("cites no record" in w for w in warns_p), warns_p)

        errs_ok, warns_ok = run_check({1: person(st="doc", r=[], no_record="index only")})
        self.assertEqual(errs_ok, [])
        self.assertEqual(warns_ok, [])

    def test_g_parent_too_young_or_too_old(self):
        P = {
            1: person(f=["* 1735 Oakham"]),
            2: person(n="Young Father", f=["* 1722 Oakham"]),   # 13 < 14
        }
        errs, _ = run_check(P)
        self.assertTrue(any("person 2" in e and "13 years old" in e for e in errs), errs)

        P_old = {
            1: person(f=["* 1850 Oakham"]),
            2: person(n="Old Father", f=["* 1775 Oakham"]),   # 75 > 70
            3: person(n="Old Mother", f=["* 1795 Oakham"]),   # 55 > 52
        }
        errs_old, _ = run_check(P_old)
        self.assertTrue(any("person 2" in e and "75 years old" in e for e in errs_old), errs_old)
        self.assertTrue(any("person 3" in e and "55 years old" in e for e in errs_old), errs_old)

    def test_g_birth_after_parent_death(self):
        P_mom = {1: person(f=["* 1850 Oakham"]), 3: person(n="Anna Smith", f=["* 1820 Oakham", "† 1849 Oakham"])}
        errs_m, _ = run_check(P_mom)
        self.assertTrue(any("person 3" in e and "after parent's death" in e for e in errs_m), errs_m)

        P_dad_bad = {1: person(f=["* 1852 Oakham"]), 2: person(n="Father", f=["* 1820 Oakham", "† 1850 Oakham"])}
        errs_d, _ = run_check(P_dad_bad)
        self.assertTrue(any("person 2" in e and "after parent's death" in e for e in errs_d), errs_d)

        # Posthumous child (1 year after father's death) is allowed
        P_dad_ok = {1: person(f=["* 1851 Oakham"]), 2: person(n="Father", f=["* 1820 Oakham", "† 1850 Oakham"])}
        errs_ok, _ = run_check(P_dad_ok)
        self.assertEqual(errs_ok, [])

    def test_g_marriage_and_children_under_14(self):
        errs_m, _ = run_check({1: person(f=["* 1850 Oakham", "× 1862 Oakham, Anna"])})
        self.assertTrue(any("age 12" in e for e in errs_m), errs_m)

        errs_c, _ = run_check({1: person(f=["* 1850 Oakham", "children: 1861 Joseph"])})
        self.assertTrue(any("age 11" in e for e in errs_c), errs_c)

    def test_h_unknown_place_warning(self):
        _, warns = run_check({1: person(f=["* 1 Jan 1850 Unknownville"])})
        self.assertTrue(any("Unknownville" in w for w in warns), warns)


if __name__ == "__main__":
    unittest.main()

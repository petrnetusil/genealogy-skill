"""Tests for tools/evidence_check.py: story sources, footnotes, frontmatter, and ancestor chronology."""
import unittest

from helpers import SyntheticData, load_tool


def chronology(P):
    with SyntheticData() as d:
        d.people(P)
        mod = load_tool("evidence_check")
        mod.DATA = d.data
        return mod.check_chronology()


def stories(text, records=("bap_1850",), filename="data/curiosities.md"):
    with SyntheticData() as d:
        d.file(filename, text)
        d.file("data/records.json", [{"key": k} for k in records])
        mod = load_tool("evidence_check")
        mod.DATA, mod.ROOT = d.data, d.root
        return mod.check_stories()


def rules(out):
    return [(o[0], o[1], o[2]) for o in out]


class TestChronology(unittest.TestCase):
    def test_valid_family_passes(self):
        P = {
            1: dict(n="Jan Novak", st="doc", f=["* 1 Jan 1850"]),
            2: dict(n="Vaclav Novak", st="doc", f=["* 1 Jan 1820", "× 1 Jan 1849 Anna", "† 1 Jan 1890"]),
            3: dict(n="Anna Novak", st="doc", f=["* 1 Jan 1825", "× 1 Jan 1849 Vaclav", "† 1 Jan 1890"]),
        }
        self.assertEqual(chronology(P), [])

    def test_born_after_father_death(self):
        P = {
            1: dict(n="Jan Novak", st="doc", f=["* 1 Jan 1852"]),
            2: dict(n="Vaclav Novak", st="doc", f=["* 1 Jan 1820", "† 1 Jan 1850"]),
        }
        self.assertIn(("CERTAIN", "born after the death of the father (> 10 months)", 1), rules(chronology(P)))

    def test_death_before_birth(self):
        P = {1: dict(n="Jan Novak", st="doc", f=["* 1 Jan 1850", "† 1 Jan 1840"])}
        self.assertIn(("CERTAIN", "death before birth", 1), rules(chronology(P)))

    def test_uncertain_ancestor_is_uncertain(self):
        P = {
            1: dict(n="Jan Novak", st="doc", f=["* 1 Jan 1852"]),
            2: dict(n="Vaclav Novak", st="prob", f=["* 1 Jan 1820", "† 1 Jan 1850"]),
        }
        self.assertEqual([o[0] for o in chronology(P)], ["uncertain"])


class TestStories(unittest.TestCase):
    def test_missing_source_link_caught(self):
        v = stories("## Section\n\nText.\n\nSources: [baptism](/source/missing_1850/)\n")
        self.assertTrue(any("missing_1850" in o[2] for o in v["links"]), v["links"])

    def test_existing_source_link_passes(self):
        v = stories("## Section\n\nText.\n\nSources: [baptism](/source/bap_1850/)\n")
        self.assertEqual(v["links"], [])
        self.assertEqual(v["no_sources"], [])

    def test_footnote_definition_counts_as_source_and_frontmatter_ignored(self):
        md = (
            "---\n"
            "title: Family Story\n"
            "lead: Written in 1850–1900\n"
            "---\n\n"
            "## Chapter One\n\n"
            "In 1850 Jan moved to town and died of cholera[^1].\n\n"
            "[^1]: Parish register [death](/source/bap_1850/).\n"
        )
        v = stories(md, filename="data/story.md")
        self.assertEqual(v["no_sources"], [])
        self.assertEqual(v["year_no_source"], [])
        self.assertEqual(v["links"], [])
        self.assertEqual(v["causal"], [])

    def test_causal_claim_without_primary_source_warns(self):
        md = (
            "## Chapter One\n\n"
            "He died of cholera in 1866[^1].\n\n"
            "[^1]: Local folklore and oral tradition.\n"
        )
        v = stories(md, filename="data/story.md")
        self.assertEqual(len(v["causal"]), 1)

    def test_chapter_without_sources_caught(self):
        v = stories("## Section\n\nIn 1850 something happened.\n")
        self.assertTrue(v["no_sources"] or v["year_no_source"], v)

    def test_bottom_of_file_footnotes_pass_and_uncited_chapter_warns(self):
        md = (
            "## Chapter One\n\n"
            "In 1850 Jan moved to town and died of cholera.[^1]\n\n"
            "## Chapter Two\n\n"
            "In 1875 his son built a house.\n\n"
            "## Chapter Three\n\n"
            "In 1890 his grandson married.\n\n"
            "Paragraph two with 1895 date.[^2]\n\n"
            "[^1]: Parish register [death](/source/bap_1850/).\n"
            "[^2]: Marriage register\n"
            "    [marriage](/source/bap_1850/).\n"
        )
        v = stories(md, filename="data/story.md")
        self.assertEqual(v["no_sources"], [("story.md", "Chapter Two")])
        self.assertEqual(len(v["year_no_source"]), 1)
        self.assertEqual(v["year_no_source"][0][1], "Chapter Two")
        self.assertEqual(v["links"], [])
        self.assertEqual(v["causal"], [])
        self.assertEqual(v["stat"], [("story.md", 3, 2)])

    def test_bottom_of_file_footnote_broken_link_caught(self):
        md = (
            "## Chapter One\n\n"
            "In 1850 Jan married.[^1]\n\n"
            "[^1]: [Marriage](/source/missing_key/).\n"
        )
        v = stories(md, filename="data/story.md")
        self.assertEqual(len(v["links"]), 1)
        self.assertIn("missing_key", v["links"][0][2])


if __name__ == "__main__":
    unittest.main()

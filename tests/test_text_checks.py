"""Unit tests for skills/genealogy/tools/text_checks.py."""
import unittest

from helpers import SyntheticData, load_tool

LONG_PARA = "This is a long factual paragraph about ancestors and parish registers, " * 5   # > 200 chars


def run_text(content, rel="data/curiosities.md"):
    with SyntheticData() as d:
        d.file(rel, content)
        mod = load_tool("text_checks")
        mod.ROOT = d.root
        return mod.check()


class TestTextChecksFootnotes(unittest.TestCase):
    def test_valid_footnote_passes(self):
        errs, warns = run_text(f"## Chapter\n\n{LONG_PARA}[^1]\n\n[^1]: Baptism 1850.\n")
        self.assertEqual(errs, [])
        self.assertEqual(warns, [])

    def test_missing_footnote_definition_is_error(self):
        errs, _ = run_text("## Chapter\n\nClaim.[^7]\n")
        self.assertTrue(any("[^7]" in e and "no definition" in e for e in errs), errs)

    def test_duplicate_footnote_definition_is_error(self):
        errs, _ = run_text("## C\n\nClaim.[^1]\n\n[^1]: First.\n[^1]: Second.\n")
        self.assertTrue(any("defined more than once" in e for e in errs), errs)

    def test_unused_footnote_definition_is_warning(self):
        errs, warns = run_text("## C\n\nShort.\n\n[^9]: Unused note.\n")
        self.assertEqual(errs, [])
        self.assertTrue(any("[^9]" in w and "never referenced" in w for w in warns), warns)

    def test_uncited_long_paragraph_is_warning(self):
        _, warns = run_text(f"## Chapter\n\n{LONG_PARA}\n")
        self.assertTrue(any("uncited paragraph" in w for w in warns), warns)

    def test_source_link_covers_paragraph(self):
        _, warns = run_text(f"## Chapter\n\n{LONG_PARA} [baptism](/source/x_1850/)\n")
        self.assertEqual(warns, [])

    def test_checks_story_and_customs_files(self):
        errs1, _ = run_text("---\ntitle: Story\n---\n\n## Ch\n\nClaim.[^2]\n", rel="data/story_smith.md")
        self.assertTrue(any("story_smith.md" in e for e in errs1), errs1)

        errs2, _ = run_text("## Customs\n\nClaim.[^3]\n", rel="data/customs.md")
        self.assertTrue(any("customs.md" in e for e in errs2), errs2)

    def test_legacy_sources_line_covers_paragraph_and_warns_summary(self):
        errs, warns = run_text(f"## Chapter\n\n{LONG_PARA}\n\nSources: Parish register 1850.\n")
        self.assertEqual(errs, [])
        self.assertTrue(any("1× legacy 'Sources:' line" in w for w in warns), warns)
        self.assertFalse(any("uncited paragraph" in w for w in warns), warns)


class TestTextChecksLogAndStatus(unittest.TestCase):
    HEADER = "| # | date | source | range | searched | result | citation |\n|---|---|---|---|---|---|---|\n"

    def run_log(self, nums):
        rows = "".join(f"| {n} | 2026-01-01 | ARON | img 1 | X | none | - |\n" for n in nums)
        with SyntheticData() as d:
            d.file("data/research_log.md", self.HEADER + rows)
            mod = load_tool("text_checks")
            mod.ROOT = d.root
            return mod.check_log_numbers(), mod.check()[0]

    def test_sequential_log_rows_pass(self):
        self.assertEqual(self.run_log([1, 2, 3])[0], [])

    def test_duplicate_or_gap_in_log_rows_is_error(self):
        direct, full = self.run_log([5, 6, 6, 7])
        self.assertTrue(any("log row 6 follows 6" in e for e in direct), direct)
        self.assertTrue(any("log row 6 follows 6" in e for e in full), full)

        gap, _ = self.run_log([7, 9])
        self.assertTrue(any("log row 9 follows 7" in e for e in gap), gap)

    def test_status_size_limit(self):
        with SyntheticData() as d:
            d.file("data/STATUS.md", "# Status\n\nShort status.\n")
            mod = load_tool("text_checks")
            mod.ROOT = d.root
            self.assertEqual(mod.check_status_size(), [])

        with SyntheticData() as d:
            d.file("data/STATUS.md", "# Status\n" + "completed history item " * 450)
            mod = load_tool("text_checks")
            mod.ROOT = d.root
            errs = mod.check_status_size()
            self.assertTrue(any("data/STATUS.md is" in e for e in errs), errs)
            self.assertTrue(any("data/STATUS.md is" in e for e in mod.check()[0]))


class TestTextChecksDocLinks(unittest.TestCase):
    def run_docs(self, files):
        with SyntheticData() as d:
            for rel, txt in files.items():
                d.file(rel, txt)
            mod = load_tool("text_checks")
            mod.ROOT = d.root
            return mod.check_doc_links(), mod.check()

    def test_valid_links_and_fenced_code_pass(self):
        (errs, warns), _ = self.run_docs({
            "CLAUDE.md": (
                "See [STATUS](data/STATUS.md#rules), [web](https://example.org), [top](#top), "
                "`work/README.md`.\n"
                "```markdown\n[fake](missing.md) work/tmp.md\n```\n"
            ),
            "data/STATUS.md": "# Status\n",
        })
        self.assertEqual((errs, warns), ([], []))

    def test_broken_relative_link_is_error(self):
        (errs, _), (all_errs, _) = self.run_docs({
            "data/archive_requests.md": "See [missing](does_not_exist.md).\n",
        })
        self.assertTrue(any("broken relative link \"does_not_exist.md\"" in e for e in errs), errs)
        self.assertTrue(any("does_not_exist.md" in e for e in all_errs), all_errs)

    def test_work_link_is_error_and_bare_work_md_in_claude_is_warning(self):
        (errs, warns), _ = self.run_docs({
            "CLAUDE.md": "See [draft](work/notes/draft.md) and `work/notes/other.md`.\n",
        })
        self.assertTrue(any("link to working file" in e for e in errs), errs)
        self.assertTrue(any("work/notes/other.md" in w for w in warns), warns)


if __name__ == "__main__":
    unittest.main()

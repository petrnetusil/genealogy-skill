#!/usr/bin/env python3
"""Find ALL mentions of people, places, or claims across reader-facing texts (website and narratives).

Usage (from the project root):
  python3 -I tools/find_mentions.py "Novak" "Holice" [--all]

- Case- and diacritic-insensitive ("stracov" matches "Stračov").
- Walks all of `data/` including subfolders (`villages/`, `cases/`, etc.) and `web/src` (excluding generated files).
- Splits output into READER-FACING TEXTS (website & narratives — review and update after edits) and
  SOURCES AND LOGS (immutable records/transcripts/research log — check only, do not alter primary transcriptions).
  `--all` prints matching lines from sources as well; otherwise only per-file match counts are shown.
- Prints the total number of scanned files so completeness is verifiable.
"""
import os
import re
import sys
import unicodedata

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTS = (".md", ".json", ".py", ".astro", ".mjs", ".js")
# Primary records, transcripts, and logs — record of what sources state; reader-facing prose lives elsewhere.
SOURCES = {
    "data/records.json",
    "data/transcripts.json",
    "data/volumes.json",
    "data/highlights.json",
    "data/research_log.md",
    "data/STATUS.md",
    "data/family_info.md",
}
SKIP_DIRS = {"node_modules", "generated", "dist", ".astro", "__pycache__"}
SKIP_FILES = {"web/src/news.json", "web/src/data/site.json"}


def strip_diacritics(s):
    """Lowercase string with combining diacritic marks removed."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def iter_files():
    """Yield project-relative POSIX paths under `data/` and `web/src/`."""
    for base in ("data", "web/src"):
        base_abs = os.path.join(ROOT, base)
        if not os.path.isdir(base_abs):
            continue
        for cur, dirs, names in os.walk(base_abs):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(names):
                if name.endswith(EXTS):
                    rel = os.path.relpath(os.path.join(cur, name), ROOT).replace(os.sep, "/")
                    if rel not in SKIP_FILES:
                        yield rel


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    show_all = "--all" in argv
    terms = [a for a in argv if not a.startswith("--")]
    if not terms:
        print(__doc__.strip())
        return 0
    needles = [strip_diacritics(t) for t in terms]
    searched, texts, sources = 0, [], {}
    for rel in iter_files():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        searched += 1
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for lineno, line in enumerate(f, 1):
                norm_line = strip_diacritics(line)
                hits = [orig for orig, needle in zip(terms, needles) if needle in norm_line]
                if not hits:
                    continue
                pos = norm_line.find(strip_diacritics(hits[0]))
                snippet = line.strip()
                if len(snippet) > 220:
                    start = max(0, pos - 90)
                    snippet = ("…" if start else "") + line[start:start + 220].strip() + "…"
                person = ""
                if rel == "data/people.py":
                    m = (
                        re.match(r"\s*(\d+):\s*(?:dict\(|{).*?(?:\bn|['\"]n['\"])\s*[:=]\s*['\"]([^'\"]*)['\"]", line)
                        or re.search(r'k=(\d+),\s*n="([^"]*)"', line)
                    )
                    if m:
                        person = f" [{m.group(1)} {m.group(2)}]"
                entry = (rel, lineno, person, ", ".join(hits), snippet)
                (sources.setdefault(rel, []) if rel in SOURCES else texts).append(entry)

    print(f"READER-FACING TEXTS (website & narratives) — review and update if needed: {len(texts)} lines")
    last = None
    for rel, lineno, person, hits, snippet in texts:
        if rel != last:
            print(f"\n== {rel}")
            last = rel
        print(f"  {lineno}{person} ({hits}): {snippet}")
    print(
        "\nSOURCES AND LOGS (immutable records — do not edit, check only): "
        + (", ".join(f"{r} {len(v)}×" for r, v in sources.items()) or "none")
    )
    if show_all:
        for rel, rows in sources.items():
            print(f"\n== {rel}")
            for _, lineno, person, hits, snippet in rows:
                print(f"  {lineno}{person} ({hits}): {snippet}")
    print(f"\nSearched {searched} files (data/ incl. subfolders, web/src); terms: {', '.join(terms)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

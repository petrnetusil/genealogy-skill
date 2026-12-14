#!/usr/bin/env python3
"""Checks for reader-facing Markdown texts and project documentation. Called by tools/check.py.

Origin: footnote & documentation checks adapted from vzoha/dejiny-domu-skill (MIT).

Checked texts: data/story*.md, data/curiosities.md, data/customs.md.
Source format: [^n] footnotes (with `[^n]: ...` definitions) or legacy `Sources:` lines.

ERRORS:
  - `[^n]` reference without a `[^n]: ...` definition;
  - duplicate `[^n]:` footnote definitions in the same file;
  - data/research_log.md row numbers that do not advance by +1;
  - data/STATUS.md larger than 8 KB;
  - broken relative Markdown link or link into `work/` in active Markdown files.

WARNINGS:
  - `[^n]:` footnote definition that nothing references;
  - paragraph >= 200 chars without a `[^n]` footnote, `/source/` link, or `Sources:` line in its section;
  - bare mention of a concrete `work/<...>.md` path in CLAUDE.md / GEMINI.md.

Standalone: python3 -I tools/text_checks.py
No network, writes nothing to data/.
"""
import glob
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REF = re.compile(r"\[\^([^\]\s]+)\](?!:)")
DEF = re.compile(r"^\[\^([^\]\s]+)\]:", re.M)
MD_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
WORK_MD = re.compile(r"(?<![\w/.-])work/[\w./-]+\.md\b")

# data/STATUS.md is read at the start of every session – keep it concise (limit 8 KB).
STATUS_LIMIT = 8 * 1024


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _reader_files():
    d = os.path.join(ROOT, "data")
    return sorted(glob.glob(os.path.join(d, "story*.md"))) + [
        os.path.join(d, "curiosities.md"),
        os.path.join(d, "customs.md"),
    ]


def check_log_numbers():
    """Every numbered row in data/research_log.md must follow the previous row by +1."""
    log = os.path.join(ROOT, "data", "research_log.md")
    if not os.path.exists(log):
        return []
    nums = [int(m.group(1)) for row in _read(log).splitlines() if (m := re.match(r"^\|\s*(\d+)\s*\|", row))]
    out = []
    for prev, n in zip(nums, nums[1:]):
        if n == prev + 1:
            continue
        out.append(
            f"data/research_log.md: log row {n} follows {prev} – each new row must be previous + 1 "
            "(parallel edit? renumber the new row before citing it)"
        )
    return out


def check_status_size():
    """data/STATUS.md must stay <= 8 KB so it stays compact at conversation start."""
    path = os.path.join(ROOT, "data", "STATUS.md")
    if not os.path.exists(path):
        return []
    size = os.path.getsize(path)
    if size <= STATUS_LIMIT:
        return []
    return [
        f"data/STATUS.md is {size / 1024:.1f} KB (limit {STATUS_LIMIT // 1024} KB) – "
        "remove finished items and move detailed history to data/research_log.md"
    ]


def _active_docs():
    d = os.path.join(ROOT, "data")
    fixed = [
        os.path.join(ROOT, "CLAUDE.md"),
        os.path.join(ROOT, "GEMINI.md"),
        os.path.join(d, "STATUS.md"),
        os.path.join(d, "archive_requests.md"),
        os.path.join(d, "curiosities.md"),
        os.path.join(d, "customs.md"),
    ]
    paths = fixed + sorted(glob.glob(os.path.join(d, "story*.md")))
    return [p for p in paths if os.path.exists(p)]


def check_doc_links():
    """Check broken relative Markdown links and links into work/ in active project Markdown files."""
    errors, warnings = [], []
    for path in _active_docs():
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        text = _read(path)
        no_fences = re.sub(r"```.*?```", "", text, flags=re.S)
        no_code = re.sub(r"`[^`\n]+`", "", no_fences)
        for m in MD_LINK.finditer(no_code):
            href = m.group(1)
            if href.startswith(("http://", "https://", "mailto:", "#", "/")):
                continue
            target = href.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            abs_target = os.path.normpath(os.path.join(os.path.dirname(path), target))
            rel_target = os.path.relpath(abs_target, ROOT).replace(os.sep, "/")
            if rel_target.startswith("work/") and rel_target != "work/README.md":
                errors.append(
                    f"{rel}: link to working file \"{href}\" – tracked Markdown files must not link into work/"
                )
            elif not os.path.exists(abs_target):
                errors.append(
                    f"{rel}: broken relative link \"{href}\" (target \"{rel_target}\" does not exist)"
                )
        if rel in ("CLAUDE.md", "GEMINI.md"):
            for m in WORK_MD.finditer(no_fences):
                if m.group(0) != "work/README.md":
                    warnings.append(
                        f"{rel}: mentions working file \"{m.group(0)}\" in work/ – move permanent notes into data/"
                    )
    return errors, warnings


def check():
    """Run all text and documentation checks; returns (errors, warnings)."""
    errors, warnings = [], []
    for path in _reader_files():
        if not os.path.exists(path):
            continue
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        text = re.sub(r"<!--.*?-->", "", _read(path), flags=re.S)
        text = re.sub(r"^---\r?\n.*?\r?\n---\r?\n", "", text, count=1, flags=re.S)   # YAML frontmatter
        defs = DEF.findall(text)
        refs = set(REF.findall(text))
        for d in sorted({d for d in defs if defs.count(d) > 1}):
            errors.append(f"{name}: footnote [^{d}] is defined more than once")
        for r in sorted(refs - set(defs)):
            errors.append(f"{name}: footnote [^{r}] has no definition \"[^{r}]: ...\" (missing source)")
        for d in sorted(set(defs) - refs):
            warnings.append(f"{name}: footnote [^{d}] is defined but never referenced")
        legacy = 0
        for section in re.split(r"\n(?=#{1,3} )", text):
            heading = section.split("\n", 1)[0].strip("# ").strip()
            sources_hits = re.findall(r"^\s*(\*\*)?Sources:", section, re.M)
            has_sources = bool(sources_hits)
            legacy += len(sources_hits)
            for para in re.split(r"\n\s*\n", section):
                p = para.strip()
                if not p or p.startswith(("#", "[^", "|", "!", ">", "Sources:", "**Sources:")) or len(p) < 200:
                    continue
                if REF.search(p) or "/source/" in p or has_sources:
                    continue
                warnings.append(
                    f"{name} – \"{heading[:50]}\": uncited paragraph (\"{p[:60]}…\") – add a footnote [^n]"
                )
        if legacy:
            warnings.append(f"{name}: {legacy}× legacy 'Sources:' line – convert to [^n] footnotes")
    errors += check_log_numbers()
    errors += check_status_size()
    link_err, link_warn = check_doc_links()
    errors += link_err
    warnings += link_warn
    return errors, warnings


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    errs, warns = check()
    for x in errs:
        print("ERROR:", x)
    for x in warns:
        print("warning:", x)
    print(f"{len(errs)} errors, {len(warns)} warnings")
    sys.exit(1 if errs else 0)

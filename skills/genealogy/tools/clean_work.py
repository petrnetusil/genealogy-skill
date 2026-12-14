#!/usr/bin/env python3
"""Safe cleanup of work/ and .playwright-mcp/ (typically after deploying the website).

Removes old extracted register scans, temporary verification frames, extracted working texts, and
helper image outputs. NEVER deletes:
- caches and tokens (.cache_*, .cuzk_token, .worker_secrets.json), README.md, or tool outputs in work/ root
- work/audit/ or any path referenced in data/STATUS.md or plans/*.md
- text notes, findings, and metadata (*.md, *.txt, *.json, *.csv) in work/helpers/ and work/scans/
- recent active scan folders newer than --days (default 2)
- download script templates in work/scripts/ (fs_film*)

Usage:
  python3 -I tools/clean_work.py --dry-run
  python3 -I tools/clean_work.py [--days 2]
  python3 -I tools/clean_work.py --helpers-archive [--days 7] [--dry-run | --delete]
"""
import argparse
import fnmatch
import glob
import os
import re
import sys
import time

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

_DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = _DEFAULT_ROOT
_DEFAULT_WORK = os.path.join(_DEFAULT_ROOT, "work")
_DEFAULT_PW = os.path.join(_DEFAULT_ROOT, ".playwright-mcp")
WORK = _DEFAULT_WORK
PW_MCP = _DEFAULT_PW

KEEP_ROOT_FILES = {
    "README.md",
    ".cuzk_token",
    ".worker_secrets.json",
    "index.sqlite",
    "search_queue.md",
    "search_queue_archive.md",
    "godparents.md",
    "evidence_check.md",
    "searched_books.md",
    "weak_links.md",
}
TEMP_ROOT_FILES = {"x.json", "preview.jpg", ".DS_Store", "tmp_script.py", "script.sh", "x.py", "x.sh"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".pdf"}
HELPERS_ARCHIVE_EXTS = {".jpg", ".jpeg", ".png"}
TEXT_META_EXTS = {".md", ".txt", ".json", ".csv"}
KEEP_SCRIPT_GLOBS = ("fs_film*",)


def _dirs():
    work = WORK if WORK != _DEFAULT_WORK else os.path.join(ROOT, "work")
    pw = PW_MCP if PW_MCP != _DEFAULT_PW else os.path.join(ROOT, ".playwright-mcp")
    return work, pw


def load_referenced_globs():
    """Collect all `work/...` paths referenced in `data/STATUS.md` and `plans/*.md`."""
    patterns = []
    sources = [os.path.join(ROOT, "data", "STATUS.md")] + glob.glob(os.path.join(ROOT, "plans", "*.md"))
    for src in sources:
        if not os.path.exists(src):
            continue
        with open(src, encoding="utf-8", errors="ignore") as f:
            txt = f.read()
        for hit in re.findall(r"work/[\w./*-]+", txt):
            hit = hit.rstrip(".,;:)`'\"")
            if hit.endswith("/"):
                hit += "*"
            patterns.append(hit)
    return sorted(set(patterns))


def is_protected_rel(rel_path, ref_patterns):
    """Return True if a ROOT-relative path matches a protected reference pattern."""
    norm = rel_path.replace(os.sep, "/")
    for pat in ref_patterns:
        if fnmatch.fnmatch(norm, pat):
            return True
        if "*" not in pat and "?" not in pat and norm.startswith(pat.rstrip("/") + "/"):
            return True
    return False


def is_recent_dir(dirpath, cutoff_ts):
    newest = 0.0
    for r, _, fs in os.walk(dirpath):
        for f in fs:
            fp = os.path.join(r, f)
            try:
                newest = max(newest, os.path.getmtime(fp))
            except OSError:
                pass
    return newest >= cutoff_ts


def fmt_size(b):
    if b >= 1024 ** 3:
        return f"{b / (1024 ** 3):.2f} GB"
    if b >= 1024 ** 2:
        return f"{b / (1024 ** 2):.1f} MB"
    return f"{b / 1024:.1f} KB"


def collect_deletions(days):
    work_dir, pw_dir = _dirs()
    ref_patterns = load_referenced_globs()
    cutoff_ts = time.time() - days * 86400
    to_delete = []  # (abs_path, size, category)

    def mark(fp, cat):
        if os.path.islink(fp) or not os.path.isfile(fp):
            return
        rel = os.path.relpath(fp, ROOT)
        if is_protected_rel(rel, ref_patterns):
            return
        to_delete.append((fp, os.path.getsize(fp), cat))

    if os.path.isdir(work_dir):
        # 1. Known temporary files and verification frame previews in work/ root
        for name in sorted(os.listdir(work_dir)):
            fp = os.path.join(work_dir, name)
            if not os.path.isfile(fp) or name in KEEP_ROOT_FILES or name.startswith(".cache_"):
                continue
            if name in TEMP_ROOT_FILES:
                mark(fp, "work_root")
            elif fnmatch.fnmatch(name, "frame_*.jpg"):
                mark(fp, "frame_previews")

        # 2. Legacy/optional verification preview folders inside work/
        for folder in ("check", "verify"):
            vdir = os.path.join(work_dir, folder)
            if os.path.isdir(vdir):
                for r, _, fs in os.walk(vdir):
                    for f in fs:
                        mark(os.path.join(r, f), "frame_previews")

        # 3. Helpers — remove extracted images/PDFs older than --days (keep .md/.txt/.json/.csv and protected paths)
        for hname in ("helpers", "helper"):
            hdir = os.path.join(work_dir, hname)
            if os.path.isdir(hdir):
                for r, _, fs in os.walk(hdir):
                    for f in fs:
                        fp = os.path.join(r, f)
                        ext = os.path.splitext(f)[1].lower()
                        if ext in IMAGE_EXTS or f == ".DS_Store":
                            try:
                                if os.path.getmtime(fp) < cutoff_ts:
                                    mark(fp, "helpers_images")
                            except OSError:
                                pass

        # 4. Scans — remove images/PDFs from older subfolders outside protected paths and recent folders
        scans = os.path.join(work_dir, "scans")
        if os.path.isdir(scans):
            for entry in sorted(os.listdir(scans)):
                ep = os.path.join(scans, entry)
                if os.path.isdir(ep):
                    if is_recent_dir(ep, cutoff_ts) and entry not in {"urb", "mza", "fs"}:
                        continue
                    for r, _, fs in os.walk(ep):
                        for f in fs:
                            fp = os.path.join(r, f)
                            ext = os.path.splitext(f)[1].lower()
                            if ext in TEXT_META_EXTS:
                                continue
                            if ext in IMAGE_EXTS or f == ".DS_Store":
                                mark(fp, "scans_old")
                elif os.path.isfile(ep):
                    ext = os.path.splitext(entry)[1].lower()
                    if ext in IMAGE_EXTS or entry == ".DS_Store":
                        try:
                            if os.path.getmtime(ep) < cutoff_ts:
                                mark(ep, "scans_old")
                        except OSError:
                            pass

        # 5. Temporary staging folders (unreadable/, previews/, texts/)
        for folder in ("unreadable", "previews", "texts"):
            fd = os.path.join(work_dir, folder)
            if os.path.isdir(fd):
                for r, _, fs in os.walk(fd):
                    for f in fs:
                        mark(os.path.join(r, f), folder)

        # 6. One-off scripts in work/scripts/ (preserve JS download templates and recent scripts)
        skr = os.path.join(work_dir, "scripts")
        if os.path.isdir(skr):
            for f in sorted(os.listdir(skr)):
                fp = os.path.join(skr, f)
                if not os.path.isfile(fp):
                    continue
                if any(fnmatch.fnmatch(f, pat) for pat in KEEP_SCRIPT_GLOBS):
                    continue
                try:
                    if not f.endswith(".js") and os.path.getmtime(fp) < cutoff_ts:
                        mark(fp, "scripts_old")
                except OSError:
                    pass

    # 7. Temporary files in .playwright-mcp/
    if os.path.isdir(pw_dir):
        for r, _, fs in os.walk(pw_dir):
            for f in fs:
                mark(os.path.join(r, f), "playwright_mcp")

    return to_delete, ref_patterns


def collect_helpers_archive(days):
    """Safely collect only old .jpg/.png images under work/helpers/ (never .md or text files)."""
    work_dir, _ = _dirs()
    ref_patterns = load_referenced_globs()
    cutoff_ts = time.time() - days * 86400
    to_delete = []
    pom = os.path.join(work_dir, "helpers")
    if os.path.isdir(pom):
        for r, _, fs in os.walk(pom):
            for f in sorted(fs):
                fp = os.path.join(r, f)
                if os.path.islink(fp) or not os.path.isfile(fp):
                    continue
                ext = os.path.splitext(f)[1].lower()
                if ext in TEXT_META_EXTS or ext not in HELPERS_ARCHIVE_EXTS:
                    continue
                rel = os.path.relpath(fp, ROOT)
                if is_protected_rel(rel, ref_patterns):
                    continue
                try:
                    if os.path.getmtime(fp) < cutoff_ts:
                        to_delete.append((fp, os.path.getsize(fp), "helpers_archive"))
                except OSError:
                    pass
    return to_delete, ref_patterns


def remove_empty_subdirs(root_dir, keep_root=True):
    removed = 0
    if not os.path.isdir(root_dir):
        return 0
    for r, dirs, fs in os.walk(root_dir, topdown=False):
        if keep_root and os.path.abspath(r) == os.path.abspath(root_dir):
            continue
        try:
            if not os.listdir(r):
                os.rmdir(r)
                removed += 1
        except OSError:
            pass
    return removed


def dir_size(d):
    if not os.path.isdir(d):
        return 0
    tot = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            fp = os.path.join(r, f)
            if not os.path.islink(fp) and os.path.isfile(fp):
                tot += os.path.getsize(fp)
    return tot


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="List files that would be deleted without deleting anything")
    ap.add_argument("--helpers-archive", action="store_true",
                    help="Safely remove old .jpg/.png scans in work/helpers/ older than --days (default 7; dry-run without --delete)")
    ap.add_argument("--delete", action="store_true", help="With --helpers-archive, actually delete files (otherwise preview only)")
    ap.add_argument("--days", type=float, default=None, help="Age threshold in days (default 2, or 7 for --helpers-archive)")
    args = ap.parse_args(argv)

    work_dir, pw_dir = _dirs()
    days = args.days if args.days is not None else (7.0 if args.helpers_archive else 2.0)
    before_work = dir_size(work_dir)
    before_pw = dir_size(pw_dir)
    if args.helpers_archive:
        dry_run = args.dry_run or not args.delete
        to_delete, refs = collect_helpers_archive(days)
    else:
        dry_run = args.dry_run
        to_delete, refs = collect_deletions(days)

    by_cat = {}
    for _, sz, cat in to_delete:
        cnt, tot = by_cat.get(cat, (0, 0))
        by_cat[cat] = (cnt + 1, tot + sz)

    total_del_sz = sum(sz for _, sz, _ in to_delete)
    print(f"Protected references from STATUS.md and plans ({len(refs)}): {', '.join(refs)}")
    print(f"Before cleanup: work/ = {fmt_size(before_work)}, .playwright-mcp/ = {fmt_size(before_pw)}")
    print(f"To delete ({'PREVIEW --dry-run' if dry_run else 'DELETING'}): {len(to_delete)} files ({fmt_size(total_del_sz)})")
    for cat in sorted(by_cat):
        cnt, tot = by_cat[cat]
        print(f"  - {cat:20s}: {cnt:5d} files ({fmt_size(tot)})")

    if dry_run:
        return 0

    for fp, _, _ in to_delete:
        if os.path.exists(fp):
            os.unlink(fp)

    empty_rm = 0
    if args.helpers_archive:
        empty_rm += remove_empty_subdirs(os.path.join(work_dir, "helpers"), keep_root=True)
    else:
        for sub in ("helpers", "helper", "scans", "texts", "unreadable", "previews", "check", "verify"):
            empty_rm += remove_empty_subdirs(os.path.join(work_dir, sub), keep_root=True)
        empty_rm += remove_empty_subdirs(pw_dir, keep_root=True)

    after_work = dir_size(work_dir)
    after_pw = dir_size(pw_dir)
    print(f"Deleted {len(to_delete)} files and {empty_rm} empty subdirectories.")
    print(f"After cleanup: work/ = {fmt_size(after_work)}, .playwright-mcp/ = {fmt_size(after_pw)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

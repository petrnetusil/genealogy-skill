#!/usr/bin/env python3
"""Line-by-line reader for data/research_log.md so agents do not have to load huge markdown tables.

Usage (from the project root):
  python3 -I tools/log.py                      last 5 rows (session start)
  python3 -I tools/log.py -n 12                last 12 rows
  python3 -I tools/log.py --row 645            specific row(s) by number (--row 640 645)
  python3 -I tools/log.py --search Novak Brno  rows containing all words (case-insensitive)
  python3 -I tools/log.py --next-steps         rows mentioning follow-up steps ("Next:", "Remaining:", "Unsearched:")
  python3 -I tools/log.py --next-steps --since 50   only rows from #50 onwards

Each row is printed by column (date, source, range, searched, result, citation); --short truncates cells over 300 chars.
Older rows with 4-6 columns show date and source with remaining cells labeled "·".
"""
import argparse
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

_DEFAULT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ROOT = _DEFAULT_ROOT
COLUMNS = ["#", "date", "source", "range", "searched", "result", "citation"]
_NEXT_RE = re.compile(
    r"(?<!\w)(?:Next(?:\s+step)?(?::|\s+online|\s+in\s+person|\s+round)|Remaining:|Unsearched:|To\s+do:)",
    re.I,
)


def rows(path=None):
    """Return list of `(row_number, [cells])` from `data/research_log.md`."""
    target = path or os.path.join(ROOT, "data", "research_log.md")
    if not os.path.exists(target):
        return []
    out = []
    with open(target, encoding="utf-8-sig") as f:
        for line in f:
            m = re.match(r"^\|\s*(\d+)\s*\|", line)
            if m:
                cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
                out.append((int(m.group(1)), cells))
    return out


def print_row(num, cells, short=False):
    """Print one research log row column-by-column."""
    print(f"── row {num} " + "─" * 40)
    if len(cells) == len(COLUMNS):
        names = COLUMNS[1:]
    else:
        names = (["date", "source"] + ["·"] * max(0, len(cells) - 3))[:max(0, len(cells) - 1)]
    for name, val in zip(names, cells[1:]):
        if short and len(val) > 300:
            val = val[:300] + " …"
        print(f"  {name}: {val}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Line-by-line reader for data/research_log.md")
    ap.add_argument("-n", type=int, default=5, help="number of latest rows to show (default 5)")
    ap.add_argument("--row", type=int, nargs="+", help="row number(s) to display")
    ap.add_argument("--search", nargs="+", help="words that must all appear in the row (case-insensitive)")
    ap.add_argument("--next-steps", action="store_true", help="rows with follow-up steps (Next:, Remaining:, Unsearched:)")
    ap.add_argument("--since", type=int, default=1, help="minimum row number for --next-steps (default 1)")
    ap.add_argument("--short", action="store_true", help="truncate long cell values to 300 characters")
    a = ap.parse_args(argv)

    all_rows = rows()
    if a.row:
        wanted = set(a.row)
        selected = [x for x in all_rows if x[0] in wanted]
    elif a.search:
        words = [w.lower() for w in a.search]
        selected = [x for x in all_rows if all(w in " ".join(x[1]).lower() for w in words)]
    elif a.next_steps:
        selected = [x for x in all_rows if x[0] >= a.since and _NEXT_RE.search(" ".join(x[1]))]
    else:
        selected = all_rows[-a.n:] if a.n > 0 else []

    for num, cells in selected:
        print_row(num, cells, short=a.short)
    if not selected:
        print("nothing found")
    print(f"({len(selected)} of {len(all_rows)} log rows)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

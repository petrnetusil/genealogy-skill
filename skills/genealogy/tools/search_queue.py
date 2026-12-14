#!/usr/bin/env python3
"""Search queue: ancestors missing at least one parent, sorted by the cheapest next step.

Adapted from srameko/rodokmen-skill@5f25edb (srameko, MIT), modified for the project
(paths from the project root, SAME — a person recorded under two numbers is searched only once, "unk" persons are
skipped, line filter via kekule.py for 8 or 16 lines, and help).

Usage:
  python3 -I tools/search_queue.py                  -> listing + work/search_queue.md
  python3 -I tools/search_queue.py --line 8         -> only one line (number from data/people.py LINES)
  python3 -I tools/search_queue.py --all            -> include closed lines
  python3 -I tools/search_queue.py --rich-from 1784 -> year from which registers are richer (default 1784)

Points (higher = earlier):
  +3  the parent's name is already in the data ("son of Jan Novák" in the person's own facts)
  +2  born in or after the --rich-from year (default 1784) / +1 born 1750 or later
  +2  house number known (no. 47 / čp. 47),  +1 birth place known
  +1  status doc (the person is documented by a register record)
  -5  line closed by the user — omitted without --all
Closed lines: key "queue_closed" (or "queue_closed_lines"): [line numbers] in `data/website.json`.
If only one parent is missing (e.g. the mother), the person is queued as well. Writes nothing into data/.
"""
import argparse
import os
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

_TOOLS = os.path.dirname(os.path.abspath(__file__))
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import data_io as dio  # noqa: E402
import kekule as ke  # noqa: E402

_DEFAULT_ROOT = os.path.dirname(_TOOLS)
ROOT = _DEFAULT_ROOT

UPPER = "A-ZÀ-ÖØ-ÞĀ-ŽČĎĚŇŘŠŤŮŽ"
DATE = (
    r"(?:(?:c\.|ca\.|about|before|after|~)\s*)?"
    r"(?:\d{1,2}\s+[A-Z][a-z]{2}\.?\s+|[A-Z][a-z]{2}\.?\s+|\d{1,2}\.\s*\d{1,2}\.\s*|\d{1,2}[./]\d{1,2}[./])?"
)
PARENT_RE = re.compile(
    rf"\b(son|daughter|child)\s+of\s+(?:the\s+)?(?:late\s+|†\s*)?(?:[a-z]+\s+)?"
    rf"([{UPPER}]\w+\s+[{UPPER}]\w+)",
    re.I,
)
PLACE_RE = re.compile(rf"^\*\s*{DATE}\d{{4}}\s+[{UPPER}]")
HOUSE_RE = re.compile(r"\b(?:no\.|nr\.?|čp\.)\s*\d+", re.I)


def birth_year(o):
    """Extract birth year from `y` and the person's own birth facts (ignoring death year after †)."""
    facts = o.get("f", [])
    own = [x for x in facts if re.match(r"\s*(?:probably|perhaps|maybe|circa|c\.|ca\.|~)?\s*\*", x, re.I)]
    own += re.findall(r"\(\*[^)]*\)", " ".join(facts))
    y_clean = re.sub(r"†.*", "", o.get("y", ""))
    t = y_clean + " " + " ".join(own)
    m = re.search(rf"\*\s*{DATE}(1[5-9]\d\d)", t) or re.search(r"(?:c\.\s*|ca\.?\s*|about\s*|~\s*)?(1[5-9]\d\d)", y_clean)
    return int(m.group(1)) if m else None


def build_queue(P, LINES, SAME, closed, show_all=False, only_line=None, rich_from=1784):
    """Build sorted list of `(pts, k, name, birth_year, line_name, reason)` rows."""
    rg = ke.line_gen(LINES)

    def known(k):
        return k in P or k in SAME

    rows = []
    for k, o in P.items():
        if k < 2 or k in SAME or o.get("st") == "unk" or (known(2 * k) and known(2 * k + 1)):
            continue
        ln = ke.line_of(k, rg)
        if only_line and ln != only_line:
            continue
        facts = o.get("f", [])
        t = " ".join(facts) + " " + o.get("note", "")
        pts, why = 0, []
        if not known(2 * k) and not known(2 * k + 1):
            why.append("both parents missing")
        else:
            why.append(("father" if not known(2 * k) else "mother") + " missing")
        # Parent only from non-marriage own facts (in marriage facts, "daughter of ..." belongs to the spouse)
        own_text = " ".join(x for x in facts if not x.lstrip().startswith("×"))
        expected_role = "son" if k % 2 == 0 else "daughter"
        m = next(
            (m for m in PARENT_RE.finditer(own_text) if m.group(1).lower() in (expected_role, "child")),
            None,
        )
        if m:
            pts += 3
            why.append("parent in data: " + m.group(0))
        y = birth_year(o)
        if y and y >= rich_from:
            pts += 2
            why.append(f"from {rich_from}")
        elif y and y >= 1750:
            pts += 1
        if HOUSE_RE.search(t):
            pts += 2
            why.append("house")
        if any(PLACE_RE.match(x) for x in facts):
            pts += 1
        if o.get("st") == "doc":
            pts += 1
        if ln in closed:
            pts -= 5
            if not show_all:
                continue
        rows.append((pts, k, o["n"], y or "", LINES.get(ln, ("?",))[0] if ln else "", "; ".join(why)))
    rows.sort(key=lambda x: (-x[0], -(x[3] or 0), x[1]))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="Search queue of ancestors missing at least one parent")
    ap.add_argument("--line", type=int, default=None, help="filter to a single line number from LINES")
    ap.add_argument("--all", action="store_true", help="include closed lines")
    ap.add_argument("--rich-from", type=int, default=1784, help="year from which registers are richer (default 1784)")
    args = ap.parse_args(argv)

    data_dir = os.path.join(ROOT, "data")
    ns = dio.load_people(data_dir=data_dir)
    P, LINES, SAME = ns["P"], ns.get("LINES", {}), ns.get("SAME", {})
    webcfg = dio.jload("website.json", {}, data_dir=data_dir) or {}
    raw_closed = webcfg.get("queue_closed", webcfg.get("queue_closed_lines", []))
    try:
        if not isinstance(raw_closed, list):
            raise TypeError
        closed = {int(x) for x in raw_closed}
    except (ValueError, TypeError):
        sys.exit('data/website.json: "queue_closed" must be a list of line numbers, e.g. [12, 13].')

    rows = build_queue(P, LINES, SAME, closed, show_all=args.all, only_line=args.line, rich_from=args.rich_from)
    out = [
        "# Search queue (tools/search_queue.py)" + (f" – line {args.line}" if args.line else ""),
        "",
        "| points | no. | person | * | line | why |",
        "|---|---|---|---|---|---|",
    ]
    out += [f"| {b} | {k} | {n} | {y} | {r} | {d} |" for b, k, n, y, r, d in rows]
    out_path = os.path.join(ROOT, "work", "search_queue.md")
    dio.atomic_write_text(out_path, "\n".join(out) + "\n")
    print(f"{len(rows)} people at the edge (closed lines {'included' if args.all else 'skipped'}); written to work/search_queue.md")
    for b, k, n, y, r, d in rows[:25]:
        print(f"  {b:>2} pts | {k:>6} | {n} (* {y}) | {r} | {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Folio or page in a register -> estimated scan number (adapted from sarsonj/rodokmen-skill 0.11.1, MIT).

Usage:
  python3 -I tools/folio.py <scan>=<folio> [<scan>=<folio> ...] <target folio> [<target> ...] [--page]
  example: python3 -I tools/folio.py 14=5r 31=13v 52=24r 20r

Folio "12r" = recto (front), "12v" = verso (back); plain "12" = 12r. With --page, values are plain page numbers (no r/v).
Linearly interpolates the scan number from 2-3 known pairs (opened scans). Useful when the offset between scan and
folio shifts across sections or inserted leaves (provide pairs on both sides).
The result is an ESTIMATE: always read the folio on the scan. Makes no network calls and writes nothing.
"""
import re
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def order(text, page=False):
    """Convert folio/page label to a sequential page index (12r -> 24, 12v -> 25; --page: 37 -> 37)."""
    t = text.strip().lower()
    if page:
        if not t.isdigit():
            raise ValueError(f"'{text}': with --page provide a plain page number (without r/v)")
        return int(t)
    m = re.fullmatch(r"(\d+)\s*([rv]?)", t)
    if not m:
        raise ValueError(f"'{text}' is not a valid folio (e.g. 12r, 12v, 12)")
    return 2 * int(m.group(1)) + (1 if m.group(2) == "v" else 0)


def estimate(pairs, target):
    """Interpolate scan number for `target` page index from `pairs = [(scan, page_index)]`.

    Returns `(scan_float, warning_or_None)`.
    """
    pts = sorted(pairs, key=lambda d: d[1])
    if len(pts) == 1:
        s, p = pts[0]
        return s + (target - p) / 2, "only one pair — assuming 2 pages per scan; add a second pair to be sure"
    warn = None
    if target < pts[0][1]:
        a, b = pts[0], pts[1]
        warn = "outside known range (before first pair) — estimate is uncertain"
    elif target > pts[-1][1]:
        a, b = pts[-2], pts[-1]
        warn = "outside known range (after last pair) — estimate is uncertain"
    else:
        a, b = next((pts[i], pts[i + 1]) for i in range(len(pts) - 1) if pts[i][1] <= target <= pts[i + 1][1])
    return a[0] + (target - a[1]) * (b[0] - a[0]) / (b[1] - a[1]), warn


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    page = "--page" in argv
    argv = [a for a in argv if a != "--page"]
    pairs, targets = [], []
    for a in argv:
        if "=" in a:
            s, f = a.split("=", 1)
            if not s.strip().isdigit():
                raise ValueError(f"'{a}': left side must be an integer scan number")
            pairs.append((int(s), order(f, page), f))
        else:
            targets.append(a)
    if not pairs or not targets:
        sys.exit(__doc__.strip())
    pages = [p for _, p, _ in pairs]
    if len(set(pages)) != len(pages):
        raise ValueError("duplicate folio on two scans — check the input pairs")
    pts = sorted(pairs, key=lambda d: d[1])
    if any(pts[i][0] > pts[i + 1][0] for i in range(len(pts) - 1)):
        print("WARNING: scans run opposite to folio order — possibly another book section; use pairs from one section only")
    for t in targets:
        s, warn = estimate([(sc, pg) for sc, pg, _ in pairs], order(t, page))
        print(f"{t}: scan ≈ {round(s)}  (exact {s:.1f})" + (f"  — {warn}" if warn else ""))
    print("This is an estimate: open the scan and read the folio on it; if off, add that pair and run again.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as e:
        sys.exit(f"Error: {e}")

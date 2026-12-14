#!/usr/bin/env python3
"""Offline books: where to borrow them (Knihovny.cz Czech Union Catalog) and whether the German National Library
(DNB) has a scanned table of contents PDF (chapter list).

Usage:
  libraries.py "<book title>" ["<author>"]
Knihovny.cz (Czech Union Catalog API): year | title | author | publication place | holding libraries.
DNB (German National Library): year | title | link, plus "TOC PDF" when DNB scanned the book's table of contents
(useful to check if a volume covers a specific village or house before requesting interlibrary loan or scan copies).
Knihovny.cz asks for 30 s between queries (robots.txt): tools/polite.py enforces the gap automatically.

Taken over from vzoha/dejiny-domu-skill v0.17.0 (skills/dejiny-domu/tools/kniha.py, MIT licence), saved as
libraries.py; rate-limited via tools/polite.py; includes macOS SSL/URLError fallback on DNB TOC HEAD checks.
"""
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heimatbuch  # noqa: E402
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

KNIHOVNY_API = "https://www.knihovny.cz/api/v1/search"
KNIHOVNY_RECORD = "https://www.knihovny.cz/Record/"
FIELDS = ("id", "title", "authors", "publicationDates", "placesOfPublication", "dedupIds")
MAX_ROWS = 20
DNB_MAX = 5
UNION_CATALOG = "caslin"   # Czech Union Catalog record without a specific holding library
NO_LIBRARY = "Czech Union Catalog only (check aleph.nkp.cz for holding libraries)"


def knihovny_query(title):
    params = [("lookfor", title), ("type", "Title"), ("limit", MAX_ROWS)] + [("field[]", p) for p in FIELDS]
    return f"{KNIHOVNY_API}?{urllib.parse.urlencode(params)}"


def authors(record):
    a = record.get("authors") or {}
    names = []
    for role in ("primary", "secondary", "corporate"):
        names += list(a.get(role) or [])
    return ", ".join(names)


def holding_libraries(record):
    """Library codes from merged dedupIds (e.g. vkol.SVK01-… -> vkol), excluding the union catalog code."""
    codes = []
    for i in record.get("dedupIds") or [record.get("id", "")]:
        code = i.split(".", 1)[0]
        if code and code != UNION_CATALOG and code not in codes:
            codes.append(code)
    return codes


def format_knihovny_row(z):
    year = ", ".join(z.get("publicationDates") or []) or "?"
    place = " ".join(z.get("placesOfPublication") or []).rstrip(" :")
    return " | ".join([
        year,
        z.get("title", ""),
        authors(z),
        place,
        "libraries: " + (", ".join(holding_libraries(z)) or NO_LIBRARY),
        KNIHOVNY_RECORD + z.get("id", ""),
    ])


_toc_warning_printed = False


def toc_url(idn):
    return f"{heimatbuch.LINK}{idn}/04"


def has_toc(idn):
    """Does DNB have a scanned table of contents PDF for this IDN? Handles macOS SSL chain errors gracefully."""
    global _toc_warning_printed
    try:
        with urllib.request.urlopen(urllib.request.Request(toc_url(idn), method="HEAD"), timeout=30) as r:
            return r.headers.get_content_type() == "application/pdf"
    except urllib.error.HTTPError:
        return False
    except (urllib.error.URLError, ssl.SSLError, OSError) as e:
        if not _toc_warning_printed:
            _toc_warning_printed = True
            reason = getattr(e, "reason", e)
            print(
                f"Warning: DNB TOC check failed ({type(reason).__name__}: {reason}), skipping TOC PDF checks.",
                file=sys.stderr,
            )
        return False


def dnb_query(title, author=""):
    q = f'tit="{title}"'
    return f'{q} and per="{author}"' if author else q


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help") or len(argv) > 2:
        print(__doc__.strip())
        if not argv or len(argv) > 2:
            sys.exit(2)
        return
    title, author = argv[0], (argv[1] if len(argv) > 1 else "")
    with urllib.request.urlopen(knihovny_query(title), timeout=60) as r:
        data = json.load(r)
    records = [z for z in data.get("records") or [] if author.lower() in authors(z).lower()]
    by_author = f" by {author}" if author else ""
    print(f"Knihovny.cz: {data.get('resultCount', 0)} matching title, showing {len(records)}{by_author}")
    for z in records:
        print("  " + format_knihovny_row(z))
    books, total = heimatbuch.books_from_response(heimatbuch.sru(dnb_query(title, author)))
    print(f"DNB: {total}{f', showing {min(len(books), DNB_MAX)}' if total > DNB_MAX else ''}")
    for k in books[:DNB_MAX]:
        toc = f" | TOC PDF: {toc_url(k['idn'])}" if k["idn"] and has_toc(k["idn"]) else ""
        print(f"  {k['year'] or '?'} | {k['title']} | {heimatbuch.LINK}{k['idn']}{toc}")
    print("Where to borrow: check a listed library or request interlibrary loan via your local library; ordering copies "
          "of specific pages is often faster. Library code = record prefix (e.g. vkol = Research Library in Olomouc).")


if __name__ == "__main__":
    main()

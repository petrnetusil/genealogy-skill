#!/usr/bin/env python3
"""Local histories (Heimatbücher, Ortschroniken) and house/resident lists for German-speaking Europe and former
German-speaking communities across Central and Eastern Europe, searched via the German National Library (DNB) catalog.

Covers Germany, Austria, Switzerland, Alsace, Bohemia, Moravia, Silesia, Banat, Transylvania, Zips/Spiš, and East
Prussia: after 1945, expellees and local historical societies published hundreds of Heimatbücher, Ortschroniken, and
house-owner directories (Häuserverzeichnis, Hauseigentümer), often with farmstead photographs. Local libraries in
neighbouring countries rarely hold them, whereas DNB receives legal-deposit copies of nearly all of them.

Usage (from the project root):
  python3 -I tools/heimatbuch.py "<German place name>" ["<alt name>" …]
      -> year | title | author | publisher | link
Searches for the place name in the book title (e.g. Krummau, Eger, Breslau, Hermannstadt). When there are too many hits
(large city or homonymous town), restricts to local-history titles (Heimat, Chronik, Geschichte, etc.). Rows marked ⌂
mention houses, owners, or residents in the title.
The DNB SRU catalog is free without registration (CC0 metadata). Facts from a book may be cited; photos and longer
excerpts require permission from the publisher (Heimatkreis). Books can be borrowed via interlibrary loan – record
requests in `data/archive_requests.md`.

Taken over from vzoha/dejiny-domu-skill v0.15.0 (tools/heimatbuch.py, MIT licence), adapted for tools/polite.py.
"""
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

SRU = "https://services.dnb.de/sru/dnb"
LINK = "https://d-nb.info/"
MAX_RECORDS = 100
UNFILTERED_LIMIT = 40   # show all hits up to this count, above it filter to local-history titles
LOCAL_TERMS = (
    "Heimat*", "Chronik", "Geschichte", "Ortsgeschichte", "Dorf*", "Gemeinde", "Kirchspiel", "Pfarr*",
    "Häuser*", "Haus*", "Hof*", "Höfe", "Familien*", "Einwohner*", "Bewohner*", "Gedenk*", "Erinnerung*",
)
HOUSES_RE = re.compile(
    r"(?i)häuser|haus(?:eigentümer|besitzer|geschichte|chronik)|hof(?:besitzer|geschichte)|höfe|"
    r"anwesen|bewohner|einwohner|familien|besitzer"
)
NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "srw": "http://www.loc.gov/zing/srw/",
    "oai": "http://www.openarchives.org/OAI/2.0/oai_dc/",
}
TYPE_ATTR = "{http://www.w3.org/2001/XMLSchema-instance}type"


def query(names, local_only=False):
    """CQL for DNB SRU: any of the place names in the title, optionally paired with local-history keywords."""
    q = " or ".join(f'tit="{n}"' for n in names)
    if local_only:
        q = f"({q}) and ({' or '.join(f'tit={s}' for s in LOCAL_TERMS)})"
    return q


def sru(q):
    params = {"version": "1.1", "operation": "searchRetrieve", "query": q, "recordSchema": "oai_dc", "maximumRecords": MAX_RECORDS}
    req = urllib.request.Request(f"{SRU}?{urllib.parse.urlencode(params)}", headers={"User-Agent": polite.UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return polite.read_body(r)


def books_from_response(xml):
    """Return (list of book dicts, total numberOfRecords in DNB)."""
    root = ET.fromstring(xml)
    total = int(root.findtext("srw:numberOfRecords", "0", NS))
    out = []
    for dc in root.iterfind(".//oai:dc", NS):
        idn = next((i.text for i in dc.findall("dc:identifier", NS) if i.get(TYPE_ATTR) == "dnb:IDN"), "")
        out.append({
            "title": dc.findtext("dc:title", "", NS),
            "author": dc.findtext("dc:creator", "", NS),
            "publisher": dc.findtext("dc:publisher", "", NS),
            "year": dc.findtext("dc:date", "", NS),
            "idn": idn,
        })
    return out, total


def search(names):
    """Return (books sorted by year, total, local_only_flag)."""
    books, total = books_from_response(sru(query(names)))
    local_only = total > UNFILTERED_LIMIT
    if local_only:
        books, total = books_from_response(sru(query(names, local_only=True)))
    return sorted(books, key=lambda k: k["year"] or "9999"), total, local_only


def format_row(k):
    mark = "⌂" if HOUSES_RE.search(k["title"]) else " "
    author = re.sub(r"\s*\[[^\]]*\]", "", k["author"])
    return " | ".join([f"{mark} {k['year'] or '?':>4}", k["title"], author, k["publisher"],
                       LINK + k["idn"] if k["idn"] else ""])


def where_to_borrow(names):
    q = urllib.parse.quote(names[0])
    return (
        f"Where to borrow: Knihovny.cz (https://www.knihovny.cz/Search/Results?lookfor={q}, open in browser), "
        "interlibrary loan from Germany via your local library, or specialised collections such as the "
        "Sudetendeutsche Bibliothek in Munich. Facts from the book may be cited; photos and longer excerpts require "
        "publisher (Heimatkreis) permission. Record physical/ILL requests in data/archive_requests.md."
    )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    books, total, local_only = search(argv)
    if not books:
        print(f"DNB has no book with \"{' / '.join(argv)}\" in the title. Try another German spelling or the "
              "historical district (Heimatkreis) and parish.")
        return
    print(
        f"Found in DNB: {total}{' (local-history titles only)' if local_only else ''}"
        f"{f', showing {len(books)}' if total > len(books) else ''}"
    )
    for k in books:
        print(format_row(k))
    print(where_to_borrow(argv))


if __name__ == "__main__":
    main()

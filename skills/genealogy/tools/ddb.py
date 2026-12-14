#!/usr/bin/env python3
"""Historical images of a place from Deutsche Digitale Bibliothek (DDB): photos, slides, postcards, drawings, and
plans from German museums, archives, and libraries (Foto Marburg, Humboldt University, Sudetendeutsches Museum…),
covering Germany and historical German-speaking regions of Central and Eastern Europe, with licence per item.

Central European towns often appear under their German name: pass both (`ddb.py "Rumburk" "Rumburg"`).

Usage:
  ddb.py "<name>" ["<alt name>" …] [from-to]   -> id | year | title | place | type | institution | licence | link
  ddb.py detail <id>                           -> description, place, date, institution, licence, rights note, citation
Public API v2 requires no API key (metadata is CC0; image reuse follows each item's licence in `detail`).

Origin: vzoha/dejiny-domu-skill v0.16.0 (MIT).
"""
import datetime
import json
import os
import re
import sys
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

API = "https://api.deutsche-digitale-bibliothek.de/2"
WEB = "https://www.deutsche-digitale-bibliothek.de/item/"
IMAGE_TYPE = "mediatype_002"   # media type "Bild"
MAX_ROWS = 100
TEXT_TYPES = (
    "Urkunden", "Urkunde", "Akte", "Archivale", "Text", "Band (Publikation)", "Monografie", "Kapitel", "Abschnitt",
    "Aufsatz", "Artikel (Publikation)", "Mehrbändiges Werk", "Zeitschrift", "Zeitung", "Brief", "Konferenzbeitrag",
    "Gelegenheitsschrift", "Ordensliteratur", "Flugblatt",
)   # digitised documents also have mediatype "Bild"
FIELDS = "id,label,title,place,provider,dataprovider_fct,license,begin_time,objecttype,view"
OPEN_LIC = re.compile(r"/by/|/by-sa/")   # CC BY, CC BY-SA
NC_LIC = re.compile(r"-nc")


def api(path, **params):
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(params)}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def day_ordinal(year, month, day):
    """DDB stores dates as proleptic Gregorian ordinal days since 0001-01-01 (datetime.toordinal)."""
    return datetime.date(year, month, day).toordinal()


def build_query(names, years=None):
    """Lucene query: place or label matches any name, digitised image items excluding text scans, optional year span."""
    places = " OR ".join(f'place:"{n}" OR label:"{n}"' for n in names)
    no_texts = " OR ".join(f'"{t}"' for t in TEXT_TYPES)
    q = f"({places}) AND digitalisat:true AND type_fct:{IMAGE_TYPE} AND -objecttype_fct:({no_texts})"
    if years:
        q += f" AND begin_time:[{day_ordinal(years[0], 1, 1)} TO {day_ordinal(years[1], 12, 31)}]"
    return q


def item_year(item):
    ts = (item.get("begin_time") or [None])[0]
    return datetime.date.fromordinal(int(ts)).year if ts else None


def search(names, years=None):
    """Return (items sorted by year, numFound)."""
    r = api("/search/index/search/select", q=build_query(names, years), rows=MAX_ROWS, fl=FIELDS)["response"]
    return sorted(r["docs"], key=lambda p: item_year(p) or 9999), r["numFound"]


def first(item, field):
    v = item.get(field)
    return (v[0] if isinstance(v, list) and v else v) or ""


def institution(item):
    return first(item, "dataprovider_fct") or first(item, "provider")


def licence(item):
    return first(item, "license")


def image_allowed(lic):
    if not lic:
        return "only with institution permission (licence not stated)"
    if NC_LIC.search(lic):
        return f"non-commercial only ({lic}); for commercial output use description, citation, and link"
    if "publicdomain" in lic:
        return f"yes, public domain (credit institution and photographer) ({lic})"
    if OPEN_LIC.search(lic):
        return f"yes, with author, institution, and licence ({lic})"
    return f"only with institution permission ({lic})"


def short_licence(lic):
    m = re.search(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)", lic or "")
    if m:
        return "CC " + m.group(1).upper() if m.group(1) not in ("mark", "zero") else {"mark": "PDM", "zero": "CC0"}[m.group(1)]
    return "rights reserved" if "rightsstatements.org" in (lic or "") else (lic or "no licence")


def item_link(item_id):
    return WEB + item_id


def item_place(p, names):
    """Return the item place matching one of the queried names (to distinguish homonyms), else the first place."""
    places = p.get("place") or []
    return next((m for m in places if any(n.lower() in m.lower() for n in names)), places[0] if places else "")


def format_row(p, names=()):
    title = first(p, "label") or first(p, "title")
    parts = [
        p["id"],
        str(item_year(p) or "?"),
        title[:140] + ("…" if len(title) > 140 else ""),
        item_place(p, names),
        first(p, "objecttype"),
        institution(p),
        short_licence(licence(p)),
        item_link(p["id"]),
    ]
    return "  " + " | ".join(c for c in parts if c)


def detail(item_id):
    docs = api("/search/index/search/select", q=f'id:"{item_id}"', rows=1, fl=FIELDS + ",caption_2")["response"]["docs"]
    if not docs:
        sys.exit(f"Item {item_id} does not exist in DDB.")
    p = docs[0]
    lic = licence(p)
    title = first(p, "label") or first(p, "title")
    rows = [
        ("Title", title),
        ("Place", ", ".join(p.get("place") or [])),
        ("Year", item_year(p)),
        ("Type", first(p, "objecttype")),
        ("Description", "; ".join((p.get("view") or [])[:6])),
        ("Institution", institution(p)),
        ("Author and rights", first(p, "caption_2")),
        ("Licence", lic),
        ("Link", item_link(p["id"])),
        (
            "Citation",
            ", ".join(str(x) for x in (title, item_year(p), institution(p), short_licence(lic), f"Deutsche Digitale Bibliothek, {item_link(p['id'])}") if x),
        ),
        ("Image reuse", image_allowed(lic)),
    ]
    return [f"{n}: {v}" for n, v in rows if v]


def parse_years(text):
    m = re.fullmatch(r"(\d{3,4})-(\d{3,4})", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    if argv[0] == "detail":
        if len(argv) < 2:
            sys.exit("Usage: ddb.py detail <id> (id from listing)")
        print("\n".join(detail(argv[1])))
        return
    years = parse_years(argv[-1]) if len(argv) > 1 else None
    names = argv[:-1] if years else argv
    items, total = search(names, years)
    if not items:
        print(f"DDB has no images for {' / '.join(names)}. Try the historical German place name.")
        return
    print(f"Images in DDB: {total}{f', showing top {len(items)} sorted by year' if total > len(items) else ''}")
    print("\n".join(format_row(p, names) for p in items))
    print(
        "\nUse the place column (or `ddb.py detail <id>`) to distinguish homonymous towns.\n"
        "Year is the object date: for architectural photos this may be the building year rather than the photo year.\n"
        "Image reuse by licence: PDM, CC0, CC BY, CC BY-SA yes with author credit; NC non-commercial only; otherwise permission required."
    )


if __name__ == "__main__":
    main()

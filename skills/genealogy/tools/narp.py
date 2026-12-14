#!/usr/bin/env python3
"""Archival fonds across all Czech archives (Czech National Archival Portal, central registry of the National
Archival Heritage, portal.nacr.cz).
Does not contain scans, only what exists and where: archive, fonds name, date span. Basis for archive inquiries
(`data/archive_requests.md`).

Usage:
  narp.py "<word in fonds name>" [max]   -> fonds grouped by archive (e.g. municipality, "Velkostatek …", "cech"…)
  narp.py detail <id>                    -> NAD number, mark, accessibility, topic, book/box counts, finding aids
Disambiguate homonymous villages by parenthetical qualifiers in the name. Municipal archives are usually in the
district archive (SOkA) of the historical district.

Origin: vzoha/dejiny-domu-skill v0.16.0 (MIT).
"""
import json
import os
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I does not add script dir
import aron_search   # noqa: E402 – same ARON software as SOA Zámrsk; importing also enables polite.py rate limit

API = "https://portal.nacr.cz/aron/api/aron"
LINK = "https://portal.nacr.cz/aron/apu/"


def search(word, maxn=200):
    out, offset, count = [], 0, 0
    while True:
        d = aron_search.post(
            "/apu/listview?listType=SEARCH",
            {
                "filters": [
                    {"field": "type", "operation": "EQ", "value": "FUND"},
                    {"operation": "FTXF", "field": "name", "value": word},
                ],
                "sort": [],
                "offset": offset,
                "size": 100,
                "aggregations": [],
            },
            api=API,
        )
        items, count = d.get("items", []), d.get("count", 0)
        out += items
        offset += len(items)
        if not items or offset >= min(count, maxn):
            return out, count


def archive_and_fonds(name):
    """'Státní okresní archiv České Budějovice: Archiv obce Slavče 1887 — 1945' -> (archive, fonds)."""
    archive, _, fonds = (name or "").partition(": ")
    return (archive, fonds) if fonds else ("", archive)


def format_fonds(items):
    lines, last = [], None
    for i in sorted(items, key=lambda i: archive_and_fonds(i.get("name"))):
        archive, fonds = archive_and_fonds(i.get("name"))
        if archive != last:
            lines.append(f"\n{archive or '(archive not stated)'}")
            last = archive
        lines.append(f"  {i['id']} | {fonds}")
    return lines


def parse_value(v):
    if isinstance(v, str) and v.lstrip().startswith("{"):
        try:
            return json.loads(v)
        except ValueError:
            pass
    return v


def extract_items(d):
    out = {}
    for part in d.get("parts") or []:
        for it in part.get("items") or []:
            out.setdefault(it.get("type"), []).append(parse_value(it.get("value")))
    return out


def format_years(v):
    if not isinstance(v, dict):
        return str(v or "")
    yr_from, yr_to = v.get("from") or "?", v.get("to") or "?"
    return yr_from if yr_from == yr_to else f"{yr_from}–{yr_to}"


def describe_fonds(d, finding_aid_names=()):
    p = extract_items(d)
    first = lambda k: (p.get(k) or [""])[0]
    archive, _ = archive_and_fonds(d.get("name"))
    lines = [
        f"{first('TITLE') or d.get('name')} ({format_years(first('UNIT~DATE'))})",
        f"archive: {archive}",
        f"NAD no.: {first('CISLO~NAD')} · mark: {first('FUND~MARK')} · {first('ACCESSIBILITY') or 'accessibility not stated'}",
    ]
    for k, label in (("FUND~TOPIC", "topic"), ("FUND~THEMATIC~GROUP", "thematic group"), ("FUND~LENGTH", "extent")):
        if p.get(k):
            lines.append(f"{label}: {'; '.join(map(str, p[k]))}")
    units = first("EVIDENCE~UNIT")
    if isinstance(units, dict):
        for r in (units.get("data") or {}).get("rows") or []:
            if len(r) >= 6 and not r[0].startswith("*"):
                count = sum(int(x) for x in r[1:3] if str(x).isdigit())
                lines.append(f"  {r[0]}: {count} ({r[5]})")
    for n in finding_aid_names:
        lines.append(f"finding aid: {n}")
    if not finding_aid_names and not p.get("FINDINGAID~REF"):
        lines.append("finding aid: none (unprocessed fonds – ask the archive what it contains)")
    lines.append(f"link: {LINK}{d.get('id')}")
    return lines


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    if len(argv) > 1 and argv[0] == "detail":
        d = aron_search.detail(argv[1], api=API)
        aids = [
            archive_and_fonds(aron_search.detail(ref, api=API).get("name"))[1]
            for ref in extract_items(d).get("FINDINGAID~REF", [])[:5]
        ]
        print("\n".join(describe_fonds(d, aids)))
        return
    items, count = search(argv[0], int(argv[1]) if len(argv) > 1 else 200)
    if not items:
        print(f'No fonds matching "{argv[0]}" found. Try the historical municipality or spelling variants.')
        return
    print(f"funds: {count}" + (f" (showing {len(items)}, narrow the search)" if count > len(items) else ""))
    print("\n".join(format_fonds(items)))
    print("\nDetails: narp.py detail <id>. Scans are not here – request the fonds from the archive.")


if __name__ == "__main__":
    main()

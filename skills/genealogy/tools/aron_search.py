#!/usr/bin/env python3
"""Search volumes on the ARON portal (Czech regional archive SOA Zámrsk, fonds "Sbírka matrik Východočeského kraje" =
collection of parish registers of the East Bohemian region, plus census records 1857–1921).

Usage:
  aron_search.py "<text in the description, e.g. a village>" [fonds name filter] [max]
      Several words separated by commas must all be in the description: "Vinice,Hořice" = Vinice in the parish of
      Hořice (villages of the same name are common – results are sorted by parish / first village in the description).
      Prints: apu_id | reference code, kind and years | description (villages the volume covers).
      Also lists volumes without images (mostly 20th century) – whether a volume is online shows
      `aron_img.py <apu_id> info` (scans: 0 = not online).
  aron_search.py census "<municipality>"
      Census records of a municipality (1857–1921) from ARON (fonds "Okresní úřad …").

Detail and census extensions: vzoha/dejiny-domu-skill v0.16.0, year-filter fix in v0.18.0 (MIT).
"""
import json
import os
import re
import sys
import time
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8 (cp1250 cannot print e.g. "→")
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polite  # noqa: E402 – brake against being blocked by the archive (shared request limit, tools/polite.py)

API = "https://aron.vychodoceskearchivy.cz/api/aron"


def post(path, body, tries=3, api=None):
    req = urllib.request.Request(
        (api or API) + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    for attempt in range(tries):   # ARON sometimes does not answer (timeout) – retry after a pause
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def detail(apu_id, tries=3, api=None):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(f"{api or API}/apu/{apu_id}", timeout=90) as r:
                return json.load(r)
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def search(desc, name="Sbírka matrik Východočeského kraje", maxn=500):
    out, offset = [], 0
    while True:
        d = post(
            "/apu/listview?listType=SEARCH",
            {
                "filters": [
                    {"field": "type", "operation": "EQ", "value": "ARCH_DESC"},
                    *([{"operation": "FTXF", "field": "name", "value": name}] if name else []),
                    *({"operation": "FTXF", "field": "description", "value": w.strip()}
                      for w in desc.split(",") if w.strip()),
                ],
                "sort": [],
                "offset": offset,
                "size": 100,
                "aggregations": [],
            },
        )
        items = d.get("items", [])
        out += items
        offset += len(items)
        if not items or offset >= min(d.get("count", 0), maxn):
            return out, d.get("count")


def place(desc):
    """Sort key: the description without the leading kind of book ("římskokatolická matrika NAROZENÝCH, …" = Roman
    Catholic register of BIRTHS), i.e. starting at the parish / first village. The patterns match ARON's Czech text."""
    parts = (desc or "").split(", ")
    while parts and re.search(r"matrika|index", parts[0]):
        parts.pop(0)
    return re.sub(r"^\(?(farnost|soudní okres) ", "", ", ".join(parts))


def ancestors(d):
    """Descriptions of parent levels from nearest upwards (judicial district, census year, Sčítací operáty, …)."""
    out, p = [], d.get("parent")
    while isinstance(p, dict):
        out.append(p.get("description") or "")
        p = p.get("parent")
    return out


CENSUS_YEARS = (1857, 1869, 1880, 1890, 1900, 1910, 1921)
YEAR_LIMIT = 500   # max records per year (5 pages); a large town without narrowing has thousands of records


def census_records(municipality):
    """Records mentioning the municipality, narrowed by census year in the name – one query per year."""
    all_items, incomplete = {}, []
    for year in CENSUS_YEARS:
        items, count = search(municipality, name=str(year), maxn=YEAR_LIMIT)
        all_items.update((i["id"], i) for i in items)
        if (count or 0) > len(items):
            incomplete.append(f"{year} ({len(items)} of {count})")
    return list(all_items.values()), incomplete


def census(municipality):
    items, incomplete = census_records(municipality)
    mun_l = municipality.lower()
    candidates = []
    for i in items:
        desc = (i.get("description") or "").strip()
        p = desc.lower()
        # "Obec", "Obec (…)", "Obec - čp. 1-13", "Obec čp. 1-48", "Obec: obvod č. I" (1921)
        mun_match = p == mun_l or re.match(re.escape(mun_l) + r"\s*([(\-,:]|č\.? ?p)", p)
        if (mun_match and re.search(r", 1[89]\d\d$", i["name"])) or ("sčítání lidu" in p and mun_l in p):
            candidates.append(i)
    rows = []
    for i in candidates:
        d = detail(i["id"])
        path = ancestors(d)
        year = next((m.group(1) for c in path for m in [re.search(r"Sčítání lidu (1[89]\d\d)", c or "")] if m), None)
        if not year and not any("sčítací" in (c or "").lower() for c in path) and "sčítání lidu" not in (i.get("description") or "").lower():
            continue
        year = year or (re.search(r"(1[89]\d\d)", i["name"]) or [None, "?"])[1]
        scans = sum(1 for dao in d.get("digitalObjects", []) for f in dao.get("files", []) if f.get("type") == "TILE")
        fonds = i["name"].split(", inv", 1)[0].split(", poř", 1)[0]
        rows.append((
            year,
            i.get("description") or "",
            f'{i["id"]} | {year} | {fonds} › ' + " › ".join(c for c in reversed(path[:2]) if c)
            + f' | {i.get("description")} | scans {scans}',
        ))
    for _, _, r in sorted(rows):
        print(r)
    if incomplete:
        print(
            f"WARNING: output is incomplete, ARON returned over {YEAR_LIMIT} records for "
            + ", ".join(incomplete)
            + '. Narrow the municipality (e.g. "Municipality,parish") or browse the "Okresní úřad" fonds tree.',
            file=sys.stderr,
        )
    if not rows:
        print(
            f'No census for "{municipality}" found in ARON. Try the parent municipality it belonged to at the time, '
            "or the district archive."
        )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):   # help instead of a crash
        sys.exit(__doc__.strip())
    if len(argv) > 1 and argv[0] == "census":
        census(argv[1])
        return
    desc = argv[0]
    name = argv[1] if len(argv) > 1 and argv[1] else "Sbírka matrik Východočeského kraje"
    maxn = int(argv[2]) if len(argv) > 2 else 500
    items, cnt = search(desc, name, maxn)
    print("count", cnt)
    for i in sorted(items, key=lambda i: (place(i.get("description")), i["name"])):
        n = i["name"].split(": ", 1)[-1]
        print(i["id"], "|", n.replace("Sbírka matrik Východočeského kraje, ", ""), "|", (i.get("description") or "")[:220])


if __name__ == "__main__":
    main()

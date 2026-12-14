#!/usr/bin/env python3
"""Images of a place from Europeana (collections of European museums, libraries, and archives), with licence per item.

Pan-European coverage: searches by coordinates (from `data/places.json`, Czech RÚIAN if available, or OpenStreetMap
Nominatim fallback for any European place) as well as by place names (e.g. local + German/historical name) for photos,
postcards, drawings, and maps.

Usage:
  europeana.py "<place>" | "<Street no., City>" | <lat,lon> ["<alt name>" …] [from-to] [--km 2] [--free] [--npu]
      -> id | year | title | institution | licence | link;
         --free = only open-reuse licences usable in commercial/public output,
         --npu  = also include Czech NPÚ photos and record sheets (omitted by default)
  europeana.py detail <id>
      -> description, place, date, creator, institution, licence, image URL, citation
Requires a free personal API key: https://pro.europeana.eu/page/get-api -> Europeana account -> Request a personal API
key; save it to ~/.config/europeana/api-key or set EUROPEANA_API_KEY.

Origin: vzoha/dejiny-domu-skill v0.16.0 (MIT), extended with non-CZ geocoding fallback via data/places.json and
OpenStreetMap Nominatim.
"""
import argparse
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_io  # noqa: E402
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

API = "https://api.europeana.eu/record/v2"
WEB = "https://www.europeana.eu/item"
KEY_FILE = os.path.join(os.path.expanduser("~"), ".config", "europeana", "api-key")
DEFAULT_KM = 2
NPU = "The National Heritage Institute"   # in Europeana, Czech NPÚ often floods local searches
MAX_ROWS = 100
NON_HISTORY_FILTER = '-what:(specimen OR herbarium OR "preserved specimen" OR botany OR zoology OR geology OR mineral)'
COORDS_RE = re.compile(r"-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?")
OPEN_LIC = re.compile(r"publicdomain|/by/|/by-sa/|NoC-")   # PDM, CC0, CC BY, CC BY-SA, no copyright
NC_LIC = re.compile(r"-nc|NoC-NC")


def api_key():
    k = os.environ.get("EUROPEANA_API_KEY") or (open(KEY_FILE, encoding="utf-8").read().strip() if os.path.exists(KEY_FILE) else "")
    if not k:
        sys.exit("Europeana needs a free API key: https://pro.europeana.eu/page/get-api -> Europeana account -> "
                 f"Request a personal API key. Save it to {KEY_FILE} or set EUROPEANA_API_KEY.")
    return k


def api(path, params):
    """GET Europeana API; key in X-Api-Key header (not URL). `params` is a list of (key, value) pairs."""
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(params)}", headers={"X-Api-Key": api_key()})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            sys.exit(f"Europeana rejected the API key – check {KEY_FILE} or EUROPEANA_API_KEY.")
        raise


def resolve_location(place_str, data_dir=None):
    """Resolve (lat, lon, label) from lat,lon literal, data/places.json, RÚIAN (if available), or Nominatim."""
    s = (place_str or "").strip()
    if COORDS_RE.fullmatch(s):
        lat, lon = (float(x) for x in s.split(","))
        return lat, lon, s
    saved = data_io.load_places(data_dir=data_dir)
    if isinstance(saved, dict):
        target = data_io.strip_diacritics(s).lower()
        for k, entry in saved.items():
            if data_io.strip_diacritics(k).lower() == target and isinstance(entry, dict) and "lat" in entry and "lon" in entry:
                try:
                    return float(entry["lat"]), float(entry["lon"]), entry.get("osm") or k
                except (TypeError, ValueError):
                    pass
    try:
        import places
        for fn_name in ("place_or_coords", "obec_nebo_poloha"):
            fn = getattr(places, fn_name, None)
            if fn:
                try:
                    lat, lon, desc = fn(s)
                    if lat is not None and lon is not None:
                        return lat, lon, desc
                except (OSError, ValueError, SystemExit):
                    pass
        q = places.default_query(s)
        g = places.geocode(q)
        if not g and q != s:
            g = places.geocode(s)
        if g:
            return g[0], g[1], g[2]
    except (ImportError, OSError, ValueError):
        pass
    return None, None, None


def build_query(names, lat=None, lon=None, radius_km=DEFAULT_KM):
    """Lucene query: any of the place names or coordinates inside a bounding box around the center."""
    parts = [f'"{n}"' for n in names if not COORDS_RE.fullmatch(n)]
    if lat is not None and lon is not None:
        dlat = radius_km / 111.32
        dlon = dlat / max(0.01, math.cos(math.radians(lat)))
        parts.append(
            f"(pl_wgs84_pos_lat:[{lat - dlat:.4f} TO {lat + dlat:.4f}] AND "
            f"pl_wgs84_pos_long:[{lon - dlon:.4f} TO {lon + dlon:.4f}])"
        )
    return " OR ".join(parts)


def filters(years=None, free_only=False, with_npu=False):
    f = [("qf", "TYPE:IMAGE"), ("qf", NON_HISTORY_FILTER)]
    if not with_npu:
        f.append(("qf", f'-DATA_PROVIDER:"{NPU}"'))
    if years:
        f.append(("qf", f"YEAR:[{years[0]} TO {years[1]}]"))
    if free_only:
        f.append(("reusability", "open"))
    return f


def search(names, lat=None, lon=None, radius_km=DEFAULT_KM, years=None, free_only=False, with_npu=False):
    """Return (items sorted by year, totalResults)."""
    r = api(
        "/search.json",
        [("query", build_query(names, lat, lon, radius_km)), ("rows", MAX_ROWS), ("profile", "standard")]
        + filters(years, free_only, with_npu),
    )
    return sorted(r.get("items", []), key=lambda p: item_year(p) or 9999), r.get("totalResults", 0)


def first(item, field):
    v = item.get(field)
    return " ".join(str((v[0] if isinstance(v, list) and v else v) or "").split())


def item_year(item):
    m = re.search(r"\b(1[0-9]\d\d|20\d\d)\b", str(first(item, "year")))
    return int(m.group(1)) if m else None


def short_licence(lic):
    m = re.search(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)", lic or "")
    if m:
        return {"mark": "PDM", "zero": "CC0"}.get(m.group(1), "CC " + m.group(1).upper())
    m = re.search(r"rightsstatements\.org/vocab/([A-Za-z-]+)/", lic or "")
    return {"InC": "rights reserved", "InC-EDU": "educational use only"}.get(m.group(1), m.group(1)) if m else (lic or "?")


def image_allowed(lic):
    if not lic:
        return "only with institution permission (licence not stated)"
    if NC_LIC.search(lic):
        return f"non-commercial only ({short_licence(lic)}); for commercial output use description, citation, and link"
    if "publicdomain" in lic or "NoC-" in lic:
        return f"yes, public domain (credit institution) ({short_licence(lic)})"
    if OPEN_LIC.search(lic):
        return f"yes, with author, institution, and licence ({short_licence(lic)})"
    return f"only with institution permission ({short_licence(lic)})"


def item_link(item_id):
    return WEB + item_id


def format_row(p):
    title = first(p, "title")
    parts = [
        p["id"],
        str(item_year(p) or "?"),
        title[:120] + ("…" if len(title) > 120 else ""),
        first(p, "dataProvider"),
        short_licence(first(p, "rights")),
        item_link(p["id"]),
    ]
    return "  " + " | ".join(c for c in parts if c)


def lang_text(values):
    """{"en": [...], "de": [...], "def": [...]} -> first text in priority order."""
    for lang in ("en", "de", "cs", "def", *values):
        if values.get(lang):
            return values[lang][0]
    return ""


def entity_label(obj, value):
    """Translate URI of an agent, place, organization, or concept to its label; return plain text as-is."""
    for kind in ("agents", "places", "organizations", "concepts"):
        for ent in obj.get(kind) or []:
            if ent.get("about") == value:
                name = lang_text(ent.get("prefLabel") or {})
                part = lang_text(ent.get("isPartOf") or {})
                return f"{name} ({part})" if part and kind == "places" else name
    return "" if value.startswith("http") else value


def field_values(obj, name):
    """Collect field values across proxies, resolving URIs to labels without duplicates."""
    vals = []
    for proxy in obj.get("proxies", []):
        for lst in (proxy.get(name) or {}).values():
            vals += [h for h in (entity_label(obj, x) for x in lst) if h and h not in vals]
    return " ".join("; ".join(vals).split())[:500]


def detail(item_id):
    if not re.fullmatch(r"/?\d+/[\w.-]+", item_id):
        sys.exit("Usage: europeana.py detail <id> (id from listing, e.g. /2020706/HA904465)")
    item_id = "/" + item_id.lstrip("/")
    try:
        o = api(f"{item_id}.json", [])["object"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            sys.exit(f"Item {item_id} does not exist in Europeana.")
        raise
    agg = (o.get("aggregations") or [{}])[0]
    lic = lang_text(agg.get("edmRights") or {})
    inst = entity_label(o, lang_text(agg.get("edmDataProvider") or {}))
    title = field_values(o, "dcTitle") or field_values(o, "dcDescription")[:120]
    date = field_values(o, "dcDate") or field_values(o, "dctermsCreated")
    author = field_values(o, "dcCreator")
    rows = [
        ("Title", title),
        ("Description", field_values(o, "dcDescription")),
        ("Date", date),
        ("Author", author),
        ("Place", field_values(o, "dctermsSpatial")),
        ("Type", field_values(o, "dcType")),
        ("Institution", inst),
        ("At institution", agg.get("edmIsShownAt")),
        ("Image", agg.get("edmIsShownBy")),
        ("Licence", lic),
        ("Link", item_link(item_id)),
        ("Citation", ", ".join(x for x in (author, title, date, inst, short_licence(lic), f"Europeana, {item_link(item_id)}") if x)),
        ("Image reuse", image_allowed(lic)),
    ]
    return [f"{k}: {v}" for k, v in rows if v]


def parse_years(text):
    m = re.fullmatch(r"(\d{3,4})-(\d{3,4})", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    if argv[0] == "detail":
        print("\n".join(detail(argv[1] if len(argv) > 1 else "")))
        return
    p = argparse.ArgumentParser(prog="europeana.py", usage=__doc__)
    p.add_argument("names", nargs="+")
    p.add_argument("--km", type=float, default=DEFAULT_KM)
    p.add_argument("--free", action="store_true")
    p.add_argument("--npu", action="store_true")
    a = p.parse_args(argv)
    years = parse_years(a.names[-1]) if len(a.names) > 1 else None
    names = a.names[:-1] if years else a.names
    lat, lon, desc = resolve_location(names[0])
    items, total = search(names, lat, lon, a.km, years, a.free, a.npu)
    place_names = [n for n in names if not COORDS_RE.fullmatch(n)]
    if desc and lat is not None:
        print(f"Within {a.km:g} km of: {desc} ({lat:.5f},{lon:.5f})" + (f" and names {', '.join(place_names)}." if place_names else "."))
    else:
        print(f'Coordinates for "{names[0]}" not found, searching by names only: {", ".join(names)}.')
    if not items:
        print("Europeana returned no images. Try a German/local historical name or a larger --km radius.")
        return
    print(f"Images in Europeana: {total}{f', showing top {len(items)} sorted by year' if total > len(items) else ''}")
    print("\n".join(format_row(p) for p in items))
    print(
        f"\n{'' if a.npu else 'Without Czech NPÚ (use --npu to include). '}Deutsche Fotothek and Foto Marburg are also in ddb.py.\n"
        "Reuse depends on licence (europeana.py detail <id>): PDM, CC0, CC BY, CC BY-SA yes; NC and rights reserved no."
    )


if __name__ == "__main__":
    main()

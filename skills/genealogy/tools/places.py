#!/usr/bin/env python3
"""Ancestors' places for the map on the website (`data/places.json`) and optional Czech RÚIAN lookup.

Usage:
  places.py add "Name" ["regular expression"] ["search query"]
      adds a place; the expression is searched for in people's facts (default = first 5 letters of the name, so
      that inflected forms match too); the query for OpenStreetMap (default = "Name, <country>" with the country from
      data/website.json "country", otherwise just "Name"; when nothing is found, it retries without the country);
      for ambiguous names add a neighbouring place: "Podolí, Odlochovice" – and always check the district.
  places.py add "Name" ["regular expression"] --coords <lat>,<lon>
      small hamlet or farmstead that OpenStreetMap cannot find: enter coordinates manually (from a map or Wikipedia).
  places.py
      looks up coordinates of places in data/places.json that do not have them yet (OpenStreetMap Nominatim,
      1 query per second, retries once after 10 s on 5xx/network error, saves progress on clean exit).
  places.py search "query"
      prints coordinates from OpenStreetMap Nominatim without writing to data/places.json.

Optional Czech Republic only (ČÚZK RÚIAN, read-only, does not write to data/):
  places.py ruian "Horní Lhota 12" | "Street 12/3, Municipality" | "Hamlet ev. 7"
      current Czech address, lat/lon, underlying cadastral parcel, cadastral area and panorama links.
  places.py nearby <"Street no/co" | lat,lon> [radius_m=80]
      all current Czech addresses within radius (RÚIAN) sorted by house number, marking multi-address buildings.
  places.py parcels <"Village no" | lat,lon> [radius_m=60] [all]
      current Czech building parcels around a house with E/N meter offsets for matching historical sketches.

Searches only settlements (featuretype=settlement); if it finds none, it takes anything and below the list writes
"WARNING: not a settlement" (a bar, street, island, nature reserve). It also warns below the list about a new point
farther than FAR_KM from all other places – probably another place of the same name. Emigrants (Chicago, Vienna)
get the warning too, only once when added; just check the address.

An entry may have "hypothesis": true and "line": <Ahnentafel> – then it shows on the map as a hypothesis
without people.

Czech RÚIAN and parcel helpers adapted from vzoha/dejiny-domu-skill v0.16.0 (MIT).
"""
import http.client
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

if __name__ == "__main__" and sys.argv[1:2] in (["-h"], ["--help"]):   # help instead of a crash
    print(__doc__.strip())
    sys.exit(0)

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import data_io  # noqa: E402 – atomic locked writes
import polite  # noqa: E402 – network brake against being blocked (shared rate limit, tools/polite.py)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "places.json")
WEBSITE = os.path.join(ROOT, "data", "website.json")
FAR_KM = 50   # a new point farther than this from all other places of the project = probably another place of that name

# Czech Republic only (ČÚZK RÚIAN / GeometryServer)
RUIAN = "https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/Prohlizeci_sluzba_nad_daty_RUIAN/MapServer"
GEOMETRY = "https://ags.cuzk.gov.cz/arcgis/rest/services/Utilities/Geometry/GeometryServer/project"
BUILDING_PARCEL = 1     # druhcislovanikod: 1 building parcel, 2 land parcel
BUILT_UP_LAND = 13      # druhpozemkukod: built-up area and courtyard
EVIDENCE_NO = re.compile(r"\s+(?:č\.?\s*ev\.?|ev\.?\s*č\.?|ev\.)\s*(?=\d+$)", re.I)
NEARBY_ZIP_M = 12000
COORDS_RE = re.compile(r"\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*")


class Unavailable(Exception):
    """OpenStreetMap Nominatim is not responding (even after retry) or returned HTTP 429."""


def country():
    """Default country for queries: data/website.json "country" (e.g. "Belgium", "Czechia"), or none."""
    try:
        with open(WEBSITE, encoding="utf-8-sig") as f:
            c = json.load(f).get("country", "")
    except (OSError, ValueError, AttributeError):
        return ""
    return c.strip() if isinstance(c, str) else ""


def default_query(name):
    c = country()
    return f"{name}, {c}" if c else name


def nominatim(par):
    """Query Nominatim; retries once after 10 s on 5xx/network errors, fails immediately on HTTP 429."""
    polite.install()
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(par)
    req = urllib.request.Request(url, headers={"User-Agent": "genealogy-skill/1.0 (family genealogy map, occasional geocoding)"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)
            time.sleep(1.1)
            return res
        except urllib.error.HTTPError as e:
            if e.code == 429 or attempt == 2:
                raise Unavailable(f"HTTP {e.code}") from e
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
            if attempt == 2:
                raise Unavailable(str(e)) from e
        time.sleep(10)


SETTLEMENTS = {
    "city", "town", "village", "hamlet", "suburb", "quarter", "neighbourhood",
    "isolated_dwelling", "farm", "municipality", "borough", "cadastral_community",
}   # types in class place; from boundary only administrative
# place=locality is omitted on purpose: in OSM it is an uninhabited named area (field, wood), not a settlement


def is_settlement(r):
    if r.get("class") == "place":
        return r.get("type") in SETTLEMENTS
    if (r.get("class"), r.get("type")) != ("boundary", "administrative"):
        return False
    if r.get("addresstype"):   # a municipality has "municipality", "village"…; a region "state", a district "county"
        return r["addresstype"] in SETTLEMENTS | {"city_district"}
    return int(r.get("place_rank") or 0) >= 16


def pick(res):
    """The first settlement as `(result, True)`; prefers `place` points before boundaries; else `(res[0], False)` or `None`."""
    points = [r for r in res if r.get("class") == "place" and r.get("type") in SETTLEMENTS]
    if points:
        return (points[0], True)
    found = [r for r in res if is_settlement(r)]
    return (found[0], True) if found else (res[0], False) if res else None


def geocode(q, countries=None):
    """`(lat, lon, OSM address, is_settlement)`; settlements first (`featuretype=settlement`), if none, anything."""
    hit = None
    for only in ({"featuretype": "settlement"}, {}):
        par = {"q": q, "format": "json", "limit": 10} | only | ({"countrycodes": countries} if countries else {})
        v = pick(nominatim(par))
        if v and v[1]:
            hit = v
            break
        hit = hit or v
    return (round(float(hit[0]["lat"]), 4), round(float(hit[0]["lon"]), 4), hit[0]["display_name"], hit[1]) if hit else None


def distance_km(a, b):
    """Great-circle distance of two points `(lat, lon)` in km (haversine)."""
    (f1, l1), (f2, l2) = [(math.radians(x), math.radians(y)) for x, y in (a, b)]
    h = math.sin((f2 - f1) / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin((l2 - l1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def point(e):
    """`(lat, lon)` as numbers, or None when coordinates are missing, unreadable or out of range (`"50.1"` passes)."""
    try:
        lat, lon = float(e["lat"]), float(e["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None   # NaN and infinity fail the range too


def nearest(name, cache):
    """`(km, name)` of the nearest other place with usable coordinates, or None."""
    a = point(cache[name])
    d = [(distance_km(a, b), n) for n, o in cache.items() if n != name and (b := point(o))] if a else []
    return min(d) if d else None


def save(cache):
    """Atomically write `places.json` under a file lock."""
    data_io.atomic_write_json(OUT, cache, ensure_ascii=False, indent=2, trailing_newline=True, lock=True)


def parse_coords(argv):
    """Extract and validate `--coords <lat>,<lon>` from `argv` (only valid with `add`)."""
    if "--coords" not in argv:
        return None
    i = argv.index("--coords")
    try:
        parts = argv[i + 1].split(",")
        if len(parts) != 2:
            raise ValueError("need two numbers")
        lat, lon = (round(float(x), 4) for x in parts)
    except (IndexError, ValueError):
        sys.exit("--coords requires <lat>,<lon>, e.g. --coords 50.3042,15.6709")
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        sys.exit(f"--coords out of range: {lat},{lon}")
    del argv[i:i + 2]
    if argv[1:2] != ["add"]:
        sys.exit("--coords can only be used with the 'add' subcommand")
    return lat, lon


# --- Optional Czech Republic only: ČÚZK RÚIAN and cadastral parcels (vzoha/dejiny-domu-skill, MIT) ---

def parcel_number(a):
    """Format Czech parcel number (`st. 12/3`); single-series cadastral areas have no `st.` prefix."""
    num = f"{a['kmenovecislo']}" + (f"/{a['poddelenicisla']}" if a.get("poddelenicisla") else "")
    return ("st. " if a.get("druhcislovanikod") == BUILDING_PARCEL else "") + num


def _fetch_json(url, label):
    polite.install()
    req = urllib.request.Request(url, headers={"User-Agent": polite.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except (OSError, urllib.error.URLError, http.client.HTTPException, ValueError) as e:
        sys.exit(f"{label} failed ({e}) – try again later.")


def sjtsk(lat, lon):
    """WGS 84 → S-JTSK (meters) via ČÚZK GeometryServer (Czech Republic only, datum transform 1623)."""
    g = json.dumps({"geometryType": "esriGeometryPoint", "geometries": [{"x": lon, "y": lat}]})
    q = urllib.parse.urlencode({
        "inSR": 4326, "outSR": 5514, "geometries": g, "f": "json",
        "transformation": 1623, "transformForward": "false",
    })
    p = _fetch_json(f"{GEOMETRY}?{q}", "ČÚZK coordinate projection")["geometries"][0]
    return p["x"], p["y"]


def ruian_query(layer, where, fields, geo=False):
    """Query a ČÚZK RÚIAN ArcGIS MapServer layer (Czech Republic only)."""
    q = urllib.parse.urlencode({
        "where": where, "outFields": fields, "returnGeometry": str(geo).lower(),
        "outSR": 4326, "f": "json",
    })
    return _fetch_json(f"{RUIAN}/{layer}/query?{q}", "ČÚZK RÚIAN query").get("features", [])


def address_patterns(query):
    """Build SQL LIKE patterns for Czech RÚIAN addresses plus fallback street+number."""
    d = query.replace("'", "")
    if ev := EVIDENCE_NO.search(d):
        street, num = d[:ev.start()], d[ev.end():]
        return (
            [
                f"{street} č.ev. {num},%", f"{street} č.ev. {num}/%,%",
                f"č.ev. {num}, % {street}", f"č.ev. {num}, % {street},%",
            ],
            f"{street} č.ev. {num}",
        )
    street, _, num = d.rpartition(" ")
    if not (street and num.isdigit()):
        return [f"{d},%"], None
    return (
        [
            f"{d},%",
            f"{street} %/{num},%",
            f"{street} {num}/%,%",
            f"č.p. {num}, % {street}",
            f"č.p. {num}, % {street},%",
        ],
        d,
    )


def split_address_municipality(place):
    """Split `"Street no, Municipality"` into `("Street no", "Municipality")`."""
    query, _, muni = place.partition(",")
    return query.strip(), muni.strip()


def matches_name(part, muni):
    part, muni = part.lower(), muni.lower()
    return part == muni or part.startswith((muni + " ", muni + "-"))


def in_municipality(address, muni):
    """Return True if a Czech RÚIAN address lies in municipality or district `muni`."""
    first, *rest = address.split(", ")
    parts = [re.sub(r" [\d/]+[a-z]?$", "", first)] + [re.sub(r"^\d{5} ", "", c) for c in rest]
    return any(matches_name(c, muni) for c in parts)


def address_points(query, fields, muni=""):
    """Query Czech RÚIAN address points for `"Village no"`, `"Street no"`, `"Street no/co"`, `"Village ev. 7"`."""
    patterns, fallback = address_patterns(query)
    for cond in ("adresa LIKE '{}'", "UPPER(adresa) LIKE UPPER('{}')"):
        addrs, seen = [], set()
        for pat in patterns:
            for a in ruian_query(1, cond.format(pat), fields, True):
                key = a["attributes"].get("adresa", id(a))
                if key not in seen:
                    seen.add(key)
                    addrs.append(a)
        if not addrs and fallback:
            addrs = ruian_query(1, cond.format(f"%{fallback}, %"), fields, True)
        addrs = [a for a in addrs if not muni or in_municipality(a["attributes"]["adresa"], muni)]
        if addrs:
            return addrs
    return []


def panorama_links(lat, lon):
    return (
        f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}"
        f"  |  https://mapy.com/en/zakladni?x={lon:.6f}&y={lat:.6f}&z=19 (Panorama button)"
    )


def ruian(query):
    """Look up a Czech address in ČÚZK RÚIAN (Czech Republic only)."""
    street_no, muni = split_address_municipality(query)
    addrs = address_points(street_no, "adresa,stavebniobjekt", muni)
    if not addrs:
        sys.exit(
            f'RÚIAN does not know "{query}" – try another form ("Village no", "Street no", "Village ev. 7") '
            "or look up the village on nahlizenidokn.cuzk.cz"
        )
    if len(addrs) > 1:
        print(f"NOTE: {len(addrs)} places share this address – choose by postcode and district (parish, estate, archive)")
    for a in addrs[:8]:
        at, g = a["attributes"], a["geometry"]
        print(f"{at['adresa']}   lat={g['y']:.5f}, lon={g['x']:.5f}")
        print(f"   panorama (for user): {panorama_links(g['y'], g['x'])}")
        so = ruian_query(3, f"kod={at['stavebniobjekt']}", "identifikacniparcela")
        if not so or not so[0]["attributes"].get("identifikacniparcela"):
            continue
        par = ruian_query(
            5,
            f"id={int(so[0]['attributes']['identifikacniparcela'])}",
            "kmenovecislo,poddelenicisla,druhcislovanikod,katastralniuzemi",
        )
        if par:
            pa = par[0]["attributes"]
            ku = ruian_query(7, f"kod={pa['katastralniuzemi']}", "nazev")
            print(f"   parcel {parcel_number(pa)}, cadastral area {ku[0]['attributes']['nazev'] if ku else '?'} ({pa['katastralniuzemi']})")


def offset_m(lat, lon, lat2, lon2):
    """`(east_m, north_m)` offset in meters."""
    return round((lon2 - lon) * 111320 * math.cos(math.radians(lat))), round((lat2 - lat) * 111320)


def median_point(pts):
    return statistics.median(y for y, _ in pts), statistics.median(x for _, x in pts)


def municipality_center(name):
    """Find median lat/lon for Czech municipality or part name in RÚIAN."""
    n = name.replace("'", "").strip()
    pts = {}
    for a in ruian_query(1, f"adresa LIKE '% {n}' OR adresa LIKE '%, {n}, %' OR adresa LIKE '{n} %'", "adresa", True):
        if not a.get("geometry"):
            continue
        parts = a["attributes"]["adresa"].split(", ")
        zipcode, _, muni = parts[-1].partition(" ")
        if muni == n or (len(parts) > 2 and parts[-2] == n) or re.fullmatch(rf"{re.escape(n)} \d+[a-z]?", parts[0]):
            pts.setdefault((muni, zipcode), []).append((a["geometry"]["y"], a["geometry"]["x"]))
    groups = []
    for (muni, zipcode), b in sorted(pts.items()):
        same = next((g for g in groups if g[0] == muni and math.hypot(*offset_m(*median_point(g[2]), *median_point(b))) < NEARBY_ZIP_M), None)
        if same:
            same[1].append(zipcode)
            same[2] += b
        else:
            groups.append([muni, [zipcode], b])
    return [(f"{n}, {'/'.join(zips)} {muni}", *median_point(b)) for muni, zips, b in groups]


def place_or_coords(place):
    """Resolve `(lat, lon, description)` from `"lat,lon"`, Czech RÚIAN address, or municipality name."""
    if COORDS_RE.fullmatch(place):
        lat, lon = (float(x) for x in place.split(","))
        return lat, lon, place
    if re.search(r"\d", place):
        query, muni = split_address_municipality(place)
        addrs = [a for a in address_points(query, "adresa", muni) if a.get("geometry")]
        if len(addrs) > 1:
            sys.exit(
                f'RÚIAN has {len(addrs)} places with address "{place}" – pass "{query}, Municipality" or lat,lon:\n'
                + "\n".join(f"  {a['attributes']['adresa']}   {a['geometry']['y']:.5f},{a['geometry']['x']:.5f}" for a in addrs)
            )
        if addrs:
            return addrs[0]["geometry"]["y"], addrs[0]["geometry"]["x"], addrs[0]["attributes"]["adresa"]
    munis = municipality_center(place)
    if len(munis) > 1:
        sys.exit(
            f'RÚIAN has {len(munis)} municipalities/parts named "{place}" – choose by postcode and pass lat,lon:\n'
            + "\n".join(f"  {n}   {y:.5f},{x:.5f}" for n, y, x in munis)
        )
    if munis:
        desc, lat, lon = munis[0]
        return lat, lon, desc
    return None, None, None


def center(place):
    """Resolve `(lat, lon)` center point from `lat,lon` or Czech RÚIAN query."""
    if "," in place and all(c in "0123456789., -" for c in place):
        return tuple(float(v) for v in place.split(","))
    query, muni = split_address_municipality(place)
    feats = [a for a in address_points(query, "adresa", muni) if a.get("geometry")]
    if not feats and not muni and not place.rstrip()[-1:].isdigit():
        munis = municipality_center(place)
        if len(munis) > 1:
            sys.exit(
                f'RÚIAN has {len(munis)} municipalities/parts named "{place}" – choose by postcode and pass lat,lon:\n'
                + "\n".join(f"  {k}   {y:.5f},{x:.5f}" for k, y, x in munis)
            )
        if munis:
            name, lat, lon = munis[0]
            print("municipality center:", name)
            return lat, lon
    if not feats:
        sys.exit(f'RÚIAN does not know "{place}" – pass "Street no/co", "Street no, Municipality", municipality name, or lat,lon.')
    if len(feats) > 1:
        sys.exit(
            f'RÚIAN has {len(feats)} places with address "{place}" – pass lat,lon or "{query}, Municipality":\n'
            + "\n".join(f"  {a['attributes']['adresa']}   {a['geometry']['y']:.5f},{a['geometry']['x']:.5f}" for a in feats)
        )
    print("center:", feats[0]["attributes"]["adresa"])
    return feats[0]["geometry"]["y"], feats[0]["geometry"]["x"]


def in_box(layer, lat, lon, radius, extra):
    """Spatial bounding-box query against ČÚZK RÚIAN (Czech Republic only)."""
    dlat = radius / 111320
    dlon = dlat / math.cos(math.radians(lat))
    q = {
        "geometry": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "true",
        "outSR": 4326,
        "f": "json",
        **extra,
    }
    res = _fetch_json(f"{RUIAN}/{layer}/query?{urllib.parse.urlencode(q)}", "ČÚZK RÚIAN spatial query")
    if res.get("exceededTransferLimit"):
        print(f"WARNING: service returned only the first {len(res.get('features', []))} features – reduce radius")
    return res.get("features", [])


def nearby(place, radius=80):
    """List current Czech RÚIAN addresses within `radius` meters (Czech Republic only)."""
    lat, lon = center(place)
    feats = in_box(1, lat, lon, radius, {"outFields": "adresa,stavebniobjekt"})

    def house_no(address):
        c = address.split(",")[0].rsplit(" ", 1)[-1].split("/")[0]
        return int(c) if c.isdigit() else 0

    rows = []
    for f in feats:
        dist = round(math.hypot(*offset_m(lat, lon, f["geometry"]["y"], f["geometry"]["x"])))
        if dist <= radius:
            a = f["attributes"]
            rows.append((house_no(a["adresa"]), a["adresa"].split(",")[0], dist, a.get("stavebniobjekt")))
    by_bldg = {}
    for *_, so in rows:
        by_bldg[so] = by_bldg.get(so, 0) + 1
    for no, addr, dist, so in sorted(rows):
        print(f"no. {no:<6} {addr:40} {dist:>4} m" + ("   ← multiple addresses on one building" if so and by_bldg[so] > 1 else ""))
    print(
        f"{len(rows)} addresses within {radius:g} m. \"Multiple addresses on one building\" = same RÚIAN building object "
        "(corner or two entrances); the same house number without that note may be a different building."
    )


def parcels(place, radius=60, include_all=False):
    """List current Czech building parcels within `±radius` meters with E/N offsets (Czech Republic only)."""
    lat, lon = center(place)
    q = {"outFields": "kmenovecislo,poddelenicisla,druhcislovanikod,vymeraparcely"}
    if not include_all:
        q["where"] = f"druhcislovanikod={BUILDING_PARCEL} OR druhpozemkukod={BUILT_UP_LAND}"
    rows = []
    for f in in_box(5, lat, lon, radius, q):
        a, ring = f["attributes"], f["geometry"]["rings"][0]
        cy, cx = sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring)
        rows.append((
            a["druhcislovanikod"] != BUILDING_PARCEL,
            a["kmenovecislo"],
            parcel_number(a),
            a.get("vymeraparcely"),
            *offset_m(lat, lon, cy, cx),
        ))
    for _, _, num, area, east, north in sorted(rows):
        print(f"{num:12} {area or 0:>7.0f} m²   E {east:>4} m  N {north:>4} m")
    print(f"{len(rows)} parcels within ±{radius:g} m of center. Lower building parcel numbers usually indicate older plots.")


def main():
    argv = list(sys.argv)
    if argv[1:2] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    if len(argv) > 2 and argv[1] == "parcels":
        parcels(argv[2], float(argv[3]) if len(argv) > 3 and argv[3] != "all" else 60, "all" in argv[3:])
        return
    if len(argv) > 2 and argv[1] == "nearby":
        nearby(argv[2], float(argv[3]) if len(argv) > 3 else 80)
        return
    if len(argv) > 2 and argv[1] == "ruian":
        ruian(argv[2])
        return
    if len(argv) > 2 and argv[1] == "search":
        try:
            g = geocode(argv[2])
        except (Unavailable, polite.Stopped) as err:
            sys.exit(f"OpenStreetMap Nominatim is unavailable right now ({err}) – try again later.")
        print(f"lat={g[0]}, lon={g[1]}   {g[2]}" if g else "NOT FOUND – try another query or coordinates from a map")
        return

    with data_io.file_lock(OUT):
        if os.path.exists(OUT):
            with open(OUT, encoding="utf-8-sig") as f:
                cache = json.load(f)
        else:
            cache = {}
        manual = parse_coords(argv)
        if len(argv) > 2 and argv[1] == "add":
            name = argv[2]
            stem = re.escape(name.split()[0][:5]) if len(name.split()) == 1 else re.escape(name)
            old = cache.get(name, {})
            query = argv[4] if len(argv) > 4 else old.get("query", default_query(name))
            cache[name] = dict(
                old,
                re=argv[3] if len(argv) > 3 and argv[3] else old.get("re", stem),
                query=query,
            )
            if "lat" in old and query != old.get("query", default_query(name)):   # another query = fix of the place → search again
                for k in ("lat", "lon", "osm"):
                    cache[name].pop(k, None)
                print(f'recomputing: {name} (new query "{query}")')
            if manual:
                cache[name].update(lat=manual[0], lon=manual[1], osm="coordinates entered manually")

        warnings, new = [], []   # warnings are printed below the list so they do not get lost in it
        for name, e in cache.items():
            if "lat" not in e:
                q = e.get("query") or default_query(name)
                try:
                    g = geocode(q)
                    if not g and q == default_query(name) and q != name:   # default query with a country: try without it
                        g = geocode(name)
                        if g:
                            warnings.append(f"OUTSIDE {country().upper()}: {name} → {g[2][:80]} – check that it is the right one")
                except (Unavailable, polite.Stopped) as err:
                    save(cache)
                    sys.exit(
                        f'OpenStreetMap is unavailable right now ({err}); finished places saved, resuming from "{name}" – '
                        f'run places.py again later, or enter coordinates manually: places.py add "{name}" --coords <lat>,<lon>'
                    )
                if g:
                    e["lat"], e["lon"], e["osm"] = g[:3]
                    if not g[3]:
                        warnings.append(f"WARNING: not a settlement – check: {name} → {g[2][:80]}")
                    new.append(name)
                else:
                    warnings.append(f"NOT FOUND: {name} – change 'query' or add lat/lon by hand")
        for name in new:   # only after the whole batch, so the order of places does not matter
            n = nearest(name, cache)
            if n and n[0] > FAR_KM:
                warnings.append(
                    f"WARNING: {name} is {n[0]:.0f} km from the nearest place ({n[1]}) – is it the right one? "
                    f"{cache[name]['osm'][:80]}"
                )
        save(cache)

    for n, e in cache.items():
        print(f"{n:28} {str(e.get('lat', '?')):>8} {str(e.get('lon', '?')):>8}  matches \"{e.get('re')}\"  {e.get('osm', '')[:60]}")
    for w in warnings:
        print(w)


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):   # UTF-8 output even on Windows without -X utf8
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main()

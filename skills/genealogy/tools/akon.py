#!/usr/bin/env python3
"""Postcards from AKON (Ansichtskarten Online, Austrian National Library) 1896–1925: the whole Habsburg Monarchy
(Austria, Bohemia, Moravia, Silesia, Slovakia, Hungary, Galicia, Slovenia, Croatia, South Tyrol…).

Searches ÖNB Labs open data (34,846 public-domain postcards) by coordinates (within --km of the place center from
`data/places.json`, Czech RÚIAN if available, or OpenStreetMap Nominatim) and by name (AKON titles are mostly German).
The full AKON collection has roughly twice as many postcards, only available in the map viewer: the tool prints a map
link centered on the place (cards only on the map are not in open data; images require ÖNB permission).

Usage:
  akon.py "<place>" | "<Street no., City>" [from-to] [--km 3]   -> id | year | title | distance | publisher | link
  akon.py <lat,lon> [from-to] [--km 3]
  akon.py detail <id>                                           -> full card metadata, image URL, and citation
Open data (2 MB) is downloaded once to ~/.cache/genealogy/akon/ and refreshed after 180 days.
Images are Public Domain Mark (usable with citation).

Origin: vzoha/dejiny-domu-skill v0.16.0 (MIT), extended with non-CZ geocoding fallback via data/places.json and
OpenStreetMap Nominatim.
"""
import argparse
import csv
import io
import math
import os
import re
import sys
import time
import unicodedata
import urllib.request
import zipfile

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_io  # noqa: E402
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

DATA = "https://labs.onb.ac.at/gitlab/labs-team/raw-metadata/raw/master/akon_postcards_public_domain.zip?inline=false"
FILENAME = "akon_postcards_public_domain.csv"
TTL = 180 * 24 * 3600
LINK = "http://data.onb.ac.at/AKON/{}"   # ÖNB permalink to the card detail
MAP = "https://akon.onb.ac.at/#center={}&zoom=13"
DEFAULT_KM = 3
GEOHASH = "0123456789bcdefghjkmnpqrstuvwxyz"
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "genealogy", "akon")
COORDS_RE = re.compile(r"-?\d+(?:\.\d+)?\s*,\s*-?\d+(?:\.\d+)?")


def strip_diacritics(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def mentions_place(text, place):
    """Match a place name as a whole word (tolerating inflected endings up to 2 letters starting with a vowel)."""
    stem = re.sub(r"[aeiouy]+$", "", strip_diacritics(place))
    return bool(stem) and re.search(rf"\b{re.escape(stem)}(?:[aeiouy][a-z]?)?\b", strip_diacritics(text)) is not None


def km(lat, lon, lat2, lon2):
    return math.hypot((lon2 - lon) * 111.32 * math.cos(math.radians(lat)), (lat2 - lat) * 111.32)


def resolve_location(place_str, data_dir=None):
    """Resolve (lat, lon, label) from lat,lon literal, data/places.json, RÚIAN (if available), or Nominatim."""
    s = (place_str or "").strip()
    if COORDS_RE.fullmatch(s):
        lat, lon = (float(x) for x in s.split(","))
        return lat, lon, s
    saved = data_io.load_places(data_dir=data_dir)
    if isinstance(saved, dict):
        target = strip_diacritics(s)
        for k, entry in saved.items():
            if strip_diacritics(k) == target and isinstance(entry, dict) and "lat" in entry and "lon" in entry:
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


def load_data():
    """Load AKON open-data CSV rows; download once if missing or older than TTL."""
    path = os.path.join(CACHE, FILENAME)
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > TTL:
        os.makedirs(CACHE, exist_ok=True)
        print("Downloading AKON open data (2 MB, cached for 6 months)…", file=sys.stderr)
        with urllib.request.urlopen(DATA, timeout=120) as r:
            content = zipfile.ZipFile(io.BytesIO(r.read())).read(FILENAME)
        data_io.atomic_write_bytes(path, content, lock=True)
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def geohash(lat, lon, length=12):
    """Geohash for the AKON map link (#center=…)."""
    bounds, chars, bits, even = [[-90.0, 90.0], [-180.0, 180.0]], "", [], True
    while len(chars) < length:
        rng, val = (bounds[1], lon) if even else (bounds[0], lat)
        mid = sum(rng) / 2
        bits.append(val > mid)
        rng[0 if val > mid else 1] = mid
        even = not even
        if len(bits) == 5:
            chars += GEOHASH[int("".join("1" if b else "0" for b in bits), 2)]
            bits = []
    return chars


def card_year(k):
    """Issue or postmark year: `year` column, else first 4-digit year in date/comment."""
    if k.get("year"):
        return int(float(k["year"]))
    m = re.search(r"\b(1[89]\d\d)\b", (k.get("date") or "") + " " + (k.get("comment") or ""))
    return int(m.group(1)) if m else None


def card_date(k):
    """Translate German AKON abbreviations: 'gelaufen 1905' -> 'postmarked 1905', 'vor 1907' -> 'before 1907'."""
    d = k.get("date") or k.get("comment") or str(card_year(k) or "")
    return re.sub(r"\bv(or)?\.? ", "before ", re.sub(r"\bgel(aufen)?\b", "postmarked", d)).strip()


def card_coords(k):
    try:
        return float(k["latitude"]), float(k["longitude"])
    except (KeyError, TypeError, ValueError):
        return None


def find_cards(cards, lat=None, lon=None, place=None, radius_km=DEFAULT_KM, years=None):
    """[(distance_km or None, card)]: within radius_km of center or mentioning place, sorted by distance then year."""
    hits = []
    for k in cards:
        y = card_year(k)
        if years and not (y and years[0] <= y <= years[1]):
            continue
        pt = card_coords(k)
        dist = km(lat, lon, *pt) if pt and lat is not None and lon is not None else None
        in_radius = dist is not None and dist <= radius_km
        if in_radius or (place and any(mentions_place(k.get(col), place) for col in ("city", "name", "building", "other"))):
            hits.append((dist, k))
    return sorted(hits, key=lambda x: (x[0] if x[0] is not None else 1e9, card_year(x[1]) or 0))


def card_title(k):
    return (k.get("city") or k.get("name") or "").strip()


def format_row(dist, k):
    parts = [
        k["akon_id"],
        card_date(k),
        card_title(k),
        f"{dist:.1f} km" if dist is not None else "",
        k.get("publisher") or "",
        LINK.format(k["akon_id"]),
    ]
    return "  " + " | ".join(c for c in parts if c)


def citation(k):
    return (
        f"Österreichische Nationalbibliothek, AKON, {k['akon_id']}, {card_title(k)}, "
        f"{card_date(k) or 'n.d.'}, {LINK.format(k['akon_id'])}"
    )


def detail(cards, card_id):
    k = next((k for k in cards if k["akon_id"].lower() == card_id.lower()), None)
    if not k:
        sys.exit(f"Postcard {card_id} is not in AKON open data (full AKON: {LINK.format(card_id)}).")
    pt = card_coords(k)
    rows = [
        ("Title", card_title(k)),
        ("Date", card_date(k)),
        ("GeoNames place", k.get("name")),
        ("Coordinates", f"{pt[0]:.5f},{pt[1]:.5f}" if pt else ""),
        ("Building", k.get("building")),
        ("Mountain", k.get("mountain")),
        ("Water", k.get("water_body")),
        ("Region", k.get("region") or k.get("admin_name_1")),
        ("Other", k.get("other")),
        ("Photographer", k.get("photographer")),
        ("Publisher", " ".join(x for x in (k.get("publisher"), k.get("publisher_place")) if x)),
        ("Colour", "yes" if k.get("color") == "True" else "no"),
        ("Signature", k.get("signature")),
        ("Inv. no.", k.get("inventory_number")),
        ("Link", LINK.format(k["akon_id"])),
        ("Image", k.get("download_link")),
        ("Citation", citation(k)),
        ("Image reuse", "yes, public domain (Public Domain Mark), with citation"),
    ]
    return [f"{n}: {v}" for n, v in rows if v]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    if argv[0] == "detail":
        if len(argv) < 2:
            sys.exit("Usage: akon.py detail <id> (e.g. AK111_293)")
        print("\n".join(detail(load_data(), argv[1])))
        return
    p = argparse.ArgumentParser(prog="akon.py", usage=__doc__)
    p.add_argument("place")
    p.add_argument("years", nargs="?")
    p.add_argument("--km", type=float, default=DEFAULT_KM)
    a = p.parse_args(argv)
    place, radius = a.place, a.km
    years = tuple(int(x) for x in a.years.split("-")) if a.years else None
    lat, lon, desc = resolve_location(place)
    place_q = None if COORDS_RE.fullmatch(place.strip()) else place
    hits = find_cards(load_data(), lat, lon, place_q, radius, years)
    if desc and lat is not None:
        print(f"Center: {desc} ({lat:.5f},{lon:.5f}), radius {radius:g} km.")
    else:
        print(f'Coordinates for "{place}" not found, searching by place name only.')
    if hits:
        print(f"Public-domain postcards (AKON open data): {len(hits)}")
        print("\n".join(format_row(d, k) for d, k in hits))
    else:
        print("Nothing in AKON open data (mostly towns and spas; try a German name or a larger --km radius).")
    if lat is not None:
        print(
            f"\nFull AKON (~2x more postcards) on the map: {MAP.format(geohash(lat, lon))}\n"
            "Postcards only on the map are not in open data: image reuse requires ÖNB permission (description and link only)."
        )
    print("Open-data images are public domain (cite via akon.py detail <id>). A postcard shows a town/village, "
          "not a specific house – verify any building against a map.")


if __name__ == "__main__":
    main()

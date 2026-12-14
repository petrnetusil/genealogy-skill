#!/usr/bin/env python3
"""Historical photos, postcards, drawings, and maps of a place from Wikimedia Commons (free/open licences –
usable on a website with author and licence attribution). Universal (worldwide) coverage via Wikidata P373.

Finds the place's Commons category via Wikidata (property P373 "Commons category"); disambiguates places of the same
name using coordinates from `data/places.json` (within 5 km). Walks the category tree – historical categories first
(History, Old, Postcards, 1900s…) – and keeps files dated up to TO (default 1960) plus undated files inside historical
categories. Skips people, roads, bus stops, coats of arms, and nature. Useful for illustrating village histories
(`data/villages/`) and family pages.

Usage (from the project root):
  python3 -I tools/commons.py "<place>" [from-to] [--category "Category:…"] [--categories 60] [--lang en]
        -> year | file | category | licence | link
  python3 -I tools/commons.py detail "File:…"
        -> description, date, author, licence, image URL, citation
Save images into `documents/` or `crops/` only with citation "Author, title, date, licence, Wikimedia Commons, URL".

Based on vzoha/dejiny-domu-skill v0.15.0 (tools/commons.py, MIT licence): uses tools/polite.py rate limiting and
locates places from data/places.json.
"""
from collections import deque
import json
import math
import os
import re
import subprocess
import sys
import unicodedata
import urllib.parse

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_io  # noqa: E402
import polite; polite.install()  # noqa: E402 – shared rate limit (polite.py)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
DEFAULT_TO, MAX_CATEGORIES, DEPTH, MAX_KM = 1960, 60, 3, 5
IMAGE_RE = re.compile(r"(?i)\.(jpe?g|png|tiff?|gif|svg|webp|djvu|pdf)$")
HISTORICAL_RE = re.compile(
    r"\bhistor|\bold\b|\bformer\b|postcards?|\b1[89][0-6]0s\b|\b1[89]th[- ]century|"
    r"\bin 1[89]\d\d\b|daguerreotyp|lithograph|\bmaps? of\b",
    re.I,
)
SKIP_RE = re.compile(
    r"\bpeople (of|from)|\bnamed after|bus stops|\broads?\b|\broute|coats of arms|\bflags? of|"
    r"\bnature of|natural monuments?|\bsports?\b|\bvehicles?\b|\bplants\b|\banimals\b|"
    r"\bwiki ?loves|\bquality images|\bsound|\baudio|\bvideo",
    re.I,
)
YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")


def api(url, **params):
    """Query MediaWiki API via curl (watched by polite.py)."""
    params.update(format="json", formatversion=2)
    res = subprocess.run(
        ["curl", "-s", "-f", "-m", "90", "-A", polite.UA, f"{url}?{urllib.parse.urlencode(params)}"],
        capture_output=True,
    )
    if res.returncode:
        sys.exit(f"{url} did not answer (curl {res.returncode}) – try again later, not retrying.")
    return json.loads(res.stdout.decode("utf-8"))


def strip_diacritics(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def place_coords(place, data_dir=None):
    places = data_io.load_places(data_dir=data_dir)
    if not isinstance(places, dict):
        return None
    target = strip_diacritics(place)
    k = next((k for k in places if strip_diacritics(k) == target), None)
    entry = places.get(k) if k else None
    if isinstance(entry, dict) and "lat" in entry and "lon" in entry:
        try:
            return float(entry["lat"]), float(entry["lon"])
        except (TypeError, ValueError):
            return None
    return None


def place_category(place, lang="en", data_dir=None):
    """Commons Category:… from Wikidata (P373); disambiguate homonyms within MAX_KM of `data/places.json`."""
    ids = []
    search_langs = [lang] + [lc for lc in ("en", "de", "cs") if lc != lang]
    for lc in search_langs:
        hit = api(WIKIDATA, action="wbsearchentities", search=place, language=lc, type="item", limit=10)
        ids = [h["id"] for h in hit.get("search", []) if strip_diacritics(h.get("label")) == strip_diacritics(place)]
        if ids:
            break
    if not ids:
        sys.exit(f'Wikidata has no item matching "{place}" – pass --category "Category:…".')
    ent = api(WIKIDATA, action="wbgetentities", ids="|".join(ids), props="claims|descriptions", languages=f"{lang}|en|de|cs")
    candidates = []
    for q, e in ent.get("entities", {}).items():
        c = e.get("claims", {})
        cat = next((x["mainsnak"]["datavalue"]["value"] for x in c.get("P373", []) if "datavalue" in x["mainsnak"]), None)
        coords = next((x["mainsnak"]["datavalue"]["value"] for x in c.get("P625", []) if "datavalue" in x["mainsnak"]), None)
        descs = e.get("descriptions", {})
        desc = (descs.get(lang) or descs.get("en") or descs.get("de") or descs.get("cs") or {}).get("value", "")
        if cat:
            candidates.append((q, "Category:" + cat, coords, desc))
    if not candidates:
        sys.exit(f'No Wikidata item for "{place}" has a Commons category (P373) – pass --category "Category:…".')
    pt = place_coords(place, data_dir=data_dir)
    if pt:
        nearby = sorted((km(*pt, s["latitude"], s["longitude"]), q, k, p) for q, k, s, p in candidates if s)
        nearby = [b for b in nearby if b[0] <= MAX_KM]
        if nearby:
            return nearby[0][2], nearby[0][3]
    if len(candidates) == 1:
        return candidates[0][1], candidates[0][3]
    print("Multiple candidates (or place is missing from data/places.json) – choose with --category:")
    for q, k, s, p in candidates:
        print(f"  {k} – {p} ({q})")
    sys.exit(1)


def members(cat):
    par = dict(
        action="query", generator="categorymembers", gcmtitle=cat, gcmtype="file|subcat", gcmlimit=100,
        prop="imageinfo", iiprop="extmetadata|url",
        iiextmetadatafilter="DateTimeOriginal|LicenseShortName|Artist|ImageDescription|ObjectName",
    )
    while True:
        d = api(COMMONS, **par)
        yield from d.get("query", {}).get("pages", [])
        if "continue" not in d:
            return
        par.update(d["continue"])


def meta(p, key):
    v = ((p.get("imageinfo") or [{}])[0].get("extmetadata") or {}).get(key, {}).get("value", "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(v))).strip()


def link(title):
    return "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))


def walk(root_cat, year_from, year_to, max_cats):
    queue, seen, found = deque([(root_cat, 0, False)]), set(), []
    while queue and len(seen) < max_cats:
        cat, depth, hist = queue.popleft()
        if cat in seen:
            continue
        seen.add(cat)
        if len(seen) % 10 == 0:
            print(f"… walked {len(seen)} categories", file=sys.stderr)
        sub = []
        for p in members(cat):
            t = p.get("title", "")
            if t.startswith("Category:"):
                if depth < DEPTH and not SKIP_RE.search(t):
                    sub.append((t, depth + 1, hist or bool(HISTORICAL_RE.search(t))))
            elif IMAGE_RE.search(t):
                r = YEAR_RE.search(meta(p, "DateTimeOriginal"))
                year = int(r.group(1)) if r else None
                if (year and year_from <= year <= year_to) or (not year and hist):
                    found.append((year, t, cat, meta(p, "LicenseShortName")))
        queue.extend(sorted(sub, key=lambda s: not s[2]))   # historical categories first
    return seen, found


def detail(title):
    if not title.startswith("File:"):
        title = "File:" + title
    p = api(
        COMMONS, action="query", titles=title, prop="imageinfo", iiprop="extmetadata|url",
        iiextmetadatafilter="DateTimeOriginal|LicenseShortName|Artist|ImageDescription|ObjectName|Credit|LicenseUrl",
    )
    p = p["query"]["pages"][0]
    if p.get("missing"):
        sys.exit(f"{title} does not exist on Commons.")
    lic = meta(p, "LicenseShortName")
    for k, label in (
        ("ObjectName", "Title"), ("ImageDescription", "Description"), ("DateTimeOriginal", "Date"),
        ("Artist", "Author"), ("Credit", "Credit"), ("LicenseShortName", "Licence"),
    ):
        if meta(p, k):
            print(f"{label}: {meta(p, k)[:600]}")
    print("Link:", link(title))
    print("Image:", (p.get("imageinfo") or [{}])[0].get("url", ""))
    pd = re.search(r"(?i)public domain|\bPD\b|CC0|PDM", lic)
    print(
        "Citation:",
        f"{meta(p, 'Artist') or 'unknown author'}, {title[5:]}, {meta(p, 'DateTimeOriginal') or 'n.d.'}, "
        f"{lic}, Wikimedia Commons, {link(title)}",
    )
    print("For web:", "yes, public domain (credit Wikimedia Commons)" if pd else f"yes, with author and licence ({lic})")


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not a:
            sys.exit(2)
        return
    if len(a) == 2 and a[0] == "detail":
        return detail(a[1])
    cat, max_cats, year_from, year_to, lang = None, MAX_CATEGORIES, 1000, DEFAULT_TO, "en"
    for opt in ("--category", "--categories", "--lang"):
        if opt in a:
            i = a.index(opt)
            if i + 1 >= len(a):
                sys.exit(f"{opt} requires a value")
            if opt == "--category":
                cat = a[i + 1]
            elif opt == "--categories":
                max_cats = int(a[i + 1])
            else:
                lang = a[i + 1]
            a = a[:i] + a[i + 2:]
    if a and re.fullmatch(r"\d{3,4}-\d{3,4}", a[-1]):
        year_from, year_to = map(int, a.pop().split("-"))
    if len(a) != 1:
        sys.exit(__doc__.strip())
    desc = ""
    if not cat:
        cat, desc = place_category(a[0], lang=lang)
    print(f"Category: {cat}{f' ({desc})' if desc else ''}, {link(cat)}")
    seen, found = walk(cat, year_from, year_to, max_cats)
    print(f"Walked categories: {len(seen)}, from {year_from}–{year_to} and undated from historical categories: {len(found)}")
    for year, t, k, lic in sorted(found, key=lambda x: (x[0] or 9999, x[1])):
        print(f"{year or '?'} | {t[5:]} | {k[9:]} | {lic} | {link(t)}")


if __name__ == "__main__":
    main()

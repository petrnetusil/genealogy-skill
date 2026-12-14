#!/usr/bin/env python3
"""Old maps from the ČÚZK archive (Czech Office for Surveying, Mapping and Cadastre, ags.cuzk.gov.cz/archiv) without a
browser: stable cadastre (1820s–1840s), indication sketches, land cadastre, 1930s–1960s aerial survey photos (LMS),
historical CENIA 1950s orthophoto, current ČÚZK orthophoto, and RÚIAN address/parcel lookup.

The ČÚZK archive is a web application on top of ArcGIS services. The token for them is issued by a public ČÚZK service
(just like in the application); the tool obtains it itself and keeps it for 50 minutes in work/.cuzk_token.

Usage (from the project root):
  cuzk_maps.py sheets "Horní Lhota 12" | "Street 12/3, Village" | "Village" | lat,lon
      which sheets of the stable cadastre cover the place: the cadastral municipality in 1827 (often different from
      today – a small village used to belong to a neighbouring one), the original map (om_SIGN_INV, year of
      re-survey, sheets om_SOUB), the imperial imprint (cio_SIGN_INV), the register map (changes 1883–1956, if
      scanned), the indication sketch (S0X = prefix of the rasters in the service skici), and the 1845/1948 land
      summary (totals of land uses for the whole cadastre, not per parcel). Alias: listy.
  cuzk_maps.py rasters <service> "pattern"
      rasters (sheets) in a service: stable = original maps and imperial imprints (pattern e.g. B2_a_4C_518),
      skici = indication sketches (pattern = S0X without "c|", e.g. BUD286018270), nonstable = others.
      (Service names are the server's Czech names.) Prints id | name | sheet size (in sheet units).
  cuzk_maps.py export <service> <id> <output.jpg> [x0,y0,x1,y1] [width_px]
      a sheet in full resolution or a crop of it. Crop as in crop.py: fractions 0–1 from the top left corner
      (whole sheet = 0,0,1,1; default). Default width 4000 px, max. about 15000. First download the whole sheet
      smaller (width 1500), find the village, then the crop in large size. Also prints a direct viewer link.
  cuzk_maps.py map <layer> "Horní Lhota 12" | lat,lon <output.jpg> [radius_m] [px]
      georeferenced (merged) layer around the place in S-JTSK (EPSG:5514): pk = land cadastre (~1900–1950, fits
      today's houses), originalni_mapy (original maps), cisarske_otisky (imperial imprints). Merged layers often do
      not cover small villages (blank image warning) – then use sheets + rasters + export. Default radius 150 m, 1500 px.
  cuzk_maps.py series "Horní Lhota 12" | lat,lon
      all map series of the ČÚZK archive covering the place (cadastral map prints, real-estate register maps,
      land-use maps, State Map 1:5000, 3rd Military Survey, S-1952 topographic maps 1:5000–1:25000, Base Map 1:10000);
      finds raster IDs in the nonstable service for export. Smaller scales are listed by name only.
  cuzk_maps.py lms "Horní Lhota 12" | lat,lon [--preview]
      years of aerial survey photographs (1930s–1960s) over the place; with --preview saves one ±400 m (800 px) crop
      per year into work/lms/ for reading (shot closest to center, skips film borders; not for public output).
  cuzk_maps.py cenia50 "Horní Lhota 12" | lat,lon <output.jpg> [radius_m] [px]
      historical 1950s aerial orthophoto (CENIA, 1952–54, in S-JTSK, with citation and flight year).
  cuzk_maps.py orthophoto "Horní Lhota 12" | lat,lon <output.jpg> [radius_m] [px]
      current ČÚZK aerial orthophoto of the Czech Republic (ORTOFOTO_WM in Web Mercator).
  cuzk_maps.py ruian "Horní Lhota 12" | lat,lon
      prints RÚIAN address, panorama links, parcel/cadastral territory, WGS 84 (lat,lon) and S-JTSK (x,y).
  cuzk_maps.py circle <input.jpg> <output.jpg> [x,y,rx,ry] [max_px]
      draws a red semi-transparent ellipse with a light halo over a house (fractions 0–1; default 0.5,0.5,0.06,0.06);
      optionally resizes the longer side to max_px (e.g. 1600 for crops/).

An address is looked up in RÚIAN (the Czech address register) – Czech addresses only; elsewhere give lat,lon.
Be considerate to the server: download only sheets and crops you read. Store the result as a document and continue
with crop.py + data/maps.json (or data/houses.json).

Taken over from zbysekvoda/rodokmen-plus@096315a (Zbyšek Voda, MIT), adapted: network through our brake
tools/polite.py (1 request per 2 s), no retries after an error (project rule), the project's User-Agent.
Extensions `cenia50`, `orthophoto`, `ruian`, `circle`, `lms --preview`, `series`, `sheets` 1845/1948 land summary,
and `VIEWER_TYPES`: vzoha/dejiny-domu-skill v0.16.0–v0.17.0 (Vojtěch Žoha, MIT).
"""
import glob
import http.client
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I does not add the script folder by itself
import polite; polite.install()   # noqa: E402 – shared rate limit for archive websites (polite.py)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERER = "https://ags.cuzk.gov.cz/archiv/"
ARCHIV = "https://ags.cuzk.gov.cz/arcgis4/rest/services/Archiv"
GEN = "https://ags.cuzk.gov.cz/arcgis2/rest/services/GenerateToken/Token/GPServer/GenerateToken"
RUIAN = "https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/Prohlizeci_sluzba_nad_daty_RUIAN/MapServer"
GEOMETRY = "https://ags.cuzk.gov.cz/arcgis/rest/services/Utilities/Geometry/GeometryServer/project"
CENIA = "https://gis.cenia.cz"
ORTOFOTO_URL = "https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/export"
CENIA_CITATION = (
    "Historical orthophoto © CENIA 2010 and © GEODIS BRNO, spol. s r.o. 2010; "
    "source aerial photographs provided by VGHMÚř Dobruška, © MO ČR 2009"
)
_DEFAULT_ROOT = ROOT
TOKEN = os.path.join(ROOT, "work", ".cuzk_token")

BUILDING_PARCEL = 1      # druhcislovanikod: 1 building parcel, 2 land parcel
BUILT_UP_LAND = 13       # druhpozemkukod: built-up area and courtyard
REG_NO_RE = re.compile(r"\s+(?:č\.?\s*ev\.?|ev\.?\s*č\.?|ev\.)\s*(?=\d+$)", re.I)
NEARBY_ZIP_M = 12000


def require_project_root():
    """Refuse to write into the skill directory when run outside an initialised project folder."""
    if not os.path.exists(os.path.join(ROOT, "data", "STATUS.md")):
        sys.exit(
            f"{os.path.basename(__file__)}: {ROOT} is not a project folder (data/STATUS.md is missing). "
            f"Run the project copy from the project root: python3 -I tools/{os.path.basename(__file__)} …"
        )


def _token_path():
    if ROOT != _DEFAULT_ROOT and TOKEN == os.path.join(_DEFAULT_ROOT, "work", ".cuzk_token"):
        return os.path.join(ROOT, "work", ".cuzk_token")
    return TOKEN


def _sql_safe(val):
    """Sanitise a string for an ArcGIS REST `where` clause (no quotes, semicolons, NULs, or SQL comments)."""
    return re.sub(r"[';\r\n\x00]|--|/\*|\*/", "", str(val or "")).strip()


def get(url, params=None, binary=False):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Referer": REFERER, "User-Agent": polite.UA})
    try:   # one attempt – not repeated (the brake watches 429/503 and failed connections itself)
        with urllib.request.urlopen(req, timeout=120) as r:
            d = r.read()
    except (OSError, http.client.HTTPException) as e:
        sys.exit(
            f"ČÚZK/CENIA did not return a complete response ({type(e).__name__}: {str(e)[:120]}). "
            "Try again later (or outside a sandbox); do not retry in a loop."
        )
    if binary:
        return d
    try:
        return json.loads(d)
    except ValueError as e:
        snippet = d[:160].decode("utf-8", "replace").replace("\n", " ")
        sys.exit(
            f"ČÚZK/CENIA returned invalid JSON ({type(e).__name__}: {snippet}). "
            "Try again later; do not retry in a loop."
        )


def token():
    tp = _token_path()
    if os.path.exists(tp) and time.time() - os.path.getmtime(tp) < 50 * 60:
        with open(tp, encoding="utf-8") as f:
            return f.read().strip()
    job = get(
        f"{GEN}/submitJob",
        {
            "GenerateTokenURL": "https://ags.cuzk.gov.cz/arcgis4/tokens/",
            "referer": REFERER,
            "parametr": "",
            "expiration": 60,
            "f": "json",
        },
    )["jobId"]
    for _ in range(20):
        time.sleep(1)
        if get(f"{GEN}/jobs/{job}", {"f": "json"}).get("jobStatus") == "esriJobSucceeded":
            break
    else:
        sys.exit("ČÚZK did not issue a token within 20 s – try again in a while")
    t = get(f"{GEN}/jobs/{job}/results/Token", {"f": "json"})["value"]
    os.makedirs(os.path.dirname(tp), exist_ok=True)
    with open(tp, "w", encoding="utf-8") as f:
        f.write(t)
    try:
        os.chmod(tp, 0o600)
    except OSError:
        pass
    return t


def archive(path, params, binary=False):
    d = get(f"{ARCHIV}/{path}", dict(params, token=token()), binary)
    if not binary and "error" in d:
        sys.exit(f"ČÚZK: {d['error']}")
    return d


def save_jpeg(img, out):
    if not img.startswith(b"\xff\xd8"):
        sys.exit("ČÚZK did not return a JPEG image: " + img[:300].decode("utf-8", "replace"))
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out, "wb") as f:
        f.write(img)


# --- RÚIAN address / village lookup and S-JTSK projection (self-contained) ---

def _address_and_municipality(text):
    """'Street 12, Village' -> ('Street 12', 'Village'); without comma, municipality is empty."""
    query, _, muni = text.partition(",")
    return query.strip(), muni.strip()


def _address_patterns(query):
    """LIKE patterns for a Czech RÚIAN address plus fallback substring."""
    d = _sql_safe(query)
    if ev := REG_NO_RE.search(d):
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


def _belongs_to_name(part, muni):
    part, muni = part.lower(), muni.lower()
    return part == muni or part.startswith((muni + " ", muni + "-"))


def _in_municipality(address, muni):
    first, *rest = address.split(", ")
    parts = [re.sub(r" [\d/]+[a-z]?$", "", first)] + [re.sub(r"^\d{5} ", "", c) for c in rest]
    return any(_belongs_to_name(p, muni) for p in parts)


def ruian_query(layer, where, fields, geo=False):
    return get(
        f"{RUIAN}/{layer}/query",
        {
            "where": where,
            "outFields": fields,
            "returnGeometry": str(geo).lower(),
            "outSR": 4326,
            "f": "json",
        },
    ).get("features", [])


def address_points(query, fields, muni=""):
    """RÚIAN address points for 'Village 12', 'Street 12/3', 'Village ev. 7', etc."""
    patterns, fallback = _address_patterns(query)
    for clause in ("adresa LIKE '{}'", "UPPER(adresa) LIKE UPPER('{}')"):
        found, seen = [], set()
        for pat in patterns:
            for a in ruian_query(1, clause.format(pat), fields, True):
                key = a.get("attributes", {}).get("adresa", id(a))
                if key not in seen:
                    seen.add(key)
                    found.append(a)
        if not found and fallback:
            found = ruian_query(1, clause.format(f"%{fallback}, %"), fields, True)
        found = [a for a in found if not muni or _in_municipality(a["attributes"]["adresa"], muni)]
        if found:
            return found
    return []


def _offset_m(lat, lon, lat2, lon2):
    return round((lon2 - lon) * 111320 * math.cos(math.radians(lat))), round((lat2 - lat) * 111320)


def _median(points):
    return statistics.median(y for y, _ in points), statistics.median(x for _, x in points)


def village_center(name):
    """Find median coordinates of RÚIAN address points matching a village or village part."""
    n = _sql_safe(name)
    if not n:
        return []
    groups_raw = {}
    where = f"adresa LIKE '% {n}' OR adresa LIKE '%, {n}, %' OR adresa LIKE '{n} %'"
    for a in ruian_query(1, where, "adresa", True):
        if not a.get("geometry"):
            continue
        parts = a["attributes"]["adresa"].split(", ")
        zipcode, _, muni = parts[-1].partition(" ")
        if muni == n or (len(parts) > 2 and parts[-2] == n) or re.fullmatch(rf"{re.escape(n)} \d+[a-z]?", parts[0]):
            groups_raw.setdefault((muni, zipcode), []).append((a["geometry"]["y"], a["geometry"]["x"]))
    merged = []
    for (muni, zipcode), pts in sorted(groups_raw.items()):
        same = next(
            (g for g in merged if g[0] == muni and math.hypot(*_offset_m(*_median(g[2]), *_median(pts))) < NEARBY_ZIP_M),
            None,
        )
        if same:
            same[1].append(zipcode)
            same[2] += pts
        else:
            merged.append([muni, [zipcode], pts])
    return [(f"{n}, {'/'.join(zips)} {muni}", *_median(pts)) for muni, zips, pts in merged]


def place(m):
    """'lat,lon', a Czech RÚIAN address ('Horní Lhota 12', 'Street 12/3, Village', 'Village ev. 7'),
    or a village name -> (lat, lon)."""
    m_s = m.strip()
    if "," in m_s and len(m_s.split(",")) == 2:
        try:
            lat, lon = (float(x) for x in m_s.split(","))
            return lat, lon
        except ValueError:
            pass
    query, muni = _address_and_municipality(m_s)
    f = [a for a in address_points(query, "adresa,stavebniobjekt", muni) if a.get("geometry")]
    if not f:
        street, _, num = query.rpartition(" ")
        if street and num.isdigit():
            where = f"cislodomovni={int(num)} AND adresa LIKE '%{_sql_safe(street)}%'" + (
                f" AND adresa LIKE '%{_sql_safe(muni)}%'" if muni else ""
            )
            f = [a for a in ruian_query(1, where, "adresa,stavebniobjekt", True) if a.get("geometry")]
    if not f and not muni and not m_s[-1:].isdigit():
        villages = village_center(m_s)
        if len(villages) > 1:
            sys.exit(
                f"RÚIAN has {len(villages)} municipalities or parts named \"{m}\" – pick by postal code and pass lat,lon:\n"
                + "\n".join(f"  {label}   {y:.5f},{x:.5f}" for label, y, x in villages)
            )
        if villages:
            label, lat, lon = villages[0]
            print("village center:", label)
            return lat, lon
    if not f:
        sys.exit(
            f"RÚIAN does not know \"{m}\" – pass lat,lon (e.g. from data/places.json) or another form of the address"
        )
    if len(f) > 1:
        print(f"WARNING: {len(f)} addresses in RÚIAN for \"{m}\":")
        for a in f[:10]:
            print(f"  - {a['attributes']['adresa']} ({a['geometry']['y']:.6f},{a['geometry']['x']:.6f})")
    print("place:", f[0]["attributes"]["adresa"])
    return f[0]["geometry"]["y"], f[0]["geometry"]["x"]


def sjtsk(lat, lon):
    """WGS 84 -> S-JTSK (m, EPSG:5514) via ČÚZK GeometryServer (datum transformation 1623)."""
    g = json.dumps({"geometryType": "esriGeometryPoint", "geometries": [{"x": lon, "y": lat}]})
    res = get(
        GEOMETRY,
        {
            "inSR": 4326,
            "outSR": 5514,
            "geometries": g,
            "f": "json",
            "transformation": 1623,
            "transformForward": "false",
        },
    )
    p = res["geometries"][0]
    return p["x"], p["y"]


def _parcel_number(attrs):
    num = f"{attrs['kmenovecislo']}" + (f"/{attrs['poddelenicisla']}" if attrs.get("poddelenicisla") else "")
    return ("st. " if attrs.get("druhcislovanikod") == BUILDING_PARCEL else "") + num


def _panorama_links(lat, lon):
    return (
        f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}"
        f"  |  https://mapy.com/en/zakladni?x={lon:.6f}&y={lat:.6f}&z=19 (Panorama button)"
    )


def ruian_info(m):
    """Print RÚIAN address, parcel/cadastral info, WGS 84 and S-JTSK coordinates."""
    m_s = m.strip()
    if "," in m_s and len(m_s.split(",")) == 2:
        try:
            lat, lon = (float(x) for x in m_s.split(","))
            x, y = sjtsk(lat, lon)
            print(f"WGS84: {lat:.6f},{lon:.6f}")
            print(f"S-JTSK: {x:.2f},{y:.2f}")
            return
        except ValueError:
            pass
    query, muni = _address_and_municipality(m_s)
    adr = [a for a in address_points(query, "adresa,stavebniobjekt", muni) if a.get("geometry")]
    if not adr:
        lat, lon = place(m_s)
        x, y = sjtsk(lat, lon)
        print(f"WGS84: {lat:.6f},{lon:.6f}")
        print(f"S-JTSK: {x:.2f},{y:.2f}")
        return
    if len(adr) > 1:
        print(f"WARNING: {len(adr)} places match this address – choose by postal code and district")
    for a in adr[:8]:
        at, g = a["attributes"], a["geometry"]
        print(f"{at['adresa']}   lat={g['y']:.5f}, lon={g['x']:.5f}")
        print(f"   panorama (for manual viewing): {_panorama_links(g['y'], g['x'])}")
        so = ruian_query(3, f"kod={int(at['stavebniobjekt'])}", "identifikacniparcela") if at.get("stavebniobjekt") else []
        if not so or not so[0]["attributes"].get("identifikacniparcela"):
            continue
        par = ruian_query(
            5,
            f"id={int(so[0]['attributes']['identifikacniparcela'])}",
            "kmenovecislo,poddelenicisla,druhcislovanikod,katastralniuzemi",
        )
        if par:
            pa = par[0]["attributes"]
            ku = ruian_query(7, f"kod={int(pa['katastralniuzemi'])}", "nazev") if pa.get("katastralniuzemi") else []
            ku_name = ku[0]["attributes"]["nazev"] if ku else "?"
            print(f"   parcel {_parcel_number(pa)}, cadastral territory {ku_name} ({pa.get('katastralniuzemi', '?')})")
    lat, lon = adr[0]["geometry"]["y"], adr[0]["geometry"]["x"]
    x, y = sjtsk(lat, lon)
    print(f"WGS84: {lat:.6f},{lon:.6f}")
    print(f"S-JTSK: {x:.2f},{y:.2f}")


# --- Sheet index, rasters, export, and viewer URLs ---

def sheet_index(lat, lon, layers="all"):
    """Map sheet indexes of the ČÚZK archive covering a point (layer 3 = stable cadastre)."""
    return archive(
        "klady/MapServer/identify",
        {
            "geometry": f"{lon},{lat}",
            "geometryType": "esriGeometryPoint",
            "sr": 4326,
            "layers": layers,
            "tolerance": 0,
            "mapExtent": f"{lon - .01},{lat - .01},{lon + .01},{lat + .01}",
            "imageDisplay": "1000,1000,96",
            "returnGeometry": "false",
            "f": "json",
        },
    )


def sheets(m):
    lat, lon = place(m)
    d = sheet_index(lat, lon, "all:3")
    if not d.get("results"):
        print("stable cadastre: no sheet (try another place)")
    for r in d.get("results", []):
        a = {k: v for k, v in r["attributes"].items() if v and str(v).strip() and v != "Null"}
        print(f"cadastral municipality 1827: {a.get('NAZ_PUV_CS', '?')} ({a.get('NAZ_PUV_NE', '')})")
        print(
            f"  original map: {a.get('om_NAZEV_JEDNOTKY', '–')}, ref. {a.get('om_SIGNATURA', '?')}, "
            f"inv. no. {a.get('om_INV_CISLO', '?')}, surveyed {a.get('om_ROZPIS_DAT', '?')}, "
            f"re-survey {a.get('om_REAMBULACE', '–')}"
        )
        print(f"     → rasters stable \"{a.get('om_SIGN_INV', '')}\", sheets {a.get('om_SOUB', '?')}")
        print(
            f"  imperial imprint: ref. {a.get('cio_SIGNATURA', '?')}, inv. no. {a.get('cio_INV_CISLO', '?')}, "
            f"{a.get('cio_DAT_OD', '?')}, sheets {a.get('cio_LISTU_CELK', '?')} → rasters stable \"{a.get('cio_SIGN_INV', '')}\""
        )
        if a.get("kme_SIGN_NOMEN"):
            print(
                f"  register map (changes to 20th c.): ref. {a.get('kme_SIGNATURA', '?')}, "
                f"inv. no. {a.get('kme_INV_CISLO', '?')}, {a.get('kme_DAT_OD', '?')}–{a.get('kme_DAT_DO', '?')} "
                f"→ rasters nonstable \"{a['kme_SIGN_NOMEN']}\""
            )
        s0x = a.get("S0X", "").split("|")[-1]
        if not s0x:
            print("  indication sketch: not in the sheet index")
        elif s0x.startswith("MOR"):   # the skici service does not include Moravian sketches
            print(f"  indication sketch: {s0x} – Moravia is not in the skici service, look it up manually in the ČÚZK archive viewer")
        else:
            print(f"  indication sketch: → rasters skici \"{s0x}\"")
        if a.get("vp_SIGN_NOMEN"):
            print(
                "  land summary (1845 and 1948 land-use totals for the whole cadastre, not per parcel) "
                f"→ rasters nonstable \"{a['vp_SIGN_NOMEN']}\""
            )


# Viewer type for openmap.html by raster name prefix (verified against ČÚZK archive viewer)
VIEWER_TYPES = [
    ("B2_a_4C_", "orm"), ("B2_a_6C_", "cioc"), ("B2_a_14C_", "kmevidc"), ("B3_3", "otiskyKM"),
    ("B5_1_", "menkyc"), ("B2_c_", "mapy_kult"), ("D6-1_", "sm5"), ("D1_21__", "3voj_sekce"),
    ("D1_22__", "3voj_spec"), ("B2_d_1", "vykazyPloch"), ("D7_", "topo1952"), ("D8_", "zm"),
]


def viewer_url(name):
    """Direct link to a sheet (raster) in the ČÚZK archive viewer; archive home page for unverified series."""
    typ = next((t for prefix, t in VIEWER_TYPES if name.startswith(prefix)), None)
    return f"{REFERER}openmap.html?typ={typ}&idrastru={urllib.parse.quote(name)}" if typ else REFERER


def rasters(service, pattern):
    d = archive(
        f"archiv_nespojene_{service}/ImageServer/query",
        {
            "where": f"Name LIKE '{_sql_safe(pattern)}%'",
            "outFields": "OBJECTID,Name",
            "returnGeometry": "true",
            "f": "json",
        },
    )
    feats = [
        f for f in d.get("features", [])
        if f["attributes"]["Name"].startswith(pattern)
        and not f["attributes"]["Name"][len(pattern):len(pattern) + 1].isdigit()   # 518 != 5180
    ]
    for f in feats:
        r = f["geometry"]["rings"][0]
        xs, ys = [p[0] for p in r], [p[1] for p in r]
        print(f"{f['attributes']['OBJECTID']} | {f['attributes']['Name']} | {max(xs) - min(xs):.1f} × {max(ys) - min(ys):.1f}")
    if not feats:
        print("nothing – try a shorter pattern")


def export(service, rid, out, crop="0,0,1,1", width=4000):
    d = archive(
        f"archiv_nespojene_{service}/ImageServer/query",
        {"objectIds": rid, "outFields": "OBJECTID,Name", "returnGeometry": "true", "f": "json"},
    )
    if not d.get("features"):
        sys.exit(f"ČÚZK: raster {rid} not found in service {service}")
    r = d["features"][0]["geometry"]["rings"][0]
    X0, X1 = min(p[0] for p in r), max(p[0] for p in r)
    Y0, Y1 = min(p[1] for p in r), max(p[1] for p in r)
    a, b, c, e = (float(x) for x in crop.split(","))
    bbox = (X0 + a * (X1 - X0), Y1 - e * (Y1 - Y0), X0 + c * (X1 - X0), Y1 - b * (Y1 - Y0))   # y grows upwards
    width = int(width)
    height = round(width * (bbox[3] - bbox[1]) / (bbox[2] - bbox[0]))
    img = archive(
        f"archiv_nespojene_{service}/ImageServer/exportImage",
        {
            "f": "image",
            "bbox": ",".join(f"{v:.4f}" for v in bbox),
            "size": f"{width},{height}",
            "format": "jpg",
            "compressionQuality": 92,
            "mosaicRule": json.dumps(
                {"ascending": True, "lockRasterIds": [int(rid)], "mosaicMethod": "esriMosaicLockRaster"}
            ),
        },
        binary=True,
    )
    save_jpeg(img, out)
    print(f"{out} {width}×{height}")
    name = d["features"][0]["attributes"].get("Name", "")
    if name:
        print(f"sheet link (url for data/maps.json): {viewer_url(name)}")


# --- ImageMagick helpers (blank map detection, LMS film borders, house circle) ---

def magick():
    """Path to ImageMagick executable, or None."""
    return (
        shutil.which("magick")
        or (os.path.exists("/opt/homebrew/bin/magick") and "/opt/homebrew/bin/magick")
        or next(iter(glob.glob(r"C:\Program Files\ImageMagick*\magick.exe")), None)
        or (os.name != "nt" and shutil.which("convert"))
    )


WHITE = 245          # brightness threshold from which a pixel counts as white
BLANK_RATIO = 0.98   # share of white pixels at which an exported map counts as blank


def brightness_ratio(img, lo, hi=256):
    """Share of image pixels with grayscale brightness in [lo, hi) (0–255) via ImageMagick. Returns 0 if unavailable."""
    mg = magick()
    if not mg or not img:
        return 0
    try:
        r = subprocess.run(
            [
                mg, "-", "-resize", "300x300>", "-colorspace", "Gray",
                "-fx", f"round(u*255)>={int(lo)} && round(u*255)<{int(hi)}",
                "-format", "%[fx:mean]", "info:",
            ],
            input=img,
            capture_output=True,
            check=True,
        )
        return float(r.stdout.decode().strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0


def is_blank(img):
    """Is the exported JPEG image almost completely white (layer does not cover this place)?"""
    return brightness_ratio(img, WHITE) >= BLANK_RATIO


def is_blank_image(path):
    """Return True if the image file is almost completely white (blank ČÚZK layer)."""
    mg = magick()
    if not mg:
        return False
    try:
        mean = float(
            subprocess.check_output(
                [mg, path, "-colorspace", "Gray", "-format", "%[fx:mean]", "info:"], text=True
            ).strip()
        )
        return mean >= 0.992
    except Exception:
        return False


# --- Georeferenced merged layers, CENIA 1950s, current orthophoto, circle overlay ---

def map_layer(layer, m, out, radius=150, px=1500):
    lat, lon = place(m)
    x, y = sjtsk(lat, lon)
    r, px = float(radius), int(px)
    bbox = f"{x - r:.1f},{y - r:.1f},{x + r:.1f},{y + r:.1f}"
    img = archive(
        f"archiv_spojene_{layer}/MapServer/export",
        {
            "bbox": bbox,
            "bboxSR": 5514,
            "imageSR": 5514,
            "size": f"{px},{px}",
            "format": "jpg",
            "dpi": 96,
            "f": "image",
        },
        binary=True,
    )
    save_jpeg(img, out)
    if is_blank_image(out):
        print(f"WARNING: {out} is blank (layer {layer} does not cover this place – try sheets + rasters + export)")
    else:
        extent_json = json.dumps(
            {"crs": "EPSG:5514", "bbox": [round(x - r, 1), round(y - r, 1), round(x + r, 1), round(y + r, 1)]}
        )
        print(f"{out} (S-JTSK bbox={bbox})")
        print(f"extent: {extent_json}")


def cenia50(m, out, radius=150, px=1500):
    """Historical CENIA 1950s aerial orthophoto (1952–54) via WMS in S-JTSK."""
    lat, lon = place(m)
    x, y = sjtsk(lat, lon)
    r, px = float(radius), int(px)
    bbox = f"{x - r:.1f},{y - r:.1f},{x + r:.1f},{y + r:.1f}"
    img = get(
        f"{CENIA}/mapcache/ortofotomapa_historicka/wms",
        {
            "SERVICE": "WMS",
            "VERSION": "1.1.1",
            "REQUEST": "GetMap",
            "LAYERS": "orto",
            "STYLES": "",
            "SRS": "EPSG:5514",
            "BBOX": bbox,
            "WIDTH": px,
            "HEIGHT": px,
            "FORMAT": "image/jpeg",
        },
        binary=True,
    )
    save_jpeg(img, out)
    year = "?"
    try:
        info = get(
            f"{CENIA}/geoserver/ortofotomapa_historicka_roky/wms",
            {
                "SERVICE": "WMS",
                "VERSION": "1.1.1",
                "REQUEST": "GetFeatureInfo",
                "LAYERS": "ortofotomapa_historicka_roky",
                "QUERY_LAYERS": "ortofotomapa_historicka_roky",
                "STYLES": "",
                "SRS": "EPSG:5514",
                "BBOX": f"{x - 1:.1f},{y - 1:.1f},{x + 1:.1f},{y + 1:.1f}",
                "WIDTH": 3,
                "HEIGHT": 3,
                "X": 1,
                "Y": 1,
                "INFO_FORMAT": "application/json",
            },
        )
        year = next((f["properties"]["rok"] for f in info.get("features", [])), "?")
    except (Exception, SystemExit):
        pass
    extent_json = json.dumps(
        {"crs": "EPSG:5514", "bbox": [round(x - r, 1), round(y - r, 1), round(x + r, 1), round(y + r, 1)]}
    )
    print(f"{out} – aerial photograph from {year}. Citation: {CENIA_CITATION}")
    print(f"extent: {extent_json}")


def orthophoto(m, out, radius=150, px=1500):
    """Current ČÚZK aerial orthophoto of the Czech Republic (ORTOFOTO_WM) in EPSG:3857 around the place."""
    lat, lon = place(m)
    r, px = float(radius), int(px)
    R = 6378137.0
    mx = R * math.radians(lon)
    my = R * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))
    # Web Mercator scale correction so the radius matches true ground metres at this latitude
    rm = r / math.cos(math.radians(lat))
    bbox = f"{mx - rm:.2f},{my - rm:.2f},{mx + rm:.2f},{my + rm:.2f}"
    img = get(
        ORTOFOTO_URL,
        {
            "bbox": bbox,
            "bboxSR": 3857,
            "imageSR": 3857,
            "size": f"{px},{px}",
            "format": "jpg",
            "dpi": 96,
            "f": "image",
        },
        binary=True,
    )
    save_jpeg(img, out)
    print(f"{out} – current ČÚZK orthophoto (radius {int(r)} m, {px}×{px} px)")


def circle(src, out, spec="0.5,0.5,0.06,0.06", max_px=None):
    """Draw a red semi-transparent ellipse with a white halo over a house (fractions 0–1 of image size)."""
    mg = magick()
    if not mg:
        sys.exit("ImageMagick (magick) is required for circle")
    x, y, rx, ry = (float(v) for v in spec.split(","))
    dim = subprocess.check_output([mg, "identify", "-format", "%w %h", src], text=True).strip().split()
    w, h = int(dim[0]), int(dim[1])
    cx, cy, ax, by = round(x * w), round(y * h), max(8, round(rx * w)), max(8, round(ry * h))
    sw = max(4, round(min(w, h) / 220))
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    cmd = [
        mg, src,
        "-fill", "none",
        "-stroke", "rgba(255,255,255,0.85)", "-strokewidth", str(sw + 4),
        "-draw", f"ellipse {cx},{cy} {ax},{by} 0,360",
        "-stroke", "rgba(185,28,28,0.92)", "-strokewidth", str(sw),
        "-draw", f"ellipse {cx},{cy} {ax},{by} 0,360",
    ]
    if max_px:
        mpx = int(max_px)
        cmd += ["-resize", f"{mpx}x{mpx}>", "-quality", "88"]
    cmd.append(out)
    subprocess.run(cmd, check=True)
    print(f"{out} – circle at {cx},{cy} ({ax}×{by} px)")


# --- Aerial survey photographs (LMS, 1930s–1960s) ---

LMS = "LMS_1930_40_50_60s/ImageServer"
LMS_RADIUS = 400    # m; historic frames are only roughly positioned, village may be 100–150 m off center
LMS_PX = 800
BLACK, BORDER_RATIO = 20, 0.3   # > 30% dark pixels = black film border/counter, not landscape


def dist_from_center(geometry, x, y):
    """Distance of (x, y) from the frame center in frame widths: near the edge the village may be off-film or distorted."""
    pts = geometry["rings"][0]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    width = max(1, max(xs) - min(xs))
    return math.hypot((max(xs) + min(xs)) / 2 - x, (max(ys) + min(ys)) / 2 - y) / width


def lms_preview(shots_by_year, x, y, folder):
    """Save one preview crop per year around (x, y): closest shot to center, skipping film borders."""
    os.makedirs(folder, exist_ok=True)
    r = LMS_RADIUS
    for year, frames in sorted(shots_by_year.items()):
        for frame in sorted(frames, key=lambda s: dist_from_center(s["geometry"], x, y))[:2]:   # 2nd try if 1st is film edge
            img = archive(
                f"{LMS}/exportImage",
                {
                    "f": "image",
                    "bbox": f"{x - r:.1f},{y - r:.1f},{x + r:.1f},{y + r:.1f}",
                    "bboxSR": 5514,
                    "imageSR": 5514,
                    "size": f"{LMS_PX},{LMS_PX}",
                    "format": "jpg",
                    "mosaicRule": json.dumps(
                        {"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": [frame["attributes"]["OBJECTID"]]}
                    ),
                },
                binary=True,
            )
            if brightness_ratio(img, 0, BLACK) < BORDER_RATIO:
                out = os.path.join(folder, f"lms_{year}_{frame['attributes']['Name']}.jpg")
                save_jpeg(img, out)
                print(f"{year}: {out}")
                break
        else:
            print(f"{year}: place only at film border, preview not saved (view in app: {REFERER}?start=lms)")
    print(
        "Previews are for reading only (work/, not for PDF or public web). Inspect each year: some frames may be "
        "shifted – compare by village square and roads rather than image center."
    )


def lms(m, preview=False):
    """Years of aerial survey photographs (LMS) over a place; with preview also saves working crops to work/lms/."""
    x, y = sjtsk(*place(m))
    d = archive(
        f"{LMS}/query",
        {
            "geometry": json.dumps({"x": x, "y": y, "spatialReference": {"wkid": 5514}}),
            "geometryType": "esriGeometryPoint",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "OBJECTID,Name",
            "returnGeometry": str(preview).lower(),
            "f": "json",
        },
    )
    by_year = {}
    for f in d.get("features", []):   # Name = mission.year.strip.frame, e.g. WMSA08.1949.TSVI81.04066
        parts = f["attributes"]["Name"].split(".")
        if len(parts) > 1:
            by_year.setdefault(parts[1], []).append(f)
    if not by_year:
        return print("aerial survey photographs (LMS): place not covered")
    for year, frames in sorted(by_year.items()):
        names = sorted(f["attributes"]["Name"] for f in frames)
        print(f"{year}: {len(names)}× ({', '.join(names[:3])}{', …' if len(names) > 3 else ''})")
    if preview:
        return lms_preview(by_year, x, y, os.path.join(ROOT, "work", "lms"))
    print(
        f"Browse in viewer: {REFERER}?start=lms, or save previews: lms <place> --preview "
        "(read and describe photographs only, do not publish crops)"
    )


# --- All archive map series ---

S1952_WITH_BUILDINGS = ("1:5000", "1:10000", "1:25000")   # topographic scales where individual buildings are legible
# sheet-index layer id -> (description, function building raster name patterns in nonstable service)
SERIES = {
    16: (
        "cadastral map print",   # index "c0131-1", raster "B3_3C_131-1__2_25"
        lambda a: [f"{a['SIGN']}_{re.sub(r'^c0*', '', a['AEC_CM'])}__{a['cislo_sloz']}_{a['list']}"],
    ),
    7: ("real-estate register map", lambda a: [a["SIGN_NOMEN"]]),   # Bohemia
    8: ("real-estate register map", lambda a: [a["SIGN_NOMEN"]]),   # Moravia
    9: ("land-use map", lambda a: [a["SKENY"].split("|")[0]]),
    10: ("State Map 1:5000", lambda a: [a["NOMEN"]]),
    # 3rd Military Survey: 1:25000 sections ("D1_21__4453-5" etc. by KLD25no)
    5: ("3rd Military Survey", lambda a: [f"D1_21__{a['KLD75']}-{n}" for n in a["KLD25no"].split("|")]),
    6: ("3rd Military Survey", lambda a: [a["SIGN_NOMEN"]]),       # 1:75000 special sheets ("D1_22__4453_01" ...)
    # None = smaller scale, list by name only (individual houses are not visible)
    4: (
        "S-1952 topographic map",   # raster = SIGN_NOMEN ("D7_2__M-33-114-C-a-2")
        lambda a: [a["SIGN_NOMEN"]] if a.get("MERITKO", "").replace(" ", "") in S1952_WITH_BUILDINGS else None,
    ),
    15: (
        "Base Map",   # raster "D8_1_1_32-24-05_2018"
        lambda a: [f"{a['SIGNATURA']}_{a['SKENY']}_"] if a.get("VRSTVA") == "ZM10" else None,
    ),
}
NO_RASTER = {0, 3, 11}   # aerial photos (lms), stable cadastre (sheets), country-wide map collection


def series(m):
    """List all ČÚZK archive map series covering a place and resolve nonstable raster IDs for export."""
    d = sheet_index(*place(m))
    small_scales = set()
    for r in d.get("results", []):
        lid = r["layerId"]
        a = {k: v for k, v in r["attributes"].items() if v and str(v).strip() not in ("", "Null")}
        if lid in NO_RASTER:
            continue
        try:
            patterns = SERIES[lid][1](a) if lid in SERIES else None
        except KeyError:   # empty attribute (unscanned sheet) was filtered out above
            patterns = []
        if patterns is None:
            small_scales.add((a.get("NAZEV_JEDNOTKY") or r["layerName"]).strip())
            continue
        title = (a.get("NAZEV_JEDNOTKY") or a.get("NML") or a.get("MAPNAME") or a.get("MERITKO") or "").strip()
        years = a.get("ROKY") or a.get("ROZP_DAT") or a.get("DAT_OD") or a.get("meritko") or ""
        print(f"{SERIES[lid][0]}: {title} {years}".rstrip())
        if not patterns:
            print("   → sheet is not scanned (browse in viewer)")
            continue
        hits = [
            f"{f['attributes']['OBJECTID']} {f['attributes']['Name']}"
            for pat in patterns
            for f in archive(
                "archiv_nespojene_nonstable/ImageServer/query",
                {
                    "where": f"Name LIKE '%{_sql_safe(pat)}%'",
                    "outFields": "OBJECTID,Name",
                    "returnGeometry": "false",
                    "f": "json",
                },
            ).get("features", [])
        ]
        if hits:
            shown = " | ".join(hits[:8]) + (f" | … ({len(hits)})" if len(hits) > 8 else "")
            print("   → export nonstable " + shown)
        else:
            print(f"   → export nonstable raster \"{' | '.join(patterns)}\" not found")
    if small_scales:
        print("smaller scales (houses not visible, viewer only): " + "; ".join(sorted(small_scales)))
    print("Stable cadastre: sheets; aerial survey photographs: lms.")


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    require_project_root()
    if len(a) >= 2 and a[0] in ("sheets", "listy"):
        sheets(a[1])
    elif len(a) >= 3 and a[0] in ("rasters", "rastry"):
        rasters(a[1], a[2])
    elif len(a) >= 4 and a[0] == "export":
        export(*a[1:6])
    elif len(a) >= 4 and a[0] in ("map", "mapa"):
        map_layer(*a[1:6])
    elif len(a) >= 3 and a[0] == "cenia50":
        cenia50(*a[1:5])
    elif len(a) >= 3 and a[0] in ("orthophoto", "ortofoto"):
        orthophoto(*a[1:5])
    elif len(a) >= 2 and a[0] == "ruian":
        ruian_info(a[1])
    elif len(a) >= 3 and a[0] in ("circle", "krouzek"):
        circle(*a[1:5])
    elif len(a) >= 2 and a[0] in ("series", "rady"):
        series(a[1])
    elif len(a) >= 2 and a[0] == "lms":
        lms(a[1], "--preview" in a[2:] or "--nahled" in a[2:])
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main()

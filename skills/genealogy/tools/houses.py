#!/usr/bin/env python3
"""Analyze and validate ancestral houses (`data/houses.json`) from project data.

Inspired by `xsigik/rodokmen-skill` (ancestral house pages, MIT) and `vzoha/dejiny-domu-skill` (MIT).

Usage (from the project root):
  python3 -I tools/houses.py analyze [--min 3] [--data <dir>]
      scans `data/people.py` (P and SIDE) and `data/records.json`, normalizes village names via
      `data/places.json` regexes and generic preposition stripping, and lists recurring ancestral houses
      ranked by number of direct ancestors and records.
  python3 -I tools/houses.py build [--data <dir>]
      validates curated houses in `data/houses.json` (slugs, house numbers, coordinates, map extents,
      referenced records/photos/maps) and reports additional matching ancestors and records in the data.
"""
import argparse
from collections import defaultdict
import os
import re
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import data_io as dio  # noqa: E402
import kekule as ke  # noqa: E402
import validate as val  # noqa: E402

_CAP_WORD = r"[A-ZÀ-ÖØ-ÞČĎĚŇŘŠŤŮŽ][a-zß-öø-ÿčďěňřšťůž]+"
_NEXT_WORD = r"[A-Za-zÀ-ÖØ-öø-ÿČčĎďĚěŇňŘřŠšŤťŮůŽž]+"
HOUSE_PREFIX = r"(?:no\.?|nr\.?|nro\.?|n°|n\.|house|haus|huis|maison|čp\.?|č\.p\.)"

HOUSE_PATTERN = re.compile(
    rf"({_CAP_WORD}(?:[ \-]{_NEXT_WORD}){{0,2}})\s+(?i:{HOUSE_PREFIX})\s*(\d+[a-z]?)\b"
)
YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20[0-2]\d)\b")
PREP_RE = re.compile(
    r"^(?:in|from|at|of|near|by|to|on|v|ve|z|ze|na|do|u|od|k|ke|při|pri|"
    r"im|am|zu|zum|zur|aus|bei|von|de|du|en|au|aux|à|te|van|uit|op)\s+",
    re.I,
)


def _root_for_data(data_dir, root_dir=None):
    if root_dir:
        return os.path.abspath(root_dir)
    if os.path.abspath(data_dir) == os.path.abspath(dio.DATA):
        return dio.ROOT
    return os.path.dirname(os.path.abspath(data_dir))


def load_data(data_dir=None):
    """Load people, records, documents, places, and optional site variants."""
    data_dir = data_dir or dio.DATA
    people = dio.load_people(data_dir=data_dir)
    records = dio.load_records(data_dir=data_dir)
    documents = dio.load_documents(data_dir=data_dir)
    places = dio.load_places(data_dir=data_dir)
    raw_variants = dio.jload("variants.json", [], data_dir=data_dir)
    if isinstance(raw_variants, dict):
        variants = [dict(v, name=v.get("name", n)) for n, v in raw_variants.items() if isinstance(v, dict)]
    elif isinstance(raw_variants, list):
        variants = [v for v in raw_variants if isinstance(v, dict)]
    else:
        variants = []
    return (
        people["P"],
        people["SIDE"],
        people["SAME"],
        people["LINES"],
        records,
        documents,
        places,
        variants,
    )


def compile_place_regexes(places):
    """Compile `(canonical_name, compiled_regex)` sorted longest-name-first."""
    out = []
    for name in sorted(places, key=len, reverse=True):
        entry = places[name]
        pat = (entry.get("re") if isinstance(entry, dict) else None) or re.escape(name)
        try:
            out.append((name, re.compile(pat)))
        except re.error:
            out.append((name, re.compile(re.escape(name))))
    return out


def normalize_village(raw, places_rx):
    """Strip leading prepositions and normalize a village name via `places.json` regexes."""
    village = raw.strip()
    while True:
        stripped = PREP_RE.sub("", village).strip()
        if stripped == village:
            break
        village = stripped
    for canonical, rx in places_rx:
        if rx.search(village):
            return canonical
    return village


def branch_code(k, variants):
    """First uppercase letter of the matching variant from `data/variants.json`, or '·'."""
    for v in variants:
        name = str(v.get("name", "")).strip()
        root = v.get("root")
        if name and isinstance(root, int) and root >= 2 and ke.in_branch(k, root):
            return name[0].upper()
    return "·"


def analyze_houses(min_people=3, data_dir=None):
    """Return ranked list of `((village, house_no), info_dict)` with `>= min_people` direct ancestors."""
    P, SIDE, SAME, _, records, _, places, _ = load_data(data_dir=data_dir)
    places_rx = compile_place_regexes(places)
    houses = defaultdict(lambda: {"people": {}, "side": set(), "records": set(), "years": []})

    for k, o in P.items():
        if k in SAME:
            continue
        texts = [o.get("b", ""), o.get("d", ""), o.get("note", "")] + [str(x) for x in o.get("f", [])]
        for t in texts:
            if not t:
                continue
            for m in HOUSE_PATTERN.finditer(t):
                village = normalize_village(m.group(1), places_rx)
                hno = m.group(2)
                houses[(village, hno)]["people"][k] = o.get("n", "")
                houses[(village, hno)]["years"] += [int(y) for y in YEAR_RE.findall(t)]

    for s in SIDE:
        k = s.get("k")
        txt = f"{s.get('n', '')} {s.get('t', '')}"
        for m in HOUSE_PATTERN.finditer(txt):
            village = normalize_village(m.group(1), places_rx)
            houses[(village, m.group(2))]["side"].add(f"{s.get('n', '')} ({k})")

    for z in records:
        txt = f"{z.get('title', '')} {z.get('summary', '')}"
        for m in HOUSE_PATTERN.finditer(txt):
            village = normalize_village(m.group(1), places_rx)
            hno = m.group(2)
            houses[(village, hno)]["records"].add(z["key"])
            houses[(village, hno)]["years"] += [int(y) for y in YEAR_RE.findall(z.get("date", ""))]

    ranked = sorted(
        [(k, v) for k, v in houses.items() if len(v["people"]) >= min_people],
        key=lambda x: (-len(x[1]["people"]), -len(x[1]["records"]), min(x[1]["people"])),
    )
    return ranked


def analyze(min_people=3, data_dir=None):
    """Print ranked recurring ancestral houses."""
    _, _, _, _, _, _, _, variants = load_data(data_dir=data_dir)
    ranked = analyze_houses(min_people=min_people, data_dir=data_dir)
    print(f"Ancestral houses with >= {min_people} direct ancestors: {len(ranked)}")
    for (village, hno), info in ranked:
        ks = sorted(info["people"])
        branches = "".join(sorted({branch_code(k, variants) for k in ks}))
        years = f"{min(info['years'])}–{max(info['years'])}" if info["years"] else "—"
        sample = ", ".join(f"{info['people'][k]} ({k})" for k in ks[:3])
        print(f"{len(ks):2d} ancestors | {len(info['records']):2d} rec. | {branches:2s} | {years:9s} | {village} no. {hno:4s} | {sample}")
    return 0


def validate_houses(data_dir=None, root_dir=None):
    """Validate `data/houses.json` and return `(report_lines, error_lines, warning_lines)`."""
    data_dir = data_dir or dio.DATA
    root_dir = _root_for_data(data_dir, root_dir)
    houses_path = os.path.join(data_dir, "houses.json")
    if not os.path.exists(houses_path):
        return [], [f"Missing {houses_path}"], []

    houses, load_err = val.load_json(houses_path, [])
    if load_err:
        return [], [load_err], []
    if not isinstance(houses, list):
        return [], ["data/houses.json must be a JSON list of house objects"], []

    P, _, SAME, _, records, documents, places, _ = load_data(data_dir=data_dir)
    rec_by_key = {z["key"]: z for z in records if isinstance(z, dict) and "key" in z}
    doc_by_img = {d["img"]: d for d in documents if isinstance(d, dict) and "img" in d}

    report = [f"Curated houses in data/houses.json: {len(houses)}"]
    errors = []
    warnings = []

    slugs = [h.get("slug", "") for h in houses if isinstance(h, dict)]
    errors.extend(val.house_slug_errors(slugs))
    num_errs, num_warns = val.house_number_errors(houses)
    errors.extend(num_errs)
    warnings.extend(num_warns)

    for d in houses:
        if not isinstance(d, dict):
            errors.append("Invalid non-object entry in data/houses.json")
            continue
        slug = d.get("slug") or "?"
        village = d.get("village", "")
        house_no = d.get("house_no", "")
        alt_no = d.get("alt_house_no", []) or []

        if loc_err := val.location_error(d):
            errors.append(f"[{slug}]: {loc_err}")

        place_entry = places.get(village, {})
        re_village = (place_entry.get("re") if isinstance(place_entry, dict) else None) or re.escape(village)
        nums = [str(house_no)] + [str(c) for c in alt_no]
        rx = re.compile(
            rf"(?:{re_village})[^\n,;()]*?(?i:{HOUSE_PREFIX})\s*(?:{'|'.join(map(re.escape, nums))})\b"
        ) if village and house_no else None

        det_people = set(d.get("people", []))
        if rx:
            for k, o in P.items():
                if k in SAME:
                    continue
                txt = " | ".join([o.get("b", ""), o.get("d", ""), o.get("note", "")] + [str(x) for x in o.get("f", [])])
                if rx.search(txt):
                    det_people.add(k)

        det_records = set(d.get("records", []))
        if rx:
            for z in records:
                if rx.search(f"{z.get('title', '')} {z.get('summary', '')}"):
                    det_records.add(z["key"])

        missing_rec = [k for k in d.get("records", []) if k not in rec_by_key]
        missing_photos = [
            (f.get("img") if isinstance(f, dict) else f)
            for f in d.get("photos", [])
            if (img := f.get("img") if isinstance(f, dict) else f)
            and img not in doc_by_img
            and not os.path.exists(os.path.join(root_dir, "crops", f"{img}.jpg"))
        ]
        missing_maps = []
        for m in d.get("maps", []):
            if not isinstance(m, dict):
                continue
            if ext_err := val.extent_error(m.get("extent")):
                errors.append(f"[{slug}] map {m.get('img', '?')}: {ext_err}")
            img = m.get("img")
            if img and img not in doc_by_img and not os.path.exists(os.path.join(root_dir, "crops", f"{img}.jpg")):
                missing_maps.append(img)

        if missing_rec or missing_photos or missing_maps:
            errors.append(
                f"ERROR [{slug}]: missing links records={missing_rec} photos={missing_photos} maps={missing_maps}"
            )

        new_people = sorted(det_people - set(d.get("people", [])))
        new_records = sorted(det_records - set(d.get("records", [])))
        report.append(
            f"- {slug:24s} | {village} no. {house_no}"
            + (f" (formerly {','.join(str(x) for x in alt_no)})" if alt_no else "")
            + f" | ancestors: {len(d.get('people', []))}"
            + (f" (+{len(new_people)} in data: {new_people[:5]})" if new_people else "")
            + f" | records: {len(d.get('records', []))}"
            + (f" (+{len(new_records)})" if new_records else "")
            + f" | photos: {len(d.get('photos', []))} | maps: {len(d.get('maps', []))} | status: {d.get('status')}"
        )
    return report, errors, warnings


def build(data_dir=None, root_dir=None):
    """Validate `data/houses.json` and print the summary report."""
    report, errors, warnings = validate_houses(data_dir=data_dir, root_dir=root_dir)
    for line in report:
        print(line)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(e)
    return 1 if errors else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Analyze and validate ancestral houses (data/houses.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="find recurring ancestral houses in people.py and records.json")
    p_an.add_argument("--min", dest="min_people", type=int, default=3, help="minimum direct ancestors (default 3)")
    p_an.add_argument("--data", help="alternate data/ folder")

    p_b = sub.add_parser("build", help="validate and summarize curated houses in data/houses.json")
    p_b.add_argument("--data", help="alternate data/ folder")

    args = ap.parse_args(argv)
    if args.cmd == "analyze":
        return analyze(min_people=args.min_people, data_dir=args.data)
    if args.cmd == "build":
        return build(data_dir=args.data)
    return 1


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

#!/usr/bin/env python3
"""Data quality checks for occupations, duplicate facts, record coverage, biological plausibility, and places.
Called by tools/check.py.

ERRORS (would show nonsense or impossible facts on the website):
  a) `occ` (main occupation shown under the person's name) is not an occupation (e.g. "siblings",
     "catholic", "grave", "widow") or is too long (> 40 chars);
  b) identical fact repeated verbatim in `f`;
  c) abbreviated duplicate of a birth / death / marriage fact (e.g. "× Anna White" next to
     "× 3 Mar 1875 Holice, Anna White");
  f) ancestor with status `doc` has no valid record in `r` (unless `no_record` explains why);
     for `prob` without `r` (and no `no_record`), reported as a WARNING for v0.1.0 compatibility;
  g) biological plausibility: parent younger than 14 or father older than 70 / mother older than 52
     at the child's birth; marriage (`×`) or children before age 14; child born after the mother's
     death or more than 1 year after the father's death.

WARNINGS (review and clean up):
  d) occupation from `occ` starts two or more facts for the same house/place – merge into one;
  e) person has no `occ`, but a fact starts with an occupation used elsewhere in the tree;
  f) ancestor with status `prob` has no record in `r` (and no `no_record`);
  h) birth/death place of a documented ancestor is not in data/places.json.

Standalone: python3 -I tools/fact_checks.py
No network, writes nothing to data/.
"""
import json
import os
import re
import sys

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import data_io  # noqa: E402

ROOT = os.path.abspath(os.path.join(_TOOLS_DIR, ".."))

NOT_OCCUPATION = re.compile(
    r"^(?:"
    r"siblings?|children|child\b|son\b|daughter|brother|sister|father|mother|husband|wife|spouse|"
    r"widow(?:er)?|unmarried|single|catholic|protestant|evangelical|lutheran|reformed|jewish|"
    r"religion|confession|family|grave|buried|burial|died|death|born|birth|bapti[sz]\w*|"
    r"marriage|married|record|register|according|maybe|probably|approx|about|resident\b|"
    r"inhabitant\b|subject\b|serf\b|illiterate|his\b|her\b|their\b|from |in |at |of |"
    r"sourozen|děti|dítě|syn\b|dcera|bratr|sestra|otec|matka|manžel|vdov|svobodn|katolí|"
    r"evangeli|luterán|hrob|pohřb|zemřel|úmrtí|narozen|křest|sňatek|poddan|"
    r"ledig|witwe|katholisch|evangelisch|gestorben|geboren"
    r")",
    re.I,
)

WORDS = re.compile(r"\w+")
HOUSE = re.compile(r"\b(?:in|at|from|of|v|ve|na|z|ze)\s+(\w+)[^,(;]*?(?:no\.|čp\.)\s*(\d+)", re.I)
YEAR = re.compile(r"\b(1[4-9]\d\d|20[0-2]\d)\b")
MONTH = (
    r"(?i:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?![^\W\d_])"
)
BIRTH_HEAD = re.compile(
    rf"^\*\s*(?:(?:~|c\.|about|before|after|approx\.?)\s*)*"
    rf"(?:(?:\d{{1,2}}\.?\s+)?{MONTH}\s*|\d{{1,2}}\.\s*\d{{1,2}}\.\s*)?"
    rf"(1[4-9]\d\d|20[0-2]\d)"
)
Y_HEAD = re.compile(r"^(?:\*\s*)?(?:~|c\.|about|before|after)?\s*(1[4-9]\d\d|20[0-2]\d)")
PLACE_FACT = re.compile(
    rf"^[*†]\s*(?:(?:~|c\.|about|before|after|approx\.?)\s*)*"
    rf"(?:(?:\d{{1,2}}\.?\s+)?{MONTH}\s*|\d{{1,2}}\.\s*\d{{1,2}}\.\s*)?"
    rf"(?:1[4-9]\d\d|20[0-2]\d)\s+(?:\([^)]+\)\s+)?"
    r"([^\W\d_][^\W\d_'-]*(?:\s+(?:nad|pod|u|upon|on|am|an|im|of|de|la|le)\s+[^\W\d_][^\W\d_'-]*|\s+[^\W\d_][^\W\d_'-]*)?)"
)


def _people():
    ns = data_io.load_people(data_dir=os.path.join(ROOT, "data"))
    return ns.get("P", {}), ns.get("SAME", {})


def _birth_year(p):
    for f in p.get("f", []):
        if isinstance(f, str) and f.startswith("*"):
            m = BIRTH_HEAD.match(f)
            if m:
                return int(m.group(1))
    m = Y_HEAD.match((p.get("y") or "").strip())
    return int(m.group(1)) if m else None


def _death_year(p):
    for f in p.get("f", []):
        if isinstance(f, str) and f.startswith("†"):
            m = YEAR.search(f)
            if m:
                return int(m.group(1))
    return None


def check_plausibility(P, SAME):
    """Checks g) biological plausibility and h) unknown places; returns (errors, warnings)."""
    errors, warnings = [], []
    for k, p in sorted(P.items()):
        if not isinstance(k, int) or k in SAME or not (p.get("n") or "").strip():
            continue
        who = f"person {k} ({p.get('n')})"
        b, d = _birth_year(p), _death_year(p)
        child = P.get(k // 2) if k > 1 else None
        cb = _birth_year(child) if child else None
        if b and cb:
            age = cb - b
            if age < 14 or age > (70 if k % 2 == 0 else 52):
                errors.append(
                    f"{who}: would have been {age} years old at the birth of child {child.get('n')} "
                    f"({k // 2}, * {cb}) – wrong identification?"
                )
        if d and cb and (cb > d if k % 2 else cb > d + 1):
            errors.append(
                f"{who}: child {child.get('n')} (* {cb}) born after parent's death († {d}) – wrong identification?"
            )
        if b:
            for f in p.get("f", []):
                if not isinstance(f, str):
                    continue
                fl = f.lower()
                if f.startswith("×") or fl.startswith("children"):
                    cleaned = re.sub(
                        r"\(\s*\*[^)]*\)|\*\s*(?:~|c\.|about\s*)?\d{4}|~\s*\d{4}",
                        "",
                        f,
                        flags=re.I,
                    )
                    years = [int(r) for r in YEAR.findall(cleaned)]
                    if f.startswith("×"):
                        years = years[:1]
                    if years and min(years) - b < 14:
                        errors.append(
                            f"{who}: * {b}, but \"{f[:60]}\" already in {min(years)} "
                            f"(age {min(years) - b}) – wrong identification?"
                        )

    places_path = os.path.join(ROOT, "data", "places.json")
    if os.path.exists(places_path):
        with open(places_path, encoding="utf-8-sig") as f:
            places = json.load(f)
    else:
        places = {}
    rx = []
    for n, e in places.items():
        if not isinstance(e, dict):
            continue
        try:
            rx.append(re.compile(e.get("re") or re.escape(n)))
        except re.error:
            pass
    unknown = {}
    for k, p in sorted(P.items()):
        if not isinstance(k, int) or k in SAME or p.get("st") != "doc":
            continue
        for f in p.get("f", []):
            if not isinstance(f, str):
                continue
            m = PLACE_FACT.match(f)
            if m and m.group(1)[0].isupper() and not any(r.search(f) for r in rx):
                unknown.setdefault(m.group(1), []).append(k)
    for place, ks in sorted(unknown.items()):
        warnings.append(
            f"place \"{place}\" (people {', '.join(map(str, ks[:5]))}) is not in data/places.json – "
            f"verify the reading and add it: tools/places.py add \"{place}\""
        )
    return errors, warnings


def check():
    """Run all fact checks; returns (errors, warnings)."""
    P, SAME = _people()
    errors, warnings = [], []
    known_occ = {
        (p.get("occ") or "").split(" (")[0].split(",")[0].strip().lower()
        for p in P.values()
        if isinstance(p, dict)
    } - {""}

    for k, p in sorted(P.items()):
        if not isinstance(k, int) or k in SAME:
            continue
        who = f"person {k} ({p.get('n')})"
        occ = (p.get("occ") or "").strip()
        facts = [x for x in p.get("f", []) if isinstance(x, str)]

        # a) occ validity
        if occ and (NOT_OCCUPATION.match(occ) or len(occ) > 40):
            errors.append(
                f"{who}: occ \"{occ}\" is not an occupation (or is too long) – fix with tools/person.py {k} occ=..."
            )

        # b) exact duplicate facts & c) abbreviated duplicate of */†/×
        for i, a in enumerate(facts):
            if a in facts[:i]:
                errors.append(f"{who}: duplicate fact: \"{a[:70]}\"")
                continue
            if a[:1] not in "*†×":
                continue
            ta = WORDS.findall(a[1:].lower())
            for b in facts:
                if b is not a and b[:1] == a[:1] and len(b) > len(a) and ta and set(ta) <= set(WORDS.findall(b[1:].lower())):
                    errors.append(
                        f"{who}: abbreviated duplicate \"{a[:50]}\" – already covered by \"{b[:60]}…\"; remove it (f-=)"
                    )
                    break

        # d) occupation repeated in multiple facts for the same house/place
        if occ:
            head = occ.split(" (")[0].split(",")[0].split(" and ")[0].strip().lower()
            same = [x for x in facts if x.lower().startswith(head)]
            bare = any(x.split(" (")[0].strip().lower() == head for x in same)
            houses = [
                (m.group(1).lower()[:5], m.group(2))
                for x in same
                if (m := HOUSE.search(x))
            ]
            if len(head) > 3 and len(same) >= 2 and (bare or len(houses) != len(set(houses))):
                warnings.append(
                    f"{who}: occupation \"{head}\" appears in {len(same)} facts (same house) – "
                    "merge into one fact with all years and sources"
                )
        else:
            # e) missing occ when a fact starts with a known occupation
            for x in facts:
                first = x.split(" (")[0].split(",")[0].strip().lower()
                if x[:1] not in "*†×" and first in known_occ and len(first) > 3:
                    warnings.append(
                        f"{who}: has no occ, but fact \"{x[:50]}\" starts with an occupation – "
                        f"set tools/person.py {k} occ=..."
                    )
                    break

    err2, warn2 = check_plausibility(P, SAME)
    errors += err2
    warnings += warn2

    # f) every doc / prob ancestor must cite at least one valid record (unless no_record is set)
    rec_path = os.path.join(ROOT, "data", "records.json")
    if os.path.exists(rec_path):
        with open(rec_path, encoding="utf-8-sig") as f:
            rec_keys = {z["key"] for z in json.load(f) if isinstance(z, dict) and "key" in z}
    else:
        rec_keys = set()
    for k, p in sorted(P.items()):
        if (
            not isinstance(k, int)
            or k in SAME
            or p.get("st") not in ("doc", "prob")
            or not (p.get("n") or "").strip()
            or p.get("no_record")
        ):
            continue
        if not [r for r in p.get("r", []) if r in rec_keys]:
            msg = (
                f"person {k} ({p.get('n')}): status is '{p.get('st')}', but cites no record in r – "
                f"add the record with tools/write.py link {k} <key>, or set tools/person.py {k} no_record=<reason>"
            )
            if p.get("st") == "doc":
                errors.append(msg)
            else:
                warnings.append(msg)

    return errors, warnings


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    errs, warns = check()
    for x in errs:
        print("ERROR:", x)
    for x in warns:
        print("warning:", x)
    print(f"{len(errs)} errors, {len(warns)} warnings")
    sys.exit(1 if errs else 0)

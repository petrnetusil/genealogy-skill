#!/usr/bin/env python3
"""Additional family checks. tools/check.py reports their results as warnings.

  a) a baptism record (kind B) cited for a child names the parents (2k / 2k+1),
     but the parent does not have it in their `r` – based on `translation` in
     data/transcripts.json; names listed only as godparents, witnesses, midwife,
     or officiating priest (EN/LA/DE/CS) are ignored;
  b) a fact with a year after the person's death (e.g. "farmer 1790" for † 1773) –
     except facts about the burial, widow/widower, children, records, or uncertain dates;
  c) living people in the research log: a person without a death, born after 1925,
     whose name appears in a log row together with a full date of birth (day, month, year) –
     the log goes on the website;
  d) the same ancestor twice: two Kekulé numbers with the same name and birth year,
     not linked in SAME.

Standalone: python3 -I tools/family_checks.py   (prints all warnings)
No network, writes nothing to data/.
"""
import json
import os
import re
import sys
import unicodedata

TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:   # python3 -I does not put the script's folder on sys.path
    sys.path.insert(0, TOOLS)

import data_io  # noqa: E402

try:
    from evidence_check import find_dates  # noqa: E402
except ImportError:
    _FALLBACK_DATE = re.compile(
        r"\b(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\b|\b(\d{1,2})\s+[A-Za-z]{3,9}\.?\s+(\d{4})\b"
    )

    def find_dates(text):
        out = []
        for m in _FALLBACK_DATE.finditer(text or ""):
            if m.group(3):
                out.append((m.start(), m.end(), int(m.group(3)), int(m.group(2)), int(m.group(1))))
            else:
                out.append((m.start(), m.end(), int(m.group(5)), None, int(m.group(4))))
        return out

ROOT = os.path.abspath(os.path.join(TOOLS, ".."))
DATA = os.path.join(ROOT, "data")
YEAR = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-2][0-9])(?!\d)")
UNKNOWN_NAME = re.compile(r"\bunknown\b|\bnot (?:named|recorded|stated)\b", re.I)

# Check a): names appearing after godparent / witness / midwife / priest keywords without a clause break
# (punctuation or parent/child/spouse label) are godparents or witnesses, not parents.
# Multilingual (EN / LA / DE / CS) on ASCII-lowercased text.
GODPARENT_RE = re.compile(
    r"\b(?:"
    r"godparent\w*|godfather\w*|godmother\w*|sponsor\w*|witness\w*|midwife|bapti[sz]\w*|officiat\w*|priest|pastor|minister|curate|chaplain|vicar|"
    r"patrin\w*|compatr\w*|levan\w*|testis|testes|testibus|obstetri\w*|"
    r"paten?|taufpat\w*|gevat\w*|zeug\w*|hebamme\w*|getauft|taufte|pfarrer|kaplan|kooperator|"
    r"kmotr\w*|svedc\w*|svedek|svedk\w*|porodni\s+bab\w*|krtil|pokrtil|oddal|farar\w*"
    r")\b"
)
BREAK_RE = re.compile(
    r"[;.(]|"
    r"\b(?:"
    r"father|mother|parents?|son|daughter|child|husband|wife|spouse|groom|bride|"
    r"pater|patris|mater|matris|fili\w*|parent\w*|uxor\w*|marit\w*|"
    r"vater|mutter|eltern|sohn|tochter|kind|ehemann|ehefrau|gatt\w*|"
    r"otec|matka|syn\w*|dcer\w*|rodic\w*|manzel\w*"
    r")\b"
)

# Optional project-specific verified exclusions: set of (record_key, parent_kekule_int).
# Users may also configure `"not_parent": [["record_key", 12], ...]` in data/website.json.
NOT_PARENT = set()


def only_godparent_or_witness(text, start):
    """Return True if the name at position `start` in ASCII-lowercased `text` sits in a godparent/witness/priest list."""
    prev = text[max(0, start - 150):start]
    hits = list(GODPARENT_RE.finditer(prev))
    return bool(hits) and not BREAK_RE.search(prev[hits[-1].end():])


def ascii_lower(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def year_of(f, symbol):
    for x in f:
        if not isinstance(x, str):
            continue
        x = x.strip()
        if x.startswith(symbol) or (symbol == "†" and x.lower().startswith("(burial)")):
            m = YEAR.search(x)
            if m:
                return int(m.group(1))
    return None


def name_parts(n):
    n = re.sub(r"\(.*?\)", "", n or "").strip()
    return [c for c in re.split(r"[\s,]+", n) if c and c[0].isupper()]


def _not_parent_exclusions():
    ex = set(NOT_PARENT)
    cfg = data_io.jload("website.json", {}, data_dir=DATA)
    if isinstance(cfg, dict) and isinstance(cfg.get("not_parent"), list):
        for item in cfg["not_parent"]:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                ex.add((item[0], item[1]))
    return ex


def warnings():
    ns = data_io.load_people(data_dir=DATA)
    P, SAME = ns.get("P", {}), ns.get("SAME", {})
    rec_path = os.path.join(DATA, "records.json")
    if os.path.exists(rec_path):
        with open(rec_path, encoding="utf-8-sig") as f:
            recs = {z["key"]: z for z in json.load(f) if isinstance(z, dict) and "key" in z}
    else:
        recs = {}
    tr_path = os.path.join(DATA, "transcripts.json")
    if os.path.exists(tr_path):
        with open(tr_path, encoding="utf-8-sig") as f:
            transcripts = json.load(f)
    else:
        transcripts = {}
    exclusions = _not_parent_exclusions()
    out = []

    # a) child's baptism names the parent, the parent does not cite it
    for k, p in P.items():
        if not isinstance(k, int):
            continue
        child_parts = name_parts(p.get("n"))
        child_sig = [ascii_lower(x) for x in (child_parts[:1] + child_parts[-1:])] if child_parts else ["?"]
        for key in p.get("r", []):
            z = recs.get(key)
            if not z or z.get("kind") != "B":
                continue
            tr = transcripts.get(key)
            if not isinstance(tr, dict):
                continue
            text = ascii_lower(tr.get("translation", ""))
            if not text:
                continue
            for r in (2 * k, 2 * k + 1):
                rp = P.get(r)
                if not rp or rp.get("st") == "unk" or key in rp.get("r", []):
                    continue
                if (key, r) in exclusions:
                    continue
                c = name_parts(rp.get("n"))
                if len(c) < 2:
                    continue
                # Same-name parent and child: the baptism in `k`'s `r` is often the baptism of `k`'s own child
                if [ascii_lower(x) for x in (c[:1] + c[-1:])] == child_sig:
                    continue
                given, surname = ascii_lower(c[0]), ascii_lower(c[-1])[:5]
                if len(surname) < 4:
                    continue
                matches = re.finditer(r"\b" + re.escape(given) + r"\w*\s+(?:\w+\s+)?" + re.escape(surname), text)
                if any(not only_godparent_or_witness(text, m.start()) for m in matches):
                    out.append(f"family: baptism \"{key}\" of person {k} names parent {r} ({rp.get('n')}), "
                               "but the parent does not have it in `r`")

    # b) fact with a year after death
    for k, p in P.items():
        f = p.get("f", [])
        d = year_of(f, "†")
        if not d:
            continue
        for x in f:
            if not isinstance(x, str):
                continue
            xs = x.strip()
            if xs[:1] in "†×*" or xs.lower().startswith("(burial)") or re.search(
                    r"widow|surviv|after (?:his|her|their) death|†|buri|\bdied\b|\bsons?\b|daughter|child|"
                    r"grand(?:son|daughter|child)|marri|wedding|bequest|\bwill\b|record|register|\bentry\b|"
                    r"\bstate[sd]\b|according|\bc\.|about|~|\?", xs, re.I):
                continue
            years = [int(y) for y in YEAR.findall(xs)]
            if years and min(years) > d + 1:
                out.append(f"family: person {k} ({p.get('n')}) † {d}, but fact \"{xs[:80]}\" has a later year")

    # c) living people in the log with a full date of birth
    log = os.path.join(DATA, "research_log.md")
    if os.path.exists(log):
        with open(log, encoding="utf-8-sig") as f:
            rows = f.read().split("\n")
    else:
        rows = []
    for k, p in P.items():
        y = p.get("y") or ""
        m = re.match(r"\*\s*(\d{4})$", y.strip())
        if not m or int(m.group(1)) <= 1925:
            continue
        c = name_parts(p.get("n"))
        if len(c) < 2:
            continue
        born = int(m.group(1))
        for i, row in enumerate(rows):
            if c[0] in row and c[-1][:5] in row and any(dd and yy == born for _, _, yy, _, dd in find_dates(row)):
                out.append(f"PRIVACY: research log (row {i + 1}) gives the full date of birth of living person {k} "
                           f"({p.get('n')}) – the log goes on the website; shorten it to the year")
                break

    # d) the same ancestor twice
    same = set(SAME) | set(SAME.values())
    seen = {}
    for k, p in P.items():
        if k in same or p.get("st") == "unk":
            continue
        yv = p.get("y", "") or ""
        b = year_of(p.get("f", []), "*") or (int(YEAR.search(yv).group(1)) if YEAR.search(yv) else None)
        n = ascii_lower(re.sub(r"\(.*?\)", "", p.get("n") or "")).strip()
        if not b or not n or UNKNOWN_NAME.search(n):
            continue
        key = (n, b)
        if key in seen:
            out.append(f"family: people {seen[key]} and {k} have the same name \"{p.get('n')}\" and year {b} – "
                       "is it the same ancestor (SAME)?")
        else:
            seen[key] = k
    return out


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        print(__doc__.strip())
        sys.exit(0)
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    u = warnings()
    for x in u:
        print("warning:", x)
    print(f"{len(u)} warnings")

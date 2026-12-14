#!/usr/bin/env python3
"""Exports the family tree to GEDCOM 5.5.1 (for MyHeritage, Gramps, Ancestry and other genealogy software).

Usage (from the project root, on Windows `python -I -X utf8 tools/ged_export.py …`):
  python3 -I tools/ged_export.py                  -> work/tree.zip (tree.ged + media/ folder with images)
  python3 -I tools/ged_export.py --folder         -> work/tree/ (tree.ged + media/ unpacked directly for
                                                     Family Tree Builder or Gramps; absolute image paths,
                                                     record crops attached to the person and one source per
                                                     record, full-res images from sources/ where available)
  python3 -I tools/ged_export.py --no-images      -> work/tree.ged (text only, no image links)
  … --full-res           also attach full-resolution scans (sources/) in ZIP mode (implied by --folder)
  … --house-in-place     include house number in event PLAC ("Holice no. 112, …") for MyHeritage,
                         which ignores event ADDR; ADDR is still kept for other programs
  … --root <number>      only this person and their ancestors (e.g. --root 3 = mother's side);
                         original Kekulé numbers are preserved; default output work/tree_root3.zip
  … --output <path>      custom output (.zip, .ged with --no-images, folder with --folder; never inside web/)
  … --overwrite          overwrite an existing output (for --folder only replaces tree.ged and media/ –
                         never touches a folder containing other files)
  … --living             include details of living and recently deceased people – only on explicit user request;
                         never upload to a public website
  … --diff <tree.ged>    differential merge with an existing tree: exports only new people (without `ged` link)
                         and anchor people (using the tree's own names/dates) + work/diff_changes.md guide;
                         link existing people first with `ged_import.py <tree.ged> "Root" --ged-id --write`
  … --with-changed       with --diff, also include existing tree people who gained new records or photos

Reads data/people.py (safely via AST), records.json, volumes.json, transcripts.json, places.json,
documents.json, and images from crops/ (sources/).
Living people are exported as "Living person" and people deceased within 30 years as "Protected person"
(with `1 RESN privacy` and no personal details).

Ported (MIT) from sarsonj/rodokmen-skill 0.11.0 + 0.12.1 and rodokmen fixes.
"""
import calendar
import datetime
import json
import os
import re
import shutil
import sys
import unicodedata
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DATA = os.path.join(ROOT, "data")
CROPS = os.path.join(ROOT, "crops")
SOURCES = os.path.join(ROOT, "sources")

if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import data_io   # noqa: E402

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
STATUS = {
    "doc": "documented by a record",
    "prob": "probable",
    "fam": "from the family",
    "mh": "only from an online tree",
    "unk": "unknown",
}
QUAY = {"doc": "3", "prob": "2"}
KIND_EVENT = {"B": "BIRT", "M": "MARR", "D": "DEAT"}
MARKERS = {"*": "BIRT", "†": "DEAT", "×": "MARR"}
PLACEHOLDER_NAMES = (
    "father unknown", "mother unknown", "father not named", "mother not named",
    "unknown father", "unknown mother",
)
SAME_PERSON_PREFIX = "SAME PERSON"

EN_MONTHS = {
    "jan": 0, "january": 0,
    "feb": 1, "february": 1,
    "mar": 2, "march": 2,
    "apr": 3, "april": 3,
    "may": 4,
    "jun": 5, "june": 5,
    "jul": 6, "july": 6,
    "aug": 7, "august": 7,
    "sep": 8, "sept": 8, "september": 8,
    "oct": 9, "october": 9,
    "nov": 10, "november": 10,
    "dec": 11, "december": 11,
}
DATE_TOKEN = re.compile(
    r"^(?:about|abt\.?|approx\.?|around|circa|ca\.?|c\.|≈\S*|~\S*|before|bef\.?|after|aft\.?|"
    r"between|from|and|to|[\d./–-]+\??[,;]?|(?:"
    + "|".join(EN_MONTHS)
    + r")\.?[,;]?)$",
    re.I,
)
NOT_OCCU = (
    "daughter", "son ", "widow", "widower", "brother", "sister", "wife", "husband", "spouse",
    "illegitimate", "married", "m.", "née", "nee", "lived", "resided", "died", "born", "buried",
    "baptised", "baptized", "same person",
)
PROTECT_DEATH_YEARS = 30     # recently deceased (standard 30-year death-record protection)
LIVING_BIRTH_YEARS = 100     # no death recorded and born within 100 years = living
RECENT_YEARS = 100           # notes and death causes exported only for people older than ~100 years
CLOUD = ("Google Drive", "My Drive", "GoogleDrive", "OneDrive", "Dropbox", "iCloud", "Mobile Documents")


# ---------- helpers ----------

def jload(name, default):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_people():
    ns = data_io.load_people(data_dir=DATA)
    for name, default in (("P", {}), ("SIDE", []), ("SAME", {})):
        ns.setdefault(name, default)
    return ns


SIB = 1 << 40   # key for 2nd, 3rd… sibling root proband; Kekulé numbers are much smaller


def xref_id(k):
    """Number inside GEDCOM @I…@ xref: Kekulé number, or 1B, 1C… for sibling root probands."""
    return str(k) if k < SIB else "1" + chr(ord("B") + k - SIB)


def parent_key(k):
    """Key used to find parents (2k, 2k+1): sibling root probands share person 1's parents."""
    return 1 if k >= SIB else k


def expand_children(P):
    """If root person 1 has `children` (sibling probands), expand into separate individuals:
    first child stays as 1, siblings get SIB, SIB+1… inheriting shared fields (except `ged` on siblings)."""
    kids = P[1].get("children")
    if not kids:
        return P
    P = dict(P)
    for i, d in enumerate(kids):
        p = {k: v for k, v in P[1].items() if k != "children" and not (i and k == "ged")}
        p.update(n=d["n"], y=d.get("y", ""), sex=d.get("sex", "M"))
        if d.get("y", "").startswith("*"):
            p["f"] = [d["y"]]
        P[1 if i == 0 else SIB + i - 1] = p
    return P


def placeholder(p):
    return p["n"].lower().startswith(PLACEHOLDER_NAMES) or p["n"] in ("", "?")


def is_portrait(key):
    """Portrait image = document with 'portrait' anywhere in the key (ASCII-folded, case-insensitive) and one person."""
    name = unicodedata.normalize("NFD", os.path.basename(key))
    folded = "".join(c for c in name if not unicodedata.combining(c)).casefold()
    return "portrait" in folded


def year(text):
    m = re.search(r"\d{4}", text or "")
    return int(m.group()) if m else None


def chunks(s, n=240):
    """Split a long line for CONC (GEDCOM 5.5.1 max 255 chars) without splitting on a space."""
    out = []
    while len(s) > n:
        i = n
        while i > n // 2 and (s[i - 1].isspace() or s[i].isspace()):
            i -= 1
        out.append(s[:i])
        s = s[i:]
    return out + [s]


def gtext(level, tag, value):
    out = []
    for k, line in enumerate((value or "").replace("\r", "").split("\n")):
        parts = chunks(line.rstrip())
        head = f"{level} {tag}" if k == 0 else f"{level + 1} CONT"
        out.append(f"{head} {parts[0]}" if parts[0] else head)
        out += [f"{level + 1} CONC {p}" for p in parts[1:]]
    return out


# ---------- dates and places ----------

COUNTRY = re.compile(
    r"(?:Czech Republic|Czechia|Bohemia|Moravia|Silesia|Slovakia|Austria|Österreich|Germany|Deutschland|"
    r"Poland|Polska|Austria-Hungary|Hungary|Belgium|Netherlands|France|England|Scotland|Wales|Ireland|"
    r"United Kingdom|United States|USA|Canada|Switzerland|Italy|Česko|Česká republika)\b",
    re.I,
)
REGION = re.compile(r"\b(?:district|county|region|province|state|parish|okres|kraj|Bezirk|Kreis)\b", re.I)


def _day_ok(d, m, y):
    """Return True if day `d` exists in month `m` of year `y` (handles leap years)."""
    return 1 <= d <= calendar.monthrange(y, m)[1] if y >= 1 else False


def _one_date(t):
    t = t.strip().rstrip(",;")
    # "14 Feb 1890", "14 February 1890", "Feb 1890", "14. Feb. 1890"
    m = re.fullmatch(r"(?:(\d{1,2})\.?\s+)?([A-Za-z]+)\.?\s+(\d{3,4})", t)
    if m and m[2].lower() in EN_MONTHS:
        mon_idx = EN_MONTHS[m[2].lower()]
        mon = MONTHS[mon_idx]
        if not m[1]:
            return f"{mon} {m[3]}"
        return f"{int(m[1])} {mon} {m[3]}" if _day_ok(int(m[1]), mon_idx + 1, int(m[3])) else None
    # "Feb 14, 1890" or "February 14 1890"
    m = re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{3,4})", t)
    if m and m[1].lower() in EN_MONTHS:
        mon_idx = EN_MONTHS[m[1].lower()]
        mon = MONTHS[mon_idx]
        return f"{int(m[2])} {mon} {m[3]}" if _day_ok(int(m[2]), mon_idx + 1, int(m[3])) else None
    # "14. 2. 1890"
    m = re.fullmatch(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{3,4})", t)
    if m and 1 <= int(m[2]) <= 12 and _day_ok(int(m[1]), int(m[2]), int(m[3])):
        return f"{int(m[1])} {MONTHS[int(m[2]) - 1]} {m[3]}"
    # "3/1867", "8. 1945"
    m = re.fullmatch(r"(\d{1,2})\s*[./]\s*(\d{3,4})", t)
    if m and 1 <= int(m[1]) <= 12:
        return f"{MONTHS[int(m[1]) - 1]} {m[2]}"
    if re.fullmatch(r"\d{3,4}", t):
        return t
    return None


def ged_date(text):
    """English/numeric date -> GEDCOM date. Returns `(value, parsed_ok)`; unparseable dates become a phrase `(...)`."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return "", True
    t = re.sub(r"^[≈~]\s*", "about ", t)
    m = re.fullmatch(r"(.+?) ?\?", t)
    if m and _one_date(m[1]):
        return f"ABT {_one_date(m[1])}", True
    m = re.fullmatch(r"(\d{3,4}) ?[–-] ?(\d{3,4})", t)
    if m:
        return f"BET {m[1]} AND {m[2]}", True
    m = re.fullmatch(r"(?i)(?:between|from) (.+?) (?:and|to|–|-) (.+)", t)
    if m and _one_date(m[1]) and _one_date(m[2]):
        return f"BET {_one_date(m[1])} AND {_one_date(m[2])}", True
    low = t.lower()
    for pre, tag in (
        ("about ", "ABT"), ("abt. ", "ABT"), ("abt ", "ABT"), ("approx. ", "ABT"), ("approx ", "ABT"),
        ("around ", "ABT"), ("circa ", "ABT"), ("ca. ", "ABT"), ("ca ", "ABT"), ("c. ", "ABT"),
        ("before ", "BEF"), ("bef. ", "BEF"), ("bef ", "BEF"),
        ("after ", "AFT"), ("aft. ", "AFT"), ("aft ", "AFT"),
    ):
        if low.startswith(pre) and _one_date(t[len(pre):]):
            return f"{tag} {_one_date(t[len(pre):])}", True
    v = _one_date(t)
    if v:
        return v, True
    return "(" + t.replace("(", "").replace(")", "") + ")", False


class Places:
    """Places from places.json (`re` regex) -> PLAC string and coordinates."""

    def __init__(self, places_dict):
        self.items = []
        for name, e in (places_dict or {}).items():
            if not isinstance(e, dict) or e.get("hypothesis"):
                continue
            try:
                rx = re.compile(e.get("re") or re.escape(name))
            except re.error:
                continue
            self.items.append((name, e, rx))

    def find(self, text):
        """Earliest (longest on tie) matching place -> `(name, entry, remaining_text)`."""
        best = None
        for name, e, rx in self.items:
            m = rx.search(text)
            if m and (best is None or (m.start(), -(m.end() - m.start())) < (best[0], -best[1])):
                best = (m.start(), m.end() - m.start(), name, e)
        if not best:
            return None, None, text
        s, e = best[0], best[0] + best[1]
        while s > 0 and text[s - 1].isalnum():
            s -= 1
        while e < len(text) and text[e].isalnum():
            e += 1
        m = re.search(r"(\w+)\s+$", text[:s])
        if m and m[1] in best[2].split():
            s = m.start()
        e += re.match(
            r"(?:\s+(?:(?:on|upon|by|in|at|of|under|near|nad|pod|u|na|an|der|bei|am)\s+)?[A-ZÀ-Ž][a-zà-ž]+)*",
            text[e:],
        ).end()
        return best[2], best[3], re.sub(r"\s+", " ", text[:s] + " " + text[e:]).strip()

    @staticmethod
    def plac(name, e):
        """Full OSM hierarchy (without postal codes) when starting with the place name, else just the name."""
        parts = [p.strip() for p in (e.get("osm") or "").split(",") if p.strip()]
        parts = [p for p in parts if not re.fullmatch(r"\d{3} ?\d{2}|\d{5}", p)]
        return ", ".join(parts) if parts and parts[0] == name else name


def _stems(text):
    """First 4 ASCII lowercase letters of words >= 3 chars (matching check.py)."""
    s = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return {w[:4] for w in re.findall(r"[a-z]{3,}", s)}


PREPOSITIONS = {
    "on", "upon", "by", "in", "at", "of", "under", "near", "over", "the", "and",
    "nad", "pod", "u", "v", "ve", "na", "při", "za", "z", "ze",
    "an", "der", "bei", "im", "am", "ob", "zu", "zum", "zur",
    "de", "du", "la", "le", "les", "sur", "sous",
}


def split_tail(head):
    """'Holice tuberculosis' -> ('Holice', 'tuberculosis'); 'Stratford upon Avon' stays intact."""
    w = head.split()
    c = next((j for j, x in enumerate(w) if x[:1].isupper()), None)
    if c is None:
        return head, ""
    for j in range(c + 1, len(w)):
        if w[j][:1].islower() and (
            w[j].lower() not in PREPOSITIONS
            or (j + 1 < len(w) and w[j + 1][:1].islower())
            or j + 1 == len(w)
        ):
            return " ".join(w[:j]), " ".join(w[j:])
    return head, ""


def parse_fact(fact, places, partner_names=()):
    """Parse `'* 14 Feb 1890 Holice no. 112 (note)'` into a GEDCOM event dict, or None if no symbol."""
    fact = fact.strip()
    tag = MARKERS.get(fact[:1])
    if not tag:
        return None
    tokens = re.sub(r"(\d)\(\?\)", r"\1 (?)", fact[1:]).split()
    i, unsure = 0, False

    def nxt_date(j):
        return j < len(tokens) and DATE_TOKEN.match(tokens[j]) and re.search(r"\d", tokens[j])

    while i < len(tokens) and (
        (DATE_TOKEN.match(tokens[i]) and (tokens[i].lower() not in ("–", "-", "and", "to") or nxt_date(i + 1)))
        or (tokens[i] in ("(?)", "?") and i and nxt_date(i + 1))
    ):
        unsure |= tokens[i] in ("(?)", "?")
        i += 1
        if tokens[i - 1].endswith((",", ";")):
            break
    if i and i < len(tokens) and tokens[i] == "(?)":
        unsure, i = True, i + 1
    date_text = " ".join(t for t in tokens[:i] if t not in ("(?)", "?")).rstrip(",;")
    if i and tokens[i - 1].endswith(";"):
        tokens[i:i] = [";"]
    rest = " ".join(tokens[i:])
    date, ok = ged_date(date_text)
    notes = (["date read uncertainly"] if unsure else []) + [
        n.strip() for n in re.findall(r"\(([^)]*)\)", rest) if n.strip()
    ]
    rest = re.sub(r"\s*\([^)]*\)", "", rest)
    head, comma, extra = (re.split(r"(,|;|\s[–—]\s(?=[a-zà-ž]))", " " + rest, maxsplit=1) + ["", ""])[:3]
    comma = comma.strip()
    segs = [x.strip() for x in extra.split(",")] if comma else []
    hier = []
    ci = next((idx for idx, x in enumerate(segs) if COUNTRY.match(x)), None)
    if ci is not None:
        m = COUNTRY.match(segs[ci])
        hier = segs[:ci] + [m.group().strip()]
        tail_seg = segs[ci][m.end():].strip()
        segs = ([tail_seg] if tail_seg else []) + segs[ci + 1:]
    else:
        while segs and REGION.search(segs[0]):
            hier.append(segs.pop(0))
    extra = ", ".join(segs)
    addr = None
    m = re.search(r"(?<!\w)(?:house\s+no\.|no\.|nr\.|n°|čp\.|č\.\s?p\.)\s*(\d+(?:/\d+)?\w*)", head, re.I)
    if m:
        addr = "no. " + m[1]
        head = head[:m.start()] + " " + head[m.end():]
    partner_found = False
    if tag == "MARR":
        for pn in partner_names:
            if pn and pn in head:
                head = head.replace(pn, " ")
                partner_found = True
        stems = {s for pn in partner_names for s in _stems(re.sub(r"\([^)]*\)", "", pn or ""))}
        words = head.split()
        cut = next(
            (j for j in range(len(words)) if _stems(words[j]) & stems and (j or places.find(words[0])[0] is None)),
            None,
        )
        if cut is not None:
            head, partner_found = " ".join(words[:cut]), True
        head = re.sub(r"(?i)(?:^|\s+)(?:with|to|m\.)(?:\s+(?:with|to))*\s*$", "", head.rstrip())
        if segs and not partner_found:
            j = next((idx for idx, x in enumerate(segs) if _stems(x) & stems), 0)
            extra = ", ".join(segs[:j] + segs[j + 1:])
        notes = [n for n in notes if n.strip() != "?"]
    head = re.sub(r"\s+", " ", head).strip()
    tail, unclear = "", False
    if tag != "MARR":
        notes = ["uncertain reading" if n.strip() == "?" else n for n in notes]
        head, tail = split_tail(head)
    cause = ""
    if tag == "DEAT":
        rx = re.compile(r"(?i)cause:\s*([^,;()]+)")
        for src_name in ("extra", "tail", "notes"):
            vals = notes if src_name == "notes" else [extra if src_name == "extra" else tail]
            for j, v in enumerate(vals):
                m = rx.search(v)
                if m and not cause:
                    cause = m[1].strip()
                    cleaned = re.sub(r"^[\s,;]+|[\s,;]+$", "", v[:m.start()] + v[m.end():])
                    cleaned = re.sub(r"\s*[,;]\s*[,;]\s*", ", ", cleaned)
                    if src_name == "notes":
                        vals[j] = cleaned
                    elif src_name == "extra":
                        extra = cleaned
                    else:
                        tail = cleaned
        notes = [n for n in notes if n]
    if tail:
        notes.append(tail)
    name, entry, left = places.find(head) if head else (None, None, "")
    if name:
        plac = Places.plac(name, entry)
        m = re.match(r"-\s?([A-ZÀ-Ž]\w*)(?=\s|$)", left)
        if m:
            plac, left = f"{m[1]}, {plac}", left[m.end():].strip()
        if left and tag != "MARR" and not re.fullmatch(r"(?i)(?:in|at|from|near|of|to|v|ve|z|ze|na|u)", left):
            notes.append(left)
    else:
        plac, entry = ", ".join([head] + hier) if head else "", None
        if tag == "MARR" and not partner_found and not comma and plac:
            notes.append(head)
            plac, unclear = "", True
        if hier and plac and not plac[:1].isupper():
            plac = ""
        if plac and not plac[:1].isupper():
            notes.append(plac)
            plac = ""
    return dict(
        tag=tag, date=date, date_ok=ok, date_text=date_text, plac=plac, place=entry, addr=addr,
        notes=notes, extra=extra.strip(), cause=cause, unclear=unclear, raw=fact, year=year(date_text),
    )


def coord(v, pos, neg):
    return f"{pos if v >= 0 else neg}{abs(v):.4f}"


# ---------- privacy ----------

def life_years(p, events):
    by = next((e["year"] for e in events if e["tag"] == "BIRT" and e["year"]), None)
    dy = next((e["year"] for e in events if e["tag"] == "DEAT" and e["year"]), None)
    died = any(e["tag"] == "DEAT" for e in events)
    y = (p.get("y") or "").strip()
    head, dash, tail = y.partition("–")
    if y.startswith("†"):
        died, dy = True, dy or year(y)
    elif dash and year(tail) and not re.search(r"\bafter\b", tail, re.I):
        died, dy = True, dy or year(tail)
    if by is None and not y.startswith(("†", "?")) and year(head):
        by = year(head)
    return by, dy, died


def is_protected(p, events, now, est_birth=None):
    """Return True if person is living or died within PROTECT_DEATH_YEARS (30 years)."""
    if (p.get("note") or "").strip().lower().startswith("living"):
        return True
    by, dy, died = life_years(p, events)
    by = by or est_birth
    if died:
        if dy is not None:
            return now - dy < PROTECT_DEATH_YEARS
        return by is not None and now - by < LIVING_BIRTH_YEARS
    if by is None:
        return p.get("st") == "fam"
    return now - by < LIVING_BIRTH_YEARS


def side_protected(n, now):
    """Side relative 'Joseph Smith (1865–1920)': protected if possibly living or recently deceased."""
    ys = [int(x) for x in re.findall(r"\b\d{4}\b", n)]
    if not ys:
        return False
    if len(ys) == 1 and "†" not in n:
        return now - ys[0] < LIVING_BIRTH_YEARS
    return now - ys[-1] < RECENT_YEARS


# ---------- export ----------

class Export:
    def __init__(self, with_images=True, full_res=False, living=False, now=None, root=None, house_in_place=False):
        self.with_images = with_images
        self.full_res = full_res
        self.living = living
        self.root = root
        self.house_in_place = house_in_place
        self.now = now or datetime.date.today().year
        self.media = {}                # path in ZIP/folder -> source file
        self.file_base = None          # with --folder: absolute path prefix (FTB ignores relative FILE)
        self.cutouts_on_person = False
        self._cited = None
        self.personal_photo = False
        self.photo_rin = 500000
        self.prefer_full = False
        self.source_per_record = False
        self.diff_path = None
        self.with_changed = False
        self.warn, self.unparsed, self.unclear, self.missing = [], [], [], set()
        self.maybe_cause = []
        self.stats = dict(
            protected=0, notes_skipped=0, side_skipped=0, docs_skipped=0,
            rec_protected=set(), causes_skipped=0,
        )

    def load(self):
        ns = load_people()
        self.P, self.SAME, self.SIDE = ns["P"], dict(ns["SAME"]), ns["SIDE"]
        if 1 not in self.P:
            sys.exit("The root person (number 1) is missing in data/people.py.")
        self.P = expand_children(self.P)
        self.places = Places(jload("places.json", {}))
        self.recs = {z["key"]: z for z in jload("records.json", []) if isinstance(z, dict) and z.get("key")}
        self.volumes = jload("volumes.json", {})
        self.transcripts = jload("transcripts.json", {})
        self.docs = jload("documents.json", [])
        P, SAME = self.P, self.SAME
        for a, c in list(SAME.items()):
            if c not in P or placeholder(P[c]):
                self.warn.append(f"SAME {a} -> {c}: person {c} is a placeholder or missing, alias skipped")
                del SAME[a]
        self.persons = [k for k in sorted(P) if k not in SAME and not placeholder(P[k])]
        if self.root is not None:
            r = SAME.get(self.root, self.root)
            if r not in P or placeholder(P[r]):
                sys.exit(f"--root {self.root}: person not found in data/people.py (or is a placeholder).")
            self.root = r
            inc = self.subtree(r)
            self.persons = [k for k in self.persons if k in inc]
        self.pset = set(self.persons)
        self.aliases = {}
        for a, c in SAME.items():
            self.aliases.setdefault(c, []).append(a)

    def subtree(self, r):
        """Person `r` and all their ancestors (including SAME aliases pointing into another branch)."""
        def under(k, c):
            d = k.bit_length() - c.bit_length()
            return d >= 0 and (k >> d) == c

        keys = {k for k in self.P if k < SIB} | {k for k in self.SAME if k < SIB}
        inc = {k for k in keys if under(k, r)}
        if 1 in inc:
            inc |= {k for k in self.P if k >= SIB}
        changed = True
        while changed:
            changed = False
            for a, c in self.SAME.items():
                if a in inc and c not in inc:
                    inc |= {k for k in keys if under(k, c)}
                    if 1 in inc:
                        inc |= {k for k in self.P if k >= SIB}
                    changed = True
        return inc

    def canon(self, k):
        k = self.SAME.get(k, k)
        return k if k in self.pset else None

    def sex(self, k):
        if k == 1 or k >= SIB:
            return "F" if self.P[k].get("sex") == "F" else "M"
        return "M" if k % 2 == 0 else "F"

    def partner_names(self, k):
        out = []
        for c in {k ^ 1} | {a ^ 1 for a in self.aliases.get(k, [])}:
            c = self.canon(c)
            if c:
                out.append(self.P[c]["n"])
        return out

    def records_of(self, k):
        rs = list(self.P[k].get("r", []))
        for a in self.aliases.get(k, []):
            rs += self.P.get(a, {}).get("r", [])
        return [r for r in dict.fromkeys(rs) if r in self.recs]

    def rec_year(self, key):
        z = self.recs[key]
        m = re.search(r"_(\d{4})$", key)
        return year(z.get("date")) or (int(m[1]) if m else None)

    def own_birth(self, c):
        """Birth year of person `c` from their own facts (even outside --root), or None."""
        c = self.SAME.get(c, c)
        p = self.P.get(c)
        if not p or placeholder(p):
            return None
        evs = [e for e in (parse_fact(f, self.places) for f in p.get("f", []) if isinstance(f, str)) if e]
        by, dy, _ = life_years(p, evs)
        return by or (dy - 60 if dy else None)

    def prepare(self):
        self.info = {}
        for k in self.persons:
            p = self.P[k]
            facts = [f for f in p.get("f", []) if isinstance(f, str) and not f.startswith(SAME_PERSON_PREFIX)]
            events, free, marr = [], [], []
            for f in facts:
                e = parse_fact(f, self.places, self.partner_names(k))
                if e is None:
                    free.append(f.strip())
                elif e["tag"] == "MARR":
                    marr.append(e)
                else:
                    events.append(e)
                if e is not None and not e["date_ok"]:
                    self.unparsed.append(f"{k} {p['n']}: date \"{e['date_text']}\" in fact \"{f}\"")
                if e is not None and e["unclear"]:
                    self.unclear.append(f"{k} {p['n']}: \"{f}\"")
            by, dy, died = life_years(p, events)
            est = None
            if by is None and dy is None:
                c, gen_step = parent_key(k) >> 1, 1
                while c and est is None:
                    cb = self.own_birth(c)
                    est = cb - 20 * gen_step if cb else None
                    c, gen_step = c >> 1, gen_step + 1
                if est is None and (k < 8 or k >= SIB):
                    est = self.now
            prot = not self.living and is_protected(p, events, self.now, est)
            recent = not self.living and (dy or by or est or 0) > self.now - RECENT_YEARS
            self.info[k] = dict(events=events, free=free, marr=marr, protected=prot, recent=recent, died=died)
            if prot:
                self.stats["protected"] += 1
                self.stats["rec_protected"].update(self.records_of(k))

    def families(self):
        fams = {}
        for k in self.persons:
            kk = parent_key(k)
            fa = self.canon(2 * kk) if (2 * kk in self.P or 2 * kk in self.SAME) else None
            mo = self.canon(2 * kk + 1) if (2 * kk + 1 in self.P or 2 * kk + 1 in self.SAME) else None
            if not fa and not mo:
                continue
            fams.setdefault((fa, mo), []).append(k)
        self.fams = []
        for n, ((fa, mo), kids) in enumerate(sorted(fams.items(), key=lambda x: min(x[1])), 1):
            self.fams.append(dict(id=f"@F{n}@", h=fa, w=mo, c=sorted(set(kids))))
        self.famc, self.fams_of = {}, {}
        for f in self.fams:
            for c in f["c"]:
                self.famc.setdefault(c, []).append(f["id"])
            for x in (f["h"], f["w"]):
                if x:
                    self.fams_of.setdefault(x, []).append(f["id"])

    def marriage(self, f):
        """Marriage event of couple `f`: `×` fact naming partner, preferring the most complete date and place."""
        h, w = f["h"], f["w"]
        if not h or not w:
            return None, []
        cands = []
        for k, other in ((h, w), (w, h)):
            nm = re.sub(r"\([^)]*\)", "", self.P[other]["n"]).replace("?", "").split()
            surname = _stems(nm[-1]) if len(nm) > 1 else set()
            given = _stems(" ".join(nm[:-1] if len(nm) > 1 else nm))
            mine = [(e, _stems(re.sub(r"\([^)]*\)", "", e["raw"][1:]))) for e in self.info[k]["marr"]]
            hit = [e for e, st in mine if st & surname] or [e for e, st in mine if st & given]
            for e in hit:
                e["used"] = True
                cands.append(e)
        if not cands:
            return None, []
        best = max(cands, key=lambda e: (e["date_ok"] and bool(e["date"]), len(e["date"]), bool(e["plac"])))
        if not best["plac"]:
            with_place = [e for e in cands if e["plac"]]
            if with_place:
                best = dict(best, plac=with_place[0]["plac"], place=with_place[0]["place"], addr=with_place[0]["addr"])
        y = best["year"]
        recs = [
            r for r in dict.fromkeys(self.records_of(h) + self.records_of(w))
            if self.recs[r].get("kind") == "M" and y and self.rec_year(r) == y
        ]
        return best, recs

    def match_records(self, k):
        """Attach a record to an event only when kind and year (±1 for birth/death) match."""
        rs = self.records_of(k)
        used, by_event = set(), {}
        for e in self.info[k]["events"]:
            kind = {"BIRT": "B", "DEAT": "D"}[e["tag"]]
            for r in rs:
                ry = self.rec_year(r)
                if r not in used and self.recs[r].get("kind") == kind and e["year"] and ry and abs(ry - e["year"]) <= 1:
                    by_event.setdefault(id(e), []).append(r)
                    used.add(r)
        return by_event, used

    def obje(self, level, key, title, src_dir=None, sub="", prim=False):
        src = os.path.join(src_dir or CROPS, key + ".jpg")
        if self.prefer_full and src_dir is None and os.path.isfile(os.path.join(SOURCES, key + ".jpg")):
            src = os.path.join(SOURCES, key + ".jpg")
        if not self.with_images:
            return []
        if not os.path.isfile(src):
            self.missing.add(os.path.relpath(src, ROOT).replace(os.sep, "/"))
            return []
        path = f"media/{sub}{key}.jpg"
        self.media[path] = src
        file_ref = os.path.join(self.file_base, *path.split("/")) if self.file_base else path
        out = [f"{level} OBJE", f"{level + 1} FILE {file_ref}", f"{level + 2} FORM jpeg"]
        out += gtext(level + 1, "TITL", title)
        if self.personal_photo and not prim:
            self.photo_rin += 1
            out += [f"{level + 1} _PHOTO_RIN MH:P{self.photo_rin}", f"{level + 1} _FILESIZE {os.path.getsize(src)}"]
        if prim:
            out.append(f"{level + 1} _PRIM Y")
            if self.personal_photo:
                self.photo_rin += 2
                parent, cut = self.photo_rin - 1, self.photo_rin
                sz = os.path.getsize(src)
                cpath = f"media/{sub}{key}_personal.jpg"
                self.media[cpath] = src
                cfile = os.path.join(self.file_base, *cpath.split("/")) if self.file_base else cpath
                out += [
                    f"{level + 1} _PRIM_CUTOUT Y",
                    f"{level + 1} _PHOTO_RIN MH:P{parent}",
                    f"{level + 1} _FILESIZE {sz}",
                    f"{level} OBJE",
                    f"{level + 1} FILE {cfile}",
                    f"{level + 2} FORM jpeg",
                ]
                out += gtext(level + 1, "TITL", title)
                out += [
                    f"{level + 1} _PRIM Y",
                    f"{level + 1} _CUTOUT Y",
                    f"{level + 1} _PHOTO_RIN MH:P{cut}",
                    f"{level + 1} _FILESIZE {sz}",
                    f"{level + 1} _PARENTRIN @P{parent}@",
                ]
        return out

    def citation(self, level, key, st, note=""):
        z = self.recs[key]
        out = [f"{level} SOUR {self.sour_id(key)}"]
        page = f"scan {z['image']} – {z.get('title', key)}" if z.get("image") not in (None, "") else z.get("title", key)
        out += gtext(level + 1, "PAGE", page)
        hidden = key in self.stats["rec_protected"] and not self.living
        date, ok = ged_date(z.get("date", ""))
        text = "" if hidden else z.get("summary", "")
        tr = {} if hidden else (self.transcripts.get(key) if isinstance(self.transcripts.get(key), dict) else {})
        if tr.get("orig"):
            text += ("\n\n" if text else "") + "Transcript:\n" + tr["orig"]
        if tr.get("translation"):
            text += ("\n\n" if text else "") + "Translation:\n" + tr["translation"]
        if (date and ok) or text:
            out.append(f"{level + 1} DATA")
            if date and ok:
                out.append(f"{level + 2} DATE {date}")
            if text:
                out += gtext(level + 2, "TEXT", text)
        if not hidden:
            img = self.obje(level + 1, key, z.get("title", key))
            if img and self._cited is not None:
                self._cited.append(key)
            out += img
            if self.full_res and not self.prefer_full and os.path.isfile(os.path.join(SOURCES, key + ".jpg")):
                out += self.obje(level + 1, key, z.get("title", key) + " (full resolution)", SOURCES, "full/")
        if z.get("link"):
            out += gtext(level + 1, "NOTE", "Link to scan: " + z["link"])
        if note:
            out += gtext(level + 1, "NOTE", note)
        if st in QUAY:
            out.append(f"{level + 1} QUAY {QUAY[st]}")
        return out

    def sour_id(self, key):
        z = self.recs[key]
        sv = z.get("volume") or ""
        sk = sv if sv in self.volumes and not self.source_per_record else "record:" + key
        if sk not in self.sources:
            self.sources[sk] = f"@S{len(self.sources) + 1}@"
        return self.sources[sk]

    def event_lines(self, e, recs, st, level=1):
        out = [f"{level} {e['tag']}"]
        if e["date"]:
            out.append(f"{level + 1} DATE {e['date']}")
        if e["plac"]:
            plac = e["plac"]
            if self.house_in_place and e["addr"]:
                place_head, sep, rest = plac.partition(", ")
                plac = f"{place_head} {e['addr']}{sep}{rest}"
            out += gtext(level + 1, "PLAC", plac)
            pl = e.get("place") or {}
            if "lat" in pl and "lon" in pl:
                out += [
                    f"{level + 2} MAP",
                    f"{level + 3} LATI {coord(pl['lat'], 'N', 'S')}",
                    f"{level + 3} LONG {coord(pl['lon'], 'E', 'W')}",
                ]
        if e["addr"]:
            out.append(f"{level + 1} ADDR {e['addr']}")
        return out, recs

    def person_lines(self, k):
        p, inf = self.P[k], self.info[k]
        L = [f"0 @I{xref_id(k)}@ INDI"]
        if self.personal_photo:
            L.append(f"1 RIN MH:I{xref_id(k)}")
        if inf["protected"]:
            L += [
                f"1 NAME {'Protected person' if inf['died'] else 'Living person'}",
                f"1 SEX {self.sex(k)}",
                "1 RESN privacy",
            ]
            L += [f"1 FAMC {x}" for x in self.famc.get(k, [])] + [f"1 FAMS {x}" for x in self.fams_of.get(k, [])]
            return L
        clean = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", "", p["n"]).replace("?", "")).strip()
        parts = clean.split()
        given, surname = " ".join(parts[:-1]), parts[-1] if parts else ""
        if len(parts) == 1:
            given, surname = parts[0], ""
        L += [f"1 NAME {given} /{surname}/".replace("  ", " ")]
        if given:
            L.append(f"2 GIVN {given}")
        if surname:
            L.append(f"2 SURN {surname}")
        st = p.get("st", "unk")
        self._cited = []
        by_event, used = self.match_records(k)
        free_out = []
        for f in inf["free"]:
            m = re.match(r"(?:married|m\.)\s+(\S+)", f, re.I)
            if m:
                L += [f"1 NAME {given} /{m[1]}/", "2 TYPE married"]
                continue
            free_out.append(f)
        L.append(f"1 SEX {self.sex(k)}")
        for e in inf["events"]:
            ev, _ = self.event_lines(e, [], st)
            L += ev
            own = [n for n in e["notes"] if n != "date read uncertainly"]
            if e["tag"] == "DEAT" and (e["extra"] or e["cause"] or own):
                if inf["recent"]:
                    self.stats["causes_skipped"] += 1
                    e["notes"], e["extra"] = [n for n in e["notes"] if n == "date read uncertainly"], ""
                else:
                    if not e["cause"]:
                        self.maybe_cause.append(f"{k} {p['n']}: \"{e['raw']}\"")
                    if e["cause"]:
                        L += gtext(2, "CAUS", e["cause"])
                    if e["extra"]:
                        e["notes"].append(e["extra"])
            elif e["extra"]:
                e["notes"].append(e["extra"])
            for n in e["notes"]:
                L += gtext(2, "NOTE", n)
            for r in by_event.get(id(e), []):
                L += self.citation(2, r, st)
        if p.get("occ"):
            L += gtext(1, "OCCU", str(p["occ"]))
        for f in free_out:
            low = f.lower()
            if len(f) <= 60 and not re.search(r"\d", f) and not low.startswith(NOT_OCCU):
                L += gtext(1, "OCCU", f)
            else:
                L += gtext(1, "NOTE", f)
        for e in inf["marr"]:
            if not e.get("used"):
                L += gtext(1, "NOTE", "Marriage: " + e["raw"].lstrip("× ").strip())
        if st != "doc":
            L += gtext(1, "NOTE", "Data status: " + STATUS.get(st, st))
        if p.get("note"):
            if inf["recent"]:
                self.stats["notes_skipped"] += 1
            else:
                L += gtext(1, "NOTE", p["note"])
        for s in self.SIDE:
            if self.canon(s.get("k")) != k:
                continue
            if not self.living and side_protected(s.get("n", ""), self.now):
                self.stats["side_skipped"] += 1
                continue
            L += gtext(1, "NOTE", "Relative: " + s.get("n", "") + (" – " + s["t"] if s.get("t") else ""))
        marr_recs = {r for f in self.fams for r in f.get("mrecs", []) if k in (f["h"], f["w"])}
        for r in self.records_of(k):
            if r in used or r in marr_recs:
                continue
            kind = self.recs[r].get("kind")
            note = "Person is named in another event's record (e.g. a child's or parent's)." if kind in KIND_EVENT else ""
            L += self.citation(1, r, st, note)
        cited, self._cited = self._cited, None
        if self.cutouts_on_person:
            own_marr = [
                r for f in self.fams if k in (f["h"], f["w"]) for r in f.get("mrecs", [])
                if not (r in self.stats["rec_protected"] and not self.living)
            ]
            for r in dict.fromkeys(cited + own_marr):
                L += self.obje(1, r, self.recs[r].get("title", r))
        L += self.portrait.get(k, [])
        L += self.doc_links.get(k, [])
        L += [f"1 FAMC {x}" for x in self.famc.get(k, [])] + [f"1 FAMS {x}" for x in self.fams_of.get(k, [])]
        return L

    def family_lines(self, f):
        L = [f"0 {f['id']} FAM"]
        if f["h"]:
            L.append(f"1 HUSB @I{xref_id(f['h'])}@")
        if f["w"]:
            L.append(f"1 WIFE @I{xref_id(f['w'])}@")
        L += [f"1 CHIL @I{xref_id(c)}@" for c in f["c"]]
        prot = any(x and self.info[x]["protected"] for x in (f["h"], f["w"]))
        if prot:
            L.append("1 RESN privacy")
        elif f.get("marr"):
            e = f["marr"]
            st = "doc" if all(self.P[x].get("st") == "doc" for x in (f["h"], f["w"])) else "prob"
            ev, _ = self.event_lines(e, [], st)
            L += ev
            for n in e["notes"] + ([e["extra"]] if e["extra"] else []):
                L += gtext(2, "NOTE", n)
            for r in f["mrecs"]:
                L += self.citation(2, r, st)
        return L

    def documents(self):
        """Family photos and documents (documents.json) -> OBJE on people; portrait gets `_PRIM Y`."""
        self.portrait, self.doc_links = {}, {}
        seen = set()
        for d in self.docs:
            if not isinstance(d, dict):
                continue
            key = d.get("img")
            if not key or key in seen:
                continue
            seen.add(key)
            persons = list(dict.fromkeys(c for c in (self.canon(k) for k in d.get("people", [])) if c))
            if not persons:
                continue
            if not self.living and any(self.info[c]["protected"] for c in persons):
                self.stats["docs_skipped"] += 1
                continue
            if is_portrait(key):
                if len(persons) != 1:
                    self.warn.append(f"portrait {key} must have exactly one person – skipped")
                    continue
                if persons[0] in self.portrait:
                    self.warn.append(f"multiple portraits for person {persons[0]} – keeping first, skipping {key}")
                    continue
                lines = self.obje(1, key, d.get("caption", "") or "Portrait", prim=True)
                if lines:
                    self.portrait[persons[0]] = lines
                continue
            for c in persons:
                self.doc_links.setdefault(c, []).extend(self.obje(1, key, d.get("caption", "") or key))

    def sources_lines(self):
        L, repos = [], {}
        for sk, sid in self.sources.items():
            L.append(f"0 {sid} SOUR")
            if sk.startswith("record:"):
                key = sk[len("record:"):]
                z = self.recs[key]
                sv = self.volumes.get(z.get("volume") or "")
                title = z.get("title", key)
                if sv:
                    title += ", " + (sv.get("title") or z["volume"])
                    if z.get("image") not in (None, ""):
                        title += f", scan {z['image']}"
                L += gtext(1, "TITL", title)
                if sv:
                    L += self.volume_lines(sv, repos)
                if self.source_per_record and not (key in self.stats["rec_protected"] and not self.living):
                    L += self.obje(1, key, z.get("title", key))
                continue
            sv = self.volumes[sk]
            L += gtext(1, "TITL", sv.get("title") or sk)
            L += self.volume_lines(sv, repos)
        for name, rid in repos.items():
            L.append(f"0 {rid} REPO")
            L += gtext(1, "NAME", name)
        return L

    def volume_lines(self, sv, repos):
        """Repository (REPO, call number) and volume notes."""
        L = []
        if sv.get("archive"):
            rid = repos.setdefault(sv["archive"], f"@R{len(repos) + 1}@")
            L.append(f"1 REPO {rid}")
            m = re.search(r"sign\.\s*([^,;]+)", sv.get("title", ""), re.I)
            if m and m[1].strip(" .…"):
                L.append(f"2 CALN {m[1].strip()}")
        note = "; ".join(
            x for x in (
                sv.get("description", ""),
                ("portal " + sv["portal"]) if sv.get("portal") else "",
                ("link: " + sv["url"]) if sv.get("url") else "",
            )
            if x
        )
        if note:
            L += gtext(1, "NOTE", note)
        return L

    # --- differential export (--diff <tree.ged>) ---

    def has_new(self, k):
        """Return True if a linked tree person has new records or documents in this project."""
        return bool(self.records_of(k)) or any(
            k in {self.canon(x) for x in d.get("people", [])} for d in self.docs if isinstance(d, dict) and d.get("img")
        )

    def diff_classify(self):
        """Classify people by `ged` link into new, anchors (connected to new people), and changed."""
        import ged_import   # noqa: E402
        self.tree = ged_import.read(self.diff_path)
        self.tree_date = datetime.date.fromtimestamp(os.path.getmtime(self.diff_path))
        self.tree_age_days = (datetime.date.today() - self.tree_date).days
        self.tree_ind = {r["_id"]: r for r in self.tree.values() if r["_type"] == "INDI"}
        in_tree = set()
        for k in self.persons:
            g = self.P[k].get("ged")
            if g and g in self.tree_ind:
                in_tree.add(k)
            elif g:
                self.warn.append(
                    f"person {k} ({self.P[k]['n']}) has ged {g}, which is not in {os.path.basename(self.diff_path)} "
                    "– exporting as new (wrong tree file, or deleted in the tree?)"
                )
        new = set(self.persons) - in_tree
        members = lambda f: [x for x in (f["h"], f["w"], *f["c"]) if x]
        fams = [f for f in self.fams if any(m in new for m in members(f))]
        anchors = {m for f in fams for m in members(f) if m in in_tree}
        changed = {k for k in in_tree - anchors if self.has_new(k)}
        sel = new | anchors | (changed if self.with_changed else set())
        self.persons = [k for k in self.persons if k in sel]
        self.fams = fams
        self.famc, self.fams_of = {}, {}
        for f in self.fams:
            for c in f["c"]:
                self.famc.setdefault(c, []).append(f["id"])
            for x in (f["h"], f["w"]):
                if x:
                    self.fams_of.setdefault(x, []).append(f["id"])
        occupied = {}
        for k in new:
            c = self.canon(parent_key(k) // 2) if k > 1 else None
            if c in in_tree:
                fa, mo = ged_import.parents(self.tree_ind[self.P[c]["ged"]], self.tree)
                there = fa if parent_key(k) % 2 == 0 else mo
                if there:
                    occupied[k] = there
        linked = {self.P[k].get("ged") for k in in_tree}
        similar = {}

        def tyear(ind, tags):
            return next(
                (ged_import.year(d) for t, d, pl, x in ged_import.events(ind, self.tree) if t in tags and ged_import.year(d)),
                None,
            )

        for k in new:
            ev = self.info[k]["events"]
            nb = next((e["year"] for e in ev if e["tag"] == "BIRT" and e.get("year")), None)
            nd = next((e["year"] for e in ev if e["tag"] == "DEAT" and e.get("year")), None)
            married = [
                m for f in self.P[k].get("f", [])
                for m in re.findall(r"(?:married|m\.)\s+(\S+)", str(f), re.I)
            ]
            one_word = len(ged_import.tokens(self.P[k]["n"])) < 2
            hits, occ = [], occupied.get(k)
            for gid, ind in self.tree_ind.items():
                if gid in linked or (occ and gid == occ["_id"]):
                    continue
                if not ged_import.same_name(self.P[k]["n"], ged_import.name(ind), married):
                    continue
                sx = ged_import.first(ind, "SEX")
                if sx in ("M", "F") and sx != self.sex(k):
                    continue
                tb, td = tyear(ind, ("BIRT", "CHR")), tyear(ind, ("DEAT", "BURI"))
                if (
                    (nb and tb and abs(nb - tb) > 2)
                    or (nd and td and abs(nd - td) > 2)
                    or (nd and tb and tb > nd)
                    or (nb and td and td < nb)
                ):
                    continue
                if one_word and not ((nb and tb) or (nd and td)):
                    continue
                hits.append(ind)
            if hits:
                similar[k] = hits
        self.diff = dict(
            new=sorted(new), anchors=sorted(anchors), changed=sorted(changed),
            in_tree=in_tree, occupied=occupied, similar=similar,
        )
        self.stats["protected"] = sum(1 for k in sel if self.info[k]["protected"])

    def tree_name_lines(self, ind):
        L = []
        for n in self.tree_sub(ind, "NAME")[:1]:
            L.append(f"1 NAME {n['val'].strip()}")
            L += [f"2 {s['tag']} {s['val'].strip()}" for s in n["_sub"] if s["tag"] in ("GIVN", "SURN", "_MARNM")]
        return L

    @staticmethod
    def tree_sub(node, tag):
        return [n for n in node["_sub"] if n["tag"] == tag]

    def anchor_lines(self, k):
        """Anchor: existing tree person with the tree's own name/dates so duplicate-merge matches cleanly."""
        ind = self.tree_ind[self.P[k]["ged"]]
        L = [f"0 @I{xref_id(k)}@ INDI"]
        if self.personal_photo:
            L.append(f"1 RIN MH:I{xref_id(k)}")
        L += self.tree_name_lines(ind) or [f"1 NAME {self.P[k]['n']}"]
        sx = [n["val"].strip() for n in self.tree_sub(ind, "SEX")]
        L.append(f"1 SEX {sx[0] if sx else self.sex(k)}")
        for tag in ("BIRT", "DEAT"):
            for e in self.tree_sub(ind, tag)[:1]:
                L.append(f"1 {tag}" + (f" {e['val'].strip()}" if e["val"].strip() else ""))
                L += [f"2 {s['tag']} {s['val'].strip()}" for s in e["_sub"] if s["tag"] in ("DATE", "PLAC")]
        L += gtext(
            1, "NOTE",
            f"ANCHOR for merging: this person is already in the tree ({self.P[k]['ged']}). After import, merge with "
            "the original (Tools → Check for Duplicates, or Person → Merge People).",
        )
        L += [f"1 FAMC {x}" for x in self.famc.get(k, [])] + [f"1 FAMS {x}" for x in self.fams_of.get(k, [])]
        return L

    def changed_lines(self, k):
        L = self.person_lines(k)
        ind = self.tree_ind[self.P[k]["ged"]]
        if not self.info[k]["protected"] and self.tree_name_lines(ind):
            i = next(i for i, l in enumerate(L) if l.startswith("1 NAME "))
            j = i + 1
            while j < len(L) and L[j].startswith(("2 GIVN", "2 SURN")):
                j += 1
            L[i:j] = self.tree_name_lines(ind)
        note = gtext(
            1, "NOTE",
            f"CHANGE for merging: person is already in the tree ({self.P[k]['ged']}); merge with original "
            "(Check for Duplicates) to bring over new records and images.",
        )
        at = next((i for i, l in enumerate(L) if l.startswith(("1 FAMC", "1 FAMS"))), len(L))
        return L[:at] + note + L[at:]

    def diff_report(self, ged_out):
        d, tree_name = self.diff, os.path.basename(self.diff_path)

        def tname(k):
            ind = self.tree_ind[self.P[k]["ged"]]
            n = next((x for x in self.tree_sub(ind, "NAME")), None)
            nm = re.sub(r"\s+", " ", n["val"].replace("/", " ")).strip() if n else self.P[k]["n"]
            mar = next((s["val"].strip() for s in (n["_sub"] if n else []) if s["tag"] == "_MARNM"), "")
            return nm + (f" ({mar})" if mar else "")

        def life(k):
            return self.P[k].get("y") or "?"

        order = {k: i for i, k in enumerate(self.persons, 1)}
        fid = lambda k: order.get(k, "?")
        tid = lambda g: re.sub(r"\D", "", g) or g

        def oname(ind):
            n = next((x for x in self.tree_sub(ind, "NAME")), None)
            by = next((year(s["val"]) for e in self.tree_sub(ind, "BIRT") for s in e["_sub"] if s["tag"] == "DATE"), None)
            return (re.sub(r"\s+", " ", n["val"].replace("/", " ")).strip() if n else "?") + (f" (* {by})" if by else "")

        def rel(k):
            out = []
            for f in self.fams:
                if k in (f["h"], f["w"]):
                    out += [f"parent of {self.P[c]['n']} ({xref_id(c)})" for c in f["c"]]
                if k in f["c"]:
                    out += [f"child of {self.P[x]['n']} ({xref_id(x)})" for x in (f["h"], f["w"]) if x]
            return "; ".join(dict.fromkeys(out))

        def conflicts(k):
            ind, out = self.tree_ind[self.P[k]["ged"]], []
            for tag, label in (("BIRT", "birth"), ("DEAT", "death")):
                ty = next((year(s["val"]) for e in self.tree_sub(ind, tag) for s in e["_sub"] if s["tag"] == "DATE"), None)
                oy = next((e["year"] for e in self.info[k]["events"] if e["tag"] == tag and e.get("year")), None)
                if ty and oy and ty != oy:
                    out.append(
                        f"{label}: tree {ty} vs project {oy}"
                        + (" (documented)" if self.P[k].get("st") == "doc" else "")
                    )
            return out

        anchors = [k for k in d["anchors"] if k in self.persons]
        L = [
            f"# Changes for tree merge – {datetime.date.today():%Y-%m-%d}", "",
            f"Original tree: `{tree_name}` (downloaded {self.tree_date:%Y-%m-%d}). Import file: `{ged_out}`.", "",
            *(["**WARNING: the original tree is more than a week old** – people added since then are not visible here "
               "and merging could create duplicates. Export a fresh GEDCOM and rerun.", ""] if self.tree_age_days > 7 else []),
            "Steps in Family Tree Builder (on a project synced with MyHeritage; back up first via File → Backup):",
            "1. File → Import GEDCOM → this file → **Merge into project**; then restart FTB so photos appear.",
            "2. Merge the anchors (Section 1): imported people receive IDs in file order (1, 2, 3…), while originals "
            "keep tree IDs. Tools → **Check for Duplicates** (sensitivity ~40%) finds most anchors; merge **only pairs "
            "listed in Section 1** and merge any remaining anchors manually.",
            "3. Review the newly added ancestors (attached to the anchors), then **Sync**.",
            "4. Export a fresh GEDCOM into `documents/` and run "
            "`ged_import.py <new_tree.ged> \"Root person\" --ged-id --write` so new people are linked for next time.",
            "", f"## 1. Anchors – merge with original ({len(anchors)})", "",
        ]
        if not anchors:
            L.append("None – new people do not connect to anyone already in the tree.")
        for k in anchors:
            novi = sorted({
                m for f in self.fams if k in (f["h"], f["w"], *f["c"])
                for m in (f["h"], f["w"], *f["c"]) if m and m in d["new"]
            })
            L.append(
                f"- **{self.P[k]['n']}** ({life(k)}): merge **ID {fid(k)} × ID {tid(self.P[k]['ged'])}** "
                f"({tname(k)} in tree); attaching: {', '.join(self.P[m]['n'] for m in novi)}"
            )
            others = [
                f"{'father' if m % 2 == 0 else 'mother'} {oname(d['occupied'][m])} ({d['occupied'][m]['_id']})"
                for m in novi if m in d["occupied"] and m // 2 == k
            ]
            if others:
                L.append(
                    f"  - **WARNING: the tree already has {' and '.join(others)}** – merging would create two sets of "
                    "parents. Decide using Section 2 below (different ancestor -> disconnect/delete the old parent; "
                    "same person -> link via `write.py ged` and rerun)."
                )
        L += ["", f"## 2. New people ({len(d['new'])})", ""]
        for k in d["new"]:
            L.append(f"- {k} **{self.P[k]['n']}** ({life(k)}), import ID {fid(k)}" + (f" – {rel(k)}" if rel(k) else ""))
            for o in d["similar"].get(k, []):
                L.append(
                    f"  - **Possibly already elsewhere in the tree: {oname(o)} (ID {tid(o['_id'])}).** Same person? "
                    f"Run `write.py ged {k} {o['_id']}` and rerun export; different person -> do **not** merge "
                    f"ID {fid(k)} × {tid(o['_id'])}."
                )
            if k in d["occupied"]:
                o = d["occupied"][k]
                L.append(
                    f"  - **Tree already has {oname(o)} ({o['_id']}) in this slot.** Different person -> choose which "
                    f"to keep in FTB; same person -> run `write.py ged {k} {o['_id']}` and rerun."
                )
        ch = list(d["changed"])
        L += [
            "", f"## 3. People in tree with new project data ({len(ch)})"
            + (" – included in file, merge in Check for Duplicates" if self.with_changed
               else " – not in file (update manually, or rerun with --with-changed)"),
            "",
        ]
        for k in ch:
            bits = []
            recs = self.records_of(k)
            if recs:
                bits.append("records: " + "; ".join(f"{self.recs[r].get('title', r)}" for r in recs))
            docs = [
                d_.get("caption") or d_["img"]
                for d_ in self.docs
                if isinstance(d_, dict) and d_.get("img") and k in {self.canon(x) for x in d_.get("people", [])}
            ]
            if docs:
                bits.append(f"images: {len(docs)}")
            bits += conflicts(k)
            L.append(f"- {k} **{self.P[k]['n']}** ({life(k)}) = {tname(k)} ({self.P[k]['ged']}): " + " | ".join(bits))
        diffs = [(k, c) for k in sorted(d["in_tree"]) if k not in ch for c in conflicts(k)]
        if diffs:
            L += ["", "## 4. Date discrepancies on other linked people", ""]
            L += [f"- {k} {self.P[k]['n']}: {c}" for k, c in diffs]
        return "\n".join(L) + "\n"

    def build(self):
        self.load()
        self.prepare()
        self.families()
        if self.diff_path:
            self.diff_classify()
        self.sources = {}
        for f in self.fams:
            e, recs = self.marriage(f)
            if any(x and self.info[x]["protected"] for x in (f["h"], f["w"])):
                e, recs = None, []
            f["marr"], f["mrecs"] = e, recs if e else []
        self.documents()
        version = ""
        vf = os.path.join(ROOT, ".skill_version")
        if os.path.isfile(vf):
            with open(vf, encoding="utf-8") as fh:
                version = fh.read().strip()
        today = datetime.date.today()
        L = ["0 HEAD", "1 SOUR GENEALOGY", "2 NAME Genealogy (skill for Claude Code)"]
        if version:
            L.append(f"2 VERS {version}")
        L += [
            f"1 DATE {today.day} {MONTHS[today.month - 1]} {today.year}",
            "1 SUBM @U1@",
            "1 GEDC",
            "2 VERS 5.5.1",
            "2 FORM LINEAGE-LINKED",
            "1 CHAR UTF-8",
            "1 LANG English",
            "0 @U1@ SUBM",
            "1 NAME Genealogy",
        ]
        for k in self.persons:
            if self.diff_path and k in self.diff["in_tree"]:
                anchor_only = k in self.diff["anchors"] and not (self.with_changed and self.has_new(k))
                L += self.anchor_lines(k) if anchor_only else self.changed_lines(k)
            else:
                L += self.person_lines(k)
        for f in self.fams:
            L += self.family_lines(f)
        L += self.sources_lines()
        L.append("0 TRLR")
        return "\n".join(L) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    known = {
        "--no-images", "--full-res", "--living", "--output", "--root", "--overwrite",
        "--folder", "--house-in-place", "--diff", "--with-changed",
    }
    out, root = None, None
    if "--output" in argv:
        i = argv.index("--output")
        if i + 1 >= len(argv):
            sys.exit("--output requires a file or folder path.")
        out = argv[i + 1]
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 >= len(argv) or not argv[i + 1].isdigit() or int(argv[i + 1]) < 1:
            sys.exit("--root requires a person number from data/people.py (e.g. --root 3).")
        root = int(argv[i + 1])
    diff = None
    if "--diff" in argv:
        i = argv.index("--diff")
        if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
            sys.exit("--diff requires an existing GEDCOM file, e.g. --diff documents/tree.ged.")
        diff = os.path.abspath(argv[i + 1])
        if not os.path.isfile(diff):
            sys.exit(f"--diff: file {argv[i + 1]} does not exist.")
    elif "--with-changed" in argv:
        sys.exit("--with-changed requires --diff <tree.ged>.")
    bad = [a for a in argv if a.startswith("--") and a not in known]
    if bad:
        sys.exit(f"Unknown option {bad[0]}. Run with --help for usage.")
    folder = "--folder" in argv
    if folder and "--no-images" in argv:
        sys.exit("--folder and --no-images cannot be combined: use --no-images for a standalone .ged file.")
    ex = Export(
        with_images="--no-images" not in argv,
        full_res="--full-res" in argv,
        living="--living" in argv,
        root=root,
        house_in_place="--house-in-place" in argv,
    )
    if diff:
        ex.diff_path, ex.with_changed = diff, "--with-changed" in argv
        if not any(p.get("ged") for p in load_people()["P"].values() if isinstance(p, dict)):
            sys.exit(
                "--diff: no person in data/people.py has a `ged` link. First run:\n"
                "  python3 -I tools/ged_import.py <tree.ged> \"Root person\" --ged-id --write"
            )
    ext = "" if folder else (".zip" if ex.with_images else ".ged")
    if out is None:
        out = os.path.join(ROOT, "work", ("diff" if diff else "tree") + (f"_root{root}" if root else "") + ext)
    out = os.path.abspath(out)
    if folder and out.lower().endswith((".zip", ".ged")):
        sys.exit(f"--output {out}: with --folder, output must be a folder path (not .zip/.ged).")
    if not folder and not out.lower().endswith(ext):
        why = (
            "with images output is a .zip; use --no-images for a .ged or --folder for an unpacked folder"
            if ex.with_images
            else "--no-images writes a standalone .ged file"
        )
        sys.exit(f"--output {out}: file must end with {ext} ({why}).")
    web = os.path.abspath(os.path.join(ROOT, "web"))
    if os.path.normcase(out + os.sep).startswith(os.path.normcase(web + os.sep)):
        sys.exit(f"Output {out} is inside web/ – it would be published with the website. Choose another path (default: work/).")
    if folder:
        if os.path.exists(out) and not os.path.isdir(out):
            sys.exit(f"{out} is a file, not a folder. Choose another path with --output.")
        taken = os.path.isdir(out) and os.listdir(out)
        if taken and "--overwrite" not in argv:
            sys.exit(f"Folder {out} already exists and is not empty. Use --overwrite (only replaces tree.ged and media/) "
                     "or choose another path with --output.")
        if taken and set(os.listdir(out)) - {"tree.ged", "media"}:
            sys.exit(f"Folder {out} contains other files besides a previous export – refusing to overwrite. "
                     "Choose another folder with --output.")
    elif os.path.exists(out) and "--overwrite" not in argv:
        sys.exit(f"File {out} already exists. Use --overwrite or choose another path with --output.")
    if folder:
        ex.file_base, ex.cutouts_on_person, ex.source_per_record, ex.prefer_full = out, True, True, True
        ex.personal_photo = True
    report = (out if folder else os.path.splitext(out)[0]) + "_changes.md" if diff else None
    if report and os.path.exists(report) and "--overwrite" not in argv:
        sys.exit(f"Change report {report} already exists. Use --overwrite to replace both.")
    ged = ex.build()
    os.makedirs(out if folder else os.path.dirname(out), exist_ok=True)
    if folder:
        media = os.path.join(out, "media")
        if os.path.isdir(media):
            shutil.rmtree(media)
        # UTF-8 with BOM + CRLF matches MyHeritage/FTB so non-ASCII absolute paths load reliably
        data_io.atomic_write_bytes(
            os.path.join(out, "tree.ged"),
            ("\ufeff" + ged.replace("\n", "\r\n")).encode("utf-8"),
            lock=False,
        )
        for path, src in sorted(ex.media.items()):
            dst = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
    elif ex.with_images:
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("tree.ged", ged.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
            for path, src in sorted(ex.media.items()):
                z.write(src, path, compress_type=zipfile.ZIP_STORED)
    else:
        data_io.atomic_write_text(out, ged, encoding="utf-8", newline="\n", lock=False)
    if report:
        data_io.atomic_write_text(
            report,
            ex.diff_report(os.path.join(out, "tree.ged") if folder else out),
            encoding="utf-8",
            newline="\n",
            lock=False,
        )
    st = ex.stats
    n_rec = sum(1 for line in ged.splitlines() if re.match(r"\d+ SOUR @S", line))
    print(f"GEDCOM: {out}")
    if ex.root is not None:
        print(f"  only person #{ex.root} ({ex.P[ex.root]['n']}) and their ancestors")
    if diff:
        dd = ex.diff
        print(
            f"  DIFF against {os.path.basename(diff)}: {len(dd['new'])} new people, "
            f"{sum(1 for k in dd['anchors'] if k in ex.persons)} anchors to merge, "
            f"{len(dd['changed'])} tree people with new data "
            + ("(included)" if ex.with_changed else "(report only; pass --with-changed to include)")
        )
        print(f"  Changes report and merge guide: {report}")
        if ex.tree_age_days > 7:
            print(
                f"  WARNING: {os.path.basename(diff)} is from {ex.tree_date:%Y-%m-%d} ({ex.tree_age_days} days old) – "
                "export a fresh GEDCOM and re-run `--ged-id --write` to avoid duplicates."
            )
        if dd["similar"]:
            print(
                f"  WARNING: {len(dd['similar'])} new people may already exist elsewhere in the tree: "
                f"{', '.join(map(str, sorted(dd['similar'])))} – check the report."
            )
        if dd["occupied"]:
            print(
                f"  WARNING: {len(dd['occupied'])} new people occupy a parent slot already filled in the tree: "
                f"{', '.join(map(str, sorted(dd['occupied'])))} – review the report before importing."
            )
    print(
        f"  {len(ex.persons)} people, {len(ex.fams)} families, {len(ex.sources)} sources "
        f"({'records' if ex.source_per_record else 'volumes'}), {n_rec} citations, {len(ex.media)} images"
    )
    if folder:
        print(
            f"  Next steps: in Family Tree Builder import {os.path.join(out, 'tree.ged')}, restart FTB so photos appear, "
            "then Sync. In Gramps import the same .ged. Paths are absolute – do not move the folder before importing."
        )
    elif ex.with_images:
        print(
            "  Next steps: unpack the ZIP (tree.ged next to media/), or export directly with --folder for FTB/Gramps."
        )
    if ex.living:
        print("  WARNING: includes living and recently deceased people (--living) – never upload to a public website.")
        cloud = next((c for c in CLOUD if c.lower() in out.lower()), None)
        print(
            "  Output path is "
            + (f"inside a cloud-synced folder ({cloud}) – " if cloud else "in the project folder; if cloud-synced, ")
            + "the cloud provider will receive it too. Delete the export once imported."
        )
    else:
        print(
            f"  protected (living / died within {PROTECT_DEATH_YEARS} years): {st['protected']} people as "
            f"\"Living / Protected person\"; skipped notes {st['notes_skipped']}, causes {st['causes_skipped']}, "
            f"side relatives {st['side_skipped']}, documents {st['docs_skipped']}"
        )
        shared = sorted(
            r for r in st["rec_protected"]
            if any(r in ex.records_of(k) for k in ex.persons if not ex.info[k]["protected"])
        )
        if shared:
            print("  Records also referencing a protected person (exported without image or transcript) – review:")
            for r in shared:
                print("    -", r)
    for w in dict.fromkeys(ex.warn):
        print("  WARNING:", w)
    if ex.missing:
        miss = sorted(ex.missing)
        print(
            f"  Missing {len(miss)} images (exported without image), e.g.: "
            + ", ".join(miss[:5]) + (" …" if len(miss) > 5 else "")
        )
    if ex.unparsed:
        print("  Dates that could not be parsed (exported as GEDCOM phrase in parentheses):")
        for u in ex.unparsed:
            print("    -", u)
    if ex.maybe_cause:
        print(
            f"  Death facts with a complement/note but no `cause:` label ({len(ex.maybe_cause)}) – exported as NOTE. "
            "If it states a cause of death, mark it as `† date place, cause: …` in data/people.py:"
        )
        for u in ex.maybe_cause:
            print("    -", u)
    if ex.unclear:
        print(
            "  Marriages without a parsed place (place not in places.json and missing comma before spouse). "
            "Format as `× date place, spouse` in data/people.py:"
        )
        for u in ex.unclear:
            print("    -", u)


if __name__ == "__main__":
    main()

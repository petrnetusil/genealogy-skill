#!/usr/bin/env python3
"""Exports the family-tree data (data/*) into the website in web/.

Reads data/people.py, data/records.json, data/volumes.json, data/transcripts.json, data/highlights.json,
data/places.json, data/website.json, data/documents.json, data/memories.json, data/lines.json, optional
v0.2.0 datasets (data/houses.json, data/villages/*.json, data/signatures.json, data/customs.md,
data/family_questions.json, data/slugs.json) and the markdown notes.
Writes web/src/data/site.json, web/src/generated/*, web/public/{img,full}, web/public/fan-preview.svg,
web/public/login.html, web/nginx.conf, web/apache.htaccess, web/netlify/edge-functions/gate.js,
web/cloudflare/worker.js and web/wrangler.jsonc.

Run from web/ with `npm run data` (or directly `python3 -I tools/export_web.py`, on Windows `python -I -X utf8 …`).
  --deploy   refuse to export without a gate answer (website.json "gate.answer"), unless "gate.open": true;
             also freezes person URLs into data/slugs.json and records redirects for renamed slugs

Selected features adapted (MIT) from:
- arcao/rodokmen-skill PR #239 (ancestor signatures)
- mpeterka/rodokmen-skill commit e091148 (copying /img/<key>.jpg referenced in markdown texts)
- vzoha/dejiny-domu-skill v0.16–v0.18 (map extent overlap validation and SOF JPEG dimensions)
"""
import ctypes
import glob
import hashlib
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor

if sys.platform == "darwin":
    _libc = ctypes.CDLL(None, use_errno=True)
    _clonefile = _libc.clonefile
    _clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
else:
    _clonefile = None

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
_DEFAULT_ROOT = ROOT
DATA = os.path.join(ROOT, "data")
WEB = os.path.join(ROOT, "web")
CROPS = os.path.join(ROOT, "crops")        # crops of records and documents (about 1800 px) – shown on the website
SOURCES = os.path.join(ROOT, "sources")    # the same crops in full resolution (click-through, served at /full/)

if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import data_io   # noqa: E402 – atomic writes and file locks
import kekule as ke   # noqa: E402 – line generation and colors derived dynamically from LINES
from validate import (   # noqa: E402 – friendly syntax errors, SOF JPEG dims, map overlap checks
    jpeg_dimensions,
    load_json,
    load_py,
    maps_overlap_error,
    norm_answer,
    slugify,
)

STATUS = {
    "doc": "documented by a record",
    "prob": "probable",
    "fam": "from the family",
    "mh": "only from an online tree",
    "unk": "unknown",
}
KINDS = {
    "B": "Baptism/Birth",
    "M": "Marriage",
    "D": "Death/Burial",
    "I": "Index",
    "C": "Census",
    "U": "Urbarium / Land register",
    "O": "Other",
}
# Names of placeholder people (an unnamed parent, e.g. the father of an illegitimate child) – same list as in check.py
PLACEHOLDER_NAMES = (
    "father unknown", "mother unknown", "father not named", "mother not named",
    "unknown father", "unknown mother",
)
SAME_PERSON_PREFIX = "SAME PERSON"   # a fact "SAME PERSON as no. 12 …" in people.py is not shown on the website
GATE_SALT = "genealogy"              # default; the real salt is read from web/login.template.html

# Clauses after these keywords belong to witnesses, godparents, or officiants – not to the ancestor's own place.
_OTHER_PEOPLE_RE = re.compile(
    r"(?:^|[;,]\s*|\(\s*)(?:witness(?:es)?|godparent(?:s)?|godfather|godmother|sponsor(?:s)?|"
    r"officiant|officiated|bapti[sz]ed\s+by|buried\s+by|married\s+by)\b",
    re.I,
)


def person_places_text(facts):
    """Return only parts of facts describing the ancestor (excluding witness/godparent places)."""
    return " ".join(_OTHER_PEOPLE_RE.split(f, maxsplit=1)[0] for f in facts if isinstance(f, str))


_UNCERTAIN_ALL_RE = re.compile(r"uncertain|candidate|unconfirmed|tentative", re.I)
_UNCERTAIN_PLACE_RE = re.compile(
    r"[^\W\d]\s*\(\?\)|[^\W\d]\?|\b(?:perhaps|possibly|probably|maybe|approx\.?|about|around|circa|ca\.?|c\.)\b|~\s*1\d\d\d",
    re.I,
)


def birthplace_uncertain(fact):
    """Return True when a birth fact has an uncertain birthplace: 'uncertain'/'candidate' anywhere,
    confidence < 80%, or uncertainty in the date/place head before the first comma."""
    if _UNCERTAIN_ALL_RE.search(fact):
        return True
    if any(int(x) < 80 for x in re.findall(r"(\d{1,2})\s*%", fact)):
        return True
    no_pct = re.sub(r"[~(]*\s*\d{1,3}\s*%\)?", "", fact)
    return bool(_UNCERTAIN_PLACE_RE.search(no_pct.split(",")[0]))


def first_place(text, places_rx):
    """Earliest place from places.json mentioned in `text` (longest match wins on ties)."""
    best = None
    for name, rx in places_rx:
        m = rx.search(text)
        if m and (best is None or (m.start(), -len(m.group(0))) < best[0]):
            best = ((m.start(), -len(m.group(0))), name)
    return best[1] if best else None


def place_on_map(facts, places_rx, male=False):
    """Single documented place for an ancestor on the map: birthplace ('*') first; without it,
    only what is documented — residence/marriage (men: residence before marriage since weddings
    were usually in the bride's parish; women: marriage before residence) or death ('†').
    Returns (place_name, basis) where basis is 'birth', 'birth_uncertain', 'marriage', 'residence',
    or 'death', or (None, None) when no place is documented. Never guesses from children or witnesses."""
    clean = [person_places_text([f]).strip() for f in facts if isinstance(f, str)]

    def _yr(f):
        m = re.search(r"\b(1[4-9]\d\d|20\d\d)\b", f)
        return int(m.group(1)) if m else 9999

    residence = sorted((f for f in clean if not f.startswith(("*", "×", "†"))), key=_yr)
    marriage = [f for f in clean if f.startswith("×")]
    order = [("birth", [f for f in clean if f.startswith("*")])]
    order += [("residence", residence), ("marriage", marriage)] if male else [("marriage", marriage), ("residence", residence)]
    order += [("death", [f for f in clean if f.startswith("†")])]
    for basis, group in order:
        for f in group:
            place = first_place(f, places_rx)
            if place:
                if basis == "birth" and birthplace_uncertain(f):
                    basis = "birth_uncertain"
                return place, basis
    return None, None


# Group/couple SIDE entries must not appear as single-sibling births on a parent's timeline.
_GROUP_START_RE = re.compile(
    r"^(?:siblings|children|kids|family|line|branch|relatives|other|ancestors|descendants|couple|spouses)\b|^the\s+",
    re.I,
)
_GROUP_WORD_RE = re.compile(
    r"\b(?:siblings|children|brothers|sisters|twins|triplets|namesakes|ancestors|relatives|spouses)\b",
    re.I,
)
_GROUP_PAIR_RE = re.compile(r"×|\s+(?:and|&)\s+[A-ZÀ-Ž]")
_MULTI_NAMES_COMMA_RE = re.compile(r"^\s*[A-ZÀ-Ž][a-zà-ž]+,\s*[A-ZÀ-Ž]")
_SIB_TEXT_RE = re.compile(r"^(?:(?:younger|older|elder|eldest|oldest|youngest|twin)\s+)?(sister|brother)\b", re.I)
_SIB_PLURAL_RE = re.compile(
    r"^(?:(?:younger|older|elder|eldest|oldest|youngest|twin)\s+)?(?:siblings|brothers|sisters)\b",
    re.I,
)


def is_group_side(name, text=""):
    """Return True if a SIDE entry describes a group, couple, or multiple people rather than one sibling."""
    n_clean = re.sub(r"\s*\([^)]*\)", "", str(name or "")).strip()
    if not n_clean or not n_clean[0].isupper():
        return True
    if (
        _GROUP_START_RE.search(n_clean)
        or _GROUP_WORD_RE.search(n_clean)
        or _GROUP_PAIR_RE.search(n_clean)
        or _MULTI_NAMES_COMMA_RE.search(n_clean)
    ):
        return True
    return bool(_SIB_PLURAL_RE.match(str(text or "").strip()))


def siblings_from_side(side_items):
    """Extract individual siblings from a child's SIDE entries for the parent's life timeline."""
    out = []
    for s in side_items or ():
        name = s.get("name") if "name" in s else s.get("n", "")
        text = s.get("text") if "text" in s else s.get("t", "")
        m = _SIB_TEXT_RE.match(text or "")
        if not m or is_group_side(name, text):
            continue
        ym = re.search(r"\b(1[5-9]\d{2}|20\d{2})\b", name or "") or re.search(
            r"\*\s*(?:\d{1,2}\.?\s*(?:\d{1,2}\.|[A-Za-z]{3,9}\.?)\s*)?(\d{4})",
            text or "",
        )
        yr = int(ym.group(1)) if ym else None
        nm = re.sub(r"\s*\([^)]*\)\s*$", "", name or "").strip()
        sex = "F" if m.group(1).lower() == "sister" else "M"
        out.append({"name": nm, "year": yr, "sex": sex, "text": text})
    return out


# Technical digital-library UUIDs and ANNO IDs stay in data/ for verification, never on reader-facing pages.
_TECH_ID = r"`?(?:(?<![=/:])uuid:[0-9a-fA-F-]{8,}|ANNO[A-Z]*_[A-Za-z0-9_]+)`?"
_LIB_WORD = r"(?:page|pages|p\.|pp\.|book|volume|vol\.|part|strana|strany|kniha|svazek)"
_LIBRARY = (
    r"(?:Czech Digital Library(?:\s*\([^)]*\))?|Česká digitální knihovna(?:\s*\([^)]*\))?|CDK|"
    r"Kramerius(?:\s+(?:NK|MZK|NKP|KKP|CDK))?|National Digital Library|Národní digitální knihovna|"
    r"Moravian Library|Moravská zemská knihovna|SVK\s+HK|KVK\s+Liberec|MZK|NK\s+ČR)"
)


def clean_source(src):
    """Strip technical UUID and ANNO identifiers from reader-facing source strings while keeping full URLs intact."""
    if not isinstance(src, str):
        return ""
    s = re.sub(
        r"\(\s*(?:" + _LIBRARY + r"\s*[,;]?\s*)?(?:" + _TECH_ID + r"(?:\s*(?:[,;]|\band\b|\ba\b)\s*" + _TECH_ID + r")*\s*)\)",
        "",
        src,
    )
    s = re.sub(r"(?:\s*(?:,|\band\b|\ba\b|;)?\s*(?:" + _LIB_WORD + r"|" + _LIBRARY + r")?\s*" + _TECH_ID + r")+", "", s)
    s = re.sub(r"[;,]?\s*" + _LIBRARY + r"\s*(?=[;,)]|$)", "", s)
    s = re.sub(r"\(\s*[;,]\s*", "(", s)
    s = re.sub(r"[;,]\s*\)", ")", s)
    s = re.sub(r"\s+([;,.)])", r"\1", s)
    s = re.sub(r"([;,])\s*([;,])", r"\1", s)
    s = re.sub(r"\(\s*\)", "", s)
    return re.sub(r"\s{2,}", " ", s).strip().rstrip(";,").strip()


def clean_md_footnotes(text):
    """Strip technical UUID and ANNO IDs from markdown footnote definitions (`[^n]: ...`)."""
    return re.sub(r"(?m)^(\[\^\d+\]:\s*)(.+)$", lambda m: m.group(1) + clean_source(m.group(2)), text)


def resolve_photos(items, docs_by_img, crops_dir=None, sources_dir=None):
    """Resolve photo/postcard keys or dicts for a village or house, including then/now `pair` items."""
    crops_dir = crops_dir or CROPS
    sources_dir = sources_dir or SOURCES
    by_img = dict(docs_by_img)
    for x in items or []:
        if isinstance(x, dict) and x.get("img"):
            by_img[x["img"]] = {**by_img.get(x["img"], {}), **x}
    out = []
    hidden_pairs = set()
    for x in items or []:
        key = x if isinstance(x, str) else (x.get("img") if isinstance(x, dict) else None)
        if not key or key in hidden_pairs or not os.path.exists(os.path.join(crops_dir, key + ".jpg")):
            continue
        meta = by_img.get(key, {})
        entry = {
            "img": key,
            "caption": meta.get("caption", ""),
            "date": meta.get("date", ""),
            "source": clean_source(meta.get("source", "")),
            "full": os.path.exists(os.path.join(sources_dir, key + ".jpg")),
        }
        pair_key = meta.get("pair")
        if pair_key and pair_key != key and os.path.exists(os.path.join(crops_dir, pair_key + ".jpg")):
            pm = by_img.get(pair_key, {})
            entry["pair"] = {
                "img": pair_key,
                "caption": pm.get("caption", ""),
                "date": pm.get("date", ""),
                "source": clean_source(pm.get("source", "")),
                "full": os.path.exists(os.path.join(sources_dir, pair_key + ".jpg")),
            }
            hidden_pairs.add(pair_key)
        out.append(entry)
    return out


def photo_keys(villages, houses):
    """Return all image keys (including then/now pairs) referenced in village and house photo lists."""
    keys = []
    for section in [*villages.values(), *houses]:
        for ph in section.get("photos", []):
            if ph.get("img"):
                keys.append(ph["img"])
            if isinstance(ph.get("pair"), dict) and ph["pair"].get("img"):
                keys.append(ph["pair"]["img"])
    return keys


def overlay_maps(maps, crops_dir=None):
    """Return image keys of a house's maps that share a valid, compatible `extent` (for the opacity slider)."""
    crops_dir = crops_dir or CROPS
    with_ext = [m for m in (maps or []) if isinstance(m, dict) and m.get("extent") and m.get("img")]
    if len(with_ext) < 2:
        return []
    if maps_overlap_error(with_ext, crops_dir) is None:
        return [m["img"] for m in with_ext]
    ref = next((m for m in with_ext if maps_overlap_error([m], crops_dir) is None), None)
    if not ref:
        return []
    matched = [m for m in with_ext if maps_overlap_error([ref, m], crops_dir) is None]
    return [m["img"] for m in matched] if len(matched) >= 2 else []


def jload(name, default):
    data, err = load_json(os.path.join(DATA, name), default)
    if err:
        sys.exit(err)
    return data


def load_people():
    try:
        ns, err = load_py(os.path.join(DATA, "people.py"))
    except OSError as e:
        sys.exit(f"ERROR: data/people.py cannot be read ({e.strerror})")
    if err:
        sys.exit(err)
    for name, default in (("P", {}), ("SIDE", []), ("LINES", {}), ("ISSUES", []), ("HYPOTHESES", []), ("SAME", {})):
        ns.setdefault(name, default)
    return ns


def record_rows():
    volumes = jload("volumes.json", {})
    rows = []
    for z in jload("records.json", []):
        sv = volumes.get(z.get("volume", ""), {})
        key = z["key"]
        rows.append(dict(
            key=key,
            kind=z.get("kind", "O"),
            date=z.get("date", ""),
            title=z.get("title", key),
            summary=z.get("summary", ""),
            scan=z.get("image", ""),
            archive=sv.get("archive", ""),
            volume=sv.get("title", ""),
            vdesc=sv.get("description", ""),
            portal=sv.get("portal", "the archive"),
            url=z.get("link") or sv.get("url", ""),
            img=os.path.exists(os.path.join(CROPS, key + ".jpg")),
            full=os.path.exists(os.path.join(SOURCES, key + ".jpg")),
            readBy=z.get("read_by", ""),
            checkedBy=[
                x for x in (z.get("checked_by") if isinstance(z.get("checked_by"), list) else [z.get("checked_by")])
                if x
            ],
        ))
    return rows


def _clone_file(src, dst):
    """Copy-on-write clone sharing disk blocks with the source (macOS APFS, Linux btrfs/XFS)."""
    if _clonefile is not None:
        if _clonefile(os.fsencode(src), os.fsencode(dst), 0) != 0:
            raise OSError(ctypes.get_errno(), "clonefile")
    elif sys.platform.startswith("linux"):
        import fcntl
        with open(src, "rb") as s, open(dst, "wb") as d:
            fcntl.ioctl(d.fileno(), 0x40049409, s.fileno())   # FICLONE
    else:
        raise OSError("reflink cloning is not supported on this platform")


def copy_image(src, dst):
    """Copy an image into web/public using CoW reflink cloning where supported, falling back to shutil.copy2."""
    if os.path.lexists(dst):
        os.remove(dst)
    try:
        _clone_file(src, dst)
        shutil.copystat(src, dst)   # keep source mtime so incremental exports stay fast
    except Exception:  # noqa: BLE001
        if os.path.lexists(dst):
            os.remove(dst)
        shutil.copy2(src, dst)


def strip_comments(md):
    """Notes <!-- … --> in markdown are for agents, not for the website."""
    return re.sub(r"<!--.*?-->\n?", "", md, flags=re.S)


CIRCA = re.compile(r"^(c\.|ca\.?|circa|about|abt\.?|≈|~)", re.I)


def years(y):
    """Short years for the website: "1850–1910", "≈1720–1785", "* 1931", "† before 1743", "alive 1921"."""
    y = (y or "").strip()
    ys = re.findall(r"\d{4}", y)
    if not ys:
        return ""
    approx = "≈" if CIRCA.match(y) else ""
    head, dash, tail = y.partition("–")
    if y.startswith(("?", "†")) or (dash and not re.search(r"\d", head)) or re.match(r"after\b", y, re.I):
        if re.search(r"\bafter\b", tail or y, re.I):
            return "alive " + ys[-1]
        return "† " + ("before " if re.search(r"\bbefore\b", y, re.I) else "") + ys[-1]
    if y.startswith("*"):
        return "* " + ys[0]
    if len(ys) == 1:
        return approx + ys[0]
    second = (
        "?" if re.search(r"\bbefore\b", tail, re.I) else ("after " if re.search(r"\bafter\b", tail, re.I) else "")
    ) + ("≈" if re.search(r"(\bc\.|\bca\b|circa|about|≈|~)", tail, re.I) else "") + ys[-1]
    return f"{approx}{ys[0]}–{second}"


def gen(k):
    return ke.gen(k)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def relation(k):
    g, male = gen(k), (k % 2 == 0)
    if g == 0:
        return "root person of the tree"
    if g == 1:
        return "father" if male else "mother"
    base = "grandfather" if male else "grandmother"
    if g == 2:
        return base
    if g == 3:
        return "great-" + base
    if g == 4:
        return "great-great-" + base
    return f"{ordinal(g - 2)} great-{base}"   # g = 5 → "3rd great-grandfather"


def fact_for_web(f):
    """Strip the `cause:` label for readable web prose: `† 1866 Holice, cause: cholera` -> `† 1866 Holice, cholera`."""
    return re.sub(r"(?i)([,(]\s*)cause:\s*", r"\1", f) if isinstance(f, str) else f


def death_cause(facts):
    """Extract death cause after `cause:` in a `†` fact (up to comma, semicolon, or parenthesis)."""
    for f in facts:
        if isinstance(f, str) and f.startswith("†"):
            m = re.search(r"(?i)cause:\s*([^,;()]+)", f)
            if m:
                return m.group(1).strip()
    return ""


def placeholder(p):
    return p["n"].lower().startswith(PLACEHOLDER_NAMES) or p["n"] in ("", "?")


def slug_base(p):
    """Base URL slug for a person: name + birth year (never death year)."""
    yv = (p.get("y") or "").strip()
    ys = [] if yv.startswith(("?", "†")) else re.findall(r"\d{4}", yv)
    nm = re.sub(r"\s*\((?:father|mother)\s+(?:unknown|not named)[^)]*\)", " (?)", p["n"], flags=re.I)
    return slugify(nm + (" " + ys[0] if ys else ""))


def load_slugs(worker_name, path=None):
    """Load frozen person slugs for `worker_name` from data/slugs.json: {k: slug}."""
    p = path or os.path.join(DATA, "slugs.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8-sig") as f:
        return {int(k): v for k, v in json.load(f).get(worker_name, {}).items()}


def person_slugs(P, SAME, pinned=None, moved=None):
    """Compute /person/<slug>/ URLs by Kekulé number (single source of truth shared with site_variants.py).

    `pinned` holds frozen slugs from data/slugs.json so URLs survive renumbering and new namesakes.
    When a person's name or birth year changes, `moved[old_slug] = new_slug` records the redirect.
    """
    pinned = pinned or {}
    ids = [k for k in sorted(k for k in P if isinstance(k, int)) if not placeholder(P[k]) and k not in SAME]
    slugs, used = {}, set()
    for k in ids:   # keep frozen slugs whose base still matches
        s, base = pinned.get(k), slug_base(P[k])
        if s and (s == base or re.fullmatch(re.escape(base) + r"-\d+", s)) and s not in used:
            slugs[k] = s
            used.add(s)
    for k in ids:
        if k in slugs:
            continue
        s = slug_base(P[k])
        if s in used or not s:
            s = f"{s}-{k}"
        used.add(s)
        slugs[k] = s
        if moved is not None and pinned.get(k) and pinned[k] != s:
            moved[pinned[k]] = s
    return slugs


def magick_bin():   # ImageMagick 7 (magick), otherwise 6 (convert) – never on Windows where convert.exe is unrelated
    return shutil.which("magick") or (os.name != "nt" and shutil.which("convert")) or None


def _jpeg_size(path):
    """Read (width, height) from JPEG SOF header without invoking ImageMagick."""
    try:
        with open(path, "rb") as f:
            return jpeg_dimensions(f.read())
    except OSError:
        return None


def size(path):
    dim = _jpeg_size(path)
    if dim:
        return dim
    mb = magick_bin()
    if not mb:
        raise RuntimeError(f"Cannot determine image dimensions for {path}: ImageMagick (magick/convert) is missing")
    w, h = subprocess.run(
        [mb, path + "[0]", "-format", "%w %h", "info:"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    return int(w), int(h)


def draw_boxes(src, dst, boxes, small):
    """Copy full-resolution crop with highlight boxes drawn (when aspect ratio matches the web crop)."""
    if not os.path.exists(small) or not magick_bin():
        return False
    (W, H), (w, h) = size(src), size(small)
    if not H or not h or abs(W / H - w / h) > 0.015 * (w / h):
        return False
    sw = max(4, round(W / 450))
    cmd = [magick_bin(), src, "-fill", "none", "-stroke", "#d7302a", "-strokewidth", str(sw)]
    for x0, y0, x1, y1 in boxes:
        cmd += ["-draw", f"rectangle {x0 * W:.0f},{y0 * H:.0f},{x1 * W:.0f},{y1 * H:.0f}"]
    if os.path.lexists(dst):
        os.unlink(dst)
    subprocess.run(cmd + ["-quality", "90", dst], check=True)
    return True


# AI model names on the website: data may use short names ("checked by Opus", "Fable review 3"); the website always
# shows "AI model <full name>". The table can be changed in data/website.json: "ai_models": {"Opus": "Claude Opus 5.5", …}.
AI_MODELS = {"Opus": "Claude Opus 5.5", "Sonnet": "Claude Sonnet 5.5", "Fable": "Claude Fable 5.2"}
_AI_RULE = None


def set_ai_models(models):
    """Build the single-pass normalisation regex for `{short name: full name}`."""
    global AI_MODELS, _AI_RULE
    AI_MODELS = {k: v for k, v in (models or {}).items() if isinstance(k, str) and isinstance(v, str) and k.strip()}
    if not AI_MODELS:
        _AI_RULE = None
        return
    names = "|".join(re.escape(n) for n in sorted(AI_MODELS, key=len, reverse=True))

    def _model(group):
        return rf"(?:(?:Claude|Anthropic)\s+)?(?P<{group}>{names})(?:\s+\d+(?:\.\d+)+)?"

    _AI_RULE = re.compile(
        rf"(?<![\w-])(?:"
        rf"(?P<rv>[Rr]eview|[Aa]nalysis|[Cc]heck)\s+(?:by\s+)?(?:AI\s+models?\s+)?{_model('rm')}"
        rf"\s+(?:no\.\s*)?(?P<rn>\d+)(?![\d.])"
        rf"|(?:AI\s+models?\s+)?{_model('p1')}\s+(?:and|&)\s+{_model('p2')}"
        rf"|(?:AI\s+models?\s+)?{_model('s')}"
        rf")(?![\w-])"
    )


def _ai_sub(m):
    if m.group("rv"):
        return f"{m.group('rv')} by AI model {AI_MODELS[m.group('rm')]} (no. {m.group('rn')})"
    if m.group("p1"):
        return f"AI models {AI_MODELS[m.group('p1')]} and {AI_MODELS[m.group('p2')]}"
    return f"AI model {AI_MODELS[m.group('s')]}"


def ai_names(text):
    """Normalise AI model names to 'AI model <full name>' (idempotent)."""
    return _AI_RULE.sub(_ai_sub, text) if _AI_RULE else text


set_ai_models(AI_MODELS)


def write(path, text):
    if path.endswith(os.path.join("src", "data", "site.json")):
        if AI_MODELS and any(k in text for k in AI_MODELS):
            text = "".join(
                ai_names(line) if any(k in line for k in AI_MODELS) else line
                for line in text.splitlines(True)
            )
    elif os.sep + "generated" + os.sep in path and path.endswith(".md"):
        text = ai_names(text)
    data_io.atomic_write_text(path, text, encoding="utf-8", newline="\n", lock=False)


def fill(template, values, name):
    """Replace `{{PLACEHOLDER}}` values and warn about any placeholder left unfilled."""
    for k, v in values.items():
        template = template.replace("{{" + k + "}}", v)
    left = sorted(set(re.findall(r"\{\{([A-Z_]+)\}\}", template)))
    if left:
        print(f"WARNING: {name} still contains {', '.join('{{' + x + '}}' for x in left)} – template and "
              "tools/export_web.py do not match")
    return template


def gate_answers(val):
    """Return deduplicated list of normalised non-empty gate answers (accepts str, int, or list)."""
    raw = val if isinstance(val, list) else ([] if val is None else [val])
    return list(dict.fromkeys(n for x in raw if x is not None and (n := norm_answer(str(x)))))


def check_gate(gate, deploy):
    """Return an error string if `--deploy` would publish an open website without `gate.open: true`, else None."""
    ans = (gate or {}).get("answer", "")
    if not deploy or gate_answers(ans) or (gate or {}).get("open"):
        return None
    raw = ans if isinstance(ans, list) else [ans]
    if any(str(x).strip() for x in raw if x is not None):
        return (
            "ERROR: the answer to the gate question must contain Latin letters or digits "
            "(Cyrillic or only symbols do not work, diacritics are fine). Choose another answer with the user."
        )
    return (
        "ERROR: data/website.json has no answer to the gate question – the website would be open to anyone.\n"
        "Set gate.answer, or (only if you really want it) gate.open: true."
    )


def _worker_secret(key, secrets_path=None):
    """Load or generate a per-site 32-byte hex HMAC secret in gitignored work/.worker_secrets.json (locked)."""
    if secrets_path is None:
        if ROOT != _DEFAULT_ROOT:
            base_root = ROOT
        else:
            # Resolve symlinked variants/<name>/tools/export_web.py back to the main project's work/ folder.
            base_root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        secrets_path = os.path.join(base_root, "work", ".worker_secrets.json")
    os.makedirs(os.path.dirname(secrets_path), exist_ok=True)
    with data_io.file_lock(secrets_path):
        data = {}
        if os.path.exists(secrets_path):
            try:
                with open(secrets_path, encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, ValueError):
                data = {}
        val = data.get(key)
        if not (isinstance(val, str) and re.fullmatch(r"[0-9a-f]{64}", val)):
            val = secrets.token_hex(32)
            data[key] = val
            data_io.atomic_write_json(secrets_path, data, lock=False, mode=0o600)
        return val


def login_files(cfg):
    """Build login page and hosting gates (Cloudflare, Netlify, nginx, Apache) for single or multi-answer gates."""
    gate = cfg.get("gate") or {}
    answers = gate_answers(gate.get("answer", ""))
    with open(os.path.join(WEB, "login.template.html"), encoding="utf-8") as f:
        tpl = f.read()
    salt_m = re.search(r"""['"]([A-Za-z0-9_-]+):['"]\s*\+""", tpl)   # 'genealogy:' + answer -> SHA-256
    if not salt_m:
        sys.exit("ERROR: web/ has an old login template. Update the project: "
                 "python3 -I <skill>/tools/new_project.py <project folder>")
    salt = salt_m.group(1) or GATE_SALT
    contact = cfg.get("contact") or {}
    hint = ""
    if contact.get("email"):
        hint = (f"Don't know the answer? Write to {html.escape(contact.get('name', ''))} at "
                f'<a href="mailto:{html.escape(contact["email"])}">{html.escape(contact["email"])}</a>.')
    page = fill(tpl, {
        "TITLE": html.escape(cfg.get("title", "Family Tree")),
        "INTRO": html.escape(gate.get("intro", "This website is only for family and relatives.")),
        "QUESTION": html.escape(gate.get("question", "Answer to the family question")),
        "HINT": hint,
    }, "login.template.html")
    write(os.path.join(WEB, "public", "login.html"), page)

    digests = [hashlib.sha256((salt + ":" + a).encode()).hexdigest() for a in answers]

    # Netlify Edge Function
    edge = os.path.join(WEB, "netlify", "edge-functions", "gate.js")
    edge_tpl_path = os.path.join(WEB, "netlify", "gate.template.js")
    if digests:
        if os.path.exists(edge_tpl_path):
            with open(edge_tpl_path, encoding="utf-8") as f:
                edge_tpl = f.read()
            edge_vals = {"HASHES": json.dumps(digests)} if "{{HASHES}}" in edge_tpl else {"HASH": digests[0]}
            write(edge, fill(edge_tpl, edge_vals, "netlify/gate.template.js"))
        nginx_map = "\n".join(f'  "{d}" 1;' for d in digests)
    else:
        nginx_map = "  default 1;"
        if os.path.exists(edge):
            os.remove(edge)

    # nginx (Docker / CapRover)
    nginx_tpl_path = os.path.join(WEB, "nginx.template.conf")
    if os.path.exists(nginx_tpl_path):
        with open(nginx_tpl_path, encoding="utf-8") as f:
            nginx = f.read()
        if not digests:   # open website: replace "default 0;" with "default 1;" (nginx refuses two defaults)
            nginx = re.sub(r"(map \$cookie_\w+ \$\w+ \{.*?)\n *default 0;", r"\1", nginx, count=1, flags=re.S)
        nginx = fill(nginx, {"ANSWER": nginx_map}, "nginx.template.conf")
        write(os.path.join(WEB, "nginx.conf"), nginx)

    # Apache (.htaccess)
    apache_tpl_path = os.path.join(WEB, "apache.template.htaccess")
    if os.path.exists(apache_tpl_path):
        if digests:
            conds = "\n".join(
                f"RewriteCond %{{HTTP_COOKIE}} !(?:^|;\\s*){salt}={d}(?:;|$)"
                for d in digests
            )
            apache_gate = (
                "# without a cookie matching an accepted answer fingerprint -> 401 and login page\n"
                f"{conds}\n"
                "RewriteRule ^ - [R=401,L]"
            )
        else:
            apache_gate = "# open website (gate.open) – no login gate"
        with open(apache_tpl_path, encoding="utf-8") as f:
            apache_tpl = f.read()
        write(os.path.join(WEB, "apache.htaccess"), fill(apache_tpl, {"GATE": apache_gate}, "apache.template.htaccess"))

    cloudflare_files(cfg, digests)
    return bool(digests)


def cloudflare_files(cfg, digests):
    """Gate for Cloudflare (web/cloudflare/worker.js) and web/wrangler.jsonc for `npm run deploy-cloudflare`."""
    tpl = os.path.join(WEB, "cloudflare", "worker.template.js")
    if not os.path.exists(tpl):
        return
    if isinstance(digests, str):
        digests = [digests] if digests else []
    else:
        digests = [d for d in (digests or []) if d]
    cf = cfg.get("cloudflare") or {}
    for field, example in (("subdomain", "novak-family"), ("worker", "family-tree-dvorak")):
        value = (cf.get(field) or "").strip()
        if value and not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,48}[a-z0-9])?", value):
            sys.exit(f"ERROR: cloudflare.{field} in data/website.json \"{value}\" cannot be used – only lower-case letters "
                     f"without diacritics, digits and hyphens (at most 50 characters), e.g. \"{example}\".")
    worker_name = (cf.get("worker") or "").strip() or "genealogy"
    domain = (cf.get("domain") or "").strip()
    secret_key = domain or worker_name
    worker_secret = _worker_secret(secret_key) if digests else ""
    with open(tpl, encoding="utf-8") as f:
        worker_tpl = f.read()
    values = {"OPEN": "false" if digests else "true"}
    if "{{HASHES}}" in worker_tpl:
        values["HASHES"] = json.dumps(digests)
    if "{{WORKER_SECRET}}" in worker_tpl:
        values["WORKER_SECRET"] = worker_secret
    if "{{HASH}}" in worker_tpl:
        values["HASH"] = digests[0] if digests else ""
    worker = fill(worker_tpl, values, "cloudflare/worker.template.js")
    write(os.path.join(WEB, "cloudflare", "worker.js"), worker)
    wrangler = {
        "name": worker_name,
        "main": "cloudflare/worker.js",
        "compatibility_date": "2026-10-01",
        "workers_dev": not bool(domain),
        "preview_urls": False,
        "assets": {
            "directory": "./dist",
            "binding": "ASSETS",
            "run_worker_first": True,
            "not_found_handling": "404-page",
        },
        "ratelimits": [
            {"name": "LOGIN_ATTEMPTS", "namespace_id": "1001", "simple": {"limit": 10, "period": 60}},
        ],
    }
    write(
        os.path.join(WEB, "wrangler.jsonc"),
        "// Generated by tools/export_web.py – do not edit by hand. Deployment: npm run deploy-cloudflare.\n"
        + json.dumps(wrangler, ensure_ascii=False, indent=2) + "\n",
    )


def broken_links(texts, targets):
    """Find /person/…, /source/…, /line/…, /family/…, /house/… links that point to no page.
    Returns deduplicated [(filename, link)]."""
    broken = [
        (f, m.group(0))
        for f, t in texts.items()
        for m in re.finditer(r"/(person|source|line|family|house)/([^/\s)\"'#?<>\]]+)", t)
        if m.group(2) not in targets[m.group(1)]
    ]
    return list(dict.fromkeys(broken))


_IMG_REF_RE = re.compile(r"/img/([\w.-]+)\.jpg")


def text_images(texts):
    """Image keys referenced in markdown texts as `/img/<key>.jpg` (mpeterka/rodokmen-skill e091148, MIT)."""
    return list(dict.fromkeys(m.group(1) for t in texts.values() for m in _IMG_REF_RE.finditer(t)))


def missing_text_images(texts, crops_dir=None):
    """Return deduplicated [(filename, key)] for `/img/<key>.jpg` links missing `crops/<key>.jpg`."""
    crops_dir = crops_dir or CROPS
    missing = [
        (f, m.group(1))
        for f, t in texts.items()
        for m in _IMG_REF_RE.finditer(t)
        if not os.path.exists(os.path.join(crops_dir, m.group(1) + ".jpg"))
    ]
    return list(dict.fromkeys(missing))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")

    deploy = "--deploy" in argv
    ns = load_people()
    P, LINES, SIDE, ISSUES = ns["P"], ns["LINES"], ns["SIDE"], ns["ISSUES"]
    if P and 1 not in P:
        sys.exit("The root person (number 1) is missing in data/people.py.")
    SAME = dict(ns["SAME"])
    cfg = jload("website.json", {})
    if isinstance(cfg.get("ai_models"), dict):
        set_ai_models(cfg["ai_models"])
    gate = cfg.get("gate") or {}
    gate_err = check_gate(gate, deploy)
    if gate_err:
        sys.exit(gate_err)

    docs_cfg = jload("documents.json", [])
    memories_cfg = jload("memories.json", {})
    signatures_cfg = [
        s for s in jload("signatures.json", [])
        if isinstance(s, dict) and s.get("img") and os.path.exists(os.path.join(CROPS, s["img"] + ".jpg"))
    ]
    lines_cfg = jload("lines.json", {})
    recs = {r["key"]: r for r in record_rows()}
    hl = jload("highlights.json", {})
    transcripts = jload("transcripts.json", {})

    # Frozen person slugs (data/slugs.json) keyed by cloudflare.worker (default "genealogy")
    worker_name = ((cfg.get("cloudflare") or {}).get("worker") or "").strip() or "genealogy"
    slugs_path = os.path.join(DATA, "slugs.json")
    moved = {}
    slugs = person_slugs(P, SAME, load_slugs(worker_name, slugs_path), moved)
    if deploy:
        with data_io.file_lock(slugs_path):
            if os.path.exists(slugs_path):
                with open(slugs_path, encoding="utf-8-sig") as f:
                    all_slugs = json.load(f)
            else:
                all_slugs = {}
            old_redir = all_slugs.get("_redirects", {}).get(worker_name, {})
            all_slugs[worker_name] = {str(k): s for k, s in sorted(slugs.items())}
            all_slugs.setdefault("_redirects", {})[worker_name] = dict(old_redir, **moved)
            data_io.atomic_write_json(slugs_path, all_slugs, indent=1, lock=False)
    if os.path.exists(slugs_path):
        with open(slugs_path, encoding="utf-8-sig") as f:
            saved_redir = json.load(f).get("_redirects", {}).get(worker_name, {})
        redirects = {**saved_redir, **moved}
    else:
        redirects = dict(moved)
    active_slugs = set(slugs.values())
    redirects = {a: b for a, b in redirects.items() if a not in active_slugs and b in active_slugs}

    for a, c in list(SAME.items()):
        if c not in slugs:
            print(f"WARNING: SAME {a} -> {c} – person {c} is a placeholder or missing, skipping the alias (fix data/people.py)")
            del SAME[a]
            continue
        slugs[a] = slugs[c]
    aliases_of = {}
    for a, c in SAME.items():
        aliases_of.setdefault(c, []).append(a)

    RG = ke.line_gen(LINES)
    LINE_COLORS = ke.line_colors(LINES)

    def line_of(k):
        return ke.line_of(k, RG)

    people = {}
    for k, p in sorted(P.items()):
        if k not in slugs or k in SAME:
            continue
        path, c = [], k
        while c >= 1:
            path.append(slugs.get(c))
            c //= 2
        if k == 1:
            sex = "X" if p.get("children") else ("M" if p.get("sex", "M") == "M" else "F")
        else:
            sex = "M" if k % 2 == 0 else "F"
        people[slugs[k]] = dict(
            k=k,
            slug=slugs[k],
            name=p["n"],
            y=p.get("y", ""),
            years=years(p.get("y")),
            st=p.get("st", "unk"),
            status=STATUS.get(p.get("st"), ""),
            gen=gen(k),
            sex=sex,
            rel=relation(k),
            line=line_of(k),
            facts=[fact_for_web(x) for x in p.get("f", [])],
            deathCause=death_cause(p.get("f", [])),
            note=p.get("note", ""),
            summary=p.get("summary", ""),
            summarySources=[clean_source(z) for z in p.get("summary_sources", [])],
            occupation=p.get("occ", ""),
            withoutRecord=p.get("no_record", ""),
            records=[r for r in p.get("r", []) if r in recs],
            father=slugs.get(2 * k),
            mother=slugs.get(2 * k + 1),
            fatherUnknown=(2 * k in P and placeholder(P[2 * k])),
            motherUnknown=(2 * k + 1 in P and placeholder(P[2 * k + 1])),
            child=slugs.get(k // 2) if k > 1 else None,
            spouse=slugs.get(k ^ 1) if k > 1 else None,
            family=None,
            ownFamily=None,
            path=path,
            side=[
                dict(name=s["n"], text=s.get("t", ""), records=[r for r in s.get("r", []) if r in recs])
                for s in SIDE if s.get("k") == k
            ],
            docs=[dict(img=d["img"], caption=d.get("caption", "")) for d in docs_cfg if k in d.get("people", [])],
            signatures=[
                dict(
                    img=s["img"],
                    record=s.get("record", ""),
                    year=s.get("year"),
                    kind=s.get("kind", "signature"),
                    text=s.get("text", ""),
                    caption=s.get("caption", ""),
                )
                for s in signatures_cfg if s.get("person") == k
            ],
            memories=[
                dict(kind=v.get("kind", "memory"), text=v["text"], source=v.get("source", ""))
                for v in memories_cfg.get(str(k), [])
            ],
            children=[slugs[c] for c in [k // 2] + [a // 2 for a in aliases_of.get(k, [])] if k > 1 and c in slugs],
            also=[dict(k=a, rel=relation(a), line=line_of(a), child=slugs.get(a // 2)) for a in aliases_of.get(k, [])],
        )
        if k == 1 and p.get("children"):
            people[slugs[k]]["rootChildren"] = [
                dict(name=d["n"], y=d.get("y", ""), sex=d.get("sex", "")) for d in p["children"]
            ]
        if aliases_of.get(k):
            for a in aliases_of[k]:
                people[slugs[k]]["records"] = list(dict.fromkeys(
                    people[slugs[k]]["records"] + [r for r in P.get(a, {}).get("r", []) if r in recs]
                ))
            people[slugs[k]]["facts"] = [
                f for f in people[slugs[k]]["facts"]
                if not (isinstance(f, str) and f.startswith(SAME_PERSON_PREFIX))
            ]

    for p in people.values():
        p["sib"] = [kid for c in p["children"] if c in people for kid in siblings_from_side(people[c]["side"])]

    # Mentions in relatives' records (child, spouse, parents) where this person is named but does not cite the record
    def _fold(s):
        return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))

    rec_text = {
        r: _fold(" ".join([
            recs[r].get("summary", "") or "",
            (transcripts.get(r) or {}).get("translation", "") if isinstance(transcripts.get(r), dict) else "",
        ]))
        for r in recs
    }
    for k, p in P.items():
        if k not in slugs or k in SAME or k < 2:
            continue
        nm = re.sub(r"\s*\(.*?\)", "", p["n"]).split()
        if len(nm) < 2:
            continue
        given, stem = _fold(nm[0]), _fold(nm[-1])[:4]
        if len(stem) < 3:
            continue
        own = set(people[slugs[k]]["records"])
        cand = []
        for c in (k // 2, k ^ 1, 2 * k, 2 * k + 1):
            cn = re.sub(r"\s*\(.*?\)", "", P.get(c, {}).get("n", "")).split()
            if len(cn) >= 2 and _fold(cn[0]) == given and _fold(cn[-1])[:4] == stem:
                continue   # namesake relative
            cand += [r for r in P.get(c, {}).get("r", []) if r in recs]
        people[slugs[k]]["mentions"] = [
            r for r in dict.fromkeys(cand)
            if r not in own
            and re.search(r"\b" + re.escape(given) + r"\b", rec_text[r])
            and re.search(r"\b" + re.escape(stem), rec_text[r])
        ]

    families = {}
    for k in sorted(P):
        f, m = 2 * k, 2 * k + 1
        if k not in slugs or k in SAME or (f not in slugs and m not in slugs):
            continue
        fs, ms = slugs.get(f), slugs.get(m)
        fid = "-and-".join(x for x in (fs, ms) if x) if fs and ms else (fs or ms) + "-family"
        surname = ((P[m]["n"].split() or [""])[-1] if m in P else "").strip("()?")
        mfacts = [x for x in P.get(f, {}).get("f", []) + P.get(m, {}).get("f", []) if isinstance(x, str) and x.startswith("×")]
        marriage = [x for x in mfacts if surname and surname[:5] in x] or mfacts
        frec = P.get(f, {}).get("r", []) + P.get(m, {}).get("r", [])
        child_rec = [r for r in P[k].get("r", []) if r in recs and recs[r]["kind"] == "B"]
        rlist = [r for r in dict.fromkeys(frec) if r in recs and recs[r]["kind"] == "M"] + child_rec
        if fid in families:
            fam = families[fid]
            fam["children"].append(slugs[k])
            fam["records"] = list(dict.fromkeys(fam["records"] + rlist))
            fam["side"] += people[slugs[k]]["side"]
        else:
            families[fid] = dict(
                id=fid,
                father=fs,
                mother=ms,
                fatherUnknown=f in P and placeholder(P[f]),
                child=slugs[k],
                children=[slugs[k]],
                marriage=marriage,
                records=rlist,
                line=line_of(f) if f in P else line_of(m),
                gen=gen(f),
                side=list(people[slugs[k]]["side"]),
            )
        people[slugs[k]]["family"] = fid
        for x in (fs, ms):
            if x:
                people[x]["ownFamily"] = fid

    refs = {}
    for s, p in people.items():
        for r in p["records"] + [r for e in p["side"] for r in e["records"]]:
            refs.setdefault(r, []).append(s)
    records = []
    for key, r in recs.items():
        r = dict(r)
        r["boxes"] = hl.get(key, {}).get("boxes", [])
        tr = transcripts.get(key, {}) if isinstance(transcripts.get(key), dict) else {}
        r["orig"], r["translation"] = tr.get("orig", ""), tr.get("translation", "")
        r["kindName"] = KINDS.get(r["kind"], r["kind"])
        r["people"] = list(dict.fromkeys(refs.get(key, [])))
        records.append(r)

    lines = {}
    for k, (name, desc) in sorted(LINES.items()):
        if k not in LINE_COLORS:
            continue
        members = [(p["k"], p) for p in people.values() if p["line"] == k]
        members += [(a["k"], p) for p in people.values() for a in p["also"] if a["line"] == k]
        members.sort(key=lambda x: x[0])
        ls = slugify(name)
        if ls in lines:
            print(f"WARNING: lines {lines[ls]['k']} and {k} have the same name \"{name}\" – tell them apart in LINES (data/people.py)")
            ls = f"{ls}-{k}"
        line_cfg = lines_cfg.get(name, {})
        lines[ls] = dict(
            k=k,
            slug=ls,
            name=name,
            desc=desc,
            color=LINE_COLORS[k],
            story=line_cfg.get("story", []),
            unknown=line_cfg.get("unknown", ""),
            root=slugs.get(k),
            people=[p["slug"] for _, p in members],
            gens={p["slug"]: gen(kk) for kk, p in members},
        )
    lines = {s: l for s, l in lines.items() if l["root"]}
    for p in people.values():
        p["lineSlug"] = next((l["slug"] for l in lines.values() if l["k"] == p["line"]), None)

    places_text = {s: person_places_text(p["facts"]) for s, p in people.items()}
    places_cfg = jload("places.json", {})
    places = []
    for name, e in places_cfg.items():
        if not isinstance(e, dict) or "lat" not in e:
            continue
        rx = re.compile(e.get("re") or re.escape(name))
        hits = [p for p in people.values() if rx.search(places_text[p["slug"]])]
        byline = {}
        for p in sorted(hits, key=lambda p: p["k"]):
            byline.setdefault(p["line"] or 0, []).append(p["slug"])
        if e.get("hypothesis"):
            byline = {e.get("line", 0): []}
        if not byline:
            continue
        yrs = [int(y) for p in hits for y in re.findall(r"\b1[4-9]\d\d\b", p["y"] or "")]
        places.append(dict(
            name=name,
            lat=e["lat"],
            lon=e["lon"],
            lines=[dict(k=k, people=v) for k, v in sorted(byline.items())],
            years=[min(yrs), max(yrs)] if yrs else None,
            hypothesis=bool(e.get("hypothesis")),
        ))

    # Birthplace-only mapPlaces (one dot per ancestor; `places` stays for timeline and statistics)
    places_rx = [
        (name, re.compile(e.get("re") or re.escape(name)))
        for name, e in places_cfg.items()
        if isinstance(e, dict) and "lat" in e and not e.get("hypothesis")
    ]
    birthplaces = {}
    for p in people.values():
        pl, basis = place_on_map(p["facts"], places_rx, male=(p["sex"] == "M"))
        if pl:
            birthplaces[p["slug"]] = (pl, basis)
    mapPlaces = []
    for name, e in places_cfg.items():
        if not isinstance(e, dict) or "lat" not in e:
            continue
        if e.get("hypothesis"):
            mapPlaces.append(dict(
                name=name,
                lat=e["lat"],
                lon=e["lon"],
                lines=[dict(k=e.get("line", 0), people=[])],
                years=None,
                hypothesis=True,
                basis={},
            ))
            continue
        hits = [people[s] for s, (pl, _) in birthplaces.items() if pl == name]
        if not hits:
            continue
        byline = {}
        for p in sorted(hits, key=lambda p: p["k"]):
            byline.setdefault(p["line"] or 0, []).append(p["slug"])
        yrs = [int(y) for p in hits for y in re.findall(r"\b1[4-9]\d\d\b", p["y"] or "")]
        mapPlaces.append(dict(
            name=name,
            lat=e["lat"],
            lon=e["lon"],
            lines=[dict(k=k, people=v) for k, v in sorted(byline.items())],
            years=[min(yrs), max(yrs)] if yrs else None,
            hypothesis=False,
            basis={p["slug"]: birthplaces[p["slug"]][1] for p in hits if birthplaces[p["slug"]][1] != "birth"},
        ))

    # Optional village chronicles (data/villages/*.json): verified events only
    docs_by_img = {d["img"]: d for d in docs_cfg if isinstance(d, dict) and "img" in d}
    villages = {}
    for fn in sorted(glob.glob(os.path.join(DATA, "villages", "*.json"))):
        v, err = load_json(fn, {})
        if err:
            sys.exit(err)
        if not isinstance(v, dict) or not v.get("village"):
            continue
        ev = [
            {
                "from": e["from"],
                "to": e.get("to", e["from"]),
                "title": e["title"],
                "text": e.get("text", ""),
                "w": e.get("w", 2),
                "sources": [clean_source(z) for z in e.get("sources", [])],
            }
            for e in v.get("events", [])
            if isinstance(e, dict) and e.get("status") == "verified"
        ]
        if not ev:
            continue
        vslug = os.path.splitext(os.path.basename(fn))[0]
        rx = re.compile(v.get("re") or places_cfg.get(v.get("place", ""), {}).get("re") or re.escape(v["village"]))
        v_photos = resolve_photos(v.get("photos") or [], docs_by_img, CROPS, SOURCES)
        v_entry = dict(
            name=v["village"],
            intro=v.get("intro", ""),
            events=sorted(ev, key=lambda e: e["from"]),
            people=[],
            photos=v_photos,
        )
        if isinstance(v.get("emblem"), dict) and v["emblem"].get("svg"):
            v_entry["emblem"] = v["emblem"]
        villages[vslug] = v_entry
        for p in people.values():
            if rx.search(places_text[p["slug"]]):
                p.setdefault("villages", []).append(vslug)
                villages[vslug]["people"].append(p["slug"])

    # Optional ancestral houses (data/houses.json): verified only
    houses_raw = jload("houses.json", [])
    houses = []
    for d in houses_raw if isinstance(houses_raw, list) else []:
        if not isinstance(d, dict) or d.get("status") != "verified" or not d.get("slug"):
            continue
        village_slug = next((vs for vs, vv in villages.items() if vv["name"] == d.get("village")), None)
        p_slugs = [slugs[k] for k in d.get("people", []) if k in slugs]
        line_slug = (
            next((l["slug"] for l in lines.values() if l["name"] == d.get("line")), None)
            or next((people[ps].get("lineSlug") for ps in p_slugs if people[ps].get("lineSlug")), None)
        )
        line_color = lines[line_slug]["color"] if line_slug in lines else "#9A3412"
        photos = resolve_photos(d.get("photos", []), docs_by_img, CROPS, SOURCES)
        maps = [
            {
                "layer": m.get("layer", ""),
                "year": m.get("year"),
                "img": m["img"],
                "caption": m.get("caption", ""),
                "source": clean_source(m.get("source", "")),
                "full": os.path.exists(os.path.join(SOURCES, m["img"] + ".jpg")),
                **({"extent": m["extent"]} if isinstance(m.get("extent"), dict) else {}),
            }
            for m in d.get("maps", [])
            if isinstance(m, dict) and m.get("img") and os.path.exists(os.path.join(CROPS, m["img"] + ".jpg"))
        ]
        ov_maps = overlay_maps(maps, CROPS)
        h = dict(
            slug=d["slug"],
            village=d.get("village", ""),
            house_no=str(d.get("house_no", "")),
            alt_house_no=[str(x) for x in d.get("alt_house_no", [])],
            title=d.get("title", ""),
            side=d.get("side", ""),
            line=d.get("line", ""),
            building_type=d.get("building_type", ""),
            building_type_hist=d.get("building_type_hist", ""),
            standing_today=bool(d.get("standing_today")),
            lat=d.get("lat"),
            lon=d.get("lon"),
            address=d.get("address", ""),
            description=d.get("description", ""),
            architectural_note=d.get("architectural_note", ""),
            villageSlug=village_slug,
            lineSlug=line_slug,
            lineColor=line_color,
            people=p_slugs,
            records=[r for r in d.get("records", []) if r in recs],
            photos=photos,
            maps=maps,
            overlayMaps=ov_maps,
        )
        houses.append(h)
        for ps in p_slugs:
            hl_p = people[ps].setdefault("houses", [])
            if h["slug"] not in hl_p:
                hl_p.append(h["slug"])
        if village_slug:
            hl_v = villages[village_slug].setdefault("houses", [])
            if h["slug"] not in hl_v:
                hl_v.append(h["slug"])

    family_questions = jload("family_questions.json", {})
    if not isinstance(family_questions, dict):
        family_questions = {}

    known = [p for p in people.values() if p["k"] > 1]
    stats = dict(
        ancestors=len(known),
        documented=sum(p["st"] == "doc" for p in known),
        records=len(records),
        generations=(max(p["gen"] for p in people.values()) + 1) if people else 0,
    )
    hypotheses = [
        dict(
            line=h.get("line"),
            title=h.get("title", "Hypothesis"),
            text=h.get("text", ""),
            items=[dict(name=a, text=b) for a, b in h.get("items", [])],
            records=[r for r in h.get("records", []) if r in recs],
        )
        for h in ns["HYPOTHESES"]
    ]

    has_story = os.path.exists(os.path.join(DATA, "story.md"))
    has_customs = os.path.exists(os.path.join(DATA, "customs.md"))
    public_cfg = {k: v for k, v in cfg.items() if k not in ("gate", "ai_models")}
    public_cfg["hasStory"] = has_story
    public_cfg["hasCustoms"] = has_customs
    site = dict(
        config=public_cfg,
        places=places,
        mapPlaces=mapPlaces,
        root=slugs.get(1),
        aliases={a: slugs[a] for a in SAME},
        people=people,
        families=families,
        records=records,
        lines=lines,
        family_questions=family_questions,
        issues=[
            dict(title=i, text="", people=[]) if isinstance(i, str) else
            dict(title=i[0], text=i[1], people=[slugs[k] for k in (i[2] if len(i) == 3 else []) if k in slugs])
            for i in ISSUES
            if isinstance(i, str) or (isinstance(i, (tuple, list)) and len(i) in (2, 3))
        ],
        stats=stats,
        hypotheses=hypotheses,
        villages=villages,
        houses=houses,
        docs=[
            dict(
                img=d["img"],
                caption=d.get("caption", ""),
                kind=d.get("type", "photo"),
                date=d.get("date", ""),
                source=clean_source(d.get("source", "")),
                full=os.path.exists(os.path.join(SOURCES, d["img"] + ".jpg")),
                people=[slugs[k] for k in d.get("people", []) if k in slugs],
            )
            for d in docs_cfg
            if isinstance(d, dict) and d.get("img") and os.path.exists(os.path.join(CROPS, d["img"] + ".jpg"))
        ],
        signatures=[
            dict(
                img=s["img"],
                person=slugs[s["person"]],
                record=s.get("record", ""),
                year=s.get("year"),
                kind=s.get("kind", "signature"),
                text=s.get("text", ""),
                caption=s.get("caption", ""),
            )
            for s in sorted(signatures_cfg, key=lambda x: x.get("year") or 0)
            if s.get("person") in slugs
        ],
    )
    if redirects:
        site["redirects"] = redirects

    write(os.path.join(WEB, "src", "data", "site.json"), json.dumps(site, ensure_ascii=False, indent=1))

    gen_dir = os.path.join(WEB, "src", "generated")
    os.makedirs(gen_dir, exist_ok=True)
    # Keep generating questions.md & offline_sources.md for v0.1.0 /open-questions/ compatibility!
    for src, dst in (
        ("archive_requests.md", "questions.md"),
        ("research_log.md", "log.md"),
        ("curiosities.md", "curiosities.md"),
        ("offline_sources.md", "offline_sources.md"),
        ("customs.md", "customs.md"),
    ):
        path = os.path.join(DATA, src)
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        else:
            text = ""
        out_md = strip_comments(re.sub(r"^# .*\n", "", text, count=1))
        if src != "research_log.md":
            out_md = clean_md_footnotes(out_md)
        write(os.path.join(gen_dir, dst), out_md)
    story = os.path.join(DATA, "story.md")
    if has_story:
        with open(story, encoding="utf-8-sig") as f:
            story_out = clean_md_footnotes(strip_comments(f.read()))
    else:
        story_out = "---\ntitle: Story\nlead: ''\n---\n"
    write(os.path.join(gen_dir, "story.md"), story_out)

    # Further stories (data/story_<line>.md)
    extra_stories = sorted(f for f in os.listdir(DATA) if re.fullmatch(r"story_[\w-]+\.md", f))
    for f in os.listdir(gen_dir):
        if re.fullmatch(r"story_[\w-]+\.md", f) and f not in extra_stories:
            os.remove(os.path.join(gen_dir, f))
    for fn in extra_stories:
        with open(os.path.join(DATA, fn), encoding="utf-8-sig") as f:
            write(os.path.join(gen_dir, fn), clean_md_footnotes(strip_comments(f.read())))

    hrefs = os.path.join(gen_dir, "fan_hrefs.json")
    data_io.atomic_write_json(hrefs, {k: f"/person/{s}/" for k, s in slugs.items()}, indent=None, lock=False)
    if people:
        res_fan = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", os.path.join(TOOLS, "fan_chart.py"),
             os.path.join(gen_dir, "fan.svg"), "--web", hrefs],
            capture_output=True, text=True,
        )
        if res_fan.returncode != 0:
            err = (res_fan.stderr or res_fan.stdout or "").strip()
            sys.exit(f"ERROR: fan_chart.py failed (exit {res_fan.returncode}): {err}")
        # Static preview SVG for the home page (no clickable links, hides dense outer-generation labels)
        with open(os.path.join(gen_dir, "fan.svg"), encoding="utf-8") as f:
            preview = f.read()
        preview = re.sub(r'<g class="fan-links">.*?</g></svg>', "</svg>", preview, flags=re.S)
        preview = preview.replace("<defs>", "<style>.fan-far{display:none}</style><defs>", 1)
        write(os.path.join(WEB, "public", "fan-preview.svg"), preview)
    else:
        empty_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4520 4520" class="fan"></svg>'
        write(os.path.join(gen_dir, "fan.svg"), empty_svg)
        write(os.path.join(WEB, "public", "fan-preview.svg"), empty_svg)

    gated = login_files(cfg)

    copied = 0
    hl_path = os.path.join(DATA, "highlights.json")
    hl_mtime = os.path.getmtime(hl_path) if os.path.exists(hl_path) else 0
    house_map_imgs = [
        m["img"]
        for d in (houses_raw if isinstance(houses_raw, list) else [])
        if isinstance(d, dict)
        for m in d.get("maps", [])
        if isinstance(m, dict) and m.get("img")
    ]
    md_texts = {}
    for fn in ("story.md", "curiosities.md", "customs.md", *extra_stories):
        p = os.path.join(gen_dir, fn)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                md_texts[fn] = f.read()
    md_imgs = text_images(md_texts)
    for fn, key in missing_text_images(md_texts, CROPS):
        print(f"WARNING: {fn} references /img/{key}.jpg, but crops/{key}.jpg is missing (tools/crop.py)")
    img_keys = list(dict.fromkeys(
        list(recs)
        + [d["img"] for d in docs_cfg if isinstance(d, dict) and d.get("img")]
        + [s["img"] for s in signatures_cfg]
        + house_map_imgs
        + md_imgs
        + photo_keys(villages, houses)
        + list((cfg.get("portraits") or {}).values())
        + ([cfg["home"]["photo"]] if (cfg.get("home") or {}).get("photo") else [])
    ))

    tasks = []
    for sub, src_dir in (("img", CROPS), ("full", SOURCES)):
        dst_dir = os.path.join(WEB, "public", sub)
        os.makedirs(dst_dir, exist_ok=True)
        for key in img_keys:
            src = os.path.join(src_dir, key + ".jpg")
            dst = os.path.join(dst_dir, key + ".jpg")
            if not os.path.exists(src):
                continue
            boxes = hl.get(key, {}).get("boxes", [])
            stale = (
                not os.path.exists(dst)
                or os.path.getmtime(src) > os.path.getmtime(dst)
                or (sub == "full" and boxes and hl_mtime > os.path.getmtime(dst))
            )
            if stale:
                tasks.append((sub, key, src, dst, boxes))

    def _process_image(task):
        sub, key, src, dst, boxes = task
        if sub == "full" and boxes and draw_boxes(src, dst, boxes, os.path.join(CROPS, key + ".jpg")):
            return 1
        copy_image(src, dst)
        return 1

    if tasks:
        workers = min(8, os.cpu_count() or 4, len(tasks))
        if workers > 1:
            with ThreadPoolExecutor(max_workers=workers) as ex:
                copied = sum(ex.map(_process_image, tasks))
        else:
            copied = sum(_process_image(t) for t in tasks)

    print(f"{len(people)} people, {len(families)} families, {len(records)} records, {len(lines)} lines, {len(places)} places; "
          f"copied {copied} images; login gate {'on' if gated else 'OFF (the website is open)'}")

    # Links in reader-facing texts that point nowhere
    targets = dict(person=people, source=recs, line=lines, family=families, house={h["slug"]: h for h in houses})
    texts = {fn: md_texts[fn] for fn in ("story.md", "curiosities.md", "customs.md", *extra_stories) if fn in md_texts}
    texts["family_questions.json"] = json.dumps(family_questions, ensure_ascii=False)
    texts["website.json"] = json.dumps(cfg, ensure_ascii=False)
    texts["lines.json"] = json.dumps(lines_cfg, ensure_ascii=False)
    texts["people.py (HYPOTHESES)"] = json.dumps(hypotheses, ensure_ascii=False)
    for fn, link in broken_links(texts, targets):
        print(f"WARNING: broken link {link}/ in {fn} – fix it (page addresses are in web/src/data/site.json)")


if __name__ == "__main__":
    main()

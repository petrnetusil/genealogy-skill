"""Shared data validation helpers for check.py, export_web.py, and map tools.

Functions only — no side effects on import. Validation helpers return an error
string, or None when the value is valid.
Origin: vzoha/dejiny-domu-skill v0.16.0-v0.18.0 (MIT).
"""
import datetime
import json
import math
import os
import re
import sys
import unicodedata

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

SAFE_URL = re.compile(r"(?i)https?://|/(?!/)|#")


def slugify(text):
    """URL-safe slug without diacritics or punctuation (e.g. 'no. 3' -> 'no-3')."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def norm_answer(text):
    """Same normalization as login.template.html: ASCII lowercase alphanumeric only."""
    t = unicodedata.normalize("NFD", str(text))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", t)


def no_gate(gate):
    """Return True when the website has no password gate (open=True or empty answer)."""
    g = gate if isinstance(gate, dict) else {}
    ans = g.get("answer", "")
    if isinstance(ans, list):
        has_ans = any(norm_answer(a) for a in ans if a is not None)
    else:
        has_ans = bool(norm_answer(ans))
    return bool(g.get("open")) or not has_ans


def nonpublic_photos(documents):
    """Set of image keys in documents.json explicitly marked non-public (`public` != True)."""
    return {str(d.get("img")) for d in documents if "public" in d and d["public"] is not True}


def answer_error(gate):
    """Validate gate.answer (string or list of strings) has at least one ASCII letter/digit."""
    ans = (gate or {}).get("answer")
    if ans is None or ans == "":
        return None
    items = ans if isinstance(ans, list) else [ans]
    for item in items:
        if item and not norm_answer(item):
            return (
                f"gate.answer {str(item)[:30]!r} has no Latin letter a-z or digit (diacritics and other scripts "
                "are stripped) – choose an answer with Latin letters or digits"
            )
    return None


CAVEATS = {"reading": "uncertain reading", "house": "uncertainly linked to this house"}


def caveats(x):
    """Return display labels for uncertain fields on an entry."""
    return [label for field, label in CAVEATS.items() if x.get(field) == "uncertain"]


def caveat_errors(x):
    """Validate caveat fields on a house/record link; returns (errors, warnings)."""
    errors = [
        f"field '{p}' may only be \"uncertain\" (or omitted), found {x[p]!r}"
        for p in CAVEATS
        if p in x and x[p] != "uncertain"
    ]
    warnings = (
        ["house=\"uncertain\" without 'note' – explain why this entry is only uncertainly linked to the house"]
        if x.get("house") == "uncertain" and not x.get("note")
        else []
    )
    return errors, warnings


def url_error(url):
    """Validate external or site-relative URL (K56); returns error string or None."""
    url = str(url or "").strip()
    if url and not SAFE_URL.match(url):
        return f"link {url[:60]!r} must start with http(s)://, / (site path), or #"
    return None


def location_error(x):
    """Validate optional (lat, lon) coordinates on a place or house dict."""
    lat, lon = x.get("lat"), x.get("lon")
    if lat is None and lon is None:
        return None
    if lat is None or lon is None:
        missing = "lon" if lon is None else "lat"
        present = "lat" if lon is None else "lon"
        return f"has only '{present}' – add '{missing}' too, or remove both"
    for name, val, limit in (("lat", lat, 90), ("lon", lon, 180)):
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or abs(val) > limit:
            return f"{name} {val!r} is not a finite number within ±{limit} (write a plain number, e.g. 49.41)"
    return None


def house_slug_errors(keys):
    """Check house keys/slugs for empty or colliding /house/<slug>/ URLs."""
    by_slug = {}
    for k in keys:
        by_slug.setdefault(slugify(k), []).append(str(k))
    return [
        f"houses {', '.join(ks)}: collide on page URL /house/{s}/ – rename one slug"
        if s
        else f"house {', '.join(ks)}: slug has no letters or digits and cannot form a URL"
        for s, ks in by_slug.items()
        if len(ks) > 1 or not s
    ]


def house_number(key, d):
    return str(d.get("house_no") or key)


def house_number_errors(houses):
    """Validate house_no types and warn on duplicate house numbers without disambiguation."""
    errors, by_no = [], {}
    items = list(houses.items()) if isinstance(houses, dict) else [
        (h.get("slug") or h.get("house_no") or i, h) for i, h in enumerate(houses)
    ]
    by_key = dict(items)
    for k, d in items:
        errors += [
            f"house {k}: field '{p}' must be a string (\"12\"), not {type(d[p]).__name__}"
            for p in ("house_no", "part", "village")
            if p in d and d[p] is not None and not isinstance(d[p], str)
        ]
        part = str(d.get("part") or d.get("village") or "")
        by_no.setdefault((house_number(k, d), part), []).append(k)
    warnings = [
        f"houses {', '.join(map(str, ks))}: duplicate house no. {no}{f' ({part})' if part else ''} – "
        "different village/part or replacement house? Add 'village'/'part' or 'alt_house_no'"
        for (no, part), ks in by_no.items()
        if len(ks) > 1 and not all(by_key[k].get("alt_house_no") for k in ks)
    ]
    return errors, warnings


def jpeg_dimensions(data):
    """Return (width, height) from JPEG SOF header bytes without ImageMagick, or None if not JPEG."""
    if not data or data[:3] != b"\xff\xd8\xff":
        return None
    i = 2
    n = len(data)
    while i + 9 <= n and data[i] == 0xFF:
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if length < 2:
            return None
        i += 2 + length
    return None


def image_dimensions(path):
    """Read (width, height) of a JPEG file, or None if missing / not a JPEG."""
    try:
        with open(path, "rb") as f:
            return jpeg_dimensions(f.read())
    except FileNotFoundError:
        return None


def extent_sjtsk(bbox):
    """Build an S-JTSK (EPSG:5514) extent object from a [x0, y0, x1, y1] meter bbox."""
    return {"crs": "EPSG:5514", "bbox": [round(v, 1) for v in bbox]}


def extent_error(v):
    """Validate map extent: {"crs": "<str>", "bbox": [x0, y0, x1, y1]} with x0 < x1 and y0 < y1.
    Returns None when omitted (None) or valid, otherwise an error message.
    """
    if v is None:
        return None
    b = v.get("bbox") if isinstance(v, dict) else None
    nums = isinstance(b, list) and len(b) == 4 and all(
        isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) for c in b
    )
    if not (nums and b[0] < b[2] and b[1] < b[3] and isinstance(v.get("crs"), str) and v["crs"]):
        return (
            f"extent {str(v)[:80]!r} must be {{\"crs\": \"EPSG:5514\", \"bbox\": [x0, y0, x1, y1]}} "
            "with x0 < x1 and y0 < y1"
        )
    return None


def map_groups(maps):
    """Group maps by optional `group` key when 2 or more maps share a group."""
    by_group = {}
    for m in maps:
        if m.get("group"):
            by_group.setdefault(m["group"], []).append(m)
    return {g: ms for g, ms in by_group.items() if len(ms) > 1}


EXTENT_TOLERANCE = 0.01


def maps_overlap_error(maps, crops_dir):
    """Explain why a group of maps cannot be overlaid with an opacity slider, or None if compatible."""
    if not maps:
        return "no maps provided"
    missing = [m.get("img", "?") for m in maps if not m.get("extent")]
    if missing:
        return f"missing 'extent': {', '.join(missing)}"
    for m in maps:
        if err := extent_error(m.get("extent")):
            return f"{m['img']}: {err}"
    ref = maps[0]["extent"]["bbox"]
    tol = EXTENT_TOLERANCE * (ref[2] - ref[0])
    for m in maps:
        v = m["extent"]
        if v["crs"] != maps[0]["extent"]["crs"] or any(abs(a - b) > tol for a, b in zip(v["bbox"], ref)):
            return f"{m['img']} has a different extent than {maps[0]['img']}"
        dims = image_dimensions(os.path.join(crops_dir, m["img"] + ".jpg"))
        extent_ratio = (v["bbox"][2] - v["bbox"][0]) / (v["bbox"][3] - v["bbox"][1])
        if dims and dims[1] and abs((dims[0] / dims[1]) / extent_ratio - 1) > EXTENT_TOLERANCE:
            return f"{m['img']}: image {dims[0]}x{dims[1]} px does not match extent aspect ratio (cropped?)"
    return None


def maps_overlap_ok(maps, crops_dir):
    """Return True if all maps in the list share a compatible extent and aspect ratio for overlay."""
    return maps_overlap_error(maps, crops_dir) is None


_NUM_DATE = re.compile(r"\b(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\b")
_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_WORD_DATE = re.compile(
    r"\b(\d{1,2})\s+(" + "|".join(_MONTH_MAP) + r")\.?\s+(\d{4})\b",
    re.I,
)


def impossible_dates(text):
    """Find calendar-impossible dates in text (both '31 Feb 1873' and '31. 2. 1873' formats)."""
    bad = []
    s = str(text)
    for m in _NUM_DATE.finditer(s):
        d, mo, y = map(int, m.groups())
        try:
            datetime.date(y, mo, d)
        except ValueError:
            bad.append(m.group(0))
    for m in _WORD_DATE.finditer(s):
        d, mon, y = int(m.group(1)), _MONTH_MAP[m.group(2).lower()], int(m.group(3))
        try:
            datetime.date(y, mon, d)
        except ValueError:
            bad.append(m.group(0))
    return bad


def reversed_interval(start, end):
    """Return True when both start and end are 4-digit years and start > end."""
    s, e = str(start or "").strip(), str(end or "").strip()
    return bool(re.fullmatch(r"\d{4}", s) and re.fullmatch(r"\d{4}", e) and int(s) > int(e))


def reversed_span(text):
    """Return True for year spans like '1850-1820' or '1850–1820' where start > end."""
    m = re.fullmatch(r"\s*(\d{4})\s*[–-]\s*(\d{4})\s*", str(text or ""))
    return bool(m) and reversed_interval(*m.groups())


# Friendly error explanations for malformed JSON and Python data files
# (vzoha/dejiny-domu-skill v0.18.0, MIT).
ERROR_HINTS = [
    ("Expecting ',' delimiter", "missing comma between items"),
    ("Expecting ':' delimiter", "missing colon after key name"),
    ("Expecting property name enclosed in double quotes", "expected key name in double quotes (or extra comma before })"),
    ("Expecting value", "missing value (or extra comma before ] or })"),
    ("Unterminated string", "unclosed quotes"),
    ("unterminated string", "unclosed quotes"),
    ("unterminated triple-quoted string", "unclosed triple quotes"),
    ("Invalid control character", "raw newline or tab inside string – write \\n in JSON"),
    ("Invalid \\escape", "invalid backslash escape – write \\\\ for a literal backslash"),
    ("Extra data", "unexpected extra text after the end of the JSON data"),
    ("Illegal trailing comma", "extra trailing comma before ] or }"),
    ("invalid syntax. Perhaps you forgot a comma?", "missing comma between items"),
    ("unexpected indent", "unexpected indentation"),
    ("unindent does not match", "indentation does not match earlier lines"),
    ("unmatched", "extra closing bracket or parenthesis"),
    ("closing parenthesis", "mismatched brackets or parentheses"),
    ("was never closed", "bracket or parenthesis is never closed"),
    ("invalid character", "invalid character (for example curly quotes “” instead of \"\")"),
    ("name '", "unknown identifier – did you forget quotes around text?"),
    ("not UTF-8", "file is not UTF-8 encoded – save it as UTF-8"),
]


def _hint(message):
    return next((hint for pattern, hint in ERROR_HINTS if pattern in message), "syntax error")


def _short_path(path):
    return "/".join(str(path).replace("\\", "/").split("/")[-2:])


def _excerpt(line_text, col, width=100):
    """Trim long lines around column `col` (1-based); returns (snippet, adjusted_col)."""
    line_text = line_text.replace("\t", " ")
    col = max(1, min(col, len(line_text) + 1))
    if len(line_text) <= width:
        return line_text, col
    start = max(0, min(col - width // 2, len(line_text) - width))
    snippet = ("…" if start else "") + line_text[start:start + width] + ("…" if start + width < len(line_text) else "")
    return snippet, col - start + (1 if start else 0)


def format_file_error(path, text, line, col, message):
    """Format a friendly error message with file location, context lines, and caret under column."""
    loc = f"line {line}" + (f", column {col}" if col else "")
    msg = f"ERROR: {_short_path(path)} cannot be read – {loc}: {_hint(message)} ({message})"
    lines = text.splitlines()
    if 1 <= line <= len(lines):
        if line > 1:
            msg += f"\n  {line - 1:>5} | {_excerpt(lines[line - 2], len(lines[line - 2]) + 1)[0]}"
        snippet, adj_col = _excerpt(lines[line - 1], col or 1)
        msg += f"\n  {line:>5} | {snippet}"
        if col:
            msg += f"\n  {'':>5} | {' ' * (adj_col - 1)}^"
    return msg + "\nFix that spot in the file and run the tool again."


def _read_utf8(path):
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return raw.decode("utf-8-sig"), None
    except UnicodeDecodeError as e:
        line = raw.count(b"\n", 0, e.start) + 1
        col = e.start - (raw.rfind(b"\n", 0, e.start) + 1) + 1
        text = raw.decode("utf-8", errors="replace")
        return None, format_file_error(path, text, line, col, f"not UTF-8: {e.reason}")


def load_json(path, default):
    """Load JSON data file (e.g. data/*.json) -> (data, error_message)."""
    if not os.path.exists(path):
        return default, None
    text, err = _read_utf8(path)
    if err:
        return None, err
    try:
        return json.loads(text), None
    except json.JSONDecodeError as e:
        return None, format_file_error(path, text, e.lineno, e.colno, e.msg)


def load_py(path):
    """Load Python data file (data/people.py) -> (namespace, error_message) safely via AST without exec()."""
    import data_io

    text, err = _read_utf8(path)
    if err:
        return None, err
    try:
        ns = data_io.parse_people_text(text)
    except SyntaxError as e:
        return None, format_file_error(path, text, e.lineno or 0, e.offset, e.msg)
    except data_io.PeopleParseError as e:
        col = None if e.col_offset is None else e.col_offset + 1
        return None, format_file_error(path, text, e.lineno, col, e.orig_message)
    except Exception as e:  # noqa: BLE001
        return None, format_file_error(path, text, 0, None, f"{type(e).__name__}: {e}")
    return ns, None

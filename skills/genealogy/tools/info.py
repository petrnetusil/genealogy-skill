#!/usr/bin/env python3
"""Compact CLI query tool over genealogy project data and a derived SQLite FTS5 cache.

Usage (from the project root):
  python3 -I tools/info.py person <k>              – person details, relatives, SIDE/SAME/ISSUES, records, log
  python3 -I tools/info.py record <key>            – record + volume + transcript + frame + citing people + log
  python3 -I tools/info.py volume <id|call_no>     – volume details, orientation, searched ranges and records
  python3 -I tools/info.py search <text...>        – full-text search across data, plans, reference docs and log
  python3 -I tools/info.py status <line>           – line summary from STATUS.md, plans, ISSUES and log
  python3 -I tools/info.py overview                – compact overview of counts, lines and references
  python3 -I tools/info.py index                   – build/refresh local cache work/index.sqlite (FTS5)

Optional flags:
  --full            do not truncate long lists or texts
  --short           for `person`, `record`, `search`: core fields only (<= ~600 chars per item) – for helpers
  --data <dir>      alternate data folder (default data/)
  --db <file>       path to SQLite cache (default work/index.sqlite)
  --no-cache        for `search`: skip SQLite cache and search in memory
  --force           for `index`: rebuild cache even if source mtimes did not change
"""
import argparse
import glob
import json
import os
import re
import sqlite3
import sys
import time

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import data_io as dio  # noqa: E402
import kekule as ke  # noqa: E402

SCHEMA_VERSION = "2"
_SKIPPED_PLANS = {"queue.md", "weak_links.md"}
_GENERIC_WORDS = {
    "State", "Regional", "Archive", "Archives", "Collection", "Roman", "Catholic",
    "Slovakia", "Czech", "Republic", "Church", "Synagogue", "Parish", "Register",
    "Registers", "Births", "Baptisms", "Marriages", "Deaths", "Burials", "Taufen",
    "Index", "Census", "Rijksarchief", "Sbírka", "Státní", "Východočeského",
    "Hradec", "Králové",
}
_NOT_BEFORE_RE = re.compile(
    r"(?:img|image|p|pp|page|fol|no|entry|sn|str|č|pag|list|s|zápis|zápisy|čp)\.?\s*$",
    re.I,
)
_LOG_STEP_RE = re.compile(
    r"(?<!\w)(?:Next(?:\s+step)?(?::|\s+online|\s+in-person|\s+round)|Remaining:|Unsearched:|Follow-up:|To\s+do:)",
    re.I,
)
_RESOLVED_PREFIXES = ("resolved", "decided", "closed", "done")


def shorten(text, limit=120):
    """Collapse whitespace and truncate single-line text to at most `limit` characters."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t if len(t) <= limit else t[: limit - 1] + "…"


def _root_for_data(data_dir, root_dir=None):
    if root_dir:
        return os.path.abspath(root_dir)
    if os.path.abspath(data_dir) == os.path.abspath(dio.DATA):
        return dio.ROOT
    return os.path.dirname(os.path.abspath(data_dir))


def _default_plans_dir(data_dir, root_dir=None):
    return os.path.join(_root_for_data(data_dir, root_dir), "plans")


def _default_docs_dir(data_dir, root_dir=None):
    return os.path.join(_root_for_data(data_dir, root_dir), "reference")


def _default_db_path(data_dir, root_dir=None):
    return os.path.join(_root_for_data(data_dir, root_dir), "work", "index.sqlite")


def volume_call_numbers(vol):
    """Return call numbers / shelfmarks of a volume (matching `tools/searched_books.py`)."""
    t = (vol or {}).get("title", "")
    out = []
    m = re.search(r"(?:sign|sig|call\s*no|shelfmark)\.?:?\s*([\w-]+)", t, re.I)
    if m:
        out.append(m.group(1))
    out += ["DGS " + x for x in re.findall(r"DGS\s*(\d+)", t)]
    out += re.findall(r"(?:book|kniha)\s+\d+", t, re.I)
    return out


def _volume_places(vol):
    words = re.findall(
        r"[A-ZÀ-ÖØ-ÞČĎĚŇŘŠŤŮŽ][a-zß-öø-ÿčďěňřšťůž]{2,}",
        (vol.get("description", "") + " " + vol.get("title", "")),
    )
    return {w[:5].lower() for w in words if w not in _GENERIC_WORDS}


def log_row_belongs_to_volume(row, volume_id, vol):
    """Return True if a `research_log.md` row belongs to `volume_id`."""
    text = " | ".join(row.get(k, "") for k in ("source", "range", "citation"))
    low = text.lower()
    if len(volume_id) >= 6 and volume_id.lower() in low:
        return True
    sigs = volume_call_numbers(vol)
    places_ = _volume_places(vol)
    for sig in sigs:
        for m in re.finditer(r"(?<![\w-])" + re.escape(sig) + r"(?![\w-]|[.,]\d)", text):
            if _NOT_BEFORE_RE.search(text[: m.start()]):
                continue
            if "-" in sig or " " in sig or len(sig) >= 4:
                return True
            if any(pl in low for pl in places_):
                return True
    return False


def _crop_paths(key, rec, root_dir):
    extra = [rec["crop"]] if rec and isinstance(rec.get("crop"), str) and rec["crop"] else []
    names = dict.fromkeys([key] + extra)
    found = []
    for name in names:
        for folder in ("crops", "sources"):
            p = os.path.join(root_dir, folder, name + ".jpg")
            if os.path.exists(p):
                found.append(f"{folder}/{name}.jpg")
    return found


def _tracked_files(data_dir, plans_dir, docs_dir=None):
    """Return list of indexed files `[(rel_path, abs_path)]`."""
    files = []
    for fn in (
        "people.py",
        "records.json",
        "volumes.json",
        "transcripts.json",
        "research_log.md",
        "STATUS.md",
    ):
        p = os.path.join(data_dir, fn)
        if os.path.exists(p):
            files.append((f"data/{fn}", p))
    if plans_dir and os.path.isdir(plans_dir):
        for p in sorted(glob.glob(os.path.join(plans_dir, "*.md"))):
            fn = os.path.basename(p)
            if fn in _SKIPPED_PLANS:
                continue
            files.append((f"plans/{fn}", p))
    if docs_dir and os.path.isdir(docs_dir):
        for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
            files.append((f"reference/{os.path.basename(p)}", p))
    return files


def _files_fingerprint(data_dir, plans_dir, docs_dir=None):
    out = {}
    for rel, p in _tracked_files(data_dir, plans_dir, docs_dir):
        st = os.stat(p)
        out[rel] = [st.st_size, int(st.st_mtime_ns)]
    return out


def _db_up_to_date(db_path, data_dir, plans_dir, docs_dir=None):
    if not os.path.exists(db_path):
        return False
    try:
        conn = sqlite3.connect(db_path)
        try:
            rows = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        finally:
            conn.close()
        if rows.get("schema_version") != SCHEMA_VERSION:
            return False
        saved = json.loads(rows.get("files_json", "{}"))
        return saved == _files_fingerprint(data_dir, plans_dir, docs_dir)
    except Exception:
        return False


def build_index(db_path=None, data_dir=None, plans_dir=None, root_dir=None, force=False, docs_dir=None):
    """Build or refresh the SQLite FTS5 cache from `data/`, optional `plans/` and `reference/`."""
    data_dir = data_dir or dio.DATA
    plans_dir = plans_dir if plans_dir is not None else _default_plans_dir(data_dir, root_dir)
    docs_dir = docs_dir if docs_dir is not None else _default_docs_dir(data_dir, root_dir)
    db_path = db_path or _default_db_path(data_dir, root_dir)
    t0 = time.perf_counter()

    if not force and _db_up_to_date(db_path, data_dir, plans_dir, docs_dir):
        return {"rebuilt": False, "db_path": db_path, "ms": round((time.perf_counter() - t0) * 1000, 1)}

    people = dio.load_people(data_dir=data_dir)
    P = people["P"]
    SIDE = people["SIDE"]
    LINES = people["LINES"]
    volumes = dio.load_volumes(data_dir=data_dir)
    records = dio.load_records(data_dir=data_dir)
    transcripts = dio.load_transcripts(data_dir=data_dir)
    log_rows = dio.load_research_log(data_dir=data_dir)

    rg = ke.line_gen(LINES) if LINES else 3
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    tmp_path = f"{db_path}.{os.getpid()}.tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    replaced = False
    try:
        conn = sqlite3.connect(tmp_path)
        try:
            cur = conn.cursor()
            cur.executescript(
                """
                CREATE TABLE meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE people (
                    k INTEGER PRIMARY KEY,
                    n TEXT NOT NULL,
                    y TEXT,
                    st TEXT,
                    occ TEXT,
                    line INTEGER,
                    side INTEGER,
                    f_json TEXT,
                    r_json TEXT,
                    note TEXT,
                    summary TEXT
                );
                CREATE TABLE records (
                    key TEXT PRIMARY KEY,
                    volume TEXT,
                    image TEXT,
                    kind TEXT,
                    date TEXT,
                    title TEXT,
                    summary TEXT,
                    link TEXT,
                    read_by TEXT,
                    verified_by_json TEXT
                );
                CREATE TABLE record_people (
                    key TEXT NOT NULL,
                    k INTEGER NOT NULL,
                    source TEXT NOT NULL,
                    PRIMARY KEY (key, k, source)
                );
                CREATE TABLE volumes (
                    key TEXT PRIMARY KEY,
                    archive TEXT,
                    portal TEXT,
                    title TEXT,
                    description TEXT,
                    images INTEGER,
                    url TEXT,
                    orientation_json TEXT
                );
                CREATE TABLE transcripts (
                    key TEXT PRIMARY KEY,
                    orig TEXT,
                    translation TEXT
                );
                CREATE TABLE research_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    num INTEGER NOT NULL,
                    date TEXT,
                    source TEXT,
                    span TEXT,
                    searched TEXT,
                    result TEXT,
                    citation TEXT
                );
                CREATE VIRTUAL TABLE search_fts USING fts5(
                    kind,
                    obj_id,
                    title,
                    body,
                    extra,
                    tokenize='unicode61 remove_diacritics 2'
                );
                CREATE INDEX idx_records_volume ON records(volume);
                CREATE INDEX idx_rp_k ON record_people(k);
                CREATE INDEX idx_log_num ON research_log(num);
                """
            )

            fts_rows = []
            people_rows = []
            rp_rows = set()

            for k, p in P.items():
                line_k = ke.line_of(k, rg)
                side_v = ke.side(k, rg)
                f_list = p.get("f", [])
                r_list = p.get("r", [])
                people_rows.append((
                    k,
                    p.get("n", ""),
                    p.get("y", ""),
                    p.get("st", ""),
                    p.get("occ", ""),
                    line_k,
                    side_v,
                    json.dumps(f_list, ensure_ascii=False),
                    json.dumps(r_list, ensure_ascii=False),
                    p.get("note", ""),
                    p.get("summary", ""),
                ))
                for r_key in r_list:
                    rp_rows.add((r_key, k, "P"))
                body = " | ".join(
                    x for x in [
                        p.get("y", ""),
                        p.get("occ", ""),
                        " ".join(str(f) for f in f_list),
                        p.get("note", ""),
                        p.get("summary", ""),
                    ] if x
                )
                fts_rows.append(("person", str(k), f"{k} {p.get('n', '')}", body, p.get("st", "")))

            cur.executemany(
                "INSERT INTO people (k, n, y, st, occ, line, side, f_json, r_json, note, summary) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                people_rows,
            )

            for idx, s in enumerate(SIDE, 1):
                k_ref = s.get("k", 0)
                for r_key in s.get("r", []):
                    if isinstance(k_ref, int):
                        rp_rows.add((r_key, k_ref, "SIDE"))
                fts_rows.append((
                    "side",
                    f"k={k_ref}#{idx}",
                    s.get("n", ""),
                    s.get("t", ""),
                    " ".join(s.get("r", [])),
                ))

            rec_rows = []
            for rec in records:
                key = rec.get("key", "")
                verified = rec.get("verified_by", [])
                if isinstance(verified, str):
                    verified = [verified]
                rec_rows.append((
                    key,
                    rec.get("volume", ""),
                    str(rec.get("image", "")) if rec.get("image") is not None else "",
                    rec.get("kind", ""),
                    rec.get("date", ""),
                    rec.get("title", ""),
                    rec.get("summary", ""),
                    rec.get("link", ""),
                    rec.get("read_by", ""),
                    json.dumps(verified, ensure_ascii=False),
                ))
                fts_rows.append((
                    "record",
                    key,
                    f"{rec.get('title', '')} ({rec.get('date', '')})",
                    f"{key} {rec.get('summary', '')}",
                    f"{rec.get('volume', '')} img.{rec.get('image', '')}",
                ))
            cur.executemany(
                "INSERT INTO records (key, volume, image, kind, date, title, summary, link, read_by, verified_by_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
                rec_rows,
            )
            cur.executemany(
                "INSERT OR IGNORE INTO record_people (key, k, source) VALUES (?,?,?)",
                sorted(rp_rows),
            )

            vol_rows = []
            for key, s in volumes.items():
                orients = s.get("orientation", [])
                images = s.get("images")
                vol_rows.append((
                    key,
                    s.get("archive", ""),
                    s.get("portal", ""),
                    s.get("title", ""),
                    s.get("description", ""),
                    images if isinstance(images, int) else None,
                    s.get("url", ""),
                    json.dumps(orients, ensure_ascii=False),
                ))
                fts_rows.append((
                    "volume",
                    key,
                    s.get("title", ""),
                    f"{key} {s.get('archive', '')} {s.get('description', '')} {' '.join(orients)}",
                    s.get("portal", ""),
                ))
            cur.executemany(
                "INSERT INTO volumes (key, archive, portal, title, description, images, url, orientation_json) VALUES (?,?,?,?,?,?,?,?)",
                vol_rows,
            )

            tr_rows = []
            for key, tr in transcripts.items():
                orig = tr.get("orig", "")
                translation = tr.get("translation", "")
                tr_rows.append((key, orig, translation))
                fts_rows.append(("transcript", key, key, f"{orig}\n{translation}", ""))
            cur.executemany("INSERT INTO transcripts (key, orig, translation) VALUES (?,?,?)", tr_rows)

            log_db_rows = []
            for r in log_rows:
                log_db_rows.append((
                    r["num"], r["date"], r["source"], r["range"], r["searched"], r["result"], r["citation"],
                ))
                fts_rows.append((
                    "log",
                    str(r["num"]),
                    f"{r['date']} | {r['source']}",
                    f"{r['range']} | {r['searched']} | {r['result']}",
                    r["citation"],
                ))
            cur.executemany(
                "INSERT INTO research_log (num, date, source, span, searched, result, citation) VALUES (?,?,?,?,?,?,?)",
                log_db_rows,
            )

            status_path = os.path.join(data_dir, "STATUS.md")
            if os.path.exists(status_path):
                with open(status_path, encoding="utf-8-sig", errors="replace") as f:
                    fts_rows.append(("status", "STATUS.md", "data/STATUS.md", f.read(), ""))

            if plans_dir and os.path.isdir(plans_dir):
                for p in sorted(glob.glob(os.path.join(plans_dir, "*.md"))):
                    fn = os.path.basename(p)
                    if fn in _SKIPPED_PLANS:
                        continue
                    with open(p, encoding="utf-8-sig", errors="replace") as f:
                        text = f.read()
                    fts_rows.append(("plan", fn, fn, text, ""))

            if docs_dir and os.path.isdir(docs_dir):
                for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
                    fn = os.path.basename(p)
                    with open(p, encoding="utf-8-sig", errors="replace") as f:
                        text = f.read()
                    fts_rows.append(("reference", fn, f"reference/{fn}", text, ""))

            cur.executemany(
                "INSERT INTO search_fts (kind, obj_id, title, body, extra) VALUES (?,?,?,?,?)",
                fts_rows,
            )

            fingerprint = _files_fingerprint(data_dir, plans_dir, docs_dir)
            cur.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                [
                    ("schema_version", SCHEMA_VERSION),
                    ("built_at", time.strftime("%Y-%m-%dT%H:%M:%S")),
                    ("files_json", json.dumps(fingerprint, ensure_ascii=False)),
                ],
            )
            conn.commit()
        finally:
            conn.close()

        os.replace(tmp_path, db_path)
        replaced = True
    finally:
        if not replaced and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    return {
        "rebuilt": True,
        "db_path": db_path,
        "ms": round((time.perf_counter() - t0) * 1000, 1),
        "counts": {
            "people": len(people_rows),
            "records": len(rec_rows),
            "volumes": len(vol_rows),
            "transcripts": len(tr_rows),
            "log": len(log_db_rows),
            "fts": len(fts_rows),
        },
    }


def find_volume(volumes, query):
    """Find a volume by key or call number. Returns `(matched_key_or_None, candidates)`."""
    q = query.strip()
    ql = q.lower()
    if q in volumes:
        return q, [(q, volumes[q])]
    for k, s in volumes.items():
        if k.lower() == ql:
            return k, [(k, s)]
    exact_sig = [(k, s) for k, s in volumes.items() if any(sig.lower() == ql for sig in volume_call_numbers(s))]
    if len(exact_sig) == 1:
        return exact_sig[0][0], exact_sig
    if exact_sig:
        return None, exact_sig
    partial = [
        (k, s) for k, s in volumes.items()
        if ql in k.lower() or ql in s.get("title", "").lower() or (len(ql) >= 6 and ql in s.get("url", "").lower())
    ]
    if len(partial) == 1:
        return partial[0][0], partial
    return None, partial


def _short_desc(P, SAME, j):
    """`j Name (years, st)` or None when person is absent from P (resolves SAME aliases)."""
    j_res = SAME.get(j, j) if j not in P else j
    if j_res not in P:
        return None
    o = P[j_res]
    return f"{j_res} {shorten(o.get('n', '?'), 40)} ({o.get('y', '')}, {o.get('st', 'unk')})"


def _format_person_short(k, p, P, SAME, line_k, same_note):
    """Core person summary within ~600 chars: name, years, status, 1-line family, shortened facts, record keys."""
    hdr = f"Person {k}: {p.get('n', '?')} ({p.get('y', '')}) [st={p.get('st', 'unk')}]"
    if p.get("occ"):
        hdr += f", occ={shorten(p['occ'], 40)}"
    if line_k:
        hdr += f", line={line_k}"
    if same_note:
        hdr += f" {same_note}"
    family = []
    for role, j in (("father", 2 * k), ("mother", 2 * k + 1)):
        family.append(f"{role} {_short_desc(P, SAME, j) or f'{j} missing'}")
    if k >= 2:
        for role, j in (("spouse", k ^ 1), ("child", k // 2)):
            desc = _short_desc(P, SAME, j)
            if desc:
                family.append(f"{role} {desc}")
    if p.get("children"):
        family.append("children " + ", ".join(f"{shorten(c.get('n'), 25)} ({c.get('y', '')})" for c in p["children"][:4]))
    lines = [hdr, "Family: " + " | ".join(family)]
    facts = p.get("f", [])
    if facts:
        txt = shorten("; ".join(shorten(f, 60) for f in facts[:4]), 200)
        lines.append("Facts: " + txt + (f" (+{len(facts) - 4})" if len(facts) > 4 else ""))
    r_keys = p.get("r", [])
    recs = ", ".join(r_keys[:6]) + (f" … (+{len(r_keys) - 6})" if len(r_keys) > 6 else "")
    lines.append(f"Records ({len(r_keys)}): " + (recs or "none"))
    return "\n".join(lines)


def format_person(k, data_dir=None, root_dir=None, full=False, short=False):
    """Build a compact overview of person `k` (`short` = core only, <= ~600 chars)."""
    data_dir = data_dir or dio.DATA
    root_dir = _root_for_data(data_dir, root_dir)
    people = dio.load_people(data_dir=data_dir)
    P = people["P"]
    SAME = people["SAME"]
    SIDE = people["SIDE"]
    LINES = people["LINES"]
    ISSUES = people["ISSUES"]
    HYPOTHESES = people["HYPOTHESES"]

    same_note = None
    orig_k = k
    if k not in P and k in SAME:
        same_note = f"(SAME alias: {k} → {SAME[k]})"
        k = SAME[k]
    if k not in P:
        raise KeyError(f"Person {orig_k} is not in data/people.py")

    p = P[k]
    rg = ke.line_gen(LINES) if LINES else 3
    line_k = ke.line_of(k, rg)
    line_name = LINES.get(line_k, ("", ""))[0] if line_k in LINES else ""
    if short:
        return _format_person_short(k, p, P, SAME, line_k, same_note)
    aliases = [a for a, target in sorted(SAME.items()) if target == k]

    volumes = dio.load_volumes(data_dir=data_dir)
    records_by = {z["key"]: z for z in dio.load_records(data_dir=data_dir)}
    log_rows = dio.load_research_log(data_dir=data_dir)

    lines = []
    header = f"Person {k}: {p.get('n', '?')} ({p.get('y', '')}) [st={p.get('st', 'unk')}]"
    if p.get("occ"):
        header += f", occ={p['occ']}"
    if line_k:
        header += f", line={line_k}" + (f" ({line_name})" if line_name else "")
    if same_note:
        header += f" {same_note}"
    lines.append(header)
    if aliases:
        lines.append(f"  SAME aliases in tree: {', '.join(str(a) for a in aliases)}")
    if p.get("children"):
        lines.append("  Children: " + ", ".join(f"{c.get('n')} ({c.get('y', '')})" for c in p["children"]))

    relatives = []
    if k >= 2:
        for role, j in (("child", k // 2), ("spouse", k ^ 1)):
            j_res = SAME.get(j, j) if j not in P else j
            if j_res in P:
                o = P[j_res]
                relatives.append(f"{role}: {j_res} {o.get('n', '?')} ({o.get('y', '')}, {o.get('st', 'unk')})")
    for role, j in (("father", 2 * k), ("mother", 2 * k + 1)):
        j_res = SAME.get(j, j) if j not in P else j
        if j_res in P:
            o = P[j_res]
            relatives.append(f"{role}: {j_res} {o.get('n', '?')} ({o.get('y', '')}, {o.get('st', 'unk')})")
        else:
            relatives.append(f"{role}: {j} (missing)")
    lines.append("Relatives: " + " | ".join(relatives))

    facts = p.get("f", [])
    if facts:
        max_f = len(facts) if full else 6
        lines.append("Facts:")
        for f in facts[:max_f]:
            lines.append(f"  - {f if full else shorten(f, 140)}")
        if len(facts) > max_f:
            lines.append(f"  … (+{len(facts) - max_f} more facts, use --full)")

    if p.get("note"):
        lines.append("Note: " + (p["note"] if full else shorten(p["note"], 240)))
    if p.get("summary"):
        lines.append("Summary: " + (p["summary"] if full else shorten(p["summary"], 200)))

    k_all = {k, *aliases}
    side_hits = [s for s in SIDE if s.get("k") in k_all]
    if side_hits:
        max_s = len(side_hits) if full else 5
        lines.append(f"SIDE ({len(side_hits)}):")
        for s in side_hits[:max_s]:
            lines.append(f"  - {s.get('n', '')}: {s.get('t', '') if full else shorten(s.get('t', ''), 120)}")
        if len(side_hits) > max_s:
            lines.append(f"  … (+{len(side_hits) - max_s} more SIDE entries)")

    iss_hits = []
    k_alt = "|".join(str(x) for x in sorted(k_all))
    clean_name = re.sub(r"\(.*?\)", "", p.get("n", "")).strip()
    surname_norm = dio.norm(clean_name.split()[-1]) if clean_name else ""
    k_re = re.compile(rf"(?:\(({k_alt})\)|`({k_alt})`|\b(?:person|Kekul[eé]|k=)\s*({k_alt})\b)", re.I)
    for iss in ISSUES:
        if not isinstance(iss, (list, tuple)) or len(iss) < 2:
            continue
        ids = iss[2] if len(iss) > 2 and isinstance(iss[2], list) else []
        if any(x in ids for x in k_all):
            iss_hits.append(iss)
        elif not ids and (k_re.search(f"{iss[0]} {iss[1]}") or (len(surname_norm) >= 4 and surname_norm in dio.norm(iss[0]))):
            iss_hits.append(iss)
    if iss_hits:
        lines.append(f"ISSUES ({len(iss_hits)}):")
        for iss in iss_hits[: (len(iss_hits) if full else 4)]:
            lines.append(f"  - {shorten(iss[0], 80)} → {shorten(iss[1], 110)}")

    hyp_hits = [
        h for h in HYPOTHESES
        if isinstance(h, dict) and (h.get("line") == line_k or k_re.search(json.dumps(h, ensure_ascii=False)))
    ]
    if hyp_hits:
        lines.append(f"HYPOTHESES ({len(hyp_hits)}): " + "; ".join(h.get("title", "") for h in hyp_hits))

    r_keys = p.get("r", [])
    lines.append(f"Cited records ({len(r_keys)}):")
    max_r = len(r_keys) if full else 8
    for rk in r_keys[:max_r]:
        z = records_by.get(rk)
        if not z:
            lines.append(f"  - {rk} (MISSING in records.json)")
            continue
        vol_id = z.get("volume", "")
        vol = volumes.get(vol_id, {})
        sigs = volume_call_numbers(vol)
        vol_label = f"{vol_id}" + (f" ({sigs[0]})" if sigs else "")
        crops = _crop_paths(rk, z, root_dir)
        crop_txt = crops[0] if crops else "no crop"
        lines.append(
            f"  - {rk} [{z.get('kind', '?')} {z.get('date', '')}] {vol_label} img.{z.get('image', '?')} | {crop_txt} | {shorten(z.get('summary', ''), 95)}"
        )
    if len(r_keys) > max_r:
        lines.append(f"  … (+{len(r_keys) - max_r} more records, use --full)")

    name_norm = dio.norm(clean_name, keep_spaces=True)
    name_words = [w for w in name_norm.split() if len(w) >= 3]
    log_hits = []
    r_set = set(r_keys)
    id_re = (
        re.compile(rf"(?:\({k}\)|`{k}`|\b(?:person|Kekul[eé]|k=)\s*{k}\b)", re.I)
        if k >= 10
        else re.compile(rf"\b(?:person|Kekul[eé]|k=)\s*{k}\b", re.I)
    )
    for row in log_rows:
        txt = f"{row['source']} {row['range']} {row['searched']} {row['result']} {row['citation']}"
        cit_words = {c.strip() for c in row["citation"].split(",")}
        hit = bool(r_set & cit_words) or any(rk in txt for rk in r_set)
        if not hit and id_re.search(txt):
            hit = True
        if not hit and len(name_words) >= 2:
            tn = dio.norm(txt, keep_spaces=True)
            if all(w in tn for w in name_words[:2]):
                hit = True
        if hit:
            log_hits.append(row)
    if log_hits:
        max_d = len(log_hits) if full else 5
        lines.append(f"Research log ({len(log_hits)} mentions, latest):")
        for row in log_hits[-max_d:]:
            lines.append(f"  - #{row['num']} ({row['date']}): {shorten(row['result'] or row['searched'], 115)}")
        if len(log_hits) > max_d:
            lines.append(f"  … (+{len(log_hits) - max_d} older log rows, use --full)")
    else:
        lines.append("Research log: no direct mentions")

    return "\n".join(lines)


def format_record(key, data_dir=None, root_dir=None, full=False, short=False):
    """Build a compact overview of record `key` (`short` = core only, <= ~600 chars)."""
    data_dir = data_dir or dio.DATA
    root_dir = _root_for_data(data_dir, root_dir)
    records = dio.load_records(data_dir=data_dir)
    z = next((item for item in records if item.get("key") == key), None)
    if z is None:
        raise KeyError(f"Record `{key}` is not in data/records.json")

    volumes = dio.load_volumes(data_dir=data_dir)
    transcripts = dio.load_transcripts(data_dir=data_dir)
    highlights = dio.load_highlights(data_dir=data_dir)
    people = dio.load_people(data_dir=data_dir)
    log_rows = dio.load_research_log(data_dir=data_dir)

    vol_id = z.get("volume", "")
    vol = volumes.get(vol_id, {})
    tr = transcripts.get(key, {})
    hl = highlights.get(key, {})
    crops = _crop_paths(key, z, root_dir)

    if short:
        verified = z.get("verified_by", [])
        verified = ", ".join(verified) if isinstance(verified, list) else verified
        people_p = [f"{k} {shorten(p.get('n', '?'), 30)}" for k, p in sorted(people["P"].items()) if key in p.get("r", [])]
        return "\n".join([
            f"Record {key}: {shorten(z.get('title', ''), 70)} [{z.get('kind', '?')} {z.get('date', '')}] "
            f"{vol_id} img.{z.get('image', '?')}",
            f"  Crop: {crops[0] if crops else 'missing'} | frame: {'yes' if hl else 'missing'} | "
            f"transcript: {'yes' if tr else 'missing'} | read_by={shorten(z.get('read_by', '–'), 40)} | verified_by={shorten(verified or '–', 60)}",
            "  Summary: " + shorten(z.get("summary", ""), 160),
            "  People: " + (", ".join(people_p[:5]) or "none") + (f" (+{len(people_p) - 5})" if len(people_p) > 5 else ""),
        ])

    lines = [
        f"Record: {key}",
        f"  Title: {z.get('title', '')} | Kind: {z.get('kind', '?')} | Date: {z.get('date', '')}",
        f"  Volume: {vol_id} | Image: {z.get('image', '?')} | Portal: {vol.get('portal', '?')}",
    ]
    if vol:
        lines.append(f"  Book: {vol.get('title', '')} ({vol.get('archive', '')})")
    if z.get("link") or vol.get("url"):
        lines.append(f"  Link: {z.get('link') or vol.get('url')}")
    lines.append("  Crops: " + (", ".join(crops) if crops else "missing"))
    if hl:
        lines.append(f"  Frame: boxes={hl.get('boxes')} status={hl.get('status', '')}" + (f" note={hl.get('note')}" if hl.get("note") else ""))
    else:
        lines.append("  Frame: missing in highlights.json")
    if z.get("read_by") or z.get("verified_by"):
        verified = z.get("verified_by", [])
        if isinstance(verified, list):
            verified = ", ".join(verified)
        lines.append(f"  Read/Verified: read_by={z.get('read_by', '–')} | verified_by={verified or '–'}")
    lines.append("  Summary: " + (z.get("summary", "") if full else shorten(z.get("summary", ""), 260)))

    if tr:
        orig = tr.get("orig", "")
        translation = tr.get("translation", "")
        lines.append("Transcript (orig): " + (orig if full else shorten(orig, 260)))
        lines.append("Translation: " + (translation if full else shorten(translation, 260)))
    else:
        lines.append("Transcript: missing in transcripts.json")

    people_p = [(k, p) for k, p in sorted(people["P"].items()) if key in p.get("r", [])]
    people_s = [s for s in people["SIDE"] if key in s.get("r", [])]
    lines.append(
        "Citing people (P): "
        + (", ".join(f"{k} {p.get('n', '?')} ({p.get('y', '')})" for k, p in people_p) or "none")
    )
    if people_s:
        lines.append("Citing SIDE: " + "; ".join(f"at {s.get('k')}: {s.get('n', '')}" for s in people_s[:5]))

    log_hits = [r for r in log_rows if key in r["raw"]]
    if log_hits:
        lines.append(f"Research log ({len(log_hits)}):")
        for r in log_hits[: (len(log_hits) if full else 4)]:
            lines.append(f"  - #{r['num']} ({r['date']}): {shorten(r['result'], 120)}")
    return "\n".join(lines)


def format_volume(query, data_dir=None, full=False):
    """Build a volume overview (details, orientation, searched log ranges, records)."""
    data_dir = data_dir or dio.DATA
    volumes = dio.load_volumes(data_dir=data_dir)
    key, candidates = find_volume(volumes, query)
    if not key:
        if not candidates:
            raise KeyError(f"Volume `{query}` not found in data/volumes.json")
        lines = [f"Multiple volumes match `{query}` ({len(candidates)}):"]
        for k, s in candidates[:15]:
            lines.append(f"  - {k}: {shorten(s.get('title', ''), 80)} | {shorten(s.get('description', ''), 60)}")
        return "\n".join(lines)

    s = volumes[key]
    records = [z for z in dio.load_records(data_dir=data_dir) if z.get("volume") == key]
    records.sort(key=lambda z: (int(z["image"]) if str(z.get("image", "")).isdigit() else 999999, z.get("date", "")))
    log_rows = [r for r in dio.load_research_log(data_dir=data_dir) if log_row_belongs_to_volume(r, key, s)]

    lines = [
        f"Volume: {key} | Portal: {s.get('portal', '?')} | Images: {s.get('images', '?')}",
        f"  Archive: {s.get('archive', '')}",
        f"  Title: {s.get('title', '')}",
        f"  Description: {s.get('description', '') if full else shorten(s.get('description', ''), 180)}",
    ]
    if s.get("url"):
        lines.append(f"  URL: {s['url']}")

    orients = s.get("orientation", [])
    if orients:
        lines.append(f"Orientation ({len(orients)}):")
        for o in orients:
            lines.append(f"  - {o}")
    else:
        lines.append("Orientation: not recorded in volumes.json")

    lines.append(f"Searched ranges in log ({len(log_rows)}):")
    max_l = len(log_rows) if full else 8
    for r in log_rows[-max_l:]:
        lines.append(f"  - #{r['num']} ({r['date']}): range={shorten(r['range'], 70)} | {shorten(r['result'], 90)}")
    if len(log_rows) > max_l:
        lines.append(f"  … (+{len(log_rows) - max_l} older log rows, use --full)")

    lines.append(f"Records in volume ({len(records)}):")
    max_z = len(records) if full else 12
    for z in records[:max_z]:
        lines.append(f"  - img.{str(z.get('image', '?')):>4} | {z.get('kind', '?')} | {z.get('date', ''):<12} | {z['key']} – {shorten(z.get('title', ''), 60)}")
    if len(records) > max_z:
        lines.append(f"  … (+{len(records) - max_z} more records, use --full)")

    return "\n".join(lines)


def _fts_query_expr(query):
    """Convert user query to a safe FTS5 prefix-phrase expression."""
    tokens = [t.strip() for t in re.split(r"\s+", query.strip()) if t.strip()]
    if not tokens:
        return ""
    parts = []
    for tok in tokens:
        escaped = tok.replace('"', '""')
        parts.append(f'"{escaped}"*')
    return " AND ".join(parts)


def _search_fts(query, db_path, data_dir, plans_dir, full=False, docs_dir=None):
    if not _db_up_to_date(db_path, data_dir, plans_dir, docs_dir):
        build_index(db_path=db_path, data_dir=data_dir, plans_dir=plans_dir, docs_dir=docs_dir, force=True)

    expr = _fts_query_expr(query)
    if not expr:
        return {}
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT kind, obj_id, title, body, extra, bm25(search_fts) AS rank
            FROM search_fts
            WHERE search_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (expr, 500 if full else 120),
        ).fetchall()
    finally:
        conn.close()

    groups = {}
    for kind, obj_id, title, body, extra, _rank in rows:
        groups.setdefault(kind, []).append((obj_id, title, body, extra))
    return groups


def _search_memory(query, data_dir, plans_dir, docs_dir=None):
    words = [dio.norm(w) for w in re.split(r"\s+", query.strip()) if dio.norm(w)]
    if not words:
        return {}
    matches = lambda txt: (nt := dio.norm(txt)) and all(w in nt for w in words)

    people = dio.load_people(data_dir=data_dir)
    volumes = dio.load_volumes(data_dir=data_dir)
    records = dio.load_records(data_dir=data_dir)
    transcripts = dio.load_transcripts(data_dir=data_dir)
    log_rows = dio.load_research_log(data_dir=data_dir)

    groups = {}
    for k, p in people["P"].items():
        body = f"{k} {p.get('n', '')} {p.get('y', '')} {p.get('occ', '')} {' '.join(str(x) for x in p.get('f', []))} {p.get('note', '')} {p.get('summary', '')}"
        if matches(body):
            groups.setdefault("person", []).append((str(k), f"{k} {p.get('n', '')}", body, p.get("st", "")))

    for idx, s in enumerate(people["SIDE"], 1):
        body = f"{s.get('n', '')} {s.get('t', '')} {' '.join(s.get('r', []))}"
        if matches(body):
            groups.setdefault("side", []).append((f"k={s.get('k')}#{idx}", s.get("n", ""), s.get("t", ""), ""))

    for z in records:
        key = z.get("key", "")
        body = f"{key} {z.get('title', '')} {z.get('date', '')} {z.get('summary', '')}"
        if matches(body):
            groups.setdefault("record", []).append((key, f"{z.get('title', '')} ({z.get('date', '')})", z.get("summary", ""), z.get("volume", "")))

    for key, tr in transcripts.items():
        body = f"{key} {tr.get('orig', '')} {tr.get('translation', '')}"
        if matches(body):
            groups.setdefault("transcript", []).append((key, key, tr.get("translation") or tr.get("orig", ""), ""))

    for key, s in volumes.items():
        body = f"{key} {s.get('title', '')} {s.get('archive', '')} {s.get('description', '')} {' '.join(s.get('orientation', []))}"
        if matches(body):
            groups.setdefault("volume", []).append((key, s.get("title", ""), s.get("description", ""), s.get("portal", "")))

    status_path = os.path.join(data_dir, "STATUS.md")
    if os.path.exists(status_path):
        with open(status_path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
        if matches(text):
            hits = [ln.strip() for ln in text.splitlines() if matches(ln)]
            groups.setdefault("status", []).append(("STATUS.md", "data/STATUS.md", " | ".join(hits[:3]) or text[:200], ""))

    if plans_dir and os.path.isdir(plans_dir):
        for p in sorted(glob.glob(os.path.join(plans_dir, "*.md"))):
            fn = os.path.basename(p)
            if fn in _SKIPPED_PLANS:
                continue
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            if matches(text):
                hits = [ln.strip() for ln in text.splitlines() if matches(ln)]
                groups.setdefault("plan", []).append((fn, fn, " | ".join(hits[:3]) or text[:200], ""))

    if docs_dir and os.path.isdir(docs_dir):
        for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
            fn = os.path.basename(p)
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
            if matches(text):
                hits = [ln.strip() for ln in text.splitlines() if matches(ln)]
                groups.setdefault("reference", []).append((fn, f"reference/{fn}", " | ".join(hits[:3]) or text[:200], ""))

    for r in log_rows:
        if matches(r["raw"]):
            groups.setdefault("log", []).append((str(r["num"]), f"{r['date']} | {r['source']}", r["result"] or r["searched"], r["citation"]))

    return groups


def format_search(query, data_dir=None, plans_dir=None, db_path=None, root_dir=None, no_cache=False, full=False,
                  short=False, docs_dir=None):
    """Full-text search across P, SIDE, records, transcripts, volumes, STATUS.md, plans/, reference/ and research_log."""
    data_dir = data_dir or dio.DATA
    plans_dir = plans_dir if plans_dir is not None else _default_plans_dir(data_dir, root_dir)
    docs_dir = docs_dir if docs_dir is not None else _default_docs_dir(data_dir, root_dir)
    db_path = db_path or _default_db_path(data_dir, root_dir)

    use_fts = not no_cache
    source_label = "SQLite FTS5" if use_fts else "memory"
    groups = (
        _search_fts(query, db_path, data_dir, plans_dir, full=full, docs_dir=docs_dir)
        if use_fts
        else _search_memory(query, data_dir, plans_dir, docs_dir=docs_dir)
    )

    order = [
        ("person", "People (P)"),
        ("side", "Side relatives (SIDE)"),
        ("record", "Records"),
        ("transcript", "Transcripts"),
        ("volume", "Volumes"),
        ("status", "Status (STATUS.md)"),
        ("plan", "Plans"),
        ("reference", "Reference"),
        ("log", "Research log"),
    ]
    total = sum(len(v) for v in groups.values())
    if total == 0:
        return f'Search "{query}" ({source_label}): nothing found.'

    lines = [f'Search "{query}" ({source_label}, {total} total matches):']
    group_limit = 25 if full else (3 if short else 6)
    shorten_body = (lambda t, n: shorten(t, min(n, 40))) if short else shorten
    for kind, label in order:
        items = groups.get(kind, [])
        if not items:
            continue
        lines.append(f"{label} ({len(items)}):")
        for obj_id, title, body, extra in items[:group_limit]:
            if kind == "person":
                lines.append(f"  - {title} [{extra}] – {shorten_body(body, 90)}")
            elif kind == "record":
                lines.append(f"  - {obj_id}: {shorten(title, 50)} ({extra}) – {shorten_body(body, 75)}")
            elif kind == "volume":
                lines.append(f"  - {obj_id} [{extra}]: {shorten(title, 55)} – {shorten_body(body, 65)}")
            elif kind == "log":
                lines.append(f"  - #{obj_id} {shorten(title, 45)} → {shorten_body(body, 85)}")
            else:
                lines.append(f"  - {obj_id}: {shorten(title, 50)} – {shorten_body(body, 85)}")
        if len(items) > group_limit:
            lines.append(f"  … (+{len(items) - group_limit} more in {label})")
    return "\n".join(lines)


def _extract_md_sections(md_text, target_names):
    """Select `### ...` sections from Markdown whose normalized heading matches any name in `target_names`."""
    out = []
    sections = re.split(r"(?m)^(?=### )", md_text)
    targets = [c for n in target_names if (c := dio.norm(n))]
    if not targets:
        return out
    for block in sections:
        if not block.startswith("### "):
            continue
        first, _, rest = block.partition("\n")
        heading = first[4:].strip()
        hn = dio.norm(heading)
        if any(c in hn or (len(c) >= 5 and hn.startswith(c[:6])) for c in targets):
            body_lines = [r.rstrip() for r in rest.strip().splitlines() if r.strip()]
            out.append((heading, body_lines))
    return out


def _stem_words(text):
    """Extract normalized stems (4+ letters, truncated to 6 chars) from free text."""
    out = []
    for raw in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿČčĎďĚěŇňŘřŠšŤťŮůŽž]{4,}", str(text or "")):
        if raw in _GENERIC_WORDS:
            continue
        w = dio.norm(raw)
        if len(w) >= 4:
            out.append(w[:6] if len(w) >= 6 else w)
    return out


def _resolve_line_config(line_query, LINES, P):
    """Dynamically derive section names and search stems for a line from `LINES` and `P`."""
    q_str = str(line_query).strip()
    qn = dio.norm(q_str)
    target_k = None
    line_key = qn

    if q_str.isdigit():
        num = int(q_str)
        if num in LINES:
            target_k = num
            line_key = dio.norm(LINES[num][0]) or str(num)
        elif num >= 2:
            target_k = num
            if num in P:
                line_key = dio.norm(P[num].get("n", "")) or str(num)
            else:
                line_key = str(num)
    else:
        # Match against LINES entries (exact, prefix, or substring)
        for rk in sorted(LINES):
            lname = LINES[rk][0] if isinstance(LINES[rk], (list, tuple)) and LINES[rk] else str(LINES[rk])
            ln = dio.norm(lname)
            if not ln:
                continue
            if qn == ln or (len(qn) >= 4 and len(ln) >= 4 and (qn[:5] == ln[:5] or qn in ln or ln in qn)):
                target_k = rk
                line_key = ln
                break
        # Fallback: match against top-level branch ancestors in P (generations 1..4)
        if target_k is None and len(qn) >= 4:
            for k in sorted(P):
                if k < 2 or k >= 32:
                    continue
                clean = re.sub(r"\(.*?\)", "", P[k].get("n", "")).strip()
                parts = clean.split()
                surname = dio.norm(parts[-1]) if parts else ""
                if surname and (qn == surname or (len(surname) >= 4 and (qn[:5] == surname[:5] or qn in surname))):
                    target_k = k
                    line_key = surname
                    break

    sections = [q_str]
    stems = _stem_words(q_str)

    if target_k is not None:
        # Include LINES entry itself and any sub-lines within the branch
        for rk, val in sorted(LINES.items()):
            if rk == target_k or ke.in_branch(rk, target_k):
                lname = val[0] if isinstance(val, (list, tuple)) and val else str(val)
                ldesc = val[1] if isinstance(val, (list, tuple)) and len(val) > 1 else ""
                if lname:
                    sections.append(lname)
                    stems.extend(_stem_words(lname))
                if ldesc:
                    stems.extend(_stem_words(ldesc))
        # Include surnames of direct ancestors in the branch
        for k, p in sorted(P.items()):
            if ke.in_branch(k, target_k):
                clean = re.sub(r"\(.*?\)", "", p.get("n", "")).strip()
                parts = clean.split()
                if parts:
                    surname = dio.norm(parts[-1])
                    if len(surname) >= 4:
                        stems.append(surname[:6] if len(surname) >= 6 else surname)
                    if k == target_k:
                        sections.append(parts[-1])

    if not stems and qn:
        stems.append(qn[:6] if len(qn) >= 6 else qn)

    return line_key or q_str, {
        "line_k": target_k,
        "sections": list(dict.fromkeys(s for s in sections if s)),
        "stems": list(dict.fromkeys(s for s in stems if s)),
    }


def format_status(line_query, data_dir=None, plans_dir=None, root_dir=None, full=False):
    """Compact status overview for a family line from STATUS.md, plans, ISSUES and research_log."""
    data_dir = data_dir or dio.DATA
    plans_dir = plans_dir if plans_dir is not None else _default_plans_dir(data_dir, root_dir)
    people = dio.load_people(data_dir=data_dir)
    P = people["P"]
    LINES = people["LINES"]
    ISSUES = people["ISSUES"]
    log_rows = dio.load_research_log(data_dir=data_dir)

    line_key, cfg = _resolve_line_config(line_query, LINES, P)
    stems = cfg["stems"]
    target_k = cfg["line_k"]

    lines = [f"Status of line `{line_query}` (key: {line_key}):"]

    status_path = os.path.join(data_dir, "STATUS.md")
    if os.path.exists(status_path):
        with open(status_path, encoding="utf-8-sig") as f:
            status_txt = f.read()
        sections = _extract_md_sections(status_txt, cfg["sections"])
        if sections:
            lines.append("STATUS.md:")
            for heading, body_lines in sections:
                lines.append(f"  [{heading}]")
                for r in body_lines[: (len(body_lines) if full else 6)]:
                    lines.append("  " + (r if full else shorten(r, 140)))
                if not full and len(body_lines) > 6:
                    lines.append(f"  … (+{len(body_lines) - 6} lines)")

    plans_readme = os.path.join(plans_dir, "README.md") if plans_dir else ""
    if plans_readme and os.path.exists(plans_readme):
        with open(plans_readme, encoding="utf-8-sig") as f:
            plans_txt = f.read()
        sections = _extract_md_sections(plans_txt, cfg["sections"])
        if sections:
            lines.append("Plans (plans/README.md):")
            for heading, body_lines in sections:
                lines.append(f"  [{heading}]")
                for r in body_lines[: (len(body_lines) if full else 6)]:
                    lines.append("  " + (r if full else shorten(r, 140)))
                if not full and len(body_lines) > 6:
                    lines.append(f"  … (+{len(body_lines) - 6} lines)")

    open_issues = []
    for iss in ISSUES:
        if not isinstance(iss, (list, tuple)) or len(iss) < 2:
            continue
        ans = str(iss[1])
        if ans.lower().startswith(_RESOLVED_PREFIXES):
            continue
        ids = iss[2] if len(iss) > 2 and isinstance(iss[2], list) else []
        if ids and target_k is not None:
            if any(ke.in_branch(x, target_k) for x in ids if isinstance(x, int)):
                open_issues.append(iss)
            continue
        text_norm = dio.norm(f"{iss[0]} {ans}")
        if any(st in text_norm for st in stems):
            open_issues.append(iss)
    if open_issues:
        lines.append(f"Open ISSUES ({len(open_issues)}):")
        for iss in open_issues[: (len(open_issues) if full else 6)]:
            lines.append(f"  - {shorten(iss[0], 75)} → {shorten(iss[1], 100)}")

    next_steps = []
    for r in log_rows:
        whole = f"{r['source']} {r['range']} {r['searched']} {r['result']}"
        if not _LOG_STEP_RE.search(whole):
            continue
        cn = dio.norm(whole)
        if any(st in cn for st in stems):
            next_steps.append(r)
    if next_steps:
        max_k = len(next_steps) if full else 6
        lines.append(f"Open next steps in log ({len(next_steps)}, latest):")
        for r in next_steps[-max_k:]:
            m = _LOG_STEP_RE.search(r["result"])
            excerpt = r["result"][m.start():] if m else r["result"]
            lines.append(f"  - #{r['num']} ({r['date']}): {shorten(excerpt, 130)}")

    return "\n".join(lines)


def format_overview(data_dir=None, root_dir=None):
    """Compact overview of data counts, line breakdown and key project files."""
    data_dir = data_dir or dio.DATA
    people = dio.load_people(data_dir=data_dir)
    P = people["P"]
    SIDE = people["SIDE"]
    LINES = people["LINES"]
    ISSUES = people["ISSUES"]
    HYPOTHESES = people["HYPOTHESES"]
    SAME = people["SAME"]
    records = dio.load_records(data_dir=data_dir)
    volumes = dio.load_volumes(data_dir=data_dir)
    transcripts = dio.load_transcripts(data_dir=data_dir)
    highlights = dio.load_highlights(data_dir=data_dir)
    documents = dio.load_documents(data_dir=data_dir)
    houses = dio.load_houses(data_dir=data_dir)
    places = dio.load_places(data_dir=data_dir)
    log_rows = dio.load_research_log(data_dir=data_dir)

    statuses = {}
    for k, p in P.items():
        if k in SAME:
            continue
        st = p.get("st", "unk")
        statuses[st] = statuses.get(st, 0) + 1
    open_iss = sum(
        1 for iss in ISSUES
        if (
            isinstance(iss, str)
            or (
                isinstance(iss, (list, tuple))
                and len(iss) >= 2
                and not str(iss[1]).lower().startswith(_RESOLVED_PREFIXES)
            )
        )
    )
    last_log = max((r["num"] for r in log_rows), default=0)

    lines = [
        "Genealogy project overview:",
        f"  People (P): {sum(statuses.values())} unique (doc={statuses.get('doc', 0)}, prob={statuses.get('prob', 0)}, "
        f"fam={statuses.get('fam', 0)}, unk={statuses.get('unk', 0)}), SAME={len(SAME)}, SIDE={len(SIDE)}",
        f"  Sources: records={len(records)}, transcripts={len(transcripts)}, highlights={len(highlights)}, volumes={len(volumes)}",
        f"  Other: documents={len(documents)}, houses={len(houses)}, places={len(places)}, "
        f"open ISSUES={open_iss}/{len(ISSUES)}, hypotheses={len(HYPOTHESES)}, log={len(log_rows)} rows (latest #{last_log})",
    ]
    if LINES:
        rg = ke.line_gen(LINES)
        counts = {rk: [0, 0, 0] for rk in LINES}  # [doc, prob, total]
        for k, p in P.items():
            if k in SAME:
                continue
            rk = ke.line_of(k, rg)
            if rk in counts:
                counts[rk][2] += 1
                if p.get("st") == "doc":
                    counts[rk][0] += 1
                elif p.get("st") == "prob":
                    counts[rk][1] += 1
        lines.append("  Lines (LINES):")
        for rk in sorted(LINES):
            val = LINES[rk]
            name = val[0] if isinstance(val, (list, tuple)) and val else str(val)
            desc = val[1] if isinstance(val, (list, tuple)) and len(val) > 1 else ""
            doc_n, prob_n, tot_n = counts[rk]
            d_txt = f" ({shorten(desc, 65)})" if desc else ""
            lines.append(f"    - {rk} {name}{d_txt}: {tot_n} people (doc={doc_n}, prob={prob_n})")
    lines.append("  References: data/STATUS.md | plans/README.md | line detail: python3 -I tools/info.py status <line>")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compact CLI query tool over genealogy project data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    short_cmds = []

    def add_common(p):
        p.add_argument("--full", action="store_true", help="do not truncate output")
        if p in short_cmds:
            p.add_argument("--short", action="store_true", help="core fields only (<= ~600 chars per item) – for helpers")
        p.add_argument("--data", help="path to data/ folder")
        p.add_argument("--db", help="path to SQLite cache (default work/index.sqlite)")

    p_per = sub.add_parser("person", help="person details by Kekulé number")
    p_per.add_argument("k", type=int, help="Kekulé number of the person")
    short_cmds.append(p_per)
    add_common(p_per)

    p_rec = sub.add_parser("record", help="record details by key")
    p_rec.add_argument("key", help="record key in data/records.json")
    short_cmds.append(p_rec)
    add_common(p_rec)

    p_vol = sub.add_parser("volume", help="volume details by key or call number")
    p_vol.add_argument("query", help="volume key (apu/hash) or call number")
    add_common(p_vol)

    p_srch = sub.add_parser("search", help="full-text search across data, plans and log")
    p_srch.add_argument("text", nargs="+", help="search terms")
    p_srch.add_argument("--no-cache", action="store_true", help="search directly in memory without SQLite cache")
    short_cmds.append(p_srch)
    add_common(p_srch)

    p_st = sub.add_parser("status", help="compact status of a family line")
    p_st.add_argument("line", help="line name or Kekulé number (e.g. 8 or a surname)")
    add_common(p_st)

    p_ov = sub.add_parser("overview", help="compact overview of data counts, lines and references")
    add_common(p_ov)

    p_idx = sub.add_parser("index", help="build/refresh local SQLite FTS5 cache")
    p_idx.add_argument("--force", action="store_true", help="rebuild cache even if files did not change")
    add_common(p_idx)

    args = ap.parse_args(argv)
    data_dir = args.data or dio.DATA

    try:
        if args.cmd == "person":
            print(format_person(args.k, data_dir=data_dir, full=args.full, short=args.short))
        elif args.cmd == "record":
            print(format_record(args.key, data_dir=data_dir, full=args.full, short=args.short))
        elif args.cmd == "volume":
            print(format_volume(args.query, data_dir=data_dir, full=args.full))
        elif args.cmd == "search":
            q = " ".join(args.text)
            print(format_search(q, data_dir=data_dir, db_path=args.db, no_cache=args.no_cache, full=args.full, short=args.short))
        elif args.cmd == "status":
            print(format_status(args.line, data_dir=data_dir, full=args.full))
        elif args.cmd == "overview":
            print(format_overview(data_dir=data_dir))
        elif args.cmd == "index":
            res = build_index(db_path=args.db, data_dir=data_dir, force=args.force)
            if res["rebuilt"]:
                c = res["counts"]
                print(
                    f"Index updated in {res['ms']} ms ({res['db_path']}): "
                    f"people={c['people']}, records={c['records']}, volumes={c['volumes']}, "
                    f"transcripts={c['transcripts']}, log={c['log']}, FTS5={c['fts']}"
                )
            else:
                print(f"Index is up to date ({res['db_path']}, checked in {res['ms']} ms)")
    except KeyError as e:
        print(f"ERROR: {e.args[0]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

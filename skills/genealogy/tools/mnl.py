#!/usr/bin/env python3
"""Search and batch-cache transcripts from MNL AdatbázisokOnline (Hungarian National Archives: 1715, 1720, 1828
national tax censuses and E 156 Urbaria et Conscriptiones — covering historic Kingdom of Hungary, including present-day
Hungary, Slovakia, Burgenland, Transylvania, and Subcarpathian regions).

Respects robots.txt (downloads only text cards /adatlap/, HTR views /hwrview/1828/, and scan lists /imgview/, never
/static/*.jpg), uses the shared rate limiter tools/polite.py, and caches cards locally in work/mnl/.

Usage (from the project root):
  python3 -I tools/mnl.py search "Taszár" [--db 1715|1720|1828|e156|all] [--pages 2]
      find records in the chosen database (default: 1715) and print ID, label, and URL.
  python3 -I tools/mnl.py card 1715 2484 [--surnames Kovács,Liptak] [--scans] [--refresh]
  python3 -I tools/mnl.py card https://adatbazisokonline.mnl.gov.hu/adatbazis/.../adatlap/2484
      fetch (and cache into work/mnl/) a full village/regesta card, print metadata, taxpayers (Személynév or 1828 HTR
      lines), and browser scan viewer links (/imgview/... or /hwrview/1828/...).
  python3 -I tools/mnl.py download 1715 "Taszár" [--pages 2] [--limit 20] [--surnames P1,P2] [--output work/mnl/taszar.md]
      search and cache matching cards (already cached cards are reused without HTTP requests), optionally highlight
      matching surnames and write a Markdown report.
  python3 -I tools/mnl.py local "Kovacs" [--db 1715|1720|1828|e156|all]
      instant offline search (diacritic-insensitive, 0 HTTP requests) across all cached cards in work/mnl/.

Origin: ported from dano6/rodokmen-skill (commits 9e692cf, e7f3350, MIT licence), with 1828 16+ char hex ID and
/hwrview/1828/<HEX_ID>/ HTR transcript parsing support.
"""
import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import polite; polite.install()  # noqa: E402 – shared rate limiter against archive blocking (tools/polite.py)

import argparse
import base64
import html
import http.client
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

BASE = "https://adatbazisokonline.mnl.gov.hu"
ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "work" / "mnl"

DBS = {
    "1715": ("az-1715_-evi-orszagos-osszeiras", {"c81e728d9d4c2f636f067f89cc14862c": "2"}, "1715 National Tax Census"),
    "1720": ("az-1720_-evi-orszagos-osszeiras", {"9a1158154dfa42caddbd0694a4e9bdc8": "52"}, "1720 National Tax Census"),
    "1828": ("az-1828-evi-orszagos-osszeiras", {"b83aac23b9528732c23cc7352950e880": "327"}, "1828 National Tax Census"),
    "e156": ("urbaria-et-conscriptiones", {"f457c545a9ded88f18ecee47145a72c0": "49"}, "E 156 Urbaria et Conscriptiones"),
}
SLUG_TO_DB = {slug: code for code, (slug, _, _) in DBS.items()}
HEX_ID_RE = r"[A-Fa-f0-9]{16,}"


def _id_pattern(db):
    """Allow 16+ character hex IDs in the 1828 database alongside numeric IDs."""
    return rf"(?:\d+|{HEX_ID_RE})" if db == "1828" else r"\d+"


def norm(s):
    """Lowercase and strip diacritics for tolerant matching."""
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\xa0", " ")).strip()


def fetch(url):
    """Fetch an HTML page through polite.py (never fetches /static/)."""
    path = urllib.parse.urlsplit(url).path
    if path.startswith("/static"):
        sys.exit(f"Blocked (robots.txt Disallow: /static): {url}")
    err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": polite.UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except (OSError, http.client.HTTPException) as e:
            err = e
            if getattr(e, "code", 0) in (403, 404, 429, 503):
                break
            time.sleep(2 * (attempt + 1))
    raise err


def _search_url(db, query):
    slug, db_filter, _ = DBS[db]
    payload = {"q": query, "fq": {"db_id": db_filter}, "sort": "score"}
    term = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return f"{BASE}/adatbazis/{slug}/kereses?term={urllib.parse.quote(term)}"


def _decode_js_str(s):
    try:
        return clean(json.loads(f'"{s}"'))
    except Exception:
        return clean(s)


def _parse_search_hits(html_text, db):
    """Extract a list of {db, id, label, url} hits from an MNL search results page."""
    slug = DBS[db][0]
    id_pat = _id_pattern(db)
    unesc = html_text.replace(r"\/", "/")
    hits = []
    seen = set()
    # Results live in JSON objects inside HTML: {"resultTileFile":"...","datasheetURL":"/adatbazis/<slug>/adatlap/<id>?...",...}
    pat_obj = re.compile(
        rf'\{{[^{{}}]*"datasheetURL"\s*:\s*"(/adatbazis/{re.escape(slug)}/adatlap/({id_pat}))(?:\?[^"]*)?"[^{{}}]*\}}',
        re.S,
    )
    for m in pat_obj.finditer(unesc):
        obj, rel, rec_id = m.group(0), m.group(1), m.group(2)
        if rec_id in seen:
            continue
        seen.add(rec_id)
        parts = []
        for key in ("resultTileFile", "itemAttribute", "title", "helyseg", "name"):
            km = re.search(rf'"{key}"\s*:\s*"((?:\\.|[^"\\])*)"', obj)
            if km:
                val = _decode_js_str(km.group(1))
                if val and val not in parts:
                    parts.append(val)
        hits.append({"db": db, "id": rec_id, "label": " — ".join(parts), "url": BASE + rel})
    # Fallback for plain /adatbazis/<slug>/adatlap/<id> or /hwrview/1828/<id>/ links
    if not hits:
        for m in re.finditer(rf'(/adatbazis/{re.escape(slug)}/adatlap/({id_pat}))', unesc):
            rel, rec_id = m.group(1), m.group(2)
            if rec_id not in seen:
                seen.add(rec_id)
                hits.append({"db": db, "id": rec_id, "label": "", "url": BASE + rel})
    if not hits and db == "1828":
        for m in re.finditer(rf'(/hwrview/1828/({id_pat}))/?', unesc):
            rec_id = m.group(2)
            if rec_id not in seen:
                seen.add(rec_id)
                hits.append({"db": db, "id": rec_id, "label": "", "url": f"{BASE}/adatbazis/{slug}/adatlap/{rec_id}"})
    return hits


def _next_page_url(html_text, current_url):
    """Find the link to the next page of results in the pager."""
    m = re.search(r'<a[^>]+href="([^"]+)"[^>]*class="[^"]*next[^"]*"', html_text)
    if not m:
        m = re.search(r'<a[^>]+class="[^"]*next[^"]*"[^>]+href="([^"]+)"', html_text)
    if not m:
        m = re.search(r'<a[^>]+href="([^"]+)"[^>]*>\s*<span>\s*Következő\s*</span>\s*</a>', html_text)
    if not m:
        return None
    href = html.unescape(m.group(1))
    if href.startswith("javascript:") or href == "#":
        return None
    return urllib.parse.urljoin(current_url, href)


def search_db(db, query, max_pages=2):
    url = _search_url(db, query)
    all_hits = []
    seen = set()
    for _ in range(max_pages):
        page_html = fetch(url)
        page_hits = _parse_search_hits(page_html, db)
        for h in page_hits:
            if h["id"] not in seen:
                seen.add(h["id"])
                all_hits.append(h)
        nxt = _next_page_url(page_html, url)
        if not nxt or not page_hits:
            break
        url = nxt
    return all_hits


def _extract_hwr_dicts(html_text):
    """Extract HTR transcript dicts from `const o = JSON.parse(...)` (or `o_os`)."""
    dicts = []
    for pat, quote in (
        (r"(?:const|var|let)\s+o(?:_os)?\s*=\s*JSON\.parse\(\s*'((?:\\.|[^'\\])*)'\s*\)", "'"),
        (r'(?:const|var|let)\s+o(?:_os)?\s*=\s*JSON\.parse\(\s*"((?:\\.|[^"\\])*)"\s*\)', '"'),
    ):
        for m in re.finditer(pat, html_text, re.S):
            raw = m.group(1).replace(r"\'", "'") if quote == "'" else m.group(1)
            if quote == '"':
                try:
                    raw = json.loads(f'"{raw}"')
                except Exception:
                    pass
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    dicts.append(data)
            except Exception:
                pass
    if not dicts:
        for m in re.finditer(r"(?:const|var|let)\s+o(?:_os)?\s*=\s*(\{.*?\})\s*;", html_text, re.S):
            try:
                data = json.loads(m.group(1))
                if isinstance(data, dict):
                    dicts.append(data)
            except Exception:
                pass
    return dicts


def _parse_hwrview_html(html_text):
    """Extract document title and HTR taxpayer lines from a `/hwrview/1828/<ID>/` page."""
    title = ""
    tm = re.search(r'<div[^>]+class="[^"]*hwr-docTitle[^"]*"[^>]*>.*?<a[^>]*>(.*?)</a>', html_text, re.S)
    if tm:
        title = clean(tm.group(1))
    if not title:
        jm = re.search(r"(?:const|var|let)\s+title\s*=\s*'((?:\\.|[^'\\])*)'", html_text)
        if jm:
            title = clean(jm.group(1).replace(r"\'", "'"))
    if title.startswith("AOL •"):
        title = title[len("AOL •"):].strip()

    htr_lines = []
    for data in _extract_hwr_dicts(html_text):
        tokens = []
        for key, variants in data.items():
            if not isinstance(variants, dict) or not variants:
                continue
            parts = str(key).split("-")
            if len(parts) < 2 or not (parts[0].isdigit() and parts[1].isdigit()):
                continue
            y, x = int(parts[0]), int(parts[1])
            h = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 70
            ranked = []
            for conf, word in variants.items():
                w = str(word).strip()
                if not w:
                    continue
                try:
                    c = float(conf)
                except (TypeError, ValueError):
                    c = 0.0
                ranked.append((c, w))
            if not ranked:
                continue
            ranked.sort(key=lambda item: item[0], reverse=True)
            top = ranked[0][1]
            alts = list(dict.fromkeys(w for _, w in ranked[1:] if w != top))
            tokens.append({"y": y, "x": x, "h": h, "word": top, "alts": alts})
        tokens.sort(key=lambda t: (t["y"], t["x"]))
        groups = []
        for tok in tokens:
            if not groups or abs(tok["y"] - groups[-1]["y"]) > max(18, round(groups[-1]["h"] * 0.4)):
                groups.append({"y": tok["y"], "h": tok["h"], "toks": [tok]})
            else:
                groups[-1]["toks"].append(tok)
        for g in groups:
            toks = sorted(g["toks"], key=lambda t: t["x"])
            line_text = " ".join(t["word"] for t in toks).strip()
            if not line_text:
                continue
            line_alts = list(dict.fromkeys(a for t in toks for a in t["alts"]))
            htr_lines.append({"text": line_text, "alts": line_alts})
    return title, htr_lines


def parse_card_html(db, rec_id, html_text, hwr_html=None):
    slug = DBS[db][0]
    url = f"{BASE}/adatbazis/{slug}/adatlap/{rec_id}"
    fields = {}
    for k, v in re.findall(r"<tr[^>]*>\s*<t[hd][^>]*>(.*?)</t[hd]>\s*<t[hd][^>]*>(.*?)</t[hd]>\s*</tr>", html_text, re.S):
        key = clean(k).rstrip(":")
        val = clean(v)
        if key:
            if key in fields and val and val not in fields[key]:
                fields[key] = f"{fields[key]} | {val}"
            else:
                fields[key] = val

    # Taxpayers (1715 stores the full semicolon-separated list in the Hungarian field Személynév)
    taxpayers = []
    if fields.get("Személynév"):
        taxpayers = [
            x.strip() for x in re.split(r"\s*;\s*", fields["Személynév"])
            if x.strip() and re.search(r"[^\W\d_]", x)
        ]

    # Scan viewer links (/imgview/<slug>/<id>/<page> and for 1828 /hwrview/1828/<id>/)
    raw_imgs = re.findall(rf'(/imgview/{re.escape(slug)}/{re.escape(str(rec_id))}/(\d+))', html_text)
    imgviews = [f"{BASE}{rel}" for rel, _ in sorted(set(raw_imgs), key=lambda x: int(x[1]))]
    if db == "1828":
        raw_hwrs = re.findall(rf'(/hwrview/1828/{re.escape(str(rec_id))}/?)', html_text)
        for rel in raw_hwrs:
            u = f"{BASE}{rel.rstrip('/')}/"
            if u not in imgviews:
                imgviews.append(u)
        if not imgviews and re.fullmatch(HEX_ID_RE, str(rec_id)):
            imgviews.append(f"{BASE}/hwrview/1828/{rec_id}/")

    hwr_title, htr_lines = _parse_hwrview_html(hwr_html if hwr_html is not None else html_text)
    if hwr_title and "Cím" not in fields:
        fields["Cím"] = hwr_title
    if htr_lines and not taxpayers:
        taxpayers = [line["text"] for line in htr_lines]

    card = {
        "db": db,
        "db_name": DBS[db][2],
        "id": str(rec_id),
        "url": url,
        "fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fields": fields,
        "taxpayers": taxpayers,
        "imgviews": imgviews,
    }
    if htr_lines:
        card["htr_lines"] = htr_lines
    return card


def cache_path(db, rec_id):
    return CACHE_DIR / f"{db}_{rec_id}.json"


def load_or_fetch_card(db, rec_id, refresh=False):
    cp = cache_path(db, rec_id)
    if cp.exists() and not refresh:
        try:
            return json.loads(cp.read_text(encoding="utf-8")), True
        except (OSError, json.JSONDecodeError):
            pass
    slug = DBS[db][0]
    url = f"{BASE}/adatbazis/{slug}/adatlap/{rec_id}"
    adatlap_html = fetch(url)
    hwr_html = None
    if db == "1828" and not _extract_hwr_dicts(adatlap_html):
        m_hwr = re.search(rf'(/hwrview/1828/{re.escape(str(rec_id))}/?)', adatlap_html)
        hwr_rel = m_hwr.group(1) if m_hwr else (f"/hwrview/1828/{rec_id}/" if re.fullmatch(HEX_ID_RE, str(rec_id)) else None)
        if hwr_rel:
            hwr_url = f"{BASE}{hwr_rel.rstrip('/')}/"
            try:
                hwr_html = fetch(hwr_url)
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
    card = parse_card_html(db, rec_id, adatlap_html, hwr_html=hwr_html)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = cp.with_suffix(cp.suffix + ".tmp")
    tmp.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(cp)
    return card, False


def parse_card_ref(arg1, arg2=None):
    """Accept either (db, id) or a full URL to /adatlap/<id> or /hwrview/1828/<id>/."""
    if arg2:
        if arg1 not in DBS:
            sys.exit(f"Unknown database \"{arg1}\" – use one of: {', '.join(DBS)}")
        if not re.fullmatch(_id_pattern(arg1), arg2):
            sys.exit(f"Invalid ID for {arg1}: \"{arg2}\".")
        return arg1, arg2
    m = re.search(rf"/adatbazis/([^/]+)/adatlap/(\d+|{HEX_ID_RE})", arg1)
    if m and m.group(1) in SLUG_TO_DB:
        db = SLUG_TO_DB[m.group(1)]
        if re.fullmatch(_id_pattern(db), m.group(2)):
            return db, m.group(2)
    mh = re.search(rf"/hwrview/([^/]+)/(\d+|{HEX_ID_RE})", arg1)
    if mh:
        db = mh.group(1) if mh.group(1) in DBS else SLUG_TO_DB.get(mh.group(1))
        if db and re.fullmatch(_id_pattern(db), mh.group(2)):
            return db, mh.group(2)
    sys.exit("Pass either `<db> <id>` (e.g. `1715 2484`), or a full URL to `/adatlap/<id>` or `/hwrview/1828/<id>/`.")


def match_surnames(card, surnames):
    if not surnames:
        return []
    needles = [(s, norm(s)) for s in surnames if s.strip()]
    found = []
    if card.get("htr_lines"):
        for line in card["htr_lines"]:
            text = line.get("text", "")
            alts = line.get("alts", [])
            tn = norm(text)
            for orig, n in needles:
                if n in tn:
                    found.append((orig, text))
                else:
                    alt_hits = [a for a in alts if n in norm(a)]
                    if alt_hits:
                        found.append((orig, f"{text} (HTR alt: {', '.join(alt_hits)})"))
    elif card.get("taxpayers"):
        for person in card["taxpayers"]:
            pn = norm(person)
            for orig, n in needles:
                if n in pn:
                    found.append((orig, person))
    else:
        blob = " | ".join(f"{k}: {v}" for k, v in card.get("fields", {}).items() if v)
        bn = norm(blob)
        for orig, n in needles:
            if n in bn:
                found.append((orig, blob[:160]))
    return found


def print_card(card, surnames=None, show_scans=False, from_cache=False):
    f = card.get("fields", {})
    place = f.get("Helység") or f.get("Település") or f.get("Mai megye") or f.get("Cím") or f.get("Tárgy") or f"#{card['id']}"
    county = f.get("Kötet") or f.get("1913-as megye") or f.get("Megye") or ""
    tag = " [cache]" if from_cache else ""
    print(f"=== [{card['db']}] {place}{f' ({county})' if county else ''} — ID {card['id']}{tag} ===")
    print(f"URL: {card['url']}")
    for k, v in f.items():
        if k in ("Személynév", "Képek") or not v:
            continue
        print(f"  {k}: {v}")
    tps = card.get("taxpayers", [])
    if tps:
        print(f"  Taxpayers ({len(tps)}): {', '.join(tps)}")
    if surnames:
        hits = match_surnames(card, surnames)
        if hits:
            print("  SURNAME MATCHES:")
            for q, who in hits:
                print(f"    * {q} -> {who}")
        else:
            print("  Surname matches: none")
    imgs = card.get("imgviews", [])
    if imgs:
        print(f"  Scans ({len(imgs)} pages, open in browser): {imgs[0]}")
        if show_scans and len(imgs) > 1:
            for u in imgs[1:]:
                print(f"    {u}")


def cmd_search(args):
    dbs = list(DBS.keys()) if args.db == "all" else [args.db]
    total = 0
    for db in dbs:
        hits = search_db(db, args.query, max_pages=args.pages)
        for h in hits:
            lbl = h["label"] or "(no label)"
            if len(lbl) > 160:
                lbl = lbl[:157] + "…"
            print(f"[{h['db']}] {h['id']:>6} | {lbl} | {h['url']}")
            total += 1
    if not total:
        print("Nothing found (try the historical Hungarian village name or a shorter word stem).", file=sys.stderr)


def cmd_card(args):
    db, rec_id = parse_card_ref(args.ref, args.id)
    card, cached = load_or_fetch_card(db, rec_id, refresh=args.refresh)
    surnames = [s.strip() for s in args.surnames.split(",") if s.strip()] if args.surnames else []
    print_card(card, surnames=surnames, show_scans=args.scans, from_cache=cached)


def cmd_download(args):
    hits = search_db(args.db, args.query, max_pages=args.pages)
    if not hits:
        print("Nothing found.", file=sys.stderr)
        return
    surnames = [s.strip() for s in args.surnames.split(",") if s.strip()] if args.surnames else []
    selected = hits[: args.limit]
    print(f"Found {len(hits)} records, fetching/reading {len(selected)} (cache: {CACHE_DIR})...", file=sys.stderr)
    cards = []
    for i, h in enumerate(selected, 1):
        card, cached = load_or_fetch_card(args.db, h["id"], refresh=args.refresh)
        cards.append((card, cached))
        place = card["fields"].get("Helység") or card["fields"].get("Település") or h["label"] or h["id"]
        n_tp = len(card.get("taxpayers", []))
        n_im = len(card.get("imgviews", []))
        m = match_surnames(card, surnames) if surnames else []
        m_txt = f" | MATCHES: {', '.join(w for _, w in m)}" if m else ""
        print(f"[{i}/{len(selected)}] {args.db}:{h['id']} {place} (taxpayers: {n_tp}, scans: {n_im}){' [cache]' if cached else ''}{m_txt}")

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        lines = [f'# MNL {DBS[args.db][2]} — query "{args.query}"\n']
        for card, _ in cards:
            f = card["fields"]
            title = f.get("Helység") or f.get("Település") or f.get("Tárgy") or card["id"]
            county = f.get("Kötet") or f.get("1913-as megye") or f.get("Megye") or ""
            lines.append(f"## {title}{f' ({county})' if county else ''} — [{card['db']}:{card['id']}]({card['url']})\n")
            for k, v in f.items():
                if k in ("Személynév", "Képek") or not v:
                    continue
                lines.append(f"- **{k}:** {v}")
            if card["taxpayers"]:
                lines.append(f"- **Taxpayers ({len(card['taxpayers'])}):** {', '.join(card['taxpayers'])}")
            if surnames:
                hits_s = match_surnames(card, surnames)
                if hits_s:
                    lines.append(f"- **Surname matches:** {', '.join(f'`{w}`' for _, w in hits_s)}")
            if card["imgviews"]:
                links = ", ".join(f"[p. {idx}]({u})" for idx, u in enumerate(card["imgviews"], 1))
                lines.append(f"- **Scans ({len(card['imgviews'])}):** {links}")
            lines.append("")
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"Report saved to {out}", file=sys.stderr)


def cmd_local(args):
    if not CACHE_DIR.exists():
        sys.exit(f"Cache folder {CACHE_DIR} does not exist yet. Run `card` or `download` first.")
    needle = norm(args.term)
    dbs = None if args.db == "all" else {args.db}
    hits = 0
    for p in sorted(CACHE_DIR.glob("*.json")):
        try:
            card = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if dbs and card.get("db") not in dbs:
            continue
        f = card.get("fields", {})
        place = f.get("Helység") or f.get("Település") or f.get("Tárgy") or f.get("Cím") or card.get("id", "?")
        county = f.get("Kötet") or f.get("1913-as megye") or f.get("Megye") or ""
        matched_tp = [t for t in card.get("taxpayers", []) if needle in norm(t)]
        matched_alts = []
        for line in card.get("htr_lines", []):
            if needle not in norm(line.get("text", "")):
                alts = [a for a in line.get("alts", []) if needle in norm(a)]
                if alts:
                    matched_alts.append(f"{line['text']} (HTR alt: {', '.join(alts)})")
        matched_fields = [f"{k}: {v}" for k, v in f.items() if k != "Személynév" and needle in norm(v)]
        if matched_tp or matched_alts or matched_fields:
            hits += 1
            print(f"[{card['db']}:{card['id']}] {place}{f' ({county})' if county else ''} | {card['url']}")
            if matched_tp:
                print(f"  Taxpayers: {', '.join(matched_tp)}")
            if matched_alts:
                print(f"  HTR variants: {', '.join(matched_alts)}")
            for mf in matched_fields[:3]:
                print(f"  Field: {mf[:160]}")
    if not hits:
        print(f'No match in local cache ({CACHE_DIR}) for "{args.term}".', file=sys.stderr)


def main(argv=None):
    p = argparse.ArgumentParser(
        description="MNL AdatbázisokOnline (1715, 1720, 1828, E 156) via tools/polite.py."
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_h = sub.add_parser("search", help="Search records in an MNL database")
    p_h.add_argument("query", help="Village name, county, or surname")
    p_h.add_argument("--db", choices=[*DBS.keys(), "all"], default="1715")
    p_h.add_argument("--pages", type=int, default=2, help="Max result pages to fetch (20/page)")
    p_h.set_defaults(fn=cmd_search)

    p_k = sub.add_parser("card", help="Fetch/display one card (/adatlap/ or /hwrview/1828/)")
    p_k.add_argument("ref", help="Database code (1715/1720/1828/e156) or full card URL")
    p_k.add_argument("id", nargs="?", help="Card ID (numeric, or 16+ char hex ID for 1828)")
    p_k.add_argument("--surnames", help="Comma-separated surnames to highlight")
    p_k.add_argument("--scans", action="store_true", help="Print links to all scan pages")
    p_k.add_argument("--refresh", action="store_true", help="Ignore local cache and fetch again")
    p_k.set_defaults(fn=cmd_card)

    p_s = sub.add_parser("download", help="Batch-search and cache cards into work/mnl/")
    p_s.add_argument("db", choices=list(DBS.keys()))
    p_s.add_argument("query", help="Village name, county, or surname")
    p_s.add_argument("--pages", type=int, default=2, help="Max result pages")
    p_s.add_argument("--limit", type=int, default=20, help="Max cards to fetch")
    p_s.add_argument("--surnames", help="Comma-separated surnames to match")
    p_s.add_argument("--output", help="Path for Markdown report (e.g. work/mnl/report.md)")
    p_s.add_argument("--refresh", action="store_true", help="Re-fetch already cached cards")
    p_s.set_defaults(fn=cmd_download)

    p_l = sub.add_parser("local", help="Offline search across cached cards (work/mnl/)")
    p_l.add_argument("term", help="Surname or village name (diacritic-insensitive)")
    p_l.add_argument("--db", choices=[*DBS.keys(), "all"], default="all")
    p_l.set_defaults(fn=cmd_local)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()

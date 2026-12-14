#!/usr/bin/env python3
"""Search the 1654 Bohemian Tax Roll (Berní rula) and its General Index in the Czech National Library Kramerius
(kramerius5.nkp.cz) – compact snippet search with local disk cache.

The volumes in Kramerius are "private" (DNNT): page images require login, while full-text search returns short
snippets around matches (same as in the web UI). This tool works strictly with search snippets, caches results in
`work/br/cache`, and formats compact output.

Usage (from the project root):
  bernirula.py volumes                                 -> Berní rula volumes in Kramerius (code | description | uuid)
  bernirula.py search '<query>' [volume] [n]           -> matching pages: volume p.<page> | snippet
        query = Solr OCR query: word, "phrase", wildcards (Novák*), fuzzy (Nowak~1), AND/OR
        volume = code (BR10, BR11, BR12, BR13, BR24, BR25, BR28, GR …) or root uuid; omit for all volumes
  bernirula.py context <volume> <page> '<query>' [n]   -> more snippets from one page (up to 5 × 300 chars)
  bernirula.py village "<Village>" [filter]            -> all farmholders of a village from the General Index
  bernirula.py batch <file> [volume]                   -> batch lines "label | query" (# = comment);
                                                          prints only labels with hits and merges pages
Output: «match» = highlighted term. Page = printed edition page number (field `details`).
Rate-limited via tools/polite.py; repeated queries read from local cache (no network).

Origin: taken over from miloslavPansky/rodokmen-skill (commit 554f799, MIT licence), extended with NK ČR volumes
for the Čáslav (BR10, BR11) and Hradec Králové (BR12, BR13) regions.
"""
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_io  # noqa: E402
import polite; polite.install()  # noqa: E402 – shared rate limit for archive websites (tools/polite.py)

API = "https://kramerius5.nkp.cz/search/api/v5.0/search"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "work", "br", "cache")
VOLUMES = {   # code: (root uuid, description)
    "GR":   ("uuid:ed965480-9fd9-11e5-a7d7-005056827e52", "General Index (2003) – names and villages across all volumes, plus 1651 Serf List"),
    "BR10": ("uuid:471d2010-451f-11e2-9b88-005056827e51", "Vol. 10, I. Čáslav Region (1953)"),
    "BR11": ("uuid:948cff60-451e-11e2-b246-005056827e52", "Vol. 11, II. Čáslav Region (1955)"),
    "BR12": ("uuid:a01e9e00-451f-11e2-9b88-005056827e51", "Vol. 12, Part 1. Hradec Králové Region (1951)"),
    "BR13": ("uuid:9d2bc5d0-9864-11e3-8e84-005056827e51", "Vol. 13, Part 2. Hradec Králové Region (1954)"),
    "BR24": ("uuid:10794aa0-0407-11ed-bd12-005056827e51", "Vol. 24, Part II. Plzeň Region (2002)"),
    "BR25": ("uuid:215992c0-a284-11e6-9325-005056827e52", "Vol. 25, Part III. Plzeň Region (2003) – indexes"),
    "BR28": ("uuid:0b4b7220-4520-11e2-b246-005056827e52", "Vol. 28, Part II. Prácheň Region (1954)"),
    "BRa":  ("uuid:3a570930-a328-11e5-8c9e-001018b5eb5c", "Berní rula (unnumbered, 884 pp.)"),
    "BRb":  ("uuid:8fd73d90-08c9-11ed-8cc5-005056827e51", "Berní rula (unnumbered, 528 pp.)"),
}
CODE_BY_PID = {v[0]: k for k, v in VOLUMES.items()}


def query_api(params):
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:16]
    fn = os.path.join(CACHE, key + ".json")
    if os.path.exists(fn):
        with open(fn, encoding="utf-8") as f:
            return json.load(f)
    u = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(u, headers={"User-Agent": polite.UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        d = json.load(r)
    data_io.atomic_write_json(fn, d, ensure_ascii=False, indent=None, trailing_newline=False, lock=True)
    return d


def root_filter(vol):
    if not vol:
        return 'root_title:"Berní rula"'
    pid = VOLUMES[vol][0] if vol in VOLUMES else vol
    return f'root_pid:"{pid}"'


def clean_snippet(s):
    s = re.sub(r"\s+", " ", s.replace("\ufeff", "")).strip()
    return s.replace("<em>", "«").replace("</em>", "»")


def page_num(det):
    det = det[0] if isinstance(det, list) and det else str(det or "")
    return re.split(r"[\s\xa0#]", det.strip())[0]


def search(expr, vol=None, n=40, frag=160, snip=2, extra=None):
    q = f"text_ocr:({expr}) AND {root_filter(vol)} AND fedora.model:page"
    if extra:
        q += " AND " + extra
    p = {
        "q": q, "fl": "PID,root_pid,details", "rows": n, "wt": "json",
        "hl": "true", "hl.fl": "text_ocr", "hl.fragsize": frag, "hl.snippets": snip, "sort": "root_pid asc",
    }
    d = query_api(p)
    hl = d.get("highlighting", {})
    out = []
    for x in d["response"]["docs"]:
        frs = [clean_snippet(h) for h in hl.get(x["PID"], {}).get("text_ocr", [])]
        out.append((CODE_BY_PID.get(x["root_pid"], x["root_pid"][5:13]), page_num(x.get("details")), x["PID"], frs))
    out.sort(key=lambda t: (t[0], int(t[1]) if t[1].isdigit() else 0))
    return d["response"]["numFound"], out


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if not a or a[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not a:
            sys.exit(2)
        return
    c = a[0]
    if c == "volumes":
        for k, (pid, desc) in VOLUMES.items():
            print(k, "|", desc, "|", pid)
    elif c == "search" and len(a) >= 2:
        vol = a[2] if len(a) > 2 else None
        n = int(a[3]) if len(a) > 3 else 40
        tot, out = search(a[1], vol, n)
        print("found pages:", tot, "" if tot <= len(out) else f"(showing {len(out)})")
        for code, p, pid, frs in out:
            print(f"{code} p.{p} | {' … '.join(frs)}")
    elif c == "context" and len(a) >= 4:
        vol, p, expr = a[1], a[2], a[3]
        snip = int(a[4]) if len(a) > 4 else 5
        tot, out = search(expr, vol, 10, frag=120, snip=snip, extra=f"details:{p}*")
        for code, st, pid, frs in out:
            if st == p:
                print(f"{code} p.{st} ({pid})")
                for f in frs:
                    print("  ·", f)
    elif c == "batch" and len(a) >= 2:
        vol = a[2] if len(a) > 2 else None
        with open(a[1], encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                label, _, expr = line.partition("|")
                tot, out = search(expr.strip(), vol, 25)
                if not tot:
                    continue
                print(f"## {label.strip()}  ({tot} pages)")
                for code, p, pid, frs in out:
                    print(f"  {code} p.{p} | {' … '.join(frs)[:330]}")
    elif c == "village" and len(a) >= 2:
        # all farmholders of a village from General Index in one query: context windows around the village name
        vill = a[1]
        filt = a[2] if len(a) > 2 else ""
        tot, out = search(vill, "GR", 80, frag=120, snip=15)
        seen = set()
        for code, p, pid, frs in out:
            for f in frs:
                for m in re.finditer("«[^»]+»", f):
                    w = f[max(0, m.start() - 45):m.end() + 55].replace("«", "").replace("»", "")
                    if filt and filt.lower() not in w.lower():
                        continue
                    if w not in seen:
                        seen.add(w)
                        print(f"p.{p} | {w}")
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Full-text search and inspection in Kramerius digital libraries: National Library of the Czech Republic (NKP),
Military Library of the Ministry of Defence (--army), Czech Digital Library (ČDK), and 5 regional libraries outside
ČDK (--library).

Usage:
  kramerius.py [--army | --server https://…] 'SOLR_QUERY' [rows]
      search OCR pages via Kramerius v5 (NKP default: datum_begin is automatically expanded with rok so periodical
      issues are not dropped)
  kramerius.py 'SOLR_QUERY' [rows] --library vkol|mzk|cuni|…|kvkli|kkvhb|cbvk|svkpk|svkos|all
      search other libraries via the Czech Digital Library (ČDK, Kramerius v7) and 5 regional libraries outside ČDK
      (kvkli Liberec, kkvhb Vysočina, cbvk South Bohemia, svkpk Plzeň, svkos Ostrava; all = ČDK plus all 5)
  kramerius.py 'SOLR_QUERY' [rows] --titles
      page hit counts grouped by title (ČDK including NKP, excluding libraries outside ČDK), most frequent first
      (default 30). Useful to narrow thousands of hits to specific newspapers before using root_title:"…".
  kramerius.py books <place_stem> [another_stem ...] [rows]
      monographs with a place stem in the title (ČDK); a stem also matches adjectival forms (e.g. "žamber")
  kramerius.py text <uuid|url> ['regex']
  kramerius.py [--army | --server …] --text <uuid|url> ['regex']
      OCR text of a public page (with a regex, prints ±300 characters around matches); NKP copies are fetched directly
      from NKP to avoid HTTP 403 on ČDK
  kramerius.py [--army | --server …] --image <uuid|url> <output.jpg>
      download a public page image (never overwrites an existing file)
  kramerius.py pages <uuid|url> [--pid]
      licence breakdown per page of a book, volume, or periodical issue (given a page UUID, inspects the whole book):
      public, DNNT (login at ndk.cz), and library-only counts plus public page ranges (--pid prints each page PID)
  kramerius.py authors <uuid|url>
      authors from catalogue metadata (MODS via ČDK/regional library) and copyright expiration (death year + 71)

Examples:
  kramerius.py 'text_ocr:"Jan Novák" AND datum_begin:[1860 TO 1920]'
  kramerius.py 'text_ocr:("Holice" AND "Novák")' 30 --library svkos
  kramerius.py --army 'text_ocr:"Nowak Johann 1885"~15' 20
  kramerius.py authors uuid:xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx

Kramerius ignores Czech diacritics ("Dvořák" = "Dvorak"). For Fraktur before 1945 try fuzzy matching:
  text_ocr:Word~1 AND NOT text_ocr:Word (only for longer words >= 7 chars; short words match unrelated words).
Access column: public = free to read; private+DNNT = readable after logging in at ndk.cz
(reference/countries/czech-republic.md -> DNNT); private = in-library reading room only.

Origin: search from zbysekvoda/rodokmen-plus@096315a (Zbyšek Voda, MIT), --server after hnizdiljan/rodokmen-skill
(MIT), --army/--image after xkraust/rodokmen-skill 0.13.7 (MIT), ČDK/regional libraries outside ČDK, periodical
datum_begin fix, `authors`, `pages`, `--titles`, `books`, and UTF-16 OCR decoding from vzoha/dejiny-domu-skill
v0.16.0–v0.18.0 (Vojtěch Žoha, MIT).
"""
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I does not add the script folder by itself
import polite; polite.install()   # noqa: E402 – shared rate limit for archive websites (polite.py)

NKP = "https://kramerius5.nkp.cz"
NK_API = NKP + "/search/api/v5.0/"
ARMY = "https://kramerius.army.cz"
CDK = "https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0/"
CDK_LINK = "https://www.ceskadigitalniknihovna.cz/uuid/"
OUTSIDE_CDK = {
    "kvkli": ("https://kramerius.kvkli.cz/search/api/client/v7.0/", "https://kramerius.kvkli.cz/uuid/"),
    "kkvhb": ("https://kramerius.kkvysociny.cz/search/api/client/v7.0/", "https://kramerius.kkvysociny.cz/uuid/"),
    "cbvk": ("https://kramerius.cbvk.cz/search/api/client/v7.0/", "https://kramerius.cbvk.cz/uuid/"),
    "svkpk": ("https://kramerius.svkpk.cz/search/api/client/v7.0/", "https://kramerius.svkpk.cz/uuid/"),
    "svkos": ("https://kramerius.msvk.cz/search/api/client/v7.0/", "https://kramerius.msvk.cz/uuid/"),
}
CDK_FIELDS = {
    "fedora.model": "model",
    "root_title": "root.title",
    "datum_begin": "date_range_start.year",
    "datum_str": "date.str",
    "dostupnost": "accessibility",
    "PID": "pid",
}
DATUM_BEGIN = re.compile(r"\bdatum_begin:(\[[^\]]*\]|\d+)")
PID_RE = re.compile(r"uuid:[0-9a-f-]{36}")
MODS_NS = {"m": "http://www.loc.gov/mods/v3"}
PROTECTION_YEARS = 70
CERT_ARMY = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "certificates", "digicert_global_g2_tls_rsa_sha256_2020_ca1.pem"
)

PUBLIC_FILTER = "licenses.facet:public"
DNNT_FILTER = f"licenses.facet:(dnnto OR dnntonline) AND -{PUBLIC_FILTER}"   # readable after login at ndk.cz
MAX_PAGES = 3000   # only periodicals exceed this: list all pages for a single issue instead


def ssl_context(base):
    """Default TLS verification; optionally loads intermediate CA for kramerius.army.cz if present."""
    ctx = ssl.create_default_context()
    host = urllib.parse.urlsplit(base).hostname or ""
    if host.endswith("army.cz") and os.path.exists(CERT_ARMY):
        ctx.load_verify_locations(CERT_ARMY)
    return ctx


def fetch_k5(base, url, attempt=1):
    """Fetch content from Kramerius v5 (NKP, army, --server). Non-public/missing items exit with a clear message."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": polite.UA})
        with urllib.request.urlopen(req, timeout=90, context=ssl_context(base)) as r:
            return r.read()
    except http.client.HTTPException as e:
        if attempt < 2:
            time.sleep(5)
            return fetch_k5(base, url, attempt + 1)
        sys.exit(
            f"{base} truncated the response twice ({type(e).__name__}) – try again later; "
            "for searches, request fewer rows."
        )
    except urllib.error.HTTPError as e:
        if e.code == 403:
            sys.exit(
                "Work is not publicly accessible (licence) – readable only in the library reading room "
                "(DNNT: log in at ndk.cz)."
            )
        if e.code == 404:
            sys.exit(
                "Not found (HTTP 404): wrong UUID, different library (--army / --library?), "
                "or the page has no OCR text or image."
            )
        sys.exit(f"Library returned HTTP {e.code}: {url}")
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"{base} did not answer ({type(e).__name__}: {str(getattr(e, 'reason', e))[:150]}).")


def get_k7(url):
    req = urllib.request.Request(url, headers={"User-Agent": polite.UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read()


def page_uuid(spec):
    """Extract page UUID from a bare UUID, 'uuid:…', or a browser viewer URL (last UUID wins)."""
    if "@" in spec:
        sys.exit(
            "A page inside a PDF document (uuid@number) has no standalone OCR text or image – "
            "open the document in the browser."
        )
    matches = re.findall(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", spec)
    if not matches:
        sys.exit(f"Not a page UUID or viewer link containing one: {spec}")
    return "uuid:" + matches[-1].lower()


def viewer_link(base, doc):
    """Browser viewer link for Kramerius v5: /view/<parent>?page=<page>."""
    pid = doc["PID"]
    if "@" in pid:
        doc_pid, page_no = pid.split("@", 1)
        return f"{base}/view/{doc_pid}  (page {page_no} in PDF)"
    parent = doc.get("parent_pid") or []
    parent = parent if isinstance(parent, str) else (parent[0] if parent else None)
    return f"{base}/view/{parent}?page={pid}" if parent and parent != pid else f"{base}/view/{pid}"


def nk_query(q):
    """NKP query fix: expand datum_begin with rok so periodical pages (where datum_begin is 0) are not dropped."""
    return DATUM_BEGIN.sub(lambda m: f"(datum_begin:{m[1]} OR rok:{m[1]})", q)


def cdk_query(q):
    """Translate Kramerius v5 field names to ČDK / Kramerius v7 field names."""
    return re.sub(r"\b(" + "|".join(map(re.escape, CDK_FIELDS)) + r"):", lambda m: CDK_FIELDS[m.group(1)] + ":", q)


def search_k5(base, query, rows):
    q = nk_query(query) if base == NKP else query
    params = {
        "q": f"({q}) AND fedora.model:page",
        "fl": "PID,parent_pid,root_title,root_pid,datum_str,details,dostupnost,dnnt,dnnt-labels",
        "rows": rows,
        "wt": "json",
        "hl": "true",
        "hl.fl": "text_ocr",
        "hl.fragsize": "250",
        "hl.snippets": "3",
    }
    try:
        d = json.loads(fetch_k5(base, base + "/search/api/v5.0/search?" + urllib.parse.urlencode(params)))
    except ValueError:
        sys.exit(
            f"{base} did not return JSON – it probably does not expose Kramerius v5 (search/api/v5.0); "
            "try --library."
        )
    print("found", d["response"]["numFound"])
    hl = d.get("highlighting", {})
    for x in d["response"]["docs"]:
        det = x.get("details")
        det = " ".join(" ".join(det if isinstance(det, list) else [str(det or "")]).replace("##", " ").split())
        access = x.get("dostupnost") or "?"   # Kramerius v5 field name is Czech (dostupnost = availability)
        labels = x.get("dnnt-labels")
        if access == "private" and ("dnnto" in labels if labels else x.get("dnnt")):
            access = "private+DNNT"
        print("-", x.get("datum_str"), "|", str(x.get("root_title"))[:60], "|", det[:40], "|", x["PID"], "|", access)
        print("   ", viewer_link(base, x))
        h = " ".join(" | ".join(hl.get(x["PID"], {}).get("text_ocr", [])).split())[:400]
        if h:
            print("   ", h)
    if not d["response"]["numFound"] and "datum_begin" in query and base == ARMY:
        print("Note: WWI casualty lists lack datum_begin – try the query without a year filter.")


def error_reason(e):
    return f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else str(getattr(e, "reason", e))


def unsearched_warning(where, e):
    """Print a clear warning instead of a traceback so the researcher knows which libraries were NOT searched."""
    print(
        f"WARNING: {where} did not answer ({error_reason(e)}) – its libraries remained UNSEARCHED, "
        "matches there are not ruled out. Try again later.",
        file=sys.stderr,
    )


def search_k7(api, link_base, q, rows, library=None):
    """Search in Kramerius v7 (ČDK or a regional library outside ČDK)."""
    q = f"({cdk_query(q)}) AND model:page"
    if library:
        q += f" AND cdk.collection:{re.sub(r'[^a-z0-9_-]', '', library.lower())}"
    params = {
        "q": q,
        "fl": "pid,root.title,root.pid,date.str,page.number,licenses.facet,cdk.collection",
        "rows": rows,
    }
    d = json.loads(get_k7(api + "search?" + urllib.parse.urlencode(params)))
    print("found", d["response"]["numFound"])
    for x in d["response"]["docs"]:
        lic = sorted(set(x.get("licenses.facet") or []))
        access = "public" if "public" in lic else ("private+" + "+".join(lic) if lic else "private")
        print(
            "-", x.get("date.str"), "|", str(x.get("root.title"))[:60], "| p.", x.get("page.number", ""), "|",
            x["pid"], "|", access, "|", ",".join(x.get("cdk.collection") or []),
        )
    print(f"Link: {link_base}<pid>. \"public\" = readable, not necessarily public domain: check `kramerius.py authors <pid>` before reusing an image.")


def search_library(q, rows, library):
    """Search another library via ČDK, regional libraries outside ČDK directly, or 'all' for both."""
    library = library.lower()
    outside = [(f"Kramerius {k} (outside ČDK)", *OUTSIDE_CDK[k], None) for k in OUTSIDE_CDK if library in (k, "all")]
    cdk = [] if library in OUTSIDE_CDK else [
        ("Czech Digital Library (ČDK)", CDK, CDK_LINK, None if library == "all" else library)
    ]
    failed = False
    for name, api, link_base, collection in cdk + outside:
        if library == "all":
            print(f"== {name}", flush=True)
        try:
            search_k7(api, link_base, q, rows, collection)
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
            unsearched_warning(name, e)
            failed = True
    if failed and library not in OUTSIDE_CDK:
        print(f"ČDK also omits some libraries; outside it: --library {' / '.join(OUTSIDE_CDK)}.", file=sys.stderr)
    return not failed


def text_url(pid, libraries, api=CDK):
    """Where to fetch page OCR. If NKP holds the page, read directly from NKP (ČDK returns 403 for the strictest copy)."""
    if "nkp" in (libraries or []):
        return f"{NK_API}item/{pid}/streams/TEXT_OCR"
    return f"{api}items/{pid}/ocr/text"


def lookup_doc(api, pid, fl):
    return next(
        iter(
            json.loads(get_k7(api + "search?" + urllib.parse.urlencode({"q": f'pid:"{pid}"', "fl": fl})))["response"]["docs"]
        ),
        None,
    )


def find_pid(pid, fl):
    """Return (api, doc) from ČDK or a regional Kramerius outside ČDK; (None, None) if not found anywhere."""
    try:
        if doc := lookup_doc(CDK, pid, fl):
            return CDK, doc
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
        unsearched_warning("Czech Digital Library (ČDK)", e)
    for code, (api, _) in OUTSIDE_CDK.items():
        try:
            if doc := lookup_doc(api, pid, fl):
                return api, {**doc, "cdk.collection": [code]}
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
            unsearched_warning(f"Kramerius {code}", e)
    return None, None


def decode_ocr(b):
    """Decode page OCR bytes: some libraries serve UTF-16 (with or without BOM), which looks garbled if read as UTF-8."""
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    if len(b) > 1 and b.count(0) > len(b) // 4:   # UTF-16 without BOM: every second byte is NUL
        return b.decode("utf-16-le" if b[1::2].count(0) > b[::2].count(0) else "utf-16-be", "replace")
    return b.decode("utf-8-sig", "replace")


def _print_text(t, pattern=None, pid=None):
    if not pattern:
        print(t)
        return
    t = re.sub(r"\s+", " ", t)
    matches = list(re.finditer(pattern, t, re.I))
    if not matches:
        print(f'Pattern "{pattern}" not found in page text.')
    end = -1
    for m in matches:
        if m.start() < end:
            continue
        end = m.end() + 300
        print("…" + t[max(0, m.start() - 300):end] + "…\n")
    if pid:
        print(f'{len(matches)} matches for "{pattern}" on page {pid}')


def text_k5(base, spec, pattern=None):
    pid = page_uuid(spec)
    t = decode_ocr(fetch_k5(base, f"{base}/search/api/v5.0/item/{pid}/streams/TEXT_OCR"))
    _print_text(t, pattern)


def text_k7(spec, pattern=None):
    pid = page_uuid(spec)
    api, doc = find_pid(pid, "pid,cdk.collection")
    if not api:
        # Fallback directly to NKP if ČDK is unreachable
        return text_k5(NKP, pid, pattern)
    urls = [text_url(pid, doc.get("cdk.collection") or [], api)] + [
        f"{a}items/{pid}/ocr/text" for a, _ in OUTSIDE_CDK.values() if a != api
    ]
    for url in urls:
        try:
            t = re.sub(r"\s+", " ", decode_ocr(get_k7(url)))
            return _print_text(t, pattern, pid)
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404):
                raise
    sys.exit(
        f"{pid}: page OCR text is not public in any library "
        "(non-public pages must be read manually after logging in at ndk.cz)."
    )


def k7_api_from_url(spec):
    """Return Kramerius v7 API base if `spec` is a URL into ČDK or a regional library outside ČDK (else None = K5)."""
    host = (urllib.parse.urlsplit(spec).hostname or "").lower()
    if not host:
        return None
    for api, _ in OUTSIDE_CDK.values():
        if host == urllib.parse.urlsplit(api).hostname:
            return api
    return CDK if host.endswith("ceskadigitalniknihovna.cz") else None


def download_image(base, spec, out_path):
    pid = page_uuid(spec)
    if os.path.exists(out_path):
        sys.exit(f"File already exists, refusing to overwrite: {out_path}")
    api = k7_api_from_url(spec)   # regional libraries and ČDK (K7) use items/<pid>/image instead of /search/img
    url = f"{api}items/{pid}/image" if api else f"{base}/search/img?pid={pid}&stream=IMG_FULL&action=GETRAW"
    data = fetch_k5(api or base, url)
    ext = ".jpg" if data[:2] == b"\xff\xd8" else ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else None
    if not ext:
        sys.exit(
            "Library did not return a JPEG or PNG image (different format or error page) – "
            "open the page in the browser."
        )
    if os.path.splitext(out_path)[1].lower() not in ((".jpg", ".jpeg") if ext == ".jpg" else (".png",)):
        sys.exit(f"Image is {ext[1:].upper()} – give the output file the {ext} extension: {out_path}")
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    try:
        with open(out_path, "xb") as f:
            f.write(data)
    except FileExistsError:
        sys.exit(f"File already exists, refusing to overwrite: {out_path}")
    print(f"saved: {out_path} ({len(data) // 1024} kB)")


def death_year(date_str):
    """'1843-1903' -> 1903; '1880-', 'b. 1880' -> None (living or death year unknown)."""
    years = re.findall(r"\b(1[0-9]\d\d|20\d\d)\b", date_str or "")
    if len(years) >= 2 or re.search(r"zem[řr]|†|\bd\.|\bdied\b|\bgest\.", date_str or "", re.I):
        return int(years[-1]) if years else None
    return None


def authors_from_mods(xml_data):
    """Return ([(name, dates, role)], date_issued) from a MODS XML record."""
    root = ET.fromstring(xml_data)
    mods = root if root.tag.endswith("}mods") else root.find("m:mods", MODS_NS)
    if mods is None:
        return [], None
    out = []
    for n in mods.findall("m:name", MODS_NS):
        name = ", ".join(p.text.strip() for p in n.findall("m:namePart", MODS_NS) if p.text and p.get("type") != "date")
        date = " ".join(p.text.strip() for p in n.findall("m:namePart[@type='date']", MODS_NS) if p.text)
        role = ", ".join(r.text.strip() for r in n.findall("m:role/m:roleTerm", MODS_NS) if r.text)
        if name:
            out.append((name, date, role))
    issued = next((v.text for v in mods.iter(f"{{{MODS_NS['m']}}}dateIssued") if v.text), None)
    return out, issued


def copyright_end(authors_list, issued):
    """Return (year the work enters public domain on 1 Jan, or None, explanation)."""
    if not authors_list:
        m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", issued or "")
        if not m:
            return None, "neither author nor publication year in catalogue – verify in the library catalogue"
        return int(m.group(1)) + PROTECTION_YEARS + 1, (
            "no author in catalogue: anonymous work is protected 70 years from publication – "
            "verify the author is truly unknown (maps: draughtsman, publisher)"
        )
    years = [death_year(d) for _, d, _ in authors_list]
    known = max((r for r in years if r), default=None)
    if None in years and not (known and known + PROTECTION_YEARS + 1 > time.localtime().tm_year):
        return None, (
            "death year missing for at least one author (living or unknown) – "
            "look it up (Wikidata, authority file); treat as protected until verified"
        )
    suffix = ", death year missing for another author (protection may last even longer)" if None in years else ""
    return known + PROTECTION_YEARS + 1, f"author died {known}" + suffix


def permanent_url(api, pid):
    return next((link for a, link in OUTSIDE_CDK.values() if a == api), CDK_LINK) + pid


def page_order(doc):
    """Order of a page in a book: volume/part, then index within it.
    page.index can repeat when a volume was scanned twice; rels_ext_index.sort stays unique."""
    return doc.get("own_parent.pid") or "", doc.get("rels_ext_index.sort", -1)


def page_ranges(page_docs):
    """Group public pages by volume/part into contiguous spans: [(part_title, [(first_page, last_page)])]."""
    parts = {}
    for doc in sorted(page_docs, key=page_order):
        spans = parts.setdefault(doc.get("own_parent.pid"), (doc.get("own_parent.title") or "?", []))[1]
        if spans and page_order(doc)[1] == page_order(spans[-1][1])[1] + 1:
            spans[-1][1] = doc
        else:
            spans.append([doc, doc])
    return [
        (title, [(a.get("page.number") or "?", b.get("page.number") or "?") for a, b in spans])
        for title, spans in parts.values()
    ]


def pages(spec, with_pid=False):
    """Licence breakdown per page of a book, volume, or periodical issue (given a page UUID, inspects the book)."""
    pid = page_uuid(spec)
    api, doc = find_pid(pid, "pid,root.pid,root.title,model,date.str,licenses,cdk.collection")
    if not api:
        sys.exit(f"{pid} was not found in the Czech Digital Library or in {', '.join(OUTSIDE_CDK)}")
    root_pid = doc.get("root.pid") or pid
    if doc.get("model") == "page":   # page from search: inspect the entire book
        pid, doc = root_pid, lookup_doc(api, root_pid, "pid,root.pid,root.title,date.str,licenses,cdk.collection") or doc
    # volume or periodical issue: only its direct pages (ČDK rejects leading wildcard in pid_paths)
    q = f'{"root.pid" if pid == root_pid else "own_parent.pid"}:"{pid}" AND model:page'
    params = {"q": q, "rows": "0", "facet": "true", "facet.query": [PUBLIC_FILTER, DNNT_FILTER]}
    d = json.loads(get_k7(api + "search?" + urllib.parse.urlencode(params, doseq=True)))
    total, fq = d["response"]["numFound"], d["facet_counts"]["facet_queries"]
    pub, dnnt = fq[PUBLIC_FILTER], fq[DNNT_FILTER]
    print(
        f"{doc.get('root.title')} ({doc.get('date.str') or '?'}), {pid}, "
        f"library {','.join(doc.get('cdk.collection') or [])}, "
        f"record licence {','.join(doc.get('licenses') or []) or '– (non-public)'}"
    )
    if not total:
        sys.exit(f"{pid}: no pages directly underneath – pass the UUID of a book, volume, or periodical issue (not a year)")
    print(f"pages {total}: public {pub}, after login at ndk.cz (DNNT) {dnnt}, library-only {total - pub - dnnt}")
    if pub < total:
        code = next((k for k, (a, _) in OUTSIDE_CDK.items() if a == api), (doc.get("cdk.collection") or ["all"])[0])
        print(
            "Find non-public pages containing a word (page numbers for library visit; DNNT list via dnnt.py): "
            f"kramerius.py 'root.pid:\"{root_pid}\" AND text_ocr:Word' 50 --library {code}"
        )
    if not pub:
        return
    params = {
        "q": f"{q} AND {PUBLIC_FILTER}",
        "fl": "pid,page.number,rels_ext_index.sort,own_parent.pid,own_parent.title",
        "rows": MAX_PAGES,
    }
    docs = json.loads(get_k7(api + "search?" + urllib.parse.urlencode(params)))["response"]["docs"]
    print("Public pages (OCR text: kramerius.py text <pid>; image only after `kramerius.py authors`):")
    if with_pid:
        for x in sorted(docs, key=page_order):
            print(f"  {x.get('own_parent.title') or '?'} | p. {x.get('page.number') or '?'} | {x['pid']}")
    else:
        for title, spans in page_ranges(docs):
            print(f"  {title}: p. " + ", ".join(a if a == b else f"{a}–{b}" for a, b in spans))
    if pub > len(docs):
        print(f"Listed {len(docs)} of {pub}: pass the UUID of a specific periodical issue.")


def titles(q, rows):
    """Faceted page counts by title via ČDK (NKP tokenises root_title into words, so faceting works only on ČDK)."""
    params = {
        "q": f"({cdk_query(q)}) AND model:page",
        "rows": 0,
        "facet": "true",
        "facet.field": "root.title",
        "facet.limit": rows,
        "facet.mincount": 1,
    }
    try:
        d = json.loads(get_k7(CDK + "search?" + urllib.parse.urlencode(params)))
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
        unsearched_warning("Czech Digital Library (ČDK)", e)
        return False
    print("found", d["response"]["numFound"])
    f = d["facet_counts"]["facet_fields"]["root.title"]   # Solr flat list: [title, count, title, count, ...]
    for title, n in zip(f[::2], f[1::2]):
        print(f"{n:7} | {title}")
    return True


def books(stems, rows):
    """Monographs with a place stem in the title via ČDK (titles.search is tokenised; stem* matches adjectives too)."""
    stems = [re.sub(r"[^\w-]", "", k.lower()) for k in stems]
    if not stems or not all(stems):
        sys.exit("books: provide a place name stem, e.g. `kramerius.py books žamber`")
    q = "(" + " OR ".join(f"titles.search:{k}*" for k in stems) + ") AND model:monograph"
    params = {
        "q": q,
        "fl": "pid,title.search,date.str,licenses.facet",
        "rows": rows,
        "sort": "date_range_start.year asc",
    }
    try:
        d = json.loads(get_k7(CDK + "search?" + urllib.parse.urlencode(params)))
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as e:
        unsearched_warning("Czech Digital Library (ČDK)", e)
        return False
    print("found", d["response"]["numFound"])
    for x in d["response"]["docs"]:
        lic = set(x.get("licenses.facet") or [])
        access = "public" if "public" in lic else ("DNNT" if lic & {"dnnto", "dnntonline"} else "library-only")
        print("-", x.get("date.str") or "?", "|", str(x.get("title.search"))[:110], "|", x["pid"], "|", access)
    print(f"Link: {CDK_LINK}<pid>. Search inside a book: 'root_title:\"<title>\" AND text_ocr:<house_no or name>'.")
    return True


def authors(spec):
    pid = page_uuid(spec)
    api, doc = find_pid(pid, "pid,root.pid,root.title,model,date.str,licenses,accessibility,cdk.collection")
    if not api:
        sys.exit(f"{pid} was not found in the Czech Digital Library or in {', '.join(OUTSIDE_CDK)}")
    root_pid = doc.get("root.pid") or pid
    print(
        f"{doc.get('root.title')} ({doc.get('date.str') or '?'}), {root_pid}, "
        f"library {','.join(doc.get('cdk.collection') or [])}, "
        f"access {doc.get('accessibility')}, licence {','.join(doc.get('licenses') or []) or '–'}"
    )
    items, issued = authors_from_mods(get_k7(f"{api}items/{root_pid}/metadata/mods"))
    if not items and root_pid != pid:
        items, issued2 = authors_from_mods(get_k7(f"{api}items/{pid}/metadata/mods"))
        issued = issued or issued2
    for name, dates, role in items:
        print(f"  {name}{f' ({dates})' if dates else ' (dates missing in catalogue)'}{f' – {role}' if role else ''}")
    year, why = copyright_end(items, issued)
    if year is None:
        print(f"Public domain: UNVERIFIED – {why}.")
    elif year <= time.localtime().tm_year:
        print(
            f"Public domain since 1 Jan {year} ({why}). Source credit: \"Kramerius, public domain\" with title, year, "
            "author, library, and permanent link " + permanent_url(api, root_pid)
        )
    else:
        print(f"PROTECTED until 31 Dec {year - 1} ({why}): do not include images in public output, cite facts only.")
    print("Catalogues are often incomplete (draughtsman, co-author of a map): inspect the title page or colophon too.")


def parse_server(a):
    if "--army" in a:
        a.remove("--army")
        return ARMY, True
    if "--server" not in a:
        return NKP, False
    i = a.index("--server")
    if i + 1 >= len(a):
        sys.exit("--server needs the library address (https://…).")
    server = a[i + 1].rstrip("/")
    del a[i:i + 2]
    s = urllib.parse.urlsplit(server)
    if (
        s.scheme != "https" or s.username or s.password or s.port not in (None, 443) or s.query or s.fragment or s.path
        or not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", s.hostname or "")
        or re.fullmatch(r"[0-9.]+", s.hostname or "")
    ):
        sys.exit("--server must be https:// and the domain name of the library (e.g. https://kramerius.army.cz).")
    return server, True


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__.strip())
        sys.exit(0 if a else 2)
    base, custom_server = parse_server(a)
    if a and a[0] in ("text", "--text", "authors", "--authors", "pages", "--pages"):
        if len(a) < 2:
            sys.exit(f"{a[0]}: provide a page UUID or browser viewer link.")
        if a[0] in ("text", "--text"):
            pat = a[2] if len(a) > 2 else None
            return text_k5(base, a[1], pat) if custom_server else text_k7(a[1], pat)
        if a[0] in ("pages", "--pages"):
            return pages(a[1], "--pid" in a[2:])
        return authors(a[1])
    if a and a[0] == "--image":
        if len(a) < 3:
            sys.exit("--image needs a page UUID (or link) and an output file (.jpg/.png).")
        return download_image(base, a[1], a[2])
    if a and a[0] == "books":
        stems = a[1:]
        rows = stems.pop() if stems and stems[-1].isdigit() else "50"
        if not books(stems, rows):
            sys.exit(1)
        return
    if "--titles" in a:
        a = [x for x in a if x != "--titles"]
        if not a:
            sys.exit("--titles: missing query, e.g. `kramerius.py 'text_ocr:Village' --titles`")
        if not titles(a[0], a[1] if len(a) > 1 else "30"):
            sys.exit(1)
        return
    library = None
    if "--library" in a:
        i = a.index("--library")
        if i + 1 >= len(a):
            sys.exit("--library: missing code (vkol, mzk, cuni, kvkli, kkvhb, cbvk, svkpk, svkos, or all)")
        library = a[i + 1]
        del a[i:i + 2]
    if not a:
        sys.exit("Missing query – see `kramerius.py -h`.")
    q, rows = a[0], a[1] if len(a) > 1 else "30"
    if library:
        if not search_library(q, rows, library):
            sys.exit(1)
    else:
        search_k5(base, q, rows)


if __name__ == "__main__":
    main()

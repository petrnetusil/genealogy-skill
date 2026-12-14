#!/usr/bin/env python3
"""Partial websites ("variants") of the family tree, built from the same data as the main website.

A variant shows only one branch of the tree: its home person is an ancestor of the main tree (e.g. the father,
Kekulé 2) and every person is renumbered so that this ancestor becomes number 1 (2 → 1, 4 → 2, 5 → 3, 8 → 4 …).
The lines (fan chart) of the variant are derived dynamically via tools/kekule.py for any line generation.
Data of the rest of the tree never get into the copy (people, records, images, memories, signatures, houses,
villages, chapters of texts, news points mentioning surnames or places of other branches); hypotheses stay on
the main website only.

Configuration – data/variants.json (a list; missing or empty file = no variants, only the main website):
  [
    {"name": "father",                      # required: folder variants/<name>/, letters a-z, digits, - and _
     "root": 2,                             # required: Kekulé number of the variant's home person (>= 2)
     "title": "The Novák family tree",      # required: website title of the variant
     "gate": {"question": "…", "answer": "…"},   # required: login question and answer (str or list[str])
     "domain": "",                          # optional: custom domain (e.g. "novak.example.org"); empty = workers.dev
     "worker": "",                          # optional: Cloudflare worker name; default "<main worker>-<name>"
     "story": "story_novak.md",             # optional: story file in data/ shown as the variant's story
     "story_config": {"menu": "…", "line": 8, "button": "…"},   # optional: website.json "story" of the variant
     "home_curiosities": ["…"],             # optional: titles of home-page curiosity cards to keep
     "from_version": 1,                     # optional: earliest news.json version to include (default 1)
     "lines": {"9": ["Dubois", "Weavers from Ghent."]},   # optional: names/descriptions of variant lines
     "hide_words": ["Opwijk"]}              # optional: extra words (typical places of other branches)
  ]
The variants file is never exported to the website (the answers would otherwise leak) – keep the gate answers
only there, not in website.json.

Usage (from the project root):
  python3 -I tools/site_variants.py <name> [--deploy|--build|--deploy-only]
  python3 -I tools/site_variants.py --all [--deploy|--build]
  python3 -I tools/site_variants.py --deploy-main       deploys the main website (web/) to Cloudflare
  python3 -I tools/site_variants.py --list              prints the variant names, one per line
  python3 -I tools/site_variants.py --urls              prints "<site>\\t<url>" of the main site and each variant
"""
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DATA = os.path.join(ROOT, "data")
CONFIG = os.path.join(DATA, "variants.json")

if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import data_io   # noqa: E402
import kekule as ke   # noqa: E402

NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
WORKER_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,48}[a-z0-9])?")
# Copied from web/ into the variant: everything except dependencies, build output and generated or image files.
WEB_SKIP = {"node_modules", "dist", ".astro", ".wrangler", "wrangler.jsonc", "nginx.conf", "apache.htaccess"}
WEB_SKIP_PATHS = {
    "public/img", "public/full", "public/login.html", "public/fan-preview.svg",
    "src/data", "src/generated", "cloudflare/worker.js", "netlify/edge-functions",
}
FORBIDDEN_QUESTIONS_JARGON = re.compile(
    r"\b(?:MCP|Radware|Playwright|DGS)\b|Chrome\s+DevTools|inv\.\s*no\.|(?<![=/:])uuid:[0-9a-f-]{8,}|ANNO[A-Z]*_",
    re.I,
)
REDIRECT_RE = re.compile(r'<meta http-equiv="refresh" content="\d+;url=/person/([^/"]+)/"')


def jload(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def jdump(path, obj):
    data_io.atomic_write_json(path, obj, indent=1, lock=False)


def variants(config_path=None):
    """Variants from data/variants.json, checked; [] when the file is missing or empty."""
    cfg_path = config_path or os.path.join(DATA, "variants.json")
    try:
        v = jload(cfg_path, [])
    except ValueError as e:
        sys.exit(f"ERROR: data/variants.json is not valid JSON: {e}")
    if isinstance(v, dict):   # also accept {"father": {...}, …}
        v = [dict(c, name=c.get("name", n)) for n, c in v.items()]
    if not isinstance(v, list):
        sys.exit("ERROR: data/variants.json must be a list of variants (see tools/site_variants.py --help).")
    seen = set()
    for c in v:
        n = str(c.get("name", ""))
        if not NAME_RE.fullmatch(n) or n in seen:
            sys.exit(f"ERROR: data/variants.json – bad or duplicate name {n!r} (letters a-z, digits, - and _).")
        seen.add(n)
        if not isinstance(c.get("root"), int) or c["root"] < 2:
            sys.exit(f"ERROR: data/variants.json – variant {n}: \"root\" must be a Kekulé number >= 2 (e.g. 2 = father).")
    return v


def find(name):
    for c in variants():
        if c["name"] == name:
            return c
    sys.exit(f"ERROR: variant {name!r} is not in data/variants.json.\n" + __doc__)


def in_branch(k, root):
    """Return True if person k (Kekulé of the main tree) belongs to the branch of `root`."""
    return ke.in_branch(k, root)


def new_number(k, root):
    """Kekulé in the variant, where `root` becomes home person 1."""
    return ke.renumber(k, root)


def old_number(n, root):
    """Original Kekulé number in the full tree from a variant number."""
    return ke.old_number(n, root)


def neutral_people(root):
    """People outside the branch allowed on a shared document (path from root to 1 + other parents on that path)."""
    return ke.neutral_people(root)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def person_links(text):
    return re.findall(r"/person/([^/\s)\"'#?<>\]]+)", text)


def rewrite_person_links(text, premap):
    """Rewrite `/person/<old_slug>/` links to the variant's slug according to `{old: new}`."""
    if not premap or not isinstance(text, str) or "/person/" not in text:
        return text
    return re.sub(
        r"/person/([^/\s)\"'#?<>\]]+)",
        lambda m: "/person/" + premap.get(m.group(1), m.group(1)),
        text,
    )


def _rewrite_in_data(obj, premap):
    if not premap:
        return obj
    if isinstance(obj, str):
        return rewrite_person_links(obj, premap)
    if isinstance(obj, list):
        return [_rewrite_in_data(x, premap) for x in obj]
    if isinstance(obj, dict):
        return {k: _rewrite_in_data(v, premap) for k, v in obj.items()}
    return obj


def card_title(c):
    return c.get("title") or c.get("heading") or ""


def main_worker(cfg):
    cf = cfg.get("cloudflare") or {}
    return (cf.get("worker") or "").strip() or "genealogy"


def variant_worker(conf, main_cfg):
    worker = (conf.get("worker") or f"{main_worker(main_cfg)}-{conf['name']}".replace("_", "-"))[:50].strip("-")
    if not WORKER_RE.fullmatch(worker):
        sys.exit(f"ERROR: variant {conf['name']}: worker name {worker!r} – only lowercase letters, digits and hyphens.")
    return worker


def _valid_answers(val):
    raw = val if isinstance(val, list) else ([] if val is None else [val])
    return [x for x in raw if x is not None and norm(str(x))]


def build_gate(main_gate, var_gate, name):
    """Build a clean gate dict for a variant (accepts str | list[str]) without leaking keys from the main gate."""
    ans = (var_gate or {}).get("answer")
    if not _valid_answers(ans):
        raise ValueError(f"ERROR: data/variants.json – variant {name}: gate.answer is missing – the website would be open.")
    return {
        "intro": (var_gate or {}).get("intro") or (main_gate or {}).get("intro", "This website is only for family and relatives."),
        "question": (var_gate or {}).get("question", ""),
        "answer": ans,
    }


def filter_same(same, root, P0):
    """Filter and renumber SAME aliases for a variant: alias must be in branch (`in_branch`), target in `P0`."""
    return {
        new_number(a, root): new_number(c, root)
        for a, c in (same or {}).items()
        if isinstance(a, int) and isinstance(c, int) and in_branch(a, root) and c in P0
    }


def filter_signatures(signatures, P0, root):
    """Filter ancestor signatures to people in `P0` and renumber `person` to variant Kekulé numbers."""
    return [
        dict(s, person=new_number(s["person"], root))
        for s in (signatures or [])
        if isinstance(s, dict) and s.get("person") in P0
    ]


def filter_family_questions(data, name):
    """Filter `data/family_questions.json` for a variant: keep `callout` and only this variant's side."""
    sides = (data or {}).get("sides") or {}
    return {
        "callout": (data or {}).get("callout") or {},
        "sides": {name: sides[name]} if name in sides else {},
    }


def filter_issues(issues, P0, renumber_fn):
    """Filter 3-tuple ISSUES to those whose linked people all belong to `P0`, renumbered."""
    return [
        (x[0], x[1], [renumber_fn(k) for k in x[2]])
        for x in (issues or [])
        if isinstance(x, (tuple, list)) and len(x) == 3 and x[2] and all(k in P0 for k in x[2])
    ]


def filter_houses(houses_raw, name, P0, excluded, recs, doc_imgs, all_doc_imgs, renumber_fn):
    """Filter `data/houses.json` for a variant, preserving inline dict photos and renumbering people."""
    out = []
    for d in houses_raw or []:
        if not isinstance(d, dict):
            continue
        side = (d.get("side") or "").strip()
        ppl = [o for o in d.get("people", []) if isinstance(o, int)]
        if side:
            if side != name:
                continue
        else:
            if not (any(o in P0 for o in ppl) and not any(o in excluded for o in ppl)):
                continue
        out.append(dict(
            d,
            people=[renumber_fn(o) for o in ppl if o in P0],
            records=[r for r in d.get("records", []) if r in recs],
            photos=[
                f for f in d.get("photos", [])
                if (
                    f in doc_imgs if isinstance(f, str)
                    else isinstance(f, dict) and f.get("img") and (f["img"] in doc_imgs or f["img"] not in all_doc_imgs)
                )
            ],
        ))
    return out


def filter_villages(villages_src, places_cfg, P, houses_out):
    """Return sorted filenames of `data/villages/*.json` that have verified events and match P or houses_out."""
    if not os.path.isdir(villages_src):
        return []
    house_villages = {d.get("village") for d in (houses_out or []) if isinstance(d, dict) and d.get("village")}
    facts_list = [" ".join(f for f in p.get("f", []) if isinstance(f, str)) for p in P.values()]
    matched = []
    for fn in sorted(os.listdir(villages_src)):
        if not fn.endswith(".json"):
            continue
        v = jload(os.path.join(villages_src, fn), {})
        if not isinstance(v, dict):
            continue
        if not any(isinstance(e, dict) and e.get("status") == "verified" for e in v.get("events", [])):
            continue
        vname = v.get("village", "")
        pat = v.get("re") or (places_cfg.get(v.get("place", "")) or {}).get("re") or (re.escape(vname) if vname else "")
        if not pat:
            continue
        rx = re.compile(pat)
        if vname in house_villages or any(rx.search(t) for t in facts_list):
            matched.append(fn)
    return matched


def filter_news(news, name, P0, recs, root, foreign, from_version=1):
    """Filter `news.json` for a variant: from `from_version`, without foreign surnames/words, renumbered by global Kekulé."""
    def mentions(text):
        words = [norm(s) for s in re.split(r"[\s,;:.()„“\"'–—/-]+", str(text or "")) if s]
        return any(w.startswith(c) for w in words for c in foreign)

    out = []
    for item in news or []:
        ver = item.get("version")
        if ver is not None and ver < from_version:
            continue
        ppl = [
            dict(o, k=new_number(o["k"], root), records=[r for r in o.get("records", []) if r in recs])
            for o in item.get("people", [])
            if isinstance(o, dict) and o.get("k") in P0
        ]
        points = []
        for b in item.get("points", []):
            if isinstance(b, dict):
                sites = b.get("sites", [])
                if "all" in sites or name in sites:
                    points.append(b.get("text", ""))
            elif not mentions(b):
                points.append(b)
        if points or ppl:
            titles = item.get("titles") or {}
            title = titles.get(name)
            if title is None:
                orig = item.get("title", "")
                title = orig if not mentions(orig) else ""
            entry = {k: v for k, v in item.items() if k not in ("titles", "points", "people", "title")}
            entry["title"] = title
            entry["points"] = points
            entry["people"] = ppl
            out.append(entry)
        elif ver is not None:
            out.append({"version": ver, "date": item.get("date", ""), "empty": True, "points": [], "people": []})
    return out


def check_questions():
    """Validate `data/family_questions.json` (called by `tools/check.py` K40):
    1–3 clear questions per side, no technical jargon (MCP, Radware, inv. no., uuid/ANNO)."""
    path = os.path.join(DATA, "family_questions.json")
    if not os.path.exists(path):
        return []
    try:
        data = jload(path, {})
    except Exception as ex:  # noqa: BLE001
        return [f"data/family_questions.json cannot be read: {ex}"]
    if not isinstance(data, dict):
        return ["data/family_questions.json must be a JSON object"]
    warns = []
    callout = data.get("callout") or {}
    if not callout.get("paragraphs"):
        warns.append("data/family_questions.json: missing family callout text (callout.paragraphs)")
    for txt in [callout.get("heading", ""), *(callout.get("paragraphs") or [])]:
        if isinstance(txt, str) and (m := FORBIDDEN_QUESTIONS_JARGON.search(txt)):
            warns.append(f"data/family_questions.json (callout): contains technical jargon \"{m.group(0)}\"")
    sides = data.get("sides") or {}
    # Check all configured variants (if variants.json exists) plus any sides defined in family_questions.json
    variant_names = []
    vpath = os.path.join(DATA, "variants.json")
    if os.path.exists(vpath):
        try:
            variant_names = [c["name"] for c in variants(vpath)]
        except SystemExit:
            variant_names = []
    for vname in variant_names:
        if vname not in sides:
            warns.append(f"data/family_questions.json: missing side \"{vname}\"")
    for sname, sdata in sides.items():
        if not isinstance(sdata, dict):
            continue
        qs = sdata.get("questions") or []
        if not (1 <= len(qs) <= 3):
            warns.append(f"data/family_questions.json ({sname}): expected 1–3 questions, found {len(qs)}")
        for i, q in enumerate(qs, 1):
            if not isinstance(q, dict):
                continue
            for field in (q.get("title", ""), q.get("text", "")):
                if isinstance(field, str) and (m := FORBIDDEN_QUESTIONS_JARGON.search(field)):
                    warns.append(f"data/family_questions.json ({sname}, question {i}): contains technical jargon \"{m.group(0)}\"")
    return warns


def person_pages(folder):
    """Inspect built person pages in `dist/person`: returns `(real_page_count, bad_redirects)`.
    Redirect pages from frozen slugs (`data/slugs.json`) are ignored in the count, but must point to a real page
    on the same site."""
    names = sorted(os.listdir(folder))
    redirs = {}
    for nm in names:
        f = os.path.join(folder, nm, "index.html")
        if os.path.exists(f):
            with open(f, encoding="utf-8") as fh:
                m = REDIRECT_RE.search(fh.read(2000))
        else:
            m = None
        if m:
            redirs[nm] = m.group(1)
    real = [nm for nm in names if nm not in redirs]
    real_set = set(real)
    bad = [f"{a} → {b}" for a, b in sorted(redirs.items()) if b not in real_set]
    return len(real), bad


def check_leak(P, site_people, page_count):
    """Return an error string if a built variant contains a person outside `P` or a mismatched page count, else None."""
    expected = {(p.get("n"), p.get("y")) for p in P.values()}
    leaked = sorted(
        o.get("name", "?") for o in (site_people or {}).values()
        if (o.get("name"), o.get("y")) not in expected
    )
    if leaked or not site_people or page_count != len(site_people):
        return (
            f"ERROR: the built variant contains people of other branches: {leaked[:5]} "
            f"({page_count} person pages, {len(site_people or {})} people) – not deploying."
        )
    return None


def variant_lines(ns, P0, root, conf):
    """Lines of the variant: names from config, else inherited from main LINES (for any `line_gen`),
    else the ancestor's surname."""
    L0, given = ns.get("LINES", {}), conf.get("lines") or {}
    main_rg = ke.line_gen(L0) if L0 else 3
    given_int_keys = [int(k) for k in given if str(k).isdigit()]
    target_rg = ke.line_gen(given_int_keys) if given_int_keys else 3
    out = {}
    for n in range(1 << target_rg, 2 << target_rg):
        if str(n) in given or n in given:
            g = given.get(str(n), given.get(n))
            out[n] = tuple(g) if isinstance(g, (list, tuple)) else (str(g), "")
            continue
        o = old_number(n, root)
        if o in L0:
            out[n] = tuple(L0[o])
            continue
        ol = ke.line_of(o, main_rg)
        if ol is not None and ol in L0 and o == ol << (ke.gen(o) - main_rg):
            out[n] = tuple(L0[ol])
        elif o in P0 and P0[o].get("n") and not P0[o]["n"].startswith("?"):
            parts = re.sub(r"\(.*?\)", "", P0[o]["n"]).split()
            if parts:
                out[n] = (parts[-1], "")
    return out


def ensure_symlink(target, link_path):
    """Create or repair symlink `link_path -> target` (fixes broken/moved symlinks)."""
    if os.path.islink(link_path):
        if os.readlink(link_path) == target and os.path.exists(link_path):
            return
        os.remove(link_path)
    elif os.path.exists(link_path):
        return
    try:
        os.symlink(target, link_path, target_is_directory=os.path.isdir(target))
    except OSError as e:
        sys.exit(f"ERROR: cannot create the link {link_path} ({e}). On Windows turn on Developer Mode "
                 "(symbolic links) and run again.")


def hardlink_or_copy(src, dst):
    """Hardlink `dst -> src` (zero extra disk space), falling back to `shutil.copy2` on EXDEV / Windows errors."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    st_s = os.stat(src)
    if os.path.lexists(dst):
        try:
            st_d = os.lstat(dst)
            if (
                not os.path.islink(dst)
                and st_s.st_ino == st_d.st_ino
                and st_s.st_dev == st_d.st_dev
                and int(st_s.st_mtime) == int(st_d.st_mtime)
            ):
                return False
        except OSError:
            pass
        os.unlink(dst)
    try:
        os.link(src, dst)
    except OSError as ex:
        if ex.errno in (errno.EXDEV, errno.EPERM, errno.EACCES):
            shutil.copy2(src, dst)
        else:
            raise
    return True


def _prepare_public_images(root, dst_web, wanted_keys, hl_path=None):
    """Link only the variant's needed images into `variants/<name>/web/public/{img,full}` and remove stale ones."""
    wanted = list(dict.fromkeys(k for k in wanted_keys if k))
    wanted_set = set(wanted)
    hl_data = jload(hl_path, {}) if hl_path and os.path.exists(hl_path) else {}
    hl_mtime = os.path.getmtime(hl_path) if hl_path and os.path.exists(hl_path) else 0
    for sub, raw_dir in (("img", os.path.join(root, "crops")), ("full", os.path.join(root, "sources"))):
        dst_dir = os.path.join(dst_web, "public", sub)
        os.makedirs(dst_dir, exist_ok=True)
        for fn in os.listdir(dst_dir):
            stem, ext = os.path.splitext(fn)
            if ext == ".jpg" and stem not in wanted_set:
                fp = os.path.join(dst_dir, fn)
                if os.path.isfile(fp) or os.path.islink(fp):
                    os.unlink(fp)
        pre_dir = os.path.join(root, "web", "public", sub)
        for key in wanted:
            raw_src = os.path.join(raw_dir, key + ".jpg")
            pre_src = os.path.join(pre_dir, key + ".jpg")
            dst = os.path.join(dst_dir, key + ".jpg")
            if sub == "full" and hl_data.get(key, {}).get("boxes"):
                if os.path.exists(pre_src) and os.path.exists(raw_src):
                    pre_m = os.path.getmtime(pre_src)
                    if pre_m >= os.path.getmtime(raw_src) and pre_m >= hl_mtime:
                        hardlink_or_copy(pre_src, dst)
                        continue
                if os.path.lexists(dst) and os.path.exists(raw_src):
                    if os.path.getmtime(dst) < max(os.path.getmtime(raw_src), hl_mtime):
                        os.unlink(dst)
                continue
            src = raw_src if os.path.exists(raw_src) else (pre_src if os.path.exists(pre_src) else None)
            if src:
                hardlink_or_copy(src, dst)


def merge_variant_slugs(main_slugs_path, variant_slugs_path, worker_name, root):
    """Merge a deployed variant's frozen slugs back into main `data/slugs.json` under `worker_name`."""
    if not os.path.exists(variant_slugs_path):
        return
    kop = jload(variant_slugs_path, {})
    with data_io.file_lock(main_slugs_path):
        cur = jload(main_slugs_path, {}) if os.path.exists(main_slugs_path) else {}
        cur[worker_name] = {
            str(old_number(int(k), root)): s
            for k, s in kop.get(worker_name, {}).items()
            if str(k).isdigit()
        }
        cur.setdefault("_redirects", {})[worker_name] = kop.get("_redirects", {}).get(worker_name, {})
        data_io.atomic_write_json(main_slugs_path, cur, indent=1, lock=False)


def build(conf):
    name, root = conf["name"], conf["root"]
    title = (conf.get("title") or "").strip()
    if not title:
        sys.exit(f"ERROR: data/variants.json – variant {name}: \"title\" is missing.")
    main_cfg = jload(os.path.join(DATA, "website.json"), {})
    try:
        gate_var = build_gate(main_cfg.get("gate"), conf.get("gate"), name)
    except ValueError as e:
        sys.exit(str(e))
    worker = variant_worker(conf, main_cfg)
    dst = os.path.join(ROOT, "variants", name)

    # --- people (AST-safe via data_io) ---
    ns = data_io.load_people(data_dir=DATA)
    if root not in ns["P"]:
        sys.exit(f"ERROR: variant {name}: person {root} is not in data/people.py.")
    n = lambda k: new_number(k, root)
    P0 = {k: p for k, p in ns["P"].items() if isinstance(k, int) and in_branch(k, root)}
    P = {n(k): p for k, p in P0.items()}
    SAME = filter_same(ns.get("SAME", {}), root, P0)
    SIDE = [dict(s, k=n(s["k"])) for s in ns.get("SIDE", []) if s.get("k") in P0]
    LINES = dict(sorted(variant_lines(ns, P0, root, conf).items()))
    ISSUES = filter_issues(ns.get("ISSUES", []), P0, n)
    neutral = neutral_people(root)
    excluded = {k for k in ns["P"] if isinstance(k, int) and k not in P0 and k not in neutral}

    os.makedirs(os.path.join(dst, "data"), exist_ok=True)

    # --- per-worker slugs isolation ---
    sl_path = os.path.join(DATA, "slugs.json")
    sl_all = jload(sl_path, {})
    sl_copy = {
        worker: {str(n(int(k))): s for k, s in sl_all.get(worker, {}).items() if str(k).isdigit() and int(k) in P0},
        "_redirects": {worker: sl_all.get("_redirects", {}).get(worker, {})},
    }
    jdump(os.path.join(dst, "data", "slugs.json"), sl_copy)

    data_io.atomic_write_text(
        os.path.join(dst, "data", "people.py"),
        f"# Trimmed copy of data/people.py for the website \"{title}\" – made by tools/site_variants.py, do not edit.\n"
        f"P = {P!r}\nLINES = {LINES!r}\nSIDE = {SIDE!r}\nISSUES = {ISSUES!r}\nHYPOTHESES = []\nSAME = {SAME!r}\n",
        lock=False,
    )

    # --- slugs of full tree vs variant (for filtering and rewriting /person/<slug>/ links) ---
    import export_web as ew   # noqa: E402
    main_w = main_worker(main_cfg)
    every = ew.person_slugs(ns["P"], ns.get("SAME", {}), ew.load_slugs(main_w, sl_path))
    pinned_var = {n(int(k)): s for k, s in sl_all.get(worker, {}).items() if str(k).isdigit() and int(k) in P0}
    target_slugs = ew.person_slugs(P, SAME, pinned_var)
    premap = {every[k]: target_slugs[n(k)] for k in P0 if k in every and n(k) in target_slugs and every[k] != target_slugs[n(k)]}
    forbidden = {s for k, s in every.items() if k in excluded or k in neutral}
    allowed = {s for k, s in every.items() if k in P0}

    # --- records, transcripts, volumes, highlights, places, lines ---
    recs = {r for p in P.values() for r in p.get("r", [])} | {r for s in SIDE for r in s.get("r", [])}
    rec_list = [z for z in jload(os.path.join(DATA, "records.json"), []) if z.get("key") in recs]
    vols = {z.get("volume") for z in rec_list}
    out = lambda fn, o: jdump(os.path.join(dst, "data", fn), o)
    out("records.json", rec_list)
    out("transcripts.json", {k: v for k, v in jload(os.path.join(DATA, "transcripts.json"), {}).items() if k in recs})
    vl = jload(os.path.join(DATA, "volumes.json"), {})
    out("volumes.json", {k: v for k, v in vl.items() if k in vols} if isinstance(vl, dict) else vl)
    hl_src = os.path.join(DATA, "highlights.json")
    hl_dst = os.path.join(dst, "data", "highlights.json")
    out("highlights.json", {k: v for k, v in jload(hl_src, {}).items() if k in recs})
    if os.path.exists(hl_src):
        shutil.copystat(hl_src, hl_dst)
    places_cfg = jload(os.path.join(DATA, "places.json"), {})
    if os.path.exists(os.path.join(DATA, "places.json")):
        shutil.copy2(os.path.join(DATA, "places.json"), os.path.join(dst, "data", "places.json"))
    names = {v[0] for v in LINES.values()}
    lines_filtered = {k: v for k, v in jload(os.path.join(DATA, "lines.json"), {}).items() if k in names}
    out("lines.json", _rewrite_in_data(lines_filtered, premap))

    # --- documents, signatures, houses, villages, memories ---
    all_docs = jload(os.path.join(DATA, "documents.json"), [])
    all_doc_imgs = {d["img"] for d in all_docs if isinstance(d, dict) and "img" in d}
    docs = []
    for d in all_docs:
        if not isinstance(d, dict):
            continue
        ppl = [o for o in d.get("people", []) if isinstance(o, int)]
        if any(o in P0 for o in ppl) and not any(o in excluded for o in ppl):
            docs.append(dict(d, people=[n(o) for o in ppl if o in P0]))
    out("documents.json", docs)
    doc_imgs = {d["img"] for d in docs if "img" in d}

    sigs_src = os.path.join(DATA, "signatures.json")
    sigs_out = []
    if os.path.exists(sigs_src):
        sigs_out = filter_signatures(jload(sigs_src, []), P0, root)
        out("signatures.json", sigs_out)
    else:
        sigs_dst = os.path.join(dst, "data", "signatures.json")
        if os.path.exists(sigs_dst):
            os.remove(sigs_dst)

    houses_src = os.path.join(DATA, "houses.json")
    houses_out = []
    if os.path.exists(houses_src):
        houses_out = filter_houses(jload(houses_src, []), name, P0, excluded, recs, doc_imgs, all_doc_imgs, n)
        out("houses.json", houses_out)
    else:
        houses_dst = os.path.join(dst, "data", "houses.json")
        if os.path.exists(houses_dst):
            os.remove(houses_dst)

    villages_src = os.path.join(DATA, "villages")
    villages_dst = os.path.join(dst, "data", "villages")
    shutil.rmtree(villages_dst, ignore_errors=True)
    matched_villages = filter_villages(villages_src, places_cfg, P, houses_out)
    if matched_villages:
        os.makedirs(villages_dst, exist_ok=True)
        for fn in matched_villages:
            shutil.copy2(os.path.join(villages_src, fn), os.path.join(villages_dst, fn))

    mem = jload(os.path.join(DATA, "memories.json"), {})
    out("memories.json", {str(n(int(k))): v for k, v in mem.items() if str(k).isdigit() and int(k) in P0})

    # --- markdown texts & family questions ---
    def filter_md(text):
        """Keep the header and chapters (`## …`) that link only to people of this branch (and at least one)."""
        parts = re.split(r"(?m)^(?=## )", text)
        head, chapters = parts[0], parts[1:]
        keep = [c for c in chapters if not set(person_links(c)) & forbidden and set(person_links(c)) & allowed]
        if set(person_links(head)) & forbidden:
            head = re.sub(r"(?m)^(?!#|---|title:|lead:).*$", "", head)
        return head + "".join(keep), len(keep), len(chapters)

    cur_src = os.path.join(DATA, "curiosities.md")
    if os.path.exists(cur_src):
        with open(cur_src, encoding="utf-8-sig") as f:
            cur, kept, total = filter_md(f.read())
    else:
        cur, kept, total = "", 0, 0
    cur = rewrite_person_links(cur, premap)
    data_io.atomic_write_text(os.path.join(dst, "data", "curiosities.md"), cur, lock=False)
    print(f"curiosities: {kept} of {total} chapters")

    customs_src = os.path.join(DATA, "customs.md")
    customs_dst = os.path.join(dst, "data", "customs.md")
    customs_txt = ""
    if os.path.exists(customs_src):
        with open(customs_src, encoding="utf-8-sig") as f:
            ct = f.read()
        ct = re.sub(r"\[([^\]]+)\]\(/person/([^/)]+)/?\)", lambda m: m.group(1) if m.group(2) in forbidden else m.group(0), ct)
        customs_txt = rewrite_person_links(ct, premap)
        data_io.atomic_write_text(customs_dst, customs_txt, lock=False)
    elif os.path.exists(customs_dst):
        os.remove(customs_dst)

    story_dst = os.path.join(dst, "data", "story.md")
    story_txt = ""
    if conf.get("story"):
        src = os.path.join(DATA, conf["story"])
        if not os.path.exists(src):
            sys.exit(f"ERROR: variant {name}: story file data/{conf['story']} does not exist.")
        with open(src, encoding="utf-8-sig") as f:
            t = f.read()
        t = re.sub(r"\[([^\]]+)\]\(/person/([^/)]+)/?\)", lambda m: m.group(1) if m.group(2) in forbidden else m.group(0), t)
        story_txt = rewrite_person_links(t, premap)
        data_io.atomic_write_text(story_dst, story_txt, lock=False)
    elif os.path.exists(story_dst):
        os.remove(story_dst)

    data_io.atomic_write_text(
        os.path.join(dst, "data", "research_log.md"),
        "# Research log\n\nThe research log is only on the main website.\n",
        lock=False,
    )
    data_io.atomic_write_text(
        os.path.join(dst, "data", "archive_requests.md"),
        "# Sources outside the online registers\n\nThe overview of archive requests is only on the main website.\n",
        lock=False,
    )

    fq_src = os.path.join(DATA, "family_questions.json")
    fq_dst = os.path.join(dst, "data", "family_questions.json")
    if os.path.exists(fq_src):
        fq_out = _rewrite_in_data(filter_family_questions(jload(fq_src, {}), name), premap)
        out("family_questions.json", fq_out)
    elif os.path.exists(fq_dst):
        os.remove(fq_dst)

    # --- website settings ---
    cfg = dict(main_cfg)
    cfg["title"] = title
    if isinstance(cfg.get("portraits"), dict):
        cfg["portraits"] = {s: f for s, f in cfg["portraits"].items() if s in allowed}
    cfg["gate"] = gate_var
    cf = {k: v for k, v in (cfg.get("cloudflare") or {}).items() if k not in ("web", "worker", "domain")}
    cfg["cloudflare"] = dict(cf, worker=worker, domain=(conf.get("domain") or "").strip())
    if conf.get("story") and conf.get("story_config"):
        cfg["story"] = conf["story_config"]
    elif not conf.get("story"):
        cfg.pop("story", None)

    def card_has_chapter(c):
        first = norm(re.split(r"[ ,]", card_title(c))[0]) if card_title(c) else ""
        return bool(first and first in norm(cur))

    wanted_cards = conf.get("home_curiosities")
    cfg["home_curiosities"] = [
        c for c in cfg.get("home_curiosities", [])
        if (wanted_cards is None or card_title(c) in wanted_cards) and card_has_chapter(c)
    ]
    cfg = _rewrite_in_data(cfg, premap)
    out("website.json", cfg)

    # --- symlinks to tools/crops/sources (repair broken ones) and clean web/ copy ---
    for d in ("tools", "crops", "sources"):
        target = os.path.join(ROOT, d)
        os.makedirs(target, exist_ok=True)
        ensure_symlink(target, os.path.join(dst, d))
    dst_web = os.path.join(dst, "web")
    copy_web(os.path.join(ROOT, "web"), dst_web)

    # Link variant images into public/{img,full}
    docs_by_img = {d["img"]: d for d in all_docs if isinstance(d, dict) and "img" in d}
    village_imgs = []
    for fn in matched_villages:
        vb = jload(os.path.join(villages_dst, fn), {})
        for x in vb.get("photos") or []:
            key = x if isinstance(x, str) else (x.get("img") if isinstance(x, dict) else None)
            if key:
                village_imgs.append(key)
                pair = (x.get("pair") if isinstance(x, dict) else None) or docs_by_img.get(key, {}).get("pair")
                if pair:
                    village_imgs.append(pair)
    house_imgs = []
    for h in houses_out:
        for m in h.get("maps", []):
            if isinstance(m, dict) and m.get("img"):
                house_imgs.append(m["img"])
        for x in h.get("photos", []):
            key = x if isinstance(x, str) else (x.get("img") if isinstance(x, dict) else None)
            if key:
                house_imgs.append(key)
                pair = (x.get("pair") if isinstance(x, dict) else None) or docs_by_img.get(key, {}).get("pair")
                if pair:
                    house_imgs.append(pair)
    md_texts_var = {"curiosities.md": cur}
    if customs_txt:
        md_texts_var["customs.md"] = customs_txt
    if story_txt:
        md_texts_var["story.md"] = story_txt
    md_imgs = ew.text_images(md_texts_var)
    wanted_imgs = (
        list(recs)
        + [d["img"] for d in docs if "img" in d]
        + [s["img"] for s in sigs_out if s.get("img")]
        + md_imgs
        + house_imgs
        + village_imgs
        + list((cfg.get("portraits") or {}).values())
        + ([cfg["home"]["photo"]] if (cfg.get("home") or {}).get("photo") else [])
    )
    _prepare_public_images(ROOT, dst_web, wanted_imgs, hl_path=hl_src)

    # --- news: filter by global Kekulé, from_version, and foreign surnames/hide_words ---
    given = {norm(p["n"].split()[0]) for p in ns["P"].values() if p.get("n")}

    def stem(t):
        t = norm(t)
        return t[:max(4, len(t) - 1)] if len(t) >= 4 and t not in given else None

    foreign = set()
    for k in excluded:
        for t in [t for t in re.sub(r"\(.*?\)", "", ns["P"][k].get("n", "")).split() if t[:1].isupper()][-1:]:
            if st := stem(t):
                foreign.add(st)
    foreign |= {
        st for k, v in ns.get("LINES", {}).items()
        if isinstance(k, int) and v and not in_branch(k, root) and not in_branch(root, k) and (st := stem(v[0]))
    }
    own_stems = {
        st for s in [p.get("n", "") for p in P.values()] + [s.get("n", "") for s in SIDE]
        for t in re.sub(r"\(.*?\)", "", s).split()
        if t[:1].isupper() and (st := stem(t))
    }
    foreign = {c for c in foreign if not any(v.startswith(c) or c.startswith(v) for v in own_stems)}
    # Include hide_words from this variant and other sibling variants in variants.json
    all_variants = []
    if os.path.exists(os.path.join(DATA, "variants.json")):
        try:
            all_variants = variants()
        except SystemExit:
            all_variants = []
    for other in all_variants:
        if other["name"] != name and not in_branch(other["root"], root) and not in_branch(root, other["root"]):
            foreign |= {norm(w)[:5] for w in other.get("hide_words", []) if norm(w)}
    foreign |= {norm(w)[:5] for w in conf.get("hide_words", []) if norm(w)}
    foreign.discard("")
    foreign.discard(None)

    news_p = os.path.join(dst_web, "src", "news.json")
    news = jload(news_p, [])
    kept_news = filter_news(news, name, P0, recs, root, foreign, from_version=conf.get("from_version", 1))
    if os.path.exists(news_p):
        jdump(news_p, kept_news)
    non_empty = sum(1 for item in kept_news if not item.get("empty"))
    print(f"{title}: {len(P)} people, {len(rec_list)} records, {len(docs)} documents, {len(houses_out)} houses, "
          f"news {non_empty}/{len(kept_news)}")
    return dst, P


def copy_web(src, dst):
    """Copy web/ into the variant without dependencies, build output, generated files, and images;
    keep `.wrangler/` and repair the `node_modules` symlink."""
    os.makedirs(dst, exist_ok=True)
    for e in os.listdir(dst):
        if e in (".wrangler", "node_modules"):
            continue
        p = os.path.join(dst, e)
        shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)

    def ignore(d, names):
        rel = os.path.relpath(d, src).replace(os.sep, "/")
        rel = "" if rel == "." else rel + "/"
        return {x for x in names if x in WEB_SKIP or rel + x in WEB_SKIP_PATHS}

    for e in os.listdir(src):
        if e in WEB_SKIP or e in WEB_SKIP_PATHS:
            continue
        s, t = os.path.join(src, e), os.path.join(dst, e)
        shutil.copytree(s, t, ignore=ignore, symlinks=True) if os.path.isdir(s) else shutil.copy2(s, t)
    nm_src = os.path.join(src, "node_modules")
    nm_dst = os.path.join(dst, "node_modules")
    if os.path.isdir(nm_src):
        if os.path.islink(nm_dst) and os.readlink(nm_dst) != nm_src:
            os.remove(nm_dst)
        if not os.path.lexists(nm_dst):
            try:
                os.symlink(nm_src, nm_dst, target_is_directory=True)
            except OSError:
                pass


def npm(web_dir, *args):
    exe = shutil.which("npm") or shutil.which("npm.cmd")
    if not exe:
        sys.exit("ERROR: npm not found – install Node.js (see web/.nvmrc) and run again.")
    subprocess.run([exe, *args], cwd=web_dir, check=True)


def deploy(web_dir, domain):
    """Run `npm run deploy-cloudflare` and, with a custom domain, attach it."""
    npm(web_dir, "run", "deploy-cloudflare")
    if domain:
        exe = shutil.which("npx") or shutil.which("npx.cmd")
        subprocess.run([exe, "-y", "wrangler@4", "deploy", "--domain", domain], cwd=web_dir, check=True)


def verify_and_deploy_variant(conf, dst, P, deploy_site=True, build_first=True):
    w = os.path.join(dst, "web")
    if build_first:
        npm(w, "run", "data", "--", "--deploy")
        npm(w, "run", "build")
    site = jload(os.path.join(w, "src", "data", "site.json"), {})
    person_dir = os.path.join(w, "dist", "person")
    if os.path.isdir(person_dir):
        page_count, bad_redirs = person_pages(person_dir)
    else:
        page_count, bad_redirs = len(site.get("people") or {}), []
    err = check_leak(P, site.get("people") or {}, page_count) or (
        f"ERROR: redirects pointing outside this variant's people: {bad_redirs[:5]} – not deploying."
        if bad_redirs else None
    )
    if err:
        sys.exit(err)
    if deploy_site:
        deploy(w, (conf.get("domain") or "").strip())
        main_cfg = jload(os.path.join(DATA, "website.json"), {})
        merge_variant_slugs(
            os.path.join(DATA, "slugs.json"),
            os.path.join(dst, "data", "slugs.json"),
            variant_worker(conf, main_cfg),
            conf["root"],
        )


def address(web_dir, domain):
    if domain:
        return "https://" + re.sub(r"^https?://", "", domain).strip("/") + "/"
    for f in ("url.txt", "address.txt"):
        p = os.path.join(web_dir, ".wrangler", f)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                return fh.read().strip().rstrip("/") + "/"
    return ""


def main(argv=None):
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    a = sys.argv[1:] if argv is None else argv
    if not a or a[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if a[0] == "--list":
        for c in variants():
            print(c["name"])
        return
    if a[0] == "--urls":
        cfg = jload(os.path.join(DATA, "website.json"), {})
        print(f"main\t{address(os.path.join(ROOT, 'web'), (cfg.get('cloudflare') or {}).get('domain', ''))}")
        for c in variants():
            print(f"{c['name']}\t{address(os.path.join(ROOT, 'variants', c['name'], 'web'), c.get('domain', ''))}")
        return
    if a[0] == "--deploy-main":
        cfg = jload(os.path.join(DATA, "website.json"), {})
        deploy(os.path.join(ROOT, "web"), ((cfg.get("cloudflare") or {}).get("domain") or "").strip())
        return
    confs = variants() if a[0] == "--all" else [find(a[0])]
    if not confs:
        print("No variants in data/variants.json – only the main website.")
    for conf in confs:
        if "--deploy-only" in a:
            ns = data_io.load_people(data_dir=DATA)
            root = conf["root"]
            P0 = {k: p for k, p in ns["P"].items() if isinstance(k, int) and in_branch(k, root)}
            P = {new_number(k, root): p for k, p in P0.items()}
            dst = os.path.join(ROOT, "variants", conf["name"])
            verify_and_deploy_variant(conf, dst, P, deploy_site=True, build_first=False)
            continue
        dst, P = build(conf)
        if "--deploy" in a:
            verify_and_deploy_variant(conf, dst, P, deploy_site=True, build_first=True)
        elif "--build" in a:
            verify_and_deploy_variant(conf, dst, P, deploy_site=False, build_first=True)


if __name__ == "__main__":
    main()

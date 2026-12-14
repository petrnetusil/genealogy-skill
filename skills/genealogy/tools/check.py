#!/usr/bin/env python3
"""Consistency check of the family-tree data. Run it after every larger change and before building the website.

Usage: check.py
Prints ERRORS (break the website or are factually wrong), WARNINGS (something is missing or needs review),
and INFO lines. Exit code 1 if there are errors.
"""
import ast
import datetime
import importlib
import json
import os
import re
import sys
import unicodedata

if sys.argv[1:2] in (["-h"], ["--help"]):   # help instead of a crash
    print(__doc__.strip())
    sys.exit(0)
for _s in (sys.stdout, sys.stderr):   # UTF-8 output even on Windows without -X utf8 (cp1250 cannot print "→")
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
DATA = os.path.join(ROOT, "data")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

try:
    import kekule as ke   # noqa: E402 – line and branch math (line generation derived dynamically from LINES)
    from validate import load_json, load_py, url_error   # noqa: E402 – friendly syntax/URL errors, AST loader
except ImportError:
    # Fallback when check.py is copied standalone into an isolated test directory (e.g. tests/check/test_numbers.py).
    class _KeFallback:
        @staticmethod
        def gen(k):
            return k.bit_length() - 1

        @staticmethod
        def line_gen(lines):
            g = {k.bit_length() - 1 for k in lines}
            return g.pop() if len(g) == 1 else 3

        @staticmethod
        def line_of(k, rg):
            g = k.bit_length() - 1
            return k >> (g - rg) if g >= rg else None

    ke = _KeFallback()
    _SAFE_URL_RE = re.compile(r"(?i)https?://|/(?!/)|#")

    def url_error(url):
        url = str(url or "").strip()
        if url and not _SAFE_URL_RE.match(url):
            return f"link {url[:60]!r} must start with http(s)://, / (site path), or #"
        return None

    def load_json(path, default):
        if not os.path.exists(path):
            return default, None
        try:
            with open(path, encoding="utf-8-sig") as f:
                return json.load(f), None
        except Exception as e:  # noqa: BLE001
            return None, f"ERROR: {path} cannot be read: {e}"

    def _eval_node(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.List):
            return [_eval_node(e) for e in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(_eval_node(e) for e in node.elts)
        if isinstance(node, ast.Set):
            return {_eval_node(e) for e in node.elts}
        if isinstance(node, ast.Dict):
            return {_eval_node(k): _eval_node(v) for k, v in zip(node.keys, node.values) if k is not None}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_eval_node(node.operand)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
            out = {}
            if node.args:
                out.update(_eval_node(node.args[0]))
            for kw in node.keywords:
                if kw.arg is None:
                    out.update(_eval_node(kw.value))
                else:
                    out[kw.arg] = _eval_node(kw.value)
            return out
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    def load_py(path):
        try:
            text = open(path, encoding="utf-8-sig").read()
            tree = ast.parse(text, filename="people.py")
            ns = {"P": {}, "SIDE": [], "LINES": {}, "ISSUES": [], "HYPOTHESES": [], "SAME": {}}
            for stmt in tree.body:
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    ns[stmt.targets[0].id] = _eval_node(stmt.value)
            return ns, None
        except Exception as e:  # noqa: BLE001
            return None, f"ERROR: data/people.py cannot be read: {e}"


# Names of placeholder people (unnamed parent, e.g. father of an illegitimate child) – matches export_web.py
PLACEHOLDER_NAMES = (
    "father unknown", "mother unknown", "father not named", "mother not named",
    "unknown father", "unknown mother",
)
KINDS = ("B", "M", "D", "C", "I", "U", "O")
OFFLINE_PORTALS = ("registry office", "official extract", "archive – ordered scan")
SUMMARY_MISSING_MAX = 0.30   # rule K50: max share of summary word stems allowed to be absent from memories.json


def jload(name, default):
    data, err_msg = load_json(os.path.join(DATA, name), default)
    if err_msg:
        sys.exit(err_msg)
    return data


MONTH = (
    r"(?i:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?![^\W\d_])"
)
# Date tokens allowed at the start of */† facts (K44)
DATE_TOKEN = re.compile(
    r"^(?:about|approx\.?|c\.|ca\.?|circa|≈\S*|~\S*|before|after|between|by|from|and|to|or|late|early|"
    r"[\d./–—?()-]+,?|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?[,]?)$",
    re.I,
)
PLACE_WORDS = {
    "suburb", "suburbs", "mill", "valley", "hills", "heights", "village", "town", "hamlet",
    "farm", "estate", "manor", "court", "green", "park", "field", "heath", "wood", "marsh",
    "bridge", "ford", "cross", "church", "abbey", "parish", "quarter", "district",
    "předměstí", "pohoří", "ves", "městys", "mlýn", "boudy", "údolí", "hory", "dvůr", "samoty",
}
PREPOSITIONS = {
    "on", "upon", "by", "in", "at", "of", "under", "near", "over", "the", "and",
    "nad", "pod", "u", "v", "ve", "na", "při", "za", "pri",
    "an", "der", "bei", "im", "am", "ob", "zu", "zum", "zur", "de", "du", "la", "le", "les", "sur", "sous",
}
# A place in a fact: capitalised word(s) after "in/at/from/near/of" or after the date of a */†/× fact
PLACE_RE = re.compile(
    r"(?:\b(?:in|at|from|near|of)\s+|[*†×]\s*(?:(?:c\.|before|after|about)\s*)?"
    rf"(?:\d{{1,2}}\.?\s+)?(?:{MONTH}\s*|\d{{1,2}}\.\s*)?\d{{4}}\s+)"
    r"([^\W\d_][^\W\d_'’-]*(?:\s+[^\W\d_][^\W\d_'’-]*)?)"
)


def place_words(facts):
    """Words from facts that look like a place: shows whether a place is missing in places.json or spelled differently."""
    out = []
    for m in PLACE_RE.finditer(" ".join(facts)):
        words = m.group(1).split()
        if not words[0][0].isupper():
            continue
        out.append(" ".join(words[:1] + [w for w in words[1:2] if w[0].isupper()]))
    return list(dict.fromkeys(out))[:4]


def is_placeholder(p):
    n = p.get("n", "")
    return n.lower().startswith(PLACEHOLDER_NAMES) or n in ("", "?")


def _combined_regex(patterns):
    """Merge independent regexes into one, factoring out shared negative lookbehinds; isolate complex ones."""
    parts, separate, by_prefix = [], [], {}
    for p in patterns:
        if not p:
            continue
        if re.search(r"\(\?[aiLmsux-]|(?<!\\)\\[1-9]", p):
            separate.append(re.compile(p))
            continue
        m = re.match(r"^((?:\(\?<![^)]+\))+)(.+)$", p)
        if m:
            by_prefix.setdefault(m.group(1), []).append(f"(?:{m.group(2)})")
        else:
            parts.append(f"(?:{p})")
    for prefix, branches in by_prefix.items():
        if len(branches) > 1:
            parts.append(f"(?:{prefix}(?:{'|'.join(branches)}))")
        else:
            parts.append(f"(?:{prefix}{branches[0]})")
    if not parts:
        return None, separate
    try:
        return re.compile("|".join(parts)), separate
    except re.error:
        return None, [re.compile(p) for p in patterns if p]


def duplicate_dict_keys(path, names=("P", "SAME", "LINES")):
    """Keys appearing more than once in P / SAME / LINES dicts in data/people.py (Python silently drops the first)."""
    tree = ast.parse(open(path, encoding="utf-8-sig").read())
    out = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in names:
                    seen = set()
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant):
                            if k.value in seen:
                                out.append((target.id, k.value))
                            seen.add(k.value)
    return out


def main():
    err, warn, info = [], [], []
    people_path = os.path.join(DATA, "people.py")
    try:
        ns, err_msg = load_py(people_path)
    except OSError as e:
        ns, err_msg = None, f"ERROR: data/people.py cannot be read: {e}"
    if err_msg:
        sys.exit(err_msg)   # K41
    for dict_name, dup_key in duplicate_dict_keys(people_path):
        err.append(f"data/people.py: key {dup_key!r} appears twice in {dict_name} – Python silently drops the first; renumber or merge")   # K48

    P = ns.get("P", {})
    SIDE = ns.get("SIDE", [])
    LINES = ns.get("LINES", {})
    SAME = ns.get("SAME", {})
    ISSUES = ns.get("ISSUES", [])
    HYPOTHESES = ns.get("HYPOTHESES", [])

    recs = jload("records.json", [])
    volumes = jload("volumes.json", {})
    transcripts = jload("transcripts.json", {})
    hl = jload("highlights.json", {})

    keys_list = [z.get("key") for z in recs]
    dup = {k for k in keys_list if keys_list.count(k) > 1}
    if dup:
        err.append(f"records with the same key: {sorted(dup)}")   # K01
    keys = set(keys_list)

    if (P or recs or LINES or SIDE) and 1 not in P:
        err.append("person 1 is missing (the root person of the tree)")   # K02
    for k, p in P.items():
        if not isinstance(k, int) or k < 1:
            err.append(f"person {k!r}: the number must be a positive integer")   # K03
            continue
        if k > 1 and k // 2 not in P and k not in SAME:
            warn.append(f"person {k} ({p.get('n')}): their child {k // 2} is missing in the tree – is the number right?")   # K04
        st = p.get("st", "unk")
        if st not in ("doc", "prob", "fam", "mh", "unk"):
            err.append(f"person {k}: unknown status '{st}'")   # K05
        for r in p.get("r", []):
            if r not in keys:
                err.append(f"person {k} ({p.get('n')}) cites a non-existent record '{r}'")   # K06
        if st == "doc" and not p.get("r"):
            warn.append(f"person {k} ({p.get('n')}) is 'doc' (documented) but cites no record")   # K07

    for s in SIDE:
        if s.get("k") not in P:
            err.append(f"side relative '{s.get('n')}' belongs to non-existent person {s.get('k')}")   # K08
        for r in s.get("r", []):
            if r not in keys:
                err.append(f"side relative '{s.get('n')}' cites a non-existent record '{r}'")   # K09
        if not (s.get("t") or "").strip():
            warn.append(f"side relative '{s.get('n')}' has no text (t) – the website will show only the name")   # K10

    for a, c in SAME.items():
        if c not in P:
            err.append(f"SAME: {a} -> {c}, but person {c} does not exist")   # K11
        elif is_placeholder(P[c]):
            err.append(f"SAME: {a} -> {c}, but person {c} is a placeholder (no name) – an alias must point to a real person")   # K12

    gens = {ke.gen(k) for k in LINES if isinstance(k, int) and k > 0}
    for k in sorted(LINES):
        if not isinstance(k, int) or k < 1 or len(gens) > 1 or ke.gen(k) < 3:
            err.append(f"LINES: line {k} – all lines must sit on one generation >= 3 (8–15 for great-grandparents, 16–31 for 16 lines), found generations {sorted(gens)}")   # K13
    rg = ke.line_gen(LINES) if len(gens) == 1 else 3
    names = {}
    for k, v in sorted(LINES.items()):
        names.setdefault(str(v[0]).strip().lower(), []).append(k)
    for n, ks in names.items():
        if len(ks) > 1:
            err.append(f"LINES: lines {', '.join(map(str, ks))} have the same name \"{LINES[ks[0]][0]}\" – tell them apart (e.g. \"Nováks of Holice\" and \"Nováks of Chrudim\"), otherwise the website cannot distinguish them")   # K14

    for d in jload("documents.json", []):
        if isinstance(d, dict) and not (d.get("caption") or "").strip():
            warn.append(f"document {d.get('img')} has no caption – the website will show it without one")   # K15
        if isinstance(d, dict) and d.get("img") and not os.path.exists(os.path.join(ROOT, "crops", d["img"] + ".jpg")):
            warn.append(f"document {d.get('img')}: crops/{d['img']}.jpg is missing – it will not show on the website (shrink the original from documents/ into crops/, reference/data.md)")   # K16

    for i, x in enumerate(ISSUES):
        if not (
            isinstance(x, str)
            or (
                isinstance(x, (tuple, list))
                and len(x) in (2, 3)
                and all(isinstance(y, str) for y in x[:2])
                and (len(x) == 2 or (isinstance(x[2], (list, tuple)) and all(isinstance(k, int) for k in x[2])))
            )
        ):
            err.append(f"ISSUES[{i}]: must be a text, a pair (\"Question\", \"Open: …\"), or a 3-tuple (\"Question\", \"Open: …\", [person_ids]), not {type(x).__name__} {str(x)[:60]} – the website export would crash on it")   # K17
            continue
        if isinstance(x, (tuple, list)) and not x[1].startswith("Resolved"):
            people_ids = list(x[2]) if len(x) == 3 else []
            if not people_ids:
                warn.append(f"ISSUES[{i}] \"{x[0][:50]}\": open question has no person numbers – add a 3rd element [k, …] so the line filter on Open questions can assign it")   # K45
            for k in people_ids:
                if k not in P:
                    err.append(f"ISSUES[{i}] \"{x[0][:50]}\": person {k} is not in data/people.py")   # K46

    for i, h in enumerate(HYPOTHESES):
        if not isinstance(h, dict):
            err.append(f"HYPOTHESES[{i}]: must be a dict (dict(line=…, title=…, text=…)), not {type(h).__name__}")

    for k, t in transcripts.items():
        if not isinstance(t, dict):
            err.append(f"transcripts.json \"{k}\": must be {{\"orig\": …, \"translation\": …}}")   # K18
            continue
        unknown = sorted(set(t) - {"orig", "translation"})
        if unknown:
            warn.append(f"transcripts.json \"{k}\": unknown key {', '.join(unknown)} – the website reads only \"orig\" (transcription) and \"translation\", the text will not be shown")   # K19
        elif not (t.get("translation") or "").strip():
            warn.append(f"transcripts.json \"{k}\": translation is missing (\"translation\")")   # K20

    cited = (
        {r for p in P.values() for r in p.get("r", [])}
        | {r for s in SIDE for r in s.get("r", [])}
        | {r for h in HYPOTHESES if isinstance(h, dict) for r in h.get("records", [])}
    )
    for z in recs:
        k = z.get("key", "?")
        for f in ("key", "kind", "date", "title", "summary"):
            if not z.get(f):
                err.append(f"record {k}: field '{f}' is missing")   # K21
        if z.get("kind") and z["kind"] not in KINDS:
            err.append(
                f"record {k}: unknown kind '{z['kind']}' (B baptism/birth, M marriage, D death/burial, "
                "C census, I index, U urbarium/land register, O other)"
            )
        if z.get("volume") and z["volume"] not in volumes:
            err.append(f"record {k}: volume '{z['volume']}' is not in data/volumes.json")   # K22
        if z.get("sample"):   # invented record of the sample family – has no image or transcription
            continue
        vol = volumes.get(z.get("volume", ""), {}) if isinstance(volumes.get(z.get("volume", "")), dict) else {}
        offline = vol.get("portal") in OFFLINE_PORTALS
        if not z.get("link") and not vol.get("url") and not offline:
            warn.append(f"record {k}: link to the image is missing (field 'link')")   # K23
        if z.get("volume") and not z.get("image") and not offline:
            warn.append(f"record {k}: has volume '{z['volume']}', but image number is missing (field 'image')")   # K51
        if not os.path.exists(os.path.join(ROOT, "crops", k + ".jpg")):
            warn.append(f"record {k}: crop crops/{k}.jpg is missing")   # K24
        elif k not in hl:
            warn.append(f"record {k}: highlight box is missing (tools/frame.py)")   # K25
        if k not in transcripts:
            warn.append(f"record {k}: transcription and translation are missing in data/transcripts.json")   # K26
        if k not in cited and not z.get("excluded"):
            warn.append(f"record {k}: no person cites it (add it to 'r' of a person or side relative, or set 'excluded')")   # K27

    for where_url, url in (
        [(f"record {z.get('key', '?')}", z.get("link")) for z in recs]
        + [(f"volume {vk}", vv.get("url")) for vk, vv in volumes.items() if isinstance(vv, dict)]
    ):
        if bad_url := url_error(url):
            err.append(f"{where_url}: {bad_url}")   # K56

    known = [k for k in range(1 << rg, 2 << rg) if P.get(k, {}).get("st") in ("doc", "prob")]
    missing = [f"{k} ({P[k].get('n', '?')})" for k in known if k not in LINES]
    if missing:   # without LINES the website shows neither lines nor colours in the fan chart
        warn.append(f"LINES: line missing for {', '.join(missing)} – once you know the ancestors on the line generation ({1 << rg}–{(2 << rg) - 1}), fill in LINES in data/people.py (reference/data.md)")   # K28

    places = jload("places.json", {})
    map_patterns = []
    for n, e in places.items():
        if isinstance(e, dict) and "lat" in e:
            p_re = e.get("re") or re.escape(n)
            try:
                re.compile(p_re)
                map_patterns.append(p_re)
            except re.error:   # bad regex is reported by K36 below
                pass
    map_rx, map_extra = _combined_regex(map_patterns)
    no_place = []
    for k, p in sorted(P.items()):
        if isinstance(k, int) and p.get("st") == "doc" and p.get("f"):
            f_txt = " ".join(x for x in p["f"] if isinstance(x, str))
            if not ((map_rx and map_rx.search(f_txt)) or any(rx.search(f_txt) for rx in map_extra)):
                no_place.append(k)
    if no_place:   # the website map shows only places from data/places.json
        example = ", ".join(
            f"{k} {P[k].get('n', '?')}" + (f" [{', '.join(s)}]" if (s := place_words(P[k]["f"])) else "")
            for k in no_place[:3]
        )
        warn.append(f"map: {len(no_place)} documented ancestors have no place from data/places.json in their facts (e.g. {example}) – add their places: tools/places.py add \"Place\", then tools/places.py")   # K29

    def stems(s):   # first 4 letters of words without diacritics; text in brackets is ignored
        s = "".join(c for c in unicodedata.normalize("NFD", re.sub(r"\(.*?\)", "", s).lower())
                    if not unicodedata.combining(c))
        return {w[:4] for w in re.findall(r"[a-z]{3,}", s)}

    all_places, all_place_patterns = [], []
    for n, e in places.items():
        if not isinstance(e, dict):
            continue
        p_re = e.get("re") or re.escape(n)
        try:
            all_places.append(re.compile(p_re))
            all_place_patterns.append(p_re)
        except re.error:
            pass
    all_places_rx, all_places_extra = _combined_regex(all_place_patterns)

    date_head = re.compile(
        r"×\s*(?:(?:c\.|ca\.?|circa|before|after|about|approx\.?|between|~|≈)\s*)*"
        rf"(?:\d{{1,2}}\.?\s+)?(?:{MONTH}\s*)?[\s\d.,?/–—-]*"
    )

    def without_place(f):   # "× 12 May 1950 Holice Karel Hrubý" -> remove place right after date so partner name stays
        i = date_head.match(f).end()
        for rx in all_places:
            m = rx.match(f, i)
            if m and m.end() > i:
                return f[:i] + " " + f[re.compile(r"\w*").match(f, m.end()).end():]
        return f

    # GEDCOM ID binding (`ged` from ged_import.py) for round-trip diffing (ged_export.py --diff)
    geds = {}
    for k, p in P.items():
        g = p.get("ged")
        if g is None:
            continue
        if not isinstance(g, str) or not re.fullmatch(r"@[^@\s]+@", g):
            err.append(f"person {k}: ged {g!r} is not a GEDCOM person ID (expected format @I123@)")   # K30
            continue
        geds.setdefault(g, []).append(k)
    for g, ks in geds.items():
        mains = {SAME.get(k, k) for k in ks}
        if len(mains) > 1:
            warn.append(f"people {', '.join(map(str, sorted(ks)))} share the same ged {g} – same ancestor (add to SAME) or wrong ID")   # K31
    if geds:
        no_ged = sorted(k for k, p in P.items() if isinstance(k, int) and k not in SAME and not is_placeholder(p) and not p.get("ged"))
        if no_ged:
            info.append(f"{len(no_ged)} people without a GEDCOM link (ged) – newly found, will be added as new people on merge: {', '.join(map(str, no_ged[:20]))}{' …' if len(no_ged) > 20 else ''}")   # K32

    for k, p in P.items():   # a marriage "× Name" should name the partner at the neighbouring number (k ^ 1, mind SAME)
        marriages = [stems(without_place(f)) for f in p.get("f", []) if isinstance(f, str) and f.startswith("×")]
        marriages = [s for s in marriages if s]
        if not isinstance(k, int) or not marriages:
            continue
        candidates = {k ^ 1} | {a ^ 1 for a, c in SAME.items() if c == k and isinstance(a, int)}
        partners = {sp for sp in {SAME.get(sp, sp) for sp in candidates} if sp in P and not is_placeholder(P[sp])}
        if partners and not any(stems(P[sp].get("n", "")) & s for sp in partners for s in marriages):
            sp = min(partners)
            warn.append(f"person {k} ({p.get('n')}): no marriage (×) names partner {sp} ({P[sp].get('n')}) – does the marriage belong to this person, is the number right?")   # K33

    # Fact format "symbol date place, complement" (K42–K44, K47): comma before partner on × and before cause/details on */†.
    no_comma_m, unknown_m_place = [], []
    given_names = {(p.get("n") or "").split()[0] for p in P.values() if (p.get("n") or "").split()} - {"father", "mother", "unknown"}
    for k, p in P.items():
        if not isinstance(k, int):
            continue
        candidates = {k ^ 1} | {a ^ 1 for a, c in SAME.items() if c == k and isinstance(a, int)}
        partners = {sp for sp in {SAME.get(sp, sp) for sp in candidates} if sp in P and not is_placeholder(P[sp])}
        p_stems = set().union(*(stems(P[sp].get("n", "")) for sp in partners)) if partners else set()
        for f in p.get("f", []):
            if not (isinstance(f, str) and f.startswith("×")):
                continue
            seg = re.sub(r"\(.*?\)", "", f[date_head.match(f).end():]).split(",")[0].split(";")[0]
            seg = re.sub(r"(?<!\w)(?:no\.|nr\.|čp\.|č\.\s?p\.|č\.)\s*\d+[\w/]*", " ", seg, flags=re.I)
            words = seg.split()
            idx_p = next((j for j, w in enumerate(words) if stems(w) & p_stems), None)
            if idx_p:
                no_comma_m.append(f"{k}: \"{f}\" -> \"… {' '.join(words[:idx_p])}, {' '.join(words[idx_p:])}\"")
            place_str = " ".join(words[:idx_p] if idx_p is not None else words)
            if place_str and place_str[:1].isupper() and place_str.split()[0] not in given_names and not (
                (all_places_rx and all_places_rx.search(place_str)) or any(rx.search(place_str) for rx in all_places_extra)
            ):
                unknown_m_place.append(f"{k}: \"{f}\" (place \"{place_str}\")")
    if no_comma_m:
        warn.append(f"{len(no_comma_m)} marriages without a comma between place and partner – format as \"× date place, partner\": " + "; ".join(no_comma_m[:5]) + (" …" if len(no_comma_m) > 5 else ""))   # K42
    if unknown_m_place:
        warn.append(f"{len(unknown_m_place)} marriages with a place not in places.json – if it is a place, add it (tools/places.py add); if it is a name/text, format as \"× date place, partner\": " + "; ".join(unknown_m_place[:8]) + (" …" if len(unknown_m_place) > 8 else ""))   # K43

    complements = []   # "† 1944 Holice tuberculosis" -> "† 1944 Holice, cause: tuberculosis"
    for k, p in P.items():
        for f in p.get("f", []):
            if not (isinstance(f, str) and f[:1] in "*†"):
                continue
            tokens = f[1:].split()
            i = 0
            while i < len(tokens) and DATE_TOKEN.match(tokens[i]):
                i += 1
            if i and tokens[i - 1].endswith(","):
                continue   # "* 1890, illegitimate" – no place
            seg = re.split(r",|;|\s[–—]\s(?=[a-záčďéěíňóřšťúůýž])", re.sub(r"\(.*?\)", " ", " ".join(tokens[i:])))[0]
            seg = re.sub(r"(?<!\w)(?:no\.|nr\.|čp\.|č\.\s?p\.|č\.)\s*\d+[\w/]*", " ", seg, flags=re.I)
            words = seg.split()
            if len(words) < 2:
                continue
            c = next((j for j, w in enumerate(words) if w[:1].isupper()), None)
            j = next(
                (j for j, w in enumerate(words)
                 if c is not None and j > c and w[:1].islower()
                 and (w.lower() not in PREPOSITIONS or j + 1 == len(words) or words[j + 1][:1].islower())),
                None,
            )
            text_seg = " ".join(words)
            start_j = len(" ".join(words[:j])) + 1 if j is not None else 0
            if j is None or words[j].lower() in PLACE_WORDS or any(
                m.start() < start_j < m.end() for rx in all_places for m in rx.finditer(text_seg)
            ):
                continue
            place_part, rest = " ".join(words[:j]), words[j:]
            if rest and not all(w.isdigit() for w in rest):
                complements.append(f"{k}: \"{f}\" -> \"… {place_part}, {' '.join(rest)}\"")
    if complements:
        warn.append(f"{len(complements)} facts (*, †) with a complement after the place without a comma – format as \"* date place, detail\" (for death cause: \"† date place, cause: …\"): " + "; ".join(complements[:5]) + (" …" if len(complements) > 5 else ""))   # K44

    multi_bd = []   # website shows only the first "*" and first "†" – extra ones would be hidden
    for k, p in P.items():
        if k in SAME:
            continue
        for sym in "*†":
            hits = [f for f in p.get("f", []) if isinstance(f, str) and f.startswith(sym)]
            if len(hits) > 1:
                multi_bd.append(f"{k} {sym} \"{hits[0][:40]}\" + {len(hits) - 1}")
    if multi_bd:
        warn.append(f"{len(multi_bd)}× multiple birth (*) or death (†) facts on one person – website shows only the first; merge into one fact: " + "; ".join(multi_bd[:6]) + (" …" if len(multi_bd) > 6 else ""))   # K47

    # Ancestor signatures (data/signatures.json): person, record, and crop must exist.
    for i, s in enumerate(jload("signatures.json", [])):
        if not isinstance(s, dict):
            continue
        miss = [
            label for label, ok in (
                ("person", s.get("person") in P),
                ("record", s.get("record") in keys),
                ("crop crops/" + str(s.get("img")) + ".jpg",
                 bool(s.get("img")) and os.path.exists(os.path.join(ROOT, "crops", str(s.get("img")) + ".jpg"))),
            ) if not ok
        ]
        if miss:
            err.append(f"signatures.json[{i}] \"{str(s.get('text', ''))[:40]}\": missing {', '.join(miss)}")   # K49

    # Summary vs memories coverage (K50): when memories exist for a person, the website hides `summary`.
    stem5 = lambda t: {w[:5] for w in re.findall(r"\w{5,}", (t or "").lower()) if not w.isdigit()}
    memories_all = jload("memories.json", {})
    uncovered = []
    if isinstance(memories_all, dict):
        for k, p in P.items():
            mems = memories_all.get(str(k)) or []
            if not p.get("summary") or not mems:
                continue
            s_stems = stem5(" ".join(
                v for v in re.split(r"(?<=[.;])\s+", p["summary"])
                if not re.search(r"AI model|verified by AI", v, re.I)
            ))
            mem_stems = stem5(" ".join(m.get("text", "") for m in mems if isinstance(m, dict)))
            miss_stems = sorted(s_stems - mem_stems)
            if s_stems and len(miss_stems) >= 5 and len(miss_stems) / len(s_stems) > SUMMARY_MISSING_MAX:
                uncovered.append(f"{k} ({', '.join(miss_stems[:8])})")
    if uncovered:
        warn.append(f"{len(uncovered)} people have details in summary missing from memories.json – website hides summary when memories exist; move them into memories.json: " + "; ".join(uncovered[:6]) + (" …" if len(uncovered) > 6 else ""))   # K50

    # Raw filenames in public person text (f / summary / SIDE) – `note` is folded under research details.
    file_rx = re.compile(r"(?<![/@\w.])[\w-]+\.(?:pdf|docx?|xlsx?|csv|json|jpe?g|png|tiff?|txt|md)\b", re.I)
    raw_files = []
    for k, p in P.items():
        pub_texts = [x for x in p.get("f", []) if isinstance(x, str)]
        if isinstance(p.get("summary"), str):
            pub_texts.append(p["summary"])
        for t in pub_texts:
            for m in file_rx.finditer(t):
                raw_files.append(f"person {k} ({m.group(0)})")
    for s in SIDE:
        for field in ("n", "t"):
            t = s.get(field)
            if isinstance(t, str):
                for m in file_rx.finditer(t):
                    raw_files.append(f"SIDE {s.get('k')} ({m.group(0)})")
    if raw_files:
        warn.append(f"{len(raw_files)}× raw filename in public person text (f/summary/SIDE) – replace with a human-readable source name: " + "; ".join(raw_files[:6]) + (" …" if len(raw_files) > 6 else ""))   # K52

    # Leaked work notes or project paths in public texts (vzoha/dejiny-domu-skill v0.18.0, MIT).
    work_rx = re.compile(
        r"(?<![\w/.])(?:work|sources|crops|tools|data)/|~/|/home/|\b[\w-]+\.(?:py|json)\b|\b(?:not for web|do not publish)\b",
        re.I,
    )
    work_leaks = []
    villages_dir = os.path.join(DATA, "villages")
    pub_files = (
        sorted(x for x in os.listdir(DATA) if re.match(r"story.*\.md$", x))
        + ["curiosities.md", "customs.md", "family_questions.json", "lines.json", "memories.json"]
        + ([os.path.join("villages", x) for x in sorted(os.listdir(villages_dir)) if x.endswith(".json")]
           if os.path.isdir(villages_dir) else [])
    )
    for rel in pub_files:
        fp = os.path.join(DATA, rel)
        if not os.path.exists(fp):
            continue
        txt = open(fp, encoding="utf-8-sig").read()
        txt = re.sub(r"https?://\S+", "", re.sub(r"<!--.*?-->", "", txt, flags=re.S))
        hits = sorted({m.group(0) for m in work_rx.finditer(txt)})
        if hits:
            work_leaks.append(f"{rel.replace(os.sep, '/')} ({', '.join(hits[:3])})")
    if work_leaks:
        warn.append(f"{len(work_leaks)}× work note or project path in public web text – rewrite for readers or move into <!-- … -->: " + "; ".join(work_leaks[:6]) + (" …" if len(work_leaks) > 6 else ""))   # K53

    cfg = jload("website.json", {})
    if not isinstance(cfg, dict):
        cfg = {}

    # Ancestral houses (data/houses.json): referenced map/photo crops must exist (K54);
    # 4 Czech historical map layers checked only when country == "Czechia" (K55).
    is_czech = cfg.get("country") == "Czechia"
    for h in jload("houses.json", []):
        if not isinstance(h, dict):
            continue
        slug = h.get("slug") or h.get("title") or "?"
        for item in list(h.get("maps", [])) + list(h.get("photos", [])):
            img = item.get("img") if isinstance(item, dict) else item
            if img and not os.path.exists(os.path.join(ROOT, "crops", f"{img}.jpg")):
                err.append(f"houses.json ({slug}): missing crop crops/{img}.jpg")   # K54
        if is_czech:
            layers = [m.get("layer", "") for m in h.get("maps", []) if isinstance(m, dict)]
            miss_layers = [
                label for label, ok in (
                    ("1st Military Survey", any(v.startswith(("1vm_", "first_military_")) for v in layers)),
                    ("Stable Cadastre", any(v.startswith(("otisk_", "skica_", "orig_", "cadastre_", "stable_", "indication_")) for v in layers)),
                    ("historical aerial", any(v.startswith(("letecka_", "aerial_", "cenia_")) for v in layers)),
                    ("current orthophoto", any(v in ("ortofoto_dnes", "orthophoto_today", "orthophoto_now") for v in layers)),
                ) if not ok
            ]
            if miss_layers:
                warn.append(f"houses.json ({slug}): missing base map layer ({', '.join(miss_layers)})")   # K55

    # House number in a record: after "no.", "nr.", "n°", "house", or archival "čp.", "č.", "Haus", "N." …,
    # in a "[House] …" field, or right after a place from places.json ("from Holice 23").
    month = (
        r"january|february|march|april|may|june|july|august|september|october|november|december|"
        r"jänner|januar|feber|februar|märz|mai|juni|juli|oktober|dezember|"
        r"januarii|februarii|martii|aprilis|maii|junii|julii|augusti|septembris|octobris|novembris|decembris|"
        r"ledna|února|března|dubna|května|června|července|srpna|září|října|listopadu|prosince|"
        r"janvier|février|mars|avril|juin|juillet|août|septembre|octobre|novembre|décembre|"
        r"[7-9x]bris|10bris|jan|feb|mar|mär|apr|jun|jul|aug|sept?|okt|oct|nov|dez|dec"
    )
    not_date = rf"(?!\d|\.\s*(?:\d|(?:{month})(?![^\W\d_])))"
    after_no = r"(\d+)" + not_date
    with_prefix = re.compile(
        r"(?<![^\W\d_])(?:no|nr|nro|n°|n|house|haus|huis|maison|čp|čís|č|dům|domu|domě)\.?\s*" + after_no,
        re.I,
    )
    house_field = re.compile(r"\[[^\]\n]*(?:house|haus|huis|maison|dům|domu)[^\]\n]*\]([^\n|\[]*)", re.I)
    after_place = re.compile(r"\w*,?\s+(\d{1,3})" + not_date, re.I)
    not_house = re.compile(
        r"(?<![^\W\d_])(?:record\w*|entr(?:y|ies)|page\w*|p|pp|sheet\w*|line|fol|folio|image\w*|"
        r"img|pag|zápis\w*|záznam\w*|stran\w*|str|list\w*|sním\w*|sn)\.?\s*$",
        re.I,
    )
    has_digit = re.compile(r"\d")
    field_no = re.compile(r"(?<!\d)" + after_no, re.I)
    after_place_cand = re.compile(r"\s+(\d{1,3})" + not_date, re.I)

    def house_numbers(t):
        if not has_digit.search(t):
            return set()
        nums = {m.group(1) for m in with_prefix.finditer(t) if not not_house.search(t[max(0, m.start() - 12):m.start()])}
        nums |= {c for v in house_field.findall(t) for c in field_no.findall(v)}
        if (all_places_rx is not None or all_places_extra) and after_place_cand.search(t):
            if all_places_rx is not None:
                for m in all_places_rx.finditer(t):
                    if m.end() > m.start():
                        c = after_place.match(t, m.end())
                        if c:
                            nums.add(c.group(1))
            for rx in all_places_extra:
                for m in rx.finditer(t):
                    if m.end() > m.start():
                        c = after_place.match(t, m.end())
                        if c:
                            nums.add(c.group(1))
        return nums

    rec_by_key = {z.get("key"): z for z in recs}
    rec_num_cache = {}

    def record_house_numbers(r):
        if r not in rec_num_cache:
            z = rec_by_key.get(r)
            z_nums = (house_numbers(str(z.get("summary", ""))) | house_numbers(str(z.get("title", "")))) if z else set()
            # Non-dict transcript is reported by K18 – must NOT crash here!
            tr = transcripts.get(r) if isinstance(transcripts.get(r), dict) else {}
            t_nums = house_numbers(str(tr.get("orig", ""))) | house_numbers(str(tr.get("translation", "")))
            rec_num_cache[r] = z_nums | t_nums
        return rec_num_cache[r]

    sample_recs = {z.get("key") for z in recs if z.get("sample")}
    person_recs = {}   # an ancestor twice in the tree (SAME): records of the main person and all aliases
    for k, p in P.items():
        person_recs.setdefault(SAME.get(k, k), set()).update(p.get("r", []))
    source_marked = re.compile(r"\([^)]*\b(?:tree|told|story|family|memor|certificate|letter|licence|license|biography)", re.I)
    house_no_re = re.compile(r"\bno\.\s*(\d+)")
    for k, p in P.items():
        cites = person_recs.get(SAME.get(k, k), set())
        if p.get("st") != "doc" or not cites - sample_recs:
            continue
        fs = [f for f in p.get("f", []) if isinstance(f, str) and not source_marked.search(f)]
        fact_nos = set(house_no_re.findall(" ".join(fs)))
        if not fact_nos:
            continue
        documented = set().union(*(record_house_numbers(r) for r in cites))
        for c in sorted(fact_nos - documented, key=int):
            warn.append(f"person {k} ({p.get('n')}): house no. {c} is in no cited record – verify it, or mark the source (tree, family story)")   # K34

    for name, e in places.items():
        if not isinstance(e, dict):
            continue
        if "lat" not in e:
            warn.append(f"place {name}: has no coordinates (run tools/places.py)")   # K35
        try:
            re.compile(e.get("re") or "")
        except re.error as ex:
            err.append(f"place {name}: bad expression '{e.get('re')}': {ex}")   # K36

    # Sample-website check: aligned with template/sample/website.json (fictional Novák sample family).
    sample_marks = ("(sample", "fictional family", "novák family tree", "the nováks", "forge in holice no. 112")
    cfg_lower = json.dumps(cfg, ensure_ascii=False).lower()
    if any(u in cfg_lower for u in sample_marks) and "Novák" not in P.get(1, {}).get("n", ""):
        warn.append("website.json: still contains sample texts (the Nováks) – set the title, story and contact")   # K37

    # Sensitive topics in public texts (recent ~100 years), with sensitive_approved & sensitive_everywhere.
    sensitive = re.compile(
        r"suicid|took (?:his|her|their) own life|hanged (?:him|her)self|shot (?:him|her)self|"
        r"drowned (?:him|her)self|alcohol|drunk|prison|jail|imprison|criminal|convict|divorc|"
        r"psychiatr|asylum|mental (?:illness|hospital)|insan|cancer|illegitim|adulter|debt|"
        r"bankrupt|foreclos|abortion|miscarriage",
        re.I,
    )
    limit = datetime.date.today().year - 100

    def recent(text):
        text = re.sub(
            r"\(\s*(?:\d{1,2}\.\s*\d{1,2}\.\s*\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4}|\d{4}-\d{2}-\d{2})\s*\)",
            "",
            text,
        )
        return any(int(y) >= limit for y in re.findall(r"\b(19\d\d|20\d\d)\b", text))

    def negated(text, m):
        return re.search(
            r"(?:^|\s)(?:no|without|not|never|wasn't|weren't|had no|has no)\s+(?:\w+\s+)?$",
            text[max(0, m.start() - 30):m.start()],
            re.I,
        )

    approved = [
        s for s in (cfg.get("sensitive_approved") if isinstance(cfg.get("sensitive_approved"), list) else [])
        if isinstance(s, str) and len(s.strip()) >= 3
    ]

    def is_approved(text, m):
        for s in approved:
            i = text.find(s)
            while i >= 0:
                if i <= m.start() and m.end() <= i + len(s):
                    return True
                i = text.find(s, i + 1)
        return False

    everywhere = (
        tuple(s.lower() for s in cfg.get("sensitive_everywhere", []) if isinstance(s, str) and s.strip())
        if isinstance(cfg.get("sensitive_everywhere"), list)
        else ()
    )
    recent_people = set()
    texts = [
        ("ISSUES", i if isinstance(i, str) else " ".join(map(str, i.values() if isinstance(i, dict) else i)))
        for i in ISSUES if isinstance(i, (str, tuple, list, dict))
    ]
    for k, p in P.items():
        if not isinstance(k, int):
            continue
        text = " ".join(x for x in p.get("f", []) if isinstance(x, str)) + " " + str(p.get("note", ""))
        years = [int(y) for y in re.findall(r"\b1[5-9]\d\d|20\d\d\b", str(p.get("y", "")) + " " + text)]
        close = ke.gen(k) < rg
        texts.append((f"person {k}", text + (f" {limit}" if (years and min(years) >= 1870) or close else "")))
        if (years and min(years) >= limit) or close:
            recent_people.add(f"person {k}")
    texts += [(f"side relative {s.get('n')}", str(s.get("n", "")) + " " + str(s.get("t", ""))) for s in SIDE]
    for f in sorted(x for x in os.listdir(DATA) if re.match(r"story.*\.md$", x)) + ["curiosities.md", "customs.md"]:
        fp = os.path.join(DATA, f)
        if os.path.exists(fp):
            content = open(fp, encoding="utf-8-sig").read()
            texts += [(f, par) for par in re.split(r"\n\s*\n|\n(?=#)", content)]
    for where, text in texts:
        if not recent(text):
            continue
        m = next(
            (m for m in sensitive.finditer(text)
             if not is_approved(text, m) and not negated(text, m)
             and not (everywhere and m.group(0).lower().startswith(everywhere) and where not in recent_people)),
            None,
        )
        if m:
            warn.append(f"SENSITIVE ({where}): \"…{text[max(0, m.start() - 40):m.end() + 40].strip()}…\" – goes on the website; ask the user whether it may be there (reference/privacy.md); if yes, add a snippet with that word to website.json \"sensitive_approved\"")   # K38

    if not os.path.exists(os.path.join(DATA, "story.md")):
        main_line = min(LINES) if LINES else (1 << rg)
        line_name = (
            LINES[main_line][0] if LINES else
            ((P.get(main_line) or P.get(1) or {}).get("n", "").split()[-1:] or ["paternal"])
        )
        line_name = line_name if isinstance(line_name, str) else line_name[0]
        n = max((k.bit_length() for k in P if isinstance(k, int) and ke.line_of(k, rg) == main_line), default=0)
        if n >= 6:
            warn.append(f"the {line_name} line already has {n} generations – time to write the story of the line (data/story.md, reference/stories.md); show a draft to the user in the chat first")   # K39

    # Isolated sub-checks (K40): each runs independently; any crash is an ERROR so failures are never hidden.
    def _subcheck(mod_name, func_name, returns_errors, optional_func=False):
        if not os.path.exists(os.path.join(TOOLS_DIR, f"{mod_name}.py")):
            return
        try:
            mod = importlib.import_module(mod_name)
            fn = getattr(mod, func_name, None)
            if fn is None:
                if optional_func:
                    return
                raise AttributeError(f"module '{mod_name}' has no function '{func_name}'")
            res = fn()
        except Exception as ex:  # noqa: BLE001
            err.append(f"check tools/{mod_name}.py did not run (crashed): {type(ex).__name__}: {ex}")   # K40
            return
        if returns_errors:
            err.extend(res[0])
            warn.extend(res[1])
        else:
            warn.extend(res)

    _subcheck("evidence_check", "warnings", False)
    _subcheck("family_checks", "warnings", False)
    _subcheck("fact_checks", "check", True)
    _subcheck("text_checks", "check", True)
    _subcheck("crop_checks", "check", True)
    _subcheck("site_variants", "check_questions", False, optional_func=True)

    log = os.path.join(DATA, "research_log.md")
    rows = sum(1 for l in open(log, encoding="utf-8-sig") if re.match(r"^\|\s*\d+\s*\|", l)) if os.path.exists(log) else 0
    print(f"{len(P)} people, {len(recs)} records, {len(volumes)} volumes, {rows} research log rows")
    for e in err:
        print("ERROR:", e)
    for w in warn:
        print("warning:", w)
    for i_msg in info:
        print("info:", i_msg)
    if not err and not warn:
        print("All OK.")
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()

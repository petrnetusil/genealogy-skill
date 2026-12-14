#!/usr/bin/env python3
"""Deterministic draft generator for the next entry of `web/src/news.json`.

Usage (from the project root):
  python3 -I tools/prepare_news.py
  python3 -I tools/prepare_news.py --format json
  python3 -I tools/prepare_news.py --from HEAD~5 --format md

Compares `data/people.py` (`P`), `data/records.json`, and `data/houses.json` between the last commit
touching `web/src/news.json` (or `--from`) and the working tree (or `--to`), tagging affected site
branches dynamically from `data/variants.json` (fallback `["all"]`).
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import data_io as dio  # noqa: E402
import kekule as ke  # noqa: E402


def _git(args, repo_dir, check=True):
    res = subprocess.run(
        ["git", *args],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr.strip()}")
    return res


def load_branches(repo_dir):
    """Read branch `(name, root)` pairs dynamically from `data/variants.json` (empty list if absent)."""
    vpath = os.path.join(repo_dir, "data", "variants.json")
    if not os.path.exists(vpath):
        return []
    try:
        with open(vpath, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return []
    if isinstance(raw, dict):
        items = [dict(c, name=c.get("name", n)) for n, c in raw.items() if isinstance(c, dict)]
    elif isinstance(raw, list):
        items = [c for c in raw if isinstance(c, dict)]
    else:
        return []
    branches = []
    for c in items:
        name = str(c.get("name", "")).strip()
        root = c.get("root")
        if name and isinstance(root, int) and root >= 2:
            branches.append((name, root))
    return branches


def latest_news_commit(repo_dir):
    """Return the latest git commit hash touching `web/src/news.json`, or HEAD."""
    res = _git(["log", "-n", "1", "--format=%H", "--", "web/src/news.json"], repo_dir, check=False)
    h = res.stdout.strip()
    if h:
        return h
    return _git(["rev-parse", "HEAD"], repo_dir, check=False).stdout.strip()


def _read_git_file(repo_dir, rev, rel_path):
    res = _git(["show", f"{rev}:{rel_path}"], repo_dir, check=False)
    if res.returncode != 0:
        return None
    return res.stdout


def _load_state(repo_dir, rev=None):
    """Load `(P, records, houses)` either from a git revision `rev` or from the working tree (`rev is None`)."""
    if rev is None:
        data_dir = os.path.join(repo_dir, "data")
        people = dio.load_people(data_dir=data_dir)
        recs = dio.load_records(data_dir=data_dir)
        houses = dio.load_houses(data_dir=data_dir)
        return people["P"], recs, houses

    people_txt = _read_git_file(repo_dir, rev, "data/people.py")
    P = dio.parse_people_text(people_txt)["P"] if people_txt is not None else {}

    recs_txt = _read_git_file(repo_dir, rev, "data/records.json")
    recs = json.loads(recs_txt) if recs_txt else []

    houses_txt = _read_git_file(repo_dir, rev, "data/houses.json")
    houses = json.loads(houses_txt) if houses_txt else []
    return P, recs, houses


def person_sites(k, branches):
    """Return list of variant branch names containing person `k`, or `['all']`."""
    if not branches or not isinstance(k, int) or k < 2:
        return ["all"]
    hits = [name for name, root in branches if ke.in_branch(k, root)]
    if not hits or len(hits) == len(branches):
        return ["all"]
    return hits


def _merge_sites(tag_lists, branches):
    if not branches:
        return ["all"]
    s = set()
    for tags in tag_lists:
        if "all" in tags:
            return ["all"]
        s.update(tags)
    if not s or len(s) == len(branches):
        return ["all"]
    return [name for name, _ in branches if name in s]


def _changed_fields(old, new):
    keys = sorted(set(old) | set(new))
    return [k for k in keys if old.get(k) != new.get(k)]


def compare_changes(repo_dir=None, from_rev=None, to_rev=None):
    """Compare `P`, `records.json`, and `houses.json` from `from_rev` to `to_rev` (default: working tree)."""
    repo_dir = os.path.abspath(repo_dir or dio.ROOT)
    base_rev = from_rev or latest_news_commit(repo_dir)
    if not base_rev:
        raise RuntimeError("No base commit found in repository")

    branches = load_branches(repo_dir)
    P_old, recs_old, houses_old = _load_state(repo_dir, base_rev)
    P_new, recs_new, houses_new = _load_state(repo_dir, to_rev)

    log_range = f"{base_rev}..{to_rev or 'HEAD'}"
    commits_res = _git(["log", log_range, "--oneline"], repo_dir, check=False)
    commits = [ln.strip() for ln in commits_res.stdout.splitlines() if ln.strip()]

    diff_args = ["diff", "--stat", base_rev] + ([to_rev] if to_rev else []) + ["--", "data/"]
    diff_stat = _git(diff_args, repo_dir, check=False).stdout.strip()

    citers = {}
    for k, p in P_new.items():
        for rk in p.get("r", []):
            citers.setdefault(rk, []).append(k)

    # 1. People
    added_people = []
    changed_people = []
    for k in sorted(P_new):
        p_n = P_new[k]
        if k not in P_old:
            added_people.append({
                "k": k,
                "n": p_n.get("n", ""),
                "y": p_n.get("y", ""),
                "st": p_n.get("st", "unk"),
                "r": p_n.get("r", []),
                "sites": person_sites(k, branches),
            })
        elif P_old[k] != p_n:
            fields = _changed_fields(P_old[k], p_n)
            new_r = [r for r in p_n.get("r", []) if r not in set(P_old[k].get("r", []))]
            changed_people.append({
                "k": k,
                "n": p_n.get("n", ""),
                "y": p_n.get("y", ""),
                "st_before": P_old[k].get("st", "unk"),
                "st_after": p_n.get("st", "unk"),
                "fields": fields,
                "new_r": new_r,
                "sites": person_sites(k, branches),
            })

    # 2. Records
    recs_old_map = {z["key"]: z for z in recs_old if "key" in z}
    recs_new_map = {z["key"]: z for z in recs_new if "key" in z}
    added_records = []
    changed_records = []
    for key, z_n in recs_new_map.items():
        ppl_k = citers.get(key, [])
        sites_z = _merge_sites([person_sites(k, branches) for k in ppl_k], branches) if ppl_k else ["all"]
        if key not in recs_old_map:
            added_records.append({
                "key": key,
                "title": z_n.get("title", ""),
                "date": z_n.get("date", ""),
                "kind": z_n.get("kind", ""),
                "volume": z_n.get("volume", ""),
                "people": ppl_k,
                "sites": sites_z,
            })
        elif recs_old_map[key] != z_n:
            changed_records.append({
                "key": key,
                "title": z_n.get("title", ""),
                "fields": _changed_fields(recs_old_map[key], z_n),
                "people": ppl_k,
                "sites": sites_z,
            })

    # 3. Houses
    houses_old_map = {h["slug"]: h for h in houses_old if "slug" in h}
    houses_new_map = {h["slug"]: h for h in houses_new if "slug" in h}
    added_houses = []
    changed_houses = []
    for slug, h_n in houses_new_map.items():
        side = h_n.get("side")
        sites_h = [side] if any(side == b[0] for b in branches) else ["all"]
        if slug not in houses_old_map:
            added_houses.append({
                "slug": slug,
                "village": h_n.get("village", ""),
                "house_no": h_n.get("house_no", ""),
                "title": h_n.get("title", ""),
                "sites": sites_h,
            })
        elif houses_old_map[slug] != h_n:
            h_o = houses_old_map[slug]
            old_layers = {m.get("layer") for m in h_o.get("maps", [])}
            new_layers = [m.get("layer") for m in h_n.get("maps", []) if m.get("layer") not in old_layers]
            photo_id = lambda f: f if isinstance(f, str) else (f.get("img") if isinstance(f, dict) else None)
            old_photos = {x for f in h_o.get("photos", []) if (x := photo_id(f))}
            new_photos = [x for f in h_n.get("photos", []) if (x := photo_id(f)) and x not in old_photos]
            changed_houses.append({
                "slug": slug,
                "village": h_n.get("village", ""),
                "fields": _changed_fields(h_o, h_n),
                "new_layers": new_layers,
                "new_photos": new_photos,
                "sites": sites_h,
            })

    news_path = os.path.join(repo_dir, "web", "src", "news.json")
    last_version = 0
    if os.path.exists(news_path):
        with open(news_path, encoding="utf-8-sig") as f:
            news_data = json.load(f)
        if news_data:
            last_version = max(int(item.get("version", 0)) for item in news_data)

    today = datetime.date.today()
    date_txt = today.strftime("%d %b %Y").lstrip("0")

    points = _build_draft_points(added_people, changed_people, added_records, changed_records, added_houses, changed_houses)
    return {
        "version": last_version + 1,
        "date": date_txt,
        "base_commit": base_rev,
        "target_rev": to_rev or "WORKTREE",
        "commits": commits,
        "diff_stat": diff_stat,
        "points": points,
        "stats": {
            "added_people": added_people,
            "changed_people": changed_people,
            "added_records": added_records,
            "changed_records": changed_records,
            "added_houses": added_houses,
            "changed_houses": changed_houses,
        },
    }


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _build_draft_points(added_people, changed_people, added_records, changed_records, added_houses, changed_houses):
    """Build deterministic draft `points` entries tagged by branch (`sites`)."""
    points = []
    groups = {}
    for bucket, items in (
        ("ap", added_people),
        ("cp", changed_people),
        ("ar", added_records),
        ("cr", changed_records),
        ("ah", added_houses),
        ("ch", changed_houses),
    ):
        for item in items:
            key = tuple(item["sites"])
            groups.setdefault(key, {"ap": [], "cp": [], "ar": [], "cr": [], "ah": [], "ch": []})[bucket].append(item)

    for sites_tuple, g in groups.items():
        sites = list(sites_tuple)
        parts = []
        if g["ap"]:
            names = ", ".join(f"{o['n']} ({o['y']})" if o["y"] else o["n"] for o in g["ap"][:5])
            extra = f" and {len(g['ap']) - 5} more" if len(g["ap"]) > 5 else ""
            parts.append(f"added {_plural(len(g['ap']), 'new ancestor', 'new ancestors')} ({names}{extra})")
        if g["cp"]:
            promoted = [o for o in g["cp"] if o["st_before"] != "doc" and o["st_after"] == "doc"]
            if promoted:
                parts.append(f"documented {_plural(len(promoted), 'ancestor', 'ancestors')} by register records")
            other = len(g["cp"]) - len(promoted)
            if other:
                parts.append(f"updated details for {_plural(other, 'ancestor', 'ancestors')}")
        if g["ar"]:
            titles = ", ".join(z["title"] or z["key"] for z in g["ar"][:4])
            extra = f" (+{len(g['ar']) - 4})" if len(g["ar"]) > 4 else ""
            parts.append(f"added {_plural(len(g['ar']), 'new archival record', 'new archival records')} ({titles}{extra})")
        if g["cr"]:
            parts.append(f"updated {_plural(len(g['cr']), 'existing record', 'existing records')}")
        if g["ah"]:
            houses_str = ", ".join(f"{h['village']} no. {h['house_no']}" for h in g["ah"][:4])
            parts.append(f"added {_plural(len(g['ah']), 'new ancestral house', 'new ancestral houses')} ({houses_str})")
        if g["ch"]:
            layers = sorted({v for h in g["ch"] for v in h["new_layers"]})
            photos_n = sum(len(h["new_photos"]) for h in g["ch"])
            additions = []
            if layers:
                additions.append("map layers " + ", ".join(layers))
            if photos_n:
                additions.append(_plural(photos_n, "photo/postcard", "photos/postcards"))
            what = " and ".join(additions) if additions else "details"
            parts.append(f"added {what} for {_plural(len(g['ch']), 'house', 'houses')}")
        if parts:
            sentence = "; ".join(parts)
            sentence = sentence[0].upper() + sentence[1:] + "."
            points.append({"text": sentence, "sites": sites})
    return points


def format_markdown(draft):
    """Format a news draft as readable Markdown with an embedded JSON template for `news.json`."""
    st = draft["stats"]
    lines = [
        f"# News draft — version {draft['version']} ({draft['date']})",
        "",
        f"- **Base commit (`web/src/news.json`):** `{draft['base_commit'][:10]}` -> `{draft['target_rev']}`",
        f"- **Commits since last news:** {len(draft['commits'])}",
        f"- **Change summary:** +{len(st['added_people'])} / ~{len(st['changed_people'])} people, "
        f"+{len(st['added_records'])} / ~{len(st['changed_records'])} records, "
        f"+{len(st['added_houses'])} / ~{len(st['changed_houses'])} houses",
        "",
    ]
    if draft["commits"]:
        lines.append("## Commits since last news")
        for c in draft["commits"][:15]:
            lines.append(f"- `{c}`")
        if len(draft["commits"]) > 15:
            lines.append(f"- ... (+{len(draft['commits']) - 15} more)")
        lines.append("")

    if any(st.values()):
        lines.append("## Detected factual changes")
        for o in st["added_people"]:
            lines.append(f"- **+ Person `{o['k']}`** {o['n']} ({o['y']}, `{o['st']}`) `sites={o['sites']}`")
        for o in st["changed_people"]:
            lines.append(f"- **~ Person `{o['k']}`** {o['n']} (fields: {', '.join(o['fields'])}) `sites={o['sites']}`")
        for z in st["added_records"]:
            lines.append(f"- **+ Record `{z['key']}`** ({z['title']}, {z['date']}) `sites={z['sites']}`")
        for z in st["changed_records"]:
            lines.append(f"- **~ Record `{z['key']}`** (fields: {', '.join(z['fields'])}) `sites={z['sites']}`")
        for h in st["added_houses"]:
            lines.append(f"- **+ House `{h['slug']}`** ({h['village']} no. {h['house_no']}) `sites={h['sites']}`")
        for h in st["changed_houses"]:
            lines.append(f"- **~ House `{h['slug']}`** (fields: {', '.join(h['fields'])}) `sites={h['sites']}`")
        lines.append("")

    template = {
        "version": draft["version"],
        "date": draft["date"],
        "title": "<write a readable summary title>",
        "titles": {},
        "points": draft["points"],
    }
    lines.extend([
        "## Suggested entry for `web/src/news.json`",
        "```json",
        json.dumps(template, ensure_ascii=False, indent=1),
        "```",
    ])
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prepare a news.json draft from git diff since the last news commit")
    ap.add_argument("--from", dest="from_rev", help="base git revision (default: latest commit touching web/src/news.json)")
    ap.add_argument("--to", dest="to_rev", help="target git revision (default: working tree)")
    ap.add_argument("--repo", help="path to the git repository root")
    ap.add_argument("--format", choices=["md", "json"], default="md", help="output format (md or json)")
    args = ap.parse_args(argv)

    try:
        draft = compare_changes(repo_dir=args.repo, from_rev=args.from_rev, to_rev=args.to_rev)
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(draft, ensure_ascii=False, indent=2))
    else:
        print(format_markdown(draft))
    return 0


if __name__ == "__main__":
    sys.exit(main())

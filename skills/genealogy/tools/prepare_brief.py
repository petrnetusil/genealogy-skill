#!/usr/bin/env python3
"""Deterministic generator of a helper search brief skeleton.

Usage (from the project root):
  python3 -I tools/prepare_brief.py person <k> volume <id|call_no>
  python3 -I tools/prepare_brief.py person <k> volume <id|call_no> --output work/brief_round1.md
  python3 -I tools/prepare_brief.py person <k> volume <id|call_no> --round 12 --dir helper_r12 --range 15-45

Prefills:
  - target person `k`, parents (`2k`, `2k+1`), spouse (`k^1`), child (`k//2`) and related `SIDE` entries
  - volume details and `orientation` notes from `data/volumes.json`
  - already-searched / excluded image ranges for this volume from `data/research_log.md`
  - automatically selected control record from the same volume (`data/records.json`)
"""
import argparse
import os
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import data_io as dio  # noqa: E402
import info as inf  # noqa: E402

_KIND_DESC = {
    "B": "Births / Baptisms",
    "M": "Marriages",
    "D": "Deaths / Burials",
    "X": "Mixed (B/M/D)",
    "?": "<B/M/D>",
}


def _infer_kind(vol, records):
    desc_up = (vol.get("description", "") + " " + vol.get("title", "")).upper()
    found = set()
    for word, code in (
        ("BIRTH", "B"), ("BAPTIS", "B"), ("NAROZEN", "B"), ("POKŘTĚN", "B"), ("GEBURT", "B"), ("TAUF", "B"),
        ("MARRIAG", "M"), ("ODDAN", "M"), ("TRAU", "M"),
        ("DEATH", "D"), ("BURIAL", "D"), ("ZEMŘEL", "D"), ("STERB", "D"),
    ):
        if word in desc_up:
            found.add(code)
    if not found:
        found = {z.get("kind") for z in records if z.get("kind") in ("B", "M", "D")}
    if len(found) == 1:
        return _KIND_DESC[found.pop()]
    if len(found) > 1:
        return "/".join(sorted(found))
    return _KIND_DESC["?"]


def _pick_control_record(k, p, volume_id, vol_records, highlights, root_dir):
    """Select the best existing control record from `volume_id`."""
    person_recs = set(p.get("r", []))
    candidates = []
    for z in vol_records:
        img = z.get("image")
        if img is None or str(img).strip() in ("", "?", "official extract"):
            continue
        key = z.get("key", "")
        score = 0
        if key in person_recs:
            score += 10
        if os.path.exists(os.path.join(root_dir, "crops", f"{key}.jpg")):
            score += 5
        if key in highlights and highlights[key].get("boxes"):
            score += 3
        if str(img).isdigit():
            score += 2
        if z.get("summary"):
            score += 1
        candidates.append((score, str(img), key, z))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    return candidates[0][3]


def _portal_tools(portal, volume_id, folder):
    p_up = (portal or "").upper()
    if "ARON" in p_up:
        return [
            f"- download image: `python3 -I tools/aron_img.py {volume_id} <img> 0 work/helpers/{folder}/<file>.jpg [x0,y0,x1,y1]`",
            "                  (download ONE image per command; always level `0` = full resolution; total images: `aron_img.py <apu> info`)",
            f"- verify crop:    `python3 -I tools/verify.py <image.jpg> x0,y0,x1,y1 work/helpers/{folder}/verify_<x> [v] [--contrast]`",
            f"- book map:       `python3 -I tools/book_map.py aron {volume_id} <from> <to> <step> --crop 0,0,1,0.2 -o work/helpers/{folder}/map_x.jpg`",
            "- check local cache first: `find work -name '*<img>*'`",
        ]
    return [
        f"- Portal `{portal or 'browser'}`: follow `reference/portals.md` (native full resolution, polite pauses between pages, no browser UI screenshots).",
        "- Playwright / browser: work in a SINGLE tab only; never open new windows or extra tabs.",
        "- MZA Brno (Actapublica): max. 10–15 images/day (safe public limit).",
        f"- verify crop: `python3 -I tools/verify.py <image.jpg> x0,y0,x1,y1 work/helpers/{folder}/verify_<x> [v] [--contrast]`",
    ]


def generate_brief(
    k,
    volume_query,
    round_id="<N>",
    folder=None,
    image_range=None,
    topic=None,
    data_dir=None,
    root_dir=None,
):
    """Generate a helper search brief skeleton for person `k` and `volume_query`."""
    data_dir = data_dir or dio.DATA
    root_dir = root_dir or (
        dio.ROOT if os.path.abspath(data_dir) == os.path.abspath(dio.DATA)
        else os.path.dirname(os.path.abspath(data_dir))
    )
    people = dio.load_people(data_dir=data_dir)
    P = people["P"]
    SAME = people["SAME"]
    SIDE = people["SIDE"]
    volumes = dio.load_volumes(data_dir=data_dir)
    records = dio.load_records(data_dir=data_dir)
    highlights = dio.load_highlights(data_dir=data_dir)
    log_rows = dio.load_research_log(data_dir=data_dir)

    if k not in P and k in SAME:
        k = SAME[k]
    if k not in P:
        raise KeyError(f"Person {k} is not in data/people.py")
    p = P[k]

    vol_id, candidates = inf.find_volume(volumes, volume_query)
    if not vol_id:
        if not candidates:
            raise KeyError(f"Volume `{volume_query}` was not found in data/volumes.json")
        listing = ", ".join(c[0] for c in candidates[:5])
        raise KeyError(f"Query `{volume_query}` matches multiple volumes ({listing}) – pass the exact volume ID")
    vol = volumes[vol_id]

    portal = vol.get("portal", "ARCHIVE")
    folder_name = folder or f"helper_{dio.slugify(portal)}_{vol_id[:8]}"
    topic_txt = topic or f"person {k} {p.get('n', '')} ({p.get('y', '')}) in volume {vol_id}"

    vol_records = [z for z in records if z.get("volume") == vol_id]
    control = _pick_control_record(k, p, vol_id, vol_records, highlights, root_dir)
    log_vol = [r for r in log_rows if inf.log_row_belongs_to_volume(r, vol_id, vol)]

    kind = _infer_kind(vol, vol_records)
    sigs = inf.volume_call_numbers(vol)
    sig_txt = sigs[0] if sigs else vol.get("title", vol_id)

    lines = [
        f"# Helper brief – {portal} round {round_id}: {topic_txt}",
        "",
        "You are an archival research helper. Your job is to FIND entries and READ them carefully;",
        "the main model verifies readings and writes to `data/`.",
        "",
        f"PROJECT: {root_dir}   (run commands from the project root)",
        f"OUTPUT:  work/helpers/{folder_name}/findings.md   – write ONLY inside work/helpers/{folder_name}/, NEVER into data/",
        f"CONTEXT (read first): `python3 -I tools/info.py person {k} --short` and `python3 -I tools/info.py volume {vol_id}`",
        "",
        "## Known facts (documented only)",
        f"- **Target person `{k}`:** {p.get('n', '?')} ({p.get('y', '')}), status `{p.get('st', 'unk')}`"
        + (f", occupation: {p['occ']}" if p.get("occ") else ""),
    ]
    for f in p.get("f", []):
        lines.append(f"  - {f}")
    if p.get("note"):
        lines.append(f"  - Note: {p['note']}")

    lines.append("- **Known relatives:**")
    if k >= 2:
        for role, j in (("Child", k // 2), ("Spouse", k ^ 1)):
            jr = SAME.get(j, j) if j not in P else j
            if jr in P:
                o = P[jr]
                lines.append(f"  - {role} (`{jr}`): {o.get('n', '?')} ({o.get('y', '')}, st=`{o.get('st', 'unk')}`)")
    for role, j in (("Father", 2 * k), ("Mother", 2 * k + 1)):
        jr = SAME.get(j, j) if j not in P else j
        if jr in P:
            o = P[jr]
            lines.append(f"  - {role} (`{jr}`): {o.get('n', '?')} ({o.get('y', '')}, st=`{o.get('st', 'unk')}`)")
        else:
            lines.append(f"  - {role} (`{j}`): not yet in `data/people.py`")

    side_hits = [s for s in SIDE if s.get("k") in {k, k // 2, 2 * k, 2 * k + 1}]
    if side_hits:
        lines.append("- **Related `SIDE` entries (siblings / namesakes):**")
        for s in side_hits[:6]:
            lines.append(f"  - at `{s.get('k')}`: {s.get('n', '')} – {inf.shorten(s.get('t', ''), 140)}")

    lines.append("- **Already searched / excluded in this volume (from `research_log.md`):**")
    if log_vol:
        for r in log_vol[-8:]:
            lines.append(
                f"  - log #{r['num']} ({r['date']}): range={r['range'] or '–'} | searched={r['searched'] or '–'} | {inf.shorten(r['result'], 150)}"
            )
    else:
        lines.append("  - no log entries yet for this volume in `research_log.md`")

    lines.extend([
        "",
        "## Volume (orientation verified by the main model)",
        f"BOOK: {vol.get('archive', '?')}, call no. {sig_txt}, key/id `{vol_id}`, kind {kind}, {vol.get('images', '?')} images",
        f"DESCRIPTION: {vol.get('description', '')}",
        f"URL: {vol.get('url', '')}",
    ])
    orients = vol.get("orientation", [])
    if orients:
        lines.append("LAYOUT (from `volumes.json` -> `orientation`):")
        for o in orients:
            lines.append(f"  - {o}")
    else:
        lines.append("LAYOUT: <fill in after checking orientation images – `orientation` in volumes.json is currently empty>")

    lines.extend([
        f"IMAGES TO SEARCH: {image_range or '<closed list or range, e.g. img. 99–140>'}",
        "BUDGET: at most 50 downloaded images per round (for MZA Brno at most 10–15 images/day); always in full native resolution (ARON level 0); in Playwright use 1 tab only and never open new windows.",
        "",
        "## Control entry – find this first",
    ])
    if control:
        lines.extend([
            f"- **{control['key']}** – {control.get('title', '')} ({control.get('date', '')}) on **img. {control.get('image')}**",
            f"- Summary: {inf.shorten(control.get('summary', ''), 200)}",
            "If you cannot find it, stop and report why – without the control entry, negative results for the tasks below are invalid.",
        ])
    else:
        lines.extend([
            "<No existing record from this volume in `data/records.json` yet – specify a known entry or verify the first image with its year before launching the helper.>",
        ])

    lines.extend([
        "",
        "## Tasks (in this order; include expected year ± span, village/house no., parents/spouse)",
        f"1. <fill in concrete task for person {k} {p.get('n', '')}>",
        "(If you run out of budget, report what you completed and where you stopped – never guess.)",
        "",
        "## Tools",
        *_portal_tools(portal, vol_id, folder_name),
        "",
        "## Reading rules",
        "1. Never write a detail you did not actually see on the image; mark uncertain readings `(?)`, illegible `[…]`.",
        "2. Verify any uncertain reading (< 85% confidence) against the scribe's alphabet on the same page.",
        "3. Identify a person only by at least two independent markers (house no. + spouse, both parents, godparents).",
        "4. Inspect every crop visually (no leftover browser UI / minimaps and no clipped margins).",
        "",
        f"## OUTPUT FORMAT – work/helpers/{folder_name}/findings.md",
        "- Required sections for the validator (`tools/check_findings.py`):",
        "  - `## Control entry` (found / NOT FOUND, image number, what is on it)",
        "  - `## Searched ranges` (table: volume, images, years, section, method, result, proof)",
        "  - `## Findings` (image, side/page, coordinates `x0,y0,x1,y1` in `0..1`, crop path, `orig`, `translation`, confidence)",
        "  - `## Image status` (for each inspected image: first and last entry read zoomed in; adjacent ranges overlap by 1 image)",
        "  - `## Volume orientation` and `## Summary`",
    ])
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generator of a helper search brief skeleton")
    ap.add_argument("kw_person", choices=["person"], help="keyword `person`")
    ap.add_argument("k", type=int, help="Kekulé number of the person")
    ap.add_argument("kw_volume", choices=["volume"], help="keyword `volume`")
    ap.add_argument("volume", help="volume ID or call number from data/volumes.json")
    ap.add_argument("--output", "-o", help="save to file instead of printing to stdout")
    ap.add_argument("--round", default="<N>", help="round number for the heading")
    ap.add_argument("--dir", help="subfolder name under work/helpers/")
    ap.add_argument("--range", dest="image_range", help="recommended image range")
    ap.add_argument("--topic", help="custom topic summary for the heading")
    ap.add_argument("--data", help="alternate data/ folder")
    args = ap.parse_args(argv)

    try:
        text = generate_brief(
            args.k,
            args.volume,
            round_id=args.round,
            folder=args.dir,
            image_range=args.image_range,
            topic=args.topic,
            data_dir=args.data,
        )
    except KeyError as e:
        print(f"ERROR: {e.args[0]}", file=sys.stderr)
        return 1

    if args.output:
        dio.atomic_write_text(args.output, text, lock=True)
        print(f"Brief saved to {args.output}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

#!/usr/bin/env python3
"""Ancestor fan chart (360°) from data/people.py as SVG.

Usage:
  fan_chart.py <out_dir>                                         (poster: SVG + HTML with title and legend, PNG via Chrome if available)
  fan_chart.py <out_file.svg> --web <hrefs.json> [--preview <preview.svg>]
                                                                 (bare clickable SVG for the website — called by export_web.py)
"""
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

_TOOLS = os.path.dirname(os.path.abspath(__file__))
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import data_io as dio  # noqa: E402
import kekule as ke  # noqa: E402

_DEFAULT_ROOT = os.path.dirname(_TOOLS)
ROOT = _DEFAULT_ROOT

# Names of placeholder people (an unnamed parent) — same list as in export_web.py and check.py
PLACEHOLDER_NAMES = (
    "father unknown",
    "mother unknown",
    "father not named",
    "mother not named",
    "unknown father",
    "unknown mother",
)
BASE_RINGS = [
    (0, 240), (240, 440), (440, 650), (650, 880), (880, 1100), (1100, 1380),
    (1380, 1640), (1640, 1870), (1870, 2010), (2010, 2130), (2130, 2240),
]
LIGHT = {3: 0.08, 4: 0.16, 5: 0.23, 6: 0.30, 7: 0.36, 8: 0.41, 9: 0.46, 10: 0.50}
SIDE_COL = {0: "#E9D6B8", 1: "#CFDDEA"}          # father / mother half, generations below RG
EMPTY = "#E4DDD1"
FONT = "'Plus Jakarta Sans', 'Segoe UI', Helvetica, Arial, sans-serif"
MINF = {5: 15, 6: 13, 7: 11, 8: 9.5, 9: 8.5, 10: 7.5}
MAXF = {5: 26, 6: 22, 7: 18, 8: 14, 9: 11, 10: 9}
FAR_GEN = 8    # generation labels >= 8 get class="fan-far" (hidden when zoomed out / in preview)
DEEP_GEN = 11  # generation labels >= 11 get class="fan-far fan-deep"
CIRCA = re.compile(r"^(c\.|ca\.?|circa|about|abt\.?|≈|~)", re.I)


def mix(hex_, t):
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(round(c + (255 - c) * t) for c in (r, g, b))


def years(y):
    """Short years: "1850–1910", "≈1720–1785", "* 1931", "† before 1743", "alive 1921" (like export_web.py)."""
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
        return approx + ys[0] + ("–?" if dash else "")
    second = (
        "?" if re.search(r"\bbefore\b", tail, re.I)
        else ("after " if re.search(r"\bafter\b", tail, re.I) else "")
        + ("≈" if re.search(r"(\bc\.|\bca\b|circa|about|≈|~)", tail, re.I) else "")
        + ys[-1]
    )
    return f"{approx}{ys[0]}–{second}"


def gen(k):
    return k.bit_length() - 1


def canon(k, SAME):
    """Slot -> canonical slot: a repeated ancestor (and their whole branch above) is taken from the main number."""
    for j in range(gen(k) + 1):
        if (k >> j) in SAME:
            return canon((SAME[k >> j] << j) | (k & ((1 << j) - 1)), SAME)
    return k


def build_cells(P, SAME, num_rings):
    """Sectors per ring (angle as fraction 0..1): father (2k) left, mother (2k+1) right; skips missing parents."""
    rings = {0: [dict(k=1, f0=0.0, f1=1.0)] if 1 in P else []}
    for g in range(0, num_rings - 1):
        out = []
        for c in rings[g]:
            if c.get("repeat") or canon(c["k"], SAME) not in P:
                continue
            k = c["k"]
            half = (c["f1"] - c["f0"]) / 2
            for j, pk in enumerate((2 * k, 2 * k + 1)):
                ck = canon(pk, SAME)
                if ck not in P and pk not in SAME:
                    continue
                cell = dict(k=pk, f0=c["f0"] + j * half, f1=c["f0"] + (j + 1) * half)
                if pk in SAME:
                    cell["repeat"] = ck
                out.append(cell)
        rings[g + 1] = out
    return [c for g in sorted(rings) for c in rings[g]]


def fit(text, avail, fmax, fmin):
    return max(fmin, min(fmax, avail / (0.56 * max(len(text), 1))))


def line_description(text, name):
    """First sentence of the line's description, shortened to a whole word to fit the legend column."""
    t = text.split(";")[0].strip()
    for m in re.finditer(r"\.(\s+|$)", t):
        after, before = t[m.end():m.end() + 1], t[:m.start()].split()[-1:]
        if (not after or after.isupper()) and before and len(before[0]) >= 4:
            t = t[:m.start()]
            break
    t = t.rstrip(". ")
    limit = max(30, 84 - len(name))
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",;:–- ") + "…"
    return t


def make_preview_svg(web_svg):
    """Strip clickable link overlays and hide outer-generation labels for lightweight preview <img> rendering."""
    preview = re.sub(r'<g class="fan-links">.*?</g></svg>', "</svg>", web_svg, flags=re.S)
    return preview.replace("<defs>", "<style>.fan-far{display:none}</style><defs>", 1)


def render_fan(P, LINES=None, SAME=None, webcfg=None, recs_count=0, hrefs=None, web=False):
    """Render `(svg_text, stats_dict)` from parsed data."""
    LINES = LINES or {}
    SAME = SAME or {}
    webcfg = webcfg or {}
    hrefs = hrefs or {}

    rg = ke.line_gen(LINES)
    off = rg - 3
    base_colors = ke.line_colors(LINES)
    own = set(P) - set(SAME)

    max_gen = max([6] + [gen(k) for k in P])
    rings = list(BASE_RINGS[:max_gen + 1])
    while len(rings) <= max_gen:
        r0 = rings[-1][1]
        rings.append((r0, r0 + 110))
    r_max = rings[-1][1]

    w, h = (2 * (r_max + 30), 2 * (r_max + 30)) if web else (max(4600, 2 * r_max + 120), 2 * r_max + 1240)
    cx, cy = (r_max + 30, r_max + 30) if web else (w / 2, r_max + 520)

    def pt(r, a):
        t = math.radians(a)
        return cx + r * math.sin(t), cy - r * math.cos(t)

    def sector(r0, r1, a0, a1):
        large = 1 if a1 - a0 > 180 else 0
        x0, y0 = pt(r1, a0)
        x1, y1 = pt(r1, a1)
        x2, y2 = pt(r0, a1)
        x3, y3 = pt(r0, a0)
        if r0 == 0:
            return f"M{cx},{cy} L{x0:.2f},{y0:.2f} A{r1},{r1} 0 {large} 1 {x1:.2f},{y1:.2f} Z"
        return (
            f"M{x0:.2f},{y0:.2f} A{r1},{r1} 0 {large} 1 {x1:.2f},{y1:.2f} "
            f"L{x2:.2f},{y2:.2f} A{r0},{r0} 0 {large} 0 {x3:.2f},{y3:.2f} Z"
        )

    def fill_color(k):
        g = gen(k)
        p = P.get(canon(k, SAME))
        if p is None or p.get("st") == "unk":
            return EMPTY
        if g == 0:
            return "#7A2E1C"
        if g < rg:
            return SIDE_COL[(k >> (g - 1)) & 1]
        sg = g - off
        t = LIGHT.get(sg, min(0.56, 0.50 + 0.015 * (sg - 10)))
        c = mix(base_colors[ke.line_of(k, rg)], t)
        return mix(c, 0.22) if p.get("st") in ("prob", "mh") else c

    paths, defs, texts, links = [], [], [], []
    repeat_col = "#EFE9DF"
    defs.append(
        '<pattern id="fan-repeat" width="16" height="16" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<rect width="16" height="16" fill="{repeat_col}"/><rect width="2" height="16" fill="#D8CCB9"/></pattern>'
    )
    n_repeat = 0
    for cell in build_cells(P, SAME, len(rings)):
        k = cell["k"]
        g = gen(k)
        r0, r1 = rings[g]
        sg = g - off
        a0, a1 = (0, 360) if g == 0 else (180 + cell["f0"] * 360, 180 + cell["f1"] * 360)
        ck = canon(k, SAME)
        far = ' class="fan-far fan-deep"' if sg >= DEEP_GEN else (' class="fan-far"' if sg >= FAR_GEN else "")

        if cell.get("repeat"):
            n_repeat += 1
            d = sector(r0, r1, a0, a1)
            paths.append(
                f'<path class="fan-repeat" data-k="{k}" d="{d}" fill="url(#fan-repeat)" stroke="#BFAF99" stroke-width="1" '
                f'stroke-dasharray="5 5" vector-effect="non-scaling-stroke"/>'
            )
            p = P.get(ck, {})
            short_name = re.sub(r"\s*\([^)]*\)", "", p.get("n", "")).strip() or f"no. {ck}"
            lab = f"↺ {short_name}"
            am, rm = (a0 + a1) / 2, (r0 + r1) / 2
            depth = max(24, (r1 - r0) - 24)
            arc = math.radians(a1 - a0) * rm
            fmax_g = MAXF.get(sg, 9.0)
            fmin_g = MINF.get(sg, 4.0)
            f1 = min(fit(lab, depth, fmax_g, fmin_g), arc / 1.25)
            rot = am - 90 if (am % 360) < 180 else am + 90
            if sg <= 4:
                rot = am if (am % 360) <= 90 or (am % 360) >= 270 else am + 180
            x, y = pt(rm, am)
            texts.append(
                f'<text{far} transform="translate({x:.1f},{y:.1f}) rotate({rot:.2f})" y="{f1 * 0.35:.1f}" '
                f'text-anchor="middle" font-size="{f1:.1f}" font-style="italic" font-weight="500" fill="#5E4E3E">'
                f"{html.escape(lab)}</text>"
            )
            if ck in hrefs:
                lbl = html.escape(f'{p.get("n", "")} {years(p.get("y"))} – appears multiple times in tree'.strip())
                links.append(
                    f'<a href="{hrefs[ck]}" class="fan-repeat-link" data-k="{k}" data-same="{ck}" '
                    f'data-label="{lbl}" aria-label="{lbl}"><path d="{d}"/></a>'
                )
            continue

        if g == 0:
            paths.append(f'<circle cx="{cx}" cy="{cy}" r="{r1}" fill="{fill_color(k)}" stroke="#fff" stroke-width="3"/>')
        else:
            sw = 3 if sg < 6 else (1.6 if sg <= 8 else (0.8 if sg <= 10 else (0.4 if sg == 11 else (0.25 if sg == 12 else 0.15))))
            scol = "#F7F4EF" if sg <= 10 else "rgba(59,46,34,0.22)"
            paths.append(f'<path d="{sector(r0, r1, a0, a1)}" fill="{fill_color(k)}" stroke="{scol}" stroke-width="{sw}"/>')

        p = P.get(ck)
        if not p:
            continue
        k = ck
        name, yrs, st = p["n"], years(p.get("y")), p.get("st")
        if "(father not named" in name.lower():
            name = re.sub(r"\s*\(father not named[^)]*\)", " (?)", name, flags=re.I)
            yrs = (yrs + " · " if yrs else "") + "father not named"
        if k in hrefs:
            shape = f'<circle cx="{cx}" cy="{cy}" r="{r1}"/>' if g == 0 else f'<path d="{sector(r0, r1, a0, a1)}"/>'
            lbl = html.escape(f"{name} {yrs}".strip())
            links.append(f'<a href="{hrefs[k]}" data-k="{k}" data-label="{lbl}" aria-label="{lbl}">{shape}</a>')

        unknown = st == "unk"
        style = (
            'font-style="italic" fill="#8A8278"' if unknown
            else ('font-style="italic" fill="#2B2620"' if st in ("prob", "mh") else 'fill="#1F1A15"')
        )
        if g == 0:
            texts.append(f'<text x="{cx}" y="{cy - 8}" text-anchor="middle" font-size="44" font-weight="700" fill="#FFF8EE">{html.escape(name)}</text>')
            texts.append(f'<text x="{cx}" y="{cy + 46}" text-anchor="middle" font-size="34" fill="#F1E3CF">{html.escape(yrs)}</text>')
            continue

        am = (a0 + a1) / 2
        if sg <= 4:
            rm = (r0 + r1) / 2
            arc_lines = []
            if g == rg and k in LINES:
                arc_lines.append((LINES[k][0].upper(), 21, 'font-weight="700" letter-spacing="4" fill="#5A4632"'))
            arc_lines.append((name, {0: 42, 1: 40, 2: 34, 3: 30, 4: 27}[sg], f'font-weight="600" {style}'))
            if yrs:
                arc_lines.append((yrs, {0: 31, 1: 30, 2: 27, 3: 24, 4: 22}[sg], style))
            gap = [s * 1.25 for _, s, _ in arc_lines]
            total = sum(gap)
            bottom = 90 < (am % 360) < 270
            cur = rm + total / 2
            order = []
            for (t, s, a), hh in zip(arc_lines, gap):
                cur -= hh
                order.append((t, s, a, cur + hh * 0.28))
            if bottom:
                radii = [o[3] for o in order][::-1]
                order = [(t, s, a, r + s * 0.55) for (t, s, a, _), r in zip(order, radii)]
            for j, (t, s, a, r) in enumerate(order):
                pid = f"p{k}_{j}"
                pad = min(3.0, (a1 - a0) * 0.04)
                b0, b1 = a0 + pad, a1 - pad
                arc_len = math.radians(b1 - b0) * r
                s = min(s, arc_len / (0.56 * max(len(t), 1)))
                if bottom:
                    xa, ya = pt(r, b1)
                    xb, yb = pt(r, b0)
                    d = f"M{xa:.1f},{ya:.1f} A{r:.1f},{r:.1f} 0 {1 if b1 - b0 > 180 else 0} 0 {xb:.1f},{yb:.1f}"
                else:
                    xa, ya = pt(r, b0)
                    xb, yb = pt(r, b1)
                    d = f"M{xa:.1f},{ya:.1f} A{r:.1f},{r:.1f} 0 {1 if b1 - b0 > 180 else 0} 1 {xb:.1f},{yb:.1f}"
                defs.append(f'<path id="{pid}" d="{d}" fill="none"/>')
                texts.append(
                    f'<text font-size="{s:.1f}" {a}><textPath href="#{pid}" startOffset="50%" text-anchor="middle">'
                    f"{html.escape(t)}</textPath></text>"
                )
        else:
            rm = (r0 + r1) / 2
            depth = (r1 - r0) - 22
            arc = math.radians(a1 - a0) * rm
            fmax_g = MAXF.get(sg, max(0.7, 9.0 * (0.58 ** (sg - 10))))
            fmin_g = min(MINF.get(sg, 0.45), fmax_g)
            f1 = fit(name, depth, fmax_g, fmin_g)
            f2 = fit(yrs, depth, fmax_g * 0.85, fmin_g * 0.9) if yrs else 0
            two = sg < 11 and yrs and arc >= (f1 + f2) * 1.15
            if not two:
                f1 = min(f1, arc / 1.25)
            rot = am - 90 if (am % 360) < 180 else am + 90
            x, y = pt(rm, am)
            tw = f'transform="translate({x:.1f},{y:.1f}) rotate({rot:.2f})"' + far
            if two:
                hh = (f1 + f2) * 1.08
                texts.append(
                    f'<g {tw}><text y="{-hh / 2 + f1 * 0.85:.2f}" text-anchor="middle" font-size="{f1:.2f}" font-weight="600" {style}>'
                    f'{html.escape(name)}</text><text y="{hh / 2 - f2 * 0.15:.2f}" text-anchor="middle" font-size="{f2:.2f}" {style}>'
                    f"{html.escape(yrs)}</text></g>"
                )
            else:
                texts.append(
                    f'<g {tw}><text y="{f1 * 0.35:.2f}" text-anchor="middle" font-size="{f1:.2f}" font-weight="600" {style}>'
                    f"{html.escape(name)}</text></g>"
                )

    known = [k for k in own if k > 1 and not P[k]["n"].lower().startswith(PLACEHOLDER_NAMES)]
    doc = [k for k in known if P[k].get("st") == "doc"]
    maxg = max((gen(k) for k in P), default=0)

    if web:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="{FONT}" class="fan">'
            f'<defs>{"".join(defs)}</defs>{"".join(paths)}{"".join(texts)}<g class="fan-links">{"".join(links)}</g></svg>'
        )
        return svg, {"w": w, "h": h, "links": len(links), "repeats": n_repeat, "known": len(known), "doc": len(doc), "gens": maxg + 1}

    title = (
        f'<text x="{w / 2}" y="250" text-anchor="middle" font-family="Lora, Georgia, \'Times New Roman\', serif" '
        f'font-size="128" fill="#1C1917">{html.escape(webcfg.get("title", "Family Tree"))}</text>'
        f'<text x="{w / 2}" y="370" text-anchor="middle" font-size="50" fill="#6B5A48">'
        f"{len(known)} known ancestors in {maxg + 1} generations · {len(doc)} documented by records · {recs_count} register records</text>"
    )

    lx, ly = (w - 3900) / 2, cy + r_max + 170
    legend = []
    items = [(k, LINES[k][0]) for k in range(1 << rg, 2 << rg) if k in LINES]
    leg_rows = max(4, (len(items) + 1) // 2)
    desc = {k: line_description(LINES[k][1], nm) for k, nm in items}
    for idx, (k, nm) in enumerate(items):
        col, row = idx // leg_rows, idx % leg_rows
        x, y = lx + col * 1950, ly + row * 78
        legend.append(
            f'<rect x="{x}" y="{y - 40}" width="52" height="52" rx="8" fill="{base_colors[k]}"/>'
            f'<text x="{x + 76}" y="{y}" font-size="40"><tspan font-weight="700" fill="#3B2E22">{html.escape(nm)}</tspan>'
            f'<tspan fill="#5E5245"> – {html.escape(desc[k])}</tspan></text>'
        )
    sy = ly + leg_rows * 78 + 50
    sample_base = base_colors.get(1 << rg, "#D49A3E")
    root_p = P.get(1, {})
    center_names = (
        " & ".join(c["n"].split()[0] for c in root_p["children"])
        if root_p.get("children")
        else (root_p.get("n", "").split() or ["?"])[0]
    )
    legend.append(
        f'<rect x="{lx}" y="{sy - 34}" width="44" height="44" rx="6" fill="{mix(sample_base, 0.2)}"/>'
        f'<text x="{lx + 64}" y="{sy}" font-size="36" fill="#3B2E22">documented by records</text>'
        f'<rect x="{lx + 520}" y="{sy - 34}" width="44" height="44" rx="6" fill="{mix(mix(sample_base, 0.2), 0.22)}"/>'
        f'<text x="{lx + 584}" y="{sy}" font-size="36" font-style="italic" fill="#3B2E22">probable</text>'
        f'<rect x="{lx + 1000}" y="{sy - 34}" width="44" height="44" rx="6" fill="{EMPTY}"/>'
        f'<text x="{lx + 1064}" y="{sy}" font-size="36" fill="#3B2E22">not yet known</text>'
        f'<text x="{lx + 1500}" y="{sy}" font-size="36" fill="#5E5245">{html.escape(center_names)} in the centre, '
        f"each ring = one generation older; father’s side left, mother’s side right</text>"
    )
    if n_repeat:
        sy2 = sy + 70
        legend.append(
            f'<rect x="{lx}" y="{sy2 - 34}" width="44" height="44" rx="6" fill="url(#fan-repeat)" stroke="#CFC3B2" stroke-width="1.5" stroke-dasharray="5 5"/>'
            f'<text x="{lx + 64}" y="{sy2}" font-size="36" fill="#3B2E22">↺ Name – ancestor appears multiple times in the tree (relatives married); full branch shown at first occurrence</text>'
        )
    footer = (
        f'<text x="{w / 2}" y="{h - 50}" text-anchor="middle" font-size="36" fill="#7A6B5B">'
        f'{html.escape(webcfg.get("footer", ""))}</text>'
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}">'
        f'<rect width="{w}" height="{h}" fill="#F7F4EF"/><defs>{"".join(defs)}</defs>'
        f'{title}{"".join(paths)}{"".join(texts)}{"".join(legend)}{footer}</svg>'
    )
    return svg, {"w": w, "h": h, "links": len(links), "repeats": n_repeat, "known": len(known), "doc": len(doc), "gens": maxg + 1}


def _find_chrome():
    return next(
        (
            c
            for c in (
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "C:/Program Files/Google/Chrome/Application/chrome.exe",
                "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
                "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
                "google-chrome",
                "chromium",
                "chromium-browser",
            )
            if os.path.exists(c) or shutil.which(c)
        ),
        None,
    )


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0

    web = "--web" in argv
    preview_path = None
    if "--preview" in argv:
        pi = argv.index("--preview")
        if pi + 1 >= len(argv):
            sys.exit("--preview requires an output SVG path.")
        preview_path = os.path.abspath(argv[pi + 1])
        del argv[pi:pi + 2]

    hrefs = {}
    if web:
        wi = argv.index("--web")
        if wi + 1 >= len(argv):
            sys.exit("--web requires a hrefs.json path.")
        with open(argv[wi + 1], encoding="utf-8-sig") as f:
            hrefs = {int(k): v for k, v in json.load(f).items()}
        del argv[wi:wi + 2]

    out = os.path.abspath(argv[0]) if argv else os.path.join(ROOT, "output")

    data_dir = os.path.join(ROOT, "data")
    ns = dio.load_people(data_dir=data_dir)
    P, LINES, SAME = ns["P"], ns.get("LINES", {}), ns.get("SAME", {})
    webcfg = dio.jload("website.json", {}, data_dir=data_dir)
    recs = dio.load_records(data_dir=data_dir)

    svg, st = render_fan(P, LINES=LINES, SAME=SAME, webcfg=webcfg, recs_count=len(recs), hrefs=hrefs, web=web)

    if web:
        dio.atomic_write_text(out, svg, lock=False)
        if preview_path:
            dio.atomic_write_text(preview_path, make_preview_svg(svg), lock=False)
        print(out, st["links"], "links,", st["repeats"], "repetitions")
        return 0

    os.makedirs(out, exist_ok=True)
    svg_path = os.path.join(out, "fan_chart.svg")
    html_path = os.path.join(out, "fan_chart.html")
    png_path = os.path.join(out, "fan_chart.png")
    dio.atomic_write_text(svg_path, svg, lock=False)
    dio.atomic_write_text(
        html_path,
        f"<!doctype html><meta charset=\"utf-8\"><style>html,body{{margin:0;background:#F7F4EF}}</style>{svg}",
        lock=False,
    )
    if preview_path:
        dio.atomic_write_text(preview_path, make_preview_svg(svg), lock=False)

    chrome = _find_chrome()
    if not chrome:
        print(svg_path, "(PNG not created — Google Chrome is missing; open the HTML in a browser and print it to PDF)")
        return 0
    prof = tempfile.mkdtemp(prefix="fanchart-")
    before = os.path.getmtime(png_path) if os.path.exists(png_path) else 0
    try:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={prof}",
                "--force-device-scale-factor=1",
                f"--window-size={st['w']},{st['h']}",
                f"--screenshot={png_path}",
                __import__("pathlib").Path(html_path).as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        pass
    shutil.rmtree(prof, ignore_errors=True)
    if not os.path.exists(png_path) or os.path.getmtime(png_path) <= before:
        sys.exit(f"The PNG was not generated (Chrome) — the poster is in {html_path}, open it in a browser and print it to PDF")
    print(png_path, st["known"], "ancestors", st["doc"], "doc", len(recs), "records", st["gens"], "generations")
    return 0


if __name__ == "__main__":
    sys.exit(main())

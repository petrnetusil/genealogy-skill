#!/usr/bin/env python3
"""Mark a house on a map with an anti-aliased ellipse and light halo (via ImageMagick, no Pillow).

Usage (from the project root):
  ellipse.py <map.jpg> <key> cx,cy,a,b[,angle] [--color red|blue] [--label "no. 12"] [--text x,y] [--font-size px]
  ellipse.py <map.jpg> <key> --inside "x,y x,y …" [--outside "x,y …"] [--force] […]
      cx,cy = ellipse center, a,b = semi-axes in pixels of <map.jpg>; angle = clockwise rotation in degrees.
      Writes sources/<key>.jpg (full resolution) and crops/<key>.jpg (max 1800 px for web).
      --color = default red (#B91C1C), or blue (#16408C).
      --inside/--outside = computes the ellipse automatically from house/parcel corners (inside) and
      neighbouring building corners (outside) in map pixels; refuses to save if a neighbour is touched
      (margin < 1) unless --force is passed (e.g. attached terrace/row house).
  ellipse.py <map.jpg> <key> --parcel "st. 12" [--bbox x0,y0,x1,y1] [--force] […]
      (Czech Republic / ČÚZK INSPIRE WFS only)
      Multiple house parcels (building, courtyard) separated by semicolons: --parcel "st. 4; st. 195; 13/4".
      Reads parcel polygons from ČÚZK INSPIRE WFS: house parcels = inside, neighbouring parcel vertices = outside.
      For S-JTSK (EPSG:5514) maps, reads `maps[].extent` from data/houses.json (or data/maps.json),
      otherwise pass --bbox x0,y0,x1,y1 in S-JTSK meters.

Origin: vzoha/dejiny-domu-skill v0.16.0, extended in v0.18.0 (MIT); ImageMagick rewrite without Pillow.
"""
import http.client
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from frame import magick  # noqa: E402
import polite  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLORS = {
    "red": "rgba(185,28,28,0.92)",
    "blue": "rgba(22,64,140,0.95)",
}
WHITE_HALO = "rgba(255,255,255,0.85)"
WEB_PX = 1800

INSIDE_SCALE, FAR_ENOUGH, MAX_RATIO = 0.97, 1.15, 1.5
WFS_PARCELS = "https://services.cuzk.cz/wfs/inspire-cp-wfs.asp"
MIN_BORDER_DIST_M = 1.0
NEIGHBOUR_RADIUS = 2.0

FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def ellipse_point(cx, cy, a, b, angle, s):
    u = math.radians(angle)
    return (
        cx + a * math.cos(s) * math.cos(u) - b * math.sin(s) * math.sin(u),
        cy + a * math.cos(s) * math.sin(u) + b * math.sin(s) * math.cos(u),
    )


def nearest_point(cx, cy, a, b, angle, target):
    """Point on the ellipse perimeter nearest to `target` (leader-line anchor on the ellipse)."""
    return min(
        (ellipse_point(cx, cy, a, b, angle, i / 180 * math.pi) for i in range(360)),
        key=lambda p: (p[0] - target[0]) ** 2 + (p[1] - target[1]) ** 2,
    )


def to_ellipse_axes(p, cx, cy, c, s):
    dx, dy = p[0] - cx, p[1] - cy
    return dx * c + dy * s, -dx * s + dy * c


def distance(p, cx, cy, a, b, angle):
    """Normalized ellipse distance: <1 inside, 1 on boundary, >1 outside."""
    u = math.radians(angle)
    x, y = to_ellipse_axes(p, cx, cy, math.cos(u), math.sin(u))
    return math.hypot(x / a, y / b)


def compute_ellipse(inside, outside=()):
    """Compute `(cx, cy, a, b, angle, margin)` enclosing `inside` and staying clear of `outside` (`margin < 1` = collision)."""
    if not inside:
        raise ValueError("At least one inside point is required")

    def search(angles, centers):
        best = None
        for angle in angles:
            u = math.radians(angle)
            c, s = math.cos(u), math.sin(u)
            for cx, cy in centers:
                pts_in = [to_ellipse_axes(p, cx, cy, c, s) for p in inside]
                pts_out = [to_ellipse_axes(p, cx, cy, c, s) for p in outside]
                b_min = max(abs(y) for _, y in pts_in) / math.sqrt(INSIDE_SCALE) + 1
                for k in range(10, 41):
                    b = b_min * k / 10
                    a = max(abs(x) / math.sqrt(INSIDE_SCALE - (y / b) ** 2) for x, y in pts_in)
                    if max(a, b) > ceiling:
                        continue
                    margin = min((math.hypot(x / a, y / b) for x, y in pts_out), default=math.inf)
                    key = (min(margin, FAR_ENOUGH), -a * b)
                    if best is None or key > best[0]:
                        best = (key, (cx, cy, a, b, angle, margin))
        return best[1]

    xs, ys = [p[0] for p in inside], [p[1] for p in inside]
    sx, sy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    r = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 or 1.0
    max_rad = max(math.hypot(x - sx, y - sy) for x, y in inside) or 1.0
    ceiling = MAX_RATIO * max_rad
    grid = lambda x0, y0, step, n: [
        (x0 + i * step, y0 + j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)
    ]
    cx, cy, _, _, angle, _ = search(range(-90, 90, 3), grid(sx, sy, r / 10, 4))
    cx, cy, a, b, angle, margin = search(range(angle - 3, angle + 4), grid(cx, cy, r / 40, 5))
    if b > a:
        a, b, angle = b, a, (angle + 180) % 180 - 90
    return round(cx), round(cy), round(a), round(b), round(angle), round(margin, 2)


def parcels_from_xml(xml):
    """Parse ČÚZK INSPIRE WFS GML → `[(label, cadastral_area, [(x, y), …])]` in S-JTSK meters."""
    out = []
    for feat in re.findall(r"<cp:CadastralParcel\b.*?</cp:CadastralParcel>", xml, re.S):
        label = re.search(r"<cp:label>([^<]*)", feat)
        ring = re.search(r"<gml:exterior>.*?<gml:posList[^>]*>([^<]*)", feat, re.S)
        zoning = re.search(r'<cp:zoning\b[^>]*xlink:title="([^"]*)"', feat)
        if label and ring:
            vals = [float(c) for c in ring.group(1).split()]
            out.append((label.group(1).strip(), zoning.group(1) if zoning else "", list(zip(vals[0::2], vals[1::2]))))
    return out


def fetch_parcels_kn(bbox):
    """Fetch parcels inside an S-JTSK bbox from ČÚZK INSPIRE WFS (Czech Republic only)."""
    polite.install()
    crs = "urn:ogc:def:crs:EPSG::5514"
    q = {
        "service": "WFS", "version": "2.0.0", "request": "GetFeature",
        "typeNames": "CP:CadastralParcel", "srsName": crs,
        "bbox": ",".join(f"{v:.1f}" for v in bbox) + "," + crs,
    }
    req = urllib.request.Request(WFS_PARCELS + "?" + urllib.parse.urlencode(q), headers={"User-Agent": polite.UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return parcels_from_xml(r.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, http.client.HTTPException) as e:
        sys.exit(f"ČÚZK INSPIRE WFS parcel lookup failed ({e}) – try again later or pass points manually via --inside/--outside.")


def dist_to_polygon(p, polygon):
    best = math.inf
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        dx, dy = x1 - x0, y1 - y0
        t = max(0.0, min(1.0, ((p[0] - x0) * dx + (p[1] - y0) * dy) / (dx * dx + dy * dy or 1)))
        best = min(best, math.hypot(p[0] - x0 - t * dx, p[1] - y0 - t * dy))
    return best


def parcel_points(parcels, labels_str):
    """Return `(house_vertices, neighbour_vertices)` in meters from parsed WFS parcels.
    `labels_str` can be one parcel ("st. 12") or several separated by semicolons ("st. 4; st. 195; 13/4").
    """
    ours = [o.strip() for o in labels_str.split(";") if o.strip()]
    if not ours:
        sys.exit('Pass a parcel label (e.g. "st. 12").')
    shapes = []
    for label in ours:
        matches = [p for p in parcels if p[0] == label]
        if not matches:
            sys.exit(
                f'Parcel "{label}" is not in the map area. Use the cadastre label ("st. 12" building, "345/2" land). '
                f"Available on map: {', '.join(sorted({p[0] for p in parcels})[:60])}"
            )
        if len(matches) > 1:
            sys.exit(
                f'Parcel "{label}" appears multiple times (cadastral areas {", ".join(p[1] for p in matches)}) – '
                "pass points manually via --inside/--outside"
            )
        shapes.append(matches[0][2])
    house = [pt for shape in shapes for pt in shape]
    sx, sy = sum(x for x, _ in house) / len(house), sum(y for _, y in house) / len(house)
    r = max(math.hypot(x - sx, y - sy) for x, y in house)
    outside = [
        pt for lbl, _, ring in parcels if lbl not in ours for pt in ring
        if math.hypot(pt[0] - sx, pt[1] - sy) < NEIGHBOUR_RADIUS * r
        and min(dist_to_polygon(pt, s) for s in shapes) > MIN_BORDER_DIST_M
    ]
    return house, outside


def to_pixels(points_m, bbox, width, height):
    x0, y0, x1, y1 = bbox
    return [((x - x0) / (x1 - x0) * width, (y1 - y) / (y1 - y0) * height) for x, y in points_m]


def map_bbox(key, root=None):
    """Read S-JTSK `extent: {crs, bbox}` for map `key` from `data/houses.json` (or fallback `data/maps.json`)."""
    root = root or ROOT
    houses_path = os.path.join(root, "data", "houses.json")
    try:
        with open(houses_path, encoding="utf-8-sig") as f:
            houses = json.load(f)
    except (OSError, ValueError):
        houses = []
    if isinstance(houses, list):
        for h in houses:
            for m in h.get("maps", []) if isinstance(h, dict) else []:
                if isinstance(m, dict) and m.get("img") == key:
                    ext = m.get("extent")
                    if isinstance(ext, dict) and ext.get("crs") == "EPSG:5514" and len(ext.get("bbox", [])) == 4:
                        return ext["bbox"]
    maps_path = os.path.join(root, "data", "maps.json")
    try:
        with open(maps_path, encoding="utf-8-sig") as f:
            maps = json.load(f)
    except (OSError, ValueError):
        return None
    ext = next((m.get("extent") for m in maps if isinstance(m, dict) and m.get("img") == key), None)
    return ext["bbox"] if isinstance(ext, dict) and ext.get("crs") == "EPSG:5514" and len(ext.get("bbox", [])) == 4 else None


def parse_numbers(text, counts, what):
    try:
        vals = [float(x) for x in text.split(",")]
    except ValueError:
        vals = []
    if len(vals) not in counts:
        sys.exit(f'{what}: "{text}" – expected {" or ".join(map(str, counts))} comma-separated numbers (pixels)')
    return vals


def parse_points(text):
    return [tuple(parse_numbers(b, (2,), "point")) for b in text.split()]


def _pop_opt(args, name):
    if name not in args:
        return None
    i = args.index(name)
    if i + 1 >= len(args):
        sys.exit(f"{name}: missing value")
    value = args[i + 1]
    del args[i:i + 2]
    return value


def image_dimensions_magick(src):
    mg = magick()
    out = subprocess.check_output([mg, src + "[0]", "-format", "%w %h", "info:"], text=True).strip().split()
    return int(out[0]), int(out[1])


def _find_font():
    return next((p for p in FONTS if os.path.exists(p)), None)


def draw_ellipse_magick(src, full, small, cx, cy, a, b, angle=0.0, color="red", label="", text=None, font_size=None):
    """Draw an anti-aliased ellipse with a light halo via ImageMagick and write full (sources/) and web (crops/) JPEGs."""
    mg = magick()
    w, h = image_dimensions_magick(src)
    stroke_w = max(4, round(min(w, h) / 220))
    stroke_color = COLORS.get(color, COLORS["red"])
    for p in (full, small):
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    draw_cmd = f"translate {cx:.1f},{cy:.1f} rotate {angle:.2f} ellipse 0,0 {max(6.0, a):.1f},{max(6.0, b):.1f} 0,360"
    cmd = [
        mg, src,
        "-fill", "none",
        "-stroke", WHITE_HALO, "-strokewidth", str(stroke_w + 4),
        "-draw", draw_cmd,
        "-stroke", stroke_color, "-strokewidth", str(stroke_w),
        "-draw", draw_cmd,
    ]
    if label:
        f_size = int(font_size or max(16, w // 30))
        tx, ty = text if text is not None else (cx + a + f_size, max(f_size + 8, cy - b - f_size))
        target = (tx - f_size / 6 if tx >= cx else tx + f_size / 6, ty - f_size / 3)
        start = nearest_point(cx, cy, a, b, angle, target)
        font_path = _find_font()
        font_arg = ["-font", font_path] if font_path else []
        cmd += [
            "-stroke", WHITE_HALO, "-strokewidth", str(round(1.5 * stroke_w)),
            "-draw", f"line {start[0]:.1f},{start[1]:.1f} {target[0]:.1f},{target[1]:.1f}",
            "-stroke", stroke_color, "-strokewidth", str(max(2, round(stroke_w * 2 / 3))),
            "-draw", f"line {start[0]:.1f},{start[1]:.1f} {target[0]:.1f},{target[1]:.1f}",
            *font_arg, "-pointsize", str(f_size),
            "-stroke", "white", "-strokewidth", str(max(2, f_size // 12)), "-fill", stroke_color,
            "-annotate", f"+{tx:.0f}+{ty:.0f}", label,
            "-stroke", "none", "-fill", stroke_color,
            "-annotate", f"+{tx:.0f}+{ty:.0f}", label,
        ]
    subprocess.run(cmd + ["-quality", "90", full], check=True)
    subprocess.run([mg, full, "-resize", f"{WEB_PX}x{WEB_PX}>", "-quality", "88", small], check=True)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a and a[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if len(a) < 2:
        sys.exit(__doc__.strip())
    if not os.path.exists(os.path.join(ROOT, "data", "STATUS.md")):
        sys.exit(f"ellipse.py: {ROOT} is not a project folder (data/STATUS.md is missing).")
    label = _pop_opt(a, "--label") or ""
    text = _pop_opt(a, "--text")
    font_size = _pop_opt(a, "--font-size")
    inside = _pop_opt(a, "--inside")
    outside = _pop_opt(a, "--outside")
    parcel = _pop_opt(a, "--parcel")
    bbox_arg = _pop_opt(a, "--bbox")
    color = _pop_opt(a, "--color") or "red"
    force = "--force" in a
    if force:
        a.remove("--force")
    if color not in COLORS:
        sys.exit(f"--color must be 'red' or 'blue' (got {color!r})")
    if len(a) < 2:
        sys.exit(__doc__.strip())
    src, key = a[0], a[1]
    if not re.fullmatch(r"[\w.-]+", key) or key in (".", ".."):
        sys.exit(f'Invalid key "{key}": only letters, digits, _, -, and . are allowed.')
    full = os.path.join(ROOT, "sources", key + ".jpg")
    small = os.path.join(ROOT, "crops", key + ".jpg")
    if os.path.abspath(src) in (os.path.abspath(full), os.path.abspath(small)):
        sys.exit(f"{src}: this is an output file – you would draw an ellipse over an ellipse. Put the clean map in work/ first.")
    w, h = image_dimensions_magick(src)
    if parcel:
        bbox = parse_numbers(bbox_arg, (4,), "--bbox") if bbox_arg else map_bbox(key, root=ROOT)
        if not bbox:
            sys.exit(
                f'{key}: map has no S-JTSK "extent" in data/houses.json – pass --bbox x0,y0,x1,y1 (S-JTSK meters), '
                "or pass points manually via --inside."
            )
        house_m, neighbours_m = parcel_points(fetch_parcels_kn(bbox), parcel)
        inside_px = to_pixels(house_m, bbox, w, h)
        outside_px = to_pixels(neighbours_m, bbox, w, h)
        print(f"parcel {parcel}: {len(house_m)} vertices, neighbours {len(neighbours_m)} vertices (current cadastre – verify fit on historical map)")
    elif inside:
        inside_px, outside_px = parse_points(inside), parse_points(outside or "")
    elif len(a) < 3:
        sys.exit(f"{src}: {w}×{h} px – pass cx,cy,a,b[,angle] or --inside in pixels of this image")

    if parcel or inside:
        cx, cy, axis_a, axis_b, angle, margin = compute_ellipse(inside_px, outside_px)
        print(f"ellipse {cx},{cy},{axis_a},{axis_b},{angle}")
        if margin < 1 and not force:
            sys.exit(
                f"Ellipse overlaps a neighbour (margin {margin}, needs >= 1); not saved. Check the points "
                "(do all inside points belong to the house? is a neighbour missing from --outside?); with --parcel "
                "exclude large gardens or fields and use only the building and courtyard. "
                "If overlap is unavoidable (e.g. attached building), pass --force."
            )
    else:
        cx, cy, axis_a, axis_b, *angle_rest = parse_numbers(a[2], (4, 5), "ellipse")
        angle = angle_rest[0] if angle_rest else 0.0

    draw_ellipse_magick(
        src, full, small, cx, cy, axis_a, axis_b, angle, color, label,
        tuple(parse_numbers(text, (2,), "--text")) if text else None,
        int(font_size) if font_size else None,
    )
    print("saved:", full, "and", small, "– inspect the image to verify the ellipse encloses the whole house")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main()

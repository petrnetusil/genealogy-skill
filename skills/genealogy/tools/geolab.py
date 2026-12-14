#!/usr/bin/env python3
"""Historical maps from UJEP Geolab (geolab.cz/stare-mapy): 1st and 2nd Habsburg Military Surveys (Bohemia, Moravia,
Silesia), Müller's Maps (Bohemia, Moravia), and parts of the 3rd Military Survey.

Sheets are not georeferenced: find the sheet covering a village in the sheet index (image with sheet codes and town
names), then export a preview or crop of the sheet. Usable in PDFs and on websites with attribution to the Austrian
State Archives (sheet code), Geolab UJEP, and Ministry of the Environment.

Series:
  1vm-ce 1vm-mo 1vm-sl  (1st Military Survey: Bohemia, Moravia, Silesia)
  2vm-ce 2vm-mo         (2nd Military Survey: Bohemia, Moravia)
  3vm-25 3vm-75         (3rd Military Survey, incomplete)
  mul-ce mul-mo         (Müller's maps: Bohemia, Moravia)

Usage:
  geolab.py sheets <series>                                 -> sheet codes and pixel dimensions
  geolab.py index <series> <index.jpg>                      -> overview map of sheet codes
  geolab.py export <series> <sheet> <output.jpg> [x0,y0,x1,y1] [--reduce N]
      whole sheet without a crop exports as a preview (reduce=4, ~700 px); a crop in fractions 0–1 defaults to full
      resolution (reduce=0). If a server tile is broken, the tool automatically retries at half resolution (reduce+1).
Example: index 2vm-mo -> sheet O_10_I -> preview -> crop:
  geolab.py export 2vm-mo O_10_I village.jpg 0.185,0.80,0.32,0.885

Origin: vzoha/dejiny-domu-skill v0.16.0 (MIT); ImageMagick tile assembly (no Pillow).
"""
import math
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frame import magick  # noqa: E402
import polite; polite.install()  # noqa: E402
from validate import jpeg_dimensions  # noqa: E402

WEB = "https://geolab.cz"
SERIES = {
    "1vm-ce": "1st Military Survey, Bohemia",
    "1vm-mo": "1st Military Survey, Moravia",
    "1vm-sl": "1st Military Survey, Silesia",
    "2vm-ce": "2nd Military Survey, Bohemia",
    "2vm-mo": "2nd Military Survey, Moravia",
    "3vm-25": "3rd Military Survey 1 : 25 000",
    "3vm-75": "3rd Military Survey 1 : 75 000",
    "mul-ce": "Müller's map, Bohemia",
    "mul-mo": "Müller's map, Moravia",
}
PREVIEW_REDUCE = 4
GEOLAB = "© Laboratoř geoinformatiky UJEP (Geolab); © Ministerstvo životního prostředí ČR"
KRIEGSARCHIV = "© Österreichisches Staatsarchiv/Kriegsarchiv, Wien"


def citation(series, sheet):
    origin = KRIEGSARCHIV if series[:3] in ("1vm", "2vm") else f"sheet provenance via geolab.cz/stare-mapy/{series}"
    return f"{SERIES[series]}, sheet {sheet}, {origin}; {GEOLAB}"


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": polite.UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def parse_series(html_text):
    t = html_text.replace('\\"', '"')
    base = re.search(r'"tilesBase":"([^"]+)"', t)
    idx = re.search(r'"index":\{"src":"([^"]+)"', t)
    if not base:
        sys.exit("Geolab: tilesBase is missing from the series page – the website changed, update geolab.py.")
    sheets = {}
    for m in re.finditer(r'\{"code":"([^"]+)"([^}]*)\}', t):
        fields = dict(re.findall(r'"(\w+)":"?([^",]+)"?', m.group(2)))
        if "width" in fields:
            path = fields.get("tiles") or f"{m.group(1)}/zoomify/"
            sheets[m.group(1)] = (int(fields["width"]), int(fields["height"]), int(fields.get("tileSize", 256)), path)
    return base.group(1), (idx.group(1) if idx else None), sheets


def levels(w, h, t):
    u = [(w, h)]
    while w > t or h > t:
        w, h = math.ceil(w / 2), math.ceil(h / 2)
        u.append((w, h))
    return u[::-1]


def tiles_for_crop(w, h, t, reduce, x0, y0, x1, y1):
    """Tiles for crop: ([(tile_relpath, tx, ty)], (width, height, offset_x, offset_y))."""
    u = levels(w, h, t)
    z = max(0, len(u) - 1 - reduce)
    lw, lh = u[z]
    prev = sum(math.ceil(a / t) * math.ceil(b / t) for a, b in u[:z])
    cols = math.ceil(lw / t)
    px0, py0, px1, py1 = int(x0 * lw), int(y0 * lh), min(lw, math.ceil(x1 * lw)), min(lh, math.ceil(y1 * lh))
    tx0, ty0 = px0 // t, py0 // t
    tx1, ty1 = (px1 - 1) // t, (py1 - 1) // t
    out = []
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            i = prev + ty * cols + tx
            out.append((f"TileGroup{i // 256}/{z}-{tx}-{ty}.jpg", tx, ty))
    return out, (px1 - px0, py1 - py0, px0 - tx0 * t, py0 - ty0 * t)


def assemble_tiles_magick(tile_files, size, out_path):
    """Append downloaded tiles row by row and crop to the requested rectangle via ImageMagick."""
    mg = magick()
    w, h, ox, oy = size
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    by_row = {}
    for path, tx, ty in tile_files:
        by_row.setdefault(ty, []).append((tx, path))
    with tempfile.TemporaryDirectory(prefix="geolab_rows_") as rdir:
        row_imgs = []
        for ty in sorted(by_row):
            tiles = [c for _, c in sorted(by_row[ty])]
            rpath = os.path.join(rdir, f"row_{ty}.png")
            subprocess.run([mg, *tiles, "+append", rpath], check=True)
            row_imgs.append(rpath)
        subprocess.run(
            [mg, *row_imgs, "-append", "-crop", f"{w}x{h}+{ox}+{oy}", "+repage", "-quality", "90", out_path],
            check=True,
        )


def export(series, base, sheets, a):
    if len(a) < 2 or a[0] not in sheets:
        sys.exit(f"export: unknown sheet {a[0] if a else ''} (geolab.py sheets {series})")
    magick()
    sheet, out_path, rest = a[0], a[1], a[2:]
    box = next((x for x in rest if re.fullmatch(r"[\d.]+,[\d.]+,[\d.]+,[\d.]+", x)), "0,0,1,1")
    if "--reduce" in rest:
        i = rest.index("--reduce") + 1
        if i >= len(rest) or not rest[i].isdigit():
            sys.exit("export: --reduce expects an integer (0 = full resolution, 1 = half…)")
        reduce = int(rest[i])
    else:
        reduce = PREVIEW_REDUCE if box == "0,0,1,1" else 0
    w, h, t, path = sheets[sheet]
    while True:
        tile_list, size = tiles_for_crop(w, h, t, reduce, *(float(v) for v in box.split(",")))
        polite.tile_limit(len(tile_list), f"Geolab {sheet}")
        with tempfile.TemporaryDirectory(prefix="geolab_tiles_") as tdir:
            files = []
            try:
                for idx, (rel, tx, ty) in enumerate(tile_list):
                    data = download(base + path + rel)
                    if jpeg_dimensions(data) is None:
                        raise ValueError(f"corrupt tile {rel}")
                    p = os.path.join(tdir, f"t_{idx}.jpg")
                    with open(p, "wb") as f:
                        f.write(data)
                    files.append((p, tx, ty))
                assemble_tiles_magick(files, size, out_path)
                break
            except (ValueError, urllib.error.HTTPError) as e:
                if reduce >= len(levels(w, h, t)) - 1 or (isinstance(e, urllib.error.HTTPError) and e.code != 404):
                    raise
                print(
                    f"Tile {rel} (reduce {reduce}) failed ({type(e).__name__}) – retrying at reduce {reduce + 1} "
                    "(half resolution).",
                    file=sys.stderr,
                )
                reduce += 1
    if reduce:
        print(f"Export uses reduce {reduce} (1/{2 ** reduce} of full resolution).")
    print(f"{out_path} {size[0]}×{size[1]}")
    print("Citation: " + citation(series, sheet))


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if not a or a[0] in ("-h", "--help"):
        print(__doc__.strip())
        if not a:
            sys.exit(2)
        return
    if len(a) < 2 or a[0] not in ("sheets", "index", "export") or a[1] not in SERIES:
        sys.exit(__doc__.strip())
    cmd, series = a[0], a[1]
    base, idx_url, sheets = parse_series(download(f"{WEB}/stare-mapy/{series}").decode("utf-8", "replace"))
    if cmd == "sheets":
        for k, (w, h, _, _) in sheets.items():
            print(f"{k}  {w}×{h}")
        print(f"{len(sheets)} sheets, {SERIES[series]}")
    elif cmd == "index":
        if not idx_url or len(a) < 3:
            sys.exit("index: missing output file (or this series has no sheet index)")
        mg = magick()
        data = download(WEB + idx_url)
        os.makedirs(os.path.dirname(os.path.abspath(a[2])), exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".img", delete=False) as tf:
            tf.write(data)
            tmp_p = tf.name
        try:
            subprocess.run([mg, tmp_p, "-quality", "90", a[2]], check=True)
        finally:
            try:
                os.remove(tmp_p)
            except OSError:
                pass
        print(a[2])
    else:
        export(series, base, sheets, a[2:])


if __name__ == "__main__":
    main()

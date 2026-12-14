#!/usr/bin/env python3
"""Crop a record out of a downloaded page image (from any portal).

Usage:
  crop.py <image.jpg> <key> [x0,y0,x1,y1] [--contrast]
      x0..y1 = the record's area as fractions of the page width and height (0..1); without them the whole page is used.
      Saves sources/<key>.jpg (full resolution) and crops/<key>.jpg (scaled down to max. 1800 px for the website).
      --contrast = faded record: greyscale, paper whitened and ink darkened (in both sources/ and crops/).
  crop.py <image.jpg> <key1>:x0,y0,x1,y1 [<key2>:x0,y0,x1,y1 ...] [--contrast]
      multiple crops from a single page in one call (same full resolution as cropping one by one).
  crop.py --batch <file.txt> [--contrast]
      batch across multiple pages: each line = arguments of one call (`<image> <key> [x0,y0,x1,y1] [--contrast]`
      or `<image> <key>:x0,y0,x1,y1 ...`); blank lines and lines starting with # are skipped.
      All areas and keys are validated first – on any error, nothing is saved.

Crop generously: the whole record including column headers, margin notes and signatures.
Needs ImageMagick (`magick`, or `convert` of ImageMagick 6).
"""
import glob
import os
import re
import shlex
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_RE = re.compile(r"[A-Za-z0-9._-]+")
# Faded images: the brightest 35 % of pixels (paper) go to white, the darkest 2 % to black. It follows the brightness
# distribution, so it also works next to dark printed lines (a fixed -level would barely change the ink there).
CONTRAST = ["-colorspace", "Gray", "-contrast-stretch", "2%x35%"]


def magick():
    """Path to ImageMagick; if it is missing, stop right away (before any download) with a clear message."""
    m = (shutil.which("magick") or next(iter(sorted(glob.glob(r"C:\Program Files\ImageMagick*\magick.exe"))), None)
         or (os.name != "nt" and shutil.which("convert")))   # ImageMagick 6 has no magick; on Windows convert.exe is another program
    if not m:
        sys.exit("ImageMagick is missing (command magick). Install it (macOS: brew install imagemagick, "
                 "Windows: winget install ImageMagick.ImageMagick and restart Claude Code) and run the tool again.")
    return m


def parse_area(text):
    """'x0,y0,x1,y1' -> 4-tuple of fractions; pixels or reversed coordinates exit with a clear message."""
    try:
        x0, y0, x1, y1 = (float(v) for v in text.split(","))
    except ValueError:
        sys.exit(f"Area {text} must be four numbers x0,y0,x1,y1 (fractions 0..1, decimal point).")
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):   # with pixels ImageMagick would only warn and save the whole page
        sys.exit(f"Area {text} must be fractions 0..1 (x0 < x1, y0 < y1), not pixels – "
                 "e.g. 0.1,0.25,0.9,0.6 = from 10 % to 90 % of the width and from 25 % to 60 % of the height.")
    return x0, y0, x1, y1


def parse_args(args, contrast=False):
    """Parse arguments of one invocation (without --batch) -> list of (image, key, area|None, contrast)."""
    contrast = contrast or "--contrast" in args
    args = [a for a in args if a != "--contrast"]
    if len(args) < 2 or args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    src = args[0]
    if ":" in args[1]:   # multiple crops from one page: key1:x0,y0,x1,y1 ...
        tasks = []
        for a in args[1:]:
            key, sep, area_str = a.partition(":")
            if not sep or not key:
                sys.exit(f"In a multi-crop call each area must have the form key:x0,y0,x1,y1, not {a}")
            tasks.append((src, key, parse_area(area_str), contrast))
        return tasks
    if len(args) > 3:
        sys.exit(f"Too many arguments ({' '.join(args[2:])}) – pass multiple areas as key:x0,y0,x1,y1.")
    return [(src, args[1], parse_area(args[2]) if len(args) > 2 else None, contrast)]


def load_batch(path, contrast=False):
    """Read a batch file -> list of crop tasks; each line has the same syntax as one tool call."""
    tasks = []
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                tasks += parse_args(shlex.split(line), contrast)
    if not tasks:
        sys.exit(f"Batch file {path} contains no crops.")
    return tasks


def validate_tasks(tasks):
    """Pre-flight validation before any write: valid keys, existing sources, no duplicate keys, no self-overwrite."""
    for _, key, _, _ in tasks:
        if not KEY_RE.fullmatch(key) or key in (".", ".."):
            sys.exit(f"Invalid key {key!r} – only characters A-Z, a-z, 0-9, ., _, - are allowed (no path). Nothing saved.")
    keys = [t[1] for t in tasks]
    dups = sorted({k for k in keys if keys.count(k) > 1})
    if dups:
        sys.exit(f"Key {', '.join(dups)} appears multiple times in the batch – the second crop would overwrite the first. Nothing saved.")
    for src, key, _, _ in tasks:
        full = os.path.join(ROOT, "sources", key + ".jpg")
        small = os.path.join(ROOT, "crops", key + ".jpg")
        if os.path.abspath(src) in (os.path.abspath(full), os.path.abspath(small)):   # 0.11.1: refuse self-overwrite
            sys.exit(f"Source {src} is also an output path – cropping would overwrite its own input. "
                     "Crop from the full downloaded scan (work/...), or copy the file to work/ first.")
        if not os.path.exists(src) and not os.path.exists(src.rsplit("[", 1)[0]):   # `file.pdf[2]` = page
            sys.exit(f"Image {src} does not exist (key {key}). Nothing saved.")


def crop_one(MAGICK, src, key, area, contrast, dims=None):
    """Save one crop: sources/<key>.jpg (full resolution) and crops/<key>.jpg (max. 1800 px)."""
    full = os.path.join(ROOT, "sources", key + ".jpg")
    small = os.path.join(ROOT, "crops", key + ".jpg")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    os.makedirs(os.path.dirname(small), exist_ok=True)
    cmd = [MAGICK, src, "-auto-orient"]   # phone photos: rotate by EXIF (+profile then strips EXIF incl. GPS, ICC profile stays)
    if area:
        x0, y0, x1, y1 = area
        if dims is None or src not in dims:
            w_h = subprocess.run([MAGICK, src + "[0]", "-auto-orient", "-format", "%w %h", "info:"],
                                 capture_output=True, text=True, check=True).stdout.split()
            dims = dims if dims is not None else {}
            dims[src] = tuple(int(v) for v in w_h)
        w, h = dims[src]
        cmd += ["-crop", f"{round((x1 - x0) * w)}x{round((y1 - y0) * h)}+{round(x0 * w)}+{round(y0 * h)}", "+repage"]
    if contrast:
        cmd += CONTRAST
    subprocess.run(cmd + ["+profile", "!icc,*", "+set", "comment", "-quality", "90", full], check=True)
    subprocess.run([MAGICK, full, "-resize", "1800x1800>", "-quality", "85", small], check=True)
    print("saved:", full, "and", small, "(contrast raised – mention it in the transcript)" if contrast else "")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if "--batch" in argv:
        i = argv.index("--batch")
        if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
            sys.exit("--batch needs a file with lines `<image> <key> [x0,y0,x1,y1]`.")
        tasks = load_batch(argv[i + 1], contrast="--contrast" in argv)
    else:
        tasks = parse_args(argv)
    MAGICK = magick()
    validate_tasks(tasks)
    dims = {}
    for src, key, area, contrast in tasks:
        crop_one(MAGICK, src, key, area, contrast, dims)
    if len(tasks) > 1:
        print(f"done: {len(tasks)} crops")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows even without -X utf8
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    main()

#!/usr/bin/env python3
"""Verify a reading (e.g. after a helper): the record's area split into two halves of 1900 px each.

Usage: verify.py <image.jpg> x0,y0,x1,y1 <prefix> [v] [--contrast]  (v = split horizontally; --contrast = faded record)
Writes <prefix>_0.jpg and <prefix>_1.jpg (e.g. prefix work/verify/baptism_jan).
"""
import glob
import os
import shutil
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def magick():
    """Return ImageMagick binary path or exit with an installation hint."""
    m = (
        shutil.which("magick")
        or next(iter(sorted(glob.glob(r"C:\Program Files\ImageMagick*\magick.exe"))), None)
        or (os.name != "nt" and shutil.which("convert"))
    )
    if not m:
        sys.exit(
            "ImageMagick is missing (command magick). Install it (macOS: brew install imagemagick, "
            "Windows: winget install ImageMagick.ImageMagick and restart Claude Code) and run the tool again."
        )
    return m


def parse_box(box):
    """Parse `x0,y0,x1,y1` fractions in `0..1` with `x0 < x1` and `y0 < y1`."""
    try:
        vals = [float(v) for v in box.split(",")]
    except ValueError:
        sys.exit(f"Area {box} must contain 4 numbers (x0,y0,x1,y1) in 0..1.")
    if len(vals) != 4:
        sys.exit(f"Area {box} must contain 4 numbers (x0,y0,x1,y1) in 0..1.")
    x0, y0, x1, y1 = vals
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        sys.exit(f"Area {box} must be fractions 0..1 (x0 < x1, y0 < y1), not pixels.")
    return x0, y0, x1, y1


def verify_crop(image_path, box, prefix, mode="h", contrast=False, magick_bin=None):
    """Split `image_path` region `box` into two overlapping 1900px halves (`<prefix>_0.jpg`, `<prefix>_1.jpg`)."""
    x0, y0, x1, y1 = parse_box(box)
    if mode not in ("h", "v"):
        sys.exit(f"Unknown split mode {mode!r} (expected 'h' or 'v').")
    mb = magick_bin or magick()
    dim_res = subprocess.run([mb, image_path + "[0]", "-format", "%w %h", "info:"], capture_output=True, text=True, check=True)
    w, h = map(int, dim_res.stdout.split())
    if mode == "v":
        ym = (y0 + y1) / 2
        parts = [(x0, y0, x1, min(1.0, ym + 0.02)), (x0, max(0.0, ym - 0.02), x1, y1)]
    else:
        xm = (x0 + x1) / 2
        parts = [(x0, y0, min(1.0, xm + 0.02), y1), (max(0.0, xm - 0.02), y0, x1, y1)]

    os.makedirs(os.path.dirname(os.path.abspath(prefix)), exist_ok=True)
    outputs = []
    for i, (a, b, c, d) in enumerate(parts):
        out = f"{prefix}_{i}.jpg"
        cmd = [
            mb,
            image_path,
            "-crop",
            f"{(c - a) * w:.0f}x{(d - b) * h:.0f}+{a * w:.0f}+{b * h:.0f}",
            "+repage",
            *(["-colorspace", "Gray", "-contrast-stretch", "2%x35%"] if contrast else []),
            "-resize",
            "1900x",
            out,
        ]
        subprocess.run(cmd, check=True)
        print(out)
        outputs.append(out)
    return outputs


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    contrast = "--contrast" in argv
    args = [a for a in argv if a != "--contrast"]
    if len(args) < 3:
        sys.exit(__doc__.strip())
    img, box, pre = args[0:3]
    mode = args[3] if len(args) > 3 else "h"
    verify_crop(img, box, pre, mode=mode, contrast=contrast)
    return 0


if __name__ == "__main__":
    sys.exit(main())

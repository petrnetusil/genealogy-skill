"""Checks crops (`crops/*.jpg`) for tiny images and leftover browser UI / Zoomify minimap borders."""
import json
import os
import subprocess
import sys

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

import data_io  # noqa: E402
import frame  # noqa: E402

ROOT = os.path.abspath(os.path.join(_TOOLS_DIR, ".."))
WORK = os.path.join(ROOT, "work")
CROPS = os.path.join(ROOT, "crops")
_DEFAULT_CACHE = os.path.join(WORK, ".cache_crops.json")
CACHE = _DEFAULT_CACHE
SKIP_PREFIXES = ("map_", "photo_", "sig_", "doc_")


def _cache_path():
    return os.path.join(WORK, ".cache_crops.json") if CACHE == _DEFAULT_CACHE else CACHE


def _measure_batch(paths):
    """Measure dimensions and border/center brightness for a batch of image paths via ImageMagick."""
    if not paths:
        return {}
    magick_bin = frame.magick()
    # Use `magick <paths> -ping -format ... info:` which works with both ImageMagick 7 `magick` and IM6 `convert`.
    info = subprocess.check_output(
        [magick_bin, *(p + "[0]" for p in paths), "-ping", "-format", "%w\t%h\n", "info:"],
        text=True, timeout=60,
    ).splitlines()
    # Left 140 px strip (wide browser sidebar / minimap), top-left 60x50 corner (UI chrome), and center 50%x50%
    left140 = subprocess.check_output(
        [magick_bin, *paths, "-crop", "140x99999+0+0", "+repage", "-colorspace", "Gray", "-format", "%[fx:mean]\n", "info:"],
        text=True, timeout=60,
    ).splitlines()
    tl60 = subprocess.check_output(
        [magick_bin, *paths, "-crop", "60x50+0+0", "+repage", "-colorspace", "Gray", "-format", "%[fx:mean]\n", "info:"],
        text=True, timeout=60,
    ).splitlines()
    cent = subprocess.check_output(
        [magick_bin, *paths, "-gravity", "Center", "-crop", "50%x50%+0+0", "+repage", "-colorspace", "Gray", "-format", "%[fx:mean]\n", "info:"],
        text=True, timeout=60,
    ).splitlines()
    result = {}
    for p, line, l140, tl, c in zip(paths, info, left140, tl60, cent):
        w, h = line.split("\t")
        result[p] = (int(w), int(h), float(l140), float(tl), float(c))
    return result


def check_metrics(name, w, h, l140, tl, c):
    """Evaluate measured metrics for one crop; returns a warning string or None."""
    if w < 400 or h < 60:
        return f"crops/{name}: suspiciously small crop ({w}×{h} px) – check legibility and completeness"
    # Full-page browser screenshot (w >= 1100, h >= 900) on light paper (c > 0.45) with dark UI/minimap at left and top-left
    if w >= 1100 and h >= 900 and c > 0.45 and l140 < 0.11 and tl < 0.09:
        return (
            f"crops/{name}: dark left/top border ({w}×{h}, left strip={l140:.2f}, corner={tl:.2f}, center={c:.2f}) – "
            "check the image for a leftover browser minimap or black scan border"
        )
    return None


def check_image(path):
    """Deterministic one-off check of a single image file (useful in tests)."""
    w, h, l140, tl, c = _measure_batch([path])[path]
    return check_metrics(os.path.basename(path), w, h, l140, tl, c)


def _is_valid_image(path):
    try:
        if os.path.getsize(path) < 64:
            return False
        with open(path, "rb") as f:
            return f.read(2) in (b"\xff\xd8", b"\x89P")
    except OSError:
        return False


def check():
    """Return `(errors, warnings)` for all record crops in `crops/*.jpg`, using `work/.cache_crops.json`."""
    if not os.path.isdir(CROPS):
        return [], []
    cache_file = _cache_path()
    try:
        if os.path.exists(cache_file):
            with open(cache_file, encoding="utf-8") as f:
                cache = json.load(f)
        else:
            cache = {}
    except Exception:
        cache = {}

    files = sorted(
        fn for fn in os.listdir(CROPS)
        if fn.endswith(".jpg") and not fn.startswith(SKIP_PREFIXES)
        and _is_valid_image(os.path.join(CROPS, fn))
    )
    to_measure = []
    new_cache = {}
    for fn in files:
        p = os.path.join(CROPS, fn)
        st = os.stat(p)
        key = f"{st.st_size}:{int(st.st_mtime_ns)}"
        if fn in cache and cache[fn].get("k") == key:
            new_cache[fn] = cache[fn]
        else:
            to_measure.append((fn, p, key))

    if to_measure:
        for i in range(0, len(to_measure), 150):
            batch = to_measure[i:i + 150]
            m = _measure_batch([x[1] for x in batch])
            for fn, p, key in batch:
                w, h, l140, tl, c = m[p]
                new_cache[fn] = {"k": key, "w": w, "h": h, "l140": l140, "tl": tl, "c": c}
        data_io.atomic_write_json(cache_file, new_cache, ensure_ascii=False, indent=None, trailing_newline=False, lock=True)

    warnings = []
    for fn in files:
        d = new_cache[fn]
        msg = check_metrics(fn, d["w"], d["h"], d["l140"], d["tl"], d["c"])
        if msg:
            warnings.append(msg)
    return [], warnings

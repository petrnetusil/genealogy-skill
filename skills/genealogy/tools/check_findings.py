#!/usr/bin/env python3
"""Deterministic zero-LLM validator for helper findings (`work/helpers/<name>/findings.md`).

Usage (from the project root):
  python3 -I tools/check_findings.py work/helpers/helper_r1/findings.md
  python3 -I tools/check_findings.py work/helpers/helper_r1
  python3 -I tools/check_findings.py helper_r1
  python3 -I tools/check_findings.py <path> [--no-magick] [--strict]

Checks without an LLM:
  1. Presence and non-emptiness of required sections (`Control entry`, `Image status`).
  2. Validity of crop coordinates (`0 <= x0 < x1 <= 1`, `0 <= y0 < y1 <= 1`).
  3. Existence of all referenced local images.
  4. Image headers, minimum dimensions (400x60 px), match against any declared `WxH` dimensions,
     and border/minimap check via `crop_checks.py` (when ImageMagick is available).

Exits with code 0 on success, 1 on input or validation error.
"""
import argparse
import os
import re
import shutil
import struct
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import crop_checks as cc  # noqa: E402
import data_io as dio  # noqa: E402

_HDR_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.M)
_IMG_MD_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)|\[[^\]]*\]\(([^)\s]+\.(?:jpe?g|png|webp|tiff?))\)")
_IMG_CODE_RE = re.compile(r"`([^`\s]+\.(?:jpe?g|png|webp|tiff?))`", re.I)
_IMG_BARE_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])((?:work|crops|sources|images|scans)/[^\s,;)\]`\"']+\.(?:jpe?g|png|webp|tiff?))",
    re.I,
)
_DECLARED_DIM_RE = re.compile(r"(\d{3,5})\s*[×x]\s*(\d{3,5})")
_BRACE_RE = re.compile(r"\{([^{}]+)\}")
_SLASH_PAIR_RE = re.compile(r"(_\d+)/(\d+)(\.[A-Za-z0-9]+)$")


def resolve_findings_path(arg, root_dir=None):
    """Resolve `findings.md` from a helper folder name, directory path, or direct file path."""
    root_dir = root_dir or dio.ROOT
    candidates = [arg]
    if not os.path.isabs(arg):
        candidates.append(os.path.join(root_dir, arg))
        candidates.append(os.path.join(root_dir, "work", "helpers", arg))
    for cand in candidates:
        if os.path.isfile(cand):
            return os.path.abspath(cand)
        if os.path.isdir(cand):
            sub = os.path.join(cand, "findings.md")
            if os.path.isfile(sub):
                return os.path.abspath(sub)
    return os.path.abspath(arg if os.path.isabs(arg) else os.path.join(root_dir, arg))


def split_sections(text):
    """Parse Markdown into a list of `(level, heading, body)` tuples."""
    matches = list(_HDR_RE.finditer(text))
    sections = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        sections.append((len(m.group(1)), m.group(2).strip(), text[start:end].strip()))
    return sections


def _expand_braces(path_str):
    m = _BRACE_RE.search(path_str)
    if m:
        parts = [c.strip() for c in m.group(1).split(",") if c.strip()]
        out = []
        for c in parts:
            expanded = path_str[: m.start()] + c + path_str[m.end():]
            out.extend(_expand_braces(expanded))
        return out
    m2 = _SLASH_PAIR_RE.search(path_str)
    if m2:
        prefix = path_str[: m2.start()]
        return [f"{prefix}{m2.group(1)}{m2.group(3)}", f"{prefix}_{m2.group(2)}{m2.group(3)}"]
    return [path_str]


def extract_local_images(text):
    """Return list of `(line_no, raw_path, line_text)` for local image references in Markdown."""
    out = []
    seen = set()
    for line_no, line in enumerate(text.splitlines(), 1):
        candidates = []
        for m in _IMG_MD_RE.finditer(line):
            candidates.append(m.group(1) or m.group(2))
        for m in _IMG_CODE_RE.finditer(line):
            candidates.append(m.group(1))
        for m in _IMG_BARE_RE.finditer(line):
            candidates.append(m.group(1))
        for raw in candidates:
            if not raw or raw.startswith(("http://", "https://")) or "<" in raw or ">" in raw or "*" in raw:
                continue
            if not re.search(r"\.(?:jpe?g|png|webp|tiff?)$", raw, re.I):
                continue
            for exp in _expand_braces(raw):
                key = (line_no, exp)
                if key not in seen:
                    seen.add(key)
                    out.append((line_no, exp, line))
    return out


def _parse_num_list(s):
    """Parse a list of numbers separated by commas, semicolons, or whitespace."""
    if ";" in s:
        parts = [p.strip().replace(",", ".") for p in s.split(";") if p.strip()]
    else:
        parts = [p.strip() for p in re.split(r"[\s,;]+", s.strip()) if p.strip()]
    return [float(p) for p in parts]


def extract_coordinates(text):
    """Find crop coordinates in text and return `(line_no, raw_expr, [numbers] | None)`."""
    out = []
    for line_no, line in enumerate(text.splitlines(), 1):
        # Ignore command templates, header placeholders (x0, y0, x1, y1), and angle-bracket placeholders
        if re.search(r"x0\s*,\s*y0\s*,\s*x1\s*,\s*y1", line, re.I) or "<" in line:
            continue
        # 1. Explicit x0=..., y0=..., x1=..., y1=...
        if re.search(r"\bx0\s*=", line, re.I):
            kv_vals = {}
            for m in re.finditer(r"\b([xy][01])\s*=\s*(-?\d+(?:[.,]\d+)?)", line, re.I):
                kv_vals[m.group(1).lower()] = float(m.group(2).replace(",", "."))
            if len(kv_vals) == 4 and all(k in kv_vals for k in ("x0", "y0", "x1", "y1")):
                out.append((line_no, line.strip(), [kv_vals["x0"], kv_vals["y0"], kv_vals["x1"], kv_vals["y1"]]))
                continue
            out.append((line_no, line.strip(), None))
            continue

        # 2. Lines mentioning coordinates / coords / boxes
        low = line.lower()
        if "coord" in low or "boxes" in low:
            m_br = re.search(r"\[\s*(-?\d+(?:[.,]\d+)?(?:\s*[,;]\s*-?\d+(?:[.,]\d+)?)+)\s*\]", line)
            m_seq = re.search(
                r"(-?\d+(?:[.,]\d+)?\s*(?:;|,)\s*-?\d+(?:[.,]\d+)?(?:\s*(?:;|,)\s*-?\d+(?:[.,]\d+)?){1,3})",
                line,
            )
            expr = m_br.group(1) if m_br else (m_seq.group(1) if m_seq else None)
            if expr:
                try:
                    nums = _parse_num_list(expr)
                    out.append((line_no, expr, nums))
                except ValueError:
                    out.append((line_no, line.strip(), None))
            elif ":" in line and re.search(r"coord|boxes", line.split(":", 1)[0], re.I):
                out.append((line_no, line.strip(), None))
    return out


def read_image_dimensions(path):
    """Read `(w, h, format)` from PNG/JPEG/WEBP headers in pure Python (no subprocess)."""
    with open(path, "rb") as f:
        head = f.read(32)
        if len(head) < 16:
            return None
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            w, h = struct.unpack(">II", head[16:24])
            return w, h, "PNG"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            chunk = head[12:16]
            if chunk == b"VP8 " and len(head) >= 30:
                w = struct.unpack("<H", head[26:28])[0] & 0x3FFF
                h = struct.unpack("<H", head[28:30])[0] & 0x3FFF
                return w, h, "WEBP"
            if chunk == b"VP8L" and len(head) >= 25:
                b0, b1, b2, b3 = head[21:25]
                bits = b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1, "WEBP"
        if head[:2] == b"\xff\xd8":
            f.seek(2)
            while True:
                marker_bytes = f.read(2)
                if len(marker_bytes) < 2:
                    break
                while marker_bytes[0] != 0xFF:
                    marker_bytes = marker_bytes[1:] + f.read(1)
                    if len(marker_bytes) < 2:
                        return None
                while marker_bytes[1] == 0xFF:
                    b = f.read(1)
                    if not b:
                        return None
                    marker_bytes = b"\xff" + b
                marker = marker_bytes[1]
                if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                    continue
                seg_len_b = f.read(2)
                if len(seg_len_b) < 2:
                    break
                seg_len = struct.unpack(">H", seg_len_b)[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    sof = f.read(5)
                    if len(sof) == 5:
                        h, w = struct.unpack(">HH", sof[1:5])
                        return w, h, "JPEG"
                    break
                if seg_len < 2:
                    break
                f.seek(seg_len - 2, os.SEEK_CUR)
    return None


def _resolve_image(raw, findings_dir, root_dir):
    candidates = []
    if os.path.isabs(raw):
        candidates.append(raw)
    else:
        candidates.append(os.path.join(findings_dir, raw))
        candidates.append(os.path.join(os.path.dirname(findings_dir), raw))
        candidates.append(os.path.join(root_dir, raw))
    for cand in candidates:
        if os.path.exists(cand):
            return os.path.abspath(cand)
    return None


def _has_magick():
    return bool(shutil.which("magick") or (os.name != "nt" and shutil.which("convert")))


def check_findings(path, root_dir=None, use_magick=True):
    """Validate `findings.md` and return `{"path", "errors", "warnings", "stats"}`."""
    root_dir = root_dir or dio.ROOT
    findings_path = resolve_findings_path(path, root_dir=root_dir)
    errors = []
    warnings = []

    if not os.path.isfile(findings_path):
        return {
            "path": findings_path,
            "errors": [f"File does not exist: {findings_path}"],
            "warnings": [],
            "stats": {},
        }

    with open(findings_path, encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    if not text.strip():
        return {
            "path": findings_path,
            "errors": [f"File is empty: {findings_path}"],
            "warnings": [],
            "stats": {},
        }

    findings_dir = os.path.dirname(findings_path)
    sections = split_sections(text)

    # 1. Required sections: Control entry, Image status
    find_section = lambda pattern: [
        (heading, body) for _lvl, heading, body in sections if re.search(pattern, dio.strip_diacritics(heading), re.I)
    ]

    ctrl = find_section(r"control\s+(?:entry|record)")
    if not ctrl:
        errors.append("Missing required section `## Control entry`")
    else:
        heading, body = ctrl[0]
        content = f"{heading}\n{body}".strip()
        if not body.strip() or body.strip().startswith("<"):
            errors.append("Section `Control entry` is empty or contains only a template placeholder")
        elif re.search(r"\bnot\s+found\b|\bunfound\b", content, re.I):
            errors.append("Control entry is marked as not found – negative findings are invalid without it")

    img_status = find_section(r"image\s+status")
    if not img_status:
        errors.append("Missing required section `## Image status`")
    else:
        _heading, body = img_status[0]
        if not body.strip() or not re.search(r"\d", body):
            errors.append("Section `Image status` contains no image entries")

    # 2. Coordinate validity
    coords = extract_coordinates(text)
    valid_coords = 0
    for line_no, raw_expr, nums in coords:
        if nums is None or len(nums) != 4:
            errors.append(f"line {line_no}: invalid crop coordinate format (`{raw_expr}`) – expected 4 numbers x0,y0,x1,y1")
            continue
        x0, y0, x1, y1 = nums
        if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
            errors.append(
                f"line {line_no}: coordinates out of range or inverted ({x0}, {y0}, {x1}, {y1}) – must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1"
            )
            continue
        valid_coords += 1
        tight = [side for side, cond in (("left", x0 < 0.005), ("top", y0 < 0.005), ("right", x1 > 0.995), ("bottom", y1 > 0.995)) if cond]
        if tight:
            warnings.append(f"line {line_no}: coordinates ({x0}, {y0}, {x1}, {y1}) are very close to the edge ({', '.join(tight)})")

    # 3. Local image existence + 4. Dimensions and header checks
    images = extract_local_images(text)
    existing_paths = []
    for line_no, raw_path, line_txt in images:
        resolved = _resolve_image(raw_path, findings_dir, root_dir)
        if not resolved:
            errors.append(f"line {line_no}: referenced local image does not exist: `{raw_path}`")
            continue
        existing_paths.append((line_no, raw_path, resolved, line_txt))
        try:
            size = os.path.getsize(resolved)
        except OSError as e:
            errors.append(f"line {line_no}: cannot read `{raw_path}`: {e}")
            continue
        if size < 64:
            errors.append(f"line {line_no}: corrupted or empty image `{raw_path}` ({size} B)")
            continue
        dim_info = read_image_dimensions(resolved)
        if not dim_info:
            errors.append(f"line {line_no}: invalid image header `{raw_path}` (expected JPEG/PNG/WEBP)")
            continue
        w, h, _fmt = dim_info
        if w < 400 or h < 60:
            errors.append(f"line {line_no}: suspiciously small image/crop `{raw_path}` ({w}×{h} px, minimum 400×60 px)")
        m_dim = _DECLARED_DIM_RE.search(line_txt)
        if m_dim:
            dw, dh = int(m_dim.group(1)), int(m_dim.group(2))
            if (dw, dh) != (w, h):
                errors.append(f"line {line_no}: dimension mismatch for `{raw_path}` – declared {dw}×{dh}, actual {w}×{h}")

    # Deeper border/minimap check via ImageMagick (`crop_checks.py`), if available
    if use_magick and existing_paths and _has_magick():
        to_check = []
        line_map = {}
        for line_no, raw_path, resolved, _txt in existing_paths:
            base = os.path.basename(resolved).lower()
            if "_preview" in base or base.startswith("map_"):
                continue
            to_check.append(resolved)
            line_map[resolved] = (line_no, raw_path)
        unique = list(dict.fromkeys(to_check))
        if unique:
            try:
                metrics = cc._measure_batch(unique)
                for res_path, (w, h, l140, tl, c) in metrics.items():
                    line_no, raw_path = line_map[res_path]
                    msg = cc.check_metrics(os.path.basename(res_path), w, h, l140, tl, c)
                    if msg:
                        errors.append(f"line {line_no}: `{raw_path}` – {msg}")
            except Exception as e:
                warnings.append(f"Border check via ImageMagick failed: {e}")

    return {
        "path": findings_path,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "sections": len(sections),
            "coords_total": len(coords),
            "coords_valid": valid_coords,
            "images_total": len(images),
            "images_existing": len(existing_paths),
        },
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Zero-LLM validator for helper findings.md")
    ap.add_argument("path", help="path to findings.md, helper folder, or helper name under work/helpers/")
    ap.add_argument("--no-magick", action="store_true", help="skip ImageMagick border/minimap check")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args(argv)

    res = check_findings(args.path, use_magick=not args.no_magick)
    errors = list(res["errors"])
    warnings = list(res["warnings"])
    if args.strict and warnings:
        errors.extend(f"[strict] {w}" for w in warnings)
        warnings = []

    st = res["stats"]
    if errors:
        print(f"VALIDATION ERROR {res['path']} ({len(errors)} errors, {len(warnings)} warnings):")
        for err in errors:
            print(f"  ✘ {err}")
        for w in warnings:
            print(f"  ! {w}")
        return 1

    print(
        f"OK: {res['path']} "
        f"(coords {st.get('coords_valid', 0)}/{st.get('coords_total', 0)}, "
        f"images {st.get('images_existing', 0)}/{st.get('images_total', 0)}, "
        f"warnings {len(warnings)})"
    )
    for w in warnings:
        print(f"  ! {w}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

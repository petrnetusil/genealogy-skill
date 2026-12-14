#!/usr/bin/env python3
"""Shared cache of archive images – every image (scan, tile) is downloaded from the archive only once.

It is filled by the brake tools/polite.py: every image downloaded through the brake (tools, your own scripts, helpers)
is stored by its URL and next time taken from disk without asking the archive. Before storing, only the parts of the
URL that do not change the content are removed (;jsessionid=, PHPSESSID, cache busters like _=1793… or &1793…, utm_…);
unknown parameters stay – better to download again than to return someone else's image. Only a successful response
that really is a whole image is stored: the length from the server matches and the file has an end marker (an
interrupted download is not stored, a truncated stored image is deleted and downloaded again). Porta fontium and
eBadatelna make crops and previews from the stored whole image without the network.

The cache is shared by all projects on the computer: ~/.cache/genealogy_images/ (Windows
%LOCALAPPDATA%\\genealogy_images); the variable GENEALOGY_IMAGES sets another folder. At most 5 GB
(GENEALOGY_IMAGES_GB); the least recently used files are deleted automatically. The whole folder can be deleted at
any time, the tools will download the images again.

Usage (from the project root):
  cache.py status                     -> how much space it takes and how many archive downloads it saved
                                         (details in polite.py status)
  cache.py save <file.json> [output.jpg] [--preview preview.jpg]
                                      -> store an image from the eBadatelna, FamilySearch, ZA Opava or AHMP viewer
                                         (result of the browser snippet in reference/portals.md or
                                         reference/countries/czech-republic.md); then deletes the .json file
  cache.py find <image URL> [--preview preview.jpg]
                                      -> path of the stored image from eBadatelna (/d/… or /a/…), FamilySearch
                                         ($dist URL or /ark:/61903/3:1:…), ZA Opava or AHMP (URL
                                         showZoomifySeparate…myImageUuid=…), otherwise exit code 1; also prints the size
                                         (a found image counts as one browser opening saved)
  cache.py from-chrome "<showZoomifySeparate URL>" <Z.imagePath> <width>x<height> [output.jpg] [--full] [--preview preview.jpg]
                                      -> ZA Opava, AHMP: assemble a scan from Zoomify tiles already loaded into the
                                         Chrome (Edge, Brave, Chromium) disk cache and store it; zero requests to the
                                         archive. Half resolution by default (enough for reading), full resolution with --full
  --preview preview.jpg               -> also a 1600 px wide preview right away (to read the page, without network)

The JSON file for `save` holds {"url": <image URL in the viewer>, "data": "data:image/…;base64,…", "w": <width>,
"h": <height>} and optionally "missing" (tiles the browser did not load); Playwright may store it as a JSON string.

Only what would otherwise really go to the archive again is counted: for tools behind the brake every image returned
from disk, for eBadatelna a hit with `find` (not crops and previews from ebadatelna.py, those would be made from disk
even without the cache).
"""
import base64
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = os.environ.get("GENEALOGY_IMAGES") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache"), "genealogy_images")
LIMIT = float(os.environ.get("GENEALOGY_IMAGES_GB") or 5) * 1024 ** 3
EXTENSIONS = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"), (b"GIF8", ".gif"), (b"II*\x00", ".tif"),
              (b"MM\x00*", ".tif"), (b"\x00\x00\x00\x0cjP  ", ".jp2"), (b"\xffO\xffQ", ".j2k"))


def path_for(key):
    """File in the cache; the key is a relative path with "/"."""
    return os.path.join(ROOT, *key.split("/"))


def extension(data):
    """Extension from the first bytes; None = not an image (error page, "blocked" page …)."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return next((p for z, p in EXTENSIONS if data.startswith(z)), None)


def _complete(head, tail, size):
    """Does the image have an end? An interrupted download has the header too, it just lacks the bottom of the image."""
    p = extension(head)
    if p in (".jpg", ".jp2", ".j2k"):   # end marker FF D9 (padding may follow); it cannot appear inside the data
        return b"\xff\xd9" in tail
    if p == ".png":
        return b"IEND" in tail[-64:]
    if p == ".gif":
        return tail.rstrip(b"\x00")[-1:] == b";"
    if p == ".webp":
        return int.from_bytes(head[4:8], "little") + 8 <= size
    return p is not None   # TIFF has no end marker – only the length from the server guards it


def is_complete(data, length=None):
    """Complete image: matches the length from the server (Content-Length), if any, and has an end marker."""
    if length is not None and len(data) != length:
        return False
    return _complete(data[:16], data[-1024:], len(data))


def is_complete_file(path):
    """The same for a stored file (reads only the beginning and the end)."""
    try:
        n = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(16)
            f.seek(max(0, n - 1024))
            return _complete(head, f.read(), n)
    except OSError:
        return False


# --- images by URL (stored by the brake polite.py) ------------------------------------------------------------------
def url_key(url):
    """Key by URL without the parts that do not change the content. Unknown parameters stay."""
    u = urlsplit(url)
    path = re.sub(r";jsessionid=[^/?#;]*", "", u.path, flags=re.I)
    q = []
    for k, v in parse_qsl(u.query, keep_blank_values=True):
        kl = k.lower()
        if kl in ("jsessionid", "phpsessid") or kl.startswith("utm_"):
            continue
        if (kl == "_" and v.isdigit()) or (not v and re.fullmatch(r"\d{10,}", k)):   # cache buster
            continue
        q.append((k, v))
    host = (u.hostname or "").lower()
    port = f":{u.port}" if u.port and u.port not in (80, 443) else ""   # http and https = the same image
    norm = f"{host}{port}{path}?{urlencode(sorted(q))}"
    h = hashlib.sha1(norm.encode()).hexdigest()
    return f"web/{host}/{h[:2]}/{h}"


def find_url(url):
    """Stored image for the URL, or None."""
    k = path_for(url_key(url))
    for _, p in EXTENSIONS + ((None, ".webp"),):
        if os.path.exists(k + p):
            if not is_complete_file(k + p):   # truncated (stored by an older version) – delete and download again
                try:
                    os.remove(k + p)
                except OSError:
                    pass
                return None
            _touch(k + p)
            return k + p
    return None


_saved = [0]


def save_url(url, data, length=None):
    """Store an image downloaded from the URL (only a real and complete image). Returns the path or None."""
    p = extension(data)
    return save(url_key(url) + p, data) if p and is_complete(data, length) else None


# --- shared ---------------------------------------------------------------------------------------------------------
def _touch(p):
    try:
        os.utime(p)   # last used – the cleanup deletes the least recently used
    except OSError:
        pass


def cleanup():
    """Above the limit delete the least recently used files (down to 90 % of the limit)."""
    files = []
    for d, _, fs in os.walk(ROOT):
        for f in fs:
            if ".tmp" not in f:
                p = os.path.join(d, f)
                try:
                    st = os.stat(p)
                    files.append((st.st_mtime, st.st_size, p))
                except OSError:
                    pass
    total = sum(s for _, s, _ in files)
    if total <= LIMIT:
        return
    for _, s, p in sorted(files):
        try:
            os.remove(p)
            total -= s
        except OSError:
            continue
        if total <= LIMIT * 0.9:
            break


def save(key, data):
    """Write bytes into the cache atomically (concurrent downloads of the same image do not clash)."""
    p = path_for(key)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.getpid()}.{id(data)}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, p)
    except OSError:   # disk full, sandbox without write access – the cache only saves work, it must not stop it
        return None
    _saved[0] += 1
    if _saved[0] % 200 == 1:   # cleanup only now and then (it walks the whole folder)
        cleanup()
    return p


def _magick():
    return (shutil.which("magick") or next(iter(sorted(glob.glob(r"C:\Program Files\ImageMagick*\magick.exe"))), None)
            or (os.name != "nt" and shutil.which("convert")))


def derive(src, out, crop=None, reduce=1):
    """Crop (fractions 0–1) and reduction (1, 2, 4 …) from a stored image without network. True = done."""
    M = _magick()
    if not M:
        return False
    args = [M, src + "[0]"]
    if crop:
        r = subprocess.run([M, src + "[0]", "-format", "%w %h", "info:"], capture_output=True, text=True)
        try:
            W, H = map(int, r.stdout.split())
        except ValueError:
            return False
        x0, y0, x1, y1 = crop
        args += ["-crop", f"{round((x1 - x0) * W)}x{round((y1 - y0) * H)}+{round(x0 * W)}+{round(y0 * H)}", "+repage"]
    if reduce > 1:
        args += ["-resize", f"{100 / reduce:g}%"]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    return subprocess.run(args + ["-quality", "90", out], capture_output=True).returncode == 0


# --- images from the browser (eBadatelna, FamilySearch, ZA Opava, AHMP) ---------------------------------------------
EBAD = re.compile(r"ebadatelna\.soapraha\.cz/(d|a)/(\d+)/(\d+)")
EBAD_WEB = "ebadatelna.soapraha.cz"


def _polite():
    """The brake tools/polite.py from the same folder (python -I does not add the script folder to the path)."""
    d = os.path.dirname(os.path.abspath(__file__))
    if d not in sys.path:
        sys.path.insert(0, d)
    import polite
    return polite


def _count_image(host, size, from_disk=True):
    """Statistics for polite.py status (downloaded from the archive / taken from disk). Without the brake nothing is counted."""
    try:
        polite = _polite()
        polite.count_image(host, size, from_disk)
    except Exception:   # noqa: BLE001 – statistics must not stop the work
        pass


def ebadatelna_key(kind, xid, n):
    return f"ebadatelna/{kind}/{xid}/sn{int(n):04d}.jpg"


# FamilySearch: the image is identified by the ARK "3:1:XXXX-XXXX-XXX" – the same in the $dist URL and in the permalink /ark:/61903/3:1:…
FS = re.compile(r"familysearch\.org/.*?\b3:1:([0-9A-Z]{4}-[0-9A-Z-]{4,})")
FS_WEB = "www.familysearch.org"

# ZA Opava: the image is identified by myImageUuid in the image viewer URL (showZoomifySeparate), known without opening it
ZAO = re.compile(r"archives\.cz/da/showZoomifySeparate\?.*?\bmyImageUuid=([0-9A-Fa-f-]{32,36})")
ZAO_WEB = "images.archives.cz"

# AHMP (new Archival Catalogue digi.ahmp.cz since Nov 2026): same Zoomify viewer software as ZA Opava
AHMP = re.compile(r"digi\.ahmp\.cz/pragapublica/showZoomifySeparate\?.*?\bmyImageUuid=([0-9A-Fa-f-]{32,36})")
AHMP_WEB = "digi-images.ahmp.cz"


def from_browser(url):
    """(cache key, site) for an image URL from a browser viewer (eBadatelna, FamilySearch, ZA Opava, AHMP), otherwise None."""
    m = EBAD.search(url or "")
    if m:
        return ebadatelna_key(*m.groups()), EBAD_WEB
    m = FS.search(url or "")
    if m:
        return f"familysearch/3_1_{m.group(1)}.jpg", FS_WEB   # no colons – Windows does not allow them in file names
    m = ZAO.search(url or "")
    if m:
        return f"zaopava/{m.group(1).replace('-', '').lower()}.jpg", ZAO_WEB
    m = AHMP.search(url or "")
    if m:
        return f"ahmp/{m.group(1).replace('-', '').lower()}.jpg", AHMP_WEB
    return None


def _size(p):
    """Width and height of a stored image (ImageMagick), otherwise None."""
    M = _magick()
    r = subprocess.run([M, p + "[0]", "-format", "%w %h", "info:"], capture_output=True, text=True) if M else None
    return tuple(map(int, r.stdout.split())) if r and re.fullmatch(r"\d+ \d+", r.stdout.strip()) else None


# --- ZA Opava and AHMP: Zoomify tiles from browser disk cache -------------------------------------------------------
# Both archives send tiles with public Cache-Control headers so Chrome stores them on disk. We read local cache files
# only – zero requests to the archive. Chrome uses two cache formats: "simple" (<hash>_0 files on macOS/Linux) and
# "blockfile" (index, data_0..3, f_XXXXXX on Windows).
TILE = re.compile(r"(/ximage/\S+?\.jpg)/TileGroup\d+/(\d+)-(\d+)-(\d+)\.jpg$", re.I)


def _browser_cache_dirs():
    """Cache_Data directories across all profiles of Chrome, Edge, Brave and Chromium."""
    home = os.path.expanduser("~")
    lad = os.environ.get("LOCALAPPDATA") or ""
    bases = [os.path.join(home, "Library", "Caches", *p) for p in
             (("Google", "Chrome"), ("Microsoft Edge",), ("BraveSoftware", "Brave-Browser"), ("Chromium",))]
    bases += [os.path.join(home, ".cache", p) for p in
              ("google-chrome", "microsoft-edge", "BraveSoftware/Brave-Browser", "chromium")]
    bases += [os.path.join(lad, *p, "User Data") for p in
              (("Google", "Chrome"), ("Microsoft Edge",), ("BraveSoftware", "Brave-Browser"), ("Chromium",))] if lad else []
    return [d for base in bases for d in glob.glob(os.path.join(base, "*", "Cache", "Cache_Data"))]


def _simple(folder, needle):
    """Read Chrome 'simple' disk cache entries (`*_0` files; macOS/Linux) whose key contains `needle`."""
    eof = (0xf4fa6f45970d41d8).to_bytes(8, "little")
    for f in glob.glob(os.path.join(folder, "*_0")):
        try:
            with open(f, "rb") as fh:
                b = fh.read()
        except OSError:
            continue
        if len(b) < 24 or b[:8] != (0xfcfb6d1ba7725c30).to_bytes(8, "little"):
            continue
        n = int.from_bytes(b[12:16], "little")
        key = b[24:24 + n].decode("utf-8", "replace")
        if needle in key:
            end = b.find(eof, 24 + n)
            yield key, b[24 + n:end if end > 0 else None]


def _blockfile(folder, needle):
    """Read Chrome 'blockfile' disk cache entries (Windows: `data_1`, `data_N`, `f_XXXXXX`) matching `needle`."""
    files = {}

    def read_block(addr, size):
        if not addr >> 31:
            return None
        kind = (addr >> 28) & 7
        if kind == 0:   # external file f_XXXXXX
            try:
                with open(os.path.join(folder, f"f_{addr & 0x0FFFFFFF:06x}"), "rb") as fh:
                    return fh.read(size)
            except OSError:
                return None
        bs = {1: 36, 2: 256, 3: 1024, 4: 4096}.get(kind)
        if not bs:
            return None
        n = (addr >> 16) & 0xFF
        if n not in files:
            try:
                with open(os.path.join(folder, f"data_{n}"), "rb") as fh:
                    files[n] = fh.read()
            except OSError:
                return None
        start = 8192 + (addr & 0xFFFF) * bs
        return files[n][start:start + size]

    try:
        with open(os.path.join(folder, "data_1"), "rb") as fh:
            d1 = fh.read()
    except OSError:
        return
    for o in range(8192, len(d1) - 256, 256):
        n = int.from_bytes(d1[o + 32:o + 36], "little")
        if not 0 < n <= 928:   # key stored inline in the entry (up to 4 blocks)
            continue
        key = d1[o + 96:o + 96 + n].decode("utf-8", "replace")
        if needle not in key:
            continue
        size = int.from_bytes(d1[o + 44:o + 48], "little")
        addr = int.from_bytes(d1[o + 60:o + 64], "little")
        data = read_block(addr, size) if 0 < size < 2 ** 24 else None
        if data:
            yield key, data


def tiles_from_browser(image_path):
    """Return `({(level, x, y): bytes}, formats_set)` for `Z.imagePath` across browser disk caches."""
    needle = urlsplit(image_path).path if "://" in image_path else image_path
    tiles, formats = {}, set()
    for folder in _browser_cache_dirs():
        if os.path.exists(os.path.join(folder, "data_1")):
            formats.add("blockfile")
            source = _blockfile(folder, needle)
        else:
            formats.add("simple")
            source = _simple(folder, needle)
        for key, data in source:
            m = TILE.search(key)
            if m and data[:2] == b"\xff\xd8" and is_complete(data):
                tiles[tuple(map(int, m.group(2, 3, 4)))] = data
    return tiles, formats


def zoomify_levels(W, H, T=256):
    """Dimensions of Zoomify pyramid levels from smallest (0) to full resolution."""
    dims = []
    while True:
        dims.insert(0, (W, H))
        if W <= T and H <= T:
            return dims
        W, H = (W + 1) // 2, (H + 1) // 2


def assemble_from_browser(image_path, W, H, out, full=False):
    """Assemble an image from browser-cached Zoomify tiles. Returns `(w, h, missing [(x, y)], formats)`."""
    tiles, formats = tiles_from_browser(image_path)
    dims = zoomify_levels(W, H)
    level = len(dims) - 1 if full else max(0, len(dims) - 2)
    w, h = dims[level]
    nx, ny = -(-w // 256), -(-h // 256)
    missing = [(x, y) for y in range(ny) for x in range(nx) if (level, x, y) not in tiles]
    if missing:
        return w, h, missing, formats
    M = _magick()
    if not M:
        sys.exit("ImageMagick (magick) is missing – cannot assemble tiles without it")
    tmp = tempfile.mkdtemp(prefix="genealogy_tiles_")
    try:
        args = [M, "-size", f"{w}x{h}", "xc:white"]
        for (lv, x, y), data in tiles.items():
            if lv == level:
                tile_file = os.path.join(tmp, f"{x}-{y}.jpg")
                with open(tile_file, "wb") as fh:
                    fh.write(data)
                args += [tile_file, "-geometry", f"+{x * 256}+{y * 256}", "-composite"]
        if subprocess.run(args + ["-quality", "92", out], capture_output=True).returncode:
            sys.exit("ImageMagick failed to assemble the image")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return w, h, [], formats


def _from_file(path):
    with open(path, encoding="utf-8") as f:
        d = json.loads(f.read())
    if isinstance(d, str):   # Playwright stores the result as a JSON string
        d = json.loads(d)
    return d


PREVIEW_PX = 1600


def _preview(src, out, width=None):
    """Preview PREVIEW_PX wide (a smaller image is just copied)."""
    if not out:
        return
    if not width:
        M = _magick()
        r = subprocess.run([M, src + "[0]", "-format", "%w", "info:"], capture_output=True, text=True) if M else None
        width = int(r.stdout) if r and r.stdout.strip().isdigit() else PREVIEW_PX
    if derive(src, out, reduce=max(1, int(width) / PREVIEW_PX)):
        print("preview:", out)
    else:
        print("the preview failed (ImageMagick missing?) – the image is stored, make the preview with "
              "ebadatelna.py image … preview")


def main(a):
    for s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    if a and a[0] in ("-h", "--help"):
        print(__doc__.strip())
        return
    if not a:
        sys.exit(__doc__)
    preview = None
    if "--preview" in a:
        i = a.index("--preview")
        if i + 1 >= len(a):
            sys.exit("--preview needs a file, e.g. --preview work/preview.jpg")
        preview = a[i + 1]
        a = a[:i] + a[i + 2:]
    if a[0] == "status":
        n = s = 0
        for d, _, fs in os.walk(ROOT):
            for f in fs:
                n += 1
                s += os.path.getsize(os.path.join(d, f))
        print(f"{ROOT}: {n} files, {s / 1024 ** 2:.0f} MB of {LIMIT / 1024 ** 3:g} GB "
              "(above the limit the least recently used are deleted automatically)")
        try:
            polite = _polite()
            polite.cache_stats(polite.state_dir())
        except Exception:   # noqa: BLE001
            pass
    elif a[0] == "save" and len(a) > 1:
        d = _from_file(a[1])
        source = from_browser(d.get("url", ""))
        if d.get("missing"):
            sys.exit(f"missing tiles: {d['missing']} – the browser did not load them; run the tile snippet again "
                     "(it only adds the missing ones) and then the assembly")
        if not source or not str(d.get("data", "")).startswith("data:image/"):
            sys.exit("the file is not a result of the snippet for eBadatelna, FamilySearch, ZA Opava or AHMP (image URL "
                     "or image missing)")
        key, web = source
        again = os.path.exists(path_for(key))   # image already stored – the browser loaded it from the archive needlessly
        data = base64.b64decode(d["data"].split(",", 1)[1])
        if not is_complete(data):
            sys.exit("the image from the browser is not complete (the end of the image is missing) – wait until it "
                     "has loaded and save it again")
        old = _size(path_for(key)) if again and web in (ZAO_WEB, AHMP_WEB) else None
        if old and d.get("w") and old[0] > int(d["w"]):   # ZA Opava / AHMP: a lower resolution does not overwrite a higher one
            print(f"the cache already has a larger image ({old[0]} × {old[1]}) – keeping it:", path_for(key))
            os.remove(a[1])
            _preview(path_for(key), preview, old[0])
            return
        p = save(key, data)
        _count_image(web, len(data), from_disk=False)
        if not p:
            sys.exit(f"{ROOT} is not writable")
        os.remove(a[1])
        print("saved:", p, f"({d.get('w')} × {d.get('h')})")
        if again:
            print("note: this image was already in the cache – next time ask first with \"cache.py find <URL>\"")
        if len(a) > 2:
            os.makedirs(os.path.dirname(os.path.abspath(a[2])), exist_ok=True)
            shutil.copyfile(p, a[2])
            print(a[2])
        _preview(p, preview, d.get("w"))
    elif a[0] == "from-chrome" and len(a) > 3:
        full = "--full" in a
        a = [x for x in a if x != "--full"]
        source = from_browser(a[1])
        dim = re.fullmatch(r"(\d+)[x×](\d+)", a[3])
        if not source or source[1] not in (ZAO_WEB, AHMP_WEB) or not dim:
            sys.exit('usage: cache.py from-chrome "<showZoomifySeparate…myImageUuid=… URL>" <Z.imagePath> '
                     "<Z.imageW>x<Z.imageH> [output.jpg] [--full] [--preview preview.jpg]")
        if not _browser_cache_dirs():
            sys.exit("Chrome, Edge, Brave or Chromium disk cache not found – read the scan from screenshots (reference/portals.md)")
        W, H = map(int, dim.groups())
        key = source[0]
        old = _size(path_for(key)) if os.path.exists(path_for(key)) else None
        target = path_for(key) + f".{os.getpid()}.tmp.jpg"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        w, h, missing, formats = assemble_from_browser(a[2], W, H, target, full)
        if missing:
            z = 1 if full else 0.5
            rows = sorted({y for _, y in missing})
            sys.exit(f"browser cache is missing {len(missing)} tiles (rows {rows[0]}–{rows[-1]} of "
                     f"{-(-h // 256)}; format {', '.join(sorted(formats))}). The viewer did not load them: pan across "
                     f"the page (Z.Viewport.zoomAndPanToView(x, y, {z}), 2.5 s pause) and run again. "
                     "If they still do not appear, the browser cache cannot be read – use screenshots instead.")
        if old and old[0] > w:
            os.remove(target)
            print(f"the cache already has a larger image ({old[0]} × {old[1]}) – keeping it:", path_for(key))
            p = path_for(key)
        else:
            os.replace(target, path_for(key))
            p = path_for(key)
            print("saved:", p, f"({w} × {h})")
        _touch(p)
        if len(a) > 4:
            os.makedirs(os.path.dirname(os.path.abspath(a[4])), exist_ok=True)
            shutil.copyfile(p, a[4])
            print(a[4])
        _preview(p, preview, w)
    elif a[0] == "find" and len(a) > 1:
        source = from_browser(a[1])
        p = path_for(source[0]) if source else None
        if not p or not os.path.exists(p):
            sys.exit(1)
        if not is_complete_file(p):   # truncated – delete, the image will be stored again from the browser
            os.remove(p)
            sys.exit(1)
        _touch(p)
        _count_image(source[1], os.path.getsize(p))   # the image need not be opened in the browser again
        r = _size(p)
        print(p, f"({r[0]} × {r[1]})" if r else "")
        _preview(p, preview)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])

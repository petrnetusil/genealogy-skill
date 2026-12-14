#!/usr/bin/env python3
"""Download page image (or enlarged region around hit) from ANNO via snippet API hash.
Usage: anno_snap.py DOCID "QUERY" OUTFILE [page] [mode=full|ctx] [width]
mode ctx = hit area expanded (+/-600px vertically, whole column width)"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

for _s in (sys.stdout, sys.stderr):   # UTF-8 output on Windows too without -X utf8 (cp1250 cannot print e.g. "→")
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polite; polite.install()   # noqa: E402 – brake against being blocked by the archive (shared request limit, tools/polite.py)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):   # help instead of a crash
        print(__doc__.strip())
        if not argv:
            sys.exit(2)
        return
    if len(argv) < 3:
        sys.exit(__doc__.strip())
    doc, q, out = argv[:3]
    page = argv[3] if len(argv) > 3 else None
    mode = argv[4] if len(argv) > 4 else "ctx"
    w = argv[5] if len(argv) > 5 else "1400"
    u = "https://anno.onb.ac.at/anno-suche/rest/search/snippet?" + urllib.parse.urlencode({"documentId": doc, "query": q})
    with urllib.request.urlopen(u, timeout=90) as r:
        d = json.load(r)
    # some titles (e.g. alphabetical indexes of casualty lists) do not return page snippets – empty snippetPages
    pages = d.get("snippetPages") or []
    if not pages:   # no match for the query in this issue – a clear message instead of KeyError
        sys.exit(f'"{q}" was not found in issue {doc} (ANNO returned no page with a match). Check the query '
                 '(exact word form, OCR is often wrong) or the issue id from the anno.py results.')
    for sp in pages:
        if page and str(sp.get("page")) != page and sp.get("pageLabel") != page:
            continue
        if not sp.get("snippets"):
            continue
        s = sp["snippets"][0]
        url = s.get("imageURL", "")
        m = re.search(r"iiif=(/[^/]+/[^/]+)/(\d+),(\d+),(\d+),(\d+)/", url)
        if not m:
            continue
        base, x, y, ww, hh = m.group(1), *map(int, m.groups()[1:])
        W, H = s["imageWidth"], s["imageHeight"]
        if mode == "full":
            reg = "full"
        else:
            y0 = max(0, y - 700)
            h = min(H - y0, hh + 1400)
            x0 = max(0, x - 150)
            wd = min(W - x0, ww + 300)
            reg = f"{x0},{y0},{wd},{h}"
        url2 = url.split("&iiif=")[0] + f"&iiif={base}/{reg}/{w},/0/default.jpg"
        with urllib.request.urlopen(url2, timeout=120) as r2, open(out, "wb") as fh:
            fh.write(r2.read())
        print("saved", out, "page", sp.get("page"), sp.get("openURL", ""))
        break
    else:
        if page:
            pages_txt = ", ".join(str(sp.get("pageLabel") or sp.get("page")) for sp in pages)
            sys.exit(f"The match is only on pages {pages_txt}, not on page {page} (or without an IIIF crop).")
        sys.exit(f"ANNO did not return a usable page crop for document {doc} and query {q!r} – "
                 "try another query form or open the page in a browser (anno.onb.ac.at, URL from anno.py).")


if __name__ == "__main__":
    main()

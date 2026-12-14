# Browser-only archives and human-paced browsing

<!-- Sources (MIT): sarsonj/rodokmen-skill 0.11.0–0.12.3 (Jindřich Šaršon and contributors) and generalised multi-archive research experience. -->

Many archive portals, museum catalogues, and historical map viewers block automated HTTP clients (`robots.txt`,
anti-bot gateways such as Radware, Altcha, or Anubis, or JavaScript-signed tile tokens). Where an archive does not
permit command-line downloaders, we read it **in a real browser at a human pace** — or ask the user to look up the page
directly when a site forbids AI agents altogether.

This file is the **single source of truth** for browser pacing, tab discipline, cache assembly, and block handling.
`SKILL.md`, `reference/portals.md`, country guides in `reference/countries/`, and `methodology/helper_rules.md` all
defer to these rules.

---

## 1. Choosing the right browser path

| Browser integration | When to use it | Notes & constraints |
|---|---|---|
| **Playwright MCP** | Portals that work in automated Chromium and allow saving images to disk (FamilySearch with user login, SOA Praha eBadatelna, SOA Třeboň, MZA Brno, Hungaricana, Matricula URL lookup). | Saves full-resolution blobs/canvases directly to `work/` for `tools/cache.py save`. Blocked by Radware on ZA Opava and AHMP (`"Verifying your browser…"` loop). |
| **User's real Google Chrome** (**Claude in Chrome** `/chrome` in Claude Code; **Chrome DevTools MCP** `--autoConnect` via `chrome://inspect/#remote-debugging` in Google Antigravity / MCP clients) | Anti-bot / Radware portals that reject Playwright (ZA Opava `digi.archives.cz`, AHMP Prague `digi.ahmp.cz`, Czech National Archives `digitalnibadatelna.nacr.cz`), or as a second browser while Playwright holds FamilySearch. | Uses the user's normal Chrome profile; entry checks usually pass automatically. Assemble full Zoomify pages from Chrome's disk cache with `tools/cache.py from-chrome` (zero extra archive requests). |
| **User directly in their own browser** | Portals whose `robots.txt` or Terms explicitly disallow AI agents (e.g. NPÚ Heritage Catalogue, Anubis-protected `genealogy.net` sites, `invenio`), or whenever the user prefers not to use assisted browsing. | Give the user the exact search link or volume + page/image number; they send back the text or a clean zoomed image saved into `work/`. |

**Never use built-in mini-browsers** of desktop AI apps on protected archives: Radware immediately rejects them
(`"Anomaly detected"`), and MZA Brno returns HTTP `403` even on the very first tile of the day.

### Claude in Chrome JavaScript & screenshot quirks
- **Query-string filter:** Claude in Chrome blocks JS return values containing URLs with `?`, `&`, `=`, or long hex
  tokens (`[BLOCKED: Cookie/query string data]`). Return `location.pathname` and parameter values separately (or replace
  `?&=` with spaces) and reassemble the URL in the shell.
- **Output length cap (~1,000 chars):** long result tables are truncated around ~25–30 rows — slice lists in chunks
  (`.slice(0, 25)`, `.slice(25, 50)`).
- **Screenshot coordinate scaling:** screenshots in Claude in Chrome do not match CSS pixels 1:1. Before passing pixel
  box coordinates from a screenshot into viewer JS, multiply them by `window.innerWidth / screenshotWidth`.

---

## 2. Single-tab rule (no focus stealing)

- **In Playwright, always work in a SINGLE tab and never open new browser windows or extra tabs.** Opening new windows
  or tabs steals desktop focus from the user while they are working.
- At the start of a browser session, select the existing tab (`browser_tabs` → `select`), then perform all searches,
  page navigations, and `browser_evaluate` / `browser_run_code` calls sequentially inside that one tab.
- Watch links that default to `target="_blank"` (navigate to their `href` in the current tab instead of middle-clicking
  or spawning popups), and do not take unnecessary full-window screenshots during routine navigation.
- **At most one browser helper per archive** at a time (in multi-agent setups where swarm workers do not inherit MCP
  servers, run browser helpers as standard sub-agents with MCP tools enabled).

---

## 3. Human pacing and daily budgets

- **Explicit `>= 10 s` wait between pages:** pause at least **10 seconds** with an explicit wait step between page
  loads, image changes, or zoom actions that request new tiles (`browser_wait_for` with `time: 10` in Playwright;
  `computer` → `wait` `10` as the first step of `browser_batch` in Claude in Chrome).
- **MZA Brno (Acta Publica & censuses) — strict IP budget:** wait at least **`15 s`** between images and budget only
  **`10–15 images per day`** by default. MZA counts tile bursts across the **entire IP address** over a multi-day
  window (shared with the user's own browser, and every zoom level fetches new tiles). Plan target image numbers from
  indexes or year ratios with the user before opening the viewer.
- **Thumbnail grids only exceptionally:** avoid opening "Thumbnails" tabs that fire 15–30 image requests at once.
- **Read-only discipline:** open only the specific pages you are actually reading. Never run background loops over a
  whole volume, never use `Promise.all`, and **never write custom `fetch()` / `new Image()` scripts to harvest tiles**
  that the archive viewer did not load itself.

---

## 4. Native resolution first, clean crops always

Follow this strict quality hierarchy so handwriting is never misread from blurry overview screenshots:

1. **Full-resolution image already in the browser or cache (preferred):**
   - Check `python3 -I tools/cache.py find "<image URL>" --preview work/preview.jpg` before opening the browser.
   - Where the viewer loads a single full-resolution image (e.g. SOA Praha eBadatelna `#scanImage` or logged-in
     FamilySearch `$dist`), export it once via `tools/cache.py save` and make all previews and crops locally from disk.
2. **Zero-request tile assembly from Chrome's disk cache (ZA Opava, AHMP Prague):**
   - After panning across the page at human pace (`2.5 s` per view) in the user's Chrome, run
     `python3 -I tools/cache.py from-chrome "<showZoomifySeparate URL>" <Z.imagePath> <W>x<H> work/page.jpg --preview work/preview.jpg`
     (`--full` when viewed at `z = 1`). This reads tiles Chrome already wrote to disk — **zero extra requests** reach
     the archive.
3. **Zoomed entry screenshot (fallback only when a portal offers neither download nor cache assembly, e.g. MZA Brno or SOA Třeboň):**
   - Zoom the viewer tightly onto the target entry first (at least ~25 px per line of Kurrent handwriting; read long or
     wide entries in 2 overlapping halves rather than one distant overview).
   - Hide viewer overlays (navigator minimap, thumbnail strip, toolbars), move the mouse cursor to the window edge so
     it does not cover letters, capture at device resolution, crop cleanly with `tools/crop.py`, and **visually inspect**
     the crop (`crops/<key>.jpg` and `work/frame_<key>.jpg`) to confirm zero browser UI or clipped margins.
   - If a portal blocks even zoomed viewing, send the user the direct permalink so they can save or inspect it — never
     transcribe from an unreadable thumbnail.

---

## 5. Blocks (`403` / `429`) vs transient errors (`502` / `410`)

- **Hard stop on `403`, `429`, `"Access blocked"`, `"Server Exception"` / white canvas after verification:**
  1. **Stop immediately** on that archive for the rest of the day.
  2. Record the stop in the shared brake so CLI scripts and helpers stop too:
     `python3 -I tools/polite.py stop <host> "HTTP 403 in browser"`
  3. Tell the user plainly and switch to another archive, an offline task, or a FamilySearch duplicate film.
  4. **Never bypass a block** — never switch Wi-Fi, mobile data, VPN, proxy, User-Agent, or browser to continue on a
     blocked archive. The pause is owed to the archive, not to your network interface. *(Only if a portal refuses to
     open from the very first request before any browsing — typically because a corporate VPN IP range is pre-blocked —
     may the user try turning their VPN off.)*
- **Transient `502 Bad Gateway`:** an upstream gateway timeout is **not** an IP block. Wait and retry cautiously with
  exponential backoff (`1 min`, `2 min`, `4 min`, at most `15 min` total); if the server still returns `502`, stop and
  inform the user.
- **Tile `410 Gone` (MZA Brno):** the temporary tile token expired; reopen the same image permalink once (`?image=…jp2`).
- **HTTP `401` / `"Sign in"` (FamilySearch, NDK):** session logged out — not a block. Ask the user to sign in again.

---

## 6. Logins, CAPTCHAs, Terms modals, and `WebFetch`

- **Passwords & logins:** always entered by the user in their own browser window; never ask for credentials or type them.
- **CAPTCHAs & human-verification gates:** always solved by the user in the visible browser window — never click
  through, script, or work around them.
- **Archive Terms-of-Use & AI notices** (e.g. SOA Třeboň `/help/2`, ZA Opava, AHMP, Arolsen): never click "I accept"
  on the user's behalf. Summarize the notice for the user, explain that the skill only assists human-paced viewing of
  individual entries (no bulk scraping), and let the user decide and click accept — or switch to FamilySearch / manual
  user screenshots if they prefer.
- **No `WebFetch` / `read_url_content` on archives:** LLM URL-fetching tools bypass `tools/polite.py`. Never call them
  on archive hosts (`tools/net_guard.py` blocks archive domains across shell commands and URL-fetch hooks).
- **Reading-only licences** (e.g. Czech out-of-commerce print DNNT at `ndk.cz`, Mapire `maps.arcanum.com`): read and
  take notes with page citations only — never download images, assemble tiles, or print.

---

## 7. Quick reference: browser-only and user-only portals

Country-specific procedures and viewer snippets live in `reference/countries/<country>.md` and `reference/portals.md`.

| Portal | Why not a CLI script | Recommended browser mode | Key rule / pace |
|---|---|---|---|
| **FamilySearch** (`familysearch.org`) | Requires logged-in user session; `403` to scripts | Playwright MCP (1 tab) or user's Chrome | User logs in; `cache.py save` via `$dist`; stop on `429`; `"Image Restricted"` = offline/FS Center only |
| **MZA Brno – Acta Publica & Censuses** (`mza.cz`) | Altcha check + tokenised tiles; `403` to scripts (except HTML book search) | Playwright MCP (1 tab) or user's Chrome (never built-in app browser) | **`15 s` wait, `10–15 images/day` IP-wide**; zoom in `viewer` (`goToPage`), no IIIF `full/full` (`403`) |
| **ZA Opava** (`digi.archives.cz/da/`) | Radware bot protection; Playwright loops after CAPTCHA | **User's Chrome only** (`/chrome` or DevTools MCP) or FamilySearch backup | `>= 10 s` wait, ~20–50 images/day, user solves CAPTCHA/ToS; `cache.py from-chrome` (10 h cache TTL) |
| **AHMP Prague** (`digi.ahmp.cz/pragapublica/`) | Old `katalog.ahmp.cz` closed 30 Nov 2026; same Radware/Zoomify stack as ZA Opava | **User's Chrome only** (`/chrome` or DevTools MCP) | Same rules as ZA Opava; assemble immediately via `cache.py from-chrome` (**1 h** Chrome cache TTL) |
| **SOA Praha – eBadatelna** (`ebadatelna.soapraha.cz`) | `robots.txt` & automated traffic limits since Nov 2026 | Playwright MCP (1 tab) or user screenshots | `>= 10 s` wait; save `#scanImage` once via `cache.py save`, then crop offline via `ebadatelna.py` |
| **SOA Třeboň** (`digi.ceskearchivy.cz`) | `403` to scripts; Nov 2026 Terms modal on book open | Playwright MCP (1 tab), user's Chrome, or FamilySearch backup | User accepts ToS modal; `>= 10 s` wait; read everything on a scan before leaving (no tile cache reuse) |
| **Czech National Archives – Digital Reading Room & VadeMeCum** (`digitalnibadatelna.nacr.cz`, `vademecum.nacr.cz`) | `robots.txt` `Disallow: /` + browser human-check | **User's Chrome** for finding aids & viewing; **no tile-downloading scripts** | Browse inventories & view online scans in browser only; order official reproductions from NA or photograph free in person at Prague-Chodovec |
| **Hungaricana** (`*.hungaricana.hu`) | `403` to scripts (`polite.py` forbidden) | Playwright MCP (1 tab) or user's Chrome | `>= 10 s` wait; *Úrbéri Tabellák* 1767/68, maps, archival portals |
| **Slovakiana** (`slovakiana.sk`) | `content.slovakiana.sk` image `Disallow` in `robots.txt`; frequent `502` | `slovakiana.py` for metadata/search; browser for restricted viewing | Respect `10 s` delay; cautious backoff on `502` |
| **NPÚ Heritage Catalogue & MIS/Carmen** (`pamatkovykatalog.cz`, `iispp.npu.cz`) | `robots.txt` disallows AI agents | **User in their own browser** | User looks up churches/manors/mills & shares text; cite `NPÚ, Památkový katalog, cat. no. …` (CC BY 4.0 text; link photos only) |
| **eSbírky** (`esbirky.cz`) | Returns `403` to scripts | Browser (user or human-paced Chrome) | Check per-item licence: PDM/CC0/CC BY/CC BY-SA usable with citation; unlabelled items link only |
| **GenWiki, GOV, Adressbücher, Online-OFB** (`genealogy.net`) & **Bundesarchiv `invenio` / `archivportal-d.de`** | Anubis proof-of-work / AI-agent block | **User in their own browser** | Never solve Anubis gates; note `des.genealogy.net` transcribed directories allow polite queries (`6 s` delay) |
| **Polish digital libraries** (`sbc.org.pl`, `polona.pl`) & **German image catalogues** (`bildindex.de`, Herder-Institut) | JS-only viewers / `robots.txt` / Anubis | Browser (human-paced or user lookup) | Silesian/Sudeten *Heimatbücher*, directories, historical village photos (link only unless public domain) |
| **Mapire / Arcanum Maps** (`maps.arcanum.com`) | Terms forbid automated scraping & downloading | Browser viewing only | Inspect Habsburg military surveys & Hungarian cadastral maps visually; never download tiles |
| **Find a Grave / BillionGraves** | Anti-bot protection | Browser (or FamilySearch index search) | Treat memorials as clues; verify dates on gravestone photo or register |

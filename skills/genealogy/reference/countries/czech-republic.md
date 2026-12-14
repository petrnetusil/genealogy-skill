# Czech Republic (Bohemia, Moravia, Czech Silesia) – archives, portals and tools

<!-- Sources (MIT): sarsonj/rodokmen-skill 0.10.1–0.12.3 (Jindřich Šaršon and contributors), zbysekvoda/rodokmen-plus,
     vzoha/dejiny-domu-skill v0.15–v0.18, peter-pfeifer/ck-pedigree, miloslavPansky/rodokmen-skill, dano6/rodokmen-skill,
     jozefizso, xkraust, hnizdiljan, srameko, and multi-archive research experience. -->

The best-equipped country of this skill: the skill grew up here, and many tools are written for Czech and Central
European portals. General reading of registers: `../registers.md`; browser pacing, single-tab Playwright rules, real
Chrome setup, and block handling: **`../browser_archives.md`**; international portals: `../portals.md`; house histories
and 1824 cadastre legend: `../../methodology/house_history.md` and `../../methodology/cadastre_legend.md`; Slovakia and
historic Hungarian sources at the end of this guide.

Czech portal labels are quoted in Czech with an English explanation. Czech words you will meet constantly:
*matrika* = register, *svazek* = volume, *snímek* = image, *farnost / fara* = parish, *obec* = municipality/village,
*čp.* (číslo popisné) = house number (`no.` in the data), *rejstřík / index* = index, *N / O / Z* = births (narození) /
marriages (oddaní) / deaths (zemřelí), *SOA* = state regional archive, *SOkA* = district archive, *badatelna* = reading
room.

## Which archive
Registers are online at eight state archives – according to **where the ancestors lived** (today's regions roughly
match):

| Archive | Area | Portal with registers | Works with the skill |
|---|---|---|---|
| SOA Zámrsk | east Bohemia (Hradec Králové and Pardubice regions) | ARON – `aron.vychodoceskearchivy.cz` | **yes – `aron_search.py`, `aron_img.py`** |
| SOA Praha | central Bohemia | eBadatelna – `ebadatelna.soapraha.cz` | **browser only (Playwright 1 tab)** – forbids CLI downloaders since Nov 2026 (`cache.py save` + `ebadatelna.py` offline; also urbaria and land books) |
| SOA Plzeň | west Bohemia | Porta fontium – `portafontium.eu` | **yes – `portafontium.py`** (registers + `/amtsbuch/` land books and urbaria) |
| SOA Třeboň | south Bohemia | DigiArchiv – `digi.ceskearchivy.cz` | **browser only** – user accepts Terms modal; zoomed entry screenshot or FamilySearch backup |
| SOA Litoměřice | north Bohemia | Digitální badatelna – `digi.soalitomerice.cz` | **partly – `soal_zoomify.py`** (find the book and image URLs in the browser) |
| AHMP | the city of Prague | Archivní katalog – `digi.ahmp.cz/pragapublica/` *(old `katalog.ahmp.cz` closed 30 Nov 2026)* | **browser only (user's real Chrome)** – `cache.py from-chrome` (1 h TTL) or zoomed screenshot; `ahmp_*` scripts retired |
| MZA Brno | south Moravia, part of Vysočina | Acta Publica – `www.mza.cz/actapublica/` | **browser only** – `15 s` wait, **10–15 images/day** IP-wide, zoomed entry screenshot |
| ZA Opava | north Moravia and Silesia, Olomouc and Litovel areas | Digitální badatelna – `digi.archives.cz/da/` | **browser only (user's real Chrome)** – `cache.py from-chrome` (10 h TTL), zoomed screenshot, or FamilySearch backup |
| National Archives (NA) | Jewish registers (HBMa), tax cadastres; Prague police registrations 1850–1914 | VadeMeCum / Digital Reading Room (`vademecum.nacr.cz`, `digitalnibadatelna.nacr.cz`); `digi.nacr.cz/prihlasky2` | VadeMeCum: **browser viewing + official NA orders**; police cards: **yes – `prague_police.py`** |

Check the addresses of untested portals on first use (portals change).
- **Search all Czech archival fonds (NARP):** `python3 -I tools/narp.py "<municipality or Velkostatek …>"` and
  `narp.py detail <id>` query the National Archival Portal (`portal.nacr.cz`) across all state and district archives —
  always check NARP before writing an inquiry in `data/archive_requests.md` (note `vademecum.nacr.cz` replaced the old
  `badatelna.eu`, which no longer belongs to the archive).
- **Cross-archive register index:** `matriky.online` (includes non-digitised reading-room books; note its default filter
  is set to `"to 1900"`).
- **FamilySearch backup:** holds most Czech church books (`"Czech Republic, Church Books, 1552–1981"`, collection
  `1804263`) and many land records (`"Czech Republic, Land Records, 1450–1889"`) — invaluable when a regional portal is
  down or rate-limited (see FamilySearch tips below and `../portals.md`).

**Certificate check on macOS/Windows** (Phase 0):
`python3 -I -c "import urllib.request; urllib.request.urlopen('https://aron.vychodoceskearchivy.cz')"`.

## Czech registers – what is special
- **Kinds:** N (births), O (marriages), Z (deaths), I (index); in `data/records.json` use `B`, `M`, `D`, `C` (census),
  `I` (index), `U` (urbarium / land register), or `O` (other).
- **1784 – Josephine patent:** separate books with printed columns; baptisms then name the parents' parents and
  residence. Before ~1780 Latin or Czech, then much German (Kurrent), from ~1860 often Czech, in the 20th century Czech.
- **House numbers** since the conscription of 1770/71 – the key link between generations; renumbering around 1805 and
  1857–1880 ("alt/neu"), after fires and in towns (Silesian villages often carry dual old/new numbers).
- **Duplicates** (*druhopisy*, e.g. `"T"` volumes in ZA Opava) hold N, O, Z of one year together.
- **Protestant registers:** after the Toleration Patent (1781) Lutheran (a. v.) and Calvinist (h. v.) congregations
  kept their own registers, one congregation covering dozens of villages; in ARON they have reference codes `"R …"` and
  `aron_search.py` finds them by village. Common in east Bohemia. The Catholic priest also recorded non-Catholics until
  about 1849 – try both. **Mixed marriages:** from 1868 sons followed the father, daughters the mother, unless the
  parents agreed otherwise; before 1868 all children of a Catholic father were Catholic.
- **Old Catholics** (recognised 1877) may be missing from Catholic books after that year.
- **Civil registers (1920–1945) of people without religion** are in the books of district offices (e.g. Tábor) – a good
  route when the parish register is silent. They do not show under the village (they belong to the district) – look
  under the district town.
- **State civil registers from 1950** (Czechoslovakia); parish books stop being official.
- **Names:** Czech names in German/Latin: Johann/Joannes = Jan, Wenzel/Wenceslaus = Václav, Joseph = Josef,
  Franz/Franciscus = František, Maria = Marie, Katharina = Kateřina, Barbara = Barbora, Magdalena = Majdalena/Magdaléna,
  Theresia = Terezie, Ludmilla = Lidmila, Dorothea = Dorota, Apollonia = Apolena, Georg/Georgius = Jiří,
  Matthias = Matěj, Adalbert = Vojtěch. Women's surnames in German without `"-ová"` (`Maria Novak` = `Marie Nováková`).
  Surnames are phonetic and change (`Šaršon`/`Scharschon`/`Šaršoun`, `Kroupa`/`Kraupa`).
- **Indexes follow German spelling:** Czech names on O and V also under W (`Otava` = `Wotawa`, `Vávra` = `Wawra`); in
  17th–18th-century indexes Š is written as `"St"` / `"Sſt"` (`Sſtiepanek` = `Štěpánek`). Place names have old forms with
  a prefixed `"V"` (`"Volešnice"` = `Olešnice`) and German names (`Trutnov` = `Trautenau`, `Vrchlabí` = `Hohenelbe`, so
  `"Langenau … bey Hohenelbe"` = the Langenau near Vrchlabí). Find the German name of every village before searching an
  index.
- **Farm names:** surnames were written after the holding (`"X neb Prima"` = `"X or Prima"`; in the 18th century a man
  marrying onto a farm often adopted the farm's surname) – look for all aliases and marriages `"cum vidua post
  defunctum …"`.
- **Parish reorganisation after 1784** (new parishes and *lokálie*): a village may be missing from the expected book;
  older entries are in the mother parish.

## Access periods (Act 301/2000 Coll.)
A volume goes to the archive (and online) only when, since its **last** entry, there have passed: births **100 years**,
marriages **75**, deaths **30**. Younger books are at the registry office of the municipality with extended competence.
**The registry office, however, counts the period for each entry separately** (§ 25b of Act 301/2000 Coll.): an entry
older than 100 / 75 / 30 years (birth / marriage / death) is issued to **anyone** even from a volume still at the
office, and one may look into the book. A younger entry is given only to the person concerned or a family member
(spouse, partner, parents, children, siblings, grandparents, grandchildren, great-grandchildren) with proof of
relationship. Ask for a **literal extract** (*doslovný výpis*) – unlike a birth or marriage certificate it includes the
margin notes (later marriage, death, legitimation). Record literal extracts with `portal: "official extract"` (or civil
office correspondence in `data/archive_requests.md`).

Archive catalogues list **also volumes still at the office**: in the detail `"Technická poznámka: MATRIKA JE DOSUD
ULOŽENA NA MATRIČNÍM ÚŘADĚ"` (technical note: the register is still kept at the registry office), `"Místo uložení:
Obecní úřad X"` (place of storage: municipal office X) and `0` attachments (images). Read that note before looking for
images; write the volume into `archive_requests.md` with the place of storage. Try a **separate index** (I-N, I-O, I-Z)
over the same years or a **duplicate** (which may end earlier than the original and already be online). Tell the user in
advance that births after roughly 1910 are often not online because the book continues past 1926.

---

## ARON (SOA Zámrsk) – `tools/aron_search.py`, `tools/aron_img.py`
- **Finding register volumes:** `python3 -I tools/aron_search.py "Holice"` → lines
  `apu_id | reference, kind and years | description (villages)`. Narrow homonymous villages (`Vinice` near Hořice ×
  `Vinice` near Velká Jesenice) with comma-separated required words: `aron_search.py "Vinice,Hořice"`.
- **Finding census volumes (1857–1921):** `python3 -I tools/aron_search.py census "Holice"` searches digitised census
  returns (*sčítací operáty*, fonds `"Okresní úřad …"`). In the district archives of Hradec Králové and Chrudim the
  house number is often in the scan filename. Other fonds (land books, town books, chronicles):
  `aron_search.py "Village" "fonds name"`.
- **Volume info & data entry:** `python3 -I tools/aron_img.py <apu_id> info` (title and scan count; `scans: 0` = not
  online), `aron_img.py <apu_id> link <image>` (permalink for `link`), `aron_img.py <apu_id> volume` (writes
  `data/volumes.json`, key = first 8 chars of `apu_id`).
- **Downloading an image:** `python3 -I tools/aron_img.py <apu_id> <image> 0 work/holice_b_57.jpg`
  (**always use level `0` = full native resolution** for reading and crops; for helpers specify level `0` exclusively).
  Partial page at full resolution: `… <image> 0 work/detail.jpg 0.0,0.4,1.0,0.7`. The tool downloads the full scan once
  into the shared cache (`tools/cache.py`) and cuts subsequent crops from disk without contacting the archive.
- **Tips & outages:** look first for **summary indexes** (`"index NAROZENÝCH…"`), try names without attributes
  (`"Lhota"` for `"Horní Lhota"`), and check `aron_img.py <apu> info` before running `book_map.py aron` or
  `contact_sheet.py aron`. Around midnight (roughly 23:50–01:20 CET) ARON occasionally drops connections briefly; if a
  run stops on a transient outage, wait ~15 minutes and test with a single `info` call before resuming.
- **ARON of MZA** (`www.mza.cz/aron/`) uses the same software for Moravian district/manorial collections (town books,
  land books, wills, *lánové rejstříky* 1656–79 in fond D 1), but MZA forbids scripts — browse it in a browser only.

## SOA Třeboň (`digi.ceskearchivy.cz`) – browser only
Follow all browser rules in **`../browser_archives.md`** (`>= 10 s` explicit wait, single tab, open the `"NÁHLEDY"`
thumbnails strip only exceptionally).
- **Terms of Use modal (November 2026):** opening a book displays `"Podmínky použití"` (`/help/2`) with AI-use
  conditions. The skill maintainer interprets these as restricting automated **downloading/scraping** (scripts, tile
  harvesters, `fetch`, automated exports), not human-paced browser reading of individual zoomed entries assisted for the
  user. Explain this clearly to the user and let **the user decide and click `"Rozumím a přijímám"` themselves** — never
  click it for them. If the user prefers not to use assisted browsing on DigiArchiv, switch to **FamilySearch** (catalog
  `"Czech Republic, <district>, <parish>, church records"`, author `"State Regional Archive. Třeboň"`; books ending
  after ~1925 are locked and DigiArchiv's volunteer indexes are not on FS) or let the user send screenshots/exports.
- **Finding the parish of a small village:** open `https://digi.ceskearchivy.cz/<Village>` (no diacritics or spaces,
  e.g. `RatiborskeHory`) — the parish is listed under **"Historické údaje"** (*farní úřad*). Always verify the village
  and district (`Buk` → `Bukovka` trap); small hamlets appear only in the parish's book descriptions (and some
  village-specific books only appear when searching the parish's book titles).
- **Permalink & volunteer hints:** `https://digi.ceskearchivy.cz/<book>/<image>`. Check volunteer name indexes (`"Rejstříky"`)
  and user notes on the scan (`"Index | Poznámky uživatelů"`).
- **Read everything on one scan at once:** every display (even clicking Back!) reloads `iframe[name=ram_obsah]` with a
  fresh token and re-downloads all tiles.
- **Zoomify snippet:** take a CSS-scaled window screenshot (**in Claude in Chrome, multiply pixel coordinates from the
  screenshot by `window.innerWidth / screenshotWidth`!**), zoom in, capture at device resolution into
  `work/trebon_<book>_<image>.png`, and crop bars off with `crop.py`:
  ```js
  async () => {
    const [x0, y0, x1, y1] = [185, 688, 590, 795];   // entry corners in CSS px
    const f = document.querySelector('iframe[name=ram_obsah]'), d = f.contentDocument, vp = f.contentWindow.Z.Viewport;
    if (!d.getElementById('genealogy-hide')) d.head.insertAdjacentHTML('beforeend',
      '<style id="genealogy-hide">#navigat_b,#thumbs_b{display:none!important}</style>');
    const r = f.getBoundingClientRect(), z = vp.getZoom(), c = vp.calculateCurrentCenterCoordinates();
    const W = vp.getViewW(), H = vp.getViewH();
    const img = (x, y) => ({x: (x - r.left - W / 2) / z + c.x, y: (y - r.top - H / 2) / z + c.y});
    const a = img(x0, y0), b = img(x1, y1);
    vp.zoomAndPanToView((a.x + b.x) / 2, (a.y + b.y) / 2, Math.min(W / (b.x - a.x), H / (b.y - a.y)));
    await new Promise(ok => setTimeout(ok, 6000));
    return location.href;
  }
  ```
- **Volume key:** `trebon_<book>` via `write.py volumes`. Civil registers (1920–1945) are under district towns; great-estate
  land books under `"Pozemkové knihy"` (check the seat of the manor too).

## SOA Plzeň (Porta fontium, `portafontium.eu`) – `tools/portafontium.py`
- **Registers:** `portafontium.py village "<village>"` (grouped by parish; filter homonyms by the villages column),
  `portafontium.py parish <parish>` (name or URL slug such as `dolni-bela`; district suffixes like `plana-ps`),
  `portafontium.py info <book>` (reference, cover text, village folio breakdown),
  `portafontium.py image <book> <image> work/x.jpg [preview] [x0,y0,x1,y1]` (full IIIF image in 1 request, cached for
  offline cropping; note filenames carry folio numbers `…_0450` = fol. 45, whereas `<image>` is the 1-based thumbnail
  number), `link <book> <image>`, `volume <book>` (key `pf_<book>`).
- **Land books and urbaria (`/amtsbuch/`):** Porta fontium hosts manorial land registers (*gruntovní / pozemkové knihy*)
  and urbaria of SOA Plzeň and its district archives (Klatovy, Domažlice, Tachov…). Find the book in a browser
  (`Search → Official books`, filter by municipality and book type), then pass either its full URL or `<archive>/<fonds>/<book>`
  (e.g. `soap-kt/am-kolinec/k05`) directly to `portafontium.py info`, `image`, `link`, and `volume` (volume key
  `pf_soap-kt_am-kolinec_k05`). **Never read dense 18th-century land books from a browser window screenshot** — download
  the full scan with `portafontium.py image` and read in narrow 3–4 line grayscale contrast strips (`../registers.md`).
- **Pace:** `robots.txt` asks for `Crawl-delay: 10`; `polite.py` enforces 10 s automatically. `book_map.py pf` and
  `contact_sheet.py pf` work out of the box.

## SOA Praha (eBadatelna, `ebadatelna.soapraha.cz`) – browser only
- **Browser rules:** CLI downloading is forbidden (`robots.txt` + automated traffic limits since Nov 2026); follow
  `../browser_archives.md` (`>= 10 s` explicit wait, Playwright **single tab**, stop immediately and run
  `polite.py stop ebadatelna.soapraha.cz "limited in browser"` on any restriction page).
- **Search & descriptions:** in Matriky type the village minus its last letter (`browser_type`) and type the final
  letter with `slowly` so `.ui-menu-item` autocomplete opens. Book detail `/pages/MatrikaPage/matrikaId/<id>` (archival
  documents `/pages/ArchivaliePage/archivalieId/<id>`) lists village page layouts (truncated at ~250 chars; full village
  list in `"Lokality"`, plus attached sections for illegitimate births or stillbirths).
- **Save full scan once to cache, work from disk:**
  1. Check cache first: `python3 -I tools/cache.py find "https://ebadatelna.soapraha.cz/d/<matrikaId>/<image>" --preview work/preview.jpg`.
  2. Otherwise open `/d/<matrikaId>/<image>` (or `/a/<archivalieId>/<image>`), wait for `#scanImage`, save via
     `browser_evaluate` (`filename: "work/ebad.json"`):
     ```js
     () => {
       const im = document.getElementById('scanImage');
       if (!im || !im.complete || !im.naturalWidth) return 'image still loading – try again in a moment';
       const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight;
       c.getContext('2d').drawImage(im, 0, 0);
       return JSON.stringify({w: c.width, h: c.height, url: location.origin + new URL(im.src).pathname.split(';')[0],
                              data: c.toDataURL('image/jpeg', 0.92)});
     }
     ```
     then run `python3 -I tools/cache.py save work/ebad.json --preview work/preview.jpg`, and cut offline crops with
     `python3 -I tools/ebadatelna.py image <matrikaId> <image> work/x.jpg [preview] [x0,y0,x1,y1]` (`a-image` for `/a/`).
- **eBadatelna traps:**
  - **Shifting folio offsets & `"Continuatur"`:** the scan ↔ folio offset often shifts within a single multi-village book;
    sample 2–3 pairs and interpolate with `python3 -I tools/folio.py 14=5r 31=13v 20r` (`--page` for page numbers). A
    note `"Continuatur … Folio 181"` means the village section continues at another folio.
  - **Blank-scan placeholder:** a white `1728×1152` image framed in black is an archive marker for an unfilmed/missing
    opening, **not** a server error.
  - Faded microfilms: use `--contrast` on `crop.py` / `verify.py`. Daily maintenance runs around 04:44 and outages are
    common ~22:45–00:45 and ~02:00. Volume key: `ebad_<matrikaId>` (`ebad_a_<id>`).

## SOA Litoměřice (`digi.soalitomerice.cz`) – browser + `tools/soal_zoomify.py`
Same Digitální badatelna software and `vysledekDetail` session trap as ZA Opava below, except `images.soalitomerice.cz`
still allows `tools/soal_zoomify.py`.
- Let the ~15 s entry check pass in the browser, click **Matriky**, enter the village in **"Místo / Lokalita"** (never
  the main full-text box), switch results per page in one step, click the volume, and **verify the reference code and
  `"Územní rozsah"`** on the detail page.
- Extract image URLs on `actualDetailTab=attachmentsImg` **only for the few scans you actually read**, sequentially with
  a `3 s` pause (`Promise.all` or >25–100 fast clicks triggers a 35-minute `"!"` HTTP-200 block of ~116 bytes), then
  download via `python3 -I tools/soal_zoomify.py "<full image URL>" 0 work/x.jpg`.
- Collection **NAD 240** holds manorial land books from other regions too (filed where the last manor owner resided).

## ZA Opava (`digi.archives.cz/da/`) – user's real Chrome (or FamilySearch backup)
- **Border check:** villages around Litovel and Olomouc belong to **ZA Opava**, not MZA Brno.
- **Browser requirement & Terms of Use:** `digi.archives.cz/da/` uses Radware bot protection (`robots.txt` `Disallow: /`,
  `images.archives.cz` `403`/`404` to scripts). **Do not use Playwright** (since Nov 2026 Radware loops endlessly on
  `"Verifying your browser…"` after CAPTCHA) **or built-in app browsers** (`"Anomaly detected"`). Use **the user's real
  Google Chrome** (`Claude in Chrome` `/chrome` or `Chrome DevTools MCP` `--autoConnect`, window `>= 1400×900`, foreground
  tab; user solves any CAPTCHA — see `../browser_archives.md`).
  Explain the portal's automated-browsing notice to the user and let **the user decide** whether to proceed at human
  pace (`>= 10 s` wait) or use **FamilySearch** / manual user screenshots instead.
- **Finding registers (NAD 165):** individual `"Farní úřad X"` fonds are often unprocessed; registers live in
  `"Sbírka matrik Severomoravského kraje"` (**NAD 165**). Filter by the **Matriky** icon + `"Datum od – do"` (e.g.
  `1680–1873` to exclude hundreds of modern civil books) + `"Místo / Lokalita"`. When full-text returns schools or maps,
  enter the **"Inventární číslo"** (= `"vol. NNNN"` from the FamilySearch catalog).
- **Never open `vysledekDetail/<id>` directly:** it shows whichever result sits in the current session, not `<id>`! Use
  `https://digi.archives.cz/da/permalink?xid=<id>` (in an already-verified browser) or click in the results, **always
  verify the reference code and book title on the page**, and immediately save `entityuuid`
  (`document.querySelector('[entityuuid]').getAttribute('entityuuid')`, not always a UUID!) plus `select.getScanSelect
  option` values (`"N%20uuid"`). Direct session-independent scan URL:
  `https://digi.archives.cz/da/showZoomifySeparate?imageNumberSeparate=N&myEntityUuid=<entity>&myImageUuid=<uuid>`.
- **Reading Method A – Full scan from Chrome's disk cache (zero extra archive requests, macOS 10 h TTL):**
  1. Check cache first: `python3 -I tools/cache.py find "<showZoomifySeparate URL>" --preview work/preview.jpg`.
  2. Open the `showZoomifySeparate…` URL in Chrome and pan across the page at human pace (`2.5 s` per view):
     ```js
     await new Promise(r => setTimeout(r, 3000));
     const z = 0.5;   // use 1 for full resolution (4x more tiles) on hard Kurrent passages
     const [W, H, vw, vh] = [Z.imageW, Z.imageH, Z.viewerW, Z.viewerH];
     const sx = vw / z, sy = vh / z, nx = Math.ceil(W / sx), ny = Math.ceil(H / sy);
     const mid = (n, i, s, D) => n === 1 ? D / 2 : Math.min(D - s / 2, s / 2 + i * s);
     for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
       Z.Viewport.zoomAndPanToView(mid(nx, i, sx, W), mid(ny, j, sy, H), z);
       await new Promise(r => setTimeout(r, 2500));
     }
     [Z.imagePath, W + 'x' + H, nx * ny + ' views']
     ```
  3. Assemble from Chrome's cache:
     `python3 -I tools/cache.py from-chrome "<showZoomifySeparate URL>" <Z.imagePath> <W>x<H> work/x.jpg --preview work/preview.jpg`
     (add `--full` when `z = 1`), then cut the entry with `tools/crop.py`.
- **Reading Method B – Zoomed entry screenshot fallback** (Windows or non-Chrome browsers): on `showZoomifySeparate`,
  zoom to the entry (`Z.Viewport.zoomAndPanToView(x, y, 0.5)` or `1`), wait 2–3 s, move the cursor to the window edge,
  and capture the clean entry region without browser UI or minimap. Never fetch tiles via custom `fetch()` / `new Image()`.
- **Daily limit & blocks:** zero `fetch()` calls (even on permalinks!). Expect roughly **20–50 images/day** (resets
  after midnight); on `"Přístup zablokován!"` or `"Access blocked"` stop for the day (`polite.py stop digi.archives.cz
  "daily limit"`). Note: a `"Server Exception"` immediately after solving a CAPTCHA (`/da/human/verify`) is usually a
  redirect glitch — reload `/da/` or open a fresh tab once before treating it as a limit.
- **Same books on FamilySearch:** ZA Opava registers (`217000010-…` in collection `1804263`) and Opava/Olomouc land
  books (`"Land Records, 1450–1889"`) are on FamilySearch without CAPTCHA. Match `"vol. NNNN"` = ZA Opava inventory
  number, **verify page/year/two names** (scan offsets vary book by book), and cite the image you actually read.

## AHMP Prague (`digi.ahmp.cz/pragapublica/`) – user's real Chrome
- **Old `katalog.ahmp.cz` closed on 30 Nov 2026.** The old `ahmp_search.sh`, `ahmp_scan.py`, and `ahmp_parse.py` scripts
  have been retired and removed (verify any old `katalog.ahmp.cz/pragapublica/permalink?xid=…` redirects when revisited).
- **New Archivní katalog (`https://digi.ahmp.cz/pragapublica/`):** runs the **exact same software and Radware protection
  as ZA Opava** (`robots.txt` `Disallow: /`, `polite.py` forbids scripts). Use **the user's real Chrome** (`/chrome` or
  Chrome DevTools MCP `--autoConnect`, `>= 10 s` wait), apply the same Terms-of-Use user decision, and observe the same
  `vysledekDetail` session trap and `showZoomifySeparate` workflow.
- **Finding the right Prague parish & assembling scans:**
  - Prague registers 1890–1940 mostly lack indexes and span dozens of parishes — **check `tools/prague_police.py` first**
    to pinpoint residence and dates, and identify the parish by house number (inner Prague) or suburb using AHMP's street
    and house tables at `https://www.ahmp.cz/index.html?mid=75`.
  - Search via the **Matriky** ("Sbírka matrik") tile + **"Místo / Lokalita"**.
  - **Assemble immediately (1-hour cache TTL):** Chrome caches tiles from `digi-images.ahmp.cz` for **only 1 hour** —
    run `python3 -I tools/cache.py from-chrome "<showZoomifySeparate URL>" <Z.imagePath> <W>x<H> work/x.jpg --preview work/preview.jpg`
    right after panning the page (zoomed UI-free screenshot only as fallback).

## MZA Brno (`www.mza.cz/actapublica/`) – browser only, strict daily budget
- **Pacing & conservative public budget:** MZA blocks CLI image downloaders (Altcha check + tokenised tiles; never use
  built-in desktop app browsers, which get instant `403`, and never use `actapublica.eu`, which does not belong to MZA).
  Wait at least **`15 s`** explicitly between scans and budget **`10–15 images per day`** by default (`../browser_archives.md`).
  The limit is counted per IP address across a multi-day window (shared with the user's normal browser, and every zoom
  counts). Select exact target scans first using HTML book search (`python3 -I tools/polite.py curl -s
  "https://www.mza.cz/actapublica/matrika/hledani?typ=obec&search_by_obec=<village>&page=<n>"`, 20 per page; note book
  number != `detail/<id>`), `"Části matriky"` ranges, and separate index volumes.
- **Reading in OpenSeadragon (`viewer`):** page inside the open viewer (`viewer.goToPage(n - 1)`) so previously viewed
  scans come from browser cache without re-fetching tiles; avoid huge full-resolution windows (`503`).
  - **Do NOT request IIIF full images** (`iipsrv.fcgi?IIIF=…/full/full/0/default.jpg`) — MZA returns HTTP **`403`** even
    when tiles return `200`. Zoom to the entry via `vp.fitBounds(...)` inside `.openseadragon-container` (snippet in
    `../browser_archives.md` / CSS coordinates → `crop.py`), or share the permalink `…/matrika/detail/<id>?image=<file>.jp2`
    (image 16 → `…-00160.jp2`) with the user.
- **Blocks vs `410`:** white image with tile `403`/`429` = **stop immediately** (`polite.py stop www.mza.cz "tile 403"`),
  pause at least a full day, and **never switch network, VPN, or mobile data**. A tile returning **`410`** is merely an
  expired token — reopen the `?image=…jp2` permalink once.
- **Moravian censuses (1857–1921)** live at `https://www.mza.cz/scitacioperaty/digisada/search` (same `viewer` and
  10–15/day IP budget; scan 1 lists house numbers, vertical birth-date columns need 90° rotation); **Moravian stable
  cadastre sheets** open in the MZA viewer under fond D 9 (1830s original + 1870s revision).

## Prague police registrations 1850–1914 (National Archives) – `tools/prague_police.py`
- Family registration cards (head, wife with birth year/place, children, addresses, often marriage note):
  `python3 -I tools/prague_police.py Kolar [Jan] [1850] [1870]` (first 20 hits without browser — narrow your query),
  `prague_police.py card <no.> work/card.jpg Kolar [Jan] [1850] [1870]` (handles uppercase/lowercase `.jpg`/`.JPG` scan
  links and numbers > 20; prints citation and permalink). Does not cover suburbs merged into Prague in 1922 (Smíchov,
  Vinohrady, Žižkov, Karlín…) and does not record religion.

---

## Newspapers, regional digital libraries, and offline books
- **Kramerius (`tools/kramerius.py`) — NKP, ČDK, regional libraries & Military Library:**
  - **National Library (NKP, default):**
    `python3 -I tools/kramerius.py 'text_ocr:"Jan Novák" AND datum_begin:[1860 TO 1920]'`
    (automatically expands `datum_begin` with `rok` so periodical issues are not silently dropped; ignores diacritics;
    use proximity `"word1 word2"~10` and for pre-1945 Fraktur on words `>= 7` chars try
    `text_ocr:Word~1 AND NOT text_ocr:Word`).
  - **Czech Digital Library (ČDK) & 5 regional libraries outside ČDK (`--library`):**
    `kramerius.py 'text_ocr:("Holice" AND "Novák")' 30 --library all` (or `vkol`, `mzk`, `cuni`, plus non-ČDK regional
    portals `kvkli` Liberec, `kkvhb` Vysočina, `cbvk` South Bohemia, `svkpk` Plzeň, `svkos` Ostrava — essential for
    district weeklies, official gazette *Feilbietung* auctions, and local *Vlastivěda*). Check surviving newspaper runs
    first in the Union Catalog `aleph.nkp.cz` (database `SKC`).
  - **Military Digital Library (`--army`):** `kramerius.py --army 'text_ocr:"Nowak Johann 1885"~15' 20`.
  - **Discovery & licence inspection:** `--titles` (hit counts grouped by newspaper/book title),
    `kramerius.py books <place_stem>` (monographs matching a place stem), `kramerius.py pages <uuid|url> [--pid]`
    (public vs DNNT vs in-library page counts), `kramerius.py authors <uuid|url>` (MODS author + copyright expiry
    `death_year + 71`), `kramerius.py text <uuid|url> ['regex']` (UTF-16-safe OCR), `--image <uuid|url> work/x.jpg`.
- **DNNT (`tools/dnnt.py`) — 20th-century out-of-commerce print:** `dnnt.py search '<query>'` and
  `dnnt.py context <pid> '<words>'` (OCR snippets are clues, never `doc`). Full pages readable only by the logged-in user
  at **`ndk.cz` (without `www`)** — **read and take page notes only; never download or print**.
- **Offline books & tables of contents (`tools/libraries.py`):**
  `python3 -I tools/libraries.py "<book title>" ["<author>"]` queries **Knihovny.cz** (Czech Union Catalog holding
  libraries; `polite.py` enforces its 30 s `Crawl-delay`) and the **German National Library (DNB)** for scanned
  **table-of-contents PDFs** (`TOC PDF`) so you can verify whether an offline book covers your village before borrowing.
  For German-language *Heimatbücher* also use `tools/heimatbuch.py` (`../../methodology/beyond_registers.md`).
- **Austrian press & WWI casualty lists:** `tools/anno.py` (`--losses`) and `tools/anno_snap.py` (`../portals.md`).

---

## Older sources, cadastral & military maps, and Czech heritage portals

- **1651 List of Subjects by Faith (*Soupis poddaných podle víry*):** whole households with ages by manor; free PDF
  e-books on `nacr.cz` (Publications → E-books) and in NDK/DNNT. Check the volume's introduction for surviving manors.
- **1654 Bohemian Tax Roll (*Berní rula*) – `tools/bernirula.py`:**
  `python3 -I tools/bernirula.py volumes`, `bernirula.py village "Holice"`, `bernirula.py search '<query>' [BR10|GR|…]`,
  `bernirula.py context <vol> <page> '<query>'`, and `bernirula.py batch <file>` search OCR snippets of the General
  Index (`GR`, which also cross-references the 1651 list) and regional volumes in NKP Kramerius with local caching in
  `work/br/cache`. Revisitations (1670s–80s, NA NAD 53), Theresian cadastre (NAD 54), and Josephine cadastre (NAD 55):
  inventories in VadeMeCum NA.
- **National Archives Digital Reading Room & VadeMeCum (`digitalnibadatelna.nacr.cz`, `vademecum.nacr.cz`):**
  `robots.txt` has `Disallow: /` and a browser human-verification gate (`polite.py` forbids scripts). Browse finding
  aids and online scans **in the user's Chrome only** (`../browser_archives.md` — **never run custom tile-downloading
  scripts**). Order official reproductions from NA by e-mail (`data/archive_requests.md`) or photograph originals free
  in person at the Prague-Chodovec reading room (booking via `archiv.gov.cz/ndb`).
- **Land books (*gruntovní / pozemkové knihy*):** key to 17th–18th century farmers (search **through the manor**, not
  the parish — check `tools/narp.py "Velkostatek <manor>"` and `theses.cz`). Online at SOA Plzeň (`portafontium.py`
  `/amtsbuch/`), partly SOA Praha, SOA Třeboň, ZA Opava, ARON / MZA ARON, and FamilySearch (`"Land Records,
  1450–1889"` and `"Urbarios Zamrsk"` — always verify image 1 because FS village labels are often wrong).
- **ČÚZK Archival Maps, Aerial Surveys & RÚIAN – `tools/cuzk_maps.py`:**
  Full workflow in `../../methodology/house_history.md` and `../../methodology/cadastre_legend.md`:
  - `cuzk_maps.py sheets "Holice 112" | lat,lon` — 1827 cadastral territory, original maps, imperial imprints,
    indication sketches (*indikační skici* — **red** inside building = house no., **black** = building plot no.; `"N° 35
    Surname"` on fields = belongs to house no. 35; yellow = timber, pink = masonry), 1883–1956 register maps, and
    **1845/1948 cadastre-wide land-use summaries**.
  - `cuzk_maps.py rasters <stable|skici|nonstable> "<pattern>"` and `cuzk_maps.py export <service> <id> work/x.jpg [x0,y0,x1,y1] [width_px]`.
  - `cuzk_maps.py map <pk|originalni_mapy|cisarske_otisky> "Holice 112" work/pk.jpg [radius_m] [px]` — georeferenced
    S-JTSK layers (`pk` ~1900–1950 aligns with modern parcels).
  - `cuzk_maps.py series "Holice 112"` — all archival map series covering the spot (SM5, 3rd Military Survey, S-1952
    1:5000–1:25000, ZM10).
  - `cuzk_maps.py lms "Holice 112" [--preview]` — 1930s–1960s aerial survey flight years (`--preview` saves ±400 m study
    crops into `work/lms/`).
  - `cuzk_maps.py cenia50 "Holice 112" work/1953.jpg` (1952–54 historical orthophoto) and
    `cuzk_maps.py orthophoto "Holice 112" work/now.jpg` (current ČÚZK orthophoto).
  - `cuzk_maps.py ruian "Holice 112"` — today's RÚIAN address, parcel, WGS 84 & S-JTSK coordinates (never look up
    current living owners behind CAPTCHA at `nahlizenidokn.cuzk.gov.cz`!).
  - Mark houses cleanly with `tools/ellipse.py` (manual, `--inside`/`--outside` neighbor-safe fit, or `--parcel "st. 12"`
    via ČÚZK INSPIRE WFS) or `cuzk_maps.py circle`, and curate ancestral homes via `tools/houses.py` (`data/houses.json`).
- **Habsburg Military Surveys (1st, 2nd, 3rd) & Müller's Maps – `tools/geolab.py`:**
  `python3 -I tools/geolab.py index <1vm-ce|1vm-mo|1vm-sl|2vm-ce|2vm-mo|3vm-25|mul-ce|mul-mo> work/idx.jpg`,
  `geolab.py sheets <series>`, and `geolab.py export <series> <sheet> work/map.jpg [x0,y0,x1,y1]` stitch full-resolution
  crops via ImageMagick (cite Austrian State Archives sheet code + Geolab UJEP).
- **Czech heritage, museum, mill & grave web portals (browse in browser — no CLI scrapers):**
  - **NPÚ Heritage Catalogue** (`pamatkovykatalog.cz`) & **MIS/Carmen** (`iispp.npu.cz`): churches, parsonages, manors,
    mills, and protected farmsteads (`robots.txt` disallows AI agents — **user searches in browser**; cite `NPÚ,
    Památkový katalog, cat. no. …`, CC BY 4.0 text, link photos only).
  - **eSbírky** (`esbirky.cz`): museum postcards and village photos (publish only PDM/CC0/CC BY/CC BY-SA items with full
    museum citation; link unlabelled items). Also check universal `tools/commons.py`, `tools/akon.py` (Austro-Hungarian
    postcards 1896–1925), and `tools/europeana.py`.
  - **Watermills:** `vodnimlyny.cz` (mill holders from 1651 to the 20th century).
  - **Industrial Topography:** `industrialnitopografie.cz` (breweries, sugar mills, glassworks, textile factories).
  - **Vanished Municipalities:** `zanikleobce.cz` (post-1945 borderland villages, flooded valleys, military areas).
  - **Military & War Graves:** Ministry of Defence war graves (`evidencevh.mo.gov.cz`), `vets.cz`, VÚA-VHA fallen and
    legionnaire databases (`vuapraha.cz`; 1865–1886 *Grundbuchblätter* in Prague, ~1820–1864 in Kriegsarchiv Vienna /
    FamilySearch cat. `489271`, **1887–1898 largely destroyed**), and municipal cemetery passports (e.g. `gisonline.cz`).
- **WWII persecution (1938–1945):** `tools/holocaust_victims.py` (`holocaust.cz`) and `tools/persecuted.py`
  (`pamatnik-terezin.cz/databaze`) — user must personally accept terms first via `! python3 -I tools/<tool>.py consent`;
  `tools/arolsen.py` (`../portals.md`); oral history at `pametnaroda.cz`.
- **Sudeten Germans & post-1945 displacement:** registers stayed in Czech archives; 1946 transport lists are in district
  archives (ONV/MNV fonds, plus VÚA NAD 2352); *Heimatortskartei* (HOK), *Gemeindeseelenlisten* (searchable by user at
  `archivportal-d.de`), and *Lastenausgleich* files are at Bundesarchiv Bayreuth (fond B 530; note the Bayreuth reading
  room is under renovation with reopening announced for 1 Jan 2028 — check current written-inquiry rules).
- **Surname distribution today:** `kdejsme.cz` (bearers per district).

---

## FamilySearch tips for Czech and Slovak registers
Full FamilySearch workflow and `$dist` caching via `tools/cache.py save`: `../portals.md` and `../browser_archives.md`
(Playwright **1 tab only**, user logs in).
- **Filter record search by `f.collectionId`:** add `f.collectionId=1804263` (*Czech Republic, Church Books*) or
  `f.collectionId=1554443` (*Slovakia Church and Synagogue Books*) so searches return actual register entries rather
  than user trees. Note: marriage dates sit in `relationships[].facts` (not on the individual), and `q.anyPlace` with
  `exact` matches only the principal person of the record, not parents.
- **Waypoint vs full film (`/search/film/<DGS>`) & `?i=N` numbering:** `?i=N` in the URL is 0-based (`Image - 1`), and
  collection waypoints often number images differently — or omit older volumes — compared with the full microfilm
  `/search/film/<DGS>`. Always cross-check the FamilySearch **Catalog** + `/search/film/<DGS>` before concluding a book
  is not online, verify the actual year on the scan (waypoint year labels are frequently wrong), and note in
  `data/volumes.json` which numbering applies.
- **Thumbnail `403` vs real block:** scripts outside a logged-in browser always get `403`, and `"Image Restricted"`
  means contractual lock (viewable only at an archive or FamilySearch Center), **not** an IP ban. True rate limiting on
  FamilySearch returns HTTP **`429`** after rapid bursts — stop immediately if `429` appears.

---

## Slovakia and historic Kingdom of Hungary (until a separate guide exists)
Part of the Kingdom of Hungary until 1918; look up Hungarian, German, and Slovak village names in the *Helységnévtár*
(1877 / 1913) before searching.

- **Church registers (from 1592) & pre-1783 Protestants:** held in Slovak state archives (*Zbierka cirkevných matrík*,
  PDF inventories on `minv.sk`) and filmed up to ~1895 on FamilySearch (collection `1554443`; search catalog via
  `q.keywords=Farský úrad <village>`, `Grécko-katolícka …`, `Evanjelická …` — `q.place` often misfires; check the film
  table because `"1762–1927"` usually holds B/M/D only to **1895** and confirmations thereafter).
  - **Before ~1783 (pre-Toleration):** Lutheran and Reformed baptisms and marriages in Upper Hungary were recorded inside
    the **Roman Catholic** parish register (mothers often appear without maiden surnames), whereas Reformed parishes
    often kept burial registers covering members across filial villages. Rusyns listed as Orthodox after 1950 have older
    entries in Greek Catholic books.
- **Civil (state) registers from 1 Oct 1895:** introduced under Hungarian law. In Slovakia, volumes stay at the registry
  office for 100 years from the last entry (extracts restricted to direct family + siblings/niblings under Act 154/1994
  Coll. § 18; church books in state archives open 90 years after the entry under Act 395/2002 Coll. § 13). Note that
  **Hungarian civil registers from Oct 1895** filmed and indexed on FamilySearch also cover border municipalities of
  southern and eastern Slovakia.
- **Hungarian National Archives tax censuses & urbaria – `tools/mnl.py`:**
  Covers the entire historic Kingdom of Hungary (present-day Slovakia, Hungary, Burgenland, Transylvania, Subcarpathia)
  on `adatbazisokonline.mnl.gov.hu` while respecting `robots.txt` and `tools/polite.py`:
  - Databases (`--db`): **`1715`**, **`1720`**, and **`1828`** national tax censuses (*Országos összeírás*) plus
    **`e156`** (*Urbaria et Conscriptiones*, 16th–19th c. manorial urbaria and peasant lists).
  - Commands: `python3 -I tools/mnl.py search "<Village>" [--db 1715|1720|1828|e156|all]`,
    `mnl.py card <db> <id> [--surnames Name1,Name2] [--scans]`,
    `mnl.py download <db> "<Village>" [--output work/mnl/out.md]`, and instant zero-network search across cached cards
    via `mnl.py local "<Surname>"`.
  - **1828 census note:** 1828 cards use 32-character hexadecimal IDs and `/hwrview/1828/<HEX_ID>/` with built-in HTR
    name lines (`mnl.py` parses both); always verify HTR readings on the scan in the browser viewer before marking `doc`.
- **1767/68 Maria Theresa Urbarial Tabellae (*Úrbéri Tabellák*) – Hungaricana:** searchable by Hungarian county and
  village on `archives.hungaricana.hu` (**browser only** per `../browser_archives.md`, `>= 10 s` wait) — lists every
  serf (*jobbágy*) and cottager (*zsellér*) household with holdings and obligations.
- **Censuses 1869 & 1930/1940:**
  - **1869:** FamilySearch (`"Slovakia, Census, 1869"`, unindexed images; surviving regions mainly Bytča, Banská
    Bystrica, Nitra, Spiš/Šariš/Zemplín fragments).
  - **1930 (and 1940):** Slovakiana (`slovakiana.sk`) via `python3 -I tools/slovakiana.py search "Lopej" [--year 1930]`
    and `slovakiana.py sheet <id>` (`10 s` delay; `content.slovakiana.sk` disallows automated image scraping in
    `robots.txt`, and transient `502` responses are common — see `../browser_archives.md`).
- **Slovak grave portals:** *Virtuálne cintoríny* (`virtualnecintoriny.sk`), `cintoriny.sk`, and city GIS portals (e.g.
  `gisplan.kosice.sk`). Austro-Hungarian WWI casualty lists (`tools/anno.py --losses`) work for Slovakia too — search
  under the village's pre-1918 **Hungarian** name.

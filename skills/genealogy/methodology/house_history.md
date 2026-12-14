# Ancestral house (farmstead) histories – workflow

<!-- Adapted (MIT) from vzoha/dejiny-domu-skill v0.15–v0.18 (Vojtěch Žoha) and xsigik/rodokmen-skill (ancestral house
     pages), generalised for public European genealogy projects. -->

**Why trace the house:** when parish registers are silent or ambiguous (a missing baptism, an illegible leaf, two
namesakes in one village), trace the **holding** — who held the farm or cottage before and after the ancestor. Because
holdings usually passed within the family (to a son, son-in-law, or widow), the sequence of holders often reconstructs
the pedigree itself. On the website, curated houses get their own pages (`/houses/`, `/house/<slug>/`) with historical
maps, a dual-map opacity comparator, photos, residents, and linked records.

For general non-register sources see `methodology/beyond_registers.md`; for reading 19th-century Habsburg cadastral maps
see `methodology/cadastre_legend.md` (and `cadastre_legend.jpg` next to it).

---

## 1. Source ladder (work backwards from today)
Each layer yields the house number, the holder, and a pointer to the next older source. Adapt national registries to
your country (for Czech archives and ČÚZK tools see `reference/countries/czech-republic.md`).

1. **Modern cadastre & address register:** identify today's parcel number, coordinates (`lat, lon`), and cadastral
   municipality. In the Czech Republic: `python3 -I tools/places.py ruian "<address>"` (plus `nearby` for neighbouring
   house numbers and `parcels` for E/N meter offsets of building parcels) or `tools/cuzk_maps.py ruian "<address>"`.
2. **Modern land books (c. 1870–1950)** (folios, deed collections / *Grundbuch*): held at local cadastral offices or
   transferred to regional/district archives. Copies of land-book deeds from cadastral offices typically require
   verified identity (in person, official e-ID, or notarised signature); use a plain e-mail first only to confirm
   whether the books have already been transferred to an archive.
   - **Official gazettes & local newspapers (19th–20th c.):** court auctions (*Feilbietung*), foreclosures, probate
     notices, and property-transfer columns (e.g. *Besitzveränderungen* in German district papers) name the owner,
     village, and house number. Always confirm newspaper notices against the land book.
   - **Offline local histories & *Heimatbücher*:** check pre-1930 regional histories free on `archive.org` first; for
     printed monographs and house-owner directories (*Häuserverzeichnis*) search `tools/heimatbuch.py` (DNB) and
     `tools/libraries.py` (Czech Union Catalog + DNB table-of-contents PDFs).
   - **Post-1945 expulsions & confiscations:** for former German-speaking Central European regions, check the
     *Lastenausgleichsarchiv* (Bundesarchiv Bayreuth — private family/house inquiries reopen **1 Jan 2028**) and
     published 1946 transport lists (e.g. VSFF *transportlisten* alongside military archives).
3. **Censuses & population registers (19th–20th c.):** household sheets ordered by house number (e.g. Habsburg censuses
   1857, 1869, 1880, 1890, 1900, 1910, 1921; Belgian/Dutch *bevolkingsregisters*). Always download 1–3 following images
   too — the house header and household members are often split across pages (in 1857, servants appear in the
   *Fremden-Tabelle*; house owners are named consistently from 1910/1921).
4. **Parish & civil registers by house number (c. 1780–1900):** extract **all** B/M/D entries for that house number
   to build a complete household chronology. Remember that a register house number records residence, not necessarily
   where the event occurred.
5. **19th-century cadastral maps & parcel protocols** (e.g. Habsburg Stable / Franciscan Cadastre 1824–43, Napoleonic
   cadastres in Western Europe): indication sketches (house numbers in red; `"N° X"` on a field = owner of house no. X),
   imperial imprints, and re-survey maps (1869–82). Written parcel protocols (owner name + house number) are usually in
   national or regional archives. Check map symbols directly against `methodology/cadastre_legend.md` +
   `cadastre_legend.jpg` rather than guessing from memory.
6. **Late-18th-century cadastres** (e.g. Habsburg Josephine Cadastre 1785–89): holder, acreage, and early house number.
7. **Mid-18th-century tax cadastres** (e.g. Theresian Cadastre 1713–57 in Bohemia/Moravia; Caroline Cadastre 1721–90
   in Silesia): declarations, visitations, and manorial (*dominical*) vs. peasant (*rustical*) holdings.
8. **Manorial land books (c. 1550–1850):** continuous chain of transfers — purchase, inheritance, price, instalment
   payouts to siblings, retirement reserves (*Ausgedinge* / *výměnek*), orphans' shares. Read **backwards** from the
   last holder. Note that house numbers written in the heading were often added later; take the contemporary house
   number from registers or censuses of that period.
9. **17th-century tax rolls, subject lists & urbaria** (e.g. Bohemian *Berní rula* 1654 via `tools/bernirula.py`,
   1651 Serf List, Moravian *Lánové rejstříky* 1656–79, Hungarian 1715/1720 censuses & E 156 urbaria via `tools/mnl.py`,
   urbaria 1400–1700). Realistic bottom for landed farmers with surviving land books is around 1650; cottagers and
   smallholders usually appear later.
10. **Historical postcards and photographs (recommended for every curated house):** once a house is added to
    `data/houses.json`, search for **1–3 historical postcards or photos** of the house or its village via open
    collections (`tools/commons.py`, `tools/akon.py`, `tools/ddb.py`, `tools/europeana.py`), municipal archives, or
    browser-only heritage portals (see `reference/browser_archives.md`). Pick the highest watermark-free resolution,
    visually inspect every downloaded image, and record the exact source and licence. Never download read-only library
    (DNNT) images.

---

## 2. House numbers over time (a number ≠ the same building)
- **Introduction & renumbering:** in the Habsburg lands house numbering began in 1770–71; new houses received the next
  free number. Major renumberings happened around 1785–89, 1804–15 (towns), **1869–1910** (census-era revisions), and
  after municipal mergers. Land books from ~1871 stabilised numbering and are the strongest anchor.
- **Traps:** a demolished house's number could be reused for a new building elsewhere; a split farm produced two
  numbers; a new building on an old parcel could get a new number; Roman numerals marked Jewish quarters or separate
  hamlets; street (*Orientierungs-*) numbers are not a renumbering of conscription numbers.
- **Detecting renumbering (cheapest checks first):**
  1. A sudden village-wide shift of numbers in parish registers in one year while the order of neighbours stays intact.
  2. A clerk writes both numbers (*"alt 12 / neu 31"*) — extract every pair into a **conversion table**.
  3. Compare historical house counts from topographies (Schaller, Sommer, Kneifl, Ens, censuses) against the highest
     house number.
  4. Two anchor buildings on a map showing the same offset.
- **Dual numbering (e.g. Silesia):** the house number on the Stable Cadastre map may belong to a different series than
  the registers and censuses (e.g. 1921 census headers list both *Konskriptions- (alte) Nr.* and *Orientierungs-
  (neue) Nr.* — verify which series the sheets are sorted by before searching).
- **Identification rule:** linking a record to a house requires **two independent characteristics** (valid house number
  for that year + village, and holder or parcel). One match alone = `prob` with a note. Before declaring "the same
  house", list competing candidates. If one person appears under two numbers, document both possibilities (renumbering
  vs. moving) until a house-specific source decides.
- **Archive description ≠ exhaustive contents:** a missing house number or name in an archival folder description or
  register index proves nothing — it means "not documented here", not "did not exist".

---

## 3. Maps, anti-eyeballing verification & `data/houses.json`

### Anti-eyeballing rule for manual map crops
Whenever a georeferenced WMS layer does not cover a village and you export a manual crop (e.g. `cuzk_maps.py export
stable` or `geolab.py export` on the 1st Military Survey):
1. First download a georeferenced parcel/cadastral map (`cuzk_maps.py map pk <lat,lon>`) or modern orthophoto.
2. Match the exact parcel by **identical road bends, stream junctions, and cadastral boundary angles**.
3. On non-georeferenced military surveys (1st/2nd Military Survey via `geolab.py`), verify the **compass bearing and
   distance to at least two neighbouring settlements** from `lat, lon` before circling the house. Never place a circle
   solely by the label of the nearest village!
4. Visually inspect every saved map crop (`crops/<key>.jpg` and `sources/<key>.jpg`) to confirm the house is centred,
   the ellipse covers the right holding without hitting neighbours, and zero UI chrome or black borders remain.

### Recommended 4 baseline map layers
Aim for up to **4 chronological map layers** per house (as available for the country):
1. **18th-century military/regional map** (e.g. `first_military_1764` via `geolab.py` in Central Europe),
2. **19th-century cadastral map** (e.g. `stable_cadastre_1839` via `cuzk_maps.py` or national cadastre archive),
3. **Mid-20th-century aerial survey** (e.g. `aerial_1953` via `cuzk_maps.py cenia50` or regional orthophotos),
4. **Modern aerial orthophoto** (e.g. `orthophoto_today` via `cuzk_maps.py orthophoto` or national imagery).

To enable the **interactive dual-map opacity comparator** on `/house/<slug>/`, give at least two georeferenced maps the
exact same `extent: {"crs": "EPSG:5514", "bbox": [x0, y0, x1, y1]}` (or matching CRS/bbox) whose aspect ratio matches the
saved JPEG dimensions (`tools/check.py` verifies this automatically). Without matching extents, the website falls back
to a side-by-side gallery cleanly.

### Marking the house with an ellipse (`tools/ellipse.py`)
- Manual pixel ellipse: `python3 -I tools/ellipse.py work/map.jpg map_holice_112_ortho cx,cy,a,b[,angle] [--label "no. 112"]`
- Automatic from house/neighbour corners: `python3 -I tools/ellipse.py work/map.jpg map_key --inside "x,y ..." --outside "x,y ..."`
  (refuses to save if the ellipse touches a neighbouring building unless `--force` is passed, e.g. for row houses).
- Czech ČÚZK WFS parcel polygons: `python3 -I tools/ellipse.py work/map.jpg map_key --parcel "st. 12; 14/2" [--bbox x0,y0,x1,y1]`
  (reads `maps[].extent` from `data/houses.json` automatically for EPSG:5514 maps).

### Schema (`data/houses.json`) & workflow tools
1. Discover recurring houses in your tree: `python3 -I tools/houses.py analyze [--min 3]`
2. Add or edit a house via `python3 -I tools/write.py houses <slug> work/house.json`:
   ```json
   {
     "slug": "holice-112",
     "village": "Holice",
     "house_no": "112",
     "alt_house_no": [],
     "title": "Holice no. 112 – The Novák Forge",
     "side": "paternal",
     "line": "Novák",
     "building_type": "forge and homestead",
     "building_type_hist": "cottage with smithy",
     "standing_today": true,
     "status": "verified",
     "lat": 50.0662,
     "lon": 15.9864,
     "address": "Holice 112",
     "description": "Two to four readable sentences about the house and the generations who lived there.",
     "architectural_note": "Optional note on parcel layout, building material, or later rebuilds.",
     "people": [8, 16, 32],
     "records": ["holice_baptism_jan_novak_1890"],
     "photos": [{"img": "photo_novak_forge_1925", "caption": "The forge c. 1925.", "date": "c. 1925", "source": "family album"}],
     "maps": [
       {"layer": "stable_cadastre_1839", "year": 1839, "img": "map_holice_112_cadastre_1839",
        "caption": "Stable cadastre 1839.", "source": "ČÚZK archive",
        "extent": {"crs": "EPSG:5514", "bbox": [-632150, -1061200, -631850, -1061000]}}
     ]
   }
   ```
   - `status`: `"verified"` or `"draft"`. Optional `pair` on `photos` groups then/now photo comparisons.
3. Validate curated houses and check for unlinked residents/records: `python3 -I tools/houses.py build` and
   `python3 -I tools/check.py`.

---

## 4. Tools summary (from project root; network via `tools/polite.py`)
| Tool | Purpose |
|---|---|
| `houses.py analyze` / `build` | Find recurring houses in `people.py`/`records.json`; validate `data/houses.json` |
| `ellipse.py` | Draw anti-aliased house ellipse onto maps (`sources/` + `crops/`), with neighbour-collision guard |
| `cuzk_maps.py` | Czech ČÚZK maps: `sheets`, `rasters`, `export`, `map` (`pk`/`originalni_mapy`/`cisarske_otisky`), `series`, `lms --preview` (reading only — never for public web), `cenia50`, `orthophoto`, `ruian`, `circle` |
| `places.py ruian/nearby/parcels` | Czech RÚIAN address lookup, nearby house numbers, building parcel E/N meter offsets |
| `geolab.py` | Habsburg 1st/2nd/3rd Military Surveys & Müller maps (`sheets`, `index`, `export`) |
| `narp.py` | Czech National Archival Portal — locate municipal, manorial (*Velkostatek*), and guild fonds before writing |
| `bernirula.py` | 1654 Bohemian Tax Roll (*Berní rula*) & General Index snippets (cached locally) |
| `mnl.py` | Hungarian National Archives 1715/1720/1828 censuses & E 156 urbaria (Hungary, Slovakia, Burgenland…) |
| `kramerius.py`, `libraries.py`, `heimatbuch.py` | Digital libraries (`books`, `--titles`, `pages`, `--library`), union catalog + DNB TOC PDFs, *Heimatbücher* |
| `commons.py`, `akon.py`, `ddb.py`, `europeana.py` | Open-licence / public-domain historical photos, postcards, and drawings across Europe |

Remember: findings from external portals and tools are **clues** until verified on an original record; living people
and recent data (~50–100 years) always require the user's review (`reference/privacy.md`).

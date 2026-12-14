# Where to look when the registers are silent

<!-- Adapted (MIT) from:
     - micl79/rodokmen-skill, skills/rodokmen/reference/souvislosti.md (Jindřich Šaršon, Michal Kos) – sections on
       context from the data, other sources, the manor, Napoleonic and military sources;
     - zbysekvoda/rodokmen-plus, skills/rodokmen-plus/reference/portaly.md and metodika.md (Zbyšek Voda) – older
       sources, land registers, mills, cadastres, WWI soldiers, Matricula/Vienna, Slovakia/Hungary, expulsion,
       hand-downloaded books, dead ends, milestones;
     - the experience of a long family project (about 400 log entries), generalised.
     Rule: everything outside the registers is a CLUE – a person becomes `doc` in data/people.py only from an entry
     read on an image; otherwise prob/fam. -->

How to read this: sections follow a **question**. For each source: **where** · **what it gives** · **online or
offline**. Concrete archives, portals and reference numbers are in `reference/countries/<country>.md`; browser-only
portal rules in `reference/browser_archives.md`; house-history workflows in `methodology/house_history.md`; village
chronicles in `methodology/village_chronicles.md`. Offline sources go into `data/offline_sources.md`, questions to an
archive into `data/archive_requests.md` (**one e-mail per institution; until it replies, no further e-mail** – collect
new points for the reply).

---

## 0. Before you start – context from the data you already have (no new archive)
1. **Network of godparents and witnesses** (`python3 -I tools/godparents.py`) – godparents were often relatives. The
   godparents of a baptism can prove that a man recorded under a farm name is the same as a man recorded under his
   surname.
2. **The house as a thread** – list all entries of one house number by year; whoever lived in the house before the
   ancestor is often the father-in-law. Beware of **renumbering** (keep a table house → holder by year).
3. **Siblings as a shortcut** – a sibling's marriage or death often states what your entry left out.
4. **Age as a filter, not a fact** – at deaths of old people it is often exaggerated by 5–15 years; look for the
   baptism from −10 to +3 years, at marriage ±3.
5. **Farm names** – surnames were written after the holding ("X or Prima", *vulgo*, *dit*): look for all aliases and
   the list of holders of the farm (tax rolls, cadastres).
6. **Contradictions as a clue** – two different mothers' names among siblings = a second marriage, or another couple
   with the same names. Do not merge silently; open a case (`tools/cases.py`).
7. **The whole parish at once** – read the index under the letter completely and reconstruct families; an index line
   is only a candidate.
8. **What has been searched** – `python3 -I tools/searched_books.py <surname>` and `--book <ref>`, so nothing is
   searched twice.

---

## 1. "Who was the father, when the register is silent?" (baptism not found, the register starts late, a leaf is illegible)
| Source | Where | What it gives | Online / offline |
|---|---|---|---|
| **Neighbouring and mother parishes, chapels of ease** | the country's register portal | parish membership changed (new parishes, filial churches); a village was sometimes recorded by another parish | online |
| **Separate indexes** | register portals, FamilySearch | summary over decades, often into the 17th century; may survive where the book did not | online |
| **Burial or marriage of a child** | D and M registers | the father's name at a child's burial, "daughter of the late X" at a bride's marriage | online |
| **Illegitimate sections and legitimations** | special sections of books, margin notes | the father added later, godparents | online |
| **Registers at the edge of legibility** | full-resolution image | – | online, then **the original under a UV lamp** in the archive. Try `tools/enhance.py --strips` (blur + division by the background of a downscaled copy + levels per strip); for show-through only raise levels. List the leaves in `offline_sources.md` |
| **Land / manorial books** | manorial or court collections | transfer of the holding "bought from his father", marriage contracts, siblings with shares | mostly **offline**; parts on FamilySearch (catalog → Land and property) |
| **Orphans' books and guardianship records** | manorial / court collections, orphan chambers | guardians, children with ages, paternity | offline |
| **Marriage protocols, banns books** | parish collections in district archives | parents, residence, the father's consent | offline |
| **Other people's trees: FamilySearch Family Tree, Geni, MyHeritage** | the user's account | only a hint, never proof | online with login; MyHeritage without a paid plan hides places and parents – useless for verification |

---

## 2. "Who held the farm?" (sequence on the holding, retirement, marrying in)
| Source | Where | What it gives | Online / offline |
|---|---|---|---|
| **Land books of the manor** | collections "great estate / manor <name>" in regional archives (find fonds via `tools/narp.py` in CZ) | transfers father → son, marriage contracts, retirement contracts, debts | often offline; some scanned (Porta fontium `/amtsbuch/`), some on FamilySearch |
| **Collections of court land books** (after the manorial era) | regional archives, cadastral offices | land books of district courts | finding aids often typewritten, books offline |
| **Urbaria and urbarial surveys** | manorial collections, MNL (`tools/mnl.py --db e156`), Hungaricana (*Úrbéri Tabellák* 1767/68, browser) | farmers by village with their obligations | partly online (`mnl.py`, FamilySearch, Hungaricana) / offline |
| **Tax cadastres** (18th century) | national archives (Theresian, Caroline, Josephine) | the holder of every farm and its size | mostly offline (finding aids online) |
| **Revisions of tax rolls** | national archives | "instead of X now Y" – who took over a farm | offline |
| **Cadastral & military maps** (18th–19th century) | `tools/cuzk_maps.py`, `tools/geolab.py`, national survey offices' map archives | house and plot numbers, land use (`methodology/cadastre_legend.md`), sometimes owners' names | maps often online, written protocols offline |
| **Mills & industrial sites** | national mill databases, Industrial Topography (VCPD, browser), *Zaniklé obce* (browser) | holders of mills, workshops, vanished settlements | online (web portals) |
| **Land registers of the nobility** | national archives | only noble/free estates; sales sometimes list the subjects by name | indexes sometimes online |
| **Town books** (deeds of sale, wills, marriage contracts) | town and district archives | burghers (`Abkhauffer` = buyer, `Verkhauffer` = seller) | partly online |

## 3. "Before about 1650" (before the registers, or the register starts late)
| Source | Where | What it gives | Online / offline |
|---|---|---|---|
| **Lists of subjects / of faith, early censuses** (e.g. Bohemia 1651; Hungary/Slovakia 1715/1720/1828) | national archive editions, digital libraries, `tools/mnl.py` | whole households with ages, taxpayers, servants | online (`mnl.py`, editions; DNNT library copies read-only) |
| **Tax rolls** (e.g. Bohemian *Berní rula* 1654, hearth taxes, *Schatzungen*) | `tools/bernirula.py` (General Index & regional volumes, snippet search), editions | farmers with land size and manor | online (`bernirula.py`) / in libraries |
| **Land-tax visitations and confiscation estimates** | national archives | names of subjects | offline |
| **Confession lists** (late 17th–early 18th century) | editions, diocesan archives | farmers by village | partly in libraries only (digitisation on demand, e.g. EOD – books2ebooks.eu) |
| **Visitation reports of parishes** | editions in digital libraries | parishes, chapels, numbers of Catholics / Protestants | online |
| **Theses** | university repositories | editions of urbaria, demography of manors | sometimes online, sometimes only for university login |
| **Topographies & literature about the lordship** | `tools/kramerius.py books <stem>`, `tools/heimatbuch.py`, `tools/libraries.py`, `archive.org` (pre-1930), Schaller (BSB), Sedláček, SLUB Dresden | who owned the village → which manor's archive holds the books; local house lists | online / interlibrary loan |
| **Medieval and early modern editions** | national source editions | land register entries | online |

**The key to the 17th–18th century: through the lordship, not the parish.** For each branch write down the manor (who
owned the village in which year) – that tells you in which collection to look for land books, urbaria and lists.

---

## 4. Soldiers (Napoleonic wars, 19th century, World War I & II)
| Source | Where | What it gives | Online / offline |
|---|---|---|---|
| Notes in the register ("miles", "Soldat", "invalide", "Regiment") | registers | soldier, regiment | online |
| **Personnel and muster records** | national military archives (e.g. Kriegsarchiv Vienna for Austria-Hungary; parts on FamilySearch microfilm) | birthplace, parents, service | online (FamilySearch) / offline |
| **Casualty lists 1914–18 & military library** | ANNO (`tools/anno.py --losses`, search the **home municipality in German/Hungarian**), Czech Military Library (`tools/kramerius.py --army`) | wounded, captured, killed; regiment, army lists | online |
| **Databases of the fallen, legionnaires** | national military history institutes (e.g. VÚA fallen card files, browser) | record of the fallen | online |
| **War graves and memorials** | official war graves portals, `denkmalprojekt.org`, Spolek pro vojenská pietní místa (browser) | names of the fallen of a village, grave locations | online (web portals) |
| **Military death registers** | military archives' digital reading rooms | the soldier's death entry | partly online |

## 5. "The 20th century" (records younger than 100 years, living people)
| Source | Where | What it gives | Online / offline |
|---|---|---|---|
| **Civil registry offices** | the municipality | younger births, marriages, deaths – for the family | in writing |
| **Censuses** (19th–20th century) | archive portals, FamilySearch, national portals | the whole household with dates and places of birth | online |
| **Population registers** (Belgium, Netherlands, Italy…) | municipal and state archives | households over decades, moves | partly online |
| **Newspapers, official gazettes & directories** | `tools/kramerius.py` (`--library`, `--titles`, `pages`, `datum_begin`/`rok`; Fraktur fuzzy OCR `Word~1 AND NOT Word`), `tools/anno.py`, Delpher, BelgicaPress, Chytil 1913–24, 1905 directories | trades, court auctions (*Feilbietung*), property transfers (*Besitzveränderungen*), obituaries | online |
| **Offline books & regional libraries** | `tools/libraries.py` (Czech Union Catalog + DNB TOC PDFs), `tools/heimatbuch.py`, `archive.org` (pre-1930) | where printed books live and whether they cover your village before travelling | online catalog / offline book |
| **Historical photos, postcards & heritage portals** | `tools/commons.py`, `tools/europeana.py`, `tools/akon.py`, `tools/ddb.py`; browser-only: NPÚ Heritage Catalog, eSbírky | village views, ancestral houses, museum objects | online (`commons`/`europeana`/`akon`/`ddb` or browser) |
| **Village and school chronicles** | district/municipal archives, online village portals (`methodology/village_chronicles.md`) | local events, the fallen, copies of land books | partly online / offline |
| **Graves & cemeteries** | cemetery administrations, *Virtuálne cintoríny* (SK), BillionGraves, Find a Grave (browser) | 20th-century dates, maiden names, living grave-lease holders | online (browser) |
| **Family documents, memories** | the family | dates, photos, stories – credit the author | – |
| **Oral history archives** | national memory projects | memories of the 20th century | online |
| **Victims and prisoners of WWII** | national victim databases, Arolsen (`tools/arolsen.py`) | imprisonment, fate | online (terms accepted by the user) |

## 6. "They moved away" (big cities, abroad, expulsion)
- **Big cities:** city parishes and civil registers, police registration records (`tools/prague_police.py` in Prague),
  Matricula for Austrian dioceses (`reference/portals.md`), city archives (often only on paid request).
- **Former Hungary & Slovakia:** FamilySearch (church books, indexes with Hungarian/Latin names), MNL tax censuses and
  urbaria (`tools/mnl.py` — 1715, 1720, 1828 + E 156), Hungaricana (*Úrbéri Tabellák* 1767/68, browser only), Arcanum
  (browser only), *Virtuálne cintoríny*. Catalogs are often inaccurate (wrong religion, filial parishes in the mother
  parish's film).
- **German-speaking regions & Central European indexes:** `tools/heimatbuch.py` (DNB local histories), `tools/ddb.py`,
  SLUB Dresden, GEDBAS, GenWiki / GOV / OFB, and CompGen portals (DES indexed databases vs. Anubis / OFB — browser).
- **Expulsion and displacement after 1945:** registers stayed in the country of origin; check VÚA 1946 transport lists
  (NAD 2352), Wilh. Jun's *Die Flüchtlings-Transporte des Jahres 1946* (VSFF `transportlisten`, browser), and
  Bundesarchiv Bayreuth (*Lastenausgleichsarchiv* — private family/house inquiries reopen **1 Jan 2028**).
- **Emigration overseas:** passenger lists, naturalisations, emigrant associations; the original spelling of the
  village is the key.
- **Books downloaded by hand** – when an archive does not allow scripts: the user downloads the book with the portal's
  button into `work/<key>_<name>_manual/` with a `contents.txt`; anchors year → image go straight into the volume's
  `orientation`.

## 7. Requests and orders (when nothing is online)
- **National archives** – requests for reproductions with the exact reference (finding aid, inventory number). One
  e-mail with all points; wait for the reply (and the price) before writing again.
- **Regional archives** – usually no research for you; the reading room has fixed days, order books in advance
  (collection + inventory number).
- **District / municipal archives** – parish collections, chronicles, municipal records; some collections are closed.
- **Libraries** – works under reading-only licences: the user reads while logged in (no downloading, no printing);
  works available only on a library terminal → `offline_sources.md`; digitisation on demand.
- **A professional genealogist** – when online sources are exhausted, prepare a list for an on-site visit
  (`offline_sources.md`: what, collection and number, whom it concerns, what it would decide). A genealogist's
  transcription counts as a check (`checked_by`); where it conflicts with your reading, the independent review decides
  and the user is told.

## 8. Dead ends – order of what to try
- **Before detailed registers:** whole older B/M/D books (not only the index) → land books → orphans' books, marriage
  contracts → tax cadastres → early lists of subjects and tax rolls. The realistic bottom for farmers is around 1650.
- **The book has not survived:** duplicates, separate indexes, censuses, military conscription lists.
- **Illegitimate child:** legitimation in the margin → the mother's later marriage → godparents → court file → land
  books.
- **Identification:** two independent characteristics; list the other candidates of the same name and what would
  overturn the conclusion (`reference/methodology.md` → Competing candidates and proof).

## 9. Before writing "not online"
List where and how you searched, checked by two routes (the country's portal and the FamilySearch catalog), and go
through the checklist of source types: registers and indexes, duplicates, censuses, land books, urbaria, tax rolls and
cadastres, orphans' records, notarial deeds, military records, newspapers and directories, local histories and
chronicles, editions and their indexes. Only then write it into `archive_requests.md` / `offline_sources.md`.

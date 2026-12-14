# How to read parish and civil registers – a practical guide

This guide is country-neutral. Archive portals, closing periods and local peculiarities are in
`reference/countries/<country>.md`; international portals in `portals.md`.

## Kinds of books
| Code | Book | Names you will meet | What it contains | Why it is valuable |
|---|---|---|---|---|
| **B** | births / baptisms | *Liber natorum / baptizatorum*, *Taufbuch / Geburtsbuch*, *registre des baptêmes / naissances*, *doopboek / geboorteregister*, *kniha narozených* | date of birth and baptism, house/address, child, parents (later also their parents and residence), godparents, midwife | sex, legitimacy, the mother's parents → the next generation |
| **M** | marriages | *Liber copulatorum / matrimoniorum*, *Trauungsbuch*, *registre des mariages*, *trouwboek / huwelijksakten*, *kniha oddaných* | date, groom and bride (age, status, religion, residence), their parents, witnesses | **the best first target** – opens two families at once |
| **D** | deaths / burials | *Liber defunctorum / sepultorum*, *Sterbebuch / Totenbuch*, *registre des sépultures / décès*, *begraafboek / overlijdensakten*, *kniha zemřelých* | date of death and burial, house, name, age, cause, sometimes spouse/parents | age → estimated birth year, status (widow of…) |
| **I** | index | *Index*, *Register*, *table (décennale)*, *klapper / tafel*, *rejstřík* | name → date / page | quick search; **indexes are incomplete** – a name missing from an index proves nothing until you have read it column by column (Reading the script) |
| **C** | census / household lists | *Seelenbuch / Status animarum*, *Volkszählung*, *recensement*, *bevolkingsregister / volkstelling*, *sčítání lidu* | whole households with ages or birth dates, origin, religion, trade | puts a family together in one place and year |

In the data, record kinds are `B` (birth/baptism), `M` (marriage), `D` (death/burial), `C` (census), `I` (index),
`U` (urbarium / land register), and `O` (other source). An index entry alone is a copy, not the original register —
verify it in the book before marking a person `doc`.

**Church vs. civil registers.** Churches kept registers from the 16th–17th century (Catholic registers became
general after the Council of Trent, 1563; Protestant ones often earlier). The state took over at different times:
France and the territories it ruled (Belgium, Netherlands, Rhineland, Luxembourg) introduced **civil registration**
in the 1790s–1811; Prussia 1874, the German Empire 1876; Hungary (incl. Slovakia) 1895; Austria 1939;
Czechoslovakia 1950. Where civil registers exist, use them first for the 19th–20th century (well indexed, uniform
forms) and church books before them. Details per country in the country guides.

Other sources: censuses, land and manorial records (who owned which house – they link generations through the
property), military records, citizenship/settlement rights, notarial deeds, death notices, gravestones.
See `methodology/beyond_registers.md`.

## What a typical entry looks like
Forms changed over time. Before printed columns, entries are free Latin (or vernacular) sentences; after reforms
(Habsburg lands 1784, France 1792, Netherlands 1811…) they follow printed columns. Read the column headings first.

**Baptism / birth** – columns typically: number · date of birth and baptism · house number / street · name of the
child · religion · sex · legitimate / illegitimate · father (name, trade, residence, from ~1780s often his parents)
· mother (maiden name, her parents) · godparents (name, trade, residence) · midwife · priest; margin: later
legitimation, marriage, death, name change.
*Latin example:* "Die 3 Martii 1760 baptizatus est Joannes, filius legitimus Wenceslai Novak, agricolae ex Lhota
No 5, et Annae uxoris eius. Patrini: Georgius Dvorak et Catharina uxor." → "On 3 March 1760 John was baptised,
legitimate son of Wenceslas Novák, farmer from Lhota no. 5, and his wife Anna. Godparents: George Dvořák and his
wife Catherine."

**Marriage** – date · house · groom (name, trade, age, religion, single/widower, residence, his parents) · bride
(the same) · witnesses · banns or dispensation · consent of the father or guardian for minors.
*French civil example:* "L'an mil huit cent vingt, le quinze mai… ont comparu Pierre Dubois, âgé de vingt-six ans,
cultivateur, né à Gand, fils majeur de Jean Dubois et de Marie Lambert…" → "In 1820, on 15 May… appeared Pierre
Dubois, aged 26, farmer, born in Ghent, adult son of Jean Dubois and Marie Lambert…"

**Death / burial** – date of death and burial · house · name · status (widow of…) · religion · sex · age (often
rounded) · cause of death · who reported it · place of burial.
*Dutch civil example:* "…is overleden Jan de Smet, oud zeventig jaren, landbouwer, weduwnaar van Anna Peeters,
zoon van…" → "…died Jan de Smet, aged seventy, farmer, widower of Anna Peeters, son of…"

## Access periods
A register goes to the archive (and online) only when the closing period has passed – usually counted from the
**last** entry of the volume for archives, but per entry at the registry office. Typical values are 100 years for
births, 75–80 for marriages and 30–80 for deaths, but they differ by country (overview in
`countries/README.md`, details in the country guide). Younger entries are at the civil registry office; close
relatives can usually get them. Ask for a **full (literal) extract** – unlike a short certificate it includes the
margin notes. Write such requests into `data/archive_requests.md`.
Archive catalogues often list volumes still kept at the office (0 images, a note "still at the registry office") –
read that note before looking for images. Tell the user in advance that births after roughly 1910–1925 are often
not online yet.

## How a search works in practice
1. **Place → parish / civil municipality.** Small villages belonged to a parish in a neighbouring place; the
   volume description lists all villages of the parish. Search for the village in the description, not just in the
   title – and search by the village, not only by the parish from a later record: the village may have had its own
   registers (chapel of ease, filial church). A village split between two parishes has two series of books.
2. **Volume by year and type.** Watch for overlaps: one book for several villages, separate books for some villages.
   **Duplicate registers** (copies for the deanery, bishop or state, e.g. *Duplikate*, *Zweitschriften*, *doubles*)
   often hold B, M and D of one year together – useful when the original is missing, illegible or huge.
3. **Index first, then the book.** An index by letters and years gives page/folio; estimate the image (image ≈
   folio × 1 to 2) and adjust. Older indexes are sometimes off by 1–4 pages – if the entry is not on the stated
   page, look around. The offset "image – page" changes within a book (inserted leaves, missing pages).
   **Never guess the offset:** read "pag./fol." on 2–3 images and interpolate with `tools/folio.py`:
   `python3 -I tools/folio.py 14=5r 31=13v 52=24r 20r` (or `--page` for plain page numbers) — it handles non-linear
   offsets across inserted or missing leaves cleanly.
   For books **refoliated later**, the index refers to the original handwritten leaf number (top right), not the
   archive's foliation. If the page numbers "do not fit", look for another (ink) pagination or a second series for
   the same years (e.g. a Latin and a German series in one book).
   Old parishes often have a **summary index** over several decades – it leads quickly into the 17th century.
   Indexes follow the spelling of their time and language: names may be filed under a different initial (Czech
   O/V under W – Otava = Wotawa; Dutch IJ under Y; French De/Le prefixes under D/L or under the main word).
   Large parishes have indexes as **separate volumes** – look for them first. **When the register is missing**, the
   separately kept index may have survived: an index entry documents date, place and father – record it as `prob`
   (copy, not original) and try the register later.
4. **No index: page chronologically** – but first check that the book is not arranged by village (below). Estimate
   the position from the years on the first and last images (bisect). Old books bound from **annual extracts** may
   not be in order and years may be missing; the year is often only in the heading. Before writing "not there",
   check the year headings. Notes like "*retour à la page…*", "*vide pag.*", "*Fortsetzung*" mean the year continues
   elsewhere in the book.
   **Uncertain date** (a digit from a later note): first go through all possible years in the home parish, only then
   neighbouring parishes. (A real mistake: "9?" read as 97, five neighbouring parishes searched; the marriage was at
   home five years earlier.)
5. **Read the whole entry**, then look around (twins, other children of the same parents).
6. **The marriage was usually held in the bride's parish** (her residence) – look there first, then in the groom's.
   Some later baptisms note the date and place of the parents' marriage – check it in the marriage register.
7. **Family missing from the Catholic register? Try Protestant, Jewish or civil registers.** Many regions had
   Protestant congregations covering dozens of villages, Jewish registers, or (20th century) civil registers for
   people without religion. In mixed marriages the children's religion followed local law (e.g. in the Habsburg
   lands from 1868 sons followed the father, daughters the mother) – look for each child in both.

## Books arranged by village (common 1780–1900)
Rural parishes often kept a book **by village**: each village has its own section with its own pagination, and the
years run only within the section. Sections are not in year order, continue at the back ("*ad pag. 70*",
"*vide reliquos pag.*"), and one village's section may be at the very end. Estimating the image by year then fails
and "not there" is often a mistake (real mistakes: only the village section was searched while the marriage was in
the market town's section; the village's section was on images 380–405).
1. **Read the volume description first** (the portal's description, "contents", "territorial scope"). Descriptions
   are often incomplete, truncated or misspell village names. Find the missing sections with a book map (point 3)
   by the page numbers and village headings (often only on the first page of the section). Villages that moved
   between parishes leave gaps – search the gap in both parishes.
2. **Parish index:** it gives the village (letter or "tom." = village book) and the **page within the section**,
   not within the whole book. Image ≈ start of section + page/2 (folio/2), adjusted by the number on the image.
   Old indexes often refer to **crossed-out old leaf numbers**, and the year and leaf may be shifted by one line
   against the name – read neighbouring lines too and verify on the image. Volunteer indexes are not complete.
3. **Book map:** from every 5th–30th image only the top strip (village name, year) in low resolution, stacked with
   the image number → the structure of the whole book on one picture:
   `python3 -I tools/book_map.py <portal> <book> <from> <to> [step]` for portals with a tool (see the country
   guide), or `python3 -I tools/book_map.py files work/x_*.png` from saved images/screenshots. Then read only the
   wanted village's section at full resolution. Note the section map in the log and in the volume's
   `orientation` field (`data/volumes.json`).
4. **Column montage:** within a section crop the column with the names (groom/bride, child, village in the margin –
   at least 35 % of the page width) from 4–8 images and put them side by side
   (`book_map.py … <from> <to> 1 --side-by-side --sharp --crop x0,y0,x1,y1`); read the full entry only for
   candidates. Faded books: rather whole pages. For a quick grid of whole images use `tools/contact_sheet.py`;
   for a systematic pass through an unindexed book with a record of every image read, `tools/sieve.py`.
5. **Traps:** marriages are usually in the bride's village section, but some parishes sorted by the groom; older
   books interleave B, M and D without contents; page numbers in a separate index may not match the book. Before
   writing "not found", map **all** sections.
6. **Separate village books:** large parishes kept separate books for some villages. Search by the village of
   residence as well, and **"not found" counts only for a book that covers the village**.

## Native resolution and mandatory visual inspection
- **Always download and read at native full resolution** (e.g. ARON level `0`, original archive scans — never low-res
  browser screenshots or viewer thumbnails). If a portal blocks direct download, give the user a direct download link
  so they can save the native image into `work/`.
- **Visually inspect every output image** before moving on: `crops/<key>.jpg`, `sources/<key>.jpg`, and
  `work/frame_<key>.jpg`. Verify there is:
  - zero browser UI, Zoomify minimap, scrollbars, toolbars, or wide black borders (`tools/check.py` also flags
    suspicious crop borders via `crop_checks.py`),
  - zero clipped letters, dates, column headings, margin notes, or godparents.
- **Frame edge warning:** if `tools/frame.py` warns that a frame touches a crop edge (`< 0.01`), widen the crop first
  so the text has breathing room, then redraw and visually check `work/frame_<key>.jpg`.

## Reading the script

### 4-step diagnostics for hard-to-read entries
Whenever an entry produces multiple `[…]` gaps, uncertain names, or faded strokes, work through all 4 steps before
giving up or guessing:
1. **Resolution check:** inspect pixel size with `magick identify <image>`. Readable cursive needs a floor of
   **~25 px per line of text**. Never try to read a whole double-page spread as one scaled-down image — split it into
   single pages or entry crops (`tools/verify.py` splits an entry into two halves).
2. **Contrast & narrow grayscale strips:** cut narrow **3–4 line grayscale strips** with mild stretch and upscaling:
   `magick crop.jpg -colorspace Gray -contrast-stretch 2%x30% -resize 125% strip.jpg`. Enlarge disputed individual
   words **200–300%** (and age/year digits **4–8×**). For **show-through from the reverse side**, use **only**
   `-level 22%,60%` (avoid aggressive contrast stretching that darkens bleed-through). For badly faded or stained
   leaves use `tools/enhance.py --strips N` (background division per strip). Never declare a page blank or an entry
   missing before trying contrast.
3. **Mandatory same-page scribe-alphabet comparison:** for every reading with `< ~85%` confidence, every `(?)`, and
   every key place or surname, locate unambiguous occurrences of the disputed letter(s) written by the **same clerk on
   the same page** (or adjacent leaf), compare strokes directly, and **log the letter comparison in the record's
   `summary` (or research note)**. Before overwriting an earlier consensus reading of a surname or place, stack 3–5
   occurrences vertically and compare them side by side.
4. **Manor / index / holding context & structured failure report:** cross-check the parish index, surrounding house
   numbers, village names of the manor, and sibling entries. If a word remains genuinely illegible after steps 1–3,
   keep `[…]` or `(?)` and record a concise failure note (pixel resolution checked, contrast tried, letter candidates
   compared) instead of guessing.

### Indexes, Kurrent and historical hands
- **Read indexes column by column, not a whole double page at once.** When skimming the surname column a name is
  easily missed (a real mistake: "not in the marriage index 1686–1739" – it was there three times, and the line was
  then traced three generations further). Cut the full-resolution image into vertical strips and read each one
  separately, line by line: `python3 -I tools/book_map.py <portal> <book> <image> <image> --columns 4` (or
  `files <image>`; boundaries by index columns, e.g. parent – name – year – folio: `--columns 0.3,0.55,0.8`; one page
  of a double page: `--crop 0,0,0.5,1`). **Record a negative result from an index only after such reading.**
- **Read the name, date, house and page reference on the same line.** In slanted handwritten indexes it is easy to
  take the name from the neighbouring line. Indexes sometimes give the godparent instead of the child, or a wrong
  date – verify every index line in the register before reporting it.
- Decorative capitals in 17th–18th-century indexes file names elsewhere than you expect (Czech Š written as "St"
  / "Sſt", W for V and O, C/K and G/K swapped, Dutch "Ph"/"F", French "Y"/"I"). Before writing "not under this
  letter", check the letters the clerk may have used.
- **Kurrent (German cursive, ~1700–1940s)** – the commonest problem script in Central Europe:
  - Long **ſ** looks like f or p; **e** looks like n; **h** has a loop below the line; **u** carries a hook (˘) above
    it to distinguish it from n; **ß** is a ligature of ſ+z/s.
  - **Frequent confusions:** `G×J/Z`, `E×K`, `H×Z`, `N×R`, `Tr×Pe`, `Č×G`, `D×B`, `Sch×Ch`, `W×St`, `S×B/P/D`, `Z×P`,
    `Pf×Pl×Bl`, long `ſ×p`, final `r×s`, and final `k` written almost like `r` (`-ek` looks like `-er`).
  - **Age and year columns:** always zoom **4–8×** (`tools/enhance.py … --enlarge 4` or
    `magick x.jpg -filter Lanczos -resize 600% x6.jpg`) — isolated digits are misread far more often than words.
  - **Hyphenated & split words, grammar clues:** a word or surname split across a line end (*"Urlau-" / "ber"*)
    continues on the next line; hyphenated surnames may combine a family name with a farm name (*vulgo*). Check
    grammatical gender and case endings (Latin/German/Czech) to distinguish a father's/mother's name from a trade or
    village. Watch for common filler words misread as villages (*ibidem*, *hujas*, *eodem*, *allhier*, *dortselbst*,
    *ledig*, *subditus*).
  - Latin words (names, places, *ex*, *filius*) are usually written in **Latin script** in the middle of a Kurrent
    entry – a change of script often marks a name.
  - Do not complete fragments to what you are looking for ("…ssil" was *Nebosstikowi* = "to the late", not the wanted
    surname).
  - **Never use automated Kurrent HTR (e.g. TrOCR) as `doc`:** HTR output is noisy and prone to hallucinating plausible
    names; treat it strictly as a search hint and always read the crop visually.
- **Secretary hand / old French and Dutch hands (16th–17th c.):** "e" like "o" or "c", long ſ, "u"/"v" and "i"/"j"
  interchangeable, abbreviations with a stroke over the word (*q̄* = *que*, *ptr* = *pater*), superscript
  endings (*Joēs* = *Joannes*). Expand abbreviations only in the translation, keep them in the transcription.
- **Faded writing** (microfilm, pencil, ballpoint): put the `--contrast` crop on the website and mention it in the
  transcription. Green-tinted image: `magick x.jpg -channel G -separate -normalize x_c.jpg`.
- **Dates:**
  - Feasts instead of dates (*Dominica*, *festum S. Joannis*): *feria* = weekday (*feria 2da* = Monday), Sundays are
    named after the introit (*Dominica Laetare* = 4th Sunday of Lent); the exact date comes from a perpetual
    (liturgical) calendar for that year (Easter moves).
  - *7bris / 7ber, 8bris, 9bris, Xbris* = September, October, November, December (not months 7–10!).
  - ***hujus* / *ejusdem (mensis)*** = the same month as the previous entry — **trap in inserted blocks:** when a
    belated entry was squeezed into the page, *hujus* refers to the **last explicitly named month**, not necessarily the
    line directly above it. When ambiguous, note both possible dates in the record and `note`.
  - **January old-year clerical error:** in early January clerks often wrote the previous year out of habit. Always
    check the dates of the entries directly above and below before accepting a January year.
  - ***provisus* ≠ death date:** *provisus sacramentis* (received the last rites) is often dated one or more days
    before death or burial; check which column holds the actual death date.
  - **French Republican calendar** (France, Belgium, Luxembourg, left bank of the Rhine, 1793–1805): "an XII",
    months *vendémiaire, brumaire, frimaire, nivôse, pluviôse, ventôse, germinal, floréal, prairial, messidor,
    thermidor, fructidor* (+ *jours complémentaires*). Convert with a concordance table; write the Gregorian date in
    the data and the original in the transcription.
  - Julian vs. Gregorian calendar: Catholic regions switched 1582–1584, many Protestant regions only in 1700
    (some later); Eastern Churches kept the Julian calendar into the 20th century.
- **Names across languages:** clerks translated first names into the language of the register. Johannes / Johann /
  Jean / Jan / Joannes = John; Wenceslaus / Wenzel = Václav; Georgius / Georg / Georges / Joris / Jiří = George;
  Jacobus / Jakob / Jacques / Jacob / Jakub = James; Franciscus / Franz / François / Frans / František; Josephus /
  Joseph / Jozef / Josef; Petrus / Peter / Pierre / Pieter / Petr; Matthias / Mathieu / Matthijs / Matěj; Aegidius /
  Gilles / Gillis; Adalbertus / Adalbert / Vojtěch; Maria / Marie / Mie; Catharina / Katharina / Catherine /
  Kateřina; Anna / Anne / Anneke; Elisabeth / Isabelle / Lisbeth / Alžběta; Joanna / Johanna / Jeanne / Jana;
  Magdalena / Madeleine / Majdalena. Do not confuse similar names (Joannes ≠ Joachim).
- **Surnames are written phonetically and change** (Dubois / Du Bois / Dubos; Smet / De Smet / Desmet; Novák /
  Nowak). Search all variants. Women's surnames: in Czech/Polish records with -ová/-owa, in German/Latin often
  without (Maria Novak = Marie Nováková); in Belgium/France women keep their maiden name in civil records.
- **Place names** have older and other-language forms (German, Latin, French, Dutch, Hungarian), sometimes with
  a prefixed letter ("Volešnice" = Olešnice). Find them before searching (historical gazetteers,
  `methodology.md` → Linking records).

### Glossary (Latin / German / French / Dutch / Czech → English)
| Latin | German | French | Dutch | Czech | English |
|---|---|---|---|---|---|
| *natus, baptizatus* | *geboren, getauft* | *né, baptisé* | *geboren, gedoopt* | *narozen, pokřtěn* | born, baptised |
| *copulati, sponsus, sponsa* | *getraut, Bräutigam, Braut* | *mariés, époux, épouse* | *getrouwd, bruidegom, bruid* | *oddáni, ženich, nevěsta* | married, groom, bride |
| *proclamationes, banna* | *Aufgebot* | *bans, publications* | *ondertrouw, geboden* | *ohlášky* | banns (Dutch *ondertrouw* = registration of intent to marry) |
| *mortuus, obiit, sepultus* | *gestorben, begraben* | *décédé, inhumé* | *overleden, begraven* | *zemřel, pohřben* | died, buried |
| *legitimus / illegitimus, spurius* | *ehelich / unehelich* | *légitime / naturel, illégitime* | *wettig / onwettig, natuurlijk* | *manželský / nemanželský* | legitimate / illegitimate |
| *legitimatus per subsequens matrimonium* | *legitimiert durch nachfolgende Ehe* | *légitimé par mariage subséquent* | *gewettigd bij huwelijk* | *legitimován následným sňatkem* | legitimised by the parents' later marriage |
| *viduus, vidua* | *Witwer, Witwe* | *veuf, veuve* | *weduwnaar, weduwe* | *vdovec, vdova* | widower, widow |
| *filius, filia* | *Sohn, Tochter* | *fils, fille* | *zoon, dochter* | *syn, dcera* | son, daughter |
| *patrini, susceptores, testes* | *Paten, Zeugen* | *parrain, marraine, témoins* | *peter, meter, getuigen* | *kmotři, svědci* | godparents, witnesses |
| *obstetrix* | *Hebamme* | *sage-femme* | *vroedvrouw* | *porodní bába* | midwife |
| *avus, avia* | *Großvater, Großmutter* | *grand-père, grand-mère* | *grootvader, grootmoeder* | *děd, babička* | grandfather, grandmother |
| *nepos* | *Enkel, Neffe* | *petit-fils, neveu* | *kleinzoon, neef* | *vnuk, synovec* | grandson **or** nephew (by context) |
| *maritus, uxor* | *Ehemann, Ehefrau* | *mari, épouse / femme* | *echtgenoot, huisvrouw* | *manžel, manželka* | husband, wife |
| *gener, nurus, socer* | *Schwiegersohn, -tochter, -vater* | *gendre, belle-fille, beau-père* | *schoonzoon, -dochter, -vader* | *zeť, snacha, tchán* | son-, daughter-, father-in-law |
| *vitricus, noverca, privignus* | *Stiefvater, -mutter, -sohn* | *beau-père, belle-mère, beau-fils* | *stiefvader, -moeder, -zoon* | *otčím, macecha, nevlastní syn* | stepfather, stepmother, stepson |
| *tutor, curator, orphanus* | *Vormund, Waise* | *tuteur, orphelin* | *voogd, wees* | *poručník, sirotek* | guardian, orphan |
| *gemelli* | *Zwillinge* | *jumeaux* | *tweeling* | *dvojčata* | twins |
| *posthumus* | *nachgeboren* | *posthume* | *postuum* | *pohrobek* | born after the father's death |
| *expositus, inventus* | *Findelkind* | *enfant trouvé* | *vondeling* | *nalezenec* | foundling |
| *parvulus, infans* | *Kind* | *enfant* | *kind* | *nemluvně, dítě* | infant, child |
| *in periculo mortis baptizatus* | *nottgetauft* | *ondoyé* | *nooddoop* | *pokřtěn z nouze* | emergency baptism |
| *mortuus natus* | *totgeboren* | *mort-né* | *doodgeboren* | *mrtvě narozený* | stillborn |
| *dispensatio, consanguinitas* | *Dispens, Blutsverwandtschaft* | *dispense, consanguinité* | *dispensatie, bloedverwantschap* | *dispens, pokrevní příbuzenství* | dispensation (from an impediment), kinship |
| *provisus sacramentis* | *versehen* | *muni des sacrements* | *voorzien van de sacramenten* | *zaopatřen* | received the last rites |
| *quondam (q.), defunctus* | *weiland, verstorben* | *feu, défunt* | *wijlen* | *nebožtík* | the late |
| *hujas, incola* | *hiesig, wohnhaft* | *domicilié à, de cette paroisse* | *wonende te* | *zdejší, bytem* | of this place, living at |
| *vulgo* | *genannt* | *dit* | *genaamd, alias* | *řečený* | called (farm name / alias) |
| *annorum 40* | *alt 40 J.* | *âgé de 40 ans* | *oud 40 jaren* | *40 let* | aged 40 |
| *eodem, ut supra (u. s.)* | *dto., wie oben* | *idem, ci-dessus* | *idem, als boven* | *téhož dne, jako výše* | the same day, as above |
| *mane / vespere* | *früh / abends* | *matin / soir* | *'s morgens / 's avonds* | *ráno / večer* | morning / evening |
| *N., No., Haus Nr.* | *Haus Nr.* | *maison n°* | *huis nr., wijk* | *čp.* | house number (`no.` in the data) |
| *ex* | *aus, von* | *de* | *van, uit* | *z* | from (place) |
| *agricola, colonus, rusticus* | *Bauer* | *cultivateur, laboureur* | *landbouwer, boer* | *sedlák, rolník* | farmer (with land) |
| *casarius, domunculus* | *Häusler, Kleinhäusler* | *journalier, manouvrier* | *keuterboer* | *chalupník, domkář* | smallholder, cottager |
| *inquilinus* | *Inwohner, Inmann* | *locataire* | *inwoner* | *podruh* | lodger (lived in someone else's house) |
| *operarius* | *Taglöhner* | *journalier* | *dagloner, werkman* | *nádeník* | day labourer |
| *servus, famulus / ancilla* | *Knecht / Magd* | *valet de ferme / servante* | *knecht / meid, dienstmeid* | *čeledín / děvečka* | farmhand / maid |
| *civis* | *Bürger* | *bourgeois* | *poorter* | *měšťan* | burgher, townsman |
| — | *Ausgedinger, Auszügler* | — | — | *výměnkář* | retired farmer living on the "reserved" part of the farm |
| *sartor, sutor, textor* | *Schneider, Schuhmacher, Weber* | *tailleur, cordonnier, tisserand* | *kleermaker, schoenmaker, wever* | *krejčí, švec, tkadlec* | tailor, shoemaker, weaver |
| *faber, molitor, faber lignarius* | *Schmied, Müller, Zimmermann* | *forgeron, meunier, charpentier* | *smid, molenaar, timmerman* | *kovář, mlynář, tesař* | smith, miller, carpenter |
| *lanio, pistor, braxator, caupo* | *Fleischhauer, Bäcker, Brauer, Wirt* | *boucher, boulanger, brasseur, cabaretier* | *slager, bakker, brouwer, herbergier* | *řezník, pekař, sládek, hostinský* | butcher, baker, brewer, innkeeper |
| *figulus, murarius* | *Töpfer, Maurer* | *potier, maçon* | *pottenbakker, metselaar* | *hrnčíř, zedník* | potter, mason |
| *opilio, pastor, venator* | *Schäfer, Hirt, Jäger* | *berger, pâtre, chasseur* | *schaapherder, herder, jager* | *ovčák, pastýř, myslivec* | shepherd, **herdsman (not a priest!)**, hunter |
| *ludimagister, aedituus* | *Schullehrer, Mesner* | *maître d'école, sacristain* | *schoolmeester, koster* | *učitel, kostelník* | schoolteacher, sexton |
| *miles, miles emeritus* | *Soldat, Invalide* | *soldat, invalide* | *soldaat, invalide* | *voják, vysloužilec* | soldier, veteran |
| *subditus, dominium, judex* | *Untertan, Herrschaft, Richter* | *sujet, seigneurie, mayeur / échevin* | *onderdaan, heerlijkheid, schepen* | *poddaný, panství, rychtář* | subject, manor/lordship, village headman / alderman |
| *mendicus, testamentum* | *Bettler, Testament* | *mendiant, testament* | *bedelaar, testament* | *žebrák, závěť* | beggar, will |
| *phthisis, tabes* | *Lungensucht, Abzehrung* | *phtisie, consomption* | *tering* | *souchotiny* | consumption (tuberculosis) |
| *variolae, cholera* | *Blattern, Cholera* | *petite vérole, choléra* | *pokken, cholera* | *neštovice, cholera* | smallpox, cholera |
| *convulsiones* | *Fraisen* | *convulsions* | *stuipen* | *křeče, psotník* | convulsions (common in infants) |
| *febris, hydrops, apoplexia* | *Fieber, Wassersucht, Schlagfluss* | *fièvre, hydropisie, apoplexie* | *koorts, waterzucht, beroerte* | *horečka, vodnatelnost, mrtvice* | fever, dropsy, stroke |
| *marasmus senilis* | *Altersschwäche* | *vieillesse, débilité sénile* | *ouderdomszwakte* | *sešlost věkem* | old age |
| *dysenteria, typhus* | *Ruhr, Nervenfieber* | *dysenterie, fièvre typhoïde* | *rode loop, zenuwkoorts* | *úplavice, tyfus* | dysentery, typhus |
| *angina, diphtheria* | *Halsbräune* | *croup, diphtérie* | *kroep, difterie* | *záškrt* | diphtheria/croup |
| *morbilli, pertussis* | *Masern, Keuchhusten* | *rougeole, coqueluche* | *mazelen, kinkhoest* | *spalničky, černý kašel* | measles, whooping cough |
| *partus, puerperium* | *Kindbett* | *couches* | *kraambed* | *šestinedělí* | childbed |
| *submersus* | *ertrunken* | *noyé* | *verdronken* | *utonul* | drowned |
| *confirmatus* | *gefirmt* | *confirmé* | *gevormd* | *biřmován* | confirmed |
| *A.C., H.C., acatholicus, Judaeus, conversus* | *Augsburger / Helvetischer Konfession, Jude* | *luthérien, réformé, juif* | *luthers, gereformeerd, joods* | *evangelík a. v. / h. v., Žid, konvertita* | Lutheran, Calvinist, non-Catholic, Jew, convert |
| — | *Grund, Kaufbrief, Waisenbuch, Heiratsvertrag, Verlassenschaft* | *bien, acte de vente, tutelle, contrat de mariage, succession* | *goed, koopakte, weeskamer, huwelijkscontract, staat van goed* | *grunt, trhová smlouva, sirotčí kniha, svatební smlouva, pozůstalost* | holding, deed of sale, orphans' register, marriage contract, estate |
| — | *Heimatrecht, Heimatschein* | *domicile de secours* | *onderstandswoonplaats* | *domovské právo, domovský list* | right of settlement (home parish for poor relief) |

## Estimating years
- Ages at death or marriage are often rounded by ±2–5 years; for old people often exaggerated by 5–15 years. Write
  "c. 1756" and search for the baptism in a wider window (from −10 to +3 years of the age at death; ±3 at
  marriage). Age alone never identifies a person. Ages in years, months and days are more precise.
- Even an exact birth date in a marriage entry may have a wrong month: if the baptism is not there, go through the
  whole year ±1 and the mother's parish (children were often born at her parents').
- Brides were usually 18–28, grooms 22–32; children every 1.5–3 years.
- "Widower" at a marriage = look for the first marriage and children from it.

## Status of data
| status | when |
|---|---|
| `doc` | read directly on the image of an entry that clearly identifies the person |
| `prob` | strong match (name, period, place, house, trade) but no direct entry, or a copy/index only; always a `note` why |
| `fam` | from the family / a family document / a tree the family keeps itself |
| `mh` | only from someone else's online tree (MyHeritage, Geni, FamilySearch Family Tree) – unverified |
| `unk` | only the position in the tree is known |

## Typical traps (from real research)
- The clerk got the grandfather's name wrong (Joseph instead of Wenceslas) – several entries of the same family
  decide.
- A child registered under a different first name than the family used (Frances → Anna at home).
- An adult "John" was baptised Wenceslas: an older Wenceslas died and the younger child received his name
  (necronym), and the family called him differently. In an index look for **all children of the parents** (by
  surname and house), not just the wanted name. Two baptisms with the same name usually mean the first child died.
- An index shows the "wrong" first name in the right family or house? Open the entry – the clerk may have corrected
  the name in the register (John crossed out → Francis) and the index copied the original.
- A marriage a few months before or after a birth is not an error but a wedding "just in time" – a curiosity for
  the website.
- An illegitimate child carries the mother's surname; the father is missing or added later (legitimation in the
  margin).
- The same ancestor twice in the tree (distant relatives married) – `SAME` in the data.
- Index not found ≠ entry does not exist. Write what exactly you went through.
- A marriage entry says "born according to register IV fol. 149" – the folio leads to the baptism in one download
  (folio ≈ image − the book's offset).
- Readings by helpers (sub-agents) or by other handwriting tools are always verified by you on the image
  (four-eyes principle, SKILL.md → Helpers).
- **Double-filmed spreads & pasted index slips:** microfilmers sometimes filmed the same double page twice in a row
  (do not mistake it for a second entry or miscount folios), and clerks sometimes pasted loose index slips over or
  between leaves (which hide underlying entries or shift page numbering).
- **Town and manorial land books (`Abkhauffer` vs. `Verkhauffer`):** in early German property transfers, *Abkhauffer*
  (or *Käufer*) is the **buyer / purchaser**, while *Verkhauffer* (*Verkäufer*) is the **seller** — double-check the
  prefix so you never invert the generational transfer.
- House numbers were renumbered (after fires, new building, reforms; e.g. ~1805 and 1857–1880 in the Habsburg
  lands, "alt/neu"). A different number does not mean a different family, and the same number does not mean the
  same one – keep a table house → holder by year before identifying.

## Technical traps (macOS, zsh) – put them into helper briefs too
- The shell is zsh: `for a in "x y z"; do set -- $a` does not split words (in zsh `${=a}`); `ls F*` without a match
  is an error "no matches found"; `echo ====` is an error (`=` at the start of a word). Run more complex loops via
  `bash -c '…'`.
- ImageMagick: pass the file list as separate arguments, not one variable with spaces. `-annotate` needs a font:
  `-font /System/Library/Fonts/Supplemental/Arial.ttf` (without it, "unable to read font"; the same for `montage`
  with labels). ImageMagick 6 (MacPorts, `/opt/local/bin`, command `convert`) works with the tools; add
  `export PATH=/opt/local/bin:$PATH` before commands if it is not on the PATH.
- Checking a reading: `python3 -I tools/verify.py <image> x0,y0,x1,y1 work/verify/<key> [v]` (fractions 0–1, not
  pixels) – the entry split into two halves scaled to 1900 px (a double page is unreadable otherwise). An image to
  read should be at most ~2000 px; larger images are not displayed in full.
- Make the web crop (`crop.py`) only of the **entry you read** (with column headings if needed), not of the whole
  double page – it would be unreadably small on the website. The full page is in `sources/` and on the portal via the
  link.
- Download one image per command: the network guard rejects loops of several archive calls in one command.

## Technical traps (Windows) – put them into helper briefs too
(They replace the first two macOS points; the points about `verify.py` and crops apply here too.)
- Python: `python -I -X utf8 tools/<tool>.py` (not `python3` – often a broken Microsoft Store alias). Without
  `-X utf8` piped output is in the local code page: accented letters break and scripts crash on "≈" and "→" (the
  skill's tools switch their output to UTF-8 themselves, your own one-off scripts do not – so always use `-X utf8`).
  The same applies when redirecting into a file (in Windows PowerShell 5.1 `>` even writes UTF-16 – redirect in Git
  Bash). The variable `PYTHONUTF8` does not work with `-I`.
- ImageMagick is `magick`, never `convert` (`convert` is a Windows system tool that converts disks from FAT to NTFS).
  After installing with winget, `magick` is on the PATH only after restarting Claude Code. Font for `-annotate`:
  `-font C:/Windows/Fonts/arial.ttf`.
- The command line is limited to 32,767 characters – hundreds of files (tiles) in one `magick` command fail
  (WinError 206); assemble row by row.
- Run `.sh` scripts through Git Bash (`bash tools/…`). Never edit Markdown or JSON with `sed -i` (escapes in Git Bash
  break the file) – write data following the rule "Writing data" in SKILL.md.
- Windows does not distinguish upper/lower case in file names (`o_29.jpg` = `O_29.jpg`) – distinguish preview and
  full resolution by a prefix (`preview_`, `full_`), otherwise they overwrite each other.
- Write data files in UTF-8 **without BOM** (Windows PowerShell 5.1 with `-Encoding UTF8` adds a BOM and `people.py`
  then cannot be loaded).

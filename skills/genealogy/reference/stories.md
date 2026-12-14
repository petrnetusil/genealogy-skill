# Curiosities, stories and person summaries

This is why the family reads the website. A table of names and dates grips nobody, but "great-great-grandfather
was born 267 days after the wedding" or "the family lived in one house for a hundred years" does. Do not wait with
it until the end of the research.

## The basic rules for every text on the website
- **Write for relatives, not for genealogists.** Storytelling in the family's language: who these people were,
  where they lived, what they did, what happened to them.
- **No research apparatus or technical jargon on reader pages:** never put percentages, image/folio numbers,
  "round 12", "log no. 47", "revision", "Kekulé 256", "doc/prob", tool or portal internals (`MCP`, `Radware`,
  `Playwright`, `uuid:`, `ANNO_`, filenames like `crops/...`), or working TODO notes into family-facing prose. These
  belong strictly in `data/research_log.md`, `data/STATUS.md`, or collapsible `note` research notes.
- **Uncertainty in words:** "probably", "most likely", "the family remembers that…", "we have not yet found…".
  Never invent anything for the sake of a smooth story.
- **Footnotes under each section (`[^n]` preferred):** cite sources inline with standard Markdown footnotes (`[^1]`)
  and define them below: `[^1]: [baptism of Jan Novák 1890](/source/holice_baptism_jan_novak_1890/), family album (aunt
  Maria).` On the website, footnotes fold neatly into a collapsible **Sources (N)** box. Legacy `Sources:` lines at
  the end of a section still work, but prefer `[^n]` for new prose. A source without a scan (a book, a land record)
  can be recorded as kind `O` or `U` so it gets its own source page. `tools/evidence_check.py` and `tools/text_checks.py`
  (run by `check.py`) report missing sources, jargon leaks, and unsupported claims.
- **Credit the authors** of photos, captions and memories by name ("told by grandmother Anna", "photo and caption:
  aunt Maria").
- **Sensitive content** (illegitimacy, crime, illness, suicide, causes of death of the recently deceased, politics,
  persecution, family conflicts) only after the user's approval (`privacy.md`, `data/sensitive_review.md`).

## After every new finding: check all texts (`find_mentions.py`)
A new record or a correction can make a story wrong ("baptism not yet found", the wrong house, a death "still to be
verified"). Before and after writing a significant finding or correction, run:
```
python3 -I tools/find_mentions.py "Novak" "Holice"
```
It scans every reader-facing text across `data/` (including `story*.md`, `curiosities.md`, `customs.md`, `lines.json`,
`houses.json`, `villages/`, `memories.json`, `website.json`, and `people.py`) and `web/src/` — case- and
diacritic-insensitive — while separating primary immutable sources from narratives. Update every affected reader text
in storytelling style and tell the user in one sentence what changed.

## `summary` vs. `memories` vs. `note`
Keep the three text fields of a person distinct:
- **`summary` (`data/people.py`):** 2–5 readable sentences about the person's life (where, trade, marriage, children,
  something human), in the family's language, with zero research apparatus. Optional `summary_sources` (`person.py <n>
  ss+=...`) cites the supporting records or family sources. Update with `tools/person.py <n> summary="…"` whenever a
  person gets new facts.
- **`memories` (`data/memories.json`):** attributed anecdotes, memories, and curiosities told by relatives. When a
  person has both `summary` and `memories`, the person page presents them together in one chronological Story &
  Memories narrative — weave the facts cleanly so you do not repeat the same sentence twice.
- **`note` (`data/people.py`):** technical research notes (sources searched, contradictions, letter comparisons,
  reasoning). Shown collapsed under **Research notes** on the website, so technical detail is fine here — still keep
  unapproved sensitive content out because it is exported to the website.

## Ancestor signatures (`data/signatures.json`)
An ancestor's own signature (or three-cross mark *†††*) from a marriage register, witness column, census sheet, or
land book brings a page to life.
- Crop cleanly into `crops/sig_<name>_<year>.jpg` (and `sources/`), add via `tools/write.py signatures` (`kind`:
  `"signature"` or `"crosses"`). Shown both on the person's page and in the `/signatures/` gallery.
- **Verify authenticity before adding:** make sure the strokes are genuinely the ancestor's own hand — **not** the
  priest/clerk writing the name on their behalf and **not** a `"L. S."` (*loco sigilli*) copy in a duplicate book.

## Gentle portrait and photo restoration
Family photos sent by relatives are often faded, scratched, tilted, or torn:
- **Keep the untouched original** in `documents/` before any edit.
- **Gentle restoration only:** straighten, crop out borders/thumbs, adjust exposure/contrast, and remove minor dust or
  scratches **without inventing or hallucinating facial features**.
- **Optional subtle colourisation:** only for **portraits** (never for register scans, documents, or historical maps),
  and always saved as a separate `_color` derivative (e.g. `photo_jan_novak_1925_color.jpg`) alongside the restored
  original.
- **Always report edited photos explicitly** to the user (which file was restored or colourised) and get their approval
  before putting a modified version on the website.

## Curiosities ("fun facts") – collect continuously
Whenever you come across something unusual while reading an entry, write it **at once** into
`data/curiosities.md` as a short paragraph and tell the user as a story. After each bigger round run
`python3 -I tools/ideas.py`. The tool goes through the data and lists ideas (weddings shortly before a birth,
a family in one house, marriages between relatives, longevity, epidemics…). Check each idea in the entry before you
write it.

What tends to be interesting (all from one real family tree):
| Type | Example of how to write it |
|---|---|
| Weddings just in time | a table: wedding – child – after how many days (compute exactly); "a perfect hit": born 267 days after the wedding – probably conceived on the wedding night |
| Illegitimate children, legitimation | "The name survived thanks to a single mother" – the surname came from the mother; a legitimation note in the margin |
| A hundred years in one house | the same house over 3–5 generations, who was born and died there |
| An ancestor in the tree several times | grandfather and grandmother were distant relatives (`SAME`) – where the branches met |
| Unusual names | a first name after a saint (and how the registers mangled it) |
| Notable witnesses and godparents | a councillor, mayor, priest or manorial official at an ordinary craftsman's wedding |
| Dispensations | a wedding with the bishop's permission (kinship, no banns, Advent) |
| Trades in the family | tailors, gunsmiths, a barber-surgeon, a brewer… as one paragraph across all lines |
| Women's fates | twice widowed within ten years; a maid who married a widower 25 years older |
| Children who lost their parents early | the mother died after childbirth, the father in an epidemic – who raised the children |
| Epidemics and wars | cholera 1831/1849/1866, wars, the Spanish flu 1918 (cause of death in the entry!) |
| Modern times | a civil wedding and court permission for an under-age bride; moving after 1945 |
| Family story vs. register | "the family said Marie, actually Anna"; a confirmed family legend ("grandma came from a farm") |
| A lost beginning | where a line ends and why (burnt books, an illegitimate child without a father) |
| Newspapers | a clipping about an appointment, award, retirement, death notice – add the image to `documents.json` |
| Maps and houses | a cadastral map crop with the family house circled; the same house on a today's map |

Style: heading `## Short and curious`, 2–5 sentences, concrete dates and places, links to people
`[Name](/person/<slug>/)` and houses `[Holice no. 112](/house/holice-112/)`, `[^n]` footnotes. Put the best 2–4 also
on the home page (`website.json` → `home_curiosities`).

## The main line's story
**The main line** is the starting person's line (birth surname, usually line no. 8 in `LINES`). If the user wants
another one, set `website.json` → `story.line`. The story is called **"The story of the <family>"** (in the
family's language: "Het verhaal van de familie Dubois", "L'histoire des Dubois", "Příběh Novákových"). It has its own
menu item and is the main thing on the home page. Further lines can get their own story in `data/story_<line>.md`
(listed on the Stories page).

**When to write:** as soon as the main line has about 5 generations documented by registers. Do not wait until it
is "finished" – the story can be extended later. `check.py` reminds you. Offer it to the user even if they earlier
said "when there is more data".

**Procedure:**
1. Collect the material: facts, summaries and notes of the people of the main line, `SIDE`, curiosities,
   `memories.json`, `family_info.md`, family memoirs and documents, newspaper clippings, land records and maps.
2. Write a **draft in the chat** and get it approved (length, tone, what yes/no). Below the draft say what comes
   from registers and what from the family, and what you left out as sensitive. Save it only after approval.
3. Save it into `data/story.md`:
   ```markdown
   ---
   title: The story of the Nováks
   lead: One sentence that grips – from whom to whom the story leads.
   ---

   ## Prologue in the mist (1700–1750)
   Jakub Novák was baptised in Holice in 1702[^1] and later took over the family holding[^2].

   [^1]: [Baptism of Jakub Novák 1702](/source/holice_baptism_jakub_novak_1702/)
   [^2]: Land register of the manor, p. 14

   ## The blacksmiths of no. 112 (1777–1874)
   …
   ```
4. Set `website.json` → `"story": {"menu": "The story of the Nováks", "line": 8, "button": "Read the story of the
   Nováks"}` and the home page (`home.heading`, 2–3 enticing paragraphs, a photo). Without `home` the home page shows at
   least the story's title and `lead`.

**What it should look like** (a proven form, about 800–1500 words):
- Chapters by generation, from the oldest ancestor to today. Heading = the person or their role + years
  ("The tailor of Holice (c. 1756–1812)", "The maid who saved the name").
- Each chapter 1–3 short paragraphs: where they lived, how they earned a living, marriage, children, something human
  (an entry, a witness, an accident, a move). End with `Sources:`.
- Concretely: dates, places, house numbers, quotations from the entry in quotation marks. Links to people
  `[Name](/person/<slug>/)` (slugs in `web/src/data/site.json`).
- Place names: archives and OpenStreetMap may spell a place differently from the family and today's official form.
  Ask which form the family uses and keep it throughout the text.
- Honestly: what we do not know, write as a question or a supposition ("probably", "according to the family").
- At the end a chapter about today: only names and relationships of the living, no details.
- The other lines get their space on the line pages (`LINES`, `lines.json`, `HYPOTHESES`), in their own stories and in
  the curiosities.

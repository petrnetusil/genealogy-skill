# How the research works

This page explains what Claude does behind the scenes, so you can follow, steer and check it.

## The project folder
```
data/                    all facts in plain text
  people.py              ancestors by Ahnentafel (Kekulé) number, relatives, open questions, hypotheses
  records.json           every register entry used (with image link, who read it, who checked it)
  transcripts.json       original text and translation of every entry
  volumes.json           the register books used
  research_log.md        every search, also unsuccessful ones
  family_info.md         what relatives told and where it came from
  STATUS.md              where we are and what comes next
  story.md, curiosities.md   texts for the website
  houses.json            (optional) ancestral houses, residents, records, photos and historical maps
  villages/              (optional) verified village chronicles (<slug>.json)
  signatures.json        (optional) handwritten signatures and crosses from records
  customs.md             (optional) period customs and contextual callout boxes
  family_questions.json  (optional) family-friendly open questions per branch
  slugs.json             (auto) frozen person URLs and redirects across deploys
documents/               your scanned family documents
crops/, sources/         record crops (web size in crops/, full resolution in sources/)
work/                    downloaded scans, frame checks (frame_<key>.jpg), SQLite search index (can be cleaned up)
web/                     the website
tools/                   the tools (copied from the skill)
```
Ancestor numbers: you are 1, your father 2, your mother 3; the father of person *n* is 2*n*, the mother 2*n*+1.

## One research round
1. **Choose a target** – the youngest ancestor without a document, and their youngest known event. On larger projects,
   `tools/info.py` (backed by a local SQLite FTS5 cache) and `tools/log.py` let Claude query people, records, and log
   ranges without loading whole files into memory.
2. **Find the book** – which parish or civil registry, which archive, which volume and image (using `tools/folio.py` to
   locate folio numbers quickly).
3. **Download and read** – Claude reads the entry from a native-resolution zoomed crop, including margin notes. When
   handwriting is difficult, it follows a 4-step diagnostic checklist (checking resolution, creating narrow contrast
   strips, comparing the scribe's own letters on the same page, and checking manor/index context).
4. **Record it** (always all steps): volume → record → crop → highlight frame (`work/frame_<key>.jpg` inspected visually)
   → transcription + translation → person.
5. **Log it** in `data/research_log.md` with the exact range searched.
6. **Check** – `tools/check.py` runs 56 consistency checks (dates, biological plausibility, evidence, stories, houses,
   maps, sensitive content), and `tools/find_mentions.py` finds all reader-facing texts that need updating after a
   correction.
7. **Update stories** – every finding is checked against the family story, curiosities, village chronicles and person
   summaries.

## Statuses of facts
| Status | Meaning |
|---|---|
| `doc` | documented – read directly from an original record image |
| `prob` | probable – data agree, but no direct proof |
| `fam` | from the family or a family document |
| `mh` | only from somebody else's online tree – a clue, not proof |
| `unk` | unknown – just a place in the tree |

## Four eyes & helper checks
Helpers (sub-agents) can search several books in parallel using structured briefs (`tools/prepare_brief.py`), and their
reports are verified deterministically (`tools/check_findings.py`) before the main model checks the images. Uncertain
or key readings, and every conflict with another source (even a professional genealogist), go to an **independent
second model** that re-reads enhanced crops without seeing the first reading. Each record lists who read it and who
checked it.

## Hard questions
When two candidates compete (e.g. two possible fathers), Claude opens a *case* (`tools/cases.py`) with candidates,
evidence for and against, and an estimate. A proof summary (`data/proof_summary.md`) explains the key links of the main
line in the style of the Genealogical Proof Standard.

## Houses, villages & beyond the registers
- **Ancestral houses:** `tools/houses.py` finds recurring house numbers in your tree and validates `data/houses.json`;
  `tools/ellipse.py` marks the exact house or parcel on historical cadastral and aerial maps (`tools/cuzk_maps.py`,
  `tools/geolab.py`).
- **Village chronicles & visual archives:** `tools/commons.py`, `tools/europeana.py`, `tools/akon.py`, `tools/ddb.py`,
  and `tools/heimatbuch.py` find verified historical context, postcards, and *Heimatbücher* to enrich `data/villages/`.
- **Beyond the registers:** when registers end or are missing: land records and urbaria (`tools/bernirula.py`,
  `tools/mnl.py`), censuses and population registers, notarial records, military records, newspapers (`tools/anno.py`,
  `tools/kramerius.py`), libraries (`tools/libraries.py`), and archival fonds (`tools/narp.py`). See
  `skills/genealogy/methodology/beyond_registers.md` and the country guides.
- **GEDCOM round-trip:** import trees with `tools/ged_import.py` and export full GEDCOM 5.5.1 archives (or incremental
  `--diff` merges) with `tools/ged_export.py`.

## Writing to archives
Some records exist only in reading rooms or offices. Claude prepares a short, polite e-mail – **one per institution**,
then waits for its reply – and logs it in `data/archive_requests.md`. You send it yourself.

# Village chronicles – local historical timelines

**Goal:** build a verified chronological timeline of **significant local events** for each ancestral village or town.
On the website, verified events appear both on dedicated village pages (`/villages/`, `/villages/<slug>/`) and
automatically inside each ancestor's Life Story and Metro Timeline (only events that happened during that ancestor's
lifetime in that village).

---

## 1. Data format (`data/villages/<slug>.json`)
File name: lowercase ASCII without diacritics, words separated by hyphens or underscores (e.g. `data/villages/holice.json`).
Only the main coordinator writes files in `data/villages/` (after verification); helpers write drafts into
`work/helpers/<batch>/`.

```json
{
  "village": "Holice",
  "place": "Holice",
  "re": "Holic",
  "intro": "1–2 plain sentences introducing the village or market town for the family.",
  "emblem": {"title": "Holice coat of arms", "svg": "<svg viewBox=\"0 0 120 120\">...</svg>"},
  "photos": [
    {"img": "postcard_holice_1910", "caption": "Main square around 1910.", "date": "c. 1910", "source": "AKON ÖNB"}
  ],
  "events": [
    {
      "from": 1866,
      "to": 1866,
      "title": "Cholera outbreak and troop movements",
      "text": "One concrete sentence tied specifically to this village.",
      "w": 3,
      "status": "verified",
      "sources": ["Author: Local History (1925), p. 42", "https://example.org/chronicle"],
      "quote": "Verbatim sentence copied from the source during research.",
      "found_by": "AI model <Name> <version> (<date>)",
      "verified_by": "AI model <SecondName> <version> (<date>)",
      "note": ""
    }
  ],
  "searched": ["Sources already checked with no hits, so nobody repeats them."]
}
```

- `place`: matching key in `data/places.json` (its `re` determines which ancestors lived in the village); optional `re`
  overrides the regex when needed.
- `emblem` and `photos` are optional (`photos` supports then/now `pair` groupings and `/full/<img_key>.jpg` Lightbox).
- **Impact weight `w` (1–3):**
  - `3` — affected virtually everyone in the village (village-wide fire, plague, occupying armies, major flood, local
    abolition of serfdom or major border change),
  - `2` — major milestone (building/rebuilding church or school, railway arrival, wave of emigration, WWI fallen),
  - `1` — smaller notable event (local society founded, road or bridge built, minor disaster).
- **`status`:** `"draft"` (search agent) → `"verified"` (independently confirmed) / `"disputed"` (uncertain or
  conflicting sources) / `"refuted"` (source does not support the claim). **Only `"verified"` events are published to
  the website.** Keep `"draft"`, `"disputed"`, and `"refuted"` entries in the JSON file so the same dead leads are not
  researched again.

---

## 2. Event checklist (what counts as significant)
Look for events that **directly affected ordinary residents** — not lists of mayors, tourist trivia, or generic national
history (general historical context belongs in optional `data/history.json`):
- First written mention of the settlement; major changes of lordship/manor only if they affected subjects (e.g.
  confiscations, new obligations).
- Wars & troop movements (Thirty Years' War, 18th-century wars, Napoleonic campaigns, 1866, WWI, WWII — quartering,
  field hospitals, battles, front lines).
- Epidemics & famines (plague waves such as 1680 or 1713–15, 1771–72 famine, cholera 1831/1855/1866, 1918 influenza).
- Disasters: village-wide fires, major floods, storms, crop failures.
- Parish, church & school: building/rebuilding of the church, founding of a parish or school, parish boundary shifts.
- Social & economic shifts: serfdom (*robota*) and peasant uprisings, abolition of serfdom, railways, factories, mines,
  dominant local trades, waves of overseas or urban emigration.
- Civic infrastructure: volunteer fire brigade, cultural/sports associations, electrification, telephone, waterworks.
- **WWI (1914–18):** fallen soldiers from the village (war memorial, check whether any direct ancestors or siblings are
  listed!).
- **20th century:** interwar crisis, WWII (occupation, forced labour, resistance, liberation, post-1945 expulsions or
  resettlement), post-war collectivisation, municipal mergers.

---

## 3. Sources (in priority order)
1. **Municipal & school chronicles, memorial books:** regional archive portals (through `tools/polite.py` or browser
   rules in `reference/browser_archives.md`).
2. **Regional topographies, *Heimatbücher* & local histories:** digital libraries (`tools/kramerius.py books <stem>`,
   `tools/heimatbuch.py`, `tools/libraries.py`, `archive.org` for pre-1930 works; read-only DNNT works may be read and
   cited by page, never downloaded).
3. **Regional newspapers:** `tools/kramerius.py --library ...`, `tools/anno.py`, Delpher, BelgicaPress, Gallica.
   - **Fraktur OCR tip (pre-1945 German/Czech papers):** for words of 7+ characters, also try fuzzy queries such as
     `text_ocr:Word~1 AND NOT text_ocr:Word`, combining the village name with `"fire"`, `"school"`, `"society"`, or
     family surnames.
4. **Historical postcards & photos:** `tools/commons.py`, `tools/akon.py`, `tools/ddb.py`, `tools/europeana.py`
   (optional `photos` array in the village JSON).
5. **Official municipal websites & war-memorial databases:** official history pages, national war-graves and memorial
   portals (cite the exact page URL).
6. **Wikipedia:** signpost only — follow and cite its underlying primary or published source, never Wikipedia alone.

**Hard rule:** every event requires a verifiable source (book + page, archive reference, or exact URL). No source = do
not write the event.

---

## 4. Strict two-agent workflow (search → independent verify)
Work in small batches (~5–8 villages prioritised by ancestor count from `data/people.py` and `data/places.json`), and
track batch progress in `data/STATUS.md`.

1. **Search agent (creates `"draft"`):**
   - Works through the checklist for each village and writes JSON into `work/helpers/villages_<batch>/` with
     `status: "draft"` and a verbatim `quote` copied from each source.
   - **Write strictly what the source says:**
     - **Zero speculation about ancestors** in `text` (never write *"which the Novák children probably attended"* — put
       any family link hypothesis in `note` only).
     - **Zero unsourced general-history padding** (do not add *"until the abolition of serfdom in 1848"* unless the
       source states it for this village).
     - Set `from` and `to` strictly from the source; if only a single year is attested, set `to = from`.
2. **Independent verifier (different model or clean-context agent who did NOT do the search):**
   - **Must open every single cited source** (URL, PDF, archive scan, or library page), locate the quoted sentence, and
     confirm the year(s), place, and meaning.
   - Marks each event `"verified"`, `"disputed"` (with explanation in `note`), or `"refuted"` (with explanation).
   - **Without opening the source, marking `"verified"` is forbidden.**
3. **Integration (main coordinator):**
   - Copy verified files into `data/villages/<slug>.json`, run `python3 -I tools/check.py` and `npm run data` +
     `npm run test:data` in `web/`, add one batch row to `data/research_log.md`, and save to git.
   - Promote the strongest events directly touching a documented ancestor into `data/curiosities.md` (following the
     storytelling rules in `reference/stories.md`).

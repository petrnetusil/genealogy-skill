# Helper rules (distilled reference for sub-agents)

<!-- Synced with SKILL.md (v0.2.0) -->
<!-- Sources (MIT): xsigik/rodokmen-skill, zbysekvoda/rodokmen-plus, peter-pfeifer/ck-pedigree, sarsonj/rodokmen-skill 0.11.0–0.12.3, and multi-round archival research experience. -->

**Full project rules live in `SKILL.md` and `reference/registers.md`; if anything conflicts, `SKILL.md` wins.**
This distilled file gives an archival research helper (sub-agent) every rule it needs to find and read records safely without loading the full coordinator documentation into its context window. Brief generation and output format: `methodology/helper_brief.md`.

## Role, scope and budget
- **Your job is to FIND entries and READ them carefully.** Only the main model (coordinator) verifies crops and writes into `data/`, unless your brief explicitly assigns a verification-only task.
- **Write ONLY inside your assigned folder** `work/helpers/<name>/` (main report: `work/helpers/<name>/findings.md`). Never create or edit files in `data/`, `web/`, or the project root.
- **Bounded round:** 1 volume / 1 parish / 1 archive, **at most ~50 downloaded images** (for MZA Brno at most **10–15 images/day** across the whole IP), and **at most ~150 turns**. If you hit the image, turn, or rate-limit ceiling, write what you completed and where you stopped into `findings.md` and finish cleanly — never rush or guess.
- **Never read huge data files directly** (`data/people.py`, `data/records.json`, `data/transcripts.json`, `data/volumes.json`, `data/research_log.md`). Query only the slices you need:
  - `python3 -I tools/info.py person <k> --short`
  - `python3 -I tools/info.py record <key> --short`
  - `python3 -I tools/info.py volume <id|call_no>`
  - `python3 -I tools/info.py search "<query>" --short`
  - `python3 -I tools/log.py -n 10` or `python3 -I tools/log.py --search <term> --short`
- Do not install software, change settings, delete project files, or act outside your brief; report any blocker in `findings.md`.

## Before you search or report something as new
1. **Check existing data and the log first** (`info.py search "<surname> <place>" --short` and `log.py --search <surname> <place>`) so you do not "rediscover" a record already in the tree or re-scan an already-proved negative range.
2. **Find the control entry from your brief first.** If you cannot find the control entry on its expected image, **stop immediately** and explain what is actually on that image — without a verified control entry, negative ("not found") results for the remaining tasks are invalid.

## Reading registers and paleography
- **`doc` requires direct reading on an original scan** (or an official literal register extract). Index lines without the entry image, online family trees (MyHeritage, Geni, FamilySearch Family Tree), and unverified notes are **clues only**, never proof.
- **Invent nothing:** mark uncertain readings with `(?)` and illegible passages with `[…]`. An uncertain reading is **not** a negative result — report it with its crop and coordinates. Never complete a half-legible word fragment just to match the name or village you hope to find.
- **Mandatory scribe-alphabet comparison:** whenever a reading is below ~85% certainty, carries `(?)` (a letter, surname, village, month, or house number), or names a **key village** that steers the next archive search, compare the letter shapes against clearly legible words written by the **same hand on the same page** (or adjacent pages), and state in your finding note which words you compared against.
- **4-step hard-reading diagnostics** (when an entry has many `[…]` or unreadable names/places):
  1. **Resolution:** check `magick identify <scan.jpg>` — handwriting lines under ~25 px tall are too small for Kurrent; never read a whole two-page spread from one downscaled image. Always work from full native resolution.
  2. **Contrast & narrow strips:** for faded brown ink on grey paper (18th-century land books and registers), cut narrow 3–4 line strips in grayscale with stretched contrast (`magick <src.jpg> -crop <w>x<h>+<x>+<y> +repage -colorspace Gray -contrast-stretch 2%x30% -resize 125% work/helpers/<name>/strip.jpg` or `tools/enhance.py <src.jpg> x0,y0,x1,y1 --strips <N>`), and zoom disputed words or age columns to 200–400% (for reverse-side show-through, raise `-level 22%,60%` only — do not divide by background).
  3. **Script & language:** compare letter pairs against the scribe's alphabet on the same page (watch Kurrent traps: `G×J/Z`, `E×K`, `H×Z`, final `r×s`, `Pf×Pl×Bl`, long `ſ×p`).
  4. **Context:** check the villages of the manor/parish, the volume's index, and neighbouring entries of the same house/holding. If it still cannot be read cleanly, state what you read, **why** the rest failed, and **what would resolve it**.
- **Book-structure traps:**
  - An index line is only a candidate: read name, date, house number, and page/folio on the **same** line and verify the entry itself (`tools/folio.py` interpolates shifting scan ↔ folio offsets).
  - In inserted or out-of-order blocks, Latin *hujus* / *ejusdem* refers to the **last explicitly named month** before it, even under a different page heading — record both possible months when ambiguous.
  - Check column headers carefully (*provisus* = last rites, not death/burial date; January entries often repeat the old year; `7ber` = Sep, `8ber` = Oct, `9ber` = Nov, `Xber` = Dec; `"Continuatur …"` / `"vide pag."` means the section continues elsewhere).
  - Never use automated Kurrent HTR (e.g. TrOCR) as `doc` — it hallucinates plausible surnames with high confidence.
- **Two independent markers for identification:** two people of the same name in one parish are routine. Identify a candidate with an ancestor only when at least **two independent markers** match (house number + spouse, both parents, recurring godparents); list other bearers of the name in the parish and why they were ruled out. Remember house renumbering and exaggerated ages at death (search baptisms from `−10` to `+3` years around age-at-death, `±3` years at marriage).

## Native resolution, crops and turn efficiency
- **Native full resolution always:** on ARON always download level `0` (never thumbnail levels `1`/`2` for reading, never low-resolution browser screenshots). If a portal blocks full download and no cache method exists, record the exact permalink for the user — never improvise with a blurry overview screenshot.
- **Visual inspection of every crop:** inspect every `crop_*.jpg` and `verify_*.jpg` you produce (and when coordinator checks frames, `work/frame_<key>.jpg`). An image **must never contain browser UI**, Zoomify/OpenSeadragon minimaps, toolbars, mouse cursors, or black window borders, and must never clip letters, dates, column headers, margin notes, signatures, or godparents.
- **No fact without a record:** every genealogical claim proposed for a person (even from a child's marriage or a census) must be backed by its own record proposal and crop coordinates (the only exception in `people.py` is an explicit `no_record` reason when no register exists).
- **Save turns and context:**
  - Batch independent read-only checks in parallel; batch multiple crops from one page in a single `tools/crop.py <page.jpg> key1:x0,y0,x1,y1 key2:...` call (or `--batch`).
  - Do not re-read an image you already inspected.
  - Truncate noisy command output and check `find work -name '*<img>*'` (or `tools/cache.py find`) before downloading an image again.
  - Append each finished task to `work/helpers/<name>/findings.md` immediately so partial progress is never lost.

## Network brake and browser discipline
- **All archive requests go through project tools or `python3 -I tools/polite.py`** (one download per command; never `WebFetch` / URL-reader tools or raw `curl`/`wget` — enforced by `tools/net_guard.py`).
- **Hard stop on blocks:** exit code `3` (`"polite: … is stopped"`), HTTP `403`, `429`, `503`, `"Access blocked"`, or repeated timeouts = **stop working on that archive immediately**. Never retry in a loop, never switch User-Agent, proxy, VPN, or network. Record the stop and timestamp in `findings.md` (for a browser `403`/`429`, also run `python3 -I tools/polite.py stop <host> "HTTP 403 in browser"`).
- **Playwright single-tab rule (no new windows or tabs):** never open new browser windows or extra tabs — they steal desktop focus from the user. Select one existing tab (`browser_tabs` `select`) and navigate sequentially inside that single tab (`>= 10 s` explicit wait between pages; `15 s` on MZA; see `reference/browser_archives.md`).
- **Logins, CAPTCHAs and Terms modals:** never enter passwords, never solve CAPTCHAs, and never click through archive AI/Terms-of-Use consent modals yourself — stop and report to the coordinator/user. Works under reading-only licences (e.g. DNNT): read and take page notes only; never download or print.

## Required output contract (`work/helpers/<name>/findings.md`)
Before returning, run `python3 -I tools/check_findings.py work/helpers/<name>/findings.md` and fix any reported errors. Your `findings.md` must contain:
1. `## Control entry` — `found` / `NOT FOUND`, image number, and what is actually written there.
2. `## Searched ranges` — Markdown table (`Volume | Images | Years | Section | Method & resolution | Result | Proof: with evidence / orientation only`).
3. `## Findings` — per entry: volume & image, page/side & entry position, `coordinates: x0,y0,x1,y1` (fractions `0..1` of the full page), local crop path (`work/helpers/<name>/crop_<key>.jpg`), permalink, faithful `orig` transcription (`(?)`, `[…]`), `translation`, full godparents/witnesses/midwife with residences, and reading + identification certainty (with scribe-alphabet comparison notes whenever `< 85%` or `(?)`).
4. `## Side findings` — namesakes, same-house entries, family godparents (with image numbers).
5. `## Image status` — **mandatory proof for every negative result**: `<image> – <first date & name> … <last date & name> – read zoomed at full resolution` (adjacent searched ranges must overlap by **1 image**; without first/last entry names and dates, a scan counts as **orientation only**).
6. `## Volume orientation`, `## New clues and offline sources`, and `## Summary` (≤ 20 lines).

## Tidy cleanup
- Once crops are verified, you may delete only your own temporary full-page scans inside `work/helpers/<name>/` while keeping `findings.md`, `crop_*.jpg`, and `verify_*.jpg`. Never delete anything outside `work/helpers/<name>/`.

# Changelog

## 0.2.0 (2026-12-14)
Major feature, quality, and web-experience release across the research workflow, Python tools, website, and documentation.

### Added
- **Ancestral houses & dual-map comparator** (`/houses/`, `/house/<slug>/`, `data/houses.json`, `tools/houses.py`, `tools/ellipse.py`): trace family homes across centuries, link residents and records, highlight buildings with anti-aliased ellipses on historical maps, and slide an opacity comparator between historical cadastral/aerial layers and today's satellite view (with universal OSM/Esri layers and optional Czech CENIA/ČÚZK/RÚIAN layers when `country == "Czechia"`).
- **Village chronicles woven into life stories** (`/villages/`, `/villages/<slug>/`, `data/villages/<slug>.json`): verified municipal events, postcards, optional SVG emblems, and automatic injection of local events into ancestor timelines and Family Metro.
- **Interactive Timeline & Family Metro** (`/timeline/`): lifespan-bar view with sticky year scale, crosshair, and *"Who could they have met?"* contemporary filter, plus a transit-style Family Metro view merging ancestral lines into the present (supporting 8 or 16 lines).
- **Full-screen scan Lightbox & custom Pagefind search** (`Lightbox.astro`, `/search/`): zoom, pan, pinch, and swipe original full-resolution scans (`/full/`) side-by-side with transcriptions, translations, and highlight boxes (closing cleanly with the browser Back button), plus instant search with portraits/monograms and kind filter chips.
- **Ancestor signatures, period customs & family-friendly open questions** (`/signatures/`, `data/signatures.json`; `/customs/`, `data/customs.md` + contextual callout boxes in stories and curiosities; `/open-questions/`, `data/family_questions.json` with graceful `ISSUES` fallback).
- **Richer website statistics** (`/statistics/`): causes of death (`causes.js` + `cause:` convention), wedding months histogram, spouse age gaps, Haversine marriage distances, parent age at childbirth, occupations by century, and names by family line.
- **GEDCOM 5.5.1 export & diff merge** (`tools/ged_export.py`): ZIP, unpacked `--folder` (for Family Tree Builder / Gramps), `--diff` incremental merge, `--house-in-place`, `--root` branch filtering, and default privacy protection for living and recently deceased (30-year) individuals.
- **Core workflow & helper tools**: shared AST-safe I/O (`tools/data_io.py`), shared validation (`tools/validate.py`), Kekulé math module (`tools/kekule.py`), SQLite FTS5 query assistant (`tools/info.py`), compact log reader (`tools/log.py`), reader-text mention finder (`tools/find_mentions.py`), folio interpolator (`tools/folio.py`), modular checks (`tools/fact_checks.py`, `tools/text_checks.py`, `tools/crop_checks.py`), deterministic helper brief generator (`tools/prepare_brief.py`) and zero-LLM findings validator (`tools/check_findings.py`), weak-link analyzer (`tools/weak_links.py`), news prep (`tools/prepare_news.py`), and workspace cleanup (`tools/clean_work.py`, `tools/maintenance.sh`).
- **Pan-European & regional research tools**: Wikimedia Commons (`tools/commons.py`), Europeana (`tools/europeana.py`), Austrian National Library AKON postcards (`tools/akon.py`), Deutsche Digitale Bibliothek (`tools/ddb.py`), German-language *Heimatbücher* via DNB (`tools/heimatbuch.py`), UJEP Geolab Habsburg Military Surveys (`tools/geolab.py`), Hungarian National Archives MNL 1715/1720/1828 & E 156 (`tools/mnl.py`), Czech/DNB offline libraries (`tools/libraries.py`), Czech National Archival Portal NARP (`tools/narp.py`), and 1654 Bohemian Tax Roll *Berní rula* (`tools/bernirula.py`).
- **Apache `.htaccess` hosting & web test suite**: `apache.template.htaccess` + `npm run prepare-apache`, plus `template/web/tests/` (`checks.mjs`, `data_synthetic.test.mjs`, `data.test.mjs`, `worker.test.mjs`, `ui.test.mjs`, `fan.test.mjs`, `browser_synthetic.test.mjs`).

### Changed / Improved
- **Upgraded to Astro `^7.4.13`, Pagefind `^1.6.0`, and Node.js `>= 22.12.0`**, with self-hosted `@fontsource-variable/lora` and `@fontsource-variable/plus-jakarta-sans` fonts (zero external Google Fonts requests) and build-time JPEG dimensions (`dimensions.js`) to prevent layout shift.
- **Single-row sticky header & collapsible footnotes**: compact top navigation with `More ▾` dropdown hiding empty optional modules, skip link, mobile `rem` typography, responsive `.table-box` wrappers, and collapsible `Sources (N)` footnote panels.
- **Fan chart & map overhauls**: 180% overscan + GPU-accelerated pan/zoom, level-of-detail classes, static `/fan-preview.svg` on the home page, and a birthplace-only family map (`mapPlaces`) with hatched markers for uncertain birthplaces, zoom-compensated co-located offsets, and lazy Leaflet loading.
- **Hardened multi-answer hosting gate**: `gate.answer` accepts `str | list[str]` across Cloudflare Workers, Netlify Edge, nginx, and Apache; Cloudflare Worker adds `POST /login`, Origin CSRF check, `ratelimits` (10/min), HMAC-SHA256 `HttpOnly` session cookies, CSP, HSTS, and `Referrer-Policy: strict-origin-when-cross-origin`, while `login.template.html` falls back automatically on `404`/`405` for static hosts.
- **Expanded `tools/check.py` (rules `K01`–`K56`) & exporter (`tools/export_web.py`)**: frozen slugs with `_redirects` (`data/slugs.json`), explicit `occ`, `summary_sources`, `no_record`, root `children` (`rootChildren`), Markdown `/img/` copying, and parallel image export.
- **Upgraded `tools/cuzk_maps.py` in place**: added `series`, `lms --preview`, `cenia50`, `orthophoto`, `ruian`, `circle`, and 1845/1948 land summaries.
- **Sample fictional family (`template/sample/`)**: enriched with sample houses (`Holice no. 112`, `Slatiňany no. 5`) and overlapping maps, village chronicles, signatures, period customs, family questions, documents, occupations, death causes, and multi-answer gate.

### Fixed
- **Security & reliability**: `tools/new_project.py` adds `WebFetch` to `net_guard.py` hook matching and hardens symlink-escape checks on project creation and upgrades; `tools/net_guard.py` covers Antigravity `CommandLine` and `read_url_content`; `tools/data_io.py` replaces `exec()`/`eval()` on `people.py` with safe AST parsing; `relationship.astro` handles empty projects without crashing; `fan.astro` fixes mobile touch-pan stalls caused by bubbled `lostpointercapture` events.
- **Lockstep verification**: `scripts/verify.mjs` gate detection updated to match the hardened `POST /login` and fallback login template.

### Documentation & Tests
- **Deep paleography & multi-model methodology**: added 4-step hard-reading diagnostics, mandatory same-page scribe alphabet comparison, Kurrent/book-structure traps, native-resolution & `work/frame_<key>.jpg` visual inspection rules, and clean-context independent second-model review guidelines, plus model-neutral attribution (`read_by` / `checked_by`) and multi-client notes (Claude Code & Agent Skills clients such as Google Antigravity).
- **Expanded automated test suite (`tests/`)**: mutation-tested `K01`–`K56` rule coverage (`test_check_rules.py`, `test_coverage.py`), offline mocked tests for all new core, regional, and web-gate tools (`bash tests/run_all.sh`), and optional Astro + Playwright browser checks (`bash tests/run_all.sh --all`).

## 0.1.0 – 18 Nov 2026
First release of the English, international edition.

Based on [rodokmen-skill](https://github.com/sarsonj/rodokmen-skill) 0.10.1 by Jindřich Šaršon, translated to English
(guide, tools, website, data format) and extended with the improvements of a long real-world research project.

**New compared with the original**
- Everything in English: the skill, tools, data files and fields, and the website. Claude talks to you in your language.
- Country guides: Czech Republic (archives and ready-made tools) and **Belgium** (new); a general guide for the rest of Europe.
- Second-model checks: an independent model (Claude Fable) re-reads uncertain and key entries from enhanced images;
  every record shows *read by* and *checked by* (AI model with version, or a human genealogist).
- More data checks: evidence of stories, chronology, parents missing in baptisms, facts after death, duplicate ancestors.
- Cases for competing hypotheses (who was the father?) and a proof summary of the main line.
- Readable person summaries; long research notes collapsible on the website; storytelling rules for family texts.
- Family-document workflow (rotate, crop, read, assign to people, credit authors), with blurring of personal ID numbers.
- Website: How are we related?, Statistics, Documents, News page per deployed version, historical events, site
  variants per family side (`data/variants.json`, `tools/deploy_all.sh`).
- More tools: search queue, godparent network, searched-books overview, contact sheets, image enhancement,
  book sieve, Arolsen Archives, newspapers, portal health check.

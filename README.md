# Genealogy – a Claude Code skill for your family tree

**From family memories, through digitised parish registers and historical maps, to a private family website your whole family will love exploring.**

This skill turns [Claude Code](https://claude.com/claude-code) into a patient genealogy companion. You bring what the
family remembers – names, a few dates, old certificates and photos. Claude searches online archives, reads old
handwriting (Latin, German, Dutch, French, Czech…), cuts out every entry it uses, writes a transcription and a
translation, keeps a thorough research log, traces the houses your ancestors lived in, and builds a fast, searchable
family website with a fan chart, interactive timeline, historical maps, village chronicles, and the original scan
behind every single fact.

It is made for people who have **never done genealogy and never programmed**. Claude does the technical work; you
contribute knowledge of your family and make the decisions.

![Family tree from parish registers and a family website – fan chart, map and stories (sample family)](docs/img/banner-family-tree-website.jpg)

**Current version: 0.2.0 (14 Dec 2026).** See [CHANGELOG.md](CHANGELOG.md).

> **Before you start**
>
> This skill **does not replace a genealogist**. It is a tool that can read a lot of registers quickly – and AI
> makes mistakes: it misreads a name, confuses two Johns from the same village, or joins families that do not belong
> together. The skill fights this – every fact has a source and a crop of the original entry, findings are
> cross-checked, an independent second AI model re-reads difficult entries, and uncertain things are marked as
> such. Still, **you are responsible for your tree**. Use it at your own risk, and ask a professional or a
> genealogical society when the stakes are high (inheritance, publication, disputed lines).

## What's New in v0.2.0

v0.2.0 transforms the project from a parish-register assistant into a complete family-history studio:

- **Ancestral Houses & Interactive Map Comparator** – trace family homes back across centuries, slide smoothly between
  historical cadastral or aerial maps and today's satellite view, and link every house directly to its residents and
  parish records.
- **Village Chronicles Woven Into Life Stories** – verified municipal events and historical postcards are woven
  automatically into each ancestor's personal timeline so you see what was happening in their village while they lived.
- **Interactive Family Metro & Lifespan Timeline** – explore overlapping lifespans with *"Who could they have met?"* or
  switch to a transit-style Family Metro view where ancestral lines merge into the present.
- **Full-Screen Scan Lightbox, Instant Search & GPU Fan Chart** – zoom, pan, and swipe original register scans
  side-by-side with transcriptions, translations, and highlight boxes; search instantly across people, houses, villages,
  and records with Pagefind; explore a smooth multi-generation fan chart; and browse a birthplace-only map that
  distinguishes documented birthplaces from uncertain ones.
- **Ancestor Signatures, Period Customs & Richer Statistics** – showcase handwritten signatures and illiterate crosses,
  add historical context boxes on period customs, and explore causes of death, marriage distances, parent ages at
  childbirth, wedding seasons, occupations by century, and names by family line.
- **Deep Paleography & Multi-Model Quality Safeguards** – 4-step hard-reading diagnostics, mandatory same-page scribe
  alphabet comparison, independent clean-context second-model re-reading, and **56** mutation-tested consistency checks.
- **GEDCOM 5.5.1 Export & Diff Merge + SQLite Assistant** – export your tree to Family Tree Builder, Gramps, or
  MyHeritage (or diff-merge only new people) with automatic living-person protection, and query large projects fast via
  an FTS5 SQLite index (`tools/info.py`).
- **Broader European Archives & Privacy-First Web Hosting** – search Wikimedia Commons, Europeana, AKON postcards,
  Deutsche Digitale Bibliothek, Hungarian MNL censuses, and Habsburg Military Surveys, with self-hosted fonts and a
  hardened multi-answer login gate across Cloudflare Workers, Netlify, nginx, and Apache.

## Why this skill stands out

- **Every fact is verifiable** – no orphan claims in a black-box database. Every date, name, house, and story cites its
  original register entry, highlighted crop, transcription, translation, and who read and checked it.
- **Plain text you own forever** – your entire tree lives in readable text files and image folders on your computer. No
  lock-in, no subscription required to keep your work, and full GEDCOM 5.5.1 round-trip compatibility.
- **A website built for relatives, not just researchers** – single-row navigation, collapsible sources, family-friendly
  open questions, rich interactive views (fan chart, family metro, map comparator, full-screen scan lightbox), and
  optional separate websites per family side.
- **Built-in discipline against AI hallucinations** – negative searches are logged with exact image ranges, competing
  hypotheses are weighed with explicit evidence, and helper agents are checked deterministically before anything enters
  your tree.

## What you get

- A **project folder** on your own computer with all data in plain text files (people, records, houses, village
  chronicles, signatures, transcriptions, research log), downloaded register crops, and your scanned family documents.
- A **research process you can follow**: every search is logged (including unsuccessful ones), every reading can be
  checked against its image, open questions are tracked.
- A **family website** (static, fast, works on phones) with:
  fan chart and pedigree, an interactive lifespan timeline and **Family Metro**, **ancestral houses** with an interactive
  map comparator, **village chronicles**, **ancestor signatures**, **period customs**, a page for every ancestor and
  family, original record crops in a full-screen **Lightbox** with transcription and translation, a birthplace **map**,
  stories and curiosities, deep **statistics**, a *"how are we related?"* calculator, instant **search**, a research log,
  and open questions – protected by a family question (password gate).
- Optional **separate websites per family side** (e.g. one for your father's ancestors, one for your mother's).

## Where it works

| Region | Support |
|---|---|
| **Czech Republic** (Bohemia, Moravia, Silesia) | Deep: ready-made download tools for several regional archives, historical maps & cadastre (`cuzk_maps.py`, `geolab.py`), 1654 Tax Roll (`bernirula.py`), and guides for all archives. |
| **Belgium** (Flanders, Wallonia, Brussels) | Detailed research guide: civil registration, population registers, parish registers, State Archives portal, FamilySearch, societies. |
| **Central Europe & Hungary** (Austria, Germany, Poland, Slovakia, Hungary, …) | General workflow with FamilySearch, Matricula, Geneteka, Arolsen Archives, ANNO newspapers, Hungarian MNL censuses (`mnl.py`), AKON postcards (`akon.py`), Deutsche Digitale Bibliothek (`ddb.py`), and *Heimatbücher* (`heimatbuch.py`). |
| **Pan-European & Worldwide** | Universal tools for Wikimedia Commons (`commons.py`), Europeana (`europeana.py`), and any online register portal. Contributions of country guides are welcome – see [docs/adding-a-country.md](docs/adding-a-country.md). |

## What you need

- **Claude Code** (desktop app for Mac/Windows or the command line) and a paid Claude subscription. A family tree is
  long work – plan several evenings; the cheapest *Pro* plan is fine for trying it, a *Max* plan is more realistic
  for a whole tree. You can downgrade afterwards – your data and website stay.
  - *Multi-client note:* The skill is built for Claude Code (`.claude-plugin/`), and follows the open Agent Skills
    structure so it is also compatible with other Agent Skills clients such as **Google Antigravity** – point the client
    to `skills/genealogy/`.
- A computer with **macOS or Windows** (Linux should work but is untested).
- **Python 3, Node.js (>= 22.12), ImageMagick and git.** You do not have to install them first – Claude checks what is
  missing and helps you install it.
- For archives that only work in a web browser (and for FamilySearch), the **Playwright** browser plugin for Claude:
  `/plugin install playwright@claude-plugins-official`, then restart Claude Code.
- Optionally a free [Cloudflare](https://www.cloudflare.com) (or Netlify) account, or an Apache/nginx server, to publish
  the website for your family.

## Installation

### Option A – as a plugin (recommended)
In Claude Code type:
```
/plugin marketplace add petrnetusil/genealogy-skill
/plugin install genealogy@genealogy-skill
```
Restart Claude Code. To get updates automatically, open `/plugin` → **Marketplaces** → `genealogy-skill` →
*Enable auto-update*. Or update manually:
```
claude plugin marketplace update genealogy-skill
claude plugin update genealogy@genealogy-skill
```

### Option B – manually
Download this repository (**Code → Download ZIP** or `git clone`) and copy the folder `skills/genealogy` to
`~/.claude/skills/` (Windows: `C:\Users\<you>\.claude\skills\`), so that you have `~/.claude/skills/genealogy/SKILL.md`.
Restart Claude Code.

## First steps

1. Start Claude Code and say, in any language:
   > I want to build my family tree.

   or type `/genealogy`.
2. Claude checks your computer, creates a project folder (e.g. `~/Genealogy`) and starts asking about your family.
   Have ready what you know about parents, grandparents and great-grandparents, and photos of family documents
   (birth and marriage certificates, death notices, prayer cards, letters).
3. **Next time, open Claude Code directly in the project folder** (`cd ~/Genealogy && claude`, or choose the folder in
   the app). Claude reads where you stopped and continues.

Want to see a website first? Say *"Show me the sample website."* Claude creates a demo project with a fictional family
(including sample ancestral houses, village chronicles, signatures, timeline, and dual-map comparator).

A detailed walk-through for beginners is in **[docs/getting-started.md](docs/getting-started.md)**.

## How it works

| Phase | You | Claude |
|---|---|---|
| 0. Setup | approve installing programs | creates the project |
| 1. Family interview | tell what you know, upload documents, ask older relatives | records everything, reads your documents, prepares questions |
| 2. Registers, houses & archives | decide disputed readings | finds the books, downloads and reads entries, makes crops, transcriptions and translations, traces houses and village chronicles, keeps the research log |
| 3. Stories | add family anecdotes, approve texts | collects curiosities and period customs, writes the story of your family |
| 4. Website | look at the preview, say what to change | builds the website and checks its data & layout |
| 5. Publishing | create a Cloudflare/Netlify account (or use Apache/nginx), approve the content | publishes the website behind a multi-answer family question |

More in [docs/workflow.md](docs/workflow.md) and [docs/website.md](docs/website.md).

### Quality safeguards
- Every fact points to a record; every record has a full-resolution scan (`/full/`) and web crop with the exact entry
  highlighted (`work/frame_<key>.jpg` verified visually).
- Every record states **who read it and who checked it** – e.g. *read by AI model Claude Opus 5.5, checked by AI model
  Claude Fable 5.2* or *by genealogist N. N.*
- **4-step hard-reading diagnostics & same-page scribe alphabet comparison** whenever handwriting is difficult, plus an
  **independent second model** that re-reads uncertain and key entries from enhanced images without seeing the first
  reading.
- **56 automatic consistency checks** (`tools/check.py`, mutation-tested): impossible dates, biological plausibility,
  parents missing in a baptism, facts after death, duplicate ancestors, stories without sources, house/map checks, and
  sensitive-content review.
- **Deterministic helper validation** (`tools/prepare_brief.py`, `tools/check_findings.py`): sub-agent findings are
  checked mechanically before entering the tree.
- **Competing hypotheses** (who was the father?) are tracked as cases with candidates, evidence and probabilities.
- Negative results are logged with their exact range, so nothing is searched twice and nothing is claimed absent
  without proof.

## What is in the repository
```
skills/genealogy/
  SKILL.md          the guide Claude follows (phases, rules)
  VERSION           current skill version (0.2.0)
  reference/        detailed guides: installation, reading registers, portals, methodology, data format,
                    stories, privacy, website; countries/ (Czech Republic, Belgium, …)
  methodology/      helper (sub-agent) rules & brief template, house history, village chronicles,
                    sources beyond registers, tips from users
  tools/            Python tools (data I/O & validation, crops & ellipse highlights, 56 data checks,
                    SQLite FTS5 query assistant, GEDCOM 5.5.1 export & diff, website export, fan chart,
                    archive & historical-map tools, polite network brake, …)
  template/         project template: empty data, a fictional sample family, the website (Astro + Pagefind)
docs/               guides for people: getting started, workflow, website, privacy, adding a country, FAQ
tests/              automated Python & web tests
.claude-plugin/     plugin manifest
```

## Privacy
Your project contains personal data about your family. It stays on your computer. The website is protected by a
family question (supporting one or multiple accepted answers) and is excluded from search engines; without a question
set, the tools refuse to publish. Fonts are self-hosted directly with the website so browsers make zero requests to
third-party font servers. This is still light protection against casual visitors, not a bank vault – anyone who knows
the answer sees everything.

Claude writes only the name and birth year of living people, protects living and recently deceased people (within 30
years) in GEDCOM exports by default, and asks you before publishing anything sensitive (illegitimacy, illness, crime,
causes of death of the recently deceased). On recent certificates it blurs personal ID numbers. See
[docs/privacy.md](docs/privacy.md). If you back up your project to GitHub, use a **private** repository.

## Security
The skill is plain text (instructions for Claude) and Python/JS scripts – you can read all of it here.
- **No code runs automatically.** The plugin has no hidden remote hooks or background services. Scripts run only when
  Claude needs them, and Claude Code asks you first. The one optional exception is the **network guard**
  (`tools/net_guard.py`), which Claude offers when creating a project: before commands or web fetches it checks that
  archive requests go through the polite network brake. It downloads nothing and sends nothing.
- **Polite to archives.** Archives block IP addresses after bursts of requests. All tools share a per-site rate limit
  (`tools/polite.py`) and stop for a while when an archive complains.
- **Where scripts write:** into your project folder, plus a small brake state and an image cache in `~/.cache/`
  (max. 5 GB, can be deleted any time).
- **Where scripts connect:** archive portals, museum/newspaper libraries, OpenStreetMap (map coordinates), the npm
  registry when installing the website, and Cloudflare/Netlify only when you publish. Your data is never sent anywhere
  else.

## Feedback
Found a misreading, a bug, or have an idea? [Open an issue](https://github.com/petrnetusil/genealogy-skill/issues/new)
(please never post data about living people). While working, Claude keeps a file `notes_for_skill.md` in your project
with improvement ideas – without any family data – which you can send along if you want.

## Acknowledgements
This project is an English, internationalised fork of **[rodokmen-skill](https://github.com/sarsonj/rodokmen-skill)
by Jindřich Šaršon (sarsonj)** – thank you! His Czech skill is the foundation of everything here: the research method,
the tools and the website. I started using it for my own family, then made my own copy with many extensions (second-model
checks, evidence and family checks, competing-hypothesis cases, readable stories and summaries, site variants,
family-document workflow, news pages, SQLite FTS5 assistant, and more) and translated everything to English so that
colleagues abroad can use it.

Several tools, website views, and guides are adapted (MIT) from other forks and related skills – thank you to their
authors:
- **Vojtěch Žoha** ([dejiny-domu-skill](https://github.com/vzoha/dejiny-domu-skill): ancestral house & village history
  methodology, historical maps, visual archives, ellipse highlighting, validation, footnotes, and map-comparator ideas)
- **Zbyšek Voda** ([rodokmen-plus](https://github.com/zbysekvoda/rodokmen-plus): evidence checks, searched books,
  sources beyond registers)
- **Vojtěch Pražák** (cases of competing candidates)
- **Jakub Valenta (xsigik)** (sieve, contact sheets, ancestral houses, lifespan timeline, names-by-line statistics)
- **PaznerA** ([rodokmen-skill](https://github.com/PaznerA/rodokmen-skill): Family Metro timeline view, house-page
  improvements)
- **mpeterka** ([rodokmen-skill](https://github.com/mpeterka/rodokmen-skill): markdown `/img/` export)
- **peter-pfeifer** ([ck-pedigree](https://github.com/peter-pfeifer/ck-pedigree): Kurrent paleography and register-reading
  traps)
- **dano6** ([rodokmen-skill](https://github.com/dano6/rodokmen-skill): Hungarian National Archives MNL tool)
- **miloslavPansky** ([rodokmen-skill](https://github.com/miloslavPansky/rodokmen-skill): 1654 Bohemian Tax Roll tool)
- **arcao** ([rodokmen-skill](https://github.com/arcao/rodokmen-skill): ancestor signatures and marks gallery)
- **Jozef Izso (jozefizso)**, **srameko**, **hnizdiljan**, **xkraust**, **mplisek**, **vlastimilvasek**,
  **Václav Miller (vmi43)**, and **Michal Kos (micl79)**.

The individual files name their exact sources. Thanks also to everyone who shared their experience with the original
skill.

## License
[MIT](LICENSE) – you may use, modify and share it freely; keep the copyright notices.

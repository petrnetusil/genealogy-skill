# The family website

The website is generated from your project data. You never edit HTML – you tell Claude what to change. It is built
with Astro and Pagefind (requires **Node.js >= 22.12**) and bundles self-hosted fonts locally so visitors' browsers make
zero requests to external font services.

## What is on it
- **Home**: introduction, family story teaser, curiosities, birthplace map, the family lines, and fan chart preview.
- **Ancestors** (Chronicle or Table view), **Fan chart** (`/fan` – GPU-accelerated pan/zoom across many generations),
  **Timeline & Family Metro** (`/timeline` – interactive lifespan overlap *"Who could they have met?"* and a transit-style
  branch map), **Lines** (`/lines` and `/line/<slug>`), **Families** (`/family/<id>`), and a page for every **person**
  (`/person/<slug>`, with frozen URL redirects across deploys, readable summary, chronological life story with local
  village events, memories, and collapsible research notes).
- **Ancestral houses** (`/houses` and `/house/<slug>` – optional): building history, linked residents and records, photos,
  and an interactive **dual-map opacity comparator** sliding between historical maps and today's satellite view.
- **Villages** (`/villages` and `/villages/<slug>` – optional): verified chronological municipal events, postcards,
  houses, and local ancestors.
- **Records** (`/records` and `/source/<key>`): every register entry in a **full-screen Lightbox** (zoom, pan, swipe,
  side-by-side transcription and translation, highlighted crop, full-resolution `/full/` scan, and who read and checked it).
- **Signatures** (`/signatures` – optional): gallery of handwritten signatures and illiterate cross marks.
- **Stories**, **Curiosities**, **Period customs** (`/customs` – optional, also injected as context boxes inside stories
  and curiosities), and **Documents** (`/documents` – family certificates and photos, filterable by line).
- **Map** (`/map`): one marker per ancestor at their birthplace (solid for documented birthplaces, hatched for uncertain
  ones with documented basis) plus optional ancestral houses toggle.
- **Statistics** (`/statistics`): causes of death, marriage distances, parent ages at childbirth, wedding seasons,
  occupations by century, names by family line, and completeness metrics.
- **How are we related?** (`/relationship`), **Open questions** (`/open-questions` – family-friendly questions via
  `data/family_questions.json` with automatic fallback to `ISSUES`), **Research log** (`/log`), **News** (`/news`), and
  instant **Search** (`/search` – Pagefind with kind filters, portraits, and monograms).

## Preview
Say *"Show me the website."* Claude runs `tools/export_web.py` and the local preview (`npm run preview` in `web/`). You
can also run data and gate checks with `npm run test:data` (and full browser tests with `npm test` outside a sandbox).

## Publishing
Claude publishes only when you ask, and only when a **family question** is set (`data/website.json` → `gate`):
visitors must answer e.g. *"What was grandma's dog called?"*. You can set one answer or a list of accepted answers
(`"answer": ["blacksmith", "smith"]`).

Supported hosting:
- **Cloudflare Workers** (recommended, free): you create the account; Claude deploys a hardened Worker gate (`POST /login`,
  rate limiting, CSRF protection, HMAC-signed `HttpOnly` session cookie, CSP, HSTS, and `Referrer-Policy` headers).
- **Netlify** (free): protected by a Netlify Edge Function (`gate.js`).
- **Apache `.htaccess`** (standard shared hosting, NAS): run `npm run prepare-apache` to generate `dist/.htaccess` from
  `apache.template.htaccess`, then verify with `npm run verify -- --url https://…`.
- **Own server** (Docker/nginx, CapRover): built-in `Dockerfile` and `nginx.template.conf`.

The shared login template (`login.template.html`) automatically tries `POST /login` first (for Cloudflare Workers) and
falls back on `404`/`405` to setting the SHA-256 fingerprint cookie for static/edge hosts (Netlify, nginx, Apache).

Every deployment becomes a new entry on the **News** page (version number, date, what was added). Deploy in larger
batches rather than after every small change.

## Several websites (optional)
You can publish separate websites for different family sides, e.g. your father's ancestors and your mother's,
each with its own family question. Define them in `data/variants.json`:
```json
[
  {"name": "father", "root": 2, "title": "The Dubois family", "gate": {"question": "…", "answer": "…"}, "domain": ""},
  {"name": "mother", "root": 3, "title": "The Peeters family", "gate": {"question": "…", "answer": "…"}, "domain": ""}
]
```
`tools/deploy_all.sh` then deploys the main site and every variant and checks that each one is protected
(it expects HTTP 401 without the answer).

## Sensitive content
Before publishing, Claude goes through sensitive items with you (illegitimate births, crimes, illnesses, causes of
death of recently deceased people, political persecution). Only what you approve goes online. Living people appear
with name and birth year only.

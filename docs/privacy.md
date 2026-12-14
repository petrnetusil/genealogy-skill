# Privacy and ethics

Genealogy is about real people – many of them close relatives, some still alive. The skill follows these rules,
and so should you.

## Living people
- On the website: **name and year of birth only**. No addresses, no exact birth dates, no photos without consent.
- In issues, e-mails to the skill author or public places: no data about living people at all.

## GEDCOM export (`tools/ged_export.py`)
- By default, living people are exported as **"Living person"** and people who died within the last **30 years** as
  **"Protected person"** (marked `1 RESN privacy`, with personal details omitted).
- Including full details with `--living` happens only on your explicit request – never upload a `--living` export to a
  public website or third-party service without family consent.

## Sensitive information
Illegitimate births, adoptions, crimes and prison, diseases and causes of death, suicides, political persecution,
religion conversions in recent times – Claude lists such findings in `data/sensitive_review.md` and asks you. Only
what you approve is published (`data/website.json` → `sensitive_approved`). Ask yourself: would the descendants mind?

## Recent documents
Certificates from the last ~100 years often show personal ID numbers, exact addresses and medical causes of death.
Claude blurs ID numbers and causes of death on images before they go to the website (keeping the originals only in
your local `documents/` folder).

## Your project and website security
Everything stays on your computer. The website is protected by a family question (supporting one or multiple accepted
answers) and excluded from search engines, with self-hosted fonts so visitors' browsers make zero third-party font
requests. On Cloudflare Workers, the login gate uses `POST /login` with rate limiting, CSRF checks, an HMAC-signed
`HttpOnly` cookie, CSP, and HSTS (and Apache/Netlify/nginx targets fail closed if the gate is missing). Still, anyone
who knows the gate answer sees everything on the site. Back up your project – to a **private** repository or a disk.

## Archives and their rules
Respect the terms of use of each archive and portal: some allow downloads for private research only, some forbid
publishing images. When in doubt, publish your transcription and a link instead of the image. Never let Claude handle
your passwords: you log in yourself.

## Being polite to archives
All tools share a rate limit per website (`tools/polite.py`). Archives that feel overloaded block whole networks –
for hours. Never bypass the brake.

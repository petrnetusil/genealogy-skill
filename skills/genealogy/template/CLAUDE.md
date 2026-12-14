# Family tree project

This is a family tree project guided by the **genealogy** skill.

## At the start of every conversation
1. Load the `genealogy` skill (if not loaded yet).
2. Read `data/STATUS.md` (keep it **≤ 8 KB**; archive finished rounds in `data/rounds_history.md`) and inspect recent
   research log rows via `python3 -I tools/log.py` (never load giant data files in full once the project grows —
   query them with `python3 -I tools/info.py` and `python3 -I tools/find_mentions.py`).
3. Continue where the work stopped. Talk in the user's language, briefly and plainly — translate any data or tool
   errors into clear everyday language without dumping raw tracebacks or internal jargon.

## Project data & rules
- **Data files (`data/`):** `people.py`, `records.json`, `volumes.json`, `transcripts.json`, `highlights.json`,
  `places.json`, `documents.json`, `memories.json`, `lines.json`, `website.json`, `research_log.md`, `STATUS.md`,
  `family_info.md`, `curiosities.md`, `story*.md`, `proof_summary.md`, `sensitive_review.md`, `offline_sources.md`,
  and optional `houses.json`, `villages/<slug>.json`, `signatures.json`, `customs.md`, `family_questions.json`,
  `slugs.json`, `variants.json`, `watched.json`.
- **Single place for offline inquiries:** keep all unsent and sent e-mail drafts strictly in `data/archive_requests.md`
  (one e-mail per institution; never scatter drafts in `work/`).
- **Network politeness:** access archive websites only through the brake `tools/polite.py` (own scripts, `curl`), also
  in helper briefs (`methodology/helper_rules.md`). Browser-only portals follow `reference/browser_archives.md`.
- **Deterministic verification:** after data edits run `python3 -I tools/check.py` (runs family, fact, text, crop, and
  evidence checks). Before deploying or after tool/web changes run `npm run test:data` in `web/` (and `npm test` after
  `npm run build` for browser UI checks). Fix errors rather than silencing warnings.
- **Lightweight post-task reflection:** after a major research round, tricky portal workaround, or bug fix, add a
  short general note (technical procedure only, never family data) to `notes_for_skill.md` so the skill improves over
  time.

# FAQ

**Do I need to speak the language of the records?** No. Claude reads Latin, German, French, Dutch, Czech and other
languages and old scripts (Kurrent, secretary hands) and gives you a translation. It can be wrong – that is why every
reading has an image and uncertain words are marked with "(?)".

**How far back can I get?** Typically to the 1700s, often the 1600s, where registers survive. Beyond that, land records,
tax lists (`tools/bernirula.py`, `tools/mnl.py`), historical maps (`tools/cuzk_maps.py`, `tools/geolab.py`), and censuses
sometimes help.

**Can I talk to Claude in my own language?** Yes. The skill and the website UI are in English, but Claude answers in the
language you write in (and your stories, captions, and titles can be in your family's language). Record transcriptions
stay in the original language.

**Does it work with MyHeritage, Ancestry, Geni, Gramps?** Yes. You can import a GEDCOM file or a MyHeritage Family Tree
Builder backup (`tools/ged_import.py`), and export your tree as a full **GEDCOM 5.5.1** archive or incremental `--diff`
merge (`tools/ged_export.py`) with automatic protection for living and recently deceased people. Other people's online
trees are treated as clues only and checked in the original records. Paid sites are not scraped.

**Does it only work in Claude Code?** It is built primarily as a Claude Code plugin (`.claude-plugin/`), and follows the
open Agent Skills layout so it also works with compatible clients such as **Google Antigravity** (point the client to
`skills/genealogy/`). `tools/net_guard.py` and the Python tools work across both environments.

**FamilySearch?** Yes, through the browser plugin (Playwright MCP or Chrome DevTools MCP); you log in yourself. Many
European registers and land records are there.

**How much does it cost?** The skill is free (MIT). You need a Claude subscription. Most archives are free; publishing
on Cloudflare Workers or Netlify is free (or you can host on your own Apache/nginx server).

**Can I edit the data myself?** Yes, it is plain text. But it is easiest to tell Claude – it keeps the formats and runs
the 56 consistency checks (`tools/check.py`).

**How do I update the skill?** See [Installation](../README.md#installation). After an update Claude offers to update
your project (`tools/new_project.py`); your data and your own changes are kept.

**Something went wrong / Claude misread a record.** Tell Claude in the chat, and if it is a skill problem,
[open an issue](https://github.com/petrnetusil/genealogy-skill/issues).

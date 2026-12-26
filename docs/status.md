# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 2. Debug tool, not started. Phases 0-1 done 2026-12-27.
- **Done:** recon recorded in `docs/re/` (disc.md, text.md, graphics.md + graphics.tsv). Readers/writers with
  byte-exact tests: BRH index and name hash, Lua 5.1, BIN tables; unpacker; glyph font reader; graphics sheets.
  `build.py` still replaces nothing.
- **Scope** (decisions.md D10): what a player of this disc reaches: limited menus, LIMITED CHALLENGE / SEPARATE, deck
  edit, battles, cards (card text is in 1234 card images), system messages. Not the main-game story.
- **Next (phase 2):**
  - Get past the title's "main game save needed" check without a save (find what LOGOLIMITED / the EBOOT tests), and
    warp to each limited scene: replacing a script entry in the BRP works (stale fourth word is fine; disc.md).
    A debug build that rewrites `LUA/CORESTART.LUA` or `LOGOLIMITED.LUA` via `tools/luac.py` is the likely warp.
  - List the reachable scripts and filelists from LOGOLIMITED (that list also fixes the extraction ranges for phase 4).
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).

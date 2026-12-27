# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 8. QA in the emulator: in progress. Phases 0-7 done 2026-12-27; `docs/polish.md` is fully ticked.
- **Done:** all text a player of this disc can reach is in English. 5166 entries were checked: 4675 have English, 4011
  different pairs, all reviewed by codex (`tools/review.py`); of the 491 without, 476 are out of scope (D10) and 15 have no
  Japanese to translate.
  All graphics text too: menus, battle banners of the 12 skins, deck editor, results, notices, XMB pictures
  (`tools/gfx.py`, `gfx/*.tsv`), 1232 cards and their climax demos (`tools/cardart.py`), the card at the end of the 15
  climax movies (`tools/pmf.py`), series logos (D17). What stays Japanese and why: `gfx/scope.tsv`, D10, D14, D17, D18.
  The review gate needs a result in `script/review/` for each of the 4675 texts and 245 pictures as they are now (pictures
  by their drawn pixels, cards with all their text); after any change run `tools/review.py run`.
  `tools/check.py` = tests, text lint, reachability gate (`tools/reach.py`), width gate, review gate, graphics gates, then
  a fresh temporary build checked by `tools/writes.py` (about 3 minutes). All 43 scenes were looked at in the English
  build, and the first turns of a battle in each of the 12 skins.
  `tools/writes.py check` holds the image to the sources: every translated slot and redrawn picture, edited files and
  archive whole, the ISO layout byte for byte, the EBOOT's disjoint writes in permitted places, and no Japanese in the
  built text or program without a reason (`tools/leftover.py`, `docs/jp_kept.tsv`). The EBOOT's length comes from
  signing the expected ELF, and a file with pictures keeps the original's length and every byte around them; the build
  refuses a redraw or movie of another length. Both phase 7 reviews' Important findings are fixed.
- **Left from the phase 7 reviews (minor, not fixed):** `bin:deckselect:300:46` "Temp: " is stored 2 px wider than its
  39 px budget (the combination fits the 159 px box); the honorific lint is not configured (D1); no test covers branches
  into the overwritten ability code (`0x1BE18`, bypassed by the new jump at `0x1BDE8`).
- **Phase 8 so far:** `tools/tour.py` plays every scene, all 1232 card windows, every climax demo and movie, every prompt,
  question and deck name, the 12 skins, whole battles and the data install screen, and logs the texts shown
  (`tools/drawlog.py`). Codex reviewed the first 195 screens: 8 real faults, all fixed (a question cut by its window, color
  names cut in the search panel, shortened series names, a logo off the screen edge, search titles on the panel's edge, ...).
- **Next (phase 8):** the steps of docs/re/scripts.md §Visual QA until the check in `docs/status.json` exits 0. The tour
  takes 1-2 hours when other projects use the emulator slots; `tour.py run` goes on where it stopped.
- **Tight boxes:** traits 88 px (five use condensed letters, as do some names: `cardlint.CONDENSED`, D15), battle key labels 80 px beside their icon, card names
  213 px in the battle side panel (D11: longer names are only cut there), deck names 159 px.
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
  - D11, D12, D17 and D18 in `docs/decisions.md` are defaults you may overrule. D17: the series logos are English now. D18:
    the Japanese writing the survey names inside three card illustrations is English;
    the art of the other cards was never searched for writing. Say if you want that search.

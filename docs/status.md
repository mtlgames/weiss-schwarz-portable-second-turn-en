# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 7. Insert, fit, check: not started. Phases 0-6 done 2026-12-27; the Critical and Important findings of both phase 6
  reviews are fixed, what is left of the Minors is in `docs/polish.md`.
- **Done:** all text a player of this disc can reach is in English. 5166 entries were checked: 4675 have English, 4011
  different pairs, all reviewed by codex (`tools/review.py`); of the 491 without, 476 are out of scope (D10) and 15 have no
  Japanese to translate.
  All graphics text too: menus, battle banners of the 12 skins, deck editor, results, notices, XMB pictures
  (`tools/gfx.py`, `gfx/*.tsv`), 1232 cards and their climax demos (`tools/cardart.py`), the card at the end of the 15
  climax movies (`tools/pmf.py`), series logos (D17). What stays Japanese and why: `gfx/scope.tsv`, D10, D14, D17, D18.
  The review gate needs a result in `script/review/` for each of the 4675 texts and 245 pictures as they are now (pictures
  by their drawn pixels, cards with all their text); after any change run `tools/review.py run`.
  `tools/check.py` = tests, text lint, reachability gate (`tools/reach.py`), width gate, review gate, graphics gates. All 43
  scenes were looked at in the English build, and the first turns of a battle in each of the 12 skins.
- **Next (phase 7):**
  1. Most of it exists: the build inserts everything and `tools/check.py` is green. Missing: a check that the build writes
     only where it means to (skill `romdiff.py`, or a file-by-file comparison of the images), `batches.py lint`, and
     every line of `docs/polish.md` (the title logo, a stricter rectangle audit, 129 width warnings).
  2. Record new proof thumbnails for the scenes from the English build when phase 8 starts (`warp.py regen --update`; the
     phase 2 check compares with a loose tolerance and still passes).
- **For phase 8 (not seen in the emulator yet):** a battle played to its end, with level-up, refresh, a climax demo and a
  climax movie; the data install screen; the deck editor's search panel with every tab. How to warp to a battle with any
  skin and rival: docs/re/scripts.md.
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

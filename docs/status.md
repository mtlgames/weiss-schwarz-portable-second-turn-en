# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 9. Release: done 2026-12-28, and with it every phase. `release/WeissSchwarzPortableSecondTurn_EN_v1.0.zip`
  (not in git) is built and verified: patch re-applied to a clean dump, no original data in it. Published on GitHub as v1.0 (D22).
- **Done:** all text a player of this disc can reach is in English. 5166 entries were checked: 4675 have English, 4011
  different pairs, all reviewed by codex (`tools/review.py`); of the 491 without, 476 are out of scope (D10) and 15 have no
  Japanese to translate.
  All graphics text too: menus, battle banners of the 12 skins, deck editor, results, notices, XMB and
  save pictures (`tools/gfx.py`, `gfx/*.tsv`), 1232 cards and their climax demos (`tools/cardart.py`), the card at the end of the 15
  climax movies (`tools/pmf.py`), series logos (D17). What stays Japanese and why: `gfx/scope.tsv`, D10, D14, D17, D18.
  The review gate needs a result in `script/review/` for each of the 4675 texts and 267 pictures as they are now (pictures
  by their drawn pixels, cards with all their text); after any change run `tools/review.py run`.
  `tools/check.py` = tests, text lint, reachability gate (`tools/reach.py`), width gate, review gate, graphics gates, then
  a fresh temporary build checked by `tools/writes.py` (about 2 minutes; building beside the tests saved 40 seconds but ran
  Windows out of memory while other projects' emulators were open). All 43 scenes were looked at in the English
  build, and the first turns of a battle in each of the 12 skins.
  `tools/writes.py check` holds the image to the sources: every translated slot and redrawn picture, edited files and
  archive whole, the ISO layout byte for byte, the EBOOT's disjoint writes in permitted places, and no Japanese in the
  built text or program without a reason (`tools/leftover.py`, `docs/jp_kept.tsv`). The EBOOT's length comes from
  signing the expected ELF, and a file with pictures keeps the original's length and every byte around them; the build
  refuses a redraw or movie of another length. Both phase 7 reviews' Important findings are fixed.
- **Left from the phase 7 reviews (minor, not fixed):** `bin:deckselect:300:46` "Temp: " is stored 2 px wider than its
  39 px budget (the combination fits the 159 px box); the honorific lint is not configured (D1); no test covers branches
  into the overwritten ability code (`0x1BE18`, bypassed by the new jump at `0x1BDE8`).
- **Phase 8, how it was proved:** `tools/tour.py` plays every scene, all 1232 card windows, every climax demo and movie, every prompt,
  question and deck name, the 12 skins, whole battles and the data install screen, and logs the texts shown
  (`tools/drawlog.py`): 4583 of 4675 were drawn, 92 are waived with a reason. All 945 sheets have a codex verdict on this
  build. Six flags were ruled the game's own behaviour, each compared zoomed with the original
  (`work/qa/verdicts/ruled_r4.tsv`). Faults found and fixed at the end: Japanese left blurred behind the English on some
  cards, the Japanese logo in the save icons, a black line beside "Hand" in 9 battle skins (now tested).
- **Phase 9:** agent playtests of all modes, every report fixed or ruled (`docs/bugs.md`); the whole tour and its visual
  review again on the released build (944 sheets, rulings in `work/qa/verdicts/ruled_r5.tsv`). Changed gzip files keep
  the original's compressed bytes (`tools/regzip.py`, D20). **The game's inflater hangs on an empty stored block**: the
  first version crashed at boot while `check.py` passed, because it boots nothing. Smoke-boot any change to the build.
- **Next:** players' bug reports, and the owner's say on the points below. The QA records are in `work/qa/` (not in
  git) and the release command needs them: clean only with the skill's `clean.py`, which keeps them. Any change to code, fonts or
  pictures makes the tour stale: `tour.py run` (25 minutes to 2 hours), then docs/re/scripts.md §Visual QA. Not tested on
  a real PSP.
- **Tight boxes:** traits 88 px (five use condensed letters, as do some names: `cardlint.CONDENSED`, D15), battle key labels 80 px beside their icon, card names
  213 px in the battle side panel (D11: longer names are only cut there), deck names 159 px.
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
  - D20 (patch size limit 48 MB) and D21 (card copyright lines stay Japanese) are defaults too.
  - D11, D12, D17 and D18 in `docs/decisions.md` are defaults you may overrule. D17: the series logos are English now. D18:
    the Japanese writing inside card illustrations is English on 25 cards; the art of all 1232 was searched for it. What
    can't be read, or is cut off by a hand, a head or the edge, stays (the list is in D18).

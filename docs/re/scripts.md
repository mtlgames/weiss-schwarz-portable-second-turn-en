# Game flow scripts and the debug tool

## Flow (verified: script listings with `tools/luac.py list`, and in PPSSPP)
- `LUA/LOGOLIMITED.LUA` (loose file): title, "main game save needed" dialog (message 1087 / 1073 when the save check
  finds none), START → system Load dialog, then the limited menu. Menu entries DOSTAGE `LIMITEDCHALLENGE` (normal
  and super), `LIMITEDSEPARATE`, `DECKEDIT`. SELECT on the menu saves.
- `LIMITEDCHALLENGE` / `LIMITEDSEPARATE` → `BATTLEEDITSTATUS` → `BATTLEFIELD` (engine native, `WSBATTLEFIELD`;
  phases in `BATTLEFIELD/BATTLEPHASE/`) → `PHASEINTRBATTLEEND` → `BATTLERESULT` (or `ONEGAIPARTNERRESULT`) → back.
- `DBRAMNAMESTAGE` flags: `BATTLERESULT` 1 win / 2 loss, `BATTLERULEMODE` 6/7 challenge/super, 8 separate,
  `CHALLENGESTEP` 0-7, `LIMITEDCHALLENGE1..8` (opponent order), `LIMITEDBATTLECHARA`.
  `DBRAMNAMEGAME` `LMITEDCHARAOPEN` (bit mask) and `LIMITEDWINCOUNT<title>` unlock the characters.
- With no deck the game makes a trial deck, so battles work with no save.
- The game's Lua has no base library: no `pairs`, `ipairs`, `type`, `string`. A script that calls one dies silently
  (black screen, empty log).

## Debug tool (`tools/debug/`)
- `warp.py` patches a copy of the build: `LOGOLIMITED.LUA` loses the save check and load, gets every unlock, and
  runs `warp.lua` first (compiled with lupa, rewritten to the game's 4-byte size_t). `warp.lua` wraps `be.com` to
  set RAM flags, redirect the next stage, or show any message id / text in the title's message box.
- `scenes.tsv` + `warp.py regen`: cold boot per scene, savestate in `work/states/`, proof = a 16x9 grey thumbnail of
  the last frame. After a change that should alter a screen, look at `work/debug/<scene>/final.png`, then `--update`.
- **Fixed draws:** the game seeds its random numbers once from the clock (0x1C514). The debug image seeds them with a
  constant (`warp.fixed_draws`), so hands and opponent order no longer follow load timing.
- `{"decks":true}` in a scene's cfg makes the menu's third item open the deck editor with eight filled decks
  (`tools/debug/decks.lua`), which a fresh save does not have.
- Battle buttons: circle = pick, square = end selection, triangle = card detail, R = switch between moving a card and
  its ability, START = pause (with Give Up).
- **QA tour** (`tools/tour.py`): plays every scene, whole battles and the viewers below, keeps each different screen and logs
  the texts on it (`tools/drawlog.py`, text.md §Text objects). The rival plays its turn without input.
- **Viewers** (`tools/debug/hooks.lua`, cfg keys `hooks` and `cards`): put in front of a script of the archive. The changed
  scripts go into the slot of `DECKEDIT.LUA` in `_FINAL.BIN` and `_FINAL.BRH` points at them; the third menu item then
  can't open the deck editor, so `hooks` and `decks` don't mix except through `cards`.
- A viewer for each kind of text no scene shows: `abilities` (given only by effects), `card_added`, `popups`, `setup_texts`,
  `dialogs`. The trigger is the call that opens the window (`ASQ SET ...`), not the one that sets its text: before that the
  window is closed. No viewer fits into `DECKEDIT.LUA`; its windows are shown in `BATTLEEDITSTATUS.LUA`, which has the same.
- **verified**: every script has its own Lua state; a wrapped `be.com` ends with its script. `LUA2 YIELD` waits a frame only
  in a script that runs as a task (a phase, CHOICESELECTPLAYER, PAUSEMENU); in HELPWINDOW.LUA it returns at once.
- **Card numbers**: halfword table at link address 0x148950 (1564 entries, card number -> record at 0x149588, 60 bytes each;
  -1 = no card). Asking for a number without a card (3, for one) crashes the original game too.
- A climax demo is one call: `LUA2 DOFILE LUA/BATTLEFIELD/COMPONENTS/DEMOCLIMAX.LUA <series> <card> PLAYER`; it plays the
  movie itself for the 15 cards that have one.
- **Battle skin** (banners, HUD, attack coins) = the player's `OPTIONSKINID` in the main game's save, not the rival's deck.
  Warp to one with cfg `{"stage":"LUA/LIMITEDCHALLENGE.LUA","game":{"OPTIONSKINID":S},"ram":{"CHALLENGESTEP":1,
  "ISSUPERCHALLENGEMODE":false,"LIMITEDCHALLENGE1":..., "LIMITEDCHALLENGE8":...}}`: S = 1 standard, 3 NA, 4 SY, 5 ID, 6 RG,
  7 AB, 8 KW, 9 IM, 10 FS, 11 MK, 12 MF, 13 BN (2 has no file and hangs on the loading screen); LIMITEDCHALLENGE2 = 1-8 the
  rival (step 0 deals new ones). Set all eight rivals: with one missing the challenge screen stays empty for ever.
- Never kill `warp.py` from outside (`timeout`): its emulators go on and lock the image.
- `tools/luacalls.py` lists every `be.com(...)` call of the scripts with its arguments: which text goes to which box.
- **Reachable battles** are `BATTLERULEMODE` 6 (challenge), 7 (super) and 8 (separate): no partner, no requests, no
  confirm screen. The prize window opens after winning step 8 of mode 6.

## Visual QA
After a build, from the repo root (skill scripts through `tools/skill.py`):
1. `tools/tour.py run --jobs 5`, `tools/tour.py jp --jobs 5`, `tools/tour.py sheets` (each different screen once -> `work/qa/tour`).
   Runs whose build, tool and steps are unchanged are skipped.
2. `qa_gate.py init work/qa/manifest.tsv work/qa/tour --glob "*.png" --build build/wsp2_en.iso` (without `--glob` only the
   files named `*sheet*` are taken), then
   `qa_gate.py todo work/qa/manifest.tsv work/qa/verdicts --out-dir work/qa/chunks`.
3. `vqa.py codex work/qa/chunks/chunk_<round>_*.txt --verdicts work/qa/verdicts --brief docs/visual-qa-brief.md --glossary
   glossary.md`: single screens go out at twice their size. With `--jp work/qa/tour_jp` a pair is not enlarged, and codex called
   98 of 171 pairs unreadable; use it only for the screens with an `issue`, to tell the original's own behaviour from a fault.
   Fix every `issue`, rebuild, start again: a screen with the same pixels keeps its verdict.
4. `tools/tour.py check` and `qa_gate.py check work/qa/manifest.tsv work/qa/verdicts` exit 0.

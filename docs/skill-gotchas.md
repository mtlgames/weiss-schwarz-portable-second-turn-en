# Skill gotchas

- pipeline.md §Release: recompressing an edited gzip file turns all its unchanged art into new bytes, so the patch carries
  the original (patchaudit fails). Keep the original deflate tokens where the data did not change (`tools/regzip.py`).
- platform-psp.md: this game's own inflater loops for ever on a stored block of length 0 (zlib's `Z_SYNC_FLUSH`): crash at
  boot, while zlib, `check.py` and the patch audit all pass. Boot every change to the packer before committing it.
- platform-psp.md: `gim.py`/`showgim.py` see only gzip-unpacked files; unpack the game's containers before `gim.py scan`.
- platform-psp.md: `showgim.py` reads only `work/gim/`, whatever `--out` `gim.py scan` was given.
- platform-psp.md: `gim.to_rgba` returns (w, h, list of RGBA row bytes), not nested pixel tuples.
- cases.md: rea has no provider for a PSP MIPS ELF on Windows; `disasm.py xref` works on the raw PT_LOAD segment.
- emulator-qa.md: `translate-retro-game:visual-qa` agents used for another image task look for `docs/visual-qa-brief.md`
  in the repo and report it missing.
- platform-psp.md: a game with Lua scripts can be warped by patching a script (lupa's `string.dump`, size_t rewritten
  8 -> 4) when PPSSPP has no hooks; this game's Lua has no base library (`pairs` kills the script, black screen).
- emulator-qa.md: `scene_states.py` has no PSP support; `tools/debug/warp.py` (debug ISO per scene, thumbnail proof)
  is one replacement. A scene ISO copy is 1.2 GB and takes seconds: delete it after the run.
- platform-psp.md: a loose file can be listed with its length in another file; a longer one hangs the loader (black
  screen, no log) until the listing is updated.
- platform-psp.md: in the EBOOT relocation table, HI16 entries stand right before their LO16. Pairing by "nearest lui
  above" picks the wrong one when a lui sits in a branch delay slot. Never patch a word with a relocation (a `jal`).
- platform-psp.md: text that works in Japanese can overrun a fixed join buffer in English. The game then freezes with
  all threads waiting and an empty log. Bisect with longer texts on part of the entries, then look for the writer.
- platform-psp.md: the game's line breaker may only keep digits together: widen that rule instead of writing a wrapper.
- emulator-qa.md: `emu.py` exits 0 while the game is stuck: a proof shot must show the expected screen.
- emulator-qa.md: `emu.py` on PPSSPP: "Memory init failed", "debugger port never opened" or a missed key press under
  load means too many emulators at once, not a bad build. Three at a time work in 16 GB.
- emulator-qa.md: an outer `timeout` around a script that starts emulators leaves them running, and they lock the ISO.
- emulator-qa.md: many memory read breakpoints crash PPSSPPHeadless qa-4.
- platform-psp.md: a picture's palette may be shared: this game draws all text with the palette of its button icon sheet
  (entries the icons do not use). Redrawing the icons with "free" entries turned every text box into a lavender block, and
  `emu.py --smoke` still passed. Look at real screens after a redraw.
- graphics.md §Survey: rule a survey row out of scope only after checking where its identical copies stand: the deck
  editor's whole search panel was filed under an unreachable menu that holds the same picture.
- graphics.md §Edit: encode an image once and splice the bytes into its copies (the same GIM stands in up to 18 files).
- graphics.md §Edit: sprites cut a picture where the models say (GMO texture coordinates): lettering across a cut breaks.
- SKILL.md: Edit drops a tab at the end of a replaced TSV line; a table with an empty last column loses it.
- platform-psp.md: PMF movies can be edited in place: encode only the changed GOPs (x264, Main@2.1, no B frames, AUD, HRD),
  refill the same packs, rewrite the 0xBF index packet (`tools/pmf.py`; first written for seitokai-no-ichizon-lv-2).
- emulator-qa.md: two warp runs at once need their own `--work` folder.
- graphics.md §Edit: a GMO may name a texture whose picture stands in another model of the file or loose behind it, and the
  text meshes may hang on a second copy: collect the cuts by texture name (`tools/gmo.py`), or per-character banners tear.
- graphics.md §Checks: a before/after sheet can't show torn banners; see each skin's banners move in the emulator once.
- pipeline.md §Extract: a hand-made "never shown" list needs a proof (`tools/reach.py` walks the scripts' branches with the
  reachable modes); one of 130 entries was wrong and only a faded frame showed it.
- graphics.md §Edit: a sprite's box hides slanted and stepped edges: rasterise the model's triangles before widening a label
  ("Hand" lost its d in most skins and left a stray letter in the neighbouring mesh).
- pipeline.md §Checks: a harness may start the check with an invalid stdin handle: on Windows `subprocess.run` with captured
  output then dies with WinError 6. Pass `stdin=subprocess.DEVNULL` in every captured call of a gate script.
- SKILL.md §Review: key a picture's review on its drawn pixels, not on its table row: a change in the drawing code altered
  reviewed pictures and the gate stayed green.
- graphics.md §Edit: English on a coin or badge should be as tall as the kanji it replaces (big size, small width factor):
  it hides the guessed art; half-height letters left smears on 11 skins.
- graphics.md §Survey: read the survey's notes before ruling a finding out; "lettering in art" was already listed there.
- SKILL.md §Review: a cache in front of a review hash must be keyed on everything the picture shows (the whole card with its
  text, font contents), or a stale hash passes. Test it: change an input in memory, compare with a drawing from scratch.
- graphics.md §Survey: a broad scope rule ("this folder is drawn by tool X") hides what the survey notes beside the text
  (signs in the art). Let the gate fail on such a note until the row has a ruling of its own.
- graphics.md §Edit: show the reviewer the whole original sign: a hand-lettered small line (すずか書) was wiped with the
  large one and nobody missed it until codex saw the enlarged demo texture.
- platform-psp.md §QA: PPSSPP can log drawn text for `textcover.py`: subclass `psp.Run`, set `cpu.breakpoint.add` on the
  function that converts or draws a string, and in `wait_stop` read its register and string (`tools/drawlog.py`). About 1 ms a
  hit, no change to the image. Find the function with a `memory.breakpoint.add` (write) on a text found in RAM.
- emulator-qa.md §Text coverage: don't scan RAM for drawn texts at each shot: freed text objects are overwritten within a few
  frames, so short labels in plain view looked unshown (12 of 29 prompts found).
- emulator-qa.md §Debug tool: "ran without error" is no proof for a tour: 12 skin tours passed on one empty screen. Demand a
  text or state that only the wanted scene has.
- platform-psp.md §QA: `psp.Run` gives up after 30 s without an answer; emulators run at idle priority, so on a full machine
  16 of 85 runs failed that way. `run.ws.s.settimeout(300)` after the start.
- emulator-qa.md §Debug tool: a Lua game may give every script its own state; put a viewer into the script that waits, not into
  a helper that returns within its frame.
- platform-psp.md §Font: a letter the font lacks is drawn as a wide placeholder; a name full of them overran the picture it is
  drawn into and crashed the game at one of 16 opponents. The gate must ask every font a box can use, not the first one.
- emulator-qa.md §Debug tool: a crashed PPSSPP never answers and fills the disk with its log (a tour hung for hours). Watch the
  log for SIGSEGV and end the process (`drawlog.Run.watch`). Tour every opponent, not only every scene.
- emulator-qa.md §Visual QA: `qa_gate.py init` takes only `*sheet*` files; single screens need `--glob "*.png"`. About 1000
  screens were left out without a word.
- graphics.md §Survey: art of cards needs a look at every picture for writing: a survey of the demos found 3 signs, the look at
  1232 cards nine more. A logo "always at the same place" stood elsewhere on 3 of 60 cards; search for it (template match).
- platform-psp.md §Fonts: a word moved to the next line is first drawn, then wiped; the wipe can be a column off, which shows
  only with letters that have ink in their last column (specks at the right end of lines). Compare the bearings of the new font
  with the original's, and measure a suspected cause (did the speck move with the text?) before building on it.
- emulator-qa.md §Visual QA: `vqa.py --jp` sends 480 px pairs unenlarged (966 px is over its 900 px limit): the reviewer calls
  them unreadable. Review single screens first (enlarged), pairs only for the screens with an issue.
- graphics.md §Survey: writing inside illustrations (cards, event pictures) escapes sheets of whole screens. Six pictures to a
  sheet at three times their size, read twice by the review agent with a brief of its own, found twelve more signs and 25 cards
  with crumbs of the erased Japanese line beside the English one (`tools/artsheets.py`, `docs/art-qa-brief.md`). Check that the sheet shows the whole picture (a crop hid half of every climax), and search the sharpest copy.
- graphics.md §Survey: a scan for the platform's texture format misses ordinary PNGs. A search of the whole image for the PNG
  signature found 33 save icons and backgrounds in three containers; the save window showed eleven of them, with a Japanese logo.
- graphics.md §Edit: `cv2.inpaint` with a mask that covers the whole rectangle returns the picture as it was: the "erased"
  Japanese came back, blurred, behind the English of three cards. Check for `mask.all()`; test on the real picture, a synthetic
  one did not show it (take the fix out in memory and see the test fail).
- graphics.md §Edit: keep ink one column away from where a model cuts a texture: the screen blends in the next column, and the
  outline of one label showed as a black line beside another (9 of 12 skins; the reviewer saw it on one).
- emulator-qa.md §Visual QA: before ruling a finding out, crop it at 4x beside the original at the same frame. At normal size a
  real line beside a label looked like part of the field.
- emulator-qa.md §Visual QA: `vqa.py codex` can hang for good after every answer is written (Windows): `review_agent.py` has no
  timeout, and something codex left behind (probably a plugin's hook) seems to keep its output pipe open. The answers are in
  `work/qa/vqa_raw/`; stop the run by PID and parse those files with `vqa.parse`. A timeout and a `--resume` would fix it.

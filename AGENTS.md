# Weiss Schwarz Portable: Second Turn (PSP, ULJS00427) English translation

Skill: translate-retro-game; `python tools/skill.py` prints its folder, `python -X utf8 tools/skill.py <script.py> ...` runs one of its scripts. Read its SKILL.md and `references/platform-psp.md` before ROM, text or QA work. Never paste a `plugins/cache/<hash>` path.

## Commands (run from repo root)
- Hooks:    `git config core.hooksPath tools/hooks` (once per clone; pre-commit runs the check)
- Build:    `python -X utf8 build.py` -> build/wsp2_en.iso (checks the dump against `rom.sha1` first)
- Marker:   `python -X utf8 build.py --marker` -> build/wsp2_marker.iso, every string shows its tag (`work/marker.tsv`)
- Width:    `python -X utf8 tools/textboxes.py check` (box and pixel gate; `list` = every box with its size; docs/re/text.md §Boxes)
- Check:    `python -X utf8 tools/check.py` (tests + lint + a fresh temporary build and its image check, ~2 min; the pre-commit hook runs this)
- Writes:   `python -X utf8 tools/writes.py check` (every translation and picture is in the image, nothing else differs, leftover Japanese has a reason: `docs/jp_kept.tsv`)
- Smoke:    `python -X utf8 tools/skill.py emu.py build/wsp2_en.iso --out work/qa/smoke --route tools/routes/boot.txt --smoke`
- Warp:     `python -X utf8 tools/debug/warp.py regen --jobs 4` (all scenes, `tools/debug/scenes.tsv`), `run SCENE`, `view ID|"text"`; needs `pip install lupa`; never ask the user to play to a scene (docs/re/scripts.md)
- Tour:     `python -X utf8 tools/tour.py run --jobs 5` (every scene, battle and text viewer, ~20 min; `jp` = the original at the same frames), `sheets`, `check` (runs are current, questions centred, every text shown); then `qa_gate.py init|todo|check` + `vqa.py codex` with `docs/visual-qa-brief.md` (docs/re/scripts.md §Visual QA)
- Extract:  `python -X utf8 tools/extract.py` -> `script/*.json` (keeps English; ids and `dup` in its docstring, docs/re/text.md)
- Reach:    `python -X utf8 tools/reach.py check` (every message the limited modes can show has English; `list`)
- Review:   `python -X utf8 tools/review.py run` (codex reads every text and picture without a current review; `list`, `rule ID "why"`, `check`; results in `script/review/`), `tools/samewords.py` (same rule, different words)
- Graphics: `python -X utf8 tools/gfx.py view|draw|check` (`gfx/*.tsv`), `tools/cardart.py sheet OUT.png CARD...` (cards), `tools/artsheets.py` (search all card art for Japanese), `tools/rects.py` (strict look at the rects), `tools/pmf.py sheet OUT.png` (climax movies); docs/re/graphics.md
- Release:  `python -X utf8 tools/release.py --version X.Y [--force]` -> release/*.zip (all gates, patch, audit; never publish without the user)
- Archives: `python -X utf8 tools/brp.py x work/iso/PSP_GAME/USRDIR/FILES work/final` (after `tools/skill.py iso9660.py x rom/wsp2.iso work/iso`)
- Formats:  `tools/unpack.py` (-> `work/unpacked/`), `luac.py`, `bintbl.py`, `bfont.py`, `gfxsheet.py`
- Clean:    `python -X utf8 "$(python tools/skill.py)/scripts/clean.py"` (lists rebuildable/downloadable files; `--yes` deletes)

## Paths
- Original ISO: `rom/wsp2.iso` (renamed from `Weiss Schwarz Portable - Second Turn.iso`; gitignored; SHA-1 in `rom.sha1`, checked by `tools/check_rom.py`). Emulator: PPSSPPHeadless QA fork qa-4, one install per machine in `%LOCALAPPDATA%\translate-retro-game\ppsspp-headless\` (`fetch_emu.py ppsspp-headless`). Savestates: `work/states/`. Proof shots: `work/qa/shots/`; `docs/screenshots/` holds only the 4 project-page images.
- Text: `script/`. Tables: `tbl/`. Glossary: `glossary.md`. RE notes index: `docs/re/README.md`. Fonts and their licences: `docs/fonts.md`.

## Rulings
- Edit source files (.py .lua .asm .tbl .json) only with the file-edit tool; scripts here read and analyse, never `.replace()` and write back.
- Subagents: dispatch the plugin's agent types (`translate-retro-game:<type>`; `.codex/agents/`, `.opencode/agents/` elsewhere), never general-purpose. Independent reviews: codex through `review_agent.py`.
- The user's decisions, with the options and reasons: `docs/decisions.md`. Read it before asking the user anything; add each new ruling there the same session.
- Player bug reports: GitHub issues (`gh issue list --label bug`). Copy the attached save into `work/states/`, reproduce in the emulator, fix, commit with `Fixes #N`, and update `docs/status.md`.
- Never ship the decrypted EBOOT: re-sign it. Confirm button on the title is start/circle; the system dialogs in PPSSPP use cross for Back.

## Status
`docs/status.md`: done, next, open bugs. `docs/status.json`: each phase's check and whether it passed (rules inside); flip `passes` only after its check exits 0. Update both at the end of every session.

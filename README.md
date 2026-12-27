# Weiss Schwarz Portable: Second Turn English translation

Unofficial English fan translation of **Weiss Schwarz Portable: Second Turn** (PSP, Bandai Namco Games, 2011;
ULJS00427, the limited edition disc): the source text and tools that build the patch.

**Just want to play?** Download the patch from [Releases](../../releases) and follow its README. This repository holds
no game data you can play; you need your own dump of the Japanese game.

**Found a bug?** [Report it](../../issues/new/choose): untranslated text, typos, overflow, crashes. Attaching a savestate
helps most.

## Translation status

| Part | Status |
|---|---|
| Menus, messages, help, the characters' lines in the limited modes | Translated |
| Card names, traits and abilities (1232 cards) | Translated |
| Text drawn as pictures: buttons, banners, cards, series logos, save icons, the end cards of the climax movies | Translated |
| Voices and songs | Japanese (no subtitles) |
| The first game's story mode (on the disc, but this edition never starts it) | Japanese |

The limited edition needs the main game's save data (a `ULJS00420SAVEDATA...` folder) on the memory stick, as it does in
Japanese.
Tested in PPSSPP; not tested on a real PSP.

Known issues: the battle side panel cuts long card names at the right (the original does too); see
[Issues](../../issues) for the rest.

## What's here

| Path | What it is |
|---|---|
| `script/` | Every text block: original Japanese and English. Translation fixes go here. |
| `glossary.md` | Binding names, terms and style rules. |
| `tools/` | Python build chain: extract, insert, lint, release. |
| `tests/` | pytest suite (ROM-dependent tests skip when the ROM is absent). |
| `docs/re/` | Reverse-engineering notes. |
| `docs/decisions.md`, `docs/status.md`, `docs/status.json` | Rulings with their reasons; current progress and open bugs; each phase's check and whether it passed. |
| `docs/fonts.md` | Fonts used and their licences. |
| `AGENTS.md` | Instructions for coding agents (`CLAUDE.md` points to it). |
| `.codex/agents/`, `.opencode/agents/` | Subagent types (translator, reviewer, visual QA, playtester, graphics) for Codex and opencode; Claude Code gets them from the plugin. |

## Build your own patched ROM

Needs Python 3.12+ and your own dump of the Japanese game.

```sh
git clone https://github.com/mtlgames/weiss-schwarz-portable-second-turn-en
cd weiss-schwarz-portable-second-turn-en
# copy your dump to: rom/wsp2.iso
#   (1246396416 bytes, SHA-1 36fab0a9ddf077e46fc9a79a7b8f61baf3ba6625; the build refuses any other dump, see rom.sha1)
python -X utf8 build.py                                # -> build/wsp2_en.iso
python -X utf8 tools/check.py                          # tests + lint + the checks of a freshly built image
```

## Support

If you enjoy this translation, you can support my work on Ko-fi:

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/minhnhattonthat)

## Licence

Tools and English translation: MIT. The original Japanese text in `script/` is Bandai Namco Games' and is included only so
the translation can be checked against it. Weiss Schwarz Portable: Second Turn is (c) 2011 NBGI; this project is not affiliated with them.
Do not share patched ROMs.

The translation was made with extensive AI assistance (Claude by Anthropic). Corrections are very welcome.

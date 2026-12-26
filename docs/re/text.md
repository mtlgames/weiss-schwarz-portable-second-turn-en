# Text

All game text is Shift-JIS (cp932). No pointer tables to patch in data files: both formats refer to strings by index.

## Lua scripts (`tools/luac.py`)
- **verified** (`tests/test_luac.py`: all 2040 archive scripts and the 3 loose ones rebuild byte for byte): compiled
  Lua 5.1, little-endian, int/size_t/instruction 4 bytes, lua_Number 8-byte double. Text sits in string constants
  (u32 length with NUL, bytes, NUL); a constant can change length freely.
- Speaker names are their own constants; `<主人公苗字>`-style tags and `<name>` markers appear in story lines; line
  breaks are `\n`.
- Volume: 1411 scripts hold Japanese, 732k characters, of which story (unnamed, unreachable) 718k. In named scripts:
  STAFFROLL 10.8k, card effect captions 2.2k, tutorial 0.3k, DECKEDIT / CARDCOLLECTION / NETWORKTRADE ~270 each.

## BIN tables (`tools/bintbl.py`)
- **verified** (all 6273 tables in the disc rebuild byte for byte): `BIN\0`, u32 n, n pairs of u32 (string pool,
  record block). Pool = u32 count, u32 offsets[count] from the pool start, NUL strings, padded to 4. Records hold
  string indices, so strings can grow; `bintbl.dump` rewrites the offsets.
- Japanese by folder (characters): TUTORIAL 18.9k, DATABASE 18.7k, MENU 15.3k, STORY 7.2k, BATTLEFIELD 3.2k, loose
  disc files 1.0k, SYSTEM 0.8k (includes strings that are asset names, not shown text: filter at extraction).

## EBOOT
- **verified**: `pyeboot.decrypt` gives the plain ELF (1923329 bytes), same size as BOOT.BIN.
- ~3400 NUL-terminated Shift-JIS strings with kana, ~85k characters (install/system messages, tutorial-goal
  conditions, battle card captions with speaker lines). No UTF-8 Japanese. Which are drawn, and their box, is for
  phase 4/5. Some are probably developer strings.

## Fonts (`tools/bfont.py`)
- **verified** (rendered "Hello, World!" from the files): `FONT/*.PGF` and `SYSTEM/FONTDEFAULT` are not Sony PGF:
  u16 0x1001, u16 0, u16 height 16, u16 glyph count, 8 bytes, 16-byte entries (u16 UTF-16 code, u16 width,
  u32 width*height, u32 first pixel, 0), then 8-bit pixels (values 0..15). Width is per glyph, all 94 ASCII present
  (i 5-8, a 9-11, W 14, space 6).
- Five fonts: FONTDEFAULT and STORY1 (2626 glyphs), STORY2 and BATTLE2 (4496), BATTLE1 (1293); FONTNUMBER is a GIM.
- **guess**: the game advances by the entry's width (proportional); confirm with a marker build. ASCII is wide for
  English, so phase 5 should regenerate the Latin glyphs narrower.
- Card rules text and names are not strings anywhere found: they are part of the card images (graphics.md).

# Graphics text

Images are GIM (`MIG.00.1PSP`), found anywhere inside unpacked files (FRP containers, GMO models). Regenerate:

    python -X utf8 tools/unpack.py
    python -X utf8 tools/skill.py gim.py scan <every folder of work/unpacked but CARD> --out work/gim
    python -X utf8 tools/gfxsheet.py work/gim work/sheets        # 1915 unique images, 178 sheets

## Survey (static sweep of every unique GIM, 2026-12-27; not yet checked against a tour)
`graphics.tsv`: source file, GIM offset, number of copies, size, kind, Japanese text, note. ~720 rows: menu labels 164,
card-like 164 (climax demos), banners 85, tutorial pages 47, titles 34, effects 32, name plates 12, help 6, and 174
"other" (mostly kana font atlases, to be judged when redrawn). The list was read by image reviewers: treat the
transcriptions as hints, rows noted `unclear` or `key-matched` need a zoom, and many textures are stored rotated.

## Card images (not in graphics.tsv; all carry Japanese)
- 1234 cards, `CARD/<series>/<id>_L/` (131200-byte GIM) and `_M` (17104), each with name, rules text, traits, flavour
  line. `CARD/SSIZE` holds the thumbnails (text not legible). `_disc/LIMITEDCHARA` 16 pictures.
- Series: IM 148, SY 144, NA 115, MF 114, FS 111, MK 109, NS 108, RG 64, AB 63, KW 60, ID 57, BN 55, FH 54, N1 30, SI 2.
- Official English printings exist for several series (D2). This is the largest job: transcribe each L image, translate,
  typeset the same text boxes onto L and M.

## Other
- `ICON0.PNG`, `PIC0.PNG`, `PIC1.PNG`: the logo with 2ターン目. PARAM.SFO TITLE is Japanese.
- 15 PMF movies (VOICE archive): climax clips that end on a card picture; one has burned-in song lyrics in the anime
  footage (keep). The card end frames carry card text.
- Climax card demos (`CLIMAX/*/DEMOCLIMAX.GMO`) embed card art as GIMs (the "card" rows).
- Official logo (`Weiß Schwarz`) is already Latin; keep it, redraw 2ターン目.

## How the English gets in (phase 6)
- **Menu and battle pictures:** `gfx/<group>.tsv`, drawn by `tools/gfx.py` at build time (columns in its docstring; `view` shows
  an image with a ruler and its sprite cuts, `draw GROUP` a before/after sheet). `gfx/copies.tsv` names the identical copies,
  `gfx/scope.tsv` rules rows out; `gfx.py check` fails on a row that is neither drawn nor ruled out, and on a "main game" row
  with a copy in a file the limited modes load.
- **verified** (all text turned into lavender blocks when it changed): `SYSTEM/FONTDATA/FONTPICT.GIM` holds the icons inside
  text, and its palette entries 0-127 are the text colours (8 ramps of 16). The build never changes that palette.
- **Cards:** `tools/cardart.py` typesets name, traits, flavour and rules on the L and M picture of every card and on the
  pictures of the climax demos, from `script/eboot_*.json`. `CARD/SSIZE` thumbnails (not legible) and `_disc/LIMITEDCHARA`
  (characters, no text) stay.
- **XMB pictures:** `PIC0`, `PIC1`, `ICON0` are drawn from the redrawn menu logo (`gfx.pngs`).
- **Movies:** `tools/pmf.py`. The card stands at (64, 9), 1.376 times its L picture; the English fades in with the original.
  Only the GOPs of the last two seconds are encoded again, in the original's packs; `build.py` writes them in place.

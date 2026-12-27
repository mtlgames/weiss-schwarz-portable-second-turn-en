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
- **Series logos** (D17): `gfx/logos.tsv` holds the English designs. `tools/cardlogo.py` puts them on the cards, the climax
  demos and the movies; `gfx/series.tsv` on mats, sleeves and deck boxes.
- **Card pictures without a card:** the disc has 1234, the card database 1232. `N1_WE06_12` (the same picture as
  `N1_WE06_12V1`) and `SY_W08_071` are named only by the file list of their own folder, so nothing can show them (D10).
  `cardart.py check` tries every card number and fails on any other picture without a card.
- **Rects:** `gfx.py check` also fails when a redraw changes art outside its rects or leaves a crumb of the Japanese at the
  edge of a cleared one.
- **Exact rects** (`tools/rects.py`, looked at 2026-12-27; a review aid, not a gate). The accepted exceptions:
  - Changes outside the exact rects (26 places) are the English's own outline or smoothing 1-2 px past its box: attack
    labels and "Hand/Stock/Deck" of the battle skins, the "nd" of banners, `LOGO/LOGO.GMO`, the series name on
    `SHEET/SHEETNA2PLAYER` 5758. The boxes stay: a wider box would set the text larger.
  - Strokes past a clear rect (26 places) are the outline of the Japanese, which the English or another rect paints over,
    or art that touches the lettering (button shading on the result screen, the banner bar behind "View Deck" and
    "Frontal Attack", the orange square behind 戦). No Japanese is left in any of them.
- **Review:** `tools/review.py` shows codex every redrawn picture beside its original (docs/graphics-reviewer-brief.md) and
  keeps the result per picture in `script/review/`. The hash is of the drawn pixels, so a change in a table, a font or the
  drawing code makes a picture due again (another OpenCV or Pillow version may too).
- **Signs in the art of cards** (D18): `cardart.SIGNS`, on the card picture, its climax demo and its movie. A survey row whose
  note says "in art" needs a row of its own in `gfx/scope.tsv`: `gfx.py check` fails when only the general one covers it.
- **XMB pictures:** `PIC0`, `PIC1`, `ICON0` are drawn from the redrawn menu logo (`gfx.pngs`).
- **Save pictures:** `SYSTEM/UTILITYL/INTEGRATE.FRP` (a loose file) holds ten icons and a background as PNGs, all with the
  logo; the same code redraws them, each inside its fixed place. The GIM scan of the survey does not see PNGs: a search of the
  image for their signature finds these and two more sets (`SYSTEM/UTILITY*`, archive entries 149C89EB and 9D22277C), which
  show the logos of the main game's two versions and belong to its saves (D10).
- **Movies:** `tools/pmf.py`. The card stands at (64, 9), 1.376 times its L picture; the English fades in with the original.
  Only the GOPs of the last two seconds are encoded again, in the original's packs; `build.py` writes them in place.

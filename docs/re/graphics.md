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

# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| fonts/MPLUS1p-Medium.ttf | github.com/google/fonts, commit d50d12f162ef, `ofl/mplus1p` | OFL 1.1 (fonts/MPLUS1p-OFL.txt) | yes, as rendered glyphs | ASCII of FONTDEFAULT (14 px, `tools/bfont.py`); signs Roboto lacks on card pictures | - |
| fonts/RobotoCondensed-wght.ttf | github.com/google/fonts, commit d50d12f162ef, `ofl/robotocondensed` | OFL 1.1 (fonts/RobotoCondensed-OFL.txt) | yes, as rendered glyphs | ASCII of FONTSTORY2 (15 px, weight 430); card pictures; menu pictures | - |
| fonts/ArchivoBlack.ttf | github.com/google/fonts, main on 2026-12-27, `ofl/archivoblack` | OFL 1.1 (fonts/ArchivoBlack-OFL.txt) | yes, as rendered pictures | battle banners, notice (`gfx/*.tsv`) | - |
| fonts/Baloo2-wght.ttf | same, `ofl/baloo2` | OFL 1.1 (fonts/Baloo2-OFL.txt) | yes, as rendered pictures | menu buttons | - |
| fonts/BerkshireSwash.ttf | same, `ofl/berkshireswash` | OFL 1.1 (fonts/BerkshireSwash-OFL.txt) | yes, as rendered pictures | "Second Turn" of the logo, Milky Holmes banners | - |
| fonts/Cinzel-wght.ttf | same, `ofl/cinzel` | OFL 1.1 (fonts/Cinzel-OFL.txt) | yes, as rendered pictures | screen titles, battle banners | - |
| fonts/Exo2-wght.ttf, fonts/Exo2-Italic-wght.ttf | same, `ofl/exo2` | OFL 1.1 (fonts/Exo2-OFL.txt) | yes, as rendered pictures | battle screen, deck editor, series titles | - |
| fonts/Fredoka-wght.ttf | same, `ofl/fredoka` | OFL 1.1 (fonts/Fredoka-OFL.txt) | yes, as rendered pictures | install screen, play mat, two battle skins | - |
| fonts/PlayfairDisplay-Italic-wght.ttf | same, `ofl/playfairdisplay` | OFL 1.1 (fonts/PlayfairDisplay-OFL.txt) | yes, as rendered pictures | Railgun battle banners | - |

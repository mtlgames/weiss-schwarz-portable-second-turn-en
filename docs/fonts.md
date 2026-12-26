# Fonts

Every font or glyph sheet the build reads ends up inside the released patch, so its licence must allow that. One row
per file; a font with no known licence doesn't go into a release.

| File | Source (URL, version) | Licence | Redistributable in a patch | Used for | Changes made |
|---|---|---|---|---|---|
| fonts/MPLUS1p-Medium.ttf | github.com/google/fonts, commit d50d12f162ef, `ofl/mplus1p` | OFL 1.1 (fonts/MPLUS1p-OFL.txt) | yes, as rendered glyphs | ASCII of FONTDEFAULT (14 px, `tools/bfont.py`) | - |
| fonts/RobotoCondensed-wght.ttf | github.com/google/fonts, commit d50d12f162ef, `ofl/robotocondensed` | OFL 1.1 (fonts/RobotoCondensed-OFL.txt) | yes, as rendered glyphs | ASCII of FONTSTORY2 (15 px, weight 430) | - |

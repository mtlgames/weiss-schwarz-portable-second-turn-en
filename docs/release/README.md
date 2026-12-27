# Weiss Schwarz Portable: Second Turn - English translation v{VERSION}

Unofficial English fan translation of **Weiss Schwarz Portable: Second Turn** (PSP, Bandai Namco Games, 2011;
ULJS00427, limited edition disc).

## What you need

- Your own dump of the Japanese UMD as an ISO. The patch holds no game data, and no patched ISO is distributed.
  Base ISO: {BASE}
- The **main game's save data** on the memory stick (a `ULJS00420SAVEDATA...` folder, titled "Weiss Schwarz Portable").
  This limited edition asks for it at the title screen, in Japanese too; without it the game goes no further. The patch
  doesn't change this.

## Patching

Apply `WeissSchwarzPortableSecondTurn_EN_v{VERSION}.xdelta` to the ISO with an xdelta3 patcher (Delta Patcher on
Windows, MultiPatch on macOS), or:

```
xdelta3 -d -B 1246396416 -s "original.iso" WeissSchwarzPortableSecondTurn_EN_v{VERSION}.xdelta "wsp2_en.iso"
```

The result should be: {PATCHED}

Boot it from the title screen. A PPSSPP savestate made in the Japanese game keeps the old text in memory, so load your
in-game save instead. Tested in PPSSPP; not tested on a real PSP.

## What is translated

| Part | Status |
|---|---|
| Menus, messages, help, rivals' and your partner's lines in the limited modes | English |
| Card names, traits and abilities (1232 cards) | English |
| Text drawn as pictures: buttons, banners, cards, climax movies' end cards, series logos, save icons | English |
| Voices and songs | Japanese (no subtitles) |
| The first game's story mode, which is on the disc but which this edition never starts | Japanese |

## Known issues

- Long card names are cut at the right in the battle side panel; the original cuts long names there too. The card
  detail window shows them whole.
- The keyboard for naming a deck box opens in hiragana (it is the PSP's own): press L for Latin letters.
- The copyright and illustrator line at the foot of a card stays as printed.
- Song lyrics and one banner inside the anime footage of the climax movies stay Japanese, as does writing in card art
  that can't be read.

## Credits

Translation and tools: minhnhattonthat, made with extensive AI assistance (Claude by Anthropic, reviewed with OpenAI
Codex). Weiss Schwarz Portable: Second Turn is (c) 2011 NBGI; this project is not affiliated with them. Do not share
patched ISOs.

Corrections and bug reports: https://github.com/mtlgames/weiss-schwarz-portable-second-turn-en/issues

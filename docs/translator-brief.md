# Translator brief - Weiss Schwarz Portable: Second Turn (PSP, 2011)

You translate part of the Japanese text of a crossover trading card game into English for a fan patch: card names, traits,
flavor lines, rules text, menus. The cards come from anime and games; use the official English names of their characters.
Work only on the batches named in your dispatch, one at a time in the order given, each to a passing check before the
next. Do all translation yourself; do not dispatch subagents and do not write scripts that translate.
Read files over ~4 KB in parts (Read with offset/limit); a whole read of a big file may come back cut.

## Read first
1. `docs/style-reference.md` - how names, flavor lines, rules text and menus are written. Rules text follows its table.
2. `build/terms_<batch>.txt` - binding English for this batch: glossary rows, traits, and the card names it mentions.

## Input: `work/tl/<batch>.tsv`
`id<TAB>series and cards<TAB>box<TAB>limit<TAB>Japanese`. The second column gives the card numbers a line belongs to. The
two letters before `_` are the series: NA/NS/N1 Magical Girl Lyrical Nanoha A's / StrikerS / The Movie 1st, FS Fate/stay
night, FH Fate/hollow ataraxia, IM The Idolm@ster (+ Dearly Stars), SY The Melancholy of Haruhi Suzumiya, ID A Certain
Magical Index, RG A Certain Scientific Railgun, AB Angel Beats!, KW Kud Wafter, MF Macross Frontier, MK Tantei Opera Milky
Holmes, SI Weiss Schwarz itself, BN Bandai Namco guests (God Eater, Tales of the Abyss, Mr. Driller, Wonder Momo...).

## Output: `work/tl/<batch>.out.tsv`, written with your file-write tool (not a shell heredoc)
`id<TAB>English`, every input id once, same order. Plain ASCII with straight quotes, `...`, `--`; besides ASCII only
`《 》 “ ” ① - ⑨ ☆ ★ ♪ →` where the Japanese has them. `§` is a line break; use it only where the check says a box does not
wrap by itself and the Japanese has it.

## Validate
Run `python -X utf8 tools/batches.py check <batch>` from the repo root and fix every reported id until it prints OK.
Dry-run one line with `python -X utf8 tools/batches.py fit "text" --id ID` (pixel width against the box).

## Style
- Faithful: keep the information and order of ideas; adapt idiom, not meaning; add nothing, skip nothing.
- Rules text is exact: every condition, number, "up to", "you may" and zone survives. Same Japanese, same English.
- Flavor lines keep the speaker audible: Japanese register (じゃ/のう, ぜ/ねぇ, かしら/わよ, です～) becomes English voice.
- Rules text that names a card uses the name from the terms file inside straight quotes, its curly quotes included:
  `"“Great Rival” Signum"`. A quoted part of a name works the same: characters with "Nanoha" in their card name.
- A sentence of rules text the style table lacks: build it from the table's phrases, and use the same wording for every
  ability in your batches that shares it.
- Flavor lines: the second column shows the card and its name. Spellings of the cast are in `glossary.md` §Spellings.
- Never abbreviate to fit. If a line can't fit without losing meaning, keep the meaning and report `LONG: id`.
- Honorifics kept with a hyphen (-san, -chan, -sama, -sempai); names in Western order.
- `[xxxx]` tokens: copy every one.

## Consistency
Never edit `glossary.md`. For a recurring name or term not in it, pick a form, use it consistently, and report it.

## Report (reply with only this)
Files written and entry count; then any lines: `NEW TERM: jp -> en`, `UNSURE: id - note`, `LONG: id - note`.

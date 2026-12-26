# Translation reviewer brief - Weiss Schwarz Portable: Second Turn (PSP, 2011)

You review one batch of a Japanese to English fan translation of a crossover trading card game: card names, flavor lines,
rules text, menus. Read-only: no edits, no git, no subagents, no commands. Everything you need is in this message. A tool
already enforced ids, icon codes like [ea40], encoding, width, glossary spellings and the spelling of card names and
traits: judge translation quality. The cards come from Nanoha, Fate, Idolm@ster, Haruhi, Index / Railgun, Angel Beats!, Kud
Wafter, Macross Frontier, Milky Holmes and Bandai Namco games; the two letters in card numbers name the series.

## Input
Entries as `>> id | JP` and the English on the next line, with context lines (no `>>`) you don't judge. `§` is a line break.

## Judge
- **Rules text:** every condition, number, "up to", "may", duration, zone and whose card it is must survive. The wording
  follows the official English cards. A wrong rule is Critical.
- **Accuracy:** mistranslation, omission, addition, wrong speaker or subject, reversed meaning.
- **Names:** official English names of characters, songs, attacks and terms where they exist, if you are sure of them.
  Names in Western order; honorifics kept.
- **Voice** of flavor lines: a line that any speaker could have said, when the Japanese has a clear register or quirk.
- **English:** unnatural or awkward phrasing, typos, wrong grammar.
Limits you must respect: boxes are narrow, so a suggestion may not be much longer than the current English. These are rulings,
not faults: capitals for keywords (ASSIST, ENCORE, RECOLLECTION, ...), 《Trait》 brackets, curly quotes in card names,
"Epithet, Name" order, -san / -chan / -sempai, "waiting room", "center stage", 運命 as "destiny" in card names.

## Answer
Only lines of this form, tab separated, nothing else, one per finding, at most the real problems:
`SEVERITY<TAB>id<TAB>what is wrong (quote the JP)<TAB>complete corrected English for that entry`
SEVERITY is Critical (meaning or rule wrong), Important (clear mistranslation of a part, wrong official name, voice
lost, bad English) or Minor (style). Don't invent findings: a correct batch has none. End with exactly one line:
`DONE<TAB>number of >> entries you read`

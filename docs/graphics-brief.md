# Graphics brief - Weiss Schwarz Portable: Second Turn (PSP)

You redraw Japanese text that is part of pictures in English, by writing a table `gfx/<group>.tsv`. `tools/gfx.py` draws from
the table, at build time and for your checks. Work only on the images named in your dispatch. Do it all yourself; no subagents.

## Read first
1. `python -X utf8 tools/gfx.py --help` (prints the table format) and the pilot `gfx/skin1.tsv`: copy its approach.
2. Your rows in `docs/re/graphics.tsv` (tab separated: source, offset, copies, size, kind, Japanese, note). The Japanese
   there is a hint read from thumbnails: read the picture yourself.
3. `glossary.md` for names and terms. Fonts: only files in `fonts/` (list in `docs/fonts.md`).

## Work, one image at a time
1. `python -X utf8 tools/gfx.py view SOURCE OFFSET TURN` and Read the PNG it names. Find the TURN (0, 90, 180, 270, or f0..
   when mirrored) at which the text reads normally. It prints the ink patches with their colours, and the sprites the 3D
   models cut out of the image (magenta frames). **English that crosses a sprite's edge is cut off or torn apart in the
   game**, so each text stays inside the sprite that held its Japanese. Often one sprite is one Japanese character (勝 | 利 | !):
   then give each sprite its own word or part (YOU | WIN | !!). Two or more
   cells side by side under one word = one cell per character: spread the letters over them (ST | A | N | D), as
   `gfx/skinRG.tsv` does (`gfx.py check` calls the word "torn" otherwise). No sprites printed = stay within 2 px of the
   Japanese ink.
2. Write the rows: `clear` takes the Japanese away, `box` + `text` + `style` draws the English. Keep the anchor: text that a
   number or another sprite follows stays at the same edge (`align=l` or `r`).
3. `python -X utf8 tools/gfx.py draw <group>`, Read `work/gfx/<group>.png` (original above, English below; crop and enlarge
   with PIL into your scratch folder when it is small). Every letter readable, no rest of the Japanese, art around it whole.
   It must end with `0 problems`.

## Style
- Same look as the Japanese: fill colours or gradient (`fill=#top>#middle>#bottom`), outline, glow, slant, about the same
  height. One font per skin, chosen to match its lettering (brush or serif: PlayfairDisplay; pop: Baloo2, Fredoka; arcade:
  PressStart2P; sharp: Exo2; display serif: Cinzel; swash: BerkshireSwash; heavy: ArchivoBlack; small labels: RobotoCondensed).
- Full words, no abbreviations. If it won't fit: smaller, `x=0.8`, or a narrower font, never under 9 px high.
- Text that is already Latin stays. Series logos in Japanese are drawn in English: `logo=NAME` (designs in `gfx/logos.tsv`, D17).

## Fixed wording
スタンド/ドロー/クロック/メイン/クライマックス/アタック/エンド フェイズ = Stand / Draw / Clock / Main / Climax / Attack / End Phase.
アタック宣言/トリガー/カウンター/ダメージ/バトル/アンコール ステップ = Attack Declaration / Trigger / Counter / Damage / Battle / Encore Step.
先攻 FIRST, 後攻 SECOND. 勝利!! YOU WIN!!, 敗北… YOU LOSE..., ゲームスタート Game Start!, リフレッシュ!! Refresh!!, レベルアップ!! Level Up!!,
ダメージ Damage, キャンセル!! Canceled!!, ターン Turn. 手札 Hand, ストック Stock, 山札 Deck, クロック Clock, レベル Level, 控え室 Waiting Room,
思い出 Memory, 前列 Center Stage, 後列 Back Stage. ダイレクトアタック Direct Attack, フロントアタック Frontal Attack, サイドアタック Side Attack,
山札/控え室/思い出/手札を見る View Deck / Waiting Room / Memory / Hand, クロックに置く Put in Clock, カードを移動する Move Card,
起動能力を選ぶ Choose Ability, カード入れ替え Swap Cards. ファイト Fight, パートナー Partner, 決定 OK, 詳細 Details, 終了 Finish,
チャレンジモード Challenge Mode, スーパーチャレンジモード Super Challenge Mode, 個別対戦 Single Battle, デッキ編集 Edit Deck,
おねがい!! Please!!, 成功! Success!, 失敗… Failure... Other texts: use the wording of the same Japanese in `script/*.json` (Grep it).

## You may write only
`gfx/<group>.tsv` for your groups, and scratch files under `work/gfx/<group>/`. TSV: every row has all 8 columns; `-` = none.
Write the file with the Write tool. Don't touch `tools/`, other tables, `glossary.md` or git, and don't run the build or an
emulator. If the generator lacks something you need, say so in your report and do the rest.

## Report
Per group: images done, images not done and why, wording you chose yourself (Japanese, English), generator changes you need.

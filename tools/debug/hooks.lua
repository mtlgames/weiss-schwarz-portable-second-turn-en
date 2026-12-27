-- Text viewers inside the game's own boxes, put in front of one game script by tools/debug/warp.py (every script has its own
-- Lua state, so a hook lasts as long as the script it stands in). warp.py puts `local CFG = {...}` above this text.
--   CFG.pages  {trigger = {a, b, c}, hold = frames, list = pages}: after the script's first be.com(a, b, c ...) every page is
--              shown for `hold` frames, then the game goes on. A page is a list of {box, {message id, line} or {s = text}}.
--              Then the climax demos {series, card} of pages.demos play, the movies among them.
--              The script must be one that waits (a battle phase, not HELPWINDOW.LUA, which returns within its frame).
--   CFG.cards  card numbers: each card window the deck editor opens shows the next of them.
if CFG.pages or CFG.cards then
  local com = be.com
  local pages = CFG.pages
  local cards = CFG.cards
  local shown = 0

  local function wait(frames)
    for i = 1, frames do
      com('LUA2', 'YIELD')
    end
  end

  local function show()
    local list, hold = pages.list, pages.hold
    pages = nil
    wait(30)
    for p = 1, #list do
      for i = 1, #list[p] do
        local box, text = list[p][i][1], list[p][i][2]
        local s = text.s
        if not s then
          if text[2] then s = com('MESSAGE', 'TEXT', text[1], text[2]) else s = com('MESSAGE', 'TEXT', text[1]) end
        end
        com('FONT', 'CLEAR', box)
        com('FONT', 'SET', box, s)
      end
      wait(hold)
    end
    for n = 1, #(CFG.pages.demos or {}) do
      local demo = 'LUA/BATTLEFIELD/COMPONENTS/DEMOCLIMAX.LUA'
      com('LUA2', 'DOFILE', demo, CFG.pages.demos[n][1], CFG.pages.demos[n][2], 'PLAYER')
      wait(1)
      while com('LUA2', 'ISBUSY', demo) do
        wait(1)
      end
    end
    if CFG.pages.done then        -- the tour looks for this text: every demo has played
      com('FONT', 'CLEAR', 'HELPTEXT')
      com('FONT', 'SET', 'HELPTEXT', CFG.pages.done)
      wait(hold)
    end
  end

  be.com = function(...)
    local a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, u, v, w, x = ...
    if pages and a == pages.trigger[1] and b == pages.trigger[2] and c == pages.trigger[3] then
      com(...)
      show()
    elseif cards and c == 'DBWSCARD4DECK' and i == 'COLOR' and x then     -- the call of the card window, not the side panel's
      shown = shown + 1
      d = cards[shown] or d
      return com(a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, u, v, w, x)
    end
    return com(...)
  end
end

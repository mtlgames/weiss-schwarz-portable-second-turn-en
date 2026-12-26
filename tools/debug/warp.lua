-- Debug prologue, run at the top of LUA/LOGOLIMITED.LUA in the debug image (tools/debug/warp.py).
-- warp.py puts `local CFG = {...}` above this text. The game's Lua has no base library: no pairs, ipairs or type.
--   CFG.game   {key, value} list of DBRAMNAMEGAME values (the save's RAM; unlock flags), set on every menu entry
--   CFG.stage  script that replaces the next DOSTAGE out of the menu (any menu choice leads there)
--   CFG.ram    {key, value} list of DBRAMNAMESTAGE values set just before that stage starts
--   CFG.view   string viewer: pages of up to 3 lines ({s = text} or {id, line}) in the title's message box
local com = be.com

for i = 1, #CFG.game do
  com('GAMECORE', 'RAMSET', 'DBRAMNAMEGAME', CFG.game[i][1], CFG.game[i][2])
end

local viewed = false

local function view()
  local boxes = {'LIMITEDS_DECISIONTEXT01', 'LIMITEDS_DECISIONTEXT02', 'LIMITEDS_DECISIONTEXT03'}
  com('ASQ', 'SET', 'LIMITEDS_DECISION', 'ASQ_OPENONLY')
  for p = 1, #CFG.view do
    for i = 1, 3 do
      local line = CFG.view[p][i]
      local s = ''
      if line then
        if line.s then s = line.s else s = com('MESSAGE', 'TEXT', line[1], line[2]) end
      end
      com('FONT', 'CLEAR', boxes[i])
      com('FONT', 'SET', boxes[i], s)
    end
    repeat
      com('LUA2', 'YIELD')
    until com('PAD', 'PRESS_MARU', true)
  end
  com('ASQ', 'SET', 'LIMITEDS_DECISION', 'ASQ_CLOSE')
end

be.com = function(...)
  local a, b, c = ...
  if CFG.view and not viewed and a == 'ASQ' and b == 'SET' and c == 'LIMITEDS_DECISION' then
    viewed = true
    be.com = com
    view()
    return
  end
  if CFG.stage and a == 'LUA2' and b == 'DOSTAGE' and c ~= 'LUA/LOGOLIMITED.LUA' then
    for i = 1, #CFG.ram do
      com('GAMECORE', 'RAMSET', 'DBRAMNAMESTAGE', CFG.ram[i][1], CFG.ram[i][2])
    end
    be.com = com
    return com('LUA2', 'DOSTAGE', CFG.stage)
  end
  return com(...)
end

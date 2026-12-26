-- Prologue of LUA/DECKEDIT.LUA for scenes with "decks" (tools/debug/warp.py): the first eight decks and their cards, made
-- as the setup screen makes them (BATTLEEDITSTATUS.LUA) when the save has no deck. The editor loads no deck list itself.
local com = be.com

local function decks()
  for deck = 1, 8 do
    com('WSDECK', 'DECKCLEAR', deck)
    for n = 1, 50 do
      local card = com('WSDECK', 'DBDECK', 11 + deck, n)
      com('WSDECK', 'APPENDBINDER', card, 1)
    end
    com('WSDECK', 'SET', 'PLAYER', 11 + deck)
    com('WSDECK', 'GETCOUNT', 'DECKID', deck)
    for n = 1, 50 do
      local card = com('WSDECK', 'DBDECK', 11 + deck, n)
      com('WSDECK', 'APPENDCARD', card)
    end
    local name = com('WSDECK', 'NAME', 'PLAYER')
    com('WSDECK', 'SETDECKNAME', deck, name)
    com('WSDECK', 'SETDECKDATE', deck)
    com('WSDECK', 'DECKHOLDERSET', deck, 1)
    com('WSDECK', 'SAVEEDITAREA', deck)
  end
end

be.com = function(...)
  local a, b, c = ...
  if a == 'FILELIST' and b == 'APPEND' and c == 'MENU/DECKEDIT.BXI' then
    com('FILELIST', 'APPEND', 'DATABASE/DECK.BXI')
  end
  if a == 'WSDECK' and b == 'LOAD' then
    be.com = com
    com(...)
    decks()
    return
  end
  return com(...)
end

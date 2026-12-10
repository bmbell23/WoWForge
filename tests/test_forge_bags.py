"""ForgeBags (#31) against the shared WoW stub: one row per bag, free space, works in combat."""
import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("lupa.lua51")
from wowstub import ROOT, load_addon, new_globals  # noqa: E402

# Bags as the client reports them. bags[b] = { size = n, [slot] = {icon, count, quality, link} }
BAG_API = r"""
bags = {
  [0] = { size = 16, [1] = { 134830, 5, 1, "|Hitem:929|h[Healing Potion]|h" },
                     [2] = { 133692, 20, 1, "|Hitem:1251|h[Linen Bandage]|h" } },
  [1] = { size = 10 },
  [2] = { size = 0 },
  [3] = { size = 0 },
  [4] = { size = 0 },
  [5] = { size = 0 },
}
families = { [1] = 0 }
function GetContainerNumFreeSlots(bag) return 0, families[bag] or 0 end
function ContainerIDToInventoryID(bag) if bag >= 1 and bag <= 5 then return 30 + bag end end
equipped = { [31] = 133639 }
function GetInventoryItemTexture(_, id) return equipped[id] end
-- itemID, type, subType, equipLoc, icon, classID, subclassID
classes = { Bag = 1, Potion = 0, Bandage = 0, Cloth = 7, Sword = 2 }
function GetItemInfoInstant(link)
  if not link then return end
  for word, cls in pairs(classes) do
    if link:find(word) then return 1, "x", "x", (cls == 1) and "INVTYPE_BAG" or "", 1, cls, 0 end
  end
end
cursor = false
function CursorHasItem() return cursor end
calls = {}
function PutItemInBag(id) calls[#calls + 1] = "put " .. id end
function PickupBagFromSlot(id) calls[#calls + 1] = "pick " .. id end
function PickupContainerItem(b, s) calls[#calls + 1] = "item " .. b .. "/" .. s end
local F = getmetatable(UIParent)
function F:SetVertexColor(r, g, b) self.vertex = { r, g, b } end
function F:GetNormalTexture() local t = rawget(self, "nt") or newframe(); rawset(self, "nt", t); return t end
templates, kinds = {}, {}
local Frame = getmetatable(UIParent)
function Frame:SetID(id) rawset(self, "id", id) end
function Frame:GetID() return rawget(self, "id") or 0 end
-- Secure handlers, as far as ForgeBags uses them: attributes, the _onclick snippet run in its own
-- persistent environment (like WoW's restricted one), click bindings it owns, CallMethod.
function Frame:SetAttribute(k, v) local a = rawget(self, "attrs") or {}; rawset(self, "attrs", a); a[k] = v end
function Frame:GetAttribute(k) local a = rawget(self, "attrs"); return a and a[k] end
bindings = {}
function Frame:SetBindingClick(_, key, name, btn) bindings[key] = name .. ":" .. btn end
function Frame:ClearBindings() bindings = {} end
function Frame:CallMethod(m, ...) self[m](self, ...) end
local envs = {}
local function runsnippet(self, body, button)
  envs[self] = envs[self] or setmetatable({ newtable = function() return {} end }, { __index = _G })
  local env = envs[self]
  env.self, env.button = self, button
  local f = assert(loadstring(body)); setfenv(f, env); f()
end
function Frame:Click(button) local body = self:GetAttribute("_onclick"); if body then runsnippet(self, body, button) end end
function SecureHandlerExecute(f, body) runsnippet(f, body) end
overrides = {}
function SetOverrideBindingClick(_, _, key, name, btn) overrides[key] = name .. ":" .. btn end
function ClearOverrideBindings() overrides = {} end
function GetBindingKey(cmd) if cmd == "FORGEBAGS_TOGGLE" then return "CTRL-B" end end
GameTooltip = newframe("GameTooltip")
function GameTooltip:SetBagItem(b, s) self.bagitem = { b, s } end
function GameTooltip:SetOwner(o, anchor) self.owner_anchor = anchor end
local plainCreate = CreateFrame
function CreateFrame(kind, name, parent, template)
  if template then templates[#templates + 1] = template end
  if kind == "ItemButton" and no_itembutton then error("Unknown frame type 'ItemButton'") end
  if template == "ContainerFrameItemButtonTemplate" then kinds[#kinds + 1] = kind end
  if broken_template and template == "ContainerFrameItemButtonTemplate" then error("unknown template") end
  local f = plainCreate(kind, name, parent, template)
  rawset(f, "parent", parent)
  if template == "ContainerFrameItemButtonTemplate" then
    _G[name .. "IconTexture"] = newframe()
    rawset(f, "ExtendedSlot", newframe())  -- Mainline's blue authenticator-slot frame, shown by default
    rawset(f, "JunkIcon", newframe())
    _G[name .. "IconQuestTexture"] = newframe()
  end
  return f
end
function GetContainerNumSlots(bag) return bags[bag] and bags[bag].size or 0 end
function GetContainerItemInfo(bag, slot)
  local i = bags[bag] and bags[bag][slot]
  if not i then return nil end
  return i[1], i[2], false, i[3], nil, nil, i[4]
end
function GetBagName(bag) return "Bag " .. bag .. " name" end
counts = {}
function SetItemButtonCount(b, n) counts[b:GetName()] = n end
"""


def load(extra=""):
    return load_addon("ForgeBags", extra=BAG_API + extra)


def fbag(g, cmd=""):
    g.SlashCmdList.FORGEBAGS(cmd)


def button(g, bag, slot):
    return getattr(g, f"ForgeBagsFrameBag{bag}Item{slot}")


def test_every_button_is_made_at_load_from_blizzards_template():
    lua, g, ns = load()
    assert ns.status.made == 6 * 36  # every bag at its biggest: nothing is created mid-fight
    assert ns.status.template == "ContainerFrameItemButtonTemplate"
    assert not g.ForgeBagsFrame.shown  # closed until asked


def test_mainline_client_gets_item_buttons():
    # WoW Forever runs Mainline UI code: its template breaks on a plain Button (no NormalTexture).
    lua, g, ns = load()
    assert set(g.kinds.values()) == {"ItemButton"}
    assert ns.status.kind == "ItemButton"


def test_older_client_falls_back_to_plain_buttons():
    lua, g, ns = load("no_itembutton = true")
    assert ns.status.kind == "Button"
    assert ns.status.made == 216 and ns.status.template == "ContainerFrameItemButtonTemplate"


def test_one_big_bag_with_the_free_space():
    lua, g, ns = load()
    fbag(g)
    assert g.ForgeBagsFrame.shown
    assert (ns.free, ns.total) == (24, 26)
    assert [s for s in range(1, 37) if button(g, 0, s).shown] == list(range(1, 17))
    assert [s for s in range(1, 37) if button(g, 1, s).shown] == list(range(1, 11))
    assert not button(g, 2, 1).shown  # no bag in that slot
    # One grid: bag 1 carries straight on from the backpack (slot 17 of 26 = row 2, column 5).
    p16, p17 = button(g, 0, 16).point, button(g, 1, 1).point
    assert p17[4] - p16[4] == 41 and p17[5] == p16[5]
    assert g.counts["ForgeBagsFrameBag0Item1"] == 5
    assert g.ForgeBagsFrameBag0Item1IconTexture.texture == 134830
    assert "Empty" in g.ForgeBagsFrameBag0Item3IconTexture.texture  # Blizzard's empty-slot art


def test_rows_wrap_at_the_column_setting():
    lua, g, ns = load()
    fbag(g, "columns 8")
    fbag(g, "show")
    p1, p9 = button(g, 0, 1).point, button(g, 0, 9).point
    assert p9[4] == p1[4] and p9[5] < p1[5]  # slot 9 starts the second line


def test_bag_bar_equips_and_takes_off_bags_by_mouse():
    lua, g, ns = load()
    fbag(g)
    assert g.ForgeBagsFrameBagSlot1.fbIcon.texture == 133639
    assert "Slot-Bag" in g.ForgeBagsFrameBagSlot2.fbIcon.texture  # empty bag slot art
    assert g.ForgeBagsFrameBagSlot0.shown and g.ForgeBagsFrameBagSlot5.shown  # backpack, reagent slot
    lua.execute("ForgeBagsFrameBagSlot1.scripts.OnDragStart(ForgeBagsFrameBagSlot1)")
    g.cursor = True
    lua.execute("ForgeBagsFrameBagSlot2.scripts.OnReceiveDrag(ForgeBagsFrameBagSlot2)")
    assert list(g.calls.values()) == ["pick 31", "put 32"]


def test_hovering_a_bag_lights_its_items():
    lua, g, ns = load()
    fbag(g)
    lua.execute("ForgeBagsFrameBagSlot1.scripts.OnEnter(ForgeBagsFrameBagSlot1)")
    assert button(g, 1, 1).alpha == 1 and button(g, 0, 1).alpha < 0.5
    assert lua.eval("GameTooltip.owner_anchor") == "ANCHOR_TOP"  # above the bar, not over the grid
    lua.execute("ForgeBagsFrameBagSlot1.scripts.OnLeave(ForgeBagsFrameBagSlot1)")
    assert button(g, 0, 1).alpha == 1


def test_specialty_and_reagent_bags_are_tinted_softly():
    lua, g, ns = load("families[1] = 32; bags[5].size = 4")  # bag 1 is a herb bag
    fbag(g)
    herb = button(g, 1, 1).nt.vertex
    reagent = button(g, 5, 1).nt.vertex
    plain = button(g, 0, 1).nt.vertex
    assert list(plain.values()) == [1, 1, 1]
    assert list(herb.values()) != [1, 1, 1] and list(reagent.values()) != list(herb.values())
    assert all(v >= 0.5 for v in list(herb.values()) + list(reagent.values()))  # subtle, not loud


def test_pad_reaches_the_bag_bar_and_takes_a_bag_off():
    lua, g, ns = load()
    press(g, "TOGGLE")
    press(g, "UP")  # from the grid's top row onto the bar
    assert g.bindings["PAD1"] == "ForgeBagsNav:MENU"
    assert ns.barFocus == 0  # the backpack first
    press(g, "RIGHT")
    assert ns.barFocus == 1 and button(g, 0, 1).alpha < 0.5  # bag 1's items lit
    press(g, "MENU")  # A
    assert g.bindings["PAD1"] == "ForgeBagsNav:PICK"
    assert g.ForgeBagsFrameMenu.shown
    press(g, "PICK")  # "Take off" is first
    assert not g.ForgeBagsFrameMenu.shown
    assert list(g.calls.values()) == ["pick 31", "item 0/3"]  # into the first empty backpack slot
    press(g, "DOWN")
    assert focus(g).startswith("ForgeBagsFrameBag0Item2:")  # back to the grid under bag 1's place


def test_pad_menu_equips_a_bag_and_b_backs_out():
    lua, g, ns = load('bags[0][4] = { 133640, 1, 1, "|Hitem:4|h[Small Bag]|h" }')
    press(g, "TOGGLE")
    press(g, "UP"); press(g, "RIGHT"); press(g, "RIGHT")  # bag slot 2: empty
    press(g, "MENU")
    press(g, "CLOSE")  # B closes the menu, not the bags
    assert not g.ForgeBagsFrameMenu.shown and g.ForgeBagsFrame.shown
    press(g, "MENU")
    press(g, "PICK")  # "Equip [Small Bag]"
    assert list(g.calls.values()) == ["item 0/4", "put 32"]


def test_no_bag_changes_offered_in_combat():
    lua, g, ns = load()
    g.incombat = True
    opts = ns.BagOptions(1)
    assert "combat" in opts[1][1] and opts[1][2] is None


def test_opens_and_updates_in_combat():
    lua, g, ns = load()
    g.incombat = True
    g.fire("PLAYER_REGEN_DISABLED")
    fbag(g)  # the keybind runs the same command
    assert g.ForgeBagsFrame.shown
    g.bags[1].size = 16  # looted a bigger bag mid-fight: existing buttons cover it
    lua.execute('bags[1][3] = { 1, 1, 1, "|Hitem:2|h[x]|h" }')
    g.fire("BAG_UPDATE", 1)
    assert button(g, 1, 16).shown
    assert ns.status.made == 216  # still nothing new created
    log = list(g.ForgeBagsDB.log.values())
    assert any("[combat] opened in combat" in line for line in log)


def test_the_bag_and_slot_reach_blizzards_click_handler():
    lua, g, ns = load()
    # Blizzard's button reads bag = parent's ID, slot = own ID.
    assert lua.eval("ForgeBagsFrameBag1Item7.parent == ForgeBagsFrameBag1")
    assert lua.eval("ForgeBagsFrameBag1Item7.parent:GetID()") == 1
    assert lua.eval("ForgeBagsFrameBag1Item7:GetID()") == 7
    assert lua.eval("ForgeBagsFrameBag0Item1.parent:GetID()") == 0


def test_a_blocked_action_is_logged_and_said():
    lua, g, ns = load()
    g.fire("ADDON_ACTION_BLOCKED", "ForgeBags", "UseContainerItem()")
    assert ns.status.blocked == 1
    assert any("UseContainerItem" in line for line in g.ForgeBagsDB.log.values())
    assert any("blocked" in p for p in g.printed.values())


def test_a_missing_template_still_opens_and_says_why():
    lua, g, ns = load_addon("ForgeBags", extra=BAG_API + "broken_template = true")
    assert ns.status.template.startswith("FAILED")
    g.SlashCmdList.FORGEBAGS("")
    assert g.ForgeBagsFrame.shown


def test_binding_runs_the_toggle():
    xml = ET.parse(ROOT / "ForgeBags" / "Bindings.xml").getroot()
    b = xml.find("Binding")
    assert b.get("name") == "FORGEBAGS_TOGGLE" and b.get("category") == "ADDONS"
    assert b.get("header") is None
    lua, g, ns = load()
    lua.execute(b.text)
    assert g.ForgeBagsFrame.shown


def test_no_stray_globals():
    assert new_globals("ForgeBags", BAG_API) == {"SLASH_FORGEBAGS1", "BINDING_NAME_FORGEBAGS_TOGGLE", "ForgeBagsNav"}
    # At load it builds its frames; Blizzard's item template needs them named, all under ForgeBagsFrame.
    lua, g, ns = load()
    named = {n for n in g.globalnames().values() if str(n).startswith("ForgeBags")}
    assert all(n in ("ForgeBagsDB", "ForgeBagsCharDB", "ForgeBagsNav") or n.startswith("ForgeBagsFrame") for n in named)


def test_no_blue_extended_slot_frames():
    lua, g, ns = load()
    fbag(g)
    assert not lua.eval("rawget(ForgeBagsFrameBag0Item1, 'ExtendedSlot').shown")
    assert not lua.eval("rawget(ForgeBagsFrameBag1Item4, 'ExtendedSlot').shown")


def focus(g):
    return g.bindings["PAD1"]


def press(g, button):
    g.ForgeBagsNav.Click(g.ForgeBagsNav, button)


def test_bag_key_clicks_the_pad_driver():
    lua, g, ns = load()
    assert g.overrides["CTRL-B"] == "ForgeBagsNav:TOGGLE"  # works in combat: no addon code in the way


def test_open_borrows_the_dpad_and_a_uses_the_focused_slot():
    lua, g, ns = load()
    press(g, "TOGGLE")
    assert g.ForgeBagsFrame.shown
    assert g.bindings["PADDUP"] == "ForgeBagsNav:UP" and g.bindings["PAD2"] == "ForgeBagsNav:CLOSE"
    assert focus(g) == "ForgeBagsFrameBag0Item1:RightButton"  # Blizzard's own right-click on that slot
    assert list(g.GameTooltip.bagitem.values()) == [0, 1]


def test_dpad_walks_one_big_grid():
    lua, g, ns = load()  # backpack 16 + bag 1 with 10 = 26 slots, 12 per row
    press(g, "TOGGLE")
    press(g, "LEFT")
    assert focus(g).startswith("ForgeBagsFrameBag0Item1:")  # nowhere to go
    press(g, "RIGHT")
    assert focus(g).startswith("ForgeBagsFrameBag0Item2:")
    press(g, "LEFT"); press(g, "DOWN")
    assert focus(g).startswith("ForgeBagsFrameBag0Item13:")  # next row, same column
    press(g, "DOWN")
    assert focus(g).startswith("ForgeBagsFrameBag1Item9:")  # grid slot 25 is in bag 1
    press(g, "DOWN")
    assert focus(g).startswith("ForgeBagsFrameBag1Item9:")  # bottom row: stays
    press(g, "UP")
    assert focus(g).startswith("ForgeBagsFrameBag0Item13:")
    for _ in range(4):
        press(g, "RIGHT")
    assert focus(g).startswith("ForgeBagsFrameBag1Item1:")  # past the backpack's last slot
    press(g, "LEFT")
    assert focus(g).startswith("ForgeBagsFrameBag0Item16:")


def test_b_closes_and_hands_the_dpad_back():
    lua, g, ns = load()
    press(g, "TOGGLE")
    press(g, "CLOSE")
    assert not g.ForgeBagsFrame.shown
    assert len(g.bindings) == 0


def test_slash_and_escape_keep_the_pad_in_step():
    lua, g, ns = load()
    fbag(g)  # out of combat /fbag goes through the pad driver
    assert "PAD1" in g.bindings
    g.ForgeBagsFrame.Hide(g.ForgeBagsFrame)  # Escape or the X
    assert len(g.bindings) == 0


def test_closed_by_mouse_in_combat_hands_back_after_combat():
    lua, g, ns = load()
    g.incombat = True
    press(g, "TOGGLE")  # the bag key in combat
    assert g.ForgeBagsFrame.shown
    g.ForgeBagsFrame.Hide(g.ForgeBagsFrame)
    assert "PAD1" in g.bindings  # can't change bindings in combat
    press(g, "RIGHT")
    assert g.ForgeBagsFrame.shown  # the d-pad is still ours, so show where it is
    g.ForgeBagsFrame.Hide(g.ForgeBagsFrame)
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert len(g.bindings) == 0


SORT_BAGS = """
bags[0] = { size = 6,
  [1] = { 1, 1, 1, "|Hitem:7|h[Linen Cloth]|h" },
  [2] = { 2, 1, 2, "|Hitem:8|h[Short Sword]|h" },
  [4] = { 1, 1, 1, "|Hitem:7|h[Linen Cloth]|h" },
  [5] = { 3, 3, 1, "|Hitem:929|h[Healing Potion]|h" } }
bags[1] = { size = 4, [2] = { 1, 1, 1, "|Hitem:7|h[Linen Cloth]|h" } }
"""


def shown(g, ns):
    """(bag, slot) in grid order, read back from where the buttons were placed."""
    out = []
    for bag in range(6):
        for slot in range(1, 37):
            b = button(g, bag, slot)
            if b.shown:
                p = b.point
                out.append((-p[5], p[4], bag, slot))
    return [(bag, slot) for *_, bag, slot in sorted(out)]


def test_shown_sorted_gear_first_and_stacks_side_by_side():
    lua, g, ns = load(SORT_BAGS)
    fbag(g)
    assert shown(g, ns)[:5] == [(0, 2), (0, 5), (0, 1), (0, 4), (1, 2)]  # sword, potion, 3x linen
    assert (ns.free, ns.total) == (5, 10)  # empties last, still counted
    assert all(button(g, 0, s).parent.name == "ForgeBagsFrameBag0" for s in range(1, 7))  # still real slots


def test_pad_a_uses_the_real_slot_under_the_highlight():
    lua, g, ns = load(SORT_BAGS)
    press(g, "TOGGLE")
    assert focus(g) == "ForgeBagsFrameBag0Item2:RightButton"  # the sword, shown first
    press(g, "RIGHT"); press(g, "RIGHT"); press(g, "RIGHT"); press(g, "RIGHT")
    assert focus(g) == "ForgeBagsFrameBag1Item2:RightButton"  # the third linen, from bag 1


def test_order_holds_still_in_combat_and_resorts_after():
    lua, g, ns = load(SORT_BAGS)
    fbag(g)
    g.incombat = True
    lua.execute('bags[0][3] = { 9, 1, 4, "|Hitem:9|h[Another Sword]|h" }')  # looted mid-fight
    g.fire("BAG_UPDATE", 0)
    assert shown(g, ns)[5] == (0, 3)  # stays in its empty place: nothing jumps
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert shown(g, ns)[:2] == [(0, 3), (0, 2)]  # gear together after the fight


def test_sort_off_shows_the_real_order():
    lua, g, ns = load(SORT_BAGS)
    fbag(g, "sort off")
    fbag(g, "show")
    assert shown(g, ns)[:3] == [(0, 1), (0, 2), (0, 3)]


def test_junk_and_quest_items_marked_like_blizzards_bags():
    lua, g, ns = load("""
      bags[0][3] = { 5, 1, 0, "|Hitem:5|h[Broken Fang]|h" }
      bags[0][4] = { 6, 1, 1, "|Hitem:6|h[Torn Letter]|h" }
      bags[0][5] = { 7, 1, 1, "|Hitem:7|h[Bear Pelt]|h" }
      function GetContainerItemQuestInfo(bag, slot)
        if bag == 0 and slot == 4 then return false, 123, false end  -- starts a quest
        if bag == 0 and slot == 5 then return true, nil, false end   -- quest item
        return false, nil, false
      end
    """)
    g.fire("PLAYER_LOGIN")
    fbag(g, "sort off")
    fbag(g, "show")
    junk = button(g, 0, 3)
    assert junk.JunkIcon.shown and not button(g, 0, 1).JunkIcon.shown
    assert list(g.ForgeBagsFrameBag0Item3IconTexture.vertex.values())[0] < 1  # a touch dimmer
    assert "QuestBang" in g.ForgeBagsFrameBag0Item4IconQuestTexture.texture
    assert "QuestBorder" in g.ForgeBagsFrameBag0Item5IconQuestTexture.texture
    assert not g.ForgeBagsFrameBag0Item1IconQuestTexture.shown


ALTS = """
function UnitName() return "Thorgrim" end
function GetRealmName() return "Forever" end
function UnitClass() return "Warrior", "WARRIOR" end
RAID_CLASS_COLORS = { WARRIOR = { colorStr = "ffc69b6d" }, MAGE = { colorStr = "ff3fc7eb" } }
function time() return 1000 end
"""


def test_every_character_holding_an_item_is_listed():
    saved = """{ chars = {
      ["Lanora-Forever"] = { name = "Lanora", class = "MAGE", bags = { [2589] = 12 }, bank = { [2589] = 40 } },
      ["Rixie-Forever"] = { name = "Rixie", class = "ROGUE", bags = { [2589] = 3 } },
      ["Bram-Forever"] = { name = "Bram", class = "PALADIN", bags = { [929] = 1 } },
    } }"""
    lua, g, ns = load_addon("ForgeBags", extra=BAG_API + ALTS + 'bags[0][3] = { 1, 7, 1, "|Hitem:2589|h[Linen Cloth]|h" }',
                            saved={"ForgeBagsDB": saved})
    lines = [tuple(l.values()) for l in ns.AltLines(2589).values()]
    assert lines[0] == ("|cff3fc7ebLanora|r", "52 (bags 12, bank 40)")
    assert ("|cffc69b6dThorgrim|r", "7") in lines  # this character, counted at login
    assert ("Rixie", "3") in lines  # no class colour known: plain name
    assert lines[-1] == ("Total", "62")
    assert len(lines) == 4  # Bram has none: not listed


def test_hearthstone_is_not_listed():
    lua, g, ns = load_addon("ForgeBags", extra=BAG_API + ALTS + 'bags[0][3] = { 1, 1, 1, "|Hitem:6948|h[Hearthstone]|h" }')
    assert len(ns.AltLines(6948)) == 0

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
}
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
    assert ns.status.made == 5 * 36  # every bag at its biggest: nothing is created mid-fight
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
    assert ns.status.made == 180 and ns.status.template == "ContainerFrameItemButtonTemplate"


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


def test_bag_bar_equips_and_takes_off_bags():
    lua, g, ns = load("""
      function ContainerIDToInventoryID(bag) return 30 + bag end
      function GetInventoryItemTexture(_, id) if id == 31 then return 133639 end end
      cursor = false
      function CursorHasItem() return cursor end
      calls = {}
      function PutItemInBag(id) calls[#calls + 1] = "put " .. id end
      function PickupBagFromSlot(id) calls[#calls + 1] = "pick " .. id end
    """)
    fbag(g)
    assert g.ForgeBagsFrameBagSlot1.fbIcon.texture == 133639
    assert "Slot-Bag" in g.ForgeBagsFrameBagSlot2.fbIcon.texture  # empty bag slot art
    lua.execute("ForgeBagsFrameBagSlot1.scripts.OnDragStart(ForgeBagsFrameBagSlot1)")
    g.cursor = True
    lua.execute("ForgeBagsFrameBagSlot2.scripts.OnReceiveDrag(ForgeBagsFrameBagSlot2)")
    assert list(g.calls.values()) == ["pick 31", "put 32"]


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
    assert ns.status.made == 180  # still nothing new created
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

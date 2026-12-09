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
local plainCreate = CreateFrame
function CreateFrame(kind, name, parent, template)
  if template then templates[#templates + 1] = template end
  if kind == "ItemButton" and no_itembutton then error("Unknown frame type 'ItemButton'") end
  if template == "ContainerFrameItemButtonTemplate" then kinds[#kinds + 1] = kind end
  if broken_template and template == "ContainerFrameItemButtonTemplate" then error("unknown template") end
  local f = plainCreate(kind, name, parent, template)
  rawset(f, "parent", parent)
  if template == "ContainerFrameItemButtonTemplate" then _G[name .. "IconTexture"] = newframe() end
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


def test_one_row_per_bag_with_its_free_space():
    lua, g, ns = load()
    fbag(g)
    assert g.ForgeBagsFrame.shown
    assert (ns.free, ns.total) == (24, 26)
    shown = [s for s in range(1, 37) if button(g, 0, s).shown]
    assert shown == list(range(1, 17))
    assert not button(g, 2, 1).shown  # empty bag slot: no row
    assert not g.ForgeBagsFrameBag2.shown
    assert g.counts["ForgeBagsFrameBag0Item1"] == 5
    assert g.ForgeBagsFrameBag0Item1IconTexture.texture == 134830
    assert "Empty" in g.ForgeBagsFrameBag0Item3IconTexture.texture  # Blizzard's empty-slot art


def test_rows_wrap_at_the_column_setting():
    lua, g, ns = load()
    fbag(g, "columns 8")
    fbag(g, "show")
    p9 = button(g, 0, 9).point
    assert p9[4] == 0 and p9[5] < 0  # slot 9 starts the second line of the backpack row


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
    assert new_globals("ForgeBags", BAG_API) == {"SLASH_FORGEBAGS1", "BINDING_NAME_FORGEBAGS_TOGGLE"}
    # At load it builds its frames; Blizzard's item template needs them named, all under ForgeBagsFrame.
    lua, g, ns = load()
    named = {n for n in g.globalnames().values() if str(n).startswith("ForgeBags")}
    assert all(n in ("ForgeBagsDB", "ForgeBagsCharDB") or n.startswith("ForgeBagsFrame") for n in named)

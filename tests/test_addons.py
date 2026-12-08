"""Addon checks: packaging (Python) and ForgeXP behaviour against a stubbed WoW API (Lua 5.1 via lupa)."""
import io
import zipfile
from pathlib import Path

import pytest

from wowforge.services import addons

lua51 = pytest.importorskip("lupa.lua51")
ROOT = Path(__file__).resolve().parents[1] / "addons"

# Just enough of the WoW API for ForgeXP: frames record calls, units come from `state`.
STUB = r"""
state = { level = 12, xp = 0, xpmax = 1000, exhaustion = nil }
printed = {}
function print(s) printed[#printed + 1] = s end
local Frame = {}
Frame.__index = function(t, k)
  if Frame[k] then return Frame[k] end
  return function(self, ...) return nil end      -- every other widget method is a no-op
end
function Frame:Show() self.shown = true end
function Frame:Hide() self.shown = false end
function Frame:IsShown() return self.shown end
function Frame:SetScript(name, fn) self.scripts[name] = fn end
function Frame:HookScript(name, fn) self.hooks[name] = fn end
function Frame:RegisterEvent(e) self.events[e] = true end
function Frame:SetText(s) self.text = s end
function Frame:SetTextColor(r, g, b) self.color = { r, g, b } end
function Frame:CreateFontString() return newframe() end
function Frame:SetAlpha(a) self.alpha = a end
function Frame:ClearAllPoints() self.point = nil end
function Frame:SetPoint(p, rel, rp, x, y) self.point = { p, rel, rp, x, y } end
function Frame:GetName() return self.name end
function Frame:GetChildren() return unpack(rawget(self, "children") or {}) end
function Frame:GetRegions() return unpack(rawget(self, "regions") or {}) end
function Frame:SetParent(p) self.parent = p end
function Frame:GetFrameLevel() return 1 end
-- Effective alpha, the way WoW multiplies it down the parent chain.
function Frame:GetEffectiveAlpha() local p = rawget(self, "parent"); return self.alpha * (p and p:GetEffectiveAlpha() or 1) end
function newframe(name) return setmetatable({ scripts = {}, hooks = {}, events = {}, shown = true, alpha = 1, name = name }, Frame) end
function CreateFrame(_, name) local f = newframe(name); if name then _G[name] = f end; return f end
UIParent = newframe("UIParent")
MainMenuExpBar = newframe("MainMenuExpBar")
MainMenuExpBar.regions = { newframe() }  -- the bar's art
function GetMouseFocus() return mouseover end
SlashCmdList = {}
function UnitLevel() return state.level end
function UnitXP() return state.xp end
function UnitXPMax() return state.xpmax end
function GetXPExhaustion() return state.exhaustion end
function GetMaxPlayerLevel() return 60 end
function fire(event, ...) ForgeXPFrame.scripts.OnEvent(ForgeXPFrame, event, ...) end
"""


def load(saved_account=None, saved_char=None):
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUB)
    g = lua.globals()
    if saved_account is not None:
        lua.execute(f"ForgeXPDB = {saved_account}")
    if saved_char is not None:
        lua.execute(f"ForgeXPCharDB = {saved_char}")
    ns = lua.table()
    for f in ("lib/ForgeDB.lua", "ForgeXP/ForgeXP.lua"):
        chunk = lua.execute(f"return loadstring(...)", (ROOT / f).read_text())
        chunk("ForgeXP", ns)
    g.fire("ADDON_LOADED", "ForgeXP")
    g.fire("PLAYER_ENTERING_WORLD")
    return lua, g, ns


def color(ns):
    c = ns.text.color
    return round(c[1], 2), round(c[2], 2), round(c[3], 2)


BLUE, PURPLE = (0.0, 0.39, 0.88), (0.58, 0.0, 0.55)  # the client's own XP-bar colours


def test_percent_blue_when_not_rested():
    lua, g, ns = load()
    g.state.xp, g.state.xpmax = 8645, 10000
    g.fire("PLAYER_XP_UPDATE", "player")
    assert ns.text.text == "86.45%"
    assert color(ns) == BLUE
    assert ns.frame.shown


def test_purple_while_rested_xp_is_banked():
    lua, g, ns = load()
    g.state.xp, g.state.exhaustion = 250, 400
    g.fire("UPDATE_EXHAUSTION")
    assert ns.text.text == "25.00%"
    assert color(ns) == PURPLE


def test_rounds_down_never_shows_100():
    lua, g, ns = load()
    g.state.xp, g.state.xpmax = 9999, 10000
    g.fire("PLAYER_XP_UPDATE", "player")
    assert ns.text.text == "99.99%"


def test_hidden_at_max_level():
    lua, g, ns = load()
    g.state.level = 60
    g.fire("PLAYER_XP_UPDATE", "player")
    assert not ns.frame.shown


def test_rides_on_the_xp_bar_which_goes_invisible_not_hidden():
    lua, g, ns = load()
    bar = g.MainMenuExpBar
    art = bar.regions[1]
    assert ns.frame.parent.name == "MainMenuExpBar"
    assert ns.frame.point[1] == "CENTER" and ns.frame.point[2].name == bar.name
    assert bar.shown and art.alpha == 0  # the art is invisible, the bar still a real frame
    assert bar.alpha == 1                # its own alpha is left alone for faders
    g.SlashCmdList.FORGEXP("blizz")
    assert art.alpha == 1 and ns.frame.point[2].name == bar.name  # text stays on top
    g.SlashCmdList.FORGEXP("blizz")
    assert art.alpha == 0


def test_a_fader_on_the_xp_bar_fades_forgexp_too():
    lua, g, ns = load()
    g.MainMenuExpBar.alpha = 0.2  # what a fader addon does to the bar
    assert abs(ns.frame.GetEffectiveAlpha(ns.frame) - 0.2) < 1e-9


def test_old_saved_colours_dont_win():
    lua, g, ns = load(saved_account="{ profile = { normal = { r = 0.25, g = 0.63, b = 1 } } }")
    assert color(ns) == BLUE


def test_no_mover_of_its_own():
    lua, g, ns = load()
    assert "locked" not in [k for k in ns.db.profile.keys()]
    g.SlashCmdList.FORGEXP("unlock")
    assert any("move it by moving the XP bar" in line for line in g.printed.values())
    assert ns.frame.point[2].name == g.MainMenuExpBar.name


def test_waits_out_combat_before_re_anchoring():
    lua, g, ns = load()
    lua.execute('MyBar = newframe("MyBar"); mouseover = MyBar; function InCombatLockdown() return incombat end')
    g.incombat = True
    g.SlashCmdList.FORGEXP("frame")
    assert ns.frame.point[2].name == "MainMenuExpBar"
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert ns.frame.point[2].name == "MyBar"


def test_follows_the_bar_when_it_hides():
    lua, g, ns = load()
    g.MainMenuExpBar.shown = False
    g.MainMenuExpBar.hooks.OnHide(g.MainMenuExpBar)
    assert not ns.frame.shown
    g.MainMenuExpBar.shown = True
    g.MainMenuExpBar.hooks.OnShow(g.MainMenuExpBar)
    assert ns.frame.shown


def test_newer_status_bar_container_wins_and_keeps_edit_mode_highlight():
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUB)
    lua.execute("""
      MainStatusTrackingBarContainer = newframe("MainStatusTrackingBarContainer")
      local c = MainStatusTrackingBarContainer
      c.Selection = newframe(); c.bar = newframe(); c.children = { c.Selection, c.bar }
    """)
    g = lua.globals()
    ns = lua.table()
    for f in ("lib/ForgeDB.lua", "ForgeXP/ForgeXP.lua"):
        lua.execute("return loadstring(...)", (ROOT / f).read_text())("ForgeXP", ns)
    g.fire("ADDON_LOADED", "ForgeXP")
    g.fire("PLAYER_ENTERING_WORLD")
    c = g.MainStatusTrackingBarContainer
    assert ns.frame.point[2].name == c.name
    assert c.bar.alpha == 0 and c.Selection.alpha == 1 and c.alpha == 1
    assert ns.frame.parent.name == "MainStatusTrackingBarContainer"


def test_frame_command_attaches_to_the_hovered_bar():
    lua, g, ns = load()
    lua.execute('MyBar = newframe("MyBar"); mouseover = MyBar')
    g.SlashCmdList.FORGEXP("frame")
    assert ns.db.profile.anchor == "MyBar"
    assert ns.frame.point[2].name == g.MyBar.name and ns.frame.parent.name == "MyBar"
    assert g.MainMenuExpBar.regions[1].alpha == 1  # the old host gets its art back
    g.SlashCmdList.FORGEXP("frame auto")
    assert ns.db.profile.anchor is None and ns.frame.point[2].name == g.MainMenuExpBar.name
    lua.execute("mouseover = nil")
    g.SlashCmdList.FORGEXP("frame")
    assert "hover the XP bar" in g.printed[len(g.printed)]


def test_settings_account_wide_by_default():
    lua, g, ns = load()
    g.SlashCmdList.FORGEXP("scale 1.5")
    assert g.ForgeXPDB.profile.scale == 1.5
    assert g.ForgeXPCharDB.profile is None


def test_per_character_opt_in_keeps_account_untouched():
    lua, g, ns = load(saved_account="{ profile = { scale = 1.2 } }")
    g.SlashCmdList.FORGEXP("char")
    g.SlashCmdList.FORGEXP("scale 2")
    assert g.ForgeXPCharDB.profile.scale == 2
    assert g.ForgeXPDB.profile.scale == 1.2
    g.SlashCmdList.FORGEXP("account")
    assert ns.db.profile.scale == 1.2


def test_per_character_choice_survives_reload():
    lua, g, ns = load(saved_account="{ profile = { scale = 1 } }",
                      saved_char="{ useCharacter = true, profile = { scale = 2.5 } }")
    assert ns.db.profile.scale == 2.5
    assert ns.db.profile.decimals == 2  # new defaults filled in


def test_no_stray_globals():
    lua = lua51.LuaRuntime()
    lua.execute(STUB)
    before = set(lua.execute("local t = {} for k in pairs(_G) do t[#t+1] = k end return t").values())
    ns = lua.table()
    for f in ("lib/ForgeDB.lua", "ForgeXP/ForgeXP.lua"):
        lua.execute("return loadstring(...)", (ROOT / f).read_text())("ForgeXP", ns)
    after = set(lua.execute("local t = {} for k in pairs(_G) do t[#t+1] = k end return t").values())
    assert after - before == {"ForgeXPFrame", "SLASH_FORGEXP1"}


def test_every_addon_checks_clean_and_zips_as_one_folder():
    found = addons.discover(ROOT)
    assert [a.name for a in found] == ["ForgeXP"]
    for a in found:
        assert addons.check(a, ROOT) == []
        names = zipfile.ZipFile(io.BytesIO(addons.build_zip(a, ROOT))).namelist()
        assert names == ["ForgeXP/ForgeXP.toc", "ForgeXP/Libs/ForgeDB.lua", "ForgeXP/ForgeXP.lua"]


def test_wrong_interface_is_rejected(tmp_path):
    (tmp_path / "Bad").mkdir()
    (tmp_path / "Bad" / "Bad.toc").write_text("## Interface: 11507\n## Version: 1.0\nBad.lua\n")
    a = addons.discover(tmp_path)[0]
    problems = addons.check(a, tmp_path)
    assert any("16001" in p for p in problems) and any("Bad.lua" in p for p in problems)


def test_download_routes(client):
    idx = client.get("/addons/index.json").json()
    assert idx[0]["name"] == "ForgeXP" and idx[0]["zip"] == "/addons/ForgeXP.zip"
    r = client.get("/addons/ForgeXP.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "ForgeXP-1.1.1.zip" in r.headers["content-disposition"]
    ps = client.get("/addons/install.ps1").text
    assert "__WOWFORGE__" not in ps and "/addons/index.json" in ps
    assert client.get("/addons/Nope.zip").status_code == 404
    assert "ForgeXP" in client.get("/addons").text

"""Addon checks: packaging (Python) and ForgeXP behaviour against a stubbed WoW API (Lua 5.1 via lupa)."""
import io
import re
import zipfile
from pathlib import Path

import pytest

from wowforge.services import addons

pytest.importorskip("lupa.lua51")
from wowstub import ROOT, load_addon, new_globals  # noqa: E402

# The XP bits of the WoW API, on top of the shared stub.
XP_API = r"""
state = { level = 12, xp = 0, xpmax = 1000, exhaustion = nil }
MainMenuExpBar = newframe("MainMenuExpBar")
MainMenuExpBar.regions = { newframe() }  -- the bar's art
function UnitLevel() return state.level end
function UnitXP() return state.xp end
function UnitXPMax() return state.xpmax end
function GetXPExhaustion() return state.exhaustion end
function GetMaxPlayerLevel() return 60 end
"""


def load(saved_account=None, saved_char=None, extra=""):
    saved = {}
    if saved_account is not None:
        saved["ForgeXPDB"] = saved_account
    if saved_char is not None:
        saved["ForgeXPCharDB"] = saved_char
    return load_addon("ForgeXP", extra=XP_API + extra, saved=saved)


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
    lua.execute('MyBar = newframe("MyBar"); mouseover = MyBar')
    g.incombat = True
    g.SlashCmdList.FORGEXP("frame")
    assert ns.frame.point[2].name == "MainMenuExpBar"
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert ns.frame.point[2].name == "MyBar"


def test_after_combat_the_text_is_refreshed_too():
    lua, g, ns = load()
    g.incombat = True
    g.state.xp = 500
    ns.ApplyLayout()  # e.g. the bar moved mid-fight: queued
    assert ns.text.text != "50.00%"
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert ns.text.text == "50.00%"


def test_one_failing_combat_job_doesnt_drop_the_rest():
    lua, g, ns = load()
    ui = ns.ForgeUI
    g.incombat = True
    lua.execute("function boom() error('boom') end; function ok() done = true end; function geterrorhandler() return function() end end")
    ui.OutOfCombat("a", g.boom)
    ui.OutOfCombat("b", g.ok)
    ui.OutOfCombat("b", g.ok)  # same key: runs once
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert g.done is True


def test_switching_profile_hands_the_old_bar_back():
    lua, g, ns = load()
    lua.execute('MyBar = newframe("MyBar"); MyBar.regions = { newframe() }; mouseover = MyBar')
    g.SlashCmdList.FORGEXP("frame")
    assert g.MyBar.regions[1].alpha == 0
    g.SlashCmdList.FORGEXP("reset")
    assert g.MyBar.regions[1].alpha == 1 and ns.frame.parent.name == "MainMenuExpBar"


def test_follows_the_bar_when_it_hides():
    lua, g, ns = load()
    g.MainMenuExpBar.Hide(g.MainMenuExpBar)
    assert not ns.frame.shown
    g.MainMenuExpBar.Show(g.MainMenuExpBar)
    assert ns.frame.shown


def test_newer_status_bar_container_wins_and_keeps_edit_mode_highlight():
    lua, g, ns = load(extra="""
      MainStatusTrackingBarContainer = newframe("MainStatusTrackingBarContainer")
      local c = MainStatusTrackingBarContainer
      c.Selection = newframe(); c.bar = newframe(); c.children = { c.Selection, c.bar }
    """)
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
    assert new_globals("ForgeXP", XP_API) == {"ForgeXPFrame", "SLASH_FORGEXP1"}


def test_every_addon_checks_clean_and_zips_as_one_folder():
    found = addons.discover(ROOT)
    assert {"ForgeXP", "ForgeMinimap", "ForgeChatWheel"} <= {a.name for a in found}
    for a in found:
        assert addons.check(a, ROOT) == []
        names = zipfile.ZipFile(io.BytesIO(addons.build_zip(a, ROOT))).namelist()
        want = [f"{a.name}/{a.name}.toc"] + [f"{a.name}/{f.replace(chr(92), '/')}" for f in a.files]
        if (ROOT / a.name / "Bindings.xml").is_file():
            want.append(f"{a.name}/Bindings.xml")
        want += [f"{a.name}/Art/{p.name}" for p in addons.art_files(a, ROOT)]
        assert names == want
        assert all(n.startswith(a.name + "/") for n in names)


@pytest.mark.parametrize("name", [a.name for a in addons.discover(ROOT)])
def test_rules_from_the_field(name):
    """Lessons from ForgeXP, checked for every addon (see addons/README.md)."""
    a = addons.get(name, ROOT)
    assert a.files[:2] == ["Libs\\ForgeDB.lua", "Libs\\ForgeUI.lua"], "load the shared libs first"
    src = (ROOT / name / f"{name}.lua").read_text()
    defaults = src[src.find("local DEFAULTS"):].split("\n}", 1)[0]
    assert not re.search(r"\br\s*=\s*[\d.]+\s*,\s*g\s*=", defaults), "colours are constants, not saved settings (ForgeDB saves defaults)"
    assert not re.search(r"\{\s*\{", defaults), "no lists of tables in DEFAULTS: ForgeDB merges them back after a delete (#17)"


def test_wrong_interface_is_rejected(tmp_path):
    (tmp_path / "Bad").mkdir()
    (tmp_path / "Bad" / "Bad.toc").write_text("## Interface: 11507\n## Version: 1.0\nBad.lua\n")
    a = addons.discover(tmp_path)[0]
    problems = addons.check(a, tmp_path)
    assert any("16001" in p for p in problems) and any("Bad.lua" in p for p in problems)


def test_download_routes(client):
    idx = client.get("/addons/index.json").json()
    xp = next(a for a in idx if a["name"] == "ForgeXP")
    assert xp["zip"] == "/addons/ForgeXP.zip" and xp["version"] == addons.get("ForgeXP", ROOT).version
    r = client.get("/addons/ForgeXP.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert addons.get("ForgeXP", ROOT).zip_name in r.headers["content-disposition"]
    ps = client.get("/addons/install.ps1").text
    assert "__WOWFORGE__" not in ps and "/addons/index.json" in ps
    assert client.get("/addons/Nope.zip").status_code == 404
    assert "/addons/install.bat" in client.get("/addons").text


def test_double_click_installer(client):
    r = client.get("/addons/install.bat")
    assert r.status_code == 200
    assert 'filename="WoWForge-addons.bat"' in r.headers["content-disposition"]
    bat = r.text
    assert "__WOWFORGE__" not in bat
    assert 'irm http://testserver/addons/install.ps1 | iex' in bat
    assert "-ExecutionPolicy Bypass" in bat and "pause" in bat
    assert all(line.endswith("\r") for line in bat.split("\n")[:-1])  # CRLF for cmd.exe


def test_preview_installer_is_named_for_its_port(client):
    r = client.get("http://testserver:18219/addons/install.bat")
    assert 'filename="WoWForge-addons-18219.bat"' in r.headers["content-disposition"]
    assert "http://testserver:18219/addons/install.ps1" in r.text
    assert "ForgeXP" in client.get("/addons").text

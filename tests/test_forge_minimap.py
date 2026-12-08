"""ForgeMinimap against the shared WoW stub: hidden until toggled, whatever the client does."""
import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("lupa.lua51")
from wowstub import ROOT, load_addon, new_globals  # noqa: E402

MAP_API = r"""
MinimapCluster = newframe("MinimapCluster")
Minimap = newframe("Minimap")
Minimap.parent = UIParent  -- on WoW Forever 1.60.1 the map is NOT inside MinimapCluster (#25)
-- Blizzard's own, as its "Toggle Minimap" keybind calls it.
function ToggleMinimap()
  if Minimap:IsShown() then MinimapCluster:Hide(); Minimap:Hide()
  else MinimapCluster:Show(); Minimap:Show() end
end
"""


def load(saved_account=None, saved_char=None, extra=""):
    saved = {}
    if saved_account is not None:
        saved["ForgeMinimapDB"] = saved_account
    if saved_char is not None:
        saved["ForgeMinimapCharDB"] = saved_char
    return load_addon("ForgeMinimap", extra=MAP_API + extra, saved=saved)


def fmm(g, cmd=""):
    g.SlashCmdList.FORGEMINIMAP(cmd)


def test_hidden_from_login():
    lua, g, ns = load()
    assert not g.MinimapCluster.shown
    assert not g.Minimap.shown  # the map itself too, not just its container (#25)


def test_map_shown_on_its_own_is_hidden_again():
    lua, g, ns = load()
    g.Minimap.Show(g.Minimap)  # e.g. a fader showing Minimap directly
    assert not g.Minimap.shown


def test_map_moved_out_of_the_hidden_cluster_is_hidden_again():
    lua, g, ns = load()
    g.Minimap.shown = True            # shown without an OnShow we could see
    g.Minimap.SetParent(g.Minimap, g.UIParent)
    assert not g.Minimap.shown


@pytest.mark.parametrize("event", ["GOSSIP_CLOSED", "QUEST_FINISHED", "MERCHANT_CLOSED",
                                   "PLAYER_INTERACTION_MANAGER_FRAME_HIDE"])
def test_npc_interaction_rechecks_now_and_a_moment_later(event):
    lua, g, ns = load()
    g.MinimapCluster.shown = True     # popped back by something we didn't see
    g.fire(event)
    assert not g.MinimapCluster.shown
    g.MinimapCluster.shown = True     # a fader that acts a beat after the event
    g.runtimers()
    assert not g.MinimapCluster.shown


def test_npc_interaction_leaves_a_shown_minimap_alone():
    lua, g, ns = load()
    fmm(g, "show")
    g.fire("GOSSIP_CLOSED")
    g.runtimers()
    assert g.MinimapCluster.shown and g.Minimap.shown


def test_debug_names_who_showed_it():
    lua, g, ns = load()
    fmm(g, "debug")
    g.MinimapCluster.Show(g.MinimapCluster)
    out = "\n".join(g.printed.values())
    assert "MinimapCluster was shown" in out and "Fader.lua:42" in out
    fmm(g, "debug")
    n = len(g.printed)  # the "debug off" line
    g.MinimapCluster.Show(g.MinimapCluster)
    assert len(g.printed) == n and not g.MinimapCluster.shown


def test_stays_hidden_whatever_calls_show():
    lua, g, ns = load()
    g.MinimapCluster.Show(g.MinimapCluster)        # zoning, cinematic end, another addon
    assert not g.MinimapCluster.shown
    g.fire("PLAYER_ENTERING_WORLD", False, False)  # loading screen
    assert not g.MinimapCluster.shown


def test_toggle_shows_it_and_it_stays_shown_until_toggled_again():
    lua, g, ns = load()
    fmm(g)
    assert g.MinimapCluster.shown
    g.fire("PLAYER_ENTERING_WORLD", False, False)
    assert g.MinimapCluster.shown
    fmm(g, "toggle")
    assert not g.MinimapCluster.shown
    fmm(g, "show")
    fmm(g, "show")
    assert g.MinimapCluster.shown
    fmm(g, "hide")
    assert not g.MinimapCluster.shown


def test_reload_starts_hidden_again():
    lua, g, ns = load()
    fmm(g, "show")
    saved = lua.eval("ForgeMinimapDB")
    assert saved.profile.startHidden is True
    lua2, g2, _ = load(saved_account="{ profile = { startHidden = true } }")
    assert not g2.MinimapCluster.shown


def test_start_shown_setting():
    lua, g, ns = load()
    fmm(g, "start shown")
    assert g.ForgeMinimapDB.profile.startHidden is False
    lua2, g2, _ = load(saved_account="{ profile = { startHidden = false } }")
    assert g2.MinimapCluster.shown


def test_per_character_start_keeps_account_untouched():
    lua, g, ns = load()
    fmm(g, "char")
    fmm(g, "start shown")
    assert g.ForgeMinimapCharDB.profile.startHidden is False
    assert g.ForgeMinimapDB.profile.startHidden is True
    lua2, g2, _ = load(saved_account="{ profile = { startHidden = true } }",
                       saved_char="{ useCharacter = true, profile = { startHidden = false } }")
    assert g2.MinimapCluster.shown


def test_keybind_calls_the_toggle():
    binding = ET.parse(ROOT / "ForgeMinimap" / "Bindings.xml").getroot().find("Binding")
    assert binding.get("name") == "FORGEMINIMAP_TOGGLE" and binding.get("category") == "ADDONS"
    assert binding.get("header") is None  # showed as a raw "HEADER_FORGEMINI..." row in game
    lua, g, ns = load()
    lua.execute(binding.text)  # what WoW runs on the key press
    assert g.MinimapCluster.shown
    assert g.BINDING_NAME_FORGEMINIMAP_TOGGLE


def test_blizzards_own_toggle_drives_it():
    lua, g, ns = load()
    g.ToggleMinimap()
    assert g.MinimapCluster.shown and g.Minimap.shown
    g.fire("GOSSIP_CLOSED")
    g.runtimers()
    assert g.Minimap.shown  # stays, it was asked for
    g.ToggleMinimap()
    assert not g.MinimapCluster.shown and not g.Minimap.shown
    g.Minimap.Show(g.Minimap)
    assert not g.Minimap.shown


def test_no_blizzard_toggle_is_fine():
    lua, g, ns = load(extra="ToggleMinimap = nil")
    assert not ns.followsBlizzard and not g.Minimap.shown


def test_unprotected_minimap_toggles_in_combat():
    lua, g, ns = load()
    g.incombat = True
    fmm(g)
    assert g.MinimapCluster.shown


def test_protected_minimap_waits_for_combat_to_end():
    lua, g, ns = load(extra="function MinimapCluster:IsProtected() return true end")
    g.incombat = True
    fmm(g, "show")
    assert not g.MinimapCluster.shown
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert g.MinimapCluster.shown


def test_frame_command_moves_to_the_hovered_frame_and_releases_the_old_one():
    lua, g, ns = load()
    lua.execute("mouseover = Minimap")
    fmm(g, "frame")
    assert ns.db.profile.anchor == "Minimap"
    assert g.MinimapCluster.shown and not g.Minimap.shown
    g.MinimapCluster.Hide(g.MinimapCluster)
    g.MinimapCluster.Show(g.MinimapCluster)
    assert g.MinimapCluster.shown  # no longer kept hidden
    fmm(g, "frame auto")
    assert ns.db.profile.anchor is None and not g.MinimapCluster.shown and not g.Minimap.shown
    lua.execute("mouseover = nil")
    fmm(g, "frame")
    assert "hover it" in g.printed[len(g.printed)]


def test_switching_profile_releases_a_picked_frame():
    lua, g, ns = load()
    lua.execute("mouseover = Minimap")
    fmm(g, "frame")
    assert not g.Minimap.shown
    assert g.MinimapCluster.shown  # the cluster was handed back
    fmm(g, "reset")  # anchor back to default: both kept hidden again
    assert not g.Minimap.shown and not g.MinimapCluster.shown


def test_new_client_mouse_api():
    lua, g, ns = load(extra="function GetMouseFoci() return { Minimap } end")
    fmm(g, "frame")
    assert ns.db.profile.anchor == "Minimap"


def test_falls_back_to_the_bare_minimap():
    lua, g, ns = load(extra="MinimapCluster = nil")
    assert not g.Minimap.shown


def test_no_stray_globals():
    assert new_globals("ForgeMinimap", MAP_API) == {
        "SLASH_FORGEMINIMAP1", "BINDING_NAME_FORGEMINIMAP_TOGGLE"}

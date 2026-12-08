"""ForgeChatWheel against the shared WoW stub: rings, lines, channels, keys and in-game edits."""
import xml.etree.ElementTree as ET

import pytest

pytest.importorskip("lupa.lua51")
from wowstub import ROOT, load_addon, new_globals  # noqa: E402

CHAT_API = r"""
sent, emotes, overrides, opened = {}, {}, {}, {}
group = { party = false, raid = false, instance = false, pvp = false }
target = nil
LE_PARTY_CATEGORY_INSTANCE = 2
echo = true  -- the server sends our line back as CHAT_MSG_*; false = WoW dropped it
function SendChatMessage(text, chan)
  sent[#sent + 1] = { text = text, chan = chan }
  if echo then fire("CHAT_MSG_" .. chan, text, "Me") end
end
function DoEmote(token) emotes[#emotes + 1] = token end
function IsInGroup(cat)
  if cat == LE_PARTY_CATEGORY_INSTANCE then return group.instance end
  return group.party or group.raid or group.instance
end
function IsInRaid() return group.raid end
function IsInInstance() if group.pvp then return true, "pvp" end return false, "none" end
function UnitExists(u) return u == "target" and target ~= nil end
function UnitName(u) return target end
function SetOverrideBindingClick(owner, prio, key, button, action)
  if incombat then error("blocked in combat") end
  overrides[key] = action
end
function ClearOverrideBindings() if incombat then error("blocked in combat") end overrides = {} end
function ChatFrame_OpenChat(text) opened[#opened + 1] = text end
cursor = { 400, 300 }
function GetCursorPosition() return cursor[1], cursor[2] end
UISpecialFrames = {}
"""


def load(saved_account=None, saved_char=None):
    saved = {}
    if saved_account is not None:
        saved["ForgeChatWheelDB"] = saved_account
    if saved_char is not None:
        saved["ForgeChatWheelCharDB"] = saved_char
    return load_addon("ForgeChatWheel", extra=CHAT_API, saved=saved)


def fcw(g, cmd=""):
    g.SlashCmdList.FORGECHATWHEEL(cmd)


def click(slot, button="LeftButton"):
    slot.scripts.OnClick(slot, button)


def last_sent(g):
    return g.sent[len(g.sent)]


def ring_index(ns, name):
    rings = ns.Rings()
    return next(i for i in range(1, len(rings) + 1) if rings[i].name == name)


def test_pick_a_greeting_says_it_with_the_targets_name_and_waves():
    lua, g, ns = load()
    g.target = "Anduin"
    fcw(g)
    assert ns.wheel.shown
    click(ns.slots[ring_index(ns, "Greetings")])
    click(ns.slots[1])
    assert dict(last_sent(g)) == {"text": "Well met, Anduin!", "chan": "SAY"}
    assert g.emotes[1] == "WAVE"
    assert not ns.wheel.shown


def test_no_target_says_friend():
    lua, g, ns = load()
    ns.Say(lua.eval('{ text = "Well met, %t!" }'))
    assert last_sent(g).text == "Well met, friend!"


@pytest.mark.parametrize("state,chan", [
    ({}, "SAY"),
    ({"party": True}, "PARTY"),
    ({"raid": True}, "RAID"),
    ({"instance": True}, "INSTANCE_CHAT"),
    ({"pvp": True}, "BATTLEGROUND"),
])
def test_channel_follows_the_group(state, chan):
    lua, g, ns = load()
    for k, v in state.items():
        g.group[k] = v
    assert ns.Channel() == chan


def test_a_rally_yells_even_in_a_party():
    lua, g, ns = load()
    g.group.party = True
    fcw(g)
    click(ns.slots[ring_index(ns, "Rallies")])
    click(ns.slots[1])
    assert dict(last_sent(g)) == {"text": "For the Alliance!", "chan": "YELL"}


def test_fixed_channel_setting():
    lua, g, ns = load()
    g.group.party = True
    fcw(g, "channel say")
    assert ns.Channel() == "SAY"
    fcw(g, "channel nonsense")  # ignored, prints help
    assert ns.db.profile.channel == "say"


def test_talk_opens_chat_on_the_group_channel():
    lua, g, ns = load()
    g.group.party = True
    fcw(g)
    click(ns.slots[ring_index(ns, "Talk...")])
    assert g.opened[1] == "/p "
    assert len(g.sent) == 0 and not ns.wheel.shown


def test_keys_drive_the_wheel_and_are_released_on_close():
    lua, g, ns = load()
    fcw(g)
    o = g.overrides
    assert o.RIGHT == "NEXT" and o.ENTER == "PICK" and o.ESCAPE == "BACK" and o["3"] == "3"
    assert o.PADDRIGHT == "NEXT" and o.PAD1 == "PICK"
    key = lambda a: g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, a)  # what a click binding does
    key("NEXT"); key("PREV"); key("PICK")       # into ring 1 (Greetings)
    assert ns.center.label.text.startswith("Greetings")
    key("BACK")                                   # back to the top, ring 1 still selected
    assert ns.wheel.shown and ns.center.label.text.startswith("Chat wheel")
    key("2"); key("1")                            # Farewells, first line
    assert last_sent(g).text.startswith("Safe travels")
    assert not ns.wheel.shown and len(g.overrides) == 0


def test_prev_wraps_around():
    lua, g, ns = load()
    fcw(g)
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "PREV")
    n = len(ns.Rings())
    assert ns.slots[n].label.color[1] == pytest.approx(1.0)  # gold highlight on the last ring
    assert ns.slots[1].label.color[3] == pytest.approx(1.0)  # white, not selected


def test_right_click_and_centre_go_back():
    lua, g, ns = load()
    fcw(g)
    click(ns.slots[1])
    click(ns.slots[2], "RightButton")
    assert ns.center.label.text.startswith("Chat wheel")
    click(ns.center)
    assert not ns.wheel.shown


def test_in_combat_the_wheel_opens_without_key_overrides():
    lua, g, ns = load()
    g.incombat = True
    fcw(g)
    assert ns.wheel.shown and len(g.overrides) == 0
    click(ns.slots[1]); click(ns.slots[1])        # mouse / touch still works
    assert len(g.sent) == 1
    g.incombat = False
    fcw(g)
    g.fire("PLAYER_REGEN_DISABLED")               # combat starts while open: drop the keys
    assert len(g.overrides) == 0 and ns.wheel.shown
    g.fire("PLAYER_REGEN_ENABLED")
    assert g.overrides.ENTER == "PICK"


def test_closed_mid_fight_leaves_no_keys_behind():
    lua, g, ns = load()
    fcw(g)
    g.overrides.ENTER = "PICK"                    # say the clear at combat start was refused
    g.incombat = True
    fcw(g)                                        # closed in combat: can't unbind yet
    assert g.overrides.ENTER == "PICK"
    g.incombat = False
    g.fire("PLAYER_REGEN_ENABLED")
    assert len(g.overrides) == 0


def test_key_down_and_up_act_once():
    lua, g, ns = load()
    keys = g.ForgeChatWheelKeys
    fcw(g)
    keys.scripts.OnClick(keys, "NEXT", True)      # newer clients: down...
    keys.scripts.OnClick(keys, "NEXT", False)     # ...then up
    assert ns.slots[2].label.color[3] == pytest.approx(0.0)  # moved one step, not two
    lua2, g2, ns2 = load()
    k2 = g2.ForgeChatWheelKeys
    fcw(g2)
    k2.scripts.OnClick(k2, "NEXT")                # older clients: up only, no down flag
    assert ns2.slots[2].label.color[3] == pytest.approx(0.0)


def test_deleting_the_open_ring_doesnt_break_the_wheel():
    lua, g, ns = load()
    fcw(g)
    click(ns.slots[3])
    fcw(g, "delring 3")
    assert ns.wheel.shown and ns.center.label.text.startswith("Chat wheel")


@pytest.mark.parametrize("cmd,text,emote", [
    ("add 1 and/or so", "and/or so", None),
    ("add 1 Well met /wave", "Well met", "WAVE"),
    ("add 1 /bow", None, "BOW"),
])
def test_add_parses_emotes_only_after_a_space(cmd, text, emote):
    lua, g, ns = load()
    fcw(g, cmd)
    lines = ns.Rings()[1].lines
    line = lines[len(lines)]
    assert line.text == text and line.emote == emote


def test_ring_number_needs_a_space():
    lua, g, ns = load()
    fcw(g, "add 1text")
    assert g.ForgeChatWheelDB.profile.rings is False


def test_escape_closes_via_special_frames():
    lua, g, ns = load()
    assert "ForgeChatWheelFrame" in list(g.UISpecialFrames.values())


def test_add_del_and_rename_edit_a_saved_copy():
    lua, g, ns = load()
    assert g.ForgeChatWheelDB.profile.rings is False
    fcw(g, "add 1 Oi, %t! /wave")
    fcw(g, "add 1 !Charge!")
    r = g.ForgeChatWheelDB.profile.rings[1]
    n = len(r.lines)
    assert r.lines[n - 1].text == "Oi, %t!" and r.lines[n - 1].emote == "WAVE"
    assert r.lines[n].text == "Charge!" and r.lines[n].chan == "YELL"
    assert len(ns.LINES[1].lines) == n - 2  # Lines.lua itself untouched
    fcw(g, "del 1 1")
    assert r.lines[1].text != "Well met, %t!"
    fcw(g, "name 1 Hellos")
    assert ns.Rings()[1].name == "Hellos"
    fcw(g, "defaults")
    assert ns.Rings()[1].name == "Greetings"


def test_saved_lines_win_and_no_defaults_leak_in():
    """ForgeDB fills defaults into saved tables, so the lines must never be in DEFAULTS."""
    lua, g, ns = load(saved_account="{ profile = { rings = { { name = 'Mine', lines = { { text = 'Hi' } } } } } }")
    assert len(ns.Rings()) == 1 and len(ns.Rings()[1].lines) == 1


def test_rings_and_lines_cap_at_eight():
    lua, g, ns = load()
    for i in range(10):
        fcw(g, f"add 6 line {i}")
    assert len(ns.Rings()[6].lines) == 8
    for i in range(10):
        fcw(g, f"newring R{i}")
    assert len(ns.Rings()) == 8
    assert "full" in g.printed[len(g.printed)]


def test_built_in_lines_fit_the_wheel():
    lua, g, ns = load()
    rings = ns.LINES
    assert 1 <= len(rings) <= 8
    for i in range(1, len(rings) + 1):
        r = rings[i]
        assert r.name
        if not r.talk:
            assert 1 <= len(r.lines) <= 8
            for j in range(1, len(r.lines) + 1):
                assert r.lines[j].text or r.lines[j].emote


def test_settings_account_wide_and_per_character():
    lua, g, ns = load()
    fcw(g, "at center")
    assert g.ForgeChatWheelDB.profile.at == "center"
    fcw(g, "char")
    fcw(g, "add 1 Only me")
    mine = g.ForgeChatWheelCharDB.profile.rings[1].lines
    assert mine[len(mine)].text == "Only me"
    assert g.ForgeChatWheelDB.profile.rings is False
    fcw(g, "account")
    theirs = ns.Rings()[1].lines
    assert theirs[len(theirs)].text != "Only me"


def test_keybind_toggles_the_wheel():
    binding = ET.parse(ROOT / "ForgeChatWheel" / "Bindings.xml").getroot().find("Binding")
    assert binding.get("name") == "FORGECHATWHEEL_TOGGLE" and binding.get("category") == "ADDONS"
    assert binding.get("header") is None
    lua, g, ns = load()
    lua.execute(binding.text)
    assert ns.wheel.shown
    lua.execute(binding.text)
    assert not ns.wheel.shown
    assert g.BINDING_NAME_FORGECHATWHEEL_TOGGLE


def test_no_stray_globals():
    assert new_globals("ForgeChatWheel", CHAT_API) == {
        "ForgeChatWheelFrame", "ForgeChatWheelKeys", "SLASH_FORGECHATWHEEL1",
        "BINDING_NAME_FORGECHATWHEEL_TOGGLE", "ForgeChatWheelEditor",
    }


def test_a_dropped_line_lands_in_the_chat_box():
    """#17 in game: emotes went out, /s lines didn't, and WoW said nothing."""
    lua, g, ns = load()
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    assert len(g.opened) == 0          # it tried to say it first
    g.runtimers()                      # no echo within 1.5s
    assert g.opened[1] == "/s Good to see a friendly face out here."
    assert any("press Enter" in line for line in g.printed.values())


def test_an_echoed_line_doesnt_open_the_chat_box():
    lua, g, ns = load()
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    g.runtimers()
    assert len(g.sent) == 1 and len(g.opened) == 0


def test_blocked_action_falls_back_straight_away():
    lua, g, ns = load()
    g.echo = False
    g.group.party = True
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    g.fire("ADDON_ACTION_BLOCKED", "ForgeChatWheel", "SendChatMessage()")
    assert g.opened[1] == "/p Good to see a friendly face out here."
    g.runtimers()
    assert len(g.opened) == 1          # not twice


def test_send_chat_skips_the_try():
    lua, g, ns = load()
    fcw(g, "send chat")
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    assert len(g.sent) == 0 and g.opened[1].startswith("/s Good to see")


def test_right_stick_points_at_a_slot():
    lua, g, ns = load()
    f = g.ForgeChatWheelFrame
    fcw(g)
    n = len(ns.Rings())                                   # 7 rings, clockwise from the top
    f.scripts.OnGamePadStick(f, "Right", 0.0, 1.0, 1.0)   # up
    assert ns.slots[1].bg.color[3] == pytest.approx(0.87)  # selected = Alliance blue
    f.scripts.OnGamePadStick(f, "Right", 1.0, 0.0, 1.0)   # right
    assert ns.slots[3].bg.color[3] == pytest.approx(0.87)
    f.scripts.OnGamePadStick(f, "Right", 0.0, -0.4, 0.4)  # half pushed: ignored
    assert ns.slots[3].bg.color[3] == pytest.approx(0.87)
    f.scripts.OnGamePadStick(f, "Left", 0.0, -1.0, 1.0)   # the movement stick: ignored
    assert ns.slots[3].bg.color[3] == pytest.approx(0.87)
    f.scripts.OnGamePadStick(f, "Right", 0.0, -1.0, 1.0)  # down: between 4 and 5 of 7, rounds to 5
    assert ns.slots[5].bg.color[3] == pytest.approx(0.87)
    assert n == 7
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, g.overrides.PADRSTICK)  # R3 picks
    assert ns.center.label.text.startswith("Taunts")  # slot 5


def test_moving_the_cursor_points_too():
    lua, g, ns = load()
    f = g.ForgeChatWheelFrame
    lua.execute("function ForgeChatWheelFrame:GetCenter() return 400, 300 end")
    fcw(g)
    f.scripts.OnUpdate(f)                                  # opened, not moved: nothing changes
    assert ns.slots[1].bg.color[3] == pytest.approx(0.87)
    g.cursor[1], g.cursor[2] = 410, 290                    # a wobble inside the dead zone
    f.scripts.OnUpdate(f)
    assert ns.slots[1].bg.color[3] == pytest.approx(0.87)
    g.cursor[1], g.cursor[2] = 520, 300                    # well to the right
    f.scripts.OnUpdate(f)
    assert ns.slots[3].bg.color[3] == pytest.approx(0.87)
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "NEXT")  # keys still work after
    f.scripts.OnUpdate(f)
    assert ns.slots[4].bg.color[3] == pytest.approx(0.87)


def stick(g, x, y):
    f = g.ForgeChatWheelFrame
    f.scripts.OnGamePadStick(f, "Right", x, y, (x * x + y * y) ** 0.5)


def test_stick_point_and_let_go_picks():
    """Brandon: leave the stick on a slot, let go, and that's the pick (no A press)."""
    lua, g, ns = load()
    fcw(g)
    stick(g, 1.0, 0.0)          # right: Thanks (slot 3 of 7)
    stick(g, 0.4, 0.0)          # easing off, not yet let go
    assert ns.center.label.text.startswith("Chat wheel")
    stick(g, 0.0, 0.0)          # let go: opens Thanks
    assert ns.center.label.text.startswith("Thanks")
    stick(g, 0.0, 1.0)          # up: the first line
    stick(g, 0.0, 0.0)
    assert last_sent(g).text.startswith("Thank you") and not ns.wheel.shown


def test_letting_go_without_pointing_does_nothing():
    lua, g, ns = load()
    fcw(g)
    stick(g, 0.3, 0.0)
    stick(g, 0.0, 0.0)
    assert ns.wheel.shown and ns.center.label.text.startswith("Chat wheel")


def test_the_highlight_wedge_swings_to_the_selection():
    import math
    lua, g, ns = load()
    fcw(g)
    w = ns.wedge
    assert w.texture.endswith("wedge7") and w.rotation == pytest.approx(0.0)
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "NEXT")
    assert w.rotation == pytest.approx(-2 * math.pi / 7)


def test_preview_shows_the_whole_line_and_its_channel():
    lua, g, ns = load()
    g.target = "Anduin"
    fcw(g)
    assert ns.preview.text == "Greetings: 6 lines"
    click(ns.slots[1])
    assert ns.preview.text.endswith("Well met, Anduin!  |cffaaaaaa/wave|r")
    assert "/s " in ns.preview.text


def test_art_ships_in_the_zip():
    import io, zipfile
    from wowforge.services import addons
    a = addons.get("ForgeChatWheel", ROOT)
    names = zipfile.ZipFile(io.BytesIO(addons.build_zip(a, ROOT))).namelist()
    assert {"ForgeChatWheel/Art/disc.tga", "ForgeChatWheel/Art/hub.tga", "ForgeChatWheel/Art/wedge8.tga"} <= set(names)


def test_wedge_art_points_up():
    """TGA rows run bottom to top; the wedge must light the top slot before rotation."""
    data = (ROOT / "ForgeChatWheel" / "Art" / "wedge4.tga").read_bytes()
    size = data[12] | data[13] << 8

    def alpha(x, row_from_bottom):
        return data[18 + 4 * (row_from_bottom * size + x) + 3]
    top, bottom = int(size * 0.85), int(size * 0.15)
    assert alpha(size // 2, top) > 100 and alpha(size // 2, bottom) == 0

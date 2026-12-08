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
-- This character. Neutral by default (no race/class lines in Lines.lua are for a Draenei
-- Shaman), so the wheel tests see the generic lines; the filtering tests change it.
myrace, myclass = "Draenei", "SHAMAN"
function UnitRace(u) return "Localized", myrace end
function UnitClass(u) return "Localized", myclass end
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


def lit(slot):
    """The selected slot is warm bronze, the others charcoal (never Alliance blue)."""
    return slot.bg.color[1] > 0.3


def last_sent(g):
    return g.sent[len(g.sent)]


def ring_index(ns, name):
    rings = ns.Rings()
    return next(i for i in range(1, len(rings) + 1) if rings[i].name == name)


def slot_for(ns, text):
    """The shown slot whose label is exactly `text` (slot 1 of a line ring is Random, then the favourites)."""
    for i in range(1, ns.MAX + 1):
        slot = ns.slots[i]
        if slot.shown and (slot.label.text == text or slot.label.text.endswith("|r " + text)):  # (yells say "Yell: ...")
            return slot
    raise AssertionError(f"no slot says {text!r}")


def saved_wheel(lines, ring_name="R"):
    """A saved ring of `lines` (Lua table source) as the only ring."""
    return "{ profile = { rings = { { name = '%s', lines = { %s } } } } }" % (ring_name, lines)


def favs(n, prefix="fav"):
    return ", ".join(f"{{ text = '{prefix}{i}', fav = true }}" for i in range(1, n + 1))


def test_pick_a_greeting_says_it_with_the_targets_name_and_waves():
    lua, g, ns = load()
    g.target = "Anduin"
    fcw(g)
    assert ns.wheel.shown
    click(ns.slots[ring_index(ns, "Greetings")])
    click(slot_for(ns, "Well met, Anduin!"))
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
    click(slot_for(ns, "For the Alliance!"))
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
    assert ns.center.label.text == "Greetings"
    key("BACK")                                   # back to the top, ring 1 still selected
    assert ns.wheel.shown and ns.center.label.text == ""
    key("2"); key("2")                            # Farewells, its first favourite (slot 1 is Random)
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
    assert ns.center.label.text == ""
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
    assert ns.wheel.shown and ns.center.label.text == ""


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
    built_in = len(ns.LINES[1].lines)
    fcw(g, "add 1 Oi, %t! /wave")
    fcw(g, "add 1 !Charge!")
    r = g.ForgeChatWheelDB.profile.rings[1]
    n = len(r.lines)
    assert n == built_in + 2
    assert r.lines[n - 1].text == "Oi, %t!" and r.lines[n - 1].emote == "WAVE"
    assert r.lines[n].text == "Charge!" and r.lines[n].chan == "YELL" and r.lines[n].fav is None  # not on the wheel
    assert len(ns.LINES[1].lines) == built_in  # Lines.lua itself untouched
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


def test_the_wheel_holds_eight_rings_and_a_ring_keeps_two_hundred_lines():
    lua, g, ns = load()
    assert not hasattr(ns, "MAX_LINES") or ns.MAX_LINES is None  # the old 14-line cap is gone
    for i in range(200 - len(ns.LINES[6].lines) + 5):
        fcw(g, f"add 6 line {i}")
    assert len(ns.Rings()[6].lines) == ns.LINE_LIMIT == 200
    assert "full" in g.printed[len(g.printed)]
    fcw(g, "newring Extra")  # the built-in wheel already has 8
    assert len(ns.Rings()) == 8
    assert "full" in g.printed[len(g.printed)]
    fcw(g, "delring 8")
    for i in range(10):
        fcw(g, f"newring R{i}")
    assert len(ns.Rings()) == 8


RACES = {"Human", "Dwarf", "NightElf", "Gnome", "Draenei", "Worgen", "Pandaren", "VoidElf", "LightforgedDraenei",
         "DarkIronDwarf", "KulTiran", "Mechagnome", "Dracthyr", "EarthenDwarf"}
CLASSES = {"WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "DEATHKNIGHT", "SHAMAN", "MAGE", "WARLOCK",
           "MONK", "DRUID", "DEMONHUNTER", "EVOKER"}


MY_RACES = ["Dwarf", "Gnome", "Human", "NightElf"]
MY_CLASSES = ["PALADIN", "MAGE", "WARLOCK", "WARRIOR", "HUNTER"]


def test_built_in_lines_are_big_lists_with_favourites():
    lua, g, ns = load()
    rings = ns.LINES
    assert len(rings) == 8
    for i in range(1, len(rings) + 1):
        r = rings[i]
        assert r.name and r.icon.startswith("Interface\\Icons\\")
        if r.talk:
            continue
        lines = [r.lines[j] for j in range(1, len(r.lines) + 1)]
        assert 24 <= len(lines) <= 30, r.name
        assert len({l.text for l in lines}) == len(lines), r.name  # no repeats
        for l in lines:
            assert l.text or l.emote
            for key, known in (("race", RACES), ("class", CLASSES)):
                if l[key] is not None:
                    assert l[key][1] and {l[key][k] for k in range(1, len(l[key]) + 1)} <= known, (r.name, l.text)
        for race in MY_RACES:
            assert sum(1 for l in lines if l.race and race in l.race.values()) >= 2, (r.name, race)
        for cls in MY_CLASSES:
            assert sum(1 for l in lines if l["class"] and cls in l["class"].values()) >= 1, (r.name, cls)
        generic = [l for l in lines if l.race is None and l["class"] is None]
        assert len(generic) >= 14 and sum(1 for l in generic if l.fav) == 7, r.name
        # Any one of Brandon's characters (and a stranger) sees 7-10 favourites and fits the wheel.
        for race, cls in [(r_, c_) for r_ in MY_RACES for c_ in MY_CLASSES] + [("Draenei", "SHAMAN")]:
            g.myrace, g.myclass = race, cls
            assert 7 <= len(ns.FavsFor(r)) <= 10, (r.name, race, cls)
            assert len(ns.LinesFor(r)) == 1 + len(ns.FavsFor(r)) <= ns.MAX
            assert len(ns.PoolFor(r)) >= 15


def test_alliance_flag_waving_is_rare():
    lua, g, ns = load()
    count = 0
    for i in range(1, len(ns.LINES) + 1):
        for j in range(1, len((ns.LINES[i].lines or {})) + 1):
            if "Alliance" in (ns.LINES[i].lines[j].text or ""):
                count += 1
    assert count <= 2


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
    n = len(ns.Rings())                                   # 8 rings, clockwise from the top
    f.scripts.OnGamePadStick(f, "Right", 0.0, 1.0, 1.0)   # up
    assert lit(ns.slots[1])                               # selected = warm bronze
    assert ns.slots[1].bg.color[3] < 0.2                  # ...and not Alliance blue
    f.scripts.OnGamePadStick(f, "Right", 1.0, 0.0, 1.0)   # right
    assert lit(ns.slots[3]) and not lit(ns.slots[1])
    f.scripts.OnGamePadStick(f, "Right", 0.0, -0.4, 0.4)  # half pushed: ignored
    assert lit(ns.slots[3])
    f.scripts.OnGamePadStick(f, "Left", 0.0, -1.0, 1.0)   # the movement stick: ignored
    assert lit(ns.slots[3])
    f.scripts.OnGamePadStick(f, "Right", 0.0, -1.0, 1.0)  # down: straight down is slot 5 of 8
    assert lit(ns.slots[5])
    assert n == 8
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, g.overrides.PADRSTICK)  # R3 picks
    assert ns.center.label.text.startswith("Taunts")  # slot 5


def test_moving_the_cursor_points_too():
    lua, g, ns = load()
    f = g.ForgeChatWheelFrame
    lua.execute("function ForgeChatWheelFrame:GetCenter() return 400, 300 end")
    fcw(g)
    f.scripts.OnUpdate(f)                                  # opened, not moved: nothing changes
    assert lit(ns.slots[1])
    g.cursor[1], g.cursor[2] = 410, 290                    # a wobble inside the dead zone
    f.scripts.OnUpdate(f)
    assert lit(ns.slots[1])
    g.cursor[1], g.cursor[2] = 520, 300                    # well to the right
    f.scripts.OnUpdate(f)
    assert lit(ns.slots[3])
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "NEXT")  # keys still work after
    f.scripts.OnUpdate(f)
    assert lit(ns.slots[4])


def stick(g, x, y):
    f = g.ForgeChatWheelFrame
    f.scripts.OnGamePadStick(f, "Right", x, y, (x * x + y * y) ** 0.5)


def test_stick_point_and_let_go_picks():
    """Brandon: leave the stick on a slot, let go, and that's the pick (no A press)."""
    lua, g, ns = load()
    fcw(g)
    stick(g, 1.0, 0.0)          # right: Thanks (slot 3 of 8)
    stick(g, 0.4, 0.0)          # easing off, not yet let go
    assert ns.center.label.text == ""
    stick(g, 0.0, 0.0)          # let go: opens Thanks
    assert ns.center.label.text == "Thanks"
    stick(g, 1.0, 1.0)          # up and right: slot 2 of 8, the first favourite (slot 1 is Random)
    stick(g, 0.0, 0.0)
    assert g.opened[len(g.opened)].startswith("/s Thank you") and not ns.wheel.shown  # stick: chat box, Enter sends


def test_letting_go_without_pointing_does_nothing():
    lua, g, ns = load()
    fcw(g)
    stick(g, 0.3, 0.0)
    stick(g, 0.0, 0.0)
    assert ns.wheel.shown and ns.center.label.text == ""


def test_the_highlight_wedge_swings_to_the_selection():
    import math
    lua, g, ns = load()
    fcw(g)
    w = ns.wedge
    assert w.texture.endswith("wedge8") and w.rotation == pytest.approx(0.0)
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "NEXT")
    assert w.rotation == pytest.approx(-2 * math.pi / 8)


def test_preview_shows_the_whole_line_and_its_channel():
    lua, g, ns = load()
    g.target = "Anduin"
    fcw(g)
    assert ns.preview.text == "Greetings: 15 lines"
    click(ns.slots[1])
    assert ns.preview.text == "Random: one of 15 lines"
    ns.Select(2)
    assert ns.preview.text.endswith("Well met, Anduin!  |cffaaaaaa/wave|r")
    assert "/s " in ns.preview.text


def test_art_ships_in_the_zip():
    import io, zipfile
    from wowforge.services import addons
    a = addons.get("ForgeChatWheel", ROOT)
    names = zipfile.ZipFile(io.BytesIO(addons.build_zip(a, ROOT))).namelist()
    assert {"ForgeChatWheel/Art/disc.tga", "ForgeChatWheel/Art/rim.tga", "ForgeChatWheel/Art/hub.tga"} <= set(names)
    assert {f"ForgeChatWheel/Art/wedge{n}.tga" for n in range(1, 13)} <= set(names)


def test_wedge_art_points_up():
    """TGA rows run bottom to top; the wedge must light the top slot before rotation."""
    data = (ROOT / "ForgeChatWheel" / "Art" / "wedge4.tga").read_bytes()
    size = data[12] | data[13] << 8

    def alpha(x, row_from_bottom):
        return data[18 + 4 * (row_from_bottom * size + x) + 3]
    top, bottom = int(size * 0.85), int(size * 0.15)
    assert alpha(size // 2, top) > 100 and alpha(size // 2, bottom) == 0


# ---------------------------------------------------------------- race / class lines

def texts(lines):
    return [lines[i].text for i in range(1, len(lines) + 1)]


def test_a_dwarf_paladin_sees_random_then_their_favourites_first_then_the_generic_ones():
    lua, g, ns = load()
    g.myrace, g.myclass = "Dwarf", "PALADIN"
    shown = ns.LinesFor(1)
    assert len(shown) == 1 + 2 + 7 and shown[1].random
    t = texts(shown)[1:]
    assert t[:2] == ["Well met, %t! Bless me beard, good to see ye.", "May the Light shine upon our meeting, %t."]
    assert t[2] == "Well met, %t!"                  # then the generic favourites, in their own order
    assert "Ishnu-alah, %t. Elune watch over you." not in t  # a Night Elf line
    assert "Greetings, %t! Please don't touch the gadgets." not in t
    assert "Pull up a stool, %t! The ale's on the house." not in t  # a Dwarf line, but not a favourite


def test_only_favourites_make_the_wheel_and_random_is_always_first():
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'a' }, { text = 'b', fav = true }, { text = 'c' }"))
    assert texts(ns.LinesFor(1)) == [None, "b"] and ns.LinesFor(1)[1].random
    fcw(g, "fav 1 1")
    fcw(g, "fav 1 2")
    assert texts(ns.LinesFor(1)) == [None, "a"]
    fcw(g, "fav 1 1")
    assert len(ns.LinesFor(1)) == 1                  # no favourites: Random alone is still a wheel
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[1].label.text == "Random" and not ns.slots[2].shown


def test_the_slot_cap_is_twelve_random_plus_eleven_favourites():
    lua, g, ns = load(saved_account=saved_wheel(favs(15)))
    assert ns.MAX == 12
    shown = ns.LinesFor(1)
    assert len(shown) == 12 and texts(shown)[1:] == [f"fav{i}" for i in range(1, 12)]
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[12].shown and ns.slots[12].label.text == "fav11"
    assert ns.wedge.texture.endswith("wedge12")


def test_my_race_and_class_favourites_come_before_generic_ones_within_the_cap():
    mine = ", ".join(f"{{ text = 'mine{i}', class = {{ 'MAGE' }}, fav = true }}" for i in range(1, 4))
    lua, g, ns = load(saved_account=saved_wheel("%s, %s" % (favs(15), mine)))
    g.myclass = "MAGE"
    assert texts(ns.LinesFor(1))[1:5] == ["mine1", "mine2", "mine3", "fav1"] and len(ns.LinesFor(1)) == 12


def test_unfiltered_lines_match_everyone_and_favourites_fill_the_wheel():
    lua, g, ns = load()
    g.myrace, g.myclass = "Pandaren", "MONK"         # nothing personal for them
    shown = ns.LinesFor(1)
    assert len(shown) == 8 and shown[1].random and texts(shown)[0] is None
    assert texts(shown)[1:3] == ["Well met, %t!", "Light be with you, %t."]
    assert all(shown[i].race is None and shown[i]["class"] is None and shown[i].fav for i in range(2, 9))


def test_race_and_class_must_both_fit_and_tokens_ignore_case():
    lua, g, ns = load(saved_account="""{ profile = { rings = { { name = 'R', lines = {
        { text = 'both', race = { 'Dwarf' }, class = { 'PALADIN' } },
        { text = 'race only', race = { 'dwarf', 'DarkIronDwarf' } },
        { text = 'class only', class = { 'MAGE', 'PALADIN' } },
        { text = 'all' },
        { text = 'empty filter', race = {} },
    } } } } }""")
    g.myrace, g.myclass = "DarkIronDwarf", "PALADIN"
    assert texts(ns.PoolFor(1)) == ["race only", "class only", "all", "empty filter"]
    g.myrace = "Dwarf"
    assert texts(ns.PoolFor(1)) == ["both", "race only", "class only", "all", "empty filter"]
    g.myrace, g.myclass = "Human", "WARRIOR"
    assert texts(ns.PoolFor(1)) == ["all", "empty filter"]


def test_the_wheel_uses_the_filtered_favourites_and_picks_the_right_one():
    lua, g, ns = load()
    g.myrace, g.myclass = "Gnome", "MAGE"
    fcw(g)
    click(ns.slots[ring_index(ns, "Farewells")])
    assert ns.slots[1].label.text == "Random"
    assert ns.slots[2].label.text == "Must dash, <target>! I left something on the workbench."  # race first
    assert ns.slots[3].label.text == "Off in a flash of arcane light. Farewell!"              # then class
    click(ns.slots[3])
    assert last_sent(g).text == "Off in a flash of arcane light. Farewell!"
    assert not ns.wheel.shown


def test_a_ring_with_only_other_peoples_lines_has_nothing_to_open():
    lua, g, ns = load(saved_account="{ profile = { rings = { { name = 'R', lines = { { text = 'x', class = { 'MAGE' }, fav = true } } } } } }")
    fcw(g)
    click(ns.slots[1])
    assert ns.center.label.text == ""  # still the top ring
    assert any("no lines yet" in line for line in g.printed.values())


# ---------------------------------------------------------------- Random

def draws(ns, ring, n):
    return [ns.RandomLine(ns.Rings()[ring]).text for _ in range(n)]


def test_random_draws_from_the_whole_filtered_list_never_twice_in_a_row():
    lua, g, ns = load()
    g.myrace, g.myclass = "Gnome", "MAGE"
    pool = texts(ns.PoolFor(1))
    assert len(pool) == 15 + 2 + 1
    got = draws(ns, 1, 600)
    assert set(got) == set(pool)                                  # favourites or not, all of them come up
    assert any(not l.fav for l in [ns.PoolFor(1)[i] for i in range(1, len(pool) + 1)] if l.text in got)
    assert all(a != b for a, b in zip(got, got[1:]))              # never the same line twice running
    assert "Ishnu-alah, %t. Elune watch over you." not in got     # filtered: not a Night Elf
    assert "Pull up a stool, %t! The ale's on the house." not in got


def test_random_with_one_line_just_repeats_it():
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'only' }"))
    assert draws(ns, 1, 5) == ["only"] * 5
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'x', class = { 'MAGE' } }"))
    assert ns.RandomLine(ns.Rings()[1]) is None


def test_picking_random_says_a_line_through_ns_say():
    lua, g, ns = load()
    g.group.party = True
    fcw(g)
    click(ns.slots[ring_index(ns, "Thanks")])
    assert ns.preview.text == "Random: one of 15 lines"
    click(ns.slots[1])
    assert not ns.wheel.shown and len(g.sent) == 1
    assert last_sent(g).chan == "PARTY"                           # the same channel logic as any line
    assert last_sent(g).text in [t.replace("%t", "friend") for t in texts(ns.PoolFor(3))]


def test_random_falls_back_to_the_chat_box_like_any_line():
    lua, g, ns = load()
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[1])
    g.runtimers()
    assert g.opened[1].startswith("/s ") and len(g.opened) == 1


def test_the_one_key_picks_random():
    lua, g, ns = load()
    fcw(g)
    key = lambda a: g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, a)
    key("1"); key("1")
    assert len(g.sent) == 1


def test_list_marks_filtered_lines():
    lua, g, ns = load()
    fcw(g, "list")
    out = "\n".join(str(v) for v in g.printed.values())
    assert "[Dwarf/DarkIronDwarf]" in out and "[PALADIN]" in out
    assert "1.1 Well met, %t! /wave" in out and "1.1 Well met, %t! /wave [" not in out
    assert "* 1.1 Well met, %t! /wave" in out and "* 1.3 Hail and well met" not in out and "1.3 Hail and well met" in out  # * marks favourites


def test_fcw_fav_toggles_a_line_on_and_off_the_wheel():
    lua, g, ns = load()
    n = len(ns.LinesFor(1))
    fcw(g, "fav 1 3")                                     # Hail and well met: not a favourite
    assert ns.Rings()[1].lines[3].fav is True and len(ns.LinesFor(1)) == n + 1
    assert "favourite" in g.printed[len(g.printed)] and "slots" in g.printed[len(g.printed)]
    assert ns.LINES[1].lines[3].fav is None               # Lines.lua untouched
    fcw(g, "fav 1 3")
    assert ns.Rings()[1].lines[3].fav is None and len(ns.LinesFor(1)) == n
    fcw(g, "fav 1 99")
    assert "usage" in g.printed[len(g.printed)]
    fcw(g, "fav 99 1")
    assert "usage" in g.printed[len(g.printed)]


def test_add_is_for_everyone_by_default():
    lua, g, ns = load()
    fcw(g, "add 1 Hello there")
    lines = ns.Rings()[1].lines
    assert lines[len(lines)].race is None and lines[len(lines)]["class"] is None


# ---------------------------------------------------------------- the look

def test_art_setting_defaults_to_blizzard_and_switches():
    lua, g, ns = load()
    assert ns.db.profile.art == "blizzard"
    fcw(g, "art forge")
    assert ns.db.profile.art == "forge"
    fcw(g, "art nonsense")
    assert ns.db.profile.art == "forge"
    fcw(g, "art blizzard")
    assert ns.db.profile.art == "blizzard"


def test_top_ring_slots_carry_the_blizzard_ring_and_their_icon():
    lua, g, ns = load()
    fcw(g)
    badge = ns.slots[1].badge
    assert badge.icon.texture == "Interface\\Icons\\INV_Letter_15" and badge.icon.shown
    assert badge.border.texture == "Interface\\Minimap\\MiniMap-TrackingBorder" and badge.border.shown
    assert ns.slots[2].badge.icon.texture != badge.icon.texture  # an icon per category
    assert ns.center.badge.icon.shown and ns.center.badge.border.shown
    click(ns.slots[1])                                            # inside a ring the slots are text
    assert not ns.slots[1].badge.icon.shown and not ns.slots[1].badge.border.shown
    assert ns.center.badge.icon.texture == "Interface\\Icons\\INV_Letter_15"  # the hub shows the ring's


def test_forge_art_hides_every_blizzard_texture():
    lua, g, ns = load()
    fcw(g, "art forge")
    fcw(g)
    for i in range(1, 9):
        assert not ns.slots[i].badge.icon.shown and not ns.slots[i].badge.border.shown
    assert not ns.center.badge.icon.shown
    assert ns.preview.text  # still works
    click(ns.slots[1])
    assert ns.slots[2].label.text == "Well met, <target>!"


def test_a_texture_the_client_cant_load_is_hidden_not_a_green_square():
    lua, g, ns = load()
    lua.execute('badtextures["Interface\\\\Icons\\\\INV_Letter_15"] = true; '
                'badtextures["Interface\\\\Minimap\\\\MiniMap-TrackingBorder"] = true')
    fcw(g)
    b1 = ns.slots[1].badge
    assert not b1.icon.shown and not b1.border.shown      # the failed icon takes its ring with it
    assert ns.slots[2].badge.icon.shown                    # others unaffected
    assert not ns.slots[2].badge.border.shown              # the ring path is bad everywhere
    assert ns.slots[1].label.text == "Greetings"          # the wheel still works


def test_selected_slot_colour_is_not_alliance_blue():
    src = (ROOT / "ForgeChatWheel" / "ForgeChatWheel.lua").read_text() + (ROOT / "ForgeChatWheel" / "Editor.lua").read_text()
    assert "BLUE" not in src and "0.44" not in src and "0.22, 0.32, 0.55" not in src


def test_the_art_is_warm_not_blue():
    data = (ROOT / "ForgeChatWheel" / "Art" / "disc.tga").read_bytes()
    size = data[12] | data[13] << 8
    b, gr, r, a = data[18 + 4 * (size * size // 2 + size // 4): 18 + 4 * (size * size // 2 + size // 4) + 4]
    assert a > 0 and b <= r + 4                            # (bgra) no blue tint in the glass
    wedge = (ROOT / "ForgeChatWheel" / "Art" / "wedge4.tga").read_bytes()
    wsize = wedge[12] | wedge[13] << 8
    px = 18 + 4 * (int(wsize * 0.85) * wsize + wsize // 2)
    wb, wg, wr, wa = wedge[px:px + 4]
    assert wa > 100 and wr > wb + 100                      # the highlight is gold


# ---------------------------------------------------------------- hub, help text, rings

def test_the_hub_has_no_words_at_the_top_and_just_the_ring_name_inside():
    lua, g, ns = load()
    fcw(g)
    assert ns.center.label.text == "" and "Chat wheel" not in ns.center.label.text
    assert ns.center.badge.icon.shown and ns.center.badge.icon.texture == "Interface\\Icons\\INV_Letter_15"
    ns.Select(2)                                              # the hub shows the selected category's icon
    assert ns.center.badge.icon.texture == "Interface\\Icons\\INV_Misc_Bag_10"
    click(ns.slots[2])
    assert ns.center.label.text == "Farewells"               # no "back"
    src = (ROOT / "ForgeChatWheel" / "ForgeChatWheel.lua").read_text()
    assert "Chat wheel" not in src.replace("-- ", "#")        # not in any string the wheel shows


def test_the_help_text_doesnt_advertise_a_or_b():
    lua, g, ns = load()
    assert ns.hint.text == ("Right stick: point and let go   |   Click or tap to pick   |   "
                            "Right-click: back   |   /fcw edit")
    assert " A " not in ns.hint.text and " B " not in ns.hint.text
    fcw(g)
    assert g.overrides.PAD1 == "PICK" and g.overrides.PAD2 == "BACK"         # the keys still work
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "BACK")
    assert not ns.wheel.shown
    lua, g, ns = load()
    ns.Say(lua.eval('{ text = "Hi" }'))
    g.echo = False
    ns.Say(lua.eval('{ text = "Hi" }'))
    g.runtimers()
    assert all("(or A)" not in str(v) and " A " not in str(v) for v in g.printed.values())


def test_the_category_ring_keeps_its_eight_slots():
    many = ", ".join("{ name = 'R%d', lines = { { text = 'x', fav = true } } }" % i for i in range(1, 11))
    lua, g, ns = load(saved_account="{ profile = { rings = { %s } } }" % many)
    fcw(g)
    assert ns.slots[8].shown and not ns.slots[9].shown
    assert ns.wedge.texture.endswith("wedge8")
    fcw(g, "newring Extra")
    assert "full" in g.printed[len(g.printed)] and "8 rings" in g.printed[len(g.printed)]


# ---------------------------------------------------------------- art files

def tga_header(path):
    data = path.read_bytes()
    assert data[2] == 2 and data[16] == 32                    # uncompressed 32-bit
    return data[12] | data[13] << 8, data[14] | data[15] << 8, data


def alpha_at(data, size, x, row_from_bottom):
    return data[18 + 4 * (row_from_bottom * size + x) + 3]


def rgb_at(data, size, x, row_from_bottom):
    b, g_, r, a = data[18 + 4 * (row_from_bottom * size + x): 18 + 4 * (row_from_bottom * size + x) + 4]
    return r, g_, b, a


ART_DIR = ROOT / "ForgeChatWheel" / "Art"


def test_art_files_are_the_stated_powers_of_two():
    sizes = {"disc": 256, "rim": 1024, "hub": 256, **{f"wedge{n}": 512 for n in range(1, 13)}}
    for name, size in sizes.items():
        w, h, data = tga_header(ART_DIR / f"{name}.tga")
        assert (w, h) == (size, size), name
        assert size & (size - 1) == 0
        assert len(data) == 18 + 4 * size * size
    assert sorted(p.stem for p in ART_DIR.glob("*.tga")) == sorted(sizes)  # nothing stray (wedge13...)


def test_the_rim_is_its_own_mostly_transparent_gold_ring():
    size, _, data = tga_header(ART_DIR / "rim.tga")
    mid = size // 2
    ring_row = mid + int(size / 2 * 0.95)                      # on the ring, straight up from the centre
    r, g_, b, a = rgb_at(data, size, mid, ring_row)
    assert a > 240 and r > 150 and r > b + 100                 # solid, warm gold/bronze
    assert alpha_at(data, size, mid, mid) == 0                 # the middle is empty...
    assert alpha_at(data, size, mid, mid + int(size / 2 * 0.5)) == 0  # ...and no ring at half radius
    opaque = sum(1 for y in range(0, size, 4) for x in range(0, size, 4) if alpha_at(data, size, x, y) > 0)
    assert opaque / (size // 4) ** 2 < 0.12                    # a thin ring, not a disc
    # antialiased: going outwards the alpha steps through intermediate values, over a couple of pixels
    col = [alpha_at(data, size, mid, y) for y in range(mid + int(size / 2 * 0.9), size)]
    steps = [a for a in col if 0 < a < 255]
    assert 1 <= len(steps) <= 4


def test_the_disc_is_only_the_fill_no_rings():
    size, _, data = tga_header(ART_DIR / "disc.tga")
    mid = size // 2
    inner = rgb_at(data, size, mid, mid + int(size / 2 * 0.35))    # where the old middle ring was
    near = rgb_at(data, size, mid, mid + int(size / 2 * 0.28))
    far = rgb_at(data, size, mid, mid + int(size / 2 * 0.42))
    for c in (inner, near, far):
        assert c[3] > 150 and c[0] < 60 and c[0] <= c[2] + 6       # dark charcoal, not gold, not blue
    assert abs(inner[0] - near[0]) < 4 and abs(inner[0] - far[0]) < 4
    assert alpha_at(data, size, mid, size - 1) == 0                # nothing out at the edge: the rim file owns it


def test_the_wheel_draws_the_rim_over_the_disc():
    lua, g, ns = load()
    fcw(g)
    textures = [f.texture for f in g.allframes.values() if isinstance(f.texture, str)]
    assert any(t.endswith("Art\\rim") for t in textures) and any(t.endswith("Art\\disc") for t in textures)


# ---------------------------------------------------------------- bigger, never overflowing

def test_the_wheel_is_about_twice_the_old_size():
    lua, g, ns = load()
    assert 1.8 * 440 <= ns.DISC <= 2.0 * 440 and 1.8 * 150 <= ns.RADIUS <= 2.0 * 150


def test_the_wheel_shrinks_to_fit_small_screens_and_scale_still_multiplies():
    lua, g, ns = load()
    total = ns.DISC + ns.BELOW
    g.UIParent.SetSize(g.UIParent, 2400, 1400)                 # plenty of room
    fcw(g)
    assert ns.wheel.scale == pytest.approx(1.0)
    ns.Close()
    fcw(g, "scale 0.6")
    fcw(g)
    assert ns.wheel.scale == pytest.approx(0.6)                # /fcw scale multiplies
    ns.Close()
    for h in (768, 1080):
        g.UIParent.SetSize(g.UIParent, 1920, h)
        fcw(g, "scale 2")
        fcw(g)
        assert ns.wheel.scale * total <= 0.9 * h + 1e-6        # wheel + preview + hint fit in 90%
        assert ns.wheel.scale * total >= 0.9 * h - 1e-6        # ...and it's still as big as that allows
        ns.Close()
    g.UIParent.SetSize(g.UIParent, 600, 3000)                  # a tall, narrow window: the width limits
    fcw(g, "scale 2")
    fcw(g)
    assert ns.wheel.scale * ns.DISC <= 0.9 * 600 + 1e-6


def ring_of(n_favs):
    return saved_wheel(favs(n_favs))


@pytest.mark.parametrize("n", range(1, 13))
def test_slots_never_overlap_on_any_ring_size(n):
    lua, g, ns = load(saved_account=ring_of(n - 1))
    fcw(g)
    click(ns.slots[1])
    shown = [ns.slots[i] for i in range(1, ns.MAX + 1) if ns.slots[i].shown]
    assert len(shown) == n
    for i, a in enumerate(shown):
        assert a.w <= ns.SlotWidth(n) + 1e-9 and a.h == ns.SLOT_H
        for b in shown[i + 1:]:
            dx = abs(a.point[4] - b.point[4])
            dy = abs(a.point[5] - b.point[5])
            assert dx >= a.w or dy >= a.h, (n, a.label.text, b.label.text)


def test_the_category_ring_slots_dont_overlap_either():
    lua, g, ns = load()
    fcw(g)
    shown = [ns.slots[i] for i in range(1, 9)]
    for i, a in enumerate(shown):
        for b in shown[i + 1:]:
            assert abs(a.point[4] - b.point[4]) >= a.w or abs(a.point[5] - b.point[5]) >= a.h


def test_slot_text_starts_big_and_keeps_the_fonts_outline():
    lua, g, ns = load()
    fcw(g)
    label = ns.slots[1].label
    assert label.font[2] == 20 and label.font[1] == "Fonts\\FRIZQT__.TTF"       # from GameFontNormal:GetFont()
    assert ns.preview.font[2] == 16


def test_long_slot_text_shrinks_to_fit_the_box():
    long_line = "Come on, ye overgrown spider. I've pickaxes bigger than you, and I've fought bigger."
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'Hi', fav = true }, { text = \"%s\", fav = true }, %s" % (long_line, favs(9))))
    fcw(g)
    click(ns.slots[1])
    short, long = ns.slots[2].label, ns.slots[3].label
    assert short.font[2] == 20                                   # short text: the big size
    assert 12 <= long.font[2] < 20                               # long text: stepped down
    assert long.font[2] in (18, 16, 14, 12)
    box_h = ns.SLOT_H - 8
    assert long.font[2] == 12 or long.GetStringHeight(long) <= box_h
    bigger = long.font[2] + 2                                    # one step up would not have fit
    if long.font[2] > 12:
        long.SetFont(long, "x", bigger, "")
        assert long.GetStringHeight(long) > box_h


def test_a_long_unbreakable_word_shrinks_until_it_fits_the_width():
    # 12 slots, so the boxes are narrow; "Extraordinary" is 13 characters = 6.5 x the font size wide.
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'Extraordinary', fav = true }, %s" % favs(10)))
    fcw(g)
    click(ns.slots[1])
    box_w = ns.SlotWidth(12) - 8
    assert 13 * 0.5 * 20 > box_w                                 # too wide at 20...
    label = ns.slots[2].label
    assert label.font[2] == 18 and 13 * 0.5 * 18 <= box_w        # ...so one step down
    assert ns.slots[3].label.font[2] == 20                       # short words keep the big size


def test_text_that_cannot_fit_stops_at_the_smallest_size_without_error():
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'Supercalifragilisticexpialidocious', fav = true }, %s" % favs(10)))
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[2].label.font[2] == 12


def test_missing_text_apis_dont_break_the_wheel():
    """An older client may lack GetFont / SetFont / GetStringHeight / GetStringWidth."""
    lua, g, ns = load()
    lua.execute("GameFontNormal = nil")
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[2].label.text.startswith("Well met")
    lua.execute("GameFontNormal = newframe('F'); GameFontNormal.GetFont = function() error('no') end")
    ns.Select(3)
    lua.execute("""
        local fs = ForgeChatWheelFrame:CreateFontString()
        for _, f in ipairs(allframes) do
          f.GetStringHeight = function() return nil end
          f.GetStringWidth = function() return nil end
          f.SetFont = function() error('nope') end
        end""")
    ns.Select(4)
    ns.Back()
    assert ns.wheel.shown


def test_a_stick_pick_of_a_say_line_goes_to_the_chat_box():
    """A stick release isn't a key press to WoW, and /s outdoors needs one (blocked popup, #17)."""
    lua, g, ns = load()
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into Greetings
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # Random
    assert len(g.sent) == 0 and g.opened[1].startswith("/s ")
    assert ns.via == "click"


def test_a_stick_pick_in_a_party_is_said_straight_away():
    lua, g, ns = load()
    g.group.party = True
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)
    assert last_sent(g).chan == "PARTY" and len(g.opened) == 0


def test_a_blocked_action_is_always_named():
    lua, g, ns = load()
    fcw(g)
    g.fire("ADDON_ACTION_FORBIDDEN", "ForgeChatWheel", "SendChatMessage()")
    assert any("WoW blocked SendChatMessage()" in line for line in g.printed.values())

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


WORLD = r"""
myname, zone, mysex = "Thorgrimsson", "Eastern Plaguelands Hold", 2   -- 12-letter name, a long zone
targetrace, targetclass, targetplayer = "Night Elf", "Rogue", true
function UnitName(u) if u == "player" then return myname end return target end
function UnitRace(u) if u == "target" then return targetrace, "NightElf" end return "Localized", myrace end
function UnitClass(u) if u == "target" then return targetclass, "ROGUE" end return "Localized", myclass end
function UnitSex(u) return mysex end
function UnitIsPlayer(u) return targetplayer end
function GetRealZoneText() return zone end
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
    """The last spoken message: a line's custom /e action (#29) follows it on EMOTE."""
    for i in range(len(g.sent), 0, -1):
        if g.sent[i].chan != "EMOTE":
            return g.sent[i]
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


FRIENDLY = ("Now that's a friendly face if ever I saw one. I've had my fill of Horde scouts and bandits today, "
            "friend, and you're a sight for sore eyes.")  # Greetings line 4, filled with no target


def test_pick_a_greeting_says_it_with_the_targets_name_and_waves():
    lua, g, ns = load()
    g.target = "Anduin"
    fcw(g)
    assert ns.wheel.shown
    click(ns.slots[ring_index(ns, "Greetings")])
    click(slot_for(ns, "Well met"))                       # the slot shows the label, the line says it all
    assert dict(last_sent(g)) == {
        "text": "Well met, Anduin! It's good to see a friendly face out here in these parts, "
                "and a finer thing still to see one that isn't pointing a blade at me.",
        "chan": "SAY"}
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
    click(slot_for(ns, "For the Alliance"))
    assert dict(last_sent(g)) == {
        "text": "For the Alliance! Let every Horde scout hear us coming and every friend of Stormwind take heart!",
        "chan": "YELL"}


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
    assert ns.slots[n].label.color[1] == pytest.approx(0.86)  # gold highlight on the last ring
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
    assert ns.slots[2].label.color[3] == pytest.approx(0.44)  # moved one step, not two
    lua2, g2, ns2 = load()
    k2 = g2.ForgeChatWheelKeys
    fcw(g2)
    k2.scripts.OnClick(k2, "NEXT")                # older clients: up only, no down flag
    assert ns2.slots[2].label.color[3] == pytest.approx(0.44)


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


def test_built_in_lines_are_big_lists_with_labels_variants_and_favourites():
    lua, g, ns = load()
    rings = ns.LINES
    assert len(rings) == 8
    known_keys = {r_.lower() for r_ in RACES} | {c_.lower() for c_ in CLASSES}
    for i in range(1, len(rings) + 1):
        r = rings[i]
        assert r.name and r.icon.startswith("Interface\\Icons\\")
        if r.talk:
            continue
        lines = [r.lines[j] for j in range(1, len(r.lines) + 1)]
        assert 24 <= len(lines) <= 30, r.name
        assert len({l.text for l in lines}) == len(lines), r.name  # no repeats
        assert len({l.label for l in lines}) == len(lines), r.name
        for l in lines:
            assert l.text or l.emote
            assert l.label and len(l.label) <= 24 and "%" not in l.label, (r.name, l.label)
            for key, known in (("race", RACES), ("class", CLASSES)):
                if l[key] is not None:
                    assert l[key][1] and {l[key][k] for k in range(1, len(l[key]) + 1)} <= known, (r.name, l.text)
            if l.variants is not None:
                for key, text in l.variants.items():
                    parts = key.lower().split()
                    assert 1 <= len(parts) <= 2 and set(parts) <= known_keys, (r.name, l.label, key)
                    assert text != l.text, (r.name, l.label, key)
        with_two = [l for l in lines if l.variants is not None and len(list(l.variants.keys())) >= 2]
        assert len(with_two) * 3 >= len(lines), (r.name, len(with_two))      # at least a third are personal
        assert 7 <= sum(1 for l in lines if l.fav) <= 10, r.name
        assert all(l.race is None and l["class"] is None for l in lines if l.fav), r.name
        # Brandon's races and classes (and the rest) all get personal wording somewhere on the ring.
        keys = {k.lower() for l in lines if l.variants is not None for k in l.variants.keys()}
        for race in MY_RACES:
            assert race.lower() in keys, (r.name, race)
        for cls in MY_CLASSES + ["ROGUE"]:
            assert cls.lower() in keys, (r.name, cls)
        # Any one of Brandon's characters (and a stranger) sees 7-10 favourites and fits the wheel.
        for race, cls in [(r_, c_) for r_ in MY_RACES for c_ in MY_CLASSES] + [("Draenei", "SHAMAN")]:
            g.myrace, g.myclass = race, cls
            assert 7 <= len(ns.FavsFor(r)) <= 10, (r.name, race, cls)
            assert len(ns.LinesFor(r)) == 1 + len(ns.FavsFor(r)) <= ns.MAX
            assert len(ns.PoolFor(r)) >= 24


def test_alliance_flag_waving_is_rare():
    lua, g, ns = load()
    count = 0  # (in the lines' own text; a variant may flag-wave for its race)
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
        "BINDING_NAME_FORGECHATWHEEL_TOGGLE", "BINDING_NAME_FORGECHATWHEEL_UNSTICK", "ForgeChatWheelEditor",
    }


def test_a_dropped_line_lands_in_the_chat_box():
    """#17 in game: emotes went out, /s lines didn't, and WoW said nothing."""
    lua, g, ns = load()
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    assert len(g.opened) == 0          # it tried to say it first
    fcw(g, "send chat")                # explicit chat mode: a dropped line may use the chat box
    g.runtimers()                      # no echo within 1.5s
    assert g.opened[1] == "/s " + FRIENDLY
    assert any("press Enter" in line for line in g.printed.values())


def test_a_dropped_line_never_opens_the_chat_box_by_default():
    """#29: an open chat box swallows every key, so only /fcw send chat may open it."""
    lua, g, ns = load()
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    g.runtimers()                      # no echo within 1.5s
    assert len(g.opened) == 0
    assert any("didn't let a line out" in line for line in g.printed.values())
    told = sum("didn't let a line out" in line for line in g.printed.values())
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    g.fire("ADDON_ACTION_BLOCKED", "ForgeChatWheel", "SendChatMessage()")
    assert len(g.opened) == 0
    assert sum("didn't let a line out" in line for line in g.printed.values()) == told == 1  # once per session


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
    fcw(g, "send chat")                # chat mode: the fallback hands the line to the chat box
    g.fire("ADDON_ACTION_BLOCKED", "ForgeChatWheel", "SendChatMessage()")
    assert g.opened[1] == "/p " + FRIENDLY
    g.runtimers()
    assert len(g.opened) == 1          # not twice


def test_send_chat_skips_the_try():
    lua, g, ns = load()
    fcw(g, "send chat")
    fcw(g)
    click(ns.slots[1]); click(ns.slots[4])
    assert len(g.sent) == 0 and g.opened[1].startswith("/s Now that's a friendly face")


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
    stick(g, 0.0, 0.0)          # a /s line: waits for the stick button's key-up (#29)
    assert ns.wheel.shown and len(g.sent) == 0
    stick_up(g)                 # PADRSTICK* released: a real key-up, so a real /s
    assert not ns.wheel.shown and len(g.opened) == 0
    assert last_sent(g).chan == "SAY" and last_sent(g).text.startswith("Thank you")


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
    assert ns.preview.text == "Greetings: 26 lines"
    click(ns.slots[1])
    assert ns.preview.text == "Random: one of 26 lines"
    ns.Select(2)
    assert ns.preview.text.endswith("and a finer thing still to see one that isn't pointing a blade at me."
                                    "  |cffaaaaaa/wave|r") or "Well met, Anduin!" in ns.preview.text
    assert "Well met, Anduin! It's good to see a friendly face out here in these parts" in ns.preview.text
    assert "/s " in ns.preview.text and ns.slots[2].label.text == "Well met"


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
    lua, g, ns = load(saved_account=saved_wheel(
        "{ text = 'g1', fav = true }, { text = 'dwarf', race = { 'Dwarf' }, fav = true }, "
        "{ text = 'g2', fav = true }, { text = 'pal', class = { 'PALADIN' }, fav = true }, "
        "{ text = 'elf', race = { 'NightElf' }, fav = true }, { text = 'g3' }"))
    g.myrace, g.myclass = "Dwarf", "PALADIN"
    shown = ns.LinesFor(1)
    assert shown[1].random and texts(shown)[1:] == ["dwarf", "pal", "g1", "g2"]   # mine first, then generic favourites
    assert "elf" not in texts(shown)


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
    assert len(shown) == 9 and shown[1].random and texts(shown)[0] is None
    assert [shown[i].label for i in (2, 3)] == ["Well met", "Light be with you"]
    assert all(shown[i].race is None and shown[i]["class"] is None and shown[i].fav for i in range(2, 10))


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
    lua, g, ns = load(saved_account=saved_wheel(
        "{ text = 'generic', fav = true }, { text = 'gnome one', label = 'Gnomish', race = { 'Gnome' }, fav = true }, "
        "{ text = 'mage one', class = { 'MAGE' }, fav = true }, { text = 'elf one', race = { 'NightElf' }, fav = true }"))
    g.myrace, g.myclass = "Gnome", "MAGE"
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[1].label.text == "Random"
    assert ns.slots[2].label.text == "Gnomish"                  # race first (its label)
    assert ns.slots[3].label.text == "mage one"                 # then class (no label: its text)
    assert ns.slots[4].label.text == "generic" and not ns.slots[5].shown
    click(ns.slots[3])
    assert last_sent(g).text == "mage one"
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
    assert len(pool) == 26
    got = draws(ns, 1, 900)
    assert set(got) == set(pool)                                  # favourites or not, all of them come up
    assert any(not l.fav for l in [ns.PoolFor(1)[i] for i in range(1, len(pool) + 1)] if l.text in got)
    assert all(a != b for a, b in zip(got, got[1:]))              # never the same line twice running
    assert len(set(got)) == len(pool)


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
    assert ns.preview.text == "Random: one of 27 lines"
    click(ns.slots[1])
    assert not ns.wheel.shown and len(g.sent) == 1
    assert last_sent(g).chan == "PARTY"                           # the same channel logic as any line
    assert last_sent(g).text in [ns.Fill(t) for t in texts(ns.PoolFor(3))]


def test_random_falls_back_to_the_chat_box_like_any_line():
    lua, g, ns = load()
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[1])
    fcw(g, "send chat")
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
    assert "[Dwarf/DarkIronDwarf]" in out and "[WARLOCK]" in out
    assert "* 1.1 [Well met] Well met, %t! It's good" in out and "(+5 variants)" in out   # label, then text, then the extras
    assert "/wave (+5 variants)" in out
    assert "* 1.3 " not in out and "  1.3 [Roads of" not in out and "  1.3 [Fellow traveller] Hail and well met" in out  # * marks favourites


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
    assert not ns.center.badge.icon.shown                         # no hub icon (1.4.1)
    click(ns.slots[1])                                            # inside a ring the slots are text
    assert not ns.slots[1].badge.icon.shown and not ns.slots[1].badge.border.shown


def test_forge_art_hides_every_blizzard_texture():
    lua, g, ns = load()
    fcw(g, "art forge")
    fcw(g)
    for i in range(1, 9):
        assert not ns.slots[i].badge.icon.shown and not ns.slots[i].badge.border.shown
    assert not ns.center.badge.icon.shown
    assert ns.preview.text  # still works
    click(ns.slots[1])
    assert ns.slots[2].label.text == "Well met"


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
    assert "BLUE =" not in src and "0.22, 0.32, 0.55" not in src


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
    assert not ns.center.badge.icon.shown                    # no hub icon (1.4.1)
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
    assert a > 240 and r > 150 and r > b + 80                  # solid, warm gold/bronze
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
    lua, g, ns = load(saved_account=saved_wheel("{ text = 'Hi', fav = true }, { label = \"%s\", text = 'x', fav = true }, %s" % (long_line, favs(9))))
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


def test_a_stick_pick_in_a_party_is_said_straight_away():
    lua, g, ns = load()
    g.group.party = True
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)
    assert last_sent(g).chan == "PARTY" and len(g.opened) == 0


def world():
    lua, g, ns = load()
    lua.execute(WORLD)
    g.target = "Anduin"
    return lua, g, ns


def test_every_placeholder_fills_in():
    lua, g, ns = world()
    g.myrace, g.myclass = "Human", "PALADIN"
    f = ns.Fill
    assert f("%t") == "Anduin" and f("%n") == "Thorgrimsson"
    assert f("%r") == "Localized" and f("%c") == "localized"          # first return of UnitRace / UnitClass
    lua.execute('function UnitRace(u) if u == "target" then return "Night Elf", "NightElf" end return "Human", "Human" end '
                'function UnitClass(u) if u == "target" then return "Rogue", "ROGUE" end return "Paladin", "PALADIN" end')
    assert f("%r") == "Human" and f("%c") == "paladin"                # class lower-cased
    assert f("%R") == "Night Elf" and f("%C") == "rogue"
    assert f("%z") == "Eastern Plaguelands Hold" and f("%g") == "lad"
    assert f("%h") == "Stormwind"
    assert f("%n the %c of %h, %g, in %z") == "Thorgrimsson the paladin of Stormwind, lad, in Eastern Plaguelands Hold"


def test_home_cities_by_race_token():
    lua, g, ns = world()
    homes = {"Human": "Stormwind", "Dwarf": "Ironforge", "Gnome": "Gnomeregan", "NightElf": "Darnassus",
             "Draenei": "the Exodar", "Worgen": "Gilneas", "Pandaren": "the Wandering Isle", "VoidElf": "Telogrus",
             "LightforgedDraenei": "the Vindicaar", "DarkIronDwarf": "Shadowforge City", "KulTiran": "Boralus",
             "Mechagnome": "Mechagon", "Dracthyr": "the Forbidden Reach", "EarthenDwarf": "Dornogal",
             "Orc": "home"}
    for race, city in homes.items():
        g.myrace = race
        assert ns.Fill("%h") == city, race


def test_placeholder_fallbacks():
    lua, g, ns = load()                      # the bare stub: no zone, sex or player-ness APIs, no target
    assert ns.Fill("%t") == "friend" and ns.Fill("%t", True) == "<target>"
    assert ns.Fill("%R") == "stranger" and ns.Fill("%C") == "wanderer"
    assert ns.Fill("%z") == "these parts" and ns.Fill("%g") == "friend"
    g.myrace = "Orc"
    assert ns.Fill("%h") == "home"
    lua.execute(WORLD)
    g.target = "Anduin"
    lua.execute("targetplayer = false")      # an NPC: no race or class to mention
    assert ns.Fill("%R") == "stranger" and ns.Fill("%C") == "wanderer"
    lua.execute("targetplayer = true; zone = ''; function GetZoneText() return 'Elwynn Forest' end")
    assert ns.Fill("%z") == "Elwynn Forest"                           # GetRealZoneText empty: GetZoneText
    lua.execute("GetZoneText = nil; zone = nil")
    assert ns.Fill("%z") == "these parts"
    lua.execute("mysex = 3")
    assert ns.Fill("%g") == "lass"
    lua.execute("mysex = 1")
    assert ns.Fill("%g") == "friend"
    lua.execute("function UnitSex() error('no') end")                 # a client that errors: still a fallback
    assert ns.Fill("%g") == "friend"


def test_unknown_codes_are_left_as_written():
    lua, g, ns = world()
    assert ns.Fill("100%% sure, %x %Z %%t, 50% off, %") == "100%% sure, %x %Z %Anduin, 50% off, %"
    assert ns.Fill("%q") == "%q" and ns.Fill(None) == ""


def test_the_most_specific_variant_wins():
    lua, g, ns = load()
    line = lua.eval('{ text = "generic", variants = { ROGUE = "class", Dwarf = "race", ["Dwarf ROGUE"] = "both" } }')
    cases = [("Dwarf", "ROGUE", "both"), ("Human", "ROGUE", "class"), ("Dwarf", "MAGE", "race"),
             ("Human", "MAGE", "generic"), ("dwarf", "rogue", "both")]
    for race, cls, want in cases:
        g.myrace, g.myclass = race, cls
        assert ns.Text(line) == want, (race, cls)
    g.myrace, g.myclass = "Dwarf", "ROGUE"
    ns.Say(line)
    assert last_sent(g).text == "both"                                 # said, not just chosen
    only_class = lua.eval('{ text = "generic", variants = { MAGE = "mage" } }')
    g.myrace, g.myclass = "Gnome", "MAGE"
    assert ns.Text(only_class) == "mage"
    assert ns.Text(lua.eval('{ text = "t" }')) == "t"


def test_variants_are_filled_too_and_race_class_filters_still_work():
    lua, g, ns = load(saved_account=saved_wheel(
        "{ text = 'a %t', variants = { Dwarf = 'dwarf %t in %h' }, fav = true }, { text = 'mage', class = { 'MAGE' } }"))
    g.myrace, g.myclass, g.target = "Dwarf", "WARLOCK", "Anduin"
    ns.Say(ns.Rings()[1].lines[1])
    assert last_sent(g).text == "dwarf Anduin in Ironforge"
    assert texts(ns.PoolFor(1)) == ["a %t"]                            # the MAGE-only line stays hidden


# ---- the 255 limit

def test_a_short_line_is_one_message():
    lua, g, ns = load()
    assert len(ns.Split("x" * 255)) == 1 and ns.Split("x" * 255)[1] == "x" * 255


def test_a_long_line_splits_after_the_last_sentence_that_fits():
    lua, g, ns = load()
    s1 = "A" * 100 + "."
    s2 = "B" * 100 + "!"
    s3 = "C" * 80 + "?"
    parts = ns.Split(" ".join([s1, s2, s3]))
    assert len(parts) == 2 and parts[1] == s1 + " " + s2 and parts[2] == s3
    assert all(len(parts[i]) <= 255 for i in (1, 2))


def test_a_long_line_without_sentence_ends_splits_at_a_word_then_hard():
    lua, g, ns = load()
    words = " ".join(["word"] * 80)                                    # 399 chars, no full stops
    parts = ns.Split(words)
    assert len(parts) == 2 and len(parts[1]) <= 255 and len(parts[2]) <= 255
    assert parts[1].endswith("word") and (parts[1] + " " + parts[2]) == words
    blob = "x" * 400
    parts = ns.Split(blob)
    assert len(parts) == 2 and parts[1] == "x" * 255 and parts[2] == "x" * 145
    assert len(ns.Split("y" * 900)) == 2 and len(ns.Split("y" * 900)[2]) <= 255   # never more than two


def test_a_decimal_point_is_not_a_sentence_end():
    lua, g, ns = load()
    text = "A" * 150 + " is 3.5 times " + "B" * 60 + ". " + "C" * 50
    parts = ns.Split(text)
    assert parts[1].endswith("B" * 60 + ".") and parts[2] == "C" * 50


LONG = ("First sentence that goes on for a while, " + "a" * 100 + ". Second sentence of equal weight, " + "b" * 100
        + ". Third and final sentence, " + "c" * 40 + ".")


def test_a_long_line_goes_out_as_two_messages_the_same_way():
    lua, g, ns = load(saved_account=saved_wheel("{ text = '%s', fav = true }" % LONG))
    g.group.party = True
    fcw(g)
    click(ns.slots[1]); click(ns.slots[2])
    assert len(g.sent) == 2 and len(g.opened) == 0
    assert [last_sent(g).chan, g.sent[1].chan] == ["PARTY", "PARTY"]    # the same channel logic for both
    assert g.sent[1].text + " " + g.sent[2].text == LONG
    assert all(len(g.sent[i].text) <= 255 for i in (1, 2))
    assert g.sent[1].text.endswith("a" * 100 + ".")                     # split on the sentence end
    g.runtimers()
    assert len(g.opened) == 0                                           # both echoed: nothing in the chat box


def test_a_long_line_is_split_after_filling_not_before():
    lua, g, ns = load()
    lua.execute(WORLD)
    g.target = "Anduin"
    text = ("%t! " * 3).strip() + " " + "x" * 225 + ". Tail with %n."
    parts = ns.Split(ns.Fill(text))
    assert len(parts) == 2 and parts[2] == "Tail with Thorgrimsson."


def test_if_the_first_half_falls_to_the_chat_box_the_second_follows_it_there():
    lua, g, ns = load(saved_account=saved_wheel("{ text = '%s', fav = true }" % LONG))
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[2])
    fcw(g, "send chat")
    g.runtimers()                                                       # no echo: WoW dropped them
    assert len(g.opened) == 1 and g.opened[1].startswith("/s First sentence")
    first = g.opened[1][3:]
    assert LONG.startswith(first)
    g.fire("CHAT_MSG_SAY", first, "Me")                                 # the player pressed Enter on the first
    assert len(g.opened) == 2 and g.opened[2] == "/s " + LONG[len(first):].lstrip()
    g.fire("CHAT_MSG_SAY", g.opened[2][3:], "Me")
    assert len(g.opened) == 2                                           # nothing more queued


def test_send_chat_mode_queues_the_second_half_for_the_chat_box_too():
    lua, g, ns = load(saved_account=saved_wheel("{ text = '%s', fav = true }" % LONG))
    fcw(g, "send chat")
    fcw(g)
    click(ns.slots[1]); click(ns.slots[2])
    assert len(g.sent) == 0 and len(g.opened) == 1
    g.fire("CHAT_MSG_SAY", g.opened[1][3:], "Me")
    assert len(g.opened) == 2 and g.opened[1][3:] + " " + g.opened[2][3:] == LONG


def test_a_blocked_first_half_hands_both_to_the_chat_box_in_order():
    lua, g, ns = load(saved_account=saved_wheel("{ text = '%s', fav = true }" % LONG))
    g.echo = False
    fcw(g)
    click(ns.slots[1]); click(ns.slots[2])
    fcw(g, "send chat")
    g.fire("ADDON_ACTION_BLOCKED", "ForgeChatWheel", "SendChatMessage()")
    assert len(g.opened) == 1 and g.opened[1].startswith("/s First")
    g.runtimers()
    assert len(g.opened) == 1                                           # the timers don't repeat it


def test_a_new_pick_drops_a_stale_queued_half():
    lua, g, ns = load(saved_account=saved_wheel("{ text = '%s', fav = true }, { text = 'short', fav = true }" % LONG))
    fcw(g, "send chat")
    fcw(g)
    click(ns.slots[1]); click(ns.slots[2])
    fcw(g)
    click(ns.slots[1]); click(ns.slots[3])
    g.fire("CHAT_MSG_SAY", g.opened[1][3:], "Me")
    assert len(g.opened) == 2 and g.opened[2] == "/s short"


# ---- labels

def test_the_slot_shows_the_label_and_the_preview_the_full_filled_text():
    lua, g, ns = world()
    fcw(g)
    click(ns.slots[1])
    ns.Select(2)
    full = ns.preview.text
    assert ns.slots[2].label.text == "Well met"
    assert "Well met, Anduin! It's good to see a friendly face out here in Eastern Plaguelands Hold" in full
    assert "a blade at me." in full and "<target>" not in full


def test_a_line_without_a_label_shows_the_start_of_its_text_on_the_slot():
    lua, g, ns = load(saved_account=saved_wheel(
        "{ text = 'Short one', fav = true }, "
        "{ text = 'This text is much longer than any slot has room for, truly', fav = true }, "
        "{ label = 'Named', text = 'Hidden words', fav = true }, { text = '', emote = 'WAVE', fav = true }"))
    fcw(g)
    click(ns.slots[1])
    assert ns.slots[2].label.text == "Short one"
    got = ns.slots[3].label.text
    assert got == "This text is much longer..." and len(got) <= 31
    assert ns.slots[4].label.text == "Named" and ns.slots[5].label.text == "/wave"


def test_a_yell_line_keeps_its_prefix_with_a_label():
    lua, g, ns = load()
    fcw(g)
    click(ns.slots[ring_index(ns, "Rallies")])
    assert ns.slots[2].label.text == "|cffff6060Yell:|r For the Alliance"


# ---- every shipped line, worst case

def test_every_built_in_line_fits_for_every_race_and_class_even_with_long_names():
    lua, g, ns = load()
    lua.execute(WORLD)
    lua.execute('target = "Abcdefghijkl"; myname = "Mnopqrstuvwx"; targetrace = "Night Elf"; targetclass = "Warlock"; '
                'zone = "The Eastern Plaguelands Hold"')
    # %r and %c come from UnitRace / UnitClass first returns: the longest real ones
    seen = 0
    for race, rtoken in (("Dwarf", "Dwarf"), ("Gnome", "Gnome"), ("Human", "Human"), ("Night Elf", "NightElf")):
        for cls, ctoken in (("Paladin", "PALADIN"), ("Mage", "MAGE"), ("Warlock", "WARLOCK"),
                            ("Warrior", "WARRIOR"), ("Hunter", "HUNTER"), ("Rogue", "ROGUE")):
            lua.execute('function UnitRace(u) if u == "target" then return targetrace, "NightElf" end return "%s", "%s" end '
                        'function UnitClass(u) if u == "target" then return targetclass, "WARLOCK" end return "%s", "%s" end'
                        % (race, rtoken, cls, ctoken))
            g.myrace, g.myclass = rtoken, ctoken
            for i in range(1, len(ns.LINES)):
                ring = ns.LINES[i]
                for j in range(1, len(ring.lines) + 1):
                    line = ring.lines[j]
                    if not ns.Fits(line):
                        continue
                    text = ns.Spoken(line)
                    assert "%" not in text, (ring.name, line.label, text)
                    assert len(text) <= 510, (ring.name, line.label, rtoken, ctoken, len(text))
                    parts = ns.Split(text)
                    assert 1 <= len(parts) <= 2 and all(len(parts[k]) <= 255 for k in range(1, len(parts) + 1)), \
                        (ring.name, line.label, rtoken, ctoken)
                    if len(parts) == 2:
                        assert parts[1][-1] in ".!?", (ring.name, line.label, rtoken, ctoken, parts[1][-20:])
                        assert len(parts[1]) + len(parts[2]) >= len(text) - 1, (ring.name, line.label)
                    seen += 1
    assert seen > 4 * 6 * 150


def test_built_in_lines_are_in_character_length():
    """Lines are full sentences (about 70-220 letters); a few Group lines are short on purpose."""
    lua, g, ns = load()
    short = []
    for i in range(1, len(ns.LINES)):
        ring = ns.LINES[i]
        for j in range(1, len(ring.lines) + 1):
            line = ring.lines[j]
            texts_ = [line.text] + ([line.variants[k] for k in line.variants.keys()] if line.variants is not None else [])
            for t in texts_:
                assert len(t) <= 230, (ring.name, line.label, len(t))
                if len(t) < 70:
                    short.append((ring.name, line.label))
    assert all(name == "Group" for name, _ in short) and 2 <= len(short) <= 4, short


def test_the_toc_version_is_1_4_0_and_help_documents_the_placeholders():
    toc = (ROOT / "ForgeChatWheel" / "ForgeChatWheel.toc").read_text()
    assert "## Version: 1.8.0" in toc
    lua, g, ns = load()
    fcw(g, "help")
    out = "\n".join(str(v) for v in g.printed.values())
    for code in ("%t", "%n", "%r", "%c", "%R", "%C", "%z", "%g", "%h"):
        assert code in out, code
    header = (ROOT / "ForgeChatWheel" / "Lines.lua").read_text().split("local _, ns")[0]
    for code in ("%t", "%n", "%r", "%c", "%R", "%C", "%z", "%g", "%h", "variants", "label"):
        assert code in header, code


def stick_up(g):
    keys = g.ForgeChatWheelKeys
    keys.scripts.OnClick(keys, "STICK", True)
    keys.scripts.OnClick(keys, "STICK", False)


def test_stick_release_says_a_say_line_out_loud():
    """Letting go of the stick: its direction button's key-up is a hardware event, so a real /s (#29)."""
    lua, g, ns = load()
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # aim Random, let go
    stick_up(g)
    assert not ns.wheel.shown and len(g.opened) == 0
    assert last_sent(g).chan == "SAY" and all(m.chan != "EMOTE" or not m.text.startswith('says, "') for m in g.sent.values())


def test_sliding_round_the_rim_does_not_pick():
    lua, g, ns = load()
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 1.0, 0.0, 1.0)   # up, then round to the right
    stick_up(g)                                                            # UP let go, stick still out
    assert ns.wheel.shown and len(g.sent) == 0


def test_stick_buttons_are_bound_and_the_cvar_is_put_back():
    lua, g, ns = load()
    lua.execute("cv = { GamePadStickAxisButtons = '0' }; GetCVar = function(k) return cv[k] end; "
                "SetCVar = function(k, v) cv[k] = v end")
    fcw(g)
    assert g.cv.GamePadStickAxisButtons == "1"
    fcw(g, "close")
    assert g.cv.GamePadStickAxisButtons == "0"


def test_the_wheel_key_still_says_a_say_line_aloud():
    lua, g, ns = load()
    fcw(g)
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    assert ns.wheel.shown
    g.ForgeChatWheelKeys.scripts.OnClick(g.ForgeChatWheelKeys, "NEXT")    # move the selection
    fcw(g, "toggle")                                                       # the wheel key
    assert len(g.sent) >= 1 and last_sent(g).chan == "SAY" and len(g.opened) == 0
    assert not ns.wheel.shown


def test_wheel_key_at_the_top_still_closes():
    lua, g, ns = load()
    fcw(g, "toggle"); fcw(g, "toggle")
    assert not ns.wheel.shown and len(g.sent) == 0


def test_any_blocked_addon_is_named():
    lua, g, ns = load()
    g.fire("ADDON_ACTION_BLOCKED", "SomeOtherAddon", "CastSpellByName()")
    assert any("WoW blocked SomeOtherAddon from CastSpellByName()" in l for l in g.printed.values())


def test_no_icon_in_the_hub():
    lua, g, ns = load()
    fcw(g)
    assert not ns.center.badge.icon.shown and not ns.center.badge.border.shown


# ---- 1.5 (#17): hold-aim-release, /s to a friendly stranger, unstick, the flight log

def _hold_aim(ns, g):
    fcw(g, "toggle")                                                       # key down: open, held
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # aim Random, let go


def test_letting_go_of_the_wheel_key_says_the_aimed_line():
    lua, g, ns = load()
    fcw(g, "toggle")                                                       # key down: open, held
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    ns.Stick("Right", 0.0, 1.0, 1.0)                                       # aim Random, no let-go
    assert ns.wheel.shown and len(g.sent) == 0
    fcw(g, "release")                                                      # key up
    assert len(g.sent) >= 1 and last_sent(g).chan == "SAY" and len(g.opened) == 0
    assert not ns.wheel.shown


def test_a_quick_tap_just_opens_the_wheel():
    lua, g, ns = load()
    fcw(g, "toggle"); fcw(g, "release")
    assert ns.wheel.shown and len(g.sent) == 0


def test_letting_go_in_a_ring_without_aiming_keeps_it_open():
    lua, g, ns = load()
    fcw(g, "toggle")
    ns.Stick("Right", 0.0, 1.0, 1.0); ns.Stick("Right", 0.0, 0.0, 0.0)   # into the first ring
    fcw(g, "release")
    assert ns.wheel.shown and len(g.sent) == 0


def test_the_binding_runs_on_key_up():
    xml = (ROOT / "ForgeChatWheel" / "Bindings.xml").read_text()
    assert 'runOnUp="true"' in xml and '"release"' in xml and "FORGECHATWHEEL_UNSTICK" in xml


def _party_with_target(lua, g, in_party):
    lua.execute("IsInGroup = function(c) return c == nil end")
    lua.execute("UnitExists = function(u) return u == 'target' end")
    lua.execute("UnitIsUnit = function() return false end")
    lua.execute("UnitIsFriend = function() return true end")
    lua.execute("UnitInParty = function() return %s end" % ("true" if in_party else "false"))
    lua.execute("UnitInRaid = function() return nil end")


def test_a_friendly_stranger_hears_it_on_say():
    lua, g, ns = load()
    _party_with_target(lua, g, in_party=False)
    assert ns.GroupChannel() == "SAY"


def test_a_party_member_target_stays_on_party():
    lua, g, ns = load()
    _party_with_target(lua, g, in_party=True)
    assert ns.GroupChannel() == "PARTY"


def test_no_target_in_a_party_is_party():
    lua, g, ns = load()
    lua.execute("IsInGroup = function(c) return c == nil end")
    lua.execute("UnitExists = function() return false end")
    assert ns.GroupChannel() == "PARTY"


def test_unstick_hands_everything_back():
    lua, g, ns = load()
    fcw(g)
    assert ns.KeysBound()
    fcw(g, "unstick")
    assert not ns.wheel.shown and not ns.KeysBound()
    assert any("unstuck" in l for l in g.printed.values())


def test_the_watchdog_lets_go_of_keys_with_the_wheel_shut():
    lua, g, ns = load()
    fcw(g)
    ns.wheel.shown = False          # hidden without OnHide (the jam we're guarding against)
    assert ns.KeysBound()
    ns.Watch()
    assert not ns.KeysBound()


def test_the_flight_log_records_and_is_capped():
    lua, g, ns = load()
    fcw(g); fcw(g, "close")
    log = g.ForgeChatWheelDB.log
    assert any("opened" in l for l in log.values()) and any("closed" in l for l in log.values())
    for i in range(400):
        ns.Log("x")
    assert len(g.ForgeChatWheelDB.log) == 300
    fcw(g, "log")
    assert any("log lines" in l for l in g.printed.values())


# ---- #29: custom /e actions and pronouns

def test_a_custom_action_goes_out_on_emote_after_the_line():
    lua, g, ns = load()
    lua.execute("UnitSex = function() return 2 end")
    ns.Say(lua.eval('{ text = "Shame about the bandits.", me = "flips a coin in %p hand, slyly." }'))
    assert g.sent[1].chan == "SAY" and g.sent[1].text == "Shame about the bandits."
    assert g.sent[2].chan == "EMOTE" and g.sent[2].text == "flips a coin in his hand, slyly."


def test_me_before_sends_the_action_first():
    lua, g, ns = load()
    ns.Say(lua.eval('{ text = "Farewell.", me = "turns away.", me_before = true }'))
    assert g.sent[1].chan == "EMOTE" and g.sent[2].text == "Farewell."


@pytest.mark.parametrize("sex,want", [(2, "he grins at him, his"), (3, "she grins at her, her"),
                                      (1, "they grins at them, their")])
def test_pronouns(sex, want):
    lua, g, ns = load()
    lua.execute("UnitSex = function() return %d end" % sex)
    assert ns.Fill("%e grins at %m, %p") == want


def test_me_variants_pick_the_class():
    lua, g, ns = load()
    line = lua.eval('{ text = "Hi", me = "waves.", me_variants = { ROGUE = "twirls a dagger." } }')
    ns.Me = lua.eval('function() return "Human", "ROGUE" end')
    assert ns.Action(line) == "twirls a dagger."
    ns.Me = lua.eval('function() return "Human", "PALADIN" end')
    assert ns.Action(line) == "waves."


def test_an_action_on_a_stick_pick_needs_no_press():
    lua, g, ns = load()
    lua.execute("IsInGroup = function(c) return c == nil end")
    ns.via = "stick"
    ns.Say(lua.eval('{ text = "Ready?", me = "checks %p straps." }'))
    assert g.sent[1].chan == "PARTY" and g.sent[2].chan == "EMOTE"


def test_add_takes_a_trailing_custom_action():
    lua, g, ns = load()
    fcw(g, "add 1 Oi, %t! /e cracks %p knuckles.")
    line = [l for l in ns.Rings()[1].lines.values()][-1]
    assert line.text == "Oi, %t!" and line.me == "cracks %p knuckles."


def test_nearly_every_built_in_line_has_an_emote_or_action():
    lua, g, ns = load()
    total = acted = 0
    for ring in ns.LINES.values():
        for line in (ring.lines.values() if ring.lines else []):
            total += 1
            acted += 1 if (line.emote or line.me) else 0
    assert total > 100 and acted / total >= 0.9

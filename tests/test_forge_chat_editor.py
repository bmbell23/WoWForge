"""ForgeChatWheel's in-game editor panel, driven through its widgets' scripts like a tap would."""
import pytest

pytest.importorskip("lupa.lua51")
from test_forge_chat_wheel import CHAT_API, fcw, load  # noqa: E402
from wowstub import ROOT, new_globals  # noqa: E402


def opened():
    lua, g, ns = load()
    ns.OpenEditor()
    return lua, g, ns, ns.editor


def tap(widget):
    f = widget.frame
    f.scripts.OnClick(f)


def type_into(box, text):
    box.SetText(box, text)
    box.scripts.OnEnterPressed(box)


def saved(g):
    return g.ForgeChatWheelDB.profile.rings


def select_ring(ed, i):
    tap(ed.rings[i])


def test_editor_opens_and_escape_closes_it():
    lua, g, ns, ed = opened()
    assert g.ForgeChatWheelEditor.name == "ForgeChatWheelEditor" and ed.frame.shown
    assert "ForgeChatWheelEditor" in list(g.UISpecialFrames.values())
    assert ed.rings[1].label.text == "Greetings" and ed.rings[8].label.text == "Talk..."
    assert ed.rings[8].frame.shown and not ed.new.enabled  # 8 rings: the wheel is full
    assert saved(g) is False  # looking doesn't make a saved copy
    ns.CloseEditor()
    assert not ed.frame.shown


def test_slash_edit_opens_it():
    lua, g, ns = load()
    fcw(g, "edit")
    assert ns.editor.frame.shown


def test_the_title_drags_the_panel():
    lua, g, ns, ed = opened()
    lua.execute("function ForgeChatWheelEditor:StartMoving() moved = 'start' end "
                "function ForgeChatWheelEditor:StopMovingOrSizing() moved = 'stop' end")
    title = next(f for f in g.allframes.values() if "OnDragStart" in f.scripts)
    title.scripts.OnDragStart(title)
    assert g.moved == "start"
    title.scripts.OnDragStop(title)
    assert g.moved == "stop"


def test_buttons_are_touch_sized():
    src = (ROOT / "ForgeChatWheel" / "Editor.lua").read_text()
    assert "BTN_H, GAP = 34" in src  # every button is built from this height (>= 32)
    assert "SetBackdrop" not in src and "Template" not in src


def test_editing_a_line_text_saves_into_the_saved_variables():
    lua, g, ns, ed = opened()
    row = ed.rows[1]
    assert row.text.GetText(row.text) == "Well met, %t!"
    type_into(row.text, "Hello, %t!")
    assert saved(g)[1].lines[1].text == "Hello, %t!"
    assert ns.Rings()[1].lines[1].text == "Hello, %t!"
    assert ns.LINES[1].lines[1].text == "Well met, %t!"  # built-in untouched


def test_an_edit_redraws_the_wheel_when_open():
    lua, g, ns, ed = opened()
    fcw(g)  # open the wheel
    select_ring(ed, 1)
    ns.slots[1].scripts.OnClick(ns.slots[1], "LeftButton")  # into ring 1
    type_into(ed.rows[1].text, "Changed")
    assert ns.slots[1].label.text == "Changed"


def test_blank_text_is_stored_as_nothing():
    lua, g, ns, ed = opened()
    type_into(ed.rows[1].text, "")
    assert saved(g)[1].lines[1].text is None


def test_escape_in_a_box_drops_the_typing():
    lua, g, ns, ed = opened()
    row = ed.rows[1]
    row.text.SetText(row.text, "half typed")
    row.text.scripts.OnEscapePressed(row.text)
    assert row.text.GetText(row.text) == "Well met, %t!"
    assert saved(g) is False


def test_channel_button_cycles_auto_say_yell_emote_party_auto():
    lua, g, ns, ed = opened()
    chan = ed.rows[4].chan  # "Good to see a friendly face": auto
    seen = [chan.label.text]
    for _ in range(5):
        tap(chan)
        seen.append(chan.label.text)
    assert seen == ["Auto", "Say", "Yell", "Emote", "Party", "Auto"]
    tap(chan)
    assert saved(g)[1].lines[4].chan == "SAY"
    for _ in range(4):
        tap(chan)
    assert saved(g)[1].lines[4].chan is None


def test_the_emote_box_stores_upper_case_and_blank_means_none():
    lua, g, ns, ed = opened()
    type_into(ed.rows[4].emote, "wave")
    assert saved(g)[1].lines[4].emote == "WAVE"
    assert ed.rows[4].emote.GetText(ed.rows[4].emote) == "WAVE"
    type_into(ed.rows[4].emote, "  ")
    assert saved(g)[1].lines[4].emote is None


def test_move_up_and_down():
    lua, g, ns, ed = opened()
    assert not ed.rows[1].up.enabled and ed.rows[2].up.enabled
    n = len(ns.LINES[1].lines)
    assert not ed.rows[n].down.enabled and ed.rows[1].down.enabled
    tap(ed.rows[2].up)
    lines = saved(g)[1].lines
    assert lines[1].text == "Light be with you, %t." and lines[2].text == "Well met, %t!"
    assert ed.rows[1].text.GetText(ed.rows[1].text) == "Light be with you, %t."
    tap(ed.rows[1].down)
    assert lines[1].text == "Well met, %t!" and lines[2].text == "Light be with you, %t."
    assert ns.LINES[1].lines[1].text == "Well met, %t!"


def test_delete_a_line():
    lua, g, ns, ed = opened()
    n = len(ns.LINES[1].lines)
    tap(ed.rows[1].remove)
    lines = saved(g)[1].lines
    assert len(lines) == n - 1 and lines[1].text == "Light be with you, %t."
    assert not ed.rows[n].frame.shown
    assert len(ns.LINES[1].lines) == n


def test_editor_holds_more_lines_than_the_wheel_shows_and_caps_at_fourteen():
    lua, g, ns, ed = opened()
    n = len(ns.LINES[1].lines)
    assert n > ns.MAX and ed.rows[n].frame.shown  # the editor lists every line, filtered or not
    for _ in range(14 - n):
        tap(ed.add)
    assert len(saved(g)[1].lines) == 14
    assert not ed.add.enabled and ed.rows[14].frame.shown
    tap(ed.add)  # a stray tap does nothing
    assert len(saved(g)[1].lines) == 14
    assert len(ns.LINES[1].lines) == n


def test_new_ring_rename_and_delete_ring():
    lua, g, ns, ed = opened()
    tap(ed.delRing)  # the wheel starts full at 8
    tap(ed.new)
    rings = saved(g)
    assert len(rings) == 8 and rings[8].name == "New ring"
    assert ed.rings[8].label.text == "New ring" and not ed.new.enabled  # full at 8
    assert ed.name.GetText(ed.name) == "New ring"  # the new ring is selected
    ed.name.SetText(ed.name, "Jokes")
    tap(ed.rename)
    assert rings[8].name == "Jokes" and ed.rings[8].label.text == "Jokes"
    type_into(ed.name, "Puns")  # Enter in the box renames too
    assert rings[8].name == "Puns"
    tap(ed.add)
    assert len(rings[8].lines) == 1
    tap(ed.delRing)
    assert len(rings) == 7 and ed.new.enabled and not ed.rings[8].frame.shown
    assert len(ns.LINES) == 8  # Lines.lua untouched


def test_blank_name_is_ignored():
    lua, g, ns, ed = opened()
    type_into(ed.name, "   ")
    assert saved(g) is False
    assert ed.name.GetText(ed.name) == "Greetings"


def test_deleting_every_ring_leaves_a_usable_editor():
    lua, g, ns, ed = opened()
    for _ in range(8):
        tap(ed.delRing)
    assert len(saved(g)) == 0 and not ed.delRing.enabled and not ed.add.enabled
    tap(ed.new)
    assert len(saved(g)) == 1


def test_a_talk_ring_shows_a_note_instead_of_rows():
    lua, g, ns, ed = opened()
    select_ring(ed, 8)
    assert ed.note.text == "Opens the chat box; no lines"
    assert not any(r.frame.shown for r in ed.rows.values())
    assert not ed.add.enabled
    select_ring(ed, 1)
    assert ed.note.text == "" and ed.rows[1].frame.shown


def test_selected_ring_is_highlighted():
    lua, g, ns, ed = opened()
    select_ring(ed, 2)
    assert ed.rings[2].bg.color[1] > ed.rings[1].bg.color[1]
    assert ed.rings[2].label.color[3] == pytest.approx(0)  # gold
    assert ed.rows[1].text.GetText(ed.rows[1].text) == "Safe travels, %t."


def test_restore_built_in_lines_asks_nothing():
    lua, g, ns, ed = opened()
    tap(ed.rows[1].remove)
    tap(ed.new)
    assert saved(g) is not False
    tap(ed.restore)
    assert saved(g) is False
    assert len(ns.Rings()) == 8 and ed.rings[1].label.text == "Greetings"
    assert len(ed.rows[1].text.GetText(ed.rows[1].text)) > 0 and ed.rows[8].frame.shown


def test_close_button_closes():
    lua, g, ns, ed = opened()
    tap(ed.close)
    assert not ed.frame.shown


def test_colours_are_not_in_the_saved_settings():
    lua, g, ns, ed = opened()
    tap(ed.add)
    dump = lua.eval("function(t) local s = {} for k, v in pairs(t) do s[#s+1] = tostring(k) end return table.concat(s, ',') end")
    assert "color" not in dump(g.ForgeChatWheelDB.profile).lower()


def test_no_stray_globals():
    extra = new_globals("ForgeChatWheel", CHAT_API)
    assert "ForgeChatWheelEditor" in extra
    assert extra == {
        "ForgeChatWheelFrame", "ForgeChatWheelKeys", "ForgeChatWheelEditor",
        "SLASH_FORGECHATWHEEL1", "BINDING_NAME_FORGECHATWHEEL_TOGGLE",
    }


def test_who_button_cycles_everyone_race_class_everyone():
    lua, g, ns, ed = opened()
    g.myrace, g.myclass = "NightElf", "HUNTER"
    who = ed.rows[4].who  # "Good to see a friendly face": for everyone
    seen = [who.label.text]
    for _ in range(3):
        tap(who)
        seen.append(who.label.text)
    assert seen == ["Everyone", "NightElf", "HUNTER", "Everyone"]
    tap(who)
    line = saved(g)[1].lines[4]
    assert line.race[1] == "NightElf" and line["class"] is None
    tap(who)
    assert line.race is None and line["class"][1] == "HUNTER"
    tap(who)
    assert line.race is None and line["class"] is None
    assert ns.LINES[1].lines[4].race is None  # built-in untouched


def test_the_editor_shows_filtered_lines_that_the_wheel_hides():
    lua, g, ns, ed = opened()  # a Draenei Shaman: the Dwarf line isn't on their wheel
    dwarf = next(j for j in range(1, 15) if ed.rows[j].text.GetText(ed.rows[j].text).startswith("Well met, %t! Bless me beard"))
    assert ed.rows[dwarf].who.label.text == "Dwarf"
    assert "Well met, %t! Bless me beard, good to see ye." not in [
        ns.LinesFor(1)[i].text for i in range(1, len(ns.LinesFor(1)) + 1)]


def test_the_panel_uses_charcoal_and_bronze_not_blue():
    lua, g, ns, ed = opened()
    select_ring(ed, 2)
    r, gr, b = ed.rings[2].bg.color[1], ed.rings[2].bg.color[2], ed.rings[2].bg.color[3]
    assert r > b and gr > b  # warm: bronze, never blue


def test_the_dialog_background_is_optional():
    lua, g, ns, ed = opened()
    lua.execute('badtextures["Interface\\\\DialogFrame\\\\UI-DialogBox-Background-Dark"] = true')
    ns.CloseEditor(); ns.OpenEditor()
    skins = [f for f in g.allframes.values() if f.texture == "Interface\\DialogFrame\\UI-DialogBox-Background-Dark"]
    assert skins and not any(f.shown for f in skins)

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
    original = ns.LINES[1].lines[1].text
    assert row.text.GetText(row.text) == original and original.startswith("Well met, %t!")
    type_into(row.text, "Hello, %t!")
    assert saved(g)[1].lines[1].text == "Hello, %t!"
    assert ns.Rings()[1].lines[1].text == "Hello, %t!"
    assert ns.LINES[1].lines[1].text == original  # built-in untouched


def test_an_edit_redraws_the_wheel_when_open():
    lua, g, ns, ed = opened()
    fcw(g)  # open the wheel
    select_ring(ed, 1)
    ns.slots[1].scripts.OnClick(ns.slots[1], "LeftButton")  # into ring 1
    type_into(ed.rows[1].label, "Changed")
    assert ns.slots[2].label.text == "Changed"       # slot 1 is Random; line 1 is the first favourite
    type_into(ed.rows[1].label, "")                  # no label: the slot shows the start of the text
    type_into(ed.rows[1].text, "Changed text")
    assert ns.slots[2].label.text == "Changed text"


def test_blank_text_is_stored_as_nothing():
    lua, g, ns, ed = opened()
    type_into(ed.rows[1].text, "")
    assert saved(g)[1].lines[1].text is None


def test_escape_in_a_box_drops_the_typing():
    lua, g, ns, ed = opened()
    row = ed.rows[1]
    row.text.SetText(row.text, "half typed")
    row.text.scripts.OnEscapePressed(row.text)
    assert row.text.GetText(row.text) == ns.LINES[1].lines[1].text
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
    assert ed.rows[1].down.enabled and ed.rows[10].down.enabled   # more lines on the next page
    tap(ed.next); tap(ed.next)
    last = len(ns.LINES[1].lines) - 20
    assert not ed.rows[last].down.enabled and ed.rows[last - 1].down.enabled
    assert ed.rows[1].up.enabled                                  # line 21 can move up past the page edge
    tap(ed.prev); tap(ed.prev)
    tap(ed.rows[2].up)
    lines = saved(g)[1].lines
    first, second = ns.LINES[1].lines[1].text, ns.LINES[1].lines[2].text
    assert lines[1].text == second and lines[2].text == first
    assert ed.rows[1].text.GetText(ed.rows[1].text) == second
    tap(ed.rows[1].down)
    assert lines[1].text == first and lines[2].text == second
    assert ns.LINES[1].lines[1].text == first


def test_delete_a_line():
    lua, g, ns, ed = opened()
    n = len(ns.LINES[1].lines)
    tap(ed.rows[1].remove)
    lines = saved(g)[1].lines
    assert len(lines) == n - 1 and lines[1].text == ns.LINES[1].lines[2].text
    assert len(ns.LINES[1].lines) == n
    tap(ed.next); tap(ed.next)                                    # the last page is one row shorter now
    assert ed.rows[n - 1 - 20].frame.shown and not ed.rows[n - 20].frame.shown and (n - 20) > 1


def test_the_editor_lists_every_line_a_page_at_a_time():
    lua, g, ns, ed = opened()
    n = len(ns.LINES[1].lines)
    assert n == 26 and ed.pageText.text == "page 1/3"
    assert all(ed.rows[j].frame.shown for j in range(1, 11)) and 11 not in ed.rows
    assert not ed.prev.enabled and ed.next.enabled
    assert ed.rows[10].text.GetText(ed.rows[10].text) == ns.LINES[1].lines[10].text
    tap(ed.next)
    assert ed.pageText.text == "page 2/3" and ed.prev.enabled and ed.next.enabled
    assert ed.rows[1].text.GetText(ed.rows[1].text) == ns.LINES[1].lines[11].text
    tap(ed.next)
    assert ed.pageText.text == "page 3/3" and not ed.next.enabled
    assert ed.rows[6].frame.shown and not ed.rows[7].frame.shown and not ed.rows[10].frame.shown
    assert ed.rows[6].text.GetText(ed.rows[6].text) == ns.LINES[1].lines[26].text
    tap(ed.next)                                                  # a stray tap does nothing
    assert ed.pageText.text == "page 3/3"
    tap(ed.prev); tap(ed.prev)
    assert ed.pageText.text == "page 1/3"
    tap(ed.prev)
    assert ed.pageText.text == "page 1/3"


def test_edits_on_a_later_page_hit_the_right_line():
    lua, g, ns, ed = opened()
    tap(ed.next)
    type_into(ed.rows[3].text, "Page two, row three")
    assert saved(g)[1].lines[13].text == "Page two, row three" and saved(g)[1].lines[3].text != "Page two, row three"
    tap(ed.rows[3].chan)
    assert saved(g)[1].lines[13].chan == "SAY"
    tap(ed.rows[3].fav)
    assert saved(g)[1].lines[13].fav is True
    tap(ed.rows[1].up)                                            # line 11 swaps with 10, across the page edge
    assert saved(g)[1].lines[10].text == ns.LINES[1].lines[11].text
    tap(ed.rows[2].remove)
    assert len(saved(g)[1].lines) == 25
    assert ed.pageText.text == "page 2/3"


def test_changing_ring_goes_back_to_page_one_and_a_short_page_is_clamped():
    lua, g, ns, ed = opened()
    tap(ed.next); tap(ed.next)
    select_ring(ed, 2)
    assert ed.pageText.text == "page 1/3"
    tap(ed.next); tap(ed.next)
    for _ in range(len(ns.LINES[2].lines) - 20):
        tap(ed.rows[1].remove)                                    # empty the last page
    assert ed.pageText.text == "page 2/2" and ed.rows[10].frame.shown


def test_add_line_goes_on_the_list_not_the_wheel_and_shows_the_new_row():
    lua, g, ns, ed = opened()
    wheel = len(ns.LinesFor(1))
    tap(ed.add)
    lines = saved(g)[1].lines
    assert len(lines) == 27 and lines[27].text == "New line" and lines[27].fav is None
    assert len(ns.LinesFor(1)) == wheel
    assert ed.pageText.text == "page 3/3" and ed.rows[7].text.GetText(ed.rows[7].text) == "New line"
    assert ed.rows[7].fav.label.text == "-"
    assert ed.rows[7].label.GetText(ed.rows[7].label) == ""
    assert len(ns.LINES[1].lines) == 26


def test_the_list_holds_two_hundred_lines():
    lua, g, ns, ed = opened()
    for _ in range(200 - 26):
        tap(ed.add)
    assert len(saved(g)[1].lines) == 200 and not ed.add.enabled
    assert ed.pageText.text == "page 20/20" and ed.rows[10].frame.shown
    tap(ed.add)                                                   # a stray tap does nothing
    assert len(saved(g)[1].lines) == 200
    assert not hasattr(ns, "MAX_LINES") or ns.MAX_LINES is None


def test_fav_button_toggles_a_line_on_and_off_the_wheel():
    lua, g, ns, ed = opened()
    fav = ed.rows[2].fav                                          # "Light be with you": a favourite
    assert fav.label.text == "Fav" and ed.rows[3].fav.label.text == "-"
    assert "Favourites: 8 of 11 slots" in ed.favs.text
    wheel = len(ns.LinesFor(1))
    tap(fav)
    assert saved(g)[1].lines[2].fav is None and fav.label.text == "-"
    assert "Favourites: 7 of 11 slots" in ed.favs.text and len(ns.LinesFor(1)) == wheel - 1
    tap(ed.rows[3].fav)
    tap(ed.rows[3].fav)
    tap(ed.rows[3].fav)
    assert saved(g)[1].lines[3].fav is True and ed.rows[3].fav.label.text == "Fav"
    assert "Favourites: 8 of 11 slots" in ed.favs.text
    assert ns.LINES[1].lines[2].fav is True and ns.LINES[1].lines[3].fav is None  # built-in untouched


def test_the_favourite_count_is_for_this_character_and_warns_past_eleven():
    lua, g, ns, ed = opened()
    g.myrace, g.myclass = "Dwarf", "PALADIN"
    select_ring(ed, 1)
    assert "Favourites: 8 of 11 slots" in ed.favs.text
    for j in (3, 5, 7, 8):
        tap(ed.rows[j].fav)
    assert "Favourites: 12 of 11 slots" in ed.favs.text and "extras" in ed.favs.text


def test_a_talk_ring_has_no_pager():
    lua, g, ns, ed = opened()
    select_ring(ed, 8)
    assert ed.favs.text == "" and ed.pageText.text == "" and not ed.prev.enabled and not ed.next.enabled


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
    assert ed.rows[1].text.GetText(ed.rows[1].text) == ns.LINES[2].lines[1].text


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
        "SLASH_FORGECHATWHEEL1", "BINDING_NAME_FORGECHATWHEEL_TOGGLE", "BINDING_NAME_FORGECHATWHEEL_UNSTICK",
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
    lua, g, ns, ed = opened()  # a Draenei Shaman: the Dwarf rally isn't on their wheel
    select_ring(ed, 4)
    tap(ed.next)                                               # the Dwarf line is further down the list
    dwarf = next(j for j in range(1, 11) if ed.rows[j].label.GetText(ed.rows[j].label) == "For Khaz Modan")
    assert ed.rows[dwarf].who.label.text == "Dwarf"
    assert "Stone and steel" not in "".join(t or "" for t in texts_of(ns.PoolFor(4)))


def texts_of(lines):
    return [lines[i].text for i in range(1, len(lines) + 1)]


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


# ---------------------------------------------------------------- labels and variants

def test_the_label_box_saves_a_trimmed_label_and_blank_clears_it():
    lua, g, ns, ed = opened()
    row = ed.rows[3]                                           # "Fellow traveller"
    assert row.label.GetText(row.label) == "Fellow traveller"
    type_into(row.label, "  Short name  ")
    assert saved(g)[1].lines[3].label == "Short name"
    assert ns.LINES[1].lines[3].label == "Fellow traveller"    # built-in untouched
    assert saved(g)[1].lines[3].text == ns.LINES[1].lines[3].text
    type_into(row.label, "")
    assert saved(g)[1].lines[3].label is None


def test_the_label_box_holds_24_letters_and_escape_drops_typing():
    src = (ROOT / "ForgeChatWheel" / "Editor.lua").read_text()
    assert "editbox(row.frame, LABEL_W, BTN_H, 24)" in src
    lua, g, ns, ed = opened()
    row = ed.rows[1]
    row.label.SetText(row.label, "half typed")
    row.label.scripts.OnEscapePressed(row.label)
    assert row.label.GetText(row.label) == "Well met" and saved(g) is False


def test_rows_with_variants_say_so_and_editing_changes_only_the_generic_text():
    lua, g, ns, ed = opened()
    assert ed.rows[1].note.text == "+5 variants"                # Well met: ROGUE WARLOCK PALADIN Dwarf Gnome
    assert ed.rows[3].note.text == ""                          # no variants
    type_into(ed.rows[1].text, "Hi, %t!")
    line = saved(g)[1].lines[1]
    assert line.text == "Hi, %t!" and len(list(line.variants.keys())) == 5
    assert ed.rows[1].note.text == "+5 variants"


def test_the_editor_is_wide_enough_for_the_label_column():
    src = (ROOT / "ForgeChatWheel" / "Editor.lua").read_text()
    assert "W, H, LEFT_W = 1030, 560, 170" in src
    lua, g, ns, ed = opened()
    assert ed.rows[1].label.w == 130 and ed.rows[1].text.w == 270
    for j in (1, 2):
        assert ed.rows[j].label.point[4] < ed.rows[j].text.point[4] < ed.rows[j].chan.frame.point[4]

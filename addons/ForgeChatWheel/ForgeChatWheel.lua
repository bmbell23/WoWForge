-- ForgeChatWheel: a wheel of things to say. Open it (keybind under Key Bindings > AddOns,
-- or /fcw), pick a ring (Greetings, Rallies...), pick a line, and it's said on the right
-- channel: /s solo, /p in a party, /raid in a raid, /i or /bg in instance groups and
-- battlegrounds. A line can override that (rallies yell) and carry an emote (/wave).
--
-- Picking is a click or a key press, so /s and /y work outdoors (they need a hardware event).
-- While the wheel is open (out of combat) these keys drive it: arrows and the D-pad move,
-- Enter / Space / A picks, 1-8 pick directly, Backspace / Escape / B go back.
-- In combat WoW blocks key overrides, so the wheel is mouse / touch only until combat ends.
--
-- The built-in lines live in Lines.lua; /fcw add|del|name edits a saved copy in game.
-- Settings are account-wide unless this character opts in with /fcw char.
local ADDON, ns = ...
local UI = ns.ForgeUI

local DEFAULTS = {
    at = "cursor",     -- where the wheel opens: "cursor" or "center"
    scale = 1,
    channel = "auto",  -- "auto", or one chat type for every line that doesn't set its own
    rings = false,     -- false = Lines.lua; a table once edited in game. Never put the lines
                       -- themselves here: ForgeDB merges defaults into saved tables, so a
                       -- deleted line would come back on the next login.
}

BINDING_NAME_FORGECHATWHEEL_TOGGLE = "ForgeChatWheel: open / close the chat wheel"

-- Alliance blue and gold: constants, not settings (README rule 6).
local BLUE = { 0.00, 0.44, 0.87 }
local GOLD = { 1.00, 0.82, 0.00 }
local DARK = { 0.05, 0.07, 0.12 }
local MAX, RADIUS, SLOT_W, SLOT_H = 8, 140, 170, 30

-- Keys while the wheel is open. Unknown names (e.g. PAD* on a client without gamepad
-- support) are skipped.
local KEYS = {
    LEFT = "PREV", UP = "PREV", RIGHT = "NEXT", DOWN = "NEXT",
    PADDLEFT = "PREV", PADDUP = "PREV", PADDRIGHT = "NEXT", PADDDOWN = "NEXT",
    ENTER = "PICK", SPACE = "PICK", PAD1 = "PICK",
    BACKSPACE = "BACK", ESCAPE = "BACK", PAD2 = "BACK",
}
for i = 1, MAX do KEYS[tostring(i)] = tostring(i) end

-- Chat type -> the slash that opens the chat box on it ("Talk...").
local SLASH = {
    SAY = "/s ", YELL = "/y ", EMOTE = "/e ", PARTY = "/p ", RAID = "/raid ",
    INSTANCE_CHAT = "/i ", BATTLEGROUND = "/bg ", GUILD = "/g ",
}
local CHANNELS = { auto = true }
for chan in pairs(SLASH) do CHANNELS[string.lower(chan)] = true end

local db
local ring, sel = nil, 1  -- nil = the top ring (categories); else the category's index
local events = CreateFrame("Frame")
ns.events = events

local function say(msg) print("|cff3fa0ffForgeChatWheel|r " .. msg) end

local function copy(t)
    local out = {}
    for k, v in pairs(t) do out[k] = type(v) == "table" and copy(v) or v end
    return out
end

function ns.Rings()
    local saved = db and db.profile.rings
    return type(saved) == "table" and saved or ns.LINES
end

-- The saved copy, made from Lines.lua on the first in-game edit.
local function editable()
    if type(db.profile.rings) ~= "table" then db.profile.rings = copy(ns.LINES) end
    return db.profile.rings
end

-- ---------------------------------------------------------------- what gets said, where

function ns.GroupChannel()
    if LE_PARTY_CATEGORY_INSTANCE and IsInGroup and IsInGroup(LE_PARTY_CATEGORY_INSTANCE) then
        return "INSTANCE_CHAT"
    end
    local _, kind = nil, nil
    if IsInInstance then _, kind = IsInInstance() end
    if kind == "pvp" then return "BATTLEGROUND" end
    if (IsInRaid and IsInRaid()) or (GetNumRaidMembers and GetNumRaidMembers() > 0) then
        return "RAID"
    end
    if (IsInGroup and IsInGroup()) or (GetNumPartyMembers and GetNumPartyMembers() > 0) then
        return "PARTY"
    end
    return "SAY"
end

function ns.Channel(line)
    if line and line.chan then return string.upper(line.chan) end
    local fixed = db.profile.channel
    if fixed and fixed ~= "auto" then return string.upper(fixed) end
    return ns.GroupChannel()
end

function ns.Fill(text, preview)
    local name = UnitExists and UnitExists("target") and UnitName("target")
    return (string.gsub(text or "", "%%t", function() return name or (preview and "<target>" or "friend") end))
end

function ns.Say(line)
    local text = ns.Fill(line.text)
    if text ~= "" then SendChatMessage(text, ns.Channel(line)) end
    if line.emote and DoEmote then DoEmote(string.upper(line.emote)) end
end

function ns.Talk()
    local prefix = SLASH[ns.Channel()] or "/s "
    if ChatFrame_OpenChat then
        ChatFrame_OpenChat(prefix)
    else
        say("this client has no ChatFrame_OpenChat; press Enter and type " .. prefix)
    end
end

-- ---------------------------------------------------------------- the wheel

local wheel = CreateFrame("Frame", "ForgeChatWheelFrame", UIParent)
wheel:SetSize(2 * RADIUS + SLOT_W, 2 * RADIUS + SLOT_H * 2)
wheel:SetFrameStrata("DIALOG")
wheel:SetClampedToScreen(true)
wheel:Hide()
ns.wheel = wheel
if type(UISpecialFrames) == "table" then
    table.insert(UISpecialFrames, "ForgeChatWheelFrame")  -- Escape closes it, even in combat
end

local function paint(tex, c, a)
    if tex.SetColorTexture then tex:SetColorTexture(c[1], c[2], c[3], a)
    else tex:SetTexture(c[1], c[2], c[3], a) end
end

local function newSlot(parent, w, h)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(w, h)
    b.bg = b:CreateTexture(nil, "BACKGROUND")
    b.bg:SetAllPoints(b)
    b.label = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    b.label:SetPoint("CENTER", b, "CENTER", 0, 0)
    b.label:SetSize(w - 10, h)
    if b.label.SetWordWrap then b.label:SetWordWrap(false) end  -- long lines trail off, not spill
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    return b
end

local center = newSlot(wheel, 120, 44)
center:SetPoint("CENTER", wheel, "CENTER", 0, 0)
ns.center = center

local slots = {}
ns.slots = slots
for i = 1, MAX do
    local b = newSlot(wheel, SLOT_W, SLOT_H)
    b:SetScript("OnClick", function(_, button)
        if button == "RightButton" then ns.Back() else ns.Pick(i) end
    end)
    b:SetScript("OnEnter", function() ns.Select(i) end)
    slots[i] = b
end
center:SetScript("OnClick", function() ns.Back() end)

-- The keys while open click this hidden button (a click binding keeps the hardware event).
-- Newer clients fire click bindings on key down (and again on up); older ones on up only,
-- with no `down` argument. Act once either way: on down, or on an up with no down before it.
local keys = CreateFrame("Button", "ForgeChatWheelKeys", wheel)
keys:RegisterForClicks("AnyUp", "AnyDown")
local sawDown = false
keys:SetScript("OnClick", function(_, action, down)
    if down then sawDown = true elseif sawDown and down == false then return end
    ns.Key(action)
end)
ns.keys = keys

local function items()
    local rings = ns.Rings()
    if ring then return rings[ring] and rings[ring].lines or {} end
    return rings
end

local function label(item)
    if not ring then return item.name or "?" end
    local text = ns.Fill(item.text, true)
    if text == "" and item.emote then text = "/" .. string.lower(item.emote) end
    if item.chan and string.upper(item.chan) == "YELL" then text = "|cffff6060Yell:|r " .. text end
    return text
end

function ns.Render()
    if ring and not ns.Rings()[ring] then ring, sel = nil, 1 end  -- e.g. /fcw delring while open
    local list = items()
    local n = math.min(#list, MAX)
    if sel > n then sel = math.max(n, 1) end
    for i = 1, MAX do
        local b = slots[i]
        if i <= n then
            local angle = math.pi / 2 - (i - 1) * 2 * math.pi / n  -- clockwise from the top
            b:ClearAllPoints()
            b:SetPoint("CENTER", wheel, "CENTER", RADIUS * math.cos(angle), RADIUS * math.sin(angle))
            b.label:SetText(label(list[i]))
            local on = i == sel
            paint(b.bg, on and BLUE or DARK, on and 0.95 or 0.8)
            b.label:SetTextColor(on and GOLD[1] or 1, on and GOLD[2] or 1, on and GOLD[3] or 1)
            b:Show()
        else
            b:Hide()
        end
    end
    paint(center.bg, DARK, 0.9)
    center.label:SetTextColor(GOLD[1], GOLD[2], GOLD[3])
    center.label:SetText(ring and (ns.Rings()[ring].name .. "\n|cffaaaaaaback|r") or "Chat wheel\n|cffaaaaaaclose|r")
end

local function bindKeys()
    if InCombatLockdown and InCombatLockdown() then return end
    for key, action in pairs(KEYS) do
        pcall(SetOverrideBindingClick, wheel, true, key, "ForgeChatWheelKeys", action)
    end
end

local function unbindKeys()
    if InCombatLockdown and InCombatLockdown() then return end
    if ClearOverrideBindings then ClearOverrideBindings(wheel) end
end

wheel:SetScript("OnHide", unbindKeys)  -- however it closes: a pick, Escape, /fcw

function ns.IsOpen() return wheel:IsShown() end

function ns.Open()
    if not db then return end
    ring, sel = nil, 1
    wheel:SetScale(db.profile.scale or 1)
    wheel:ClearAllPoints()
    if db.profile.at == "cursor" and GetCursorPosition then
        local x, y = GetCursorPosition()
        local s = wheel:GetEffectiveScale() or 1
        wheel:SetPoint("CENTER", UIParent, "BOTTOMLEFT", x / s, y / s)
    else
        wheel:SetPoint("CENTER", UIParent, "CENTER", 0, 0)
    end
    ns.Render()
    wheel:Show()
    bindKeys()
end

function ns.Close() wheel:Hide() end

function ns.Toggle()
    if ns.IsOpen() then ns.Close() else ns.Open() end
end

function ns.Select(i)
    sel = i
    ns.Render()
end

function ns.Pick(i)
    local list = items()
    local item = list[i]
    if not item then return end
    if ring then
        ns.Close()
        ns.Say(item)
    elseif item.talk then
        ns.Close()
        ns.Talk()
    elseif item.lines and #item.lines > 0 then
        ring, sel = i, 1
        ns.Render()
    else
        say(string.format("%s has no lines yet: /fcw add %d <text>", item.name or "that ring", i))
    end
end

function ns.Back()
    if ring then
        sel, ring = ring, nil
        ns.Render()
    else
        ns.Close()
    end
end

function ns.Key(action)
    local n = math.min(#items(), MAX)
    if action == "NEXT" then
        ns.Select(sel % math.max(n, 1) + 1)
    elseif action == "PREV" then
        ns.Select((sel - 2) % math.max(n, 1) + 1)
    elseif action == "PICK" then
        ns.Pick(sel)
    elseif action == "BACK" then
        ns.Back()
    elseif tonumber(action) then
        ns.Pick(tonumber(action))
    end
end

-- ---------------------------------------------------------------- /fcw

local function ringArg(arg)
    local idx, rest = string.match(arg, "^(%d+)%s+(.-)$")
    if not idx then idx, rest = string.match(arg, "^(%d+)$"), "" end
    idx = tonumber(idx)
    local rings = ns.Rings()
    if not idx or not rings[idx] then return nil, rest end
    return idx, rest
end

-- "/fcw add 1 Well met! /wave": a trailing /word is an emote, a leading ! yells.
local function parseLine(text)
    local line = {}
    local body, emote = string.match(text, "^(.-)%s+/(%a+)$")
    if not emote then emote = string.match(text, "^/(%a+)$"); body = "" end
    if emote then text, line.emote = body, string.upper(emote) end
    if string.sub(text, 1, 1) == "!" then
        line.chan = "YELL"
        text = string.gsub(string.sub(text, 2), "^%s+", "")
    end
    if text ~= "" then line.text = text end
    return (line.text or line.emote) and line or nil
end

local function list()
    for i, r in ipairs(ns.Rings()) do
        if r.talk then
            say(string.format("%d. %s (opens chat on the right channel)", i, r.name))
        else
            say(string.format("%d. %s", i, r.name or "?"))
            for j, line in ipairs(r.lines or {}) do
                local extra = (line.chan and (" [" .. string.lower(line.chan) .. "]") or "")
                    .. (line.emote and (" /" .. string.lower(line.emote)) or "")
                print(string.format("   %d.%d %s%s", i, j, line.text or "", extra))
            end
        end
    end
end

local HELP = "/fcw opens the wheel. Also: list, add <ring> <text> (end with /wave for an emote, "
    .. "start with ! to yell), del <ring> <line>, name <ring> <name>, newring <name>, delring <ring>, "
    .. "defaults, channel auto|say|yell|party|raid|instance_chat|battleground|guild, "
    .. "at cursor|center, scale <0.5-2>, char, account, reset"

SLASH_FORGECHATWHEEL1 = "/fcw"
SlashCmdList.FORGECHATWHEEL = function(input)
    if not db then return end
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd = string.lower(cmd or "")
    local p = db.profile
    if cmd == "" or cmd == "toggle" then
        ns.Toggle()
    elseif cmd == "open" then
        ns.Open()
    elseif cmd == "close" then
        ns.Close()
    elseif cmd == "list" then
        list()
    elseif cmd == "add" then
        local idx, text = ringArg(arg)
        local line = parseLine(text or "")
        if not idx or not line or ns.Rings()[idx].talk then
            say("usage: /fcw add <ring number> <text> (see /fcw list)")
            return
        end
        local r = editable()[idx]
        r.lines = r.lines or {}
        if #r.lines >= MAX then say(r.name .. " is full (" .. MAX .. " lines)"); return end
        table.insert(r.lines, line)
        say(string.format("added %d.%d to %s", idx, #r.lines, r.name))
    elseif cmd == "del" then
        local idx, rest = ringArg(arg)
        local j = tonumber(rest)
        local r = idx and ns.Rings()[idx]
        if not (r and j and r.lines and r.lines[j]) then
            say("usage: /fcw del <ring> <line> (see /fcw list)")
            return
        end
        local gone = table.remove(editable()[idx].lines, j)
        say("removed: " .. (gone.text or ("/" .. string.lower(gone.emote or "?"))))
    elseif cmd == "name" then
        local idx, name = ringArg(arg)
        if not idx or name == "" then say("usage: /fcw name <ring> <new name>"); return end
        editable()[idx].name = name
        say("ring " .. idx .. " is now " .. name)
    elseif cmd == "newring" then
        if arg == "" then say("usage: /fcw newring <name>"); return end
        local rings = editable()
        if #rings >= MAX then say("the wheel is full (" .. MAX .. " rings)"); return end
        table.insert(rings, { name = arg, lines = {} })
        say(string.format("added ring %d, %s: /fcw add %d <text>", #rings, arg, #rings))
    elseif cmd == "delring" then
        local idx = ringArg(arg)
        if not idx then say("usage: /fcw delring <ring>"); return end
        local gone = table.remove(editable(), idx)
        say("removed ring " .. (gone.name or "?"))
    elseif cmd == "defaults" then
        p.rings = false
        say("back to the built-in lines")
    elseif cmd == "channel" and CHANNELS[string.lower(arg)] then
        p.channel = string.lower(arg)
        say("lines without their own channel now go to " .. (p.channel == "auto"
            and "the group (/s solo, /p party, /raid, /i or /bg)" or p.channel))
    elseif cmd == "at" and (arg == "cursor" or arg == "center") then
        p.at = arg
        say("the wheel opens at the " .. arg)
    elseif cmd == "scale" and tonumber(arg) then
        p.scale = math.max(0.5, math.min(2, tonumber(arg)))
        say("scale " .. p.scale)
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings and lines")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings and lines")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset (and the built-in lines are back)")
    else
        say(HELP)
        say(string.format("now: channel %s (right now: %s), opens at the %s, %s lines, %s settings",
            p.channel, ns.Channel(), p.at, type(p.rings) == "table" and "your own" or "built-in",
            db:IsCharacter() and "character" or "account"))
    end
    if cmd == "delring" or cmd == "defaults" or cmd == "char" or cmd == "account" or cmd == "reset" then
        ring, sel = nil, 1  -- the rings moved under an open wheel: back to the top
    end
    if ns.IsOpen() then ns.Render() end
end

events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_REGEN_DISABLED")
events:RegisterEvent("PLAYER_REGEN_ENABLED")
events:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeChatWheelDB", "ForgeChatWheelCharDB", DEFAULTS)
            ns.db = db
        end
    elseif event == "PLAYER_REGEN_DISABLED" then
        -- The last moment override bindings can change: drop ours, the wheel stays clickable.
        if ClearOverrideBindings then pcall(ClearOverrideBindings, wheel) end
    elseif event == "PLAYER_REGEN_ENABLED" then
        -- Keys only while open; anything left over (closed mid-fight) is cleared.
        if ns.IsOpen() then bindKeys() else unbindKeys() end
    end
end)

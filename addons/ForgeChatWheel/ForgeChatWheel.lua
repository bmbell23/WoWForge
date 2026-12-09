-- ForgeChatWheel: a wheel of things to say. Open it (keybind under Key Bindings > AddOns,
-- or /fcw), pick a ring (Greetings, Rallies...), pick a line, and it's said on the right
-- channel: /s solo, /p in a party, /raid in a raid, /i or /bg in instance groups and
-- battlegrounds. A line can override that (rallies yell) and carry an emote (/wave).
--
-- Picking is a click or a key press, so /s and /y work outdoors (they need a hardware event).
-- If WoW still drops a line (no echo back), it lands in the chat box: Enter or A sends it.
-- Point at a slot to select it: the right stick, the mouse or a touch drag, by direction.
-- While the wheel is open (out of combat) these keys drive it: arrows and the D-pad move,
-- Enter / Space / A / right-stick click picks, 1-9 pick directly, Backspace / Escape / B go back.
-- In combat WoW blocks key overrides, so the wheel is mouse / touch only until combat ends.
--
-- The built-in lines live in Lines.lua; /fcw add|del|fav|name edits a saved copy in game.
-- A ring holds a big list of lines. Its wheel shows "Random" in the top slot (a line drawn from
-- the whole list that fits this character, never the same one twice running), then the lines
-- marked fav = true, up to 12 slots (ns.LinesFor). A line can be for one race or class only
-- (race = {...}, class = {...}): this character's favourites come first, then the generic ones.
-- Looks: our own art (Art\*.tga) is the base; with art = "blizzard" the game's own border,
-- icons and backgrounds go on top, each one optional (/fcw art forge turns them all off).
-- Settings are account-wide unless this character opts in with /fcw char.
local ADDON, ns = ...
local UI = ns.ForgeUI

local DEFAULTS = {
    at = "cursor",     -- where the wheel opens: "cursor" or "center"
    send = "auto",     -- "auto": say it, and if WoW drops it put it in the chat box instead;
                       -- "chat": always put it in the chat box for you to send
    scale = 1,
    art = "blizzard",  -- "blizzard": the game's own textures on top of ours; "forge": ours only
    channel = "auto",  -- "auto", or one chat type for every line that doesn't set its own
    rings = false,     -- false = Lines.lua; a table once edited in game. Never put the lines
                       -- themselves here: ForgeDB merges defaults into saved tables, so a
                       -- deleted line would come back on the next login.
}

BINDING_NAME_FORGECHATWHEEL_TOGGLE = "ForgeChatWheel: open (hold, aim, let go to say)"
BINDING_NAME_FORGECHATWHEEL_UNSTICK = "ForgeChatWheel: unstick (keys or chat jammed)"

-- WoW UI tones, constants not settings (README rule 6): Blizzard's gold, charcoal, warm bronze.
local GOLD = { 0.86, 0.70, 0.44 }  -- antique gold, not yellow (#17)
local DARK = { 0.05, 0.05, 0.06 }
local LIT = { 0.40, 0.27, 0.12 }   -- the selected slot when the wedge can't swing to it
local MAX, MAX_RINGS = 12, 8      -- slots on a line ring (Random + 11 favourites); on the category ring
local LINE_LIMIT = 200             -- a sane ceiling on a ring's list (the editor pages through it)
-- Sizes, at the wheel's natural scale (~1.9x what v1.2 had). ns.Open shrinks the whole frame
-- when the screen is too small, so nothing here has to change for that.
local K = 1.9
local RADIUS, SLOT_W, SLOT_H = 150 * K, 124 * K, 46 * K
local SLOT_GAP = 8                                  -- clear space between neighbouring slots
local DISC = 2 * RADIUS + 140 * K                   -- the wheel art's size on screen
local HUB = 116 * K
local BELOW = 140                                   -- under the disc: the preview (up to 4 lines) and the hint
local FONT_STEPS = { 20, 18, 16, 14, 12 }           -- slot text: biggest first, shrink to fit
local PREVIEW_SIZE, HINT_SIZE = 16, 13
local EDGE = 0.9                                    -- the wheel plus text may use this much of the screen
local ART = "Interface\\AddOns\\ForgeChatWheel\\Art\\"  -- made by scripts/make_wheel_art.py
ns.MAX, ns.MAX_RINGS, ns.LINE_LIMIT = MAX, MAX_RINGS, LINE_LIMIT
ns.RADIUS, ns.SLOT_H, ns.DISC, ns.BELOW = RADIUS, SLOT_H, DISC, BELOW

-- The game's own textures, by path. None of them can be checked offline for this client, so
-- each is optional: SetTexture says false (modern clients) or errors -> we hide it and our
-- own art shows alone. /fcw art forge hides them all. (A path a classic client lacks shows
-- as a green square, and that's what /fcw art forge is for.)
local BORDER = "Interface\\Minimap\\MiniMap-TrackingBorder"          -- the round gold ring
local MASK = "Interface\\CHARACTERFRAME\\TempPortraitAlphaMask"       -- circle mask (where SetMask exists)
local TOOLTIP_BG = "Interface\\Tooltips\\UI-Tooltip-Background"
local ICON_NONE = "Interface\\Icons\\INV_Misc_QuestionMark"
local ICON_HUB = "Interface\\Icons\\INV_Misc_GroupNeedMore"

-- Keys while the wheel is open. Unknown names (e.g. PAD* on a client without gamepad
-- support) are skipped.
local KEYS = {
    LEFT = "PREV", UP = "PREV", RIGHT = "NEXT", DOWN = "NEXT",
    PADDLEFT = "PREV", PADDUP = "PREV", PADDRIGHT = "NEXT", PADDDOWN = "NEXT",
    ENTER = "PICK", SPACE = "PICK", PAD1 = "PICK",
    BACKSPACE = "BACK", ESCAPE = "BACK", PAD2 = "BACK", PADRSTICK = "PICK",
}
for i = 1, 9 do KEYS[tostring(i)] = tostring(i) end
-- The right stick's directions as buttons (CVar GamePadStickAxisButtons, on while the wheel is
-- open): their release is a real key-up to WoW, so letting go of the stick can /s (#29).
for _, d in ipairs({ "UP", "DOWN", "LEFT", "RIGHT" }) do KEYS["PADRSTICK" .. d] = "STICK" end  -- (there's no key called "10")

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

local function say(msg) print("|cffc9a36aForgeChatWheel|r " .. msg) end

-- A little flight recorder (#17): what the wheel did, kept in the saved variables so a lockup can
-- be read back after the fact (/fcw log here, or the WoWForge report). Not in DEFAULTS: it's a list.
local LOG_MAX = 300
function ns.Log(what)
    local root = _G.ForgeChatWheelDB
    if type(root) ~= "table" then return end
    if type(root.log) ~= "table" then root.log = {} end
    local stamp = (date and date("%m-%d %H:%M:%S")) or ""
    local combat = (InCombatLockdown and InCombatLockdown()) and " [combat]" or ""
    root.log[#root.log + 1] = stamp .. combat .. " " .. tostring(what)
    while #root.log > LOG_MAX do table.remove(root.log, 1) end
end

-- Put a Blizzard texture on `tex` (optionally tinted), or hide it. Returns whether it shows.
function ns.Blizzard(tex, path, tint)
    if not (db and db.profile.art == "blizzard") then tex:Hide(); return false end
    local ok, res = pcall(tex.SetTexture, tex, path)
    if not ok or res == false then tex:Hide(); return false end
    if tex.SetVertexColor then
        if tint then tex:SetVertexColor(tint[1], tint[2], tint[3], tint[4]) else tex:SetVertexColor(1, 1, 1, 1) end
    end
    tex:Show()
    return true
end

local function copy(t)
    local out = {}
    for k, v in pairs(t) do out[k] = type(v) == "table" and copy(v) or v end
    return out
end

-- ---------------------------------------------------------------- which lines fit this character

-- This character's race and class tokens (UnitRace / UnitClass, 2nd result).
function ns.Me()
    local race, class
    if UnitRace then race = select(2, UnitRace("player")) end
    if UnitClass then class = select(2, UnitClass("player")) end
    return race, class
end

local function wanted(list)  -- a non-empty table of tokens, else nil (= no filter)
    return type(list) == "table" and #list > 0 and list or nil
end

local function listed(list, token)
    if not token then return false end
    token = string.lower(token)
    for _, v in ipairs(list) do
        if string.lower(tostring(v)) == token then return true end
    end
    return false
end

-- false: not for this character; "mine": a race/class line that fits; "all": for everyone.
function ns.Fits(line)
    local races, classes = wanted(line.race), wanted(line.class)
    if not (races or classes) then return "all" end
    local race, class = ns.Me()
    if races and not listed(races, race) then return false end
    if classes and not listed(classes, class) then return false end
    return "mine"
end

-- The lines of a ring (a ring table or its index) that fit this character: race/class ones
-- first, then the rest, each in list order. onlyFavs keeps just the favourites. No cap.
function ns.PoolFor(r, onlyFavs)
    if type(r) == "number" then r = ns.Rings()[r] end
    local mine, rest = {}, {}
    for _, line in ipairs(r and r.lines or {}) do
        local fit = ns.Fits(line)
        if fit and (line.fav or not onlyFavs) then
            local group = fit == "mine" and mine or rest
            group[#group + 1] = line
        end
    end
    for _, line in ipairs(rest) do mine[#mine + 1] = line end
    return mine
end

function ns.FavsFor(r) return ns.PoolFor(r, true) end

-- "Random" stands in the top slot of a line ring; picking it says a random line of the pool.
local RANDOM = { random = true }
ns.RANDOM = RANDOM

-- What the wheel shows for a ring: Random, then this character's favourites (theirs first),
-- up to MAX slots. Nothing at all when no line fits (so the ring can't be opened).
function ns.LinesFor(r)
    if #ns.PoolFor(r) == 0 then return {} end
    local out = { RANDOM }
    for _, line in ipairs(ns.FavsFor(r)) do
        if #out < MAX then out[#out + 1] = line end
    end
    return out
end

-- A random line of the ring's pool, never the one drawn last (when there's another to draw).
local lastRandom
local function lineKey(line) return (line.label or "") .. "|" .. (line.text or "") .. "|" .. (line.emote or "") .. "|" .. (line.me or "") end
function ns.RandomLine(r)
    local pool = ns.PoolFor(r)
    if #pool == 0 then return nil end
    local choices = {}
    for _, line in ipairs(pool) do
        if lineKey(line) ~= lastRandom then choices[#choices + 1] = line end
    end
    if #choices == 0 then choices = pool end
    local line = choices[math.random(#choices)]
    lastRandom = lineKey(line)
    return line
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
ns.Editable = editable

-- ---------------------------------------------------------------- what gets said, where

-- A friendly target who isn't in the group can't hear /p: talk to them on /s (#17).
function ns.TalkingToStranger()
    if not (UnitExists and UnitExists("target")) then return false end
    if UnitIsUnit and UnitIsUnit("target", "player") then return false end
    if not (UnitIsFriend and UnitIsFriend("player", "target")) then return false end
    if UnitInParty and UnitInParty("target") then return false end
    if UnitInRaid and UnitInRaid("target") then return false end
    if UnitPlayerOrPetInParty and UnitPlayerOrPetInParty("target") then return false end
    return true
end

function ns.GroupChannel()
    if ns.TalkingToStranger() then return "SAY" end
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

-- Home cities by race token (%h).
local HOME = {
    Human = "Stormwind", Dwarf = "Ironforge", Gnome = "Gnomeregan", NightElf = "Darnassus",
    Draenei = "the Exodar", Worgen = "Gilneas", Pandaren = "the Wandering Isle",
    VoidElf = "Telogrus", LightforgedDraenei = "the Vindicaar", DarkIronDwarf = "Shadowforge City",
    KulTiran = "Boralus", Mechagnome = "Mechagon", Dracthyr = "the Forbidden Reach",
    EarthenDwarf = "Dornogal",
}

local function try(fn, ...)  -- a missing or failing API gives nil, never an error
    if type(fn) ~= "function" then return nil end
    local ok, a = pcall(fn, ...)
    if ok then return a end
    return nil
end

local function nonEmpty(v) return type(v) == "string" and v ~= "" and v or nil end

-- What each % code stands for right now. A function returns nil for "no answer": the fallback.
local function code(c, preview)
    local targetIsPlayer = try(UnitExists, "target") and try(UnitIsPlayer, "target")
    if c == "t" then
        return (try(UnitExists, "target") and nonEmpty(try(UnitName, "target"))) or (preview and "<target>" or "friend")
    elseif c == "n" then
        return nonEmpty(try(UnitName, "player")) or "friend"
    elseif c == "r" then
        return nonEmpty(try(UnitRace, "player")) or "traveller"
    elseif c == "c" then
        local v = nonEmpty(try(UnitClass, "player"))
        return v and string.lower(v) or "adventurer"
    elseif c == "R" then
        return (targetIsPlayer and nonEmpty(try(UnitRace, "target"))) or "stranger"
    elseif c == "C" then
        local v = targetIsPlayer and nonEmpty(try(UnitClass, "target"))
        return v and string.lower(v) or "wanderer"
    elseif c == "z" then
        return nonEmpty(try(GetRealZoneText)) or nonEmpty(try(GetZoneText)) or "these parts"
    elseif c == "g" then
        local sex = try(UnitSex, "player")
        return sex == 2 and "lad" or sex == 3 and "lass" or "friend"
    elseif c == "p" or c == "e" or c == "m" then  -- his/her, he/she, him/her (for /e actions)
        local sex = try(UnitSex, "player")
        local set = sex == 2 and { p = "his", e = "he", m = "him" }
            or sex == 3 and { p = "her", e = "she", m = "her" }
            or { p = "their", e = "they", m = "them" }
        return set[c]
    elseif c == "h" then
        local race = ns.Me()
        return HOME[race or ""] or "home"
    end
    return nil  -- not one of ours: left as typed
end

-- Fills the % codes (see Lines.lua). preview = true is for the wheel: "<target>" with no target.
function ns.Fill(text, preview)
    return (string.gsub(text or "", "%%(%a)", function(c) return code(c, preview) end))
end

-- The wording of a line for this character: the most specific of its variants (race + class, then
-- class, then race), else its text. Variant keys: "ROGUE", "Dwarf", "Dwarf ROGUE" (any case).
local function bestOf(variants, fallback)
    if type(variants) == "table" then
        local race, class = ns.Me()
        local want = {}
        if race and class then want[#want + 1] = race .. " " .. class end
        if class then want[#want + 1] = class end
        if race then want[#want + 1] = race end
        local have = {}
        for k, v in pairs(variants) do have[string.lower(tostring(k))] = v end
        for _, k in ipairs(want) do
            local v = have[string.lower(k)]
            if nonEmpty(v) then return v end
        end
    end
    return fallback
end

-- The custom /e action of a line for this character (me / me_variants), filled in; nil if none.
function ns.Action(line, preview)
    local me = bestOf(line.me_variants, line.me)
    if not nonEmpty(me) then return nil end
    return ns.Fill(me, preview)
end

function ns.Text(line)
    if type(line.variants) == "table" then
        local race, class = ns.Me()
        local want = {}
        if race and class then want[#want + 1] = race .. " " .. class end
        if class then want[#want + 1] = class end
        if race then want[#want + 1] = race end
        local have = {}
        for k, v in pairs(line.variants) do have[string.lower(tostring(k))] = v end
        for _, k in ipairs(want) do
            local v = have[string.lower(k)]
            if nonEmpty(v) then return v end
        end
    end
    return line.text
end

local function variantCount(line)
    local n = 0
    if type(line.variants) == "table" then for _ in pairs(line.variants) do n = n + 1 end end
    return n
end
ns.VariantCount = variantCount

-- WoW's chat limit is 255 characters. A longer line goes out as two messages: split after the
-- last sentence end that fits, else at the last space, else hard at 255. Returns { text } or
-- { first, second } (the second is cut to 255 too, so it is never more than two).
local CHAT_MAX = 255
ns.CHAT_MAX = CHAT_MAX
function ns.Split(text, max)
    local CHAT_MAX = max or CHAT_MAX
    text = text or ""
    if string.len(text) <= CHAT_MAX then return { text } end
    local cut
    for i = CHAT_MAX, 1, -1 do
        local ch = string.sub(text, i, i)
        if (ch == "." or ch == "!" or ch == "?") and string.sub(text, i + 1, i + 1) == " " then cut = i; break end
    end
    local first, rest
    if cut then
        first, rest = string.sub(text, 1, cut), string.sub(text, cut + 1)
    else
        for i = CHAT_MAX + 1, 1, -1 do
            if string.sub(text, i, i) == " " then cut = i - 1; break end
        end
        if cut and cut > 0 then
            first, rest = string.sub(text, 1, cut), string.sub(text, cut + 1)
        else
            first, rest = string.sub(text, 1, CHAT_MAX), string.sub(text, CHAT_MAX + 1)
        end
    end
    rest = string.gsub(rest, "^%s+", "")
    if string.len(rest) > CHAT_MAX then
        rest = string.sub(rest, 1, CHAT_MAX)
        local space
        for i = CHAT_MAX, 1, -1 do if string.sub(rest, i, i) == " " then space = i; break end end
        if space and space > CHAT_MAX / 2 then rest = string.sub(rest, 1, space - 1) end
    end
    first = string.gsub(first, "%s+$", "")
    return { first, rest }
end

-- What a line says right now, as one string (preview) ...
function ns.Spoken(line, preview) return ns.Fill(ns.Text(line), preview) end

-- ---------------------------------------------------------------- sending, and noticing when it didn't
-- WoW can drop an addon's chat without an error (#17: emotes went out, /s lines didn't).
-- So every line we send has to come back to us as a CHAT_MSG_* echo; if it doesn't, or WoW
-- reports the action blocked, the line goes into the chat box and Enter sends it.
local debugOn = false
local pending = {}     -- the messages we're waiting to see echoed: { { text, chan }, ... }
local queued           -- a second half waiting for the first to be sent from the chat box: { text, chan, after }
local told = false     -- the "press Enter" hint, once a session
ns.ECHO_EVENTS = {
    "CHAT_MSG_SAY", "CHAT_MSG_YELL", "CHAT_MSG_EMOTE", "CHAT_MSG_PARTY", "CHAT_MSG_PARTY_LEADER",
    "CHAT_MSG_RAID", "CHAT_MSG_RAID_LEADER", "CHAT_MSG_INSTANCE_CHAT",
    "CHAT_MSG_INSTANCE_CHAT_LEADER", "CHAT_MSG_BATTLEGROUND", "CHAT_MSG_BATTLEGROUND_LEADER",
    "CHAT_MSG_GUILD",
}

local function debug(msg) if debugOn then say("|cffaaaaaadebug:|r " .. msg) end end

local function sendFn()
    return (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
end

function ns.ToChatBox(text, chan)
    local line = (SLASH[chan] or "/s ") .. text
    if ChatFrame_OpenChat then
        ChatFrame_OpenChat(line)
        if not told then
            told = true
            say("WoW didn't let me say that for you, so it's in the chat box: press Enter to send. "
                .. "/fcw send chat skips the try next time.")
        end
    else
        say("couldn't send or open chat; type: " .. line)
    end
end

-- Whatever hasn't come back goes into the chat box, in order: the first now, the rest (a long
-- line's second half) once the first has been sent from there (its echo, see ns.Echo).
function ns.Fallback(why)
    local left = pending
    pending = {}
    if #left == 0 then return end
    for _, p in ipairs(left) do
        debug(string.format("%q on %s wasn't said (%s)", p.text, p.chan, why))
    end
    ns.Log(string.format("not said on %s: %s", tostring(left[1].chan), tostring(why)))
    -- Never pop the chat box on its own (#29): an open chat box swallows every key, which is
    -- what jammed the keybinds until /reload. Only /fcw send chat asks for it.
    if db and db.profile.send == "chat" then
        ns.ToChatBox(left[1].text, left[1].chan)
        if left[2] then queued = { text = left[2].text, chan = left[2].chan, after = left[1].text } end
    elseif not told then
        told = true
        say("WoW didn't let a line out (" .. tostring(why) .. "). Nothing's stuck; /fcw log has the details.")
    end
end

function ns.Echo(text)
    if #pending == 0 and not queued then return end
    for i, p in ipairs(pending) do
        local ok, same = pcall(function() return text == p.text end)  -- text may be protected
        if ok and same then
            debug("echoed on " .. p.chan)
            table.remove(pending, i)
            return
        end
    end
    if queued then
        local ok, same = pcall(function() return text == queued.after end)
        if ok and same then
            local q = queued
            queued = nil
            ns.ToChatBox(q.text, q.chan)
        end
    end
end

-- What triggered the current pick: a click/tap or key is a hardware event to WoW, a stick
-- release is not, and /s and /y outdoors need one (else WoW blocks the addon, #17).
ns.via = "click"
local NEEDS_PRESS = { SAY = true, YELL = true, CHANNEL = true }

-- Sends one message: the same path for every part of a line.
local function sendOne(text, chan)
    local mine = { text = text, chan = chan }
    pending[#pending + 1] = mine
    local ok, err = pcall(sendFn(), text, chan)
    if not ok then
        ns.Fallback("error: " .. tostring(err))
        return false
    end
    if C_Timer and C_Timer.After then
        C_Timer.After(1.5, function()
            for _, p in ipairs(pending) do
                if p == mine then ns.Fallback("no echo in 1.5s"); return end
            end
        end)
    end
    return true
end

function ns.Say(line)
    local parts = ns.Split(ns.Spoken(line))
    local chan = ns.Channel(line)
    queued, pending = nil, {}
    -- The custom /e action follows the words (the speaking animation plays first), unless
    -- me_before; /e needs no press (#29).
    local action = ns.Action(line)
    if action and line.me_before then sendOne(string.sub(action, 1, CHAT_MAX), "EMOTE") end
    if parts[1] ~= "" then
        if db.profile.send == "chat" then
            ns.ToChatBox(parts[1], chan)
            if parts[2] then queued = { text = parts[2], chan = chan, after = parts[1] } end
        else
            -- Both halves go out inside this one click (a hardware event), in order.
            for _, part in ipairs(parts) do
                if not sendOne(part, chan) then break end
            end
        end
    end
    if action and not line.me_before then sendOne(string.sub(action, 1, CHAT_MAX), "EMOTE") end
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
wheel:SetSize(DISC, DISC + BELOW)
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

-- Text sizes. The font file and its outline flags come from the client's own GameFontNormal
-- (the path differs by client and locale); every call is guarded, since an older client may lack
-- any of them, and then the text just stays at the template's size.
local function fontOf(name)
    local obj = _G[name]
    if obj and obj.GetFont then
        local ok, path, _, flags = pcall(obj.GetFont, obj)
        if ok and path then return path, flags or "" end
    end
end

local function setFont(fs, size, from)
    if not fs.SetFont then return false end
    local path, flags = fontOf(from or "GameFontNormal")
    if not path and from then path, flags = fontOf("GameFontNormal") end
    if not path then return false end
    local ok = pcall(fs.SetFont, fs, path, size, flags)
    return ok
end

local function plain(text)  -- the text as it reads, without |cAARRGGBB ... |r colour codes
    return (string.gsub(string.gsub(text or "", "|c%x%x%x%x%x%x%x%x", ""), "|r", ""))
end

-- A FontString nobody sees, to measure single words with (a label's own GetStringWidth may be
-- the wrapped width or the unwrapped one, depending on the client).
local meas

-- Put `text` in `fs` (a wrapped label `w` wide) at the biggest size of FONT_STEPS that fits in `h`
-- and doesn't overflow `w` on its longest unbreakable word. Returns the size used.
local function fitText(fs, text, w, h)
    local longest = ""
    for word in string.gmatch(plain(text), "%S+") do
        if string.len(word) > string.len(longest) then longest = word end
    end
    local used
    if fs.SetWidth then fs:SetWidth(w) end
    for _, size in ipairs(FONT_STEPS) do
        used = size
        setFont(fs, size)
        if fs.SetShadowOffset then fs:SetShadowOffset(1, -1) end
        fs:SetText(text)
        local ok = true
        local sh = fs.GetStringHeight and fs:GetStringHeight()
        if type(sh) == "number" and sh > h then ok = false end
        if ok and meas and longest ~= "" then
            setFont(meas, size)
            meas:SetText(longest)
            local sw = meas.GetStringWidth and meas:GetStringWidth()
            if type(sw) == "number" and sw > w then ok = false end
        end
        if ok then break end
    end
    return used
end

local function newSlot(parent, w, h)
    local b = CreateFrame("Button", nil, parent)
    b:SetSize(w, h)
    b.bg = b:CreateTexture(nil, "BACKGROUND")
    b.bg:SetAllPoints(b)
    b.label = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    b.label:SetPoint("CENTER", b, "CENTER", 0, 0)
    b.label:SetWidth(w - 6)
    if b.label.SetHeight then b.label:SetHeight(0) end            -- as tall as the text (so we can measure it)
    if b.label.SetWordWrap then b.label:SetWordWrap(true) end
    if b.label.SetJustifyH then b.label:SetJustifyH("CENTER") end
    if b.label.SetShadowOffset then b.label:SetShadowOffset(1, -1) end
    b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    return b
end

-- The art: a charcoal disc with a bronze and gold rim (ours, the base), a highlight wedge that
-- swings to the selected slot (Texture:SetRotation; without it the slot itself lights up), and a
-- hub in the middle. Blizzard's ring and icons sit on top of those (see ns.Blizzard).

-- A round badge: an icon inside Blizzard's minimap-button ring. The ring texture is a 64px square
-- with the ring in its top left (the classic minimap button: 53px border, icon at 7,-5 of a
-- 31px button), so it's scaled from the ring's size D and hung from the icon's centre.
local function newBadge(parent, D, alpha)
    local s = D / 32
    local b = { s = s }
    b.icon = parent:CreateTexture(nil, "ARTWORK")
    b.icon:SetSize(18 * s, 18 * s)
    b.icon:SetTexCoord(0.07, 0.93, 0.07, 0.93)
    b.icon:SetAlpha(alpha or 1)
    b.border = parent:CreateTexture(nil, "OVERLAY")
    b.border:SetSize(53 * s, 53 * s)
    b.border:SetPoint("TOPLEFT", b.icon, "CENTER", -17 * s, 15 * s)
    b.icon:Hide()
    b.border:Hide()
    return b
end

-- Show `path` in the badge; false (and hidden) if Blizzard art is off or the path won't load.
local function setBadge(b, path)
    local on = ns.Blizzard(b.icon, path)
    if on and b.icon.SetMask then pcall(b.icon.SetMask, b.icon, MASK) end
    if on then ns.Blizzard(b.border, BORDER) else b.border:Hide() end
    return on
end
meas = wheel:CreateFontString(nil, "OVERLAY", "GameFontNormal")
meas:SetPoint("TOPLEFT", wheel, "TOPLEFT", 0, 0)
meas:SetAlpha(0)
local disc = wheel:CreateTexture(nil, "BACKGROUND")   -- the fill: 256px, a smooth gradient
disc:SetTexture(ART .. "disc")
disc:SetSize(DISC, DISC)
disc:SetPoint("CENTER", wheel, "CENTER", 0, BELOW / 2)
local rim = wheel:CreateTexture(nil, "ARTWORK")        -- the gold rim: its own 1024px file, so it stays crisp
rim:SetTexture(ART .. "rim")
rim:SetSize(DISC, DISC)
rim:SetPoint("CENTER", disc, "CENTER", 0, 0)
local wedge = wheel:CreateTexture(nil, "BORDER")
wedge:SetSize(DISC, DISC)
wedge:SetPoint("CENTER", disc, "CENTER", 0, 0)
local canSpin = wedge.SetRotation ~= nil
ns.wedge = wedge

local center = newSlot(wheel, HUB, HUB)
center:SetPoint("CENTER", disc, "CENTER", 0, 0)
center.hub = center:CreateTexture(nil, "BORDER")
center.hub:SetTexture(ART .. "hub")
center.hub:SetAllPoints(center)
center.badge = newBadge(center, 104 * K, 0.3)       -- a faint portrait of the ring behind the words
center.badge.icon:SetPoint("CENTER", center, "CENTER", 0, 0)
ns.center = center

-- Under the disc: the whole selected line (the slots only have room for the start of it),
-- and how to drive the wheel.
local previewBg = wheel:CreateTexture(nil, "BACKGROUND")
local preview = wheel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
preview:SetPoint("TOP", disc, "BOTTOM", 0, -6)
preview:SetWidth(DISC - 20)
setFont(preview, PREVIEW_SIZE, "GameFontHighlight")
previewBg:SetPoint("TOPLEFT", preview, "TOPLEFT", -8, 4)
previewBg:SetPoint("BOTTOMRIGHT", preview, "BOTTOMRIGHT", 8, -4)
ns.preview = preview
local hint = wheel:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
hint:SetPoint("TOP", preview, "BOTTOM", 0, -8)
hint:SetWidth(DISC)
setFont(hint, HINT_SIZE, "GameFontDisableSmall")
-- (the keyboard keys A/B-style still work, they just aren't advertised: Brandon's setup has no A/B)
ns.HINT = "Right stick: point and let go   |   Click or tap to pick   |   Right-click: back   |   /fcw edit"
-- WoW only lets an addon /say or /yell straight after a real press, and letting go of a
-- stick isn't one. So in a line ring the stick aims and the wheel key (or a tap) says it.
ns.HINT_LINES = "Right stick: aim and let go   |   Click, tap or wheel key: say it   |   Right-click: back"
hint:SetText(ns.HINT)
ns.hint = hint

local slots = {}
ns.slots = slots
for i = 1, MAX do
    local b = newSlot(wheel, SLOT_W, SLOT_H)
    b.badge = newBadge(b, 34 * K)
    b.badge.icon:SetPoint("CENTER", b, "LEFT", 22 * K, 0)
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
    if action == "STICK" then
        if down == false then ns.StickButtonUp() end
        return
    end
    if down then sawDown = true elseif sawDown and down == false then return end
    ns.Key(action)
end)
ns.keys = keys

local function items()
    local rings = ns.Rings()
    if ring then return rings[ring] and ns.LinesFor(rings[ring]) or {} end
    return rings
end

local function cap() return ring and MAX or MAX_RINGS end  -- slots on this ring

-- How wide a slot can be on an n-slot ring: as wide as it gets, but never touching a neighbour.
-- Neighbours near the top and bottom sit side by side (so they limit the width), the ones at the
-- sides sit one above the other (so they don't). Worked out from the slots' real positions.
local widths = {}
local function slotWidth(n)
    if widths[n] then return widths[n] end
    local w = SLOT_W
    for i = 1, n do
        for j = i + 1, n do
            local ai, aj = (i - 1) * 2 * math.pi / n, (j - 1) * 2 * math.pi / n
            local dx = math.abs(RADIUS * (math.sin(ai) - math.sin(aj)))
            local dy = math.abs(RADIUS * (math.cos(ai) - math.cos(aj)))
            if dy < SLOT_H + SLOT_GAP then w = math.min(w, dx - SLOT_GAP) end
        end
    end
    widths[n] = math.floor(w)
    return widths[n]
end
ns.SlotWidth = slotWidth

local function label(item)
    if item.random then return "Random" end
    if not ring then return item.name or "?" end
    local text = nonEmpty(item.label)
    if not text then
        text = ns.Spoken(item, true)
        if string.len(text) > 28 then
            local cut = string.sub(text, 1, 28)
            local space
            for i = 28, 14, -1 do if string.sub(cut, i, i) == " " then space = i; break end end
            text = string.gsub(string.sub(cut, 1, (space or 29) - 1), "[%s,;:]+$", "") .. "..."
        end
    end
    if text == "" and item.emote then text = "/" .. string.lower(item.emote) end
    if text == "" and nonEmpty(item.me) then text = "/e " .. item.me end
    if item.chan and string.upper(item.chan) == "YELL" then text = "|cffff6060Yell:|r " .. text end
    return text
end

function ns.Render()
    if ring and not ns.Rings()[ring] then ring, sel = nil, 1 end  -- e.g. /fcw delring while open
    local list = items()
    local n = math.min(#list, cap())
    if sel > n then sel = math.max(n, 1) end
    local w = slotWidth(math.max(n, 1))
    for i = 1, MAX do
        local b = slots[i]
        if i <= n then
            local angle = math.pi / 2 - (i - 1) * 2 * math.pi / n  -- clockwise from the top
            b:ClearAllPoints()
            b:SetPoint("CENTER", disc, "CENTER", RADIUS * math.cos(angle), RADIUS * math.sin(angle))
            b:SetSize(w, SLOT_H)
            -- Top ring: the category's icon in its Blizzard ring, left of the name.
            local iconOn = false
            if ring then b.badge.icon:Hide(); b.badge.border:Hide()
            else iconOn = setBadge(b.badge, list[i].icon or ICON_NONE) end
            b.label:ClearAllPoints()
            b.label:SetPoint("CENTER", b, "CENTER", iconOn and 20 * K or 0, 0)
            local boxW = iconOn and w - 50 * K or w - 8
            b.label:SetWidth(boxW)
            fitText(b.label, label(list[i]), boxW, SLOT_H - 8)
            local on = i == sel
            if on and canSpin then
                wedge:SetTexture(ART .. "wedge" .. n)
                wedge:SetRotation(angle - math.pi / 2)
            end
            -- With the spinning wedge the slots stay clear; without it they light up.
            paint(b.bg, on and LIT or DARK, canSpin and 0 or (on and 0.95 or 0.6))
            b.label:SetTextColor(on and GOLD[1] or 1, on and GOLD[2] or 1, on and GOLD[3] or 1)
            b:Show()
        else
            b:Hide()
        end
    end
    paint(center.bg, DARK, 0)
    -- The hub: no words at the top level, just the selected category's icon; inside a ring, its name.
    -- No icon in the hub: Brandon found it ugly at the 1.4 size. Just the ring name inside a ring.
    center.badge.icon:Hide()
    center.badge.border:Hide()
    hint:SetText(ring and ns.HINT_LINES or ns.HINT)
    if not ns.Blizzard(previewBg, TOOLTIP_BG, { 0.05, 0.05, 0.06, 0.8 }) then
        if previewBg.SetVertexColor then previewBg:SetVertexColor(1, 1, 1, 1) end
        paint(previewBg, DARK, 0.55)
        previewBg:Show()
    end
    wedge:SetShown(canSpin and n > 0)
    center.label:SetTextColor(GOLD[1], GOLD[2], GOLD[3])
    local item = list[sel]
    if not item then
        preview:SetText(ring and "No lines yet: /fcw edit" or "")
    elseif item.random then
        local k = #ns.PoolFor(ns.Rings()[ring])
        preview:SetText(string.format("Random: one of %d line%s", k, k == 1 and "" or "s"))
    elseif ring then
        local chan = ns.Channel(item)
        preview:SetText("|cffaaaaaa" .. (SLASH[chan] or chan) .. "|r" .. ns.Spoken(item, true)
            .. (item.emote and ("  |cffaaaaaa/" .. string.lower(item.emote) .. "|r") or "")
            .. (ns.Action(item, true) and ("\n|cffaaaaaa/e " .. ns.Action(item, true) .. "|r") or ""))
    elseif item.talk then
        preview:SetText("Opens the chat box on " .. (SLASH[ns.Channel()] or "/s "))
    else
        local k = item.lines and #ns.PoolFor(item) or 0
        preview:SetText(string.format("%s: %d line%s", item.name or "?", k, k == 1 and "" or "s"))
    end
    if ring then
        fitText(center.label, ns.Rings()[ring].name or "?", HUB - 36, HUB / 2)
    else
        center.label:SetText("")
    end
end

local bound = false
local function bindKeys()
    if InCombatLockdown and InCombatLockdown() then return end
    for key, action in pairs(KEYS) do
        pcall(SetOverrideBindingClick, wheel, true, key, "ForgeChatWheelKeys", action)
    end
    bound = true
end

local function unbindKeys()
    if InCombatLockdown and InCombatLockdown() then
        if bound then ns.Log("keys still bound: in combat, cleared after") end
        return
    end
    if ClearOverrideBindings then pcall(ClearOverrideBindings, wheel) end
    bound = false
end
function ns.KeysBound() return bound end

-- Pointing picks a slot: the direction from the wheel's centre, not the exact button.
-- So a mouse, a touch drag, a stick driving the cursor, or WoW's own gamepad stick all work.
function ns.Point(dx, dy, dead)
    local len = math.sqrt(dx * dx + dy * dy)
    if len < (dead or 0) then return end
    local n = math.min(#items(), cap())
    if n < 1 then return end
    local step = 2 * math.pi / n
    local from_top = (math.pi / 2 - math.atan2(dy, dx)) % (2 * math.pi)  -- clockwise
    local i = math.floor(from_top / step + 0.5) % n + 1
    if i ~= sel then ns.Select(i) end
end

local lastX, lastY
wheel:SetScript("OnUpdate", function()
    if not GetCursorPosition then return end
    local x, y = GetCursorPosition()
    if x == lastX and y == lastY then return end  -- only when the cursor moves: keys still work
    lastX, lastY = x, y
    local cx, cy = disc:GetCenter()
    if not cx then return end
    local s = wheel:GetEffectiveScale() or 1
    ns.Point(x / s - cx, y / s - cy, 40 * K)
end)

-- WoW's own gamepad mode: the right stick points (any stick but movement, names vary).
-- Like other wheel pickers: push toward a slot, let the stick go, and that's the pick.
local STICKS = { Right = true, Camera = true, Look = true, Cursor = true }
local PUSH, LETGO = 0.5, 0.25
local stickSeen, aimed = nil, false
function ns.Stick(stick, x, y, len)
    if stick ~= stickSeen then stickSeen = stick; debug("gamepad stick: " .. tostring(stick)) end
    if not STICKS[stick] then return end
    len = len or math.sqrt(x * x + y * y)
    if len > PUSH then
        ns.Point(x, y, 0)
        aimed = true
        if ring then ns.aimedLine = true end
        ns.stickLen = len
    elseif aimed and len < LETGO then
        aimed = false
        ns.stickLen = len
        if ns.NeedsPress(sel) then return end  -- the stick button's release (a real key-up) says it
        ns.via = "stick"
        local ok, err = pcall(ns.Pick, sel)
        ns.via = "click"
        if not ok and geterrorhandler then geterrorhandler()(err) end
    end
end
if wheel.EnableGamePadStick then
    wheel:SetScript("OnGamePadStick", function(_, stick, x, y, len) ns.Stick(stick, x, y, len) end)
end
local function useStick(on)
    if wheel.EnableGamePadStick then pcall(wheel.EnableGamePadStick, wheel, on) end
end

-- How far the right stick is pushed right now, from the gamepad itself if the client can say.
function ns.RightStickLen()
    if C_GamePad and C_GamePad.GetActiveDeviceID and C_GamePad.GetDeviceMappedState then
        local ok, state = pcall(function() return C_GamePad.GetDeviceMappedState(C_GamePad.GetActiveDeviceID()) end)
        local st = ok and type(state) == "table" and type(state.sticks) == "table" and state.sticks[2]
        if type(st) == "table" and type(st.len) == "number" then return st.len end
    end
    return ns.stickLen or 0
end

-- A right-stick direction button let go. Sliding round the rim lets go of one direction while
-- the stick is still out, so only a real return to the middle counts.
function ns.StickButtonUp()
    if not (ns.IsOpen() and ring and ns.aimedLine and items()[sel]) then return end
    if ns.RightStickLen() > PUSH then return end
    if not ns.NeedsPress(sel) then return end  -- the stick's own let-go already picked it
    ns.Log("stick button says slot " .. tostring(sel))
    ns.via = "key"
    ns.Pick(sel)
    ns.via = "click"
end

-- While the wheel is open the stick's directions are buttons too; put the player's setting back after.
local axisWas
local function axisButtons(on)
    if not (GetCVar and SetCVar) then return end
    if on then
        local ok, v = pcall(GetCVar, "GamePadStickAxisButtons")
        if ok and v ~= nil then axisWas = v; pcall(SetCVar, "GamePadStickAxisButtons", "1") end
    elseif axisWas ~= nil then
        pcall(SetCVar, "GamePadStickAxisButtons", axisWas)
        axisWas = nil
    end
end
ns.AxisButtons = axisButtons

wheel:SetScript("OnHide", function()  -- however it closes: a pick, Escape, /fcw
    unbindKeys()
    useStick(false)
    axisButtons(false)
    ns.held, ns.aimedLine = false, false
    ns.Log("closed")
end)

-- The way out of any jam (#17): wheel shut, our keys and the stick handed back, chat box shut.
function ns.Unstick()
    ns.Log("unstick")
    wheel:Hide()
    useStick(false)
    if InCombatLockdown and InCombatLockdown() then
        say("in combat: keys come back the moment it ends.")
    elseif ClearOverrideBindings then
        pcall(ClearOverrideBindings, wheel)
        bound = false
    end
    pending, queued = {}, nil
    local box = ChatEdit_GetActiveWindow and ChatEdit_GetActiveWindow()
    if box then
        if box.SetText then box:SetText("") end
        if ChatEdit_DeactivateChat then pcall(ChatEdit_DeactivateChat, box)
        elseif box.ClearFocus then box:ClearFocus() end
    end
    say("unstuck: wheel closed, keys and stick handed back.")
end

-- Belt and braces: keys bound with no wheel showing is a jam, so let go of them (checked each second).
local watch = CreateFrame("Frame")
local since = 0
local function watchdog(_, dt)
    since = since + (dt or 0)
    if since < 1 then return end
    since = 0
    if bound and not wheel:IsShown() and not (InCombatLockdown and InCombatLockdown()) then
        ns.Log("watchdog: keys bound with the wheel shut, released")
        unbindKeys()
        useStick(false)
    end
end
watch:SetScript("OnUpdate", watchdog)
ns.Watch = function() since = 1; watchdog(watch, 0) end

function ns.IsOpen() return wheel:IsShown() end

-- The scale to open at: the player's (/fcw scale) but never so big that the wheel and its text
-- take more than EDGE of the screen's height or width.
function ns.FitScale(want)
    local scale = want or 1
    local h = UIParent and UIParent.GetHeight and UIParent:GetHeight()
    local w = UIParent and UIParent.GetWidth and UIParent:GetWidth()
    if type(h) == "number" and h > 0 then scale = math.min(scale, EDGE * h / (DISC + BELOW)) end
    if type(w) == "number" and w > 0 then scale = math.min(scale, EDGE * w / DISC) end
    return math.max(scale, 0.2)
end

function ns.Open()
    if not db then return end
    ring, sel = nil, 1
    wheel:SetScale(ns.FitScale(db.profile.scale or 1))
    wheel:ClearAllPoints()
    if db.profile.at == "cursor" and GetCursorPosition then
        local x, y = GetCursorPosition()
        local s = wheel:GetEffectiveScale() or 1
        wheel:SetPoint("CENTER", UIParent, "BOTTOMLEFT", x / s, y / s)
    else
        wheel:SetPoint("CENTER", UIParent, "CENTER", 0, 0)
    end
    aimed = false
    ns.Render()
    wheel:Show()
    if GetCursorPosition then lastX, lastY = GetCursorPosition() end  -- opening isn't pointing
    bindKeys()
    useStick(true)
    axisButtons(true)
    ns.aimedLine = false
    ns.Log("opened")
end

function ns.Close() wheel:Hide() end

-- Would picking slot i of the open ring /say or /yell (which needs a real press)?
function ns.NeedsPress(i)
    if not ring then return false end
    local item = items()[i]
    if not item then return false end
    return NEEDS_PRESS[ns.Channel(not item.random and item or nil)] == true
end

-- The wheel key: opens the wheel; inside a line ring it says the selected line (a key press
-- is a hardware event, so /s and /y work); at the top it closes.
-- Hold the wheel key, aim with the stick, let go of the key: letting go is a real key press to
-- WoW, so even /s and /y lines go out (#17). A quick tap still just opens the wheel.
function ns.Release()
    local was = ns.held
    ns.held = false
    if not (was and ns.IsOpen() and ring and ns.aimedLine and items()[sel]) then return end
    ns.Log("release says slot " .. tostring(sel))
    ns.via = "key"
    ns.Pick(sel)
    ns.via = "click"
end

function ns.Toggle()
    if not ns.IsOpen() then
        ns.Open()
        ns.held = true
        return
    end
    if ring and items()[sel] then
        ns.via = "key"
        ns.Pick(sel)
        ns.via = "click"
    else
        ns.Close()
    end
end

function ns.Select(i)
    sel = i
    ns.Render()
end

function ns.Pick(i)
    ns.lastVia = ns.via
    local list = items()
    local item = list[i]
    if not item then return end
    if ring then
        local line = item
        if item.random then line = ns.RandomLine(ns.Rings()[ring]) end
        ns.Close()
        if line then
            ns.Log(string.format("say %q via %s on %s", line.label or line.text or "?", tostring(ns.via),
                tostring(ns.Channel(line))))
            ns.Say(line)
        end
    elseif item.talk then
        ns.Close()
        ns.Talk()
    elseif item.lines and #ns.LinesFor(item) > 0 then
        ring, sel = i, 1
        ns.aimedLine = false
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
    local n = math.min(#items(), cap())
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
    local said, me = string.match(text, "^(.-)%s*/e%s+(.+)$")
    if me then line.me = me; text = said end
    local body, emote = string.match(text, "^(.-)%s+/(%a+)$")
    if not emote then emote = string.match(text, "^/(%a+)$"); body = "" end
    if emote then text, line.emote = body, string.upper(emote) end
    if string.sub(text, 1, 1) == "!" then
        line.chan = "YELL"
        text = string.gsub(string.sub(text, 2), "^%s+", "")
    end
    if text ~= "" then line.text = text end
    return (line.text or line.emote or line.me) and line or nil
end

local function list()
    for i, r in ipairs(ns.Rings()) do
        if r.talk then
            say(string.format("%d. %s (opens chat on the right channel)", i, r.name))
        else
            say(string.format("%d. %s (%d lines, %d favourites; * marks a favourite)", i, r.name or "?",
                #(r.lines or {}), #ns.FavsFor(r)))
            for j, line in ipairs(r.lines or {}) do
                local extra = (line.chan and (" [" .. string.lower(line.chan) .. "]") or "")
                    .. (line.emote and (" /" .. string.lower(line.emote)) or "")
                    .. (wanted(line.race) and (" [" .. table.concat(line.race, "/") .. "]") or "")
                    .. (wanted(line.class) and (" [" .. table.concat(line.class, "/") .. "]") or "")
                local label = nonEmpty(line.label) and ("[" .. line.label .. "] ") or ""
                local nv = variantCount(line)
                if nv > 0 then extra = extra .. " (+" .. nv .. " variants)" end
                print(string.format("  %s %d.%d %s%s%s", line.fav and "*" or " ", i, j, label, line.text or "", extra))
            end
        end
    end
end

local HELP = "/fcw opens the wheel; /fcw edit edits the lines. Also: list, add <ring> <text> (end with /wave for an emote, "
    .. "start with ! to yell), del <ring> <line>, fav <ring> <line> (on or off the wheel), name <ring> <name>, newring <name>, delring <ring>, "
    .. "defaults, channel auto|say|yell|party|raid|instance_chat|battleground|guild, "
    .. "at cursor|center, send auto|chat, art blizzard|forge, scale <0.5-2>, char, account, reset, debug"

local CODES = "In a line, %t = your target (friend if none), %n = your name, %r / %c = your race / class, "
    .. "%R / %C = your target's race / class (stranger / wanderer), %z = the zone, %g = lad or lass, "
    .. "%h = your race's home city. A line can have a short label for its slot."

SLASH_FORGECHATWHEEL1 = "/fcw"
SlashCmdList.FORGECHATWHEEL = function(input)
    if not db then return end
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd = string.lower(cmd or "")
    local p = db.profile
    if cmd == "" or cmd == "toggle" then
        ns.Toggle()
    elseif cmd == "release" then
        ns.Release()
    elseif cmd == "unstick" or cmd == "fix" then
        ns.Unstick()
    elseif cmd == "log" then
        local log = type(ForgeChatWheelDB) == "table" and ForgeChatWheelDB.log or {}
        local n = tonumber(arg) or 15
        say(string.format("last %d of %d log lines:", math.min(n, #log), #log))
        for i = math.max(1, #log - n + 1), #log do print("  " .. log[i]) end
    elseif cmd == "open" then
        ns.Open()
    elseif cmd == "close" then
        ns.Close()
    elseif cmd == "edit" then
        if ns.OpenEditor then ns.OpenEditor() else say("the editor isn't loaded") end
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
        if #r.lines >= LINE_LIMIT then say(r.name .. " is full (" .. LINE_LIMIT .. " lines)"); return end
        table.insert(r.lines, line)
        say(string.format("added %d.%d to %s (not a favourite yet: /fcw fav %d %d)", idx, #r.lines, r.name, idx, #r.lines))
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
    elseif cmd == "fav" then
        local idx, rest = ringArg(arg)
        local j = tonumber(rest)
        local r = idx and ns.Rings()[idx]
        if not (r and j and r.lines and r.lines[j]) then
            say("usage: /fcw fav <ring> <line>: puts a line on the wheel, or takes it off (see /fcw list)")
            return
        end
        local line = editable()[idx].lines[j]
        line.fav = (not line.fav) or nil
        local favs = #ns.FavsFor(editable()[idx])
        say(string.format("%s %s (favourites: %d of %d slots)", line.text or ("/" .. string.lower(line.emote or "?")),
            line.fav and "is now a favourite" or "is no longer a favourite", favs, MAX - 1))
    elseif cmd == "name" then
        local idx, name = ringArg(arg)
        if not idx or name == "" then say("usage: /fcw name <ring> <new name>"); return end
        editable()[idx].name = name
        say("ring " .. idx .. " is now " .. name)
    elseif cmd == "newring" then
        if arg == "" then say("usage: /fcw newring <name>"); return end
        local rings = editable()
        if #rings >= MAX_RINGS then say("the wheel is full (" .. MAX_RINGS .. " rings)"); return end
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
    elseif cmd == "send" and (arg == "auto" or arg == "chat") then
        p.send = arg
        say(arg == "chat" and "lines go into the chat box; press Enter to send"
            or "lines are said straight away (into the chat box if WoW drops them)")
    elseif cmd == "art" and (arg == "blizzard" or arg == "forge") then
        p.art = arg
        say(arg == "blizzard" and "the game's own borders, icons and backgrounds on top of ours"
            or "only the addon's own art (if something showed as a green square, that's it gone)")
    elseif cmd == "debug" then
        debugOn = not debugOn
        say(debugOn and "debug on: I'll report each send and stick (paste it to Wren)" or "debug off")
        if debugOn then
            local _, _, _, build = GetBuildInfo and GetBuildInfo()
            say(string.format("client %s, channel now %s, C_ChatInfo.SendChatMessage %s, "
                .. "SendChatMessage %s, gamepad stick API %s, gamepad %s",
                tostring(build), ns.Channel(), C_ChatInfo and C_ChatInfo.SendChatMessage and "yes" or "no",
                SendChatMessage and "yes" or "no", wheel.EnableGamePadStick and "yes" or "no",
                (GetCVar and tostring(GetCVar("GamePadEnable"))) or "?"))
        end
        return
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings and lines")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings and lines")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset (and the built-in lines are back)")
    else
        say(HELP)
        say(CODES)
        say(string.format("now: channel %s (right now: %s), opens at the %s, %s art, %s lines, %s settings",
            p.channel, ns.Channel(), p.at, p.art, type(p.rings) == "table" and "your own" or "built-in",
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
UI.RegisterEvents(events, ns.ECHO_EVENTS)
UI.RegisterEvents(events, { "ADDON_ACTION_BLOCKED", "ADDON_ACTION_FORBIDDEN" })
events:SetScript("OnEvent", function(_, event, arg1, ...)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeChatWheelDB", "ForgeChatWheelCharDB", DEFAULTS)
            ns.db = db
        end
    elseif event == "PLAYER_REGEN_DISABLED" then
        -- The last moment override bindings can change: drop ours, the wheel stays clickable.
        if ClearOverrideBindings then pcall(ClearOverrideBindings, wheel) end
        bound = false
        ns.Log("combat: keys dropped")
    elseif event == "ADDON_ACTION_BLOCKED" or event == "ADDON_ACTION_FORBIDDEN" then
        local fn = ...  -- (addon, function)
        ns.Log(string.format("BLOCKED %s from %s (%s)", tostring(arg1), tostring(fn), event))
        -- Always say what WoW blocked and whose fault it says it was, whichever addon (#17):
        -- Blizzard's own message ("interface action failed because of an AddOn") names neither.
        say(string.format("WoW blocked %s from %s (%s, after a %s). Paste this line to Wren.",
            tostring(arg1), tostring(fn), event, ns.lastVia or "?"))
        if arg1 == ADDON then ns.Fallback(event .. " " .. tostring(fn)) end
    elseif string.sub(event, 1, 9) == "CHAT_MSG_" then
        ns.Echo(arg1)
    elseif event == "PLAYER_REGEN_ENABLED" then
        -- Keys only while open; anything left over (closed mid-fight) is cleared.
        if ns.IsOpen() then bindKeys() else unbindKeys() end
    end
end)

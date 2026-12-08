-- ForgeChatWheel: a wheel of things to say. Open it (keybind under Key Bindings > AddOns,
-- or /fcw), pick a ring (Greetings, Rallies...), pick a line, and it's said on the right
-- channel: /s solo, /p in a party, /raid in a raid, /i or /bg in instance groups and
-- battlegrounds. A line can override that (rallies yell) and carry an emote (/wave).
--
-- Picking is a click or a key press, so /s and /y work outdoors (they need a hardware event).
-- If WoW still drops a line (no echo back), it lands in the chat box: Enter or A sends it.
-- Point at a slot to select it: the right stick, the mouse or a touch drag, by direction.
-- While the wheel is open (out of combat) these keys drive it: arrows and the D-pad move,
-- Enter / Space / A / right-stick click picks, 1-8 pick directly, Backspace / Escape / B go back.
-- In combat WoW blocks key overrides, so the wheel is mouse / touch only until combat ends.
--
-- The built-in lines live in Lines.lua; /fcw add|del|name edits a saved copy in game.
-- A line can be for one race or class only (race = {...}, class = {...}): the wheel shows the
-- lines that fit this character, theirs first, up to 8 (ns.LinesFor).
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

BINDING_NAME_FORGECHATWHEEL_TOGGLE = "ForgeChatWheel: open / close the chat wheel"

-- WoW UI tones, constants not settings (README rule 6): Blizzard's gold, charcoal, warm bronze.
local GOLD = { 1.00, 0.82, 0.00 }
local DARK = { 0.05, 0.05, 0.06 }
local LIT = { 0.55, 0.38, 0.06 }   -- the selected slot when the wedge can't swing to it
local MAX, RADIUS, SLOT_W, SLOT_H = 8, 150, 124, 46
local MAX_LINES = 14                              -- lines kept per ring; the wheel shows MAX of them
local DISC = 2 * RADIUS + 140                    -- the wheel art's size on screen
local ART = "Interface\\AddOns\\ForgeChatWheel\\Art\\"  -- made by scripts/make_wheel_art.py
ns.MAX = MAX
ns.MAX_LINES = MAX_LINES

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

local function say(msg) print("|cffffd100ForgeChatWheel|r " .. msg) end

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

-- What the wheel shows for a ring (a ring table or its index): the lines that fit, race/class
-- ones first, then the rest, at most MAX. The editor ignores this and shows every line.
function ns.LinesFor(r)
    if type(r) == "number" then r = ns.Rings()[r] end
    local mine, rest = {}, {}
    for _, line in ipairs(r and r.lines or {}) do
        local fit = ns.Fits(line)
        if fit == "mine" then mine[#mine + 1] = line elseif fit then rest[#rest + 1] = line end
    end
    local out = {}
    for _, group in ipairs({ mine, rest }) do
        for _, line in ipairs(group) do
            if #out < MAX then out[#out + 1] = line end
        end
    end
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
ns.Editable = editable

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

-- ---------------------------------------------------------------- sending, and noticing when it didn't
-- WoW can drop an addon's chat without an error (#17: emotes went out, /s lines didn't).
-- So every line we send has to come back to us as a CHAT_MSG_* echo; if it doesn't, or WoW
-- reports the action blocked, the line goes into the chat box and Enter (or A) sends it.
local debugOn = false
local pending          -- the line we're waiting to see echoed: { text, chan }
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
            say("WoW didn't let me say that for you, so it's in the chat box: press Enter (or A) to send. "
                .. "/fcw send chat skips the try next time.")
        end
    else
        say("couldn't send or open chat; type: " .. line)
    end
end

function ns.Fallback(why)
    local p = pending
    pending = nil
    if not p then return end
    debug(string.format("%q on %s wasn't said (%s)", p.text, p.chan, why))
    ns.ToChatBox(p.text, p.chan)
end

function ns.Echo(text)
    if not pending then return end
    local ok, same = pcall(function() return text == pending.text end)  -- text may be protected
    if ok and same then
        debug("echoed on " .. pending.chan)
        pending = nil
    end
end

function ns.Say(line)
    local text = ns.Fill(line.text)
    local chan = ns.Channel(line)
    if text ~= "" then
        if db.profile.send == "chat" then
            ns.ToChatBox(text, chan)
        else
            pending = { text = text, chan = chan }
            local send = sendFn()
            local ok, err = pcall(send, text, chan)
            if not ok then
                ns.Fallback("error: " .. tostring(err))
            elseif C_Timer and C_Timer.After then
                local mine = pending
                C_Timer.After(1.5, function() if pending == mine then ns.Fallback("no echo in 1.5s") end end)
            end
        end
    end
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
wheel:SetSize(DISC, DISC + 60)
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
    b.label:SetSize(w - 6, h)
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
local disc = wheel:CreateTexture(nil, "BACKGROUND")
disc:SetTexture(ART .. "disc")
disc:SetSize(DISC, DISC)
disc:SetPoint("CENTER", wheel, "CENTER", 0, 30)
local wedge = wheel:CreateTexture(nil, "BORDER")
wedge:SetSize(DISC, DISC)
wedge:SetPoint("CENTER", disc, "CENTER", 0, 0)
local canSpin = wedge.SetRotation ~= nil
ns.wedge = wedge

local center = newSlot(wheel, 116, 116)
center:SetPoint("CENTER", disc, "CENTER", 0, 0)
center.hub = center:CreateTexture(nil, "BORDER")
center.hub:SetTexture(ART .. "hub")
center.hub:SetAllPoints(center)
center.badge = newBadge(center, 104, 0.3)       -- a faint portrait of the ring behind the words
center.badge.icon:SetPoint("CENTER", center, "CENTER", 0, 0)
ns.center = center

-- Under the disc: the whole selected line (the slots only have room for the start of it),
-- and how to drive the wheel.
local previewBg = wheel:CreateTexture(nil, "BACKGROUND")
local preview = wheel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
preview:SetPoint("TOP", disc, "BOTTOM", 0, -6)
preview:SetWidth(DISC + 80)
previewBg:SetPoint("TOPLEFT", preview, "TOPLEFT", -8, 4)
previewBg:SetPoint("BOTTOMRIGHT", preview, "BOTTOMRIGHT", 8, -4)
ns.preview = preview
local hint = wheel:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
hint:SetPoint("TOP", preview, "BOTTOM", 0, -8)
hint:SetText("Stick: point and let go  |  A pick  |  B back  |  /fcw edit")

local slots = {}
ns.slots = slots
for i = 1, MAX do
    local b = newSlot(wheel, SLOT_W, SLOT_H)
    b.badge = newBadge(b, 34)
    b.badge.icon:SetPoint("CENTER", b, "LEFT", 22, 0)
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
    if ring then return rings[ring] and ns.LinesFor(rings[ring]) or {} end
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
            b:SetPoint("CENTER", disc, "CENTER", RADIUS * math.cos(angle), RADIUS * math.sin(angle))
            b.label:SetText(label(list[i]))
            -- Top ring: the category's icon in its Blizzard ring, left of the name.
            local iconOn = false
            if ring then b.badge.icon:Hide(); b.badge.border:Hide()
            else iconOn = setBadge(b.badge, list[i].icon or ICON_NONE) end
            b.label:ClearAllPoints()
            b.label:SetPoint("CENTER", b, "CENTER", iconOn and 20 or 0, 0)
            b.label:SetSize(iconOn and SLOT_W - 50 or SLOT_W - 6, SLOT_H)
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
    setBadge(center.badge, (ring and ns.Rings()[ring].icon) or ICON_HUB)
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
    elseif ring then
        local chan = ns.Channel(item)
        preview:SetText("|cffaaaaaa" .. (SLASH[chan] or chan) .. "|r" .. ns.Fill(item.text, true)
            .. (item.emote and ("  |cffaaaaaa/" .. string.lower(item.emote) .. "|r") or ""))
    elseif item.talk then
        preview:SetText("Opens the chat box on " .. (SLASH[ns.Channel()] or "/s "))
    else
        local k = item.lines and #ns.LinesFor(item) or 0
        preview:SetText(string.format("%s: %d line%s", item.name or "?", k, k == 1 and "" or "s"))
    end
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

-- Pointing picks a slot: the direction from the wheel's centre, not the exact button.
-- So a mouse, a touch drag, a stick driving the cursor, or WoW's own gamepad stick all work.
function ns.Point(dx, dy, dead)
    local len = math.sqrt(dx * dx + dy * dy)
    if len < (dead or 0) then return end
    local n = math.min(#items(), MAX)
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
    ns.Point(x / s - cx, y / s - cy, 40)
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
    elseif aimed and len < LETGO then
        aimed = false
        ns.Pick(sel)
    end
end
if wheel.EnableGamePadStick then
    wheel:SetScript("OnGamePadStick", function(_, stick, x, y, len) ns.Stick(stick, x, y, len) end)
end
local function useStick(on)
    if wheel.EnableGamePadStick then pcall(wheel.EnableGamePadStick, wheel, on) end
end

wheel:SetScript("OnHide", function()  -- however it closes: a pick, Escape, /fcw
    unbindKeys()
    useStick(false)
end)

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
    aimed = false
    ns.Render()
    wheel:Show()
    if GetCursorPosition then lastX, lastY = GetCursorPosition() end  -- opening isn't pointing
    bindKeys()
    useStick(true)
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
    elseif item.lines and #ns.LinesFor(item) > 0 then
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
                    .. (wanted(line.race) and (" [" .. table.concat(line.race, "/") .. "]") or "")
                    .. (wanted(line.class) and (" [" .. table.concat(line.class, "/") .. "]") or "")
                print(string.format("   %d.%d %s%s", i, j, line.text or "", extra))
            end
        end
    end
end

local HELP = "/fcw opens the wheel; /fcw edit edits the lines. Also: list, add <ring> <text> (end with /wave for an emote, "
    .. "start with ! to yell), del <ring> <line>, name <ring> <name>, newring <name>, delring <ring>, "
    .. "defaults, channel auto|say|yell|party|raid|instance_chat|battleground|guild, "
    .. "at cursor|center, send auto|chat, art blizzard|forge, scale <0.5-2>, char, account, reset, debug"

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
        if #r.lines >= MAX_LINES then say(r.name .. " is full (" .. MAX_LINES .. " lines)"); return end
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
    elseif cmd == "send" and (arg == "auto" or arg == "chat") then
        p.send = arg
        say(arg == "chat" and "lines go into the chat box; press Enter (or A) to send"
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
    elseif event == "ADDON_ACTION_BLOCKED" or event == "ADDON_ACTION_FORBIDDEN" then
        local fn = ...  -- (addon, function)
        if arg1 == ADDON then ns.Fallback(event .. " " .. tostring(fn)) end
    elseif string.sub(event, 1, 9) == "CHAT_MSG_" then
        ns.Echo(arg1)
    elseif event == "PLAYER_REGEN_ENABLED" then
        -- Keys only while open; anything left over (closed mid-fight) is cleared.
        if ns.IsOpen() then bindKeys() else unbindKeys() end
    end
end)

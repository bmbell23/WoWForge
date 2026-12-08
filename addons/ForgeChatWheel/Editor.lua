-- ForgeChatWheel's in-game editor (/fcw edit): rings on the left, the selected ring's lines on
-- the right. Big buttons for the Ally's touchscreen. Every change goes through ns.Editable()
-- (the saved copy of Lines.lua) and re-renders the wheel if it's open.
local ADDON, ns = ...

-- Look: constants, never settings (README rule 6). Charcoal with Blizzard's gold, picked = bronze.
local GOLD = { 1.00, 0.82, 0.00 }
local NAVY = { 0.05, 0.05, 0.06 }
local FIELD = { 0.13, 0.12, 0.11 }
local BUTTON = { 0.18, 0.16, 0.13 }
local PICKED = { 0.42, 0.30, 0.06 }
local GREY = { 0.55, 0.55, 0.55 }
local DIALOG_BG = "Interface\\DialogFrame\\UI-DialogBox-Background-Dark"  -- optional, see ns.Blizzard

local SLOTS = ns.MAX or 8          -- rings (the wheel holds 8)
local ROWS = ns.MAX_LINES or 14    -- lines per ring: the editor shows all of them, the wheel 8
local BTN_H, GAP = 34, 4           -- touch-friendly: every button is at least 32 tall
local ORDER = { "SAY", "YELL", "EMOTE", "PARTY" }
local CHAN_LABEL = { SAY = "Say", YELL = "Yell", EMOTE = "Emote", PARTY = "Party" }

local sel = 1  -- the selected ring

local function max() return ns.MAX or SLOTS end

local function paint(tex, c, a)
    if tex.SetColorTexture then tex:SetColorTexture(c[1], c[2], c[3], a)
    else tex:SetTexture(c[1], c[2], c[3], a) end
end

local function backdrop(frame, c, a)
    local t = frame:CreateTexture(nil, "BACKGROUND")
    t:SetAllPoints(frame)
    paint(t, c, a)
    return t
end

-- A button is { frame, bg, label, enabled }.
local function button(parent, w, h, text, onclick)
    local b = { enabled = true }
    b.frame = CreateFrame("Button", nil, parent)
    b.frame:SetSize(w, h)
    b.bg = backdrop(b.frame, BUTTON, 1)
    b.label = b.frame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    b.label:SetPoint("CENTER", b.frame, "CENTER", 0, 0)
    b.label:SetText(text)
    b.label:SetTextColor(GOLD[1], GOLD[2], GOLD[3])
    b.frame:RegisterForClicks("LeftButtonUp")
    b.frame:SetScript("OnClick", function() if b.enabled then onclick() end end)
    return b
end

local function enable(b, on)
    b.enabled = on and true or false
    if on then b.frame:Enable() else b.frame:Disable() end
    local c = on and GOLD or GREY
    b.label:SetTextColor(c[1], c[2], c[3])
end

local function at(frame, parent, x, y)
    frame:ClearAllPoints()
    frame:SetPoint("TOPLEFT", parent, "TOPLEFT", x, y)
end

local function editbox(parent, w, h, letters)
    local e = CreateFrame("EditBox", nil, parent)
    e:SetSize(w, h)
    backdrop(e, FIELD, 1)
    e:SetAutoFocus(false)
    e:SetFontObject(ChatFontNormal)
    e:SetTextInsets(6, 6, 0, 0)
    e:SetMaxLetters(letters)
    e:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    return e
end

-- ---------------------------------------------------------------- the panel

local W, H, LEFT_W = 730, 640, 170
local panel = CreateFrame("Frame", "ForgeChatWheelEditor", UIParent)
panel:SetSize(W, H)
panel:SetPoint("CENTER", UIParent, "CENTER", 0, 0)
panel:SetFrameStrata("DIALOG")
panel:SetClampedToScreen(true)
panel:SetMovable(true)
panel:EnableMouse(true)
backdrop(panel, NAVY, 0.95)
local skin = panel:CreateTexture(nil, "BORDER")  -- Blizzard's dark dialog background over it
skin:SetAllPoints(panel)
panel:Hide()
if type(UISpecialFrames) == "table" then
    table.insert(UISpecialFrames, "ForgeChatWheelEditor")  -- Escape closes it
end

local title = CreateFrame("Frame", nil, panel)
title:SetSize(W, 34)
title:SetPoint("TOPLEFT", panel, "TOPLEFT", 0, 0)
title:EnableMouse(true)
title:RegisterForDrag("LeftButton")
title:SetScript("OnDragStart", function() panel:StartMoving() end)
title:SetScript("OnDragStop", function() panel:StopMovingOrSizing() end)
local titleText = title:CreateFontString(nil, "OVERLAY", "GameFontNormal")
titleText:SetPoint("CENTER", title, "CENTER", 0, 0)
titleText:SetText("Chat wheel editor  (drag here to move)")
titleText:SetTextColor(GOLD[1], GOLD[2], GOLD[3])
local rule = panel:CreateTexture(nil, "ARTWORK")
rule:SetPoint("TOPLEFT", panel, "TOPLEFT", 8, -34)
rule:SetSize(W - 16, 2)
paint(rule, GOLD, 0.8)

local ed = { frame = panel, rings = {}, rows = {} }
ns.editor = ed

-- Writes go through ns.Editable(), then the wheel (if open) redraws.
local refresh
local function mutate(fn)
    fn(ns.Editable())
    refresh()
    if ns.IsOpen and ns.IsOpen() then ns.Render() end
end

-- Left column: rings.
for i = 1, SLOTS do
    local b = button(panel, LEFT_W, BTN_H, "", function()
        sel = i
        refresh()
    end)
    at(b.frame, panel, 12, -44 - (i - 1) * (BTN_H + GAP))
    ed.rings[i] = b
end
local leftY = -44 - SLOTS * (BTN_H + GAP) - 4

ed.name = editbox(panel, LEFT_W, BTN_H, 40)
at(ed.name, panel, 12, leftY)

local function rename()
    local text = string.gsub(ed.name:GetText() or "", "^%s+", "")
    text = string.gsub(text, "%s+$", "")
    ed.name:ClearFocus()
    if text == "" then refresh(); return end
    mutate(function(rs) if rs[sel] then rs[sel].name = text end end)
end
ed.name:SetScript("OnEnterPressed", rename)
ed.rename = button(panel, LEFT_W, BTN_H, "Rename", rename)
at(ed.rename.frame, panel, 12, leftY - BTN_H - GAP)

local half = (LEFT_W - GAP) / 2
ed.new = button(panel, half, BTN_H, "New ring", function()
    mutate(function(rs)
        if #rs >= max() then return end
        table.insert(rs, { name = "New ring", lines = {} })
        sel = #rs
    end)
end)
at(ed.new.frame, panel, 12, leftY - 2 * (BTN_H + GAP))
ed.delRing = button(panel, half, BTN_H, "Delete ring", function()
    mutate(function(rs)
        if not rs[sel] then return end
        table.remove(rs, sel)
        if sel > #rs then sel = #rs end
        if sel < 1 then sel = 1 end
    end)
end)
at(ed.delRing.frame, panel, 12 + half + GAP, leftY - 2 * (BTN_H + GAP))

-- Right: the selected ring's lines.
local RX = 12 + LEFT_W + 14
local TEXT_W, CHAN_W, EMOTE_W, WHO_W, SMALL_W = 156, 58, 66, 84, 44
ed.note = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
ed.note:SetPoint("TOPLEFT", panel, "TOPLEFT", RX, -54)
ed.note:SetText("")

local function lineAt(j)
    local r = ns.Rings()[sel]
    return r, r and r.lines and r.lines[j]
end

for j = 1, ROWS do
    local row = {}
    row.frame = CreateFrame("Frame", nil, panel)
    row.frame:SetSize(W - RX - 12, BTN_H)
    at(row.frame, panel, RX, -44 - (j - 1) * (BTN_H + GAP))

    row.text = editbox(row.frame, TEXT_W, BTN_H, 255)
    at(row.text, row.frame, 0, 0)
    row.text:SetScript("OnEnterPressed", function(self)
        local text = self:GetText() or ""
        self:ClearFocus()
        mutate(function(rs)
            local line = rs[sel] and rs[sel].lines and rs[sel].lines[j]
            if line then line.text = (text ~= "") and text or nil end
        end)
    end)

    row.chan = button(row.frame, CHAN_W, BTN_H, "Auto", function()
        mutate(function(rs)
            local line = rs[sel] and rs[sel].lines and rs[sel].lines[j]
            if not line then return end
            local at_ = 0
            for i, c in ipairs(ORDER) do
                if line.chan and string.upper(line.chan) == c then at_ = i end
            end
            line.chan = ORDER[at_ + 1]  -- past Party: nil = Auto
        end)
    end)
    at(row.chan.frame, row.frame, TEXT_W + GAP, 0)

    row.emote = editbox(row.frame, EMOTE_W, BTN_H, 16)
    at(row.emote, row.frame, TEXT_W + CHAN_W + 2 * GAP, 0)
    row.emote:SetScript("OnEnterPressed", function(self)
        local text = string.gsub(self:GetText() or "", "%s", "")
        self:ClearFocus()
        mutate(function(rs)
            local line = rs[sel] and rs[sel].lines and rs[sel].lines[j]
            if line then line.emote = (text ~= "") and string.upper(text) or nil end
        end)
    end)
    -- Escape on a box drops what was typed.
    for _, box in ipairs({ row.text, row.emote }) do
        box:SetScript("OnEscapePressed", function(self) self:ClearFocus(); refresh() end)
    end

    -- Who sees the line: Everyone -> this character's race -> its class -> Everyone.
    row.who = button(row.frame, WHO_W, BTN_H, "Everyone", function()
        mutate(function(rs)
            local line = rs[sel] and rs[sel].lines and rs[sel].lines[j]
            if not line then return end
            local race, class = ns.Me()
            if not (line.race or line.class) then
                if race then line.race = { race } elseif class then line.class = { class } end
            elseif line.race then
                line.race = nil
                line.class = class and { class } or nil
            else
                line.class = nil
            end
        end)
    end)
    at(row.who.frame, row.frame, TEXT_W + CHAN_W + EMOTE_W + 3 * GAP, 0)

    local x = TEXT_W + CHAN_W + EMOTE_W + WHO_W + 4 * GAP
    row.up = button(row.frame, SMALL_W, BTN_H, "Up", function()
        mutate(function(rs)
            local ls = rs[sel] and rs[sel].lines
            if ls and j > 1 and ls[j] then ls[j - 1], ls[j] = ls[j], ls[j - 1] end
        end)
    end)
    at(row.up.frame, row.frame, x, 0)
    row.down = button(row.frame, SMALL_W, BTN_H, "Down", function()
        mutate(function(rs)
            local ls = rs[sel] and rs[sel].lines
            if ls and ls[j + 1] then ls[j + 1], ls[j] = ls[j], ls[j + 1] end
        end)
    end)
    at(row.down.frame, row.frame, x + SMALL_W + GAP, 0)
    row.remove = button(row.frame, SMALL_W, BTN_H, "X", function()
        mutate(function(rs)
            local ls = rs[sel] and rs[sel].lines
            if ls and ls[j] then table.remove(ls, j) end
        end)
    end)
    at(row.remove.frame, row.frame, x + 2 * (SMALL_W + GAP), 0)
    ed.rows[j] = row
end

ed.add = button(panel, LEFT_W, BTN_H, "Add line", function()
    mutate(function(rs)
        local r = rs[sel]
        if not r or r.talk then return end
        r.lines = r.lines or {}
        if #r.lines >= ROWS then return end
        table.insert(r.lines, { text = "New line" })
    end)
end)
at(ed.add.frame, panel, 12, leftY - 3 * (BTN_H + GAP))  -- under Delete ring

local hint = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
hint:SetPoint("BOTTOMLEFT", panel, "BOTTOMLEFT", 244, 12)  -- between Restore and Close
hint:SetWidth(W - 244 - 120 - 24)
hint:SetJustifyH("LEFT")
hint:SetText("Press Enter in a box to save it.  %t = your target's name.  Emote: WAVE, BOW...  "
    .. "Who: Everyone, then your race, then your class. The wheel shows 8 lines: yours first.")

-- Bottom bar.
ed.restore = button(panel, 220, BTN_H, "Restore built-in lines", function()
    if ns.db then ns.db.profile.rings = false end
    sel = 1
    refresh()
    if ns.IsOpen and ns.IsOpen() then ns.Render() end
end)
ed.restore.frame:SetPoint("BOTTOMLEFT", panel, "BOTTOMLEFT", 12, 12)
ed.close = button(panel, 120, BTN_H, "Close", function() ns.CloseEditor() end)
ed.close.frame:SetPoint("BOTTOMRIGHT", panel, "BOTTOMRIGHT", -12, 12)

-- ---------------------------------------------------------------- showing what's saved

-- The Who button's text: who the line is for.
local function whoText(line)
    local parts = {}
    for _, key in ipairs({ "race", "class" }) do
        local list = line[key]
        if type(list) == "table" and #list > 0 then parts[#parts + 1] = tostring(list[1]) end
    end
    if #parts == 0 then return "Everyone" end
    local text = table.concat(parts, "+")
    if string.len(text) > 11 then text = string.sub(text, 1, 10) .. ".." end
    return text
end

function refresh()
    if not ns.db then return end
    if ns.Blizzard then ns.Blizzard(skin, DIALOG_BG) end
    local list = ns.Rings()
    local n = #list
    if sel > n then sel = n end
    if sel < 1 then sel = 1 end
    for i = 1, SLOTS do
        local b = ed.rings[i]
        if i <= n then
            b.label:SetText(list[i].name or "?")
            paint(b.bg, i == sel and PICKED or BUTTON, 1)
            b.label:SetTextColor(1, i == sel and GOLD[2] or 1, i == sel and 0 or 1)
            b.frame:Show()
        else
            b.frame:Hide()
        end
    end
    local r = list[sel]
    ed.name:SetText(r and r.name or "")
    enable(ed.rename, r ~= nil)
    enable(ed.new, n < max())
    enable(ed.delRing, r ~= nil)

    local lines = (r and not r.talk and r.lines) or {}
    for j = 1, ROWS do
        local row, line = ed.rows[j], lines[j]
        if line then
            row.text:SetText(line.text or "")
            row.chan.label:SetText(line.chan and (CHAN_LABEL[string.upper(line.chan)] or line.chan) or "Auto")
            row.emote:SetText(line.emote and string.upper(line.emote) or "")
            row.who.label:SetText(whoText(line))
            enable(row.up, j > 1)
            enable(row.down, j < #lines)
            row.frame:Show()
        else
            row.frame:Hide()
        end
    end
    if not r then
        ed.note:SetText("No rings yet. Tap New ring.")
    elseif r.talk then
        ed.note:SetText("Opens the chat box; no lines")
    else
        ed.note:SetText("")
    end
    enable(ed.add, r ~= nil and not r.talk and #lines < ROWS)
end

function ns.OpenEditor()
    if not ns.db then return end
    refresh()
    panel:Show()
end

function ns.CloseEditor()
    panel:Hide()
end

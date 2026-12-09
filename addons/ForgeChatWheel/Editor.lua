-- ForgeChatWheel's in-game editor (/fcw edit): rings on the left, the selected ring's whole list
-- of lines on the right, a page of 10 at a time. Fav puts a line on the wheel (the wheel's top slot
-- is always Random). Big buttons for the Ally's touchscreen. Every change goes through ns.Editable()
-- (the saved copy of Lines.lua) and re-renders the wheel if it's open.
local ADDON, ns = ...

-- Look: constants, never settings (README rule 6). Charcoal with Blizzard's gold, picked = bronze.
local GOLD = { 0.86, 0.70, 0.44 }  -- antique gold, not yellow (#17)
local NAVY = { 0.05, 0.05, 0.06 }
local FIELD = { 0.13, 0.12, 0.11 }
local BUTTON = { 0.18, 0.16, 0.13 }
local PICKED = { 0.36, 0.25, 0.12 }
local GREY = { 0.55, 0.55, 0.55 }
local DIALOG_BG = "Interface\\DialogFrame\\UI-DialogBox-Background-Dark"  -- optional, see ns.Blizzard

local SLOTS = ns.MAX_RINGS or 8    -- rings (the wheel holds 8)
local ROWS = 10                    -- lines per page
local FAV_SLOTS = (ns.MAX or 12) - 1  -- the wheel's slots for favourites (Random takes the first)
local LIMIT = ns.LINE_LIMIT or 200 -- lines per ring
local BTN_H, GAP = 34, 4           -- touch-friendly: every button is at least 32 tall
local ORDER = { "SAY", "YELL", "EMOTE", "PARTY" }
local CHAN_LABEL = { SAY = "Say", YELL = "Yell", EMOTE = "Emote", PARTY = "Party" }

local sel = 1   -- the selected ring
local page = 1  -- the page of its lines

local function max() return SLOTS end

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

local W, H, LEFT_W = 1030, 560, 170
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
        sel, page = i, 1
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
        sel, page = #rs, 1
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
local FAV_W, LABEL_W, TEXT_W, CHAN_W, EMOTE_W, WHO_W, SMALL_W = 50, 130, 270, 58, 66, 84, 44
ed.note = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
ed.note:SetPoint("TOPLEFT", panel, "TOPLEFT", RX, -54)
ed.note:SetText("")

-- Row j of the page shows line (page - 1) * ROWS + j of the list.
local function idx(j) return (page - 1) * ROWS + j end

local function lineOf(rs, j)  -- the line row j edits, in the saved rings `rs`
    local ls = rs[sel] and rs[sel].lines
    return ls and ls[idx(j)], ls
end

for j = 1, ROWS do
    local row = {}
    row.frame = CreateFrame("Frame", nil, panel)
    row.frame:SetSize(W - RX - 12, BTN_H)
    at(row.frame, panel, RX, -44 - (j - 1) * (BTN_H + GAP))

    -- Fav: on the wheel or not (plain words: the client's font may lack a star).
    row.fav = button(row.frame, FAV_W, BTN_H, "Fav", function()
        mutate(function(rs)
            local line = lineOf(rs, j)
            if line then line.fav = (not line.fav) or nil end
        end)
    end)
    at(row.fav.frame, row.frame, 0, 0)
    local X0 = FAV_W + GAP

    -- The short name on the wheel's slot (2-4 words, 24 letters at most).
    row.label = editbox(row.frame, LABEL_W, BTN_H, 24)
    at(row.label, row.frame, X0, 0)
    row.label:SetScript("OnEnterPressed", function(self)
        local text = string.gsub(string.gsub(self:GetText() or "", "^%s+", ""), "%s+$", "")
        self:ClearFocus()
        mutate(function(rs)
            local line = lineOf(rs, j)
            if line then line.label = (text ~= "") and text or nil end
        end)
    end)
    X0 = X0 + LABEL_W + GAP

    row.text = editbox(row.frame, TEXT_W, BTN_H, 255)
    at(row.text, row.frame, X0, 0)

    -- Lines with variants (Lines.lua only) say so; typing here edits the generic text.
    row.note = row.text:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    row.note:SetPoint("BOTTOMRIGHT", row.text, "BOTTOMRIGHT", -4, 1)
    row.note:SetTextColor(GREY[1], GREY[2], GREY[3])
    row.note:SetText("")
    row.text:SetScript("OnEnterPressed", function(self)
        local text = self:GetText() or ""
        self:ClearFocus()
        mutate(function(rs)
            local line = lineOf(rs, j)
            if line then line.text = (text ~= "") and text or nil end
        end)
    end)

    row.chan = button(row.frame, CHAN_W, BTN_H, "Auto", function()
        mutate(function(rs)
            local line = lineOf(rs, j)
            if not line then return end
            local at_ = 0
            for i, c in ipairs(ORDER) do
                if line.chan and string.upper(line.chan) == c then at_ = i end
            end
            line.chan = ORDER[at_ + 1]  -- past Party: nil = Auto
        end)
    end)
    at(row.chan.frame, row.frame, X0 + TEXT_W + GAP, 0)

    row.emote = editbox(row.frame, EMOTE_W, BTN_H, 200)  -- a token, or a custom /e action
    at(row.emote, row.frame, X0 + TEXT_W + CHAN_W + 2 * GAP, 0)
    row.emote:SetScript("OnEnterPressed", function(self)
        -- One word is an emote token (BOW); more is a custom /e action (#29).
        local raw = string.gsub(string.gsub(self:GetText() or "", "^%s+", ""), "%s+$", "")
        raw = string.gsub(raw, "^/e%s+", "")
        local token = string.match(raw, "^/?(%a+)$")
        self:ClearFocus()
        mutate(function(rs)
            local line = lineOf(rs, j)
            if not line then return end
            if raw == "" then
                line.emote, line.me = nil, nil
            elseif token then
                line.emote = string.upper(token)
            else
                line.me, line.me_variants = raw, nil
            end
        end)
    end)
    -- Escape on a box drops what was typed.
    for _, box in ipairs({ row.label, row.text, row.emote }) do
        box:SetScript("OnEscapePressed", function(self) self:ClearFocus(); refresh() end)
    end

    -- Who sees the line: Everyone -> this character's race -> its class -> Everyone.
    row.who = button(row.frame, WHO_W, BTN_H, "Everyone", function()
        mutate(function(rs)
            local line = lineOf(rs, j)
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
    at(row.who.frame, row.frame, X0 + TEXT_W + CHAN_W + EMOTE_W + 3 * GAP, 0)

    local x = X0 + TEXT_W + CHAN_W + EMOTE_W + WHO_W + 4 * GAP
    row.up = button(row.frame, SMALL_W, BTN_H, "Up", function()
        mutate(function(rs)
            local _, ls = lineOf(rs, j)
            local i = idx(j)
            if ls and i > 1 and ls[i] then ls[i - 1], ls[i] = ls[i], ls[i - 1] end
        end)
    end)
    at(row.up.frame, row.frame, x, 0)
    row.down = button(row.frame, SMALL_W, BTN_H, "Down", function()
        mutate(function(rs)
            local _, ls = lineOf(rs, j)
            local i = idx(j)
            if ls and ls[i + 1] then ls[i + 1], ls[i] = ls[i], ls[i + 1] end
        end)
    end)
    at(row.down.frame, row.frame, x + SMALL_W + GAP, 0)
    row.remove = button(row.frame, SMALL_W, BTN_H, "X", function()
        mutate(function(rs)
            local _, ls = lineOf(rs, j)
            if ls and ls[idx(j)] then table.remove(ls, idx(j)) end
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
        if #r.lines >= LIMIT then return end
        table.insert(r.lines, { text = "New line" })  -- on the list, not the wheel: tap Fav for that
        page = math.ceil(#r.lines / ROWS)             -- and show it
    end)
end)
at(ed.add.frame, panel, 12, leftY - 3 * (BTN_H + GAP))  -- under Delete ring

-- Under the rows: paging, and how full the wheel is.
local PAGER_Y = -44 - ROWS * (BTN_H + GAP) - 2
ed.prev = button(panel, 90, BTN_H, "< Prev", function() page = page - 1; refresh() end)
at(ed.prev.frame, panel, RX, PAGER_Y)
ed.pageText = panel:CreateFontString(nil, "OVERLAY", "GameFontNormal")
ed.pageText:SetPoint("LEFT", ed.prev.frame, "RIGHT", 10, 0)
ed.pageText:SetWidth(110)
ed.pageText:SetTextColor(GOLD[1], GOLD[2], GOLD[3])
ed.next = button(panel, 90, BTN_H, "Next >", function() page = page + 1; refresh() end)
at(ed.next.frame, panel, RX + 90 + 130, PAGER_Y)
ed.favs = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
ed.favs:SetPoint("TOPLEFT", panel, "TOPLEFT", RX, PAGER_Y - BTN_H - 8)

local hint = panel:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
hint:SetPoint("BOTTOMLEFT", panel, "BOTTOMLEFT", 244, 12)  -- between Restore and Close
hint:SetWidth(W - 244 - 120 - 24)
hint:SetJustifyH("LEFT")
hint:SetText("Press Enter in a box to save it.  Label = the wheel slot's name.  %t target, %n me, %r race, %c class, "
    .. "%R %C target's, %z zone, %g lad/lass, %h home.  Emote: WAVE, BOW...  Who: Everyone, your race, your class.")

-- Bottom bar.
ed.restore = button(panel, 220, BTN_H, "Restore built-in lines", function()
    if ns.db then ns.db.profile.rings = false end
    sel, page = 1, 1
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
    local pages = math.max(1, math.ceil(#lines / ROWS))
    if page > pages then page = pages end
    if page < 1 then page = 1 end
    for j = 1, ROWS do
        local i = idx(j)
        local row, line = ed.rows[j], lines[i]
        if line then
            row.fav.label:SetText(line.fav and "Fav" or "-")
            paint(row.fav.bg, line.fav and PICKED or BUTTON, 1)
            local fc = line.fav and GOLD or GREY
            row.fav.label:SetTextColor(fc[1], fc[2], fc[3])
            row.label:SetText(line.label or "")
            row.text:SetText(line.text or "")
            local nv = ns.VariantCount and ns.VariantCount(line) or 0
            row.note:SetText(nv > 0 and string.format("+%d variant%s", nv, nv == 1 and "" or "s") or "")
            row.chan.label:SetText(line.chan and (CHAN_LABEL[string.upper(line.chan)] or line.chan) or "Auto")
            row.emote:SetText(line.me or (line.emote and string.upper(line.emote)) or "")
            row.who.label:SetText(whoText(line))
            enable(row.up, i > 1)
            enable(row.down, i < #lines)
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
    enable(ed.add, r ~= nil and not r.talk and #lines < LIMIT)
    enable(ed.prev, page > 1)
    enable(ed.next, page < pages)
    if r and not r.talk then
        ed.pageText:SetText(string.format("page %d/%d", page, pages))
        local favs = #ns.FavsFor(r)  -- the ones that fit this character: what the wheel can show
        ed.favs:SetText(string.format("%d lines.  Favourites: %d of %d slots%s", #lines, favs, FAV_SLOTS,
            favs > FAV_SLOTS and " (the extras don't show)" or ""))
    else
        ed.pageText:SetText("")
        ed.favs:SetText("")
    end
end

function ns.OpenEditor()
    if not ns.db then return end
    refresh()
    panel:Show()
end

function ns.CloseEditor()
    panel:Hide()
end

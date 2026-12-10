-- ForgeBags bag bar (#31): the backpack, your four bag slots and the reagent bag slot (if the
-- client has one) across the top. Hover or d-pad onto one and its items light up in the grid.
-- Mouse: drag a bag off/on, or right-click for options. Pad: A on a bag opens the options.
-- WoW refuses bag swaps in combat itself, so the options say so there.
local ADDON, ns = ...

local BAR, GAP = 30, 6
local EMPTY = "Interface\\PaperDoll\\UI-PaperDoll-Slot-Bag"
local bar, order = {}, {}
ns.bagbar, ns.barOrder = bar, order

local function combat() return InCombatLockdown and InCombatLockdown() end
local function say(msg) print("|cff3fa0ffForgeBags|r " .. msg) end
local function api(name) return (C_Container and C_Container[name]) or _G[name] end

local function invSlot(bag)
    if bag == 0 then return nil end
    local f = api("ContainerIDToInventoryID")
    if not f then return nil end
    local ok, id = pcall(f, bag)
    return ok and id or nil
end
ns.InvSlot = invSlot

local function cursorHas() return CursorHasItem and CursorHasItem() end

-- Mouse left-click / drag: pick the bag up, or put the held one in.
local function swap(bag)
    local id = invSlot(bag)
    if not id then return end
    if cursorHas() then
        if PutItemInBag then PutItemInBag(id) end
    elseif PickupBagFromSlot then
        PickupBagFromSlot(id)
    end
end

-- An empty slot in some other ordinary bag (bags can't go in specialty bags or themselves).
local function emptySlotOutside(bag)
    for _, bg in ipairs({ 0, 1, 2, 3, 4 }) do
        if bg ~= bag and not ns.Tint(bg) then
            for slot = 1, ns.NumSlots(bg) do
                if not ns.Item(bg, slot) then return bg, slot end
            end
        end
    end
end

local function itemInfo(link)
    local f = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    if not (f and link) then return end
    local _, _, _, equipLoc = f(link)
    return equipLoc
end

-- Bags lying in your bags, for "Equip".
local function looseBags()
    local list = {}
    for _, bg in ipairs({ 0, 1, 2, 3, 4, 5 }) do
        for slot = 1, ns.NumSlots(bg) do
            local _, _, _, _, link = ns.Item(bg, slot)
            local loc = itemInfo(link)
            if loc == "INVTYPE_BAG" or loc == "INVTYPE_QUIVER" then list[#list + 1] = { bg, slot, link } end
        end
    end
    return list
end

-- The options for one bar slot: { text, fn } entries, Cancel last.
function ns.BagOptions(bag)
    local opts = {}
    local id = invSlot(bag)
    if combat() then
        opts[#opts + 1] = { "|cff999999Can't change bags in combat|r" }
    elseif bag == 0 then
        opts[#opts + 1] = { "|cff999999The backpack stays on|r" }
    elseif id and GetInventoryItemTexture and GetInventoryItemTexture("player", id) then
        opts[#opts + 1] = { "Take off", function()
            local bg, slot = emptySlotOutside(bag)
            if not bg then say("no empty slot outside that bag to put it in") return end
            PickupBagFromSlot(id)
            api("PickupContainerItem")(bg, slot)
            ns.Log(string.format("took off bag %d into bag %d slot %d", bag, bg, slot))
        end }
    elseif id then
        for _, b in ipairs(looseBags()) do
            if #opts < 6 then
                opts[#opts + 1] = { "Equip " .. tostring(b[3]), function()
                    api("PickupContainerItem")(b[1], b[2])
                    PutItemInBag(id)
                    ns.Log(string.format("equipped bag %d from bag %d slot %d", bag, b[1], b[2]))
                end }
            end
        end
        if #opts == 0 then opts[#opts + 1] = { "|cff999999No bags in your bags to equip|r" } end
    end
    opts[#opts + 1] = { "Cancel" }
    return opts
end

---------------------------------------------------------------------------
-- The options menu: Blizzard's tooltip-style box beside the slot. Mouse clicks its lines;
-- the pad moves through it with the d-pad (Pad.lua) and picks with A.
---------------------------------------------------------------------------
local menu, lines, menuOpts, menuBag = nil, {}, {}, nil

local function buildMenu()
    local backdrop = BackdropTemplateMixin and "BackdropTemplate" or nil
    menu = CreateFrame("Frame", "ForgeBagsFrameMenu", ns.frame, backdrop)
    menu:SetFrameStrata("DIALOG")
    if menu.SetBackdrop then
        menu:SetBackdrop({
            bgFile = "Interface\\Tooltips\\UI-Tooltip-Background",
            edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
            tile = true, tileSize = 16, edgeSize = 16,
            insets = { left = 4, right = 4, top = 4, bottom = 4 },
        })
        if menu.SetBackdropColor then menu:SetBackdropColor(0, 0, 0, 0.9) end
    end
    menu:Hide()
    for i = 1, 8 do
        local l = CreateFrame("Button", nil, menu)
        l:SetSize(220, 18)
        l:SetPoint("TOPLEFT", menu, "TOPLEFT", 10, -8 - (i - 1) * 18)
        local fs = l:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
        fs:SetPoint("LEFT", l, "LEFT", 0, 0)
        l:SetFontString(fs)
        l:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
        l:SetScript("OnClick", function() ns.MenuPick(i) end)
        rawset(l, "fbText", fs)
        lines[i] = l
    end
end

function ns.MenuShow(bag, idx)
    if not ns.frame then return 0 end
    if not menu then buildMenu() end
    menuBag, menuOpts = bag, ns.BagOptions(bag)
    for i, l in ipairs(lines) do
        local o = menuOpts[i]
        if o then
            local mark = (i == idx) and "|cffffd200> |r" or "   "
            rawget(l, "fbText"):SetText(mark .. o[1])
            l:Show()
        else
            l:Hide()
        end
    end
    menu:SetSize(240, 16 + #menuOpts * 18)
    menu:ClearAllPoints()
    menu:SetPoint("TOPLEFT", bar[bag] or ns.frame, "BOTTOMLEFT", 0, -4)
    menu:Show()
    ns.HighlightBag(bag)
    return #menuOpts
end

function ns.MenuPick(i)
    local o = menuOpts[i]
    ns.MenuClose()
    if o and o[2] then o[2]() end
end

function ns.MenuClose()
    if menu then menu:Hide() end
end

---------------------------------------------------------------------------
-- The bar itself
---------------------------------------------------------------------------
function ns.BuildBagBar(frame)
    for _, bag in ipairs({ 0, 1, 2, 3, 4, 5 }) do
        local b = CreateFrame("Button", "ForgeBagsFrameBagSlot" .. bag, frame)
        b:SetSize(BAR, BAR)
        b:SetNormalTexture("Interface\\Buttons\\UI-Quickslot2")
        local nt = b:GetNormalTexture()
        if nt then
            nt:ClearAllPoints()
            nt:SetPoint("TOPLEFT", b, "TOPLEFT", -12, 12)
            nt:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", 12, -12)
        end
        b:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
        local icon = b:CreateTexture(nil, "ARTWORK")
        icon:SetAllPoints(b)
        rawset(b, "fbIcon", icon)
        b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
        b:RegisterForDrag("LeftButton")
        b:SetScript("OnClick", function(self, button)
            if button == "RightButton" then ns.MenuShow(bag, 0) else swap(bag) end
        end)
        b:SetScript("OnDragStart", function() swap(bag) end)
        b:SetScript("OnReceiveDrag", function() swap(bag) end)
        b:SetScript("OnEnter", function(self) ns.BarTooltip(self, bag); ns.HighlightBag(bag) end)
        b:SetScript("OnLeave", function()
            if GameTooltip then GameTooltip:Hide() end
            if not ns.barFocus then ns.HighlightBag(nil) end
        end)
        b:Hide()
        bar[bag] = b
    end
end

function ns.BarTooltip(owner, bag)
    if not GameTooltip then return end
    GameTooltip:SetOwner(owner, "ANCHOR_TOP")  -- above the bar, never over the grid
    local id = invSlot(bag)
    if bag == 0 then
        GameTooltip:SetText(BACKPACK_TOOLTIP or "Backpack")
    elseif not (id and GameTooltip:SetInventoryItem("player", id)) then
        GameTooltip:SetText(bag == 5 and "Empty reagent bag slot" or "Empty bag slot")
    end
    local n = ns.NumSlots(bag)
    if n > 0 then
        local free = 0
        for slot = 1, n do if not ns.Item(bag, slot) then free = free + 1 end end
        GameTooltip:AddLine(string.format("%d free of %d", free, n), 1, 1, 1)
    end
    GameTooltip:AddLine("Right-click (or A) for options", 0.6, 0.6, 0.6)
    GameTooltip:Show()
end

-- Paint and place the slots (backpack, bags 1-4, reagent slot if this client has one).
-- Returns the height the bar takes above the grid.
function ns.UpdateBagBar()
    for i = #order, 1, -1 do order[i] = nil end
    local x = 0
    for _, bag in ipairs({ 0, 1, 2, 3, 4, 5 }) do
        local b, id = bar[bag], invSlot(bag)
        if bag == 0 or id then
            order[#order + 1] = bag
            local tex = (bag == 0) and "Interface\\Buttons\\Button-Backpack-Up"
                or (GetInventoryItemTexture and GetInventoryItemTexture("player", id)) or EMPTY
            rawget(b, "fbIcon"):SetTexture(tex)
            local tint = ns.Tint(bag)
            local nt = b:GetNormalTexture()
            if nt and nt.SetVertexColor then
                if tint then nt:SetVertexColor(tint[1], tint[2], tint[3]) else nt:SetVertexColor(1, 1, 1) end
            end
            if bag == 5 then x = x + GAP * 2 end  -- the reagent slot sits a little apart
            b:ClearAllPoints()
            b:SetPoint("TOPLEFT", ns.frame, "TOPLEFT", 14 + x, -32)
            x = x + BAR + GAP
            b:Show()
        else
            b:Hide()
        end
    end
    return BAR + 10
end

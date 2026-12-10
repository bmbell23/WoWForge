-- ForgeBags on the gamepad (#31): while the bags are open, the d-pad walks the slots,
-- A uses the item (Blizzard's own right-click on that slot) and B closes them.
-- WoW won't let addon code change bindings or click item buttons in combat, so the walking runs
-- in Blizzard's secure snippet sandbox on a SecureHandler button. It re-points A at the focused
-- slot's real item button (a click binding) and calls out only to move the highlight.
-- The d-pad, A and B are borrowed only while the bags are open and handed back when they close.
local ADDON, ns = ...

-- Restricted code: no functions, no math library. Persistent state: OPEN, IDX (place in the grid), BAG, SLOT,
-- BARIDX (on the bag bar, else nil), MENU/MENUIDX (a bag's options open).
local NAV = [[
    if button == "CLOSE" and MENU then
        MENU = false
        self:CallMethod("MenuClose")
        button = "STAY"
    elseif button == "TOGGLE" or button == "CLOSE" then
        OPEN = (button == "TOGGLE") and not OPEN
        MENU = false
        self:ClearBindings()
        if OPEN then
            local me = self:GetName()
            self:SetBindingClick(true, "PADDUP", me, "UP")
            self:SetBindingClick(true, "PADDDOWN", me, "DOWN")
            self:SetBindingClick(true, "PADDLEFT", me, "LEFT")
            self:SetBindingClick(true, "PADDRIGHT", me, "RIGHT")
            self:SetBindingClick(true, "PAD2", me, "CLOSE")
        end
        self:CallMethod("SetOpen", OPEN)
    end
    if not OPEN then return end
    -- Read after opening: the first open lays the window out, which is what sets these.
    local cols = self:GetAttribute("cols") or 12
    local total, nbar = self:GetAttribute("total") or 0, self:GetAttribute("barcount") or 0
    -- The options menu on a bag: up/down choose, A picks, B backs out (handled above).
    if MENU then
        local count = self:GetAttribute("menucount") or 1
        if button == "UP" and MENUIDX > 1 then MENUIDX = MENUIDX - 1
        elseif button == "DOWN" and MENUIDX < count then MENUIDX = MENUIDX + 1
        elseif button == "PICK" then
            MENU = false
            self:CallMethod("MenuPick", MENUIDX)
        end
        if MENU then
            self:SetBindingClick(true, "PAD1", self:GetName(), "PICK")
            self:CallMethod("MenuShow", BARIDX, MENUIDX)
            return
        end
        button = "STAY"
    end
    if button == "MENU" and BARIDX then
        MENU, MENUIDX = true, 1
        self:SetBindingClick(true, "PAD1", self:GetName(), "PICK")
        self:CallMethod("MenuShow", BARIDX, MENUIDX)
        return
    end
    -- The bag bar: up from the grid's top row; down goes back.
    if BARIDX then
        if button == "LEFT" and BARIDX > 1 then BARIDX = BARIDX - 1
        elseif button == "RIGHT" and BARIDX < nbar then BARIDX = BARIDX + 1
        elseif button == "DOWN" and total > 0 then
            IDX, BARIDX, button = BARIDX, nil, "STAY"
        end
    elseif button == "UP" and nbar > 0 and (IDX or 1) <= cols then
        BARIDX, button = IDX or 1, "STAY"
    end
    if BARIDX or total == 0 then
        BARIDX = BARIDX or 1
        if BARIDX > nbar then BARIDX = nbar end
        if BARIDX < 1 then return end
        self:SetBindingClick(true, "PAD1", self:GetName(), "MENU")
        self:CallMethod("FocusBar", BARIDX)
        return
    end
    -- One big bag: walk the grid as shown (sorted), then look up which real bag and slot that is.
    IDX = IDX or 1
    if IDX > total then IDX = total end
    if button == "LEFT" and IDX > 1 then IDX = IDX - 1
    elseif button == "RIGHT" and IDX < total then IDX = IDX + 1
    elseif button == "UP" and IDX - cols >= 1 then IDX = IDX - cols
    elseif button == "DOWN" then
        if IDX + cols <= total then IDX = IDX + cols
        elseif (IDX - 1) - ((IDX - 1) % cols) < (total - 1) - ((total - 1) % cols) then IDX = total end
    end
    local p = self:GetAttribute("pos" .. IDX) or 1
    SLOT = p % 100
    BAG = (p - SLOT) / 100
    self:SetBindingClick(true, "PAD1", "ForgeBagsFrameBag" .. BAG .. "Item" .. SLOT, "RightButton")
    self:CallMethod("Focus", BAG, SLOT)
]]
ns.NAV_SNIPPET = NAV

local CLOSE = [[ OPEN = false; self:ClearBindings(); self:CallMethod("SetOpen", false) ]]

local function combat() return InCombatLockdown and InCombatLockdown() end

local ok, nav = pcall(CreateFrame, "Button", "ForgeBagsNav", UIParent, "SecureHandlerClickTemplate")
if not ok or not nav then
    ns.status.pad = "off (" .. tostring(nav) .. ")"
    return
end
ns.nav, ns.status.pad = nav, "on"
nav:RegisterForClicks("AnyDown")
nav:SetAttribute("_onclick", NAV)

local highlight, padOpen, releaseAfterCombat = nil, false, false

-- Called from the snippet (insecure side): show or hide the window and the highlight.
function nav:SetOpen(open)
    padOpen = open and true or false
    ns.padOpen = padOpen
    if not ns.frame then return end
    if padOpen then
        ns.frame:Show()
        if combat() and ns.Log then ns.Log("opened in combat (bag key)") end
    else
        if highlight then highlight:Hide() end
        if GameTooltip then GameTooltip:Hide() end
        ns.barFocus = nil
        if ns.MenuClose then ns.MenuClose() end
        if ns.HighlightBag then ns.HighlightBag(nil) end
        if ns.frame:IsShown() then ns.frame:Hide() end
    end
end

local function ring(b)
    if not highlight then
        highlight = ns.frame:CreateTexture(nil, "OVERLAY", nil, 7)
        highlight:SetTexture("Interface\\Buttons\\CheckButtonHilight")
        highlight:SetBlendMode("ADD")
    end
    highlight:ClearAllPoints()
    highlight:SetPoint("TOPLEFT", b, "TOPLEFT", -3, 3)
    highlight:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", 3, -3)
    highlight:Show()
end

-- On the bag bar: ring the bag, light its items, show its tooltip.
function nav:FocusBar(i)
    local bag = ns.barOrder[i]
    local b = bag and ns.bagbar[bag]
    if not (b and ns.frame) then return end
    if not ns.frame:IsShown() then ns.frame:Show() end
    ring(b)
    ns.barFocus = bag
    ns.HighlightBag(bag)
    ns.BarTooltip(b, bag)
end

-- The options menu, driven from the snippet (it passes the bar position).
function nav:MenuShow(i, idx)
    local n = ns.MenuShow(ns.barOrder[i], idx)
    if not combat() then nav:SetAttribute("menucount", n) end
end
function nav:MenuPick(idx) ns.MenuPick(idx) end
function nav:MenuClose() ns.MenuClose() end

function nav:Focus(bag, slot)
    local b = ns.buttons[bag] and ns.buttons[bag][slot]
    if not (b and ns.frame) then return end
    if ns.barFocus then ns.barFocus = nil; ns.HighlightBag(nil) end
    if not ns.frame:IsShown() then ns.frame:Show() end  -- the d-pad is still ours: show where it is
    ring(b)
    ns.focus = { bag, slot }
    if GameTooltip and GameTooltip.SetBagItem then
        GameTooltip:SetOwner(b, "ANCHOR_LEFT")
        GameTooltip:SetBagItem(bag, slot)
        GameTooltip:Show()
    end
end

-- The shown order (real bag/slot per grid place) and row width, for the snippet. Attributes can't change in combat; the
-- next layout after combat catches up (a bag swap mid-fight is rare).
local posWere = {}
function ns.PadLayout(list, cols)
    if combat() then return end
    nav:SetAttribute("cols", cols)
    nav:SetAttribute("total", #list)
    for i, k in ipairs(list) do
        local p = k.bag * 100 + k.slot
        if posWere[i] ~= p then nav:SetAttribute("pos" .. i, p); posWere[i] = p end
    end
    nav:SetAttribute("barcount", #ns.barOrder)
end

-- Opening or closing from /fbag or the mouse. Out of combat it goes through the snippet so the
-- pad follows; in combat the window just shows/hides and the pad catches up afterwards.
function ns.PadToggle(on)
    if combat() then return false end
    if on ~= padOpen then nav:Click("TOGGLE") end
    return true
end

-- Closed some other way (Escape, the X): hand the d-pad back now, or straight after combat.
function ns.PadClosed()
    if not padOpen then return end
    if combat() then
        releaseAfterCombat = true
    elseif SecureHandlerExecute then
        SecureHandlerExecute(nav, CLOSE)
    end
end

function ns.PadAfterCombat()
    if releaseAfterCombat and ns.frame and not ns.frame:IsShown() and SecureHandlerExecute then
        SecureHandlerExecute(nav, CLOSE)
    end
    releaseAfterCombat = false
end

-- The ForgeBags key (Key Bindings > AddOns) clicks the nav button, so it opens in combat too.
local keyOwner, keysWere = CreateFrame("Frame"), nil
function ns.PadBindKeys()
    if combat() or not GetBindingKey then return end
    local keys = { GetBindingKey("FORGEBAGS_TOGGLE") }
    local sig = table.concat(keys, ",")
    if sig == keysWere then return end
    keysWere = sig
    if ClearOverrideBindings then ClearOverrideBindings(keyOwner) end
    for _, key in ipairs(keys) do SetOverrideBindingClick(keyOwner, false, key, "ForgeBagsNav", "TOGGLE") end
end

-- ForgeBags on the gamepad (#31): while the bags are open, the d-pad walks the slots,
-- A uses the item (Blizzard's own right-click on that slot) and B closes them.
-- WoW won't let addon code change bindings or click item buttons in combat, so the walking runs
-- in Blizzard's secure snippet sandbox on a SecureHandler button. It re-points A at the focused
-- slot's real item button (a click binding) and calls out only to move the highlight.
-- The d-pad, A and B are borrowed only while the bags are open and handed back when they close.
local ADDON, ns = ...

-- Restricted code: no functions, no math library. Persistent state: OPEN, BAG, SLOT.
local NAV = [[
    if button == "TOGGLE" or button == "CLOSE" then
        OPEN = (button == "TOGGLE") and not OPEN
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
    local sizes, cols = newtable(), self:GetAttribute("cols") or 12
    for b = 0, 4 do sizes[b] = self:GetAttribute("size" .. b) or 0 end
    BAG, SLOT = BAG or 0, SLOT or 1
    if (sizes[BAG] or 0) == 0 or SLOT > sizes[BAG] then
        local first
        for b = 0, 4 do if not first and sizes[b] > 0 then first = b end end
        if not first then return end
        BAG, SLOT = first, 1
    end
    local n, col = sizes[BAG], (SLOT - 1) % cols
    local prev, nxt = BAG - 1, BAG + 1
    while prev >= 0 and sizes[prev] == 0 do prev = prev - 1 end
    while nxt <= 4 and sizes[nxt] == 0 do nxt = nxt + 1 end
    if button == "LEFT" then
        if SLOT > 1 then SLOT = SLOT - 1 elseif prev >= 0 then BAG, SLOT = prev, sizes[prev] end
    elseif button == "RIGHT" then
        if SLOT < n then SLOT = SLOT + 1 elseif nxt <= 4 then BAG, SLOT = nxt, 1 end
    elseif button == "UP" then
        if SLOT - cols >= 1 then SLOT = SLOT - cols
        elseif prev >= 0 then
            local pn = sizes[prev]
            local s = (pn - 1) - ((pn - 1) % cols) + col + 1
            if s > pn then s = pn end
            BAG, SLOT = prev, s
        end
    elseif button == "DOWN" then
        local lastRow = (n - 1) - ((n - 1) % cols)
        if SLOT + cols <= n then SLOT = SLOT + cols
        elseif SLOT - 1 < lastRow then SLOT = n
        elseif nxt <= 4 then
            local s = col + 1
            if s > sizes[nxt] then s = sizes[nxt] end
            BAG, SLOT = nxt, s
        end
    end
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
        if ns.frame:IsShown() then ns.frame:Hide() end
    end
end

function nav:Focus(bag, slot)
    local b = ns.buttons[bag] and ns.buttons[bag][slot]
    if not (b and ns.frame) then return end
    if not ns.frame:IsShown() then ns.frame:Show() end  -- the d-pad is still ours: show where it is
    if not highlight then
        highlight = ns.frame:CreateTexture(nil, "OVERLAY", nil, 7)
        highlight:SetTexture("Interface\\Buttons\\CheckButtonHilight")
        highlight:SetBlendMode("ADD")
    end
    highlight:ClearAllPoints()
    highlight:SetPoint("TOPLEFT", b, "TOPLEFT", -3, 3)
    highlight:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", 3, -3)
    highlight:Show()
    ns.focus = { bag, slot }
    if GameTooltip and GameTooltip.SetBagItem then
        GameTooltip:SetOwner(b, "ANCHOR_LEFT")
        GameTooltip:SetBagItem(bag, slot)
        GameTooltip:Show()
    end
end

-- Bag sizes and the row width, for the snippet. Attributes can't change in combat; the
-- next layout after combat catches up (a bag swap mid-fight is rare).
function ns.PadLayout(sizes, cols)
    if combat() then return end
    nav:SetAttribute("cols", cols)
    for bag = 0, 4 do nav:SetAttribute("size" .. bag, sizes[bag] or 0) end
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

-- ForgeBags bag bar (#31): your four bag slots across the top of the window.
-- Click or drag a bag off to pick it up; drop a bag (from the grid or the cursor) on a slot to
-- equip it; drop a picked-up bag on an empty grid slot to unequip it. That last part is
-- Blizzard's own item button doing what it always does. WoW refuses bag swaps in combat itself.
local ADDON, ns = ...

local BAR, SLOT_SIZE = 30, 4
local EMPTY = "Interface\\PaperDoll\\UI-PaperDoll-Slot-Bag"
local bar = {}
ns.bagbar = bar

local function invSlot(bag)
    local f = (C_Container and C_Container.ContainerIDToInventoryID) or ContainerIDToInventoryID
    return f and f(bag)
end
ns.InvSlot = invSlot

local function put(bag)
    local id = invSlot(bag)
    if not id then return end
    if CursorHasItem and CursorHasItem() then
        if PutItemInBag then PutItemInBag(id) end
    elseif PickupBagFromSlot then
        PickupBagFromSlot(id)
    end
    ns.Log(string.format("bag slot %d: %s", bag, CursorHasItem and CursorHasItem() and "picked up" or "put in"))
end

function ns.BuildBagBar(frame, title)
    for bag = 1, 4 do
        local b = CreateFrame("Button", "ForgeBagsFrameBagSlot" .. bag, frame)
        b:SetSize(BAR, BAR)
        b:SetPoint("TOPLEFT", frame, "TOPLEFT", 14 + (bag - 1) * (BAR + SLOT_SIZE), -32)
        b:SetNormalTexture("Interface\\Buttons\\UI-Quickslot2")
        local nt = b:GetNormalTexture()
        if nt then nt:ClearAllPoints(); nt:SetPoint("TOPLEFT", b, "TOPLEFT", -12, 12); nt:SetPoint("BOTTOMRIGHT", b, "BOTTOMRIGHT", 12, -12) end
        b:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
        local icon = b:CreateTexture(nil, "ARTWORK")
        icon:SetAllPoints(b)
        rawset(b, "fbIcon", icon)
        b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
        b:RegisterForDrag("LeftButton")
        b:SetScript("OnClick", function() put(bag) end)
        b:SetScript("OnDragStart", function() put(bag) end)
        b:SetScript("OnReceiveDrag", function() put(bag) end)
        b:SetScript("OnEnter", function(self)
            if not GameTooltip then return end
            GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
            local id = invSlot(bag)
            if not (id and GameTooltip:SetInventoryItem("player", id)) then
                GameTooltip:SetText("Empty bag slot")
                GameTooltip:AddLine("Drop a bag here to equip it.", 1, 1, 1)
            else
                GameTooltip:AddLine("Drag it to an empty slot below to take it off.", 1, 1, 1)
            end
            GameTooltip:Show()
        end)
        b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
        bar[bag] = b
    end
end

-- Paint the four slots; returns the height the bar takes above the grid.
function ns.UpdateBagBar()
    for bag, b in pairs(bar) do
        local id = invSlot(bag)
        local tex = id and GetInventoryItemTexture and GetInventoryItemTexture("player", id)
        rawget(b, "fbIcon"):SetTexture(tex or EMPTY)
    end
    return BAR + 8
end

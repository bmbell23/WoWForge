-- ForgeBags 0.2 (#31): the combat test before the real build.
-- One window, one big bag (every bag's slots in one grid) with the bags themselves on top. Every slot is a Blizzard item button
-- (ContainerFrameItemButtonTemplate), so right-click uses the item exactly as Blizzard's own
-- bags do, in combat included. All the buttons are made at load for the biggest bag there is,
-- so nothing is ever created mid-fight; a bag swap only shows/hides and re-points buttons.
-- A flight recorder notes what WoW blocked, if anything: /fbag log.
-- Opens with the keybind (Key Bindings > AddOns) or /fbag. Blizzard's bags are left alone.
local ADDON, ns = ...
local UI = ns.ForgeUI

local DEFAULTS = {
    columns = 12,  -- slots per line before a bag's row wraps
    sort = true,   -- show the bags sorted (gear, consumables, trade goods...); items never move
}

BINDING_NAME_FORGEBAGS_TOGGLE = "ForgeBags: open / close your bags"

local BAGS = { 0, 1, 2, 3, 4, 5 }  -- the backpack, four bag slots, and the reagent bag (5) where the client has one
local MAX_SLOTS = 36            -- the biggest bag any client has
local SIZE, GAP, PAD, LABEL = 37, 4, 14, 16
local TEMPLATE = "ContainerFrameItemButtonTemplate"
local EXTRAS = { "ExtendedSlot", "BagIndicator", "BattlepayItemTexture", "NewItemTexture", "UpgradeIcon" }
-- Specialty bags get a faint tint on their slots (constants, not settings: README rule 6).
-- Keys are bag-family bits from GetContainerNumFreeSlots; "reagent" is the reagent bag slot.
local TINTS = {
    reagent = { 0.55, 0.85, 0.80 },  -- soft teal
    [32]    = { 0.60, 0.90, 0.55 },  -- herbs: sage
    [64]    = { 0.80, 0.65, 1.00 },  -- enchanting: lavender
    [4]     = { 0.85, 0.55, 0.85 },  -- soul shards: plum
    [1]     = { 0.95, 0.80, 0.55 },  -- quiver: leather
    [2]     = { 0.95, 0.80, 0.55 },  -- ammo pouch: leather
    [8]     = { 0.90, 0.70, 0.50 },  -- leatherworking: tan
    [128]   = { 0.95, 0.85, 0.55 },  -- engineering: brass
    [1024]  = { 0.70, 0.80, 0.95 },  -- mining: slate blue
    [512]   = { 0.70, 0.95, 0.95 },  -- gems: ice
    [16]    = { 0.95, 0.90, 0.70 },  -- inscription: parchment
}
local EMPTY_ART = "Interface\\PaperDoll\\UI-Backpack-EmptySlot"

local db, frame, title, footer
local holders, buttons = {}, {}  -- by bag; buttons[bag][slot]
local status = { template = "not built", made = 0, blocked = 0, protected = false }
local dirty = true
local events = CreateFrame("Frame")
ns.events, ns.status, ns.buttons, ns.holders = events, status, buttons, holders

local function say(msg) print("|cff3fa0ffForgeBags|r " .. msg) end

-- Flight recorder in the saved variables (not in DEFAULTS: it's a list).
local LOG_MAX = 200
function ns.Log(what)
    local root = _G.ForgeBagsDB
    if type(root) ~= "table" then return end
    if type(root.log) ~= "table" then root.log = {} end
    local stamp = (date and date("%m-%d %H:%M:%S")) or ""
    local combat = (InCombatLockdown and InCombatLockdown()) and " [combat]" or ""
    root.log[#root.log + 1] = stamp .. combat .. " " .. tostring(what)
    while #root.log > LOG_MAX do table.remove(root.log, 1) end
end

---------------------------------------------------------------------------
-- The container API: C_Container on newer clients, the old globals on older ones.
---------------------------------------------------------------------------
local function api(name)
    return (C_Container and C_Container[name]) or _G[name]
end
ns.api = (C_Container and C_Container.GetContainerNumSlots) and "C_Container" or "classic"

function ns.NumSlots(bag)
    local f = api("GetContainerNumSlots")
    return (f and f(bag)) or 0
end

-- icon, count, locked, quality, link (all nil for an empty slot)
function ns.Item(bag, slot)
    if C_Container and C_Container.GetContainerItemInfo then
        local i = C_Container.GetContainerItemInfo(bag, slot)
        if type(i) ~= "table" then return nil end
        return i.iconFileID, i.stackCount, i.isLocked, i.quality, i.hyperlink
    elseif GetContainerItemInfo then
        local tex, count, locked, quality, _, _, link = GetContainerItemInfo(bag, slot)
        return tex, count, locked, quality, link
    end
end

function ns.BagName(bag)
    if bag == 0 then return BACKPACK_TOOLTIP or "Backpack" end
    local f = api("GetBagName")
    return (f and f(bag)) or ("Bag " .. bag)
end

---------------------------------------------------------------------------
-- Building: once, at load. Plain (unprotected) frames, so showing, hiding and moving them
-- is allowed in combat. Only the item buttons carry Blizzard's template.
---------------------------------------------------------------------------
-- WoW Forever 1.60.1 runs Blizzard's Mainline (retail) UI code: its item template expects the
-- "ItemButton" widget type (which brings NormalTexture), and errors as a plain Button (#31).
-- Older clients have no ItemButton type, so fall back to Button there.
local kind
local function newButton(holder, bag, slot)
    local name = holder:GetName() .. "Item" .. slot
    local ok, b
    if kind ~= "Button" then
        ok, b = pcall(CreateFrame, "ItemButton", name, holder, TEMPLATE)
        if ok and b then kind = "ItemButton" elseif not kind then kind = "Button" end
    end
    if kind == "Button" then ok, b = pcall(CreateFrame, "Button", name, holder, TEMPLATE) end
    if not ok or not b then
        status.template = "FAILED (" .. tostring(b) .. "), plain buttons: clicks won't use items"
        b = CreateFrame("Button", name, holder)
    end
    b:SetID(slot)
    b:SetSize(SIZE, SIZE)
    b:Hide()
    -- After Blizzard's own click handler (never instead of it): note what was clicked.
    b:HookScript("OnClick", function(_, button)
        local _, count, _, _, link = ns.Item(bag, slot)
        ns.Log(string.format("%s-click bag %d slot %d: %s x%s", tostring(button), bag, slot,
            tostring(link or "empty"), tostring(count or 0)))
    end)
    status.made = status.made + 1
    return b
end

function ns.Build()
    if frame then return end
    status.template = TEMPLATE
    local backdrop = BackdropTemplateMixin and "BackdropTemplate" or nil
    frame = CreateFrame("Frame", "ForgeBagsFrame", UIParent, backdrop)
    frame:Hide()
    frame:SetFrameStrata("HIGH")
    frame:SetClampedToScreen(true)
    frame:SetPoint("BOTTOMRIGHT", UIParent, "BOTTOMRIGHT", -80, 110)
    frame:EnableMouse(true)
    frame:SetMovable(true)
    frame:RegisterForDrag("LeftButton")
    frame:SetScript("OnDragStart", function(self) self:StartMoving() end)
    frame:SetScript("OnDragStop", function(self) self:StopMovingOrSizing() end)
    if rawget(frame, "SetBackdrop") or (frame.SetBackdrop and not BackdropTemplateMixin) then
        frame:SetBackdrop({  -- Blizzard's dialog box art
            bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background",
            edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
            tile = true, tileSize = 32, edgeSize = 32,
            insets = { left = 11, right = 12, top = 12, bottom = 11 },
        })
    else
        local bg = frame:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints()
        bg:SetColorTexture(0, 0, 0, 0.8)
    end
    title = frame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    title:SetPoint("TOPLEFT", frame, "TOPLEFT", PAD, -PAD)
    title:SetText("Bags")
    footer = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    footer:SetPoint("BOTTOMLEFT", frame, "BOTTOMLEFT", PAD, PAD)
    pcall(function()
        local close = CreateFrame("Button", nil, frame, "UIPanelCloseButton")
        close:SetPoint("TOPRIGHT", frame, "TOPRIGHT", -4, -4)
    end)
    if type(UISpecialFrames) == "table" then  -- Escape closes it, like Blizzard's bags
        table.insert(UISpecialFrames, "ForgeBagsFrame")
    end
    frame:SetScript("OnShow", function() ns.Update() end)
    frame:SetScript("OnHide", function() if ns.PadClosed then ns.PadClosed() end end)

    for _, bag in ipairs(BAGS) do
        -- The holder's ID is the bag: Blizzard's item button reads bag = parent's ID, slot = own ID.
        local holder = CreateFrame("Frame", "ForgeBagsFrameBag" .. bag, frame)
        holder:SetID(bag)
        holders[bag] = holder
        buttons[bag] = {}
        for slot = 1, MAX_SLOTS do buttons[bag][slot] = newButton(holder, bag, slot) end
    end
    if ns.BuildBagBar then ns.BuildBagBar(frame, title) end
    status.protected = (frame.IsProtected and frame:IsProtected()) and true or false
    status.kind = kind
    -- Does Blizzard's button see the right bag? (Mainline reads it through GetBagID.)
    local probe = buttons[1] and buttons[1][1]
    status.bagid = probe and probe.GetBagID and tostring(select(2, pcall(probe.GetBagID, probe))) or "n/a"
    ns.frame = frame
    ns.Log(string.format("built: %d %s buttons, template %s, api %s, protected %s, bag 1 reads as %s",
        status.made, tostring(kind), status.template, ns.api, tostring(status.protected), status.bagid))
end

---------------------------------------------------------------------------
-- Layout and contents. Nothing here is protected, so it runs in combat too.
---------------------------------------------------------------------------
local function iconOf(b)
    return rawget(b, "icon") or _G[b:GetName() .. "IconTexture"]
end

-- The tint for a bag's slots, or nil for an ordinary bag.
function ns.Tint(bag)
    if bag == 5 then return TINTS.reagent end
    if bag == 0 then return nil end
    local f = api("GetContainerNumFreeSlots")
    local family = f and select(2, f(bag))
    if type(family) ~= "number" or family == 0 then return nil end
    for bit, tint in pairs(TINTS) do
        if type(bit) == "number" and family % (bit * 2) >= bit then return tint end
    end
end

-- Highlight one bag's items (the others dim); nil lights them all.
local litBag
function ns.HighlightBag(bag)
    litBag = bag
    for _, bg in ipairs(BAGS) do
        local a = (bag == nil or bag == bg) and 1 or 0.3
        for slot = 1, MAX_SLOTS do buttons[bg][slot]:SetAlpha(a) end
    end
end

-- isQuestItem, startsQuest (an item that starts a quest you haven't picked up).
function ns.QuestInfo(bag, slot)
    if C_Container and C_Container.GetContainerItemQuestInfo then
        local q = C_Container.GetContainerItemQuestInfo(bag, slot)
        if type(q) == "table" then return q.isQuestItem or q.questID ~= nil, (q.questID ~= nil and not q.isActive) end
    elseif GetContainerItemQuestInfo then
        local isQuest, questID, isActive = GetContainerItemQuestInfo(bag, slot)
        return isQuest or questID ~= nil, (questID ~= nil and not isActive)
    end
    return false, false
end

local function paint(b, bag, slot)
    local tex, count, locked, quality, link = ns.Item(bag, slot)
    local icon = iconOf(b)
    if icon then
        icon:SetTexture(tex or EMPTY_ART)
        icon:Show()
    end
    if SetItemButtonCount then SetItemButtonCount(b, count or 0) end
    if SetItemButtonDesaturated then SetItemButtonDesaturated(b, locked and true or false) end
    if SetItemButtonQuality then pcall(SetItemButtonQuality, b, tex and quality or nil, link) end
    if ContainerFrame_UpdateCooldown then pcall(ContainerFrame_UpdateCooldown, holders[bag], b) end
    -- Mainline extras Blizzard's own bag code would switch off (the blue ExtendedSlot frame is
    -- for backpack slots unlocked by an authenticator): hide them all, we don't use them.
    for _, key in ipairs(EXTRAS) do
        local r = rawget(b, key)
        if r and r.Hide then r:Hide() end
    end
    -- Junk and quest items, marked the way Blizzard's own bags do: the small gold coin in the
    -- corner for grey junk (and the icon a touch dimmer), the gold quest border, or the "!"
    -- for an item that starts a quest.
    local junk = tex and quality == 0
    local junkIcon = rawget(b, "JunkIcon")
    if junkIcon then junkIcon:SetShown(junk and true or false) end
    local isQuest, starts = false, false
    if tex then isQuest, starts = ns.QuestInfo(bag, slot) end
    local qt = rawget(b, "IconQuestTexture") or _G[b:GetName() .. "IconQuestTexture"]
    if qt then
        if isQuest then
            qt:SetTexture(starts and (TEXTURE_ITEM_QUEST_BANG or "Interface\\ContainerFrame\\UI-Icon-QuestBang")
                or (TEXTURE_ITEM_QUEST_BORDER or "Interface\\ContainerFrame\\UI-Icon-QuestBorder"))
            qt:Show()
        else
            qt:Hide()
        end
    end
    local tint = ns.Tint(bag)
    local r, g, bl = 1, 1, 1
    if tint then r, g, bl = tint[1], tint[2], tint[3] end
    if icon and icon.SetVertexColor then
        local v = junk and 0.8 or 1
        if tex then icon:SetVertexColor(v, v, v) else icon:SetVertexColor(r, g, bl) end
    end
    local border = rawget(b, "NormalTexture") or (b.GetNormalTexture and b:GetNormalTexture())
    if border and border.SetVertexColor then border:SetVertexColor(r, g, bl) end
    return tex ~= nil
end

---------------------------------------------------------------------------
-- Sorting is for the eye only: each button is still its real bag slot, we just place them in
-- order. Nothing ever moves in your bags, so it's instant, free and fine in combat. In combat
-- the order holds still (so the d-pad's A stays on the slot you see, and nothing jumps around);
-- it re-sorts when the fight ends.
---------------------------------------------------------------------------
-- Groups in display order. classIDs are Blizzard's Enum.ItemClass.
local GROUP = { gear = 1, consumable = 2, reagent = 3, tradegoods = 4, quest = 5, other = 6, junk = 7, empty = 9 }
local BY_CLASS = { [2] = "gear", [4] = "gear", [0] = "consumable", [5] = "reagent", [7] = "tradegoods",
                   [12] = "quest", [1] = "other", [9] = "other", [15] = "other" }

local function sortKey(bag, slot)
    local tex, count, _, quality, link = ns.Item(bag, slot)
    if not tex then return GROUP.empty, 0, "", 0 end
    local info = (C_Item and C_Item.GetItemInfoInstant) or GetItemInfoInstant
    local id, classID, subID
    if info and link then
        local r = { pcall(info, link) }
        if r[1] then id, classID, subID = r[2], r[7], r[8] end
    end
    local group = (quality == 0 and "junk") or (ns.QuestInfo(bag, slot) and "quest")
        or BY_CLASS[classID or -1] or "other"
    local name = link and string.match(link, "%[(.-)%]") or ""
    return GROUP[group], (subID or 0), name, -(count or 1), id
end

-- The slots to show, in order: { {bag, slot}, ... }.
local order, orderSig = {}, ""
function ns.Order()
    local sizes, sig = {}, {}
    for _, bag in ipairs(BAGS) do
        sizes[bag] = math.min(ns.NumSlots(bag), MAX_SLOTS)
        sig[#sig + 1] = sizes[bag]
    end
    sig = table.concat(sig, ",")
    local frozen = InCombatLockdown and InCombatLockdown() and sig == orderSig and #order > 0
    if not frozen then
        local list = {}
        for _, bag in ipairs(BAGS) do
            for slot = 1, sizes[bag] do
                local k = { bag = bag, slot = slot }
                k.g, k.sub, k.name, k.count = sortKey(bag, slot)
                list[#list + 1] = k
            end
        end
        if not db or db.profile.sort then
            table.sort(list, function(x, y)
                if x.g ~= y.g then return x.g < y.g end
                if x.sub ~= y.sub then return x.sub < y.sub end
                if x.name ~= y.name then return x.name < y.name end  -- same item: stacks side by side
                if x.count ~= y.count then return x.count < y.count end
                if x.bag ~= y.bag then return x.bag < y.bag end
                return x.slot < y.slot
            end)
        end
        order, orderSig = list, sig
    end
    return order, sizes
end

-- One big bag: every slot of every bag in a single grid. Bag sizes can change mid-fight, so
-- this only shows/hides and anchors, never creates.
function ns.Update()
    if not frame then return end
    dirty = false
    local cols = math.max(4, math.min(MAX_SLOTS, tonumber(db and db.profile.columns) or 12))
    local top = PAD + LABEL + 4
    if ns.UpdateBagBar then top = top + ns.UpdateBagBar() end
    local list, sizes = ns.Order()
    local placed = {}
    local free = 0
    for i, k in ipairs(list) do
        local b = buttons[k.bag][k.slot]
        if not paint(b, k.bag, k.slot) then free = free + 1 end
        b:ClearAllPoints()
        b:SetPoint("TOPLEFT", frame, "TOPLEFT", PAD + ((i - 1) % cols) * (SIZE + GAP),
            -(top + math.floor((i - 1) / cols) * (SIZE + GAP)))
        b:Show()
        placed[b] = true
    end
    for _, bag in ipairs(BAGS) do
        holders[bag]:SetAllPoints(frame)
        for slot = 1, MAX_SLOTS do
            local b = buttons[bag][slot]
            if not placed[b] then b:Hide() end
        end
    end
    local n = #list
    footer:SetText(string.format("%d free of %d", free, n))
    ns.free, ns.total = free, n
    if ns.PadLayout then ns.PadLayout(list, cols) end
    local lines = math.max(1, math.ceil(n / cols))
    frame:SetSize(math.max(math.min(n, cols) * (SIZE + GAP), 200) + PAD * 2,
        top + lines * (SIZE + GAP) + LABEL + PAD)
end

-- The order for the gamepad driver even while closed, so a first open in combat can navigate.
function ns.PadSizes()
    if not ns.PadLayout then return end
    if ns.UpdateBagBar and frame and not (InCombatLockdown and InCombatLockdown()) then ns.UpdateBagBar() end
    ns.PadLayout((ns.Order()), math.max(4, math.min(MAX_SLOTS, tonumber(db and db.profile.columns) or 12)))
end

function ns.Toggle(on)
    if not frame then return end
    if on == nil then on = not frame:IsShown() end
    if ns.PadToggle and ns.PadToggle(on) then  -- out of combat: through the pad, so it follows
        if on and dirty then ns.Update() end
        return
    end
    if on then
        frame:Show()
        if dirty then ns.Update() end
        if InCombatLockdown and InCombatLockdown() then ns.Log("opened in combat") end
    else
        frame:Hide()
    end
end

---------------------------------------------------------------------------
-- Slash
---------------------------------------------------------------------------
local function statusLine()
    return string.format("template %s, %d %s buttons, api %s, frame protected: %s, bag 1 reads as %s, gamepad %s, blocked this session: %d",
        status.template, status.made, tostring(status.kind), ns.api, tostring(status.protected),
        tostring(status.bagid), tostring(status.pad), status.blocked)
end

SLASH_FORGEBAGS1 = "/fbag"
SlashCmdList.FORGEBAGS = function(input)
    if not db then return end
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd = string.lower(cmd or "")
    if cmd == "" or cmd == "toggle" then
        ns.Toggle()
    elseif cmd == "show" then
        ns.Toggle(true)
    elseif cmd == "hide" then
        ns.Toggle(false)
    elseif cmd == "sort" and (arg == "on" or arg == "off") then
        db.profile.sort = arg == "on"
        orderSig = ""
        ns.Update()
        say(db.profile.sort and "bags shown sorted: gear, consumables, reagents, trade goods, quest, other, junk, then empty"
            or "bags shown in their real order")
    elseif cmd == "columns" and tonumber(arg) then
        db.profile.columns = math.max(4, math.min(MAX_SLOTS, math.floor(tonumber(arg))))
        ns.Update()
        say("rows wrap after " .. db.profile.columns .. " slots")
    elseif cmd == "log" then
        local log = type(ForgeBagsDB) == "table" and type(ForgeBagsDB.log) == "table" and ForgeBagsDB.log or {}
        local n = tonumber(arg) or 20
        say(string.format("last %d of %d log lines:", math.min(n, #log), #log))
        for i = math.max(1, #log - n + 1), #log do print("  " .. log[i]) end
    elseif cmd == "char" then
        db:UseCharacter(true); ns.Update(); say("this character now has its own settings")
    elseif cmd == "account" then
        db:UseCharacter(false); ns.Update(); say("this character uses the account-wide settings")
    elseif cmd == "reset" then
        db:Reset(); ns.Update(); say("settings reset")
    else
        say("/fbag opens and closes your bags (or bind a key: Key Bindings > AddOns). "
            .. "Also: sort on|off, columns <n>, log [n], char, account, reset")
        say("now: " .. statusLine())
    end
end

---------------------------------------------------------------------------
-- Events
---------------------------------------------------------------------------
events:RegisterEvent("ADDON_LOADED")
UI.RegisterEvents(events, {
    "BAG_UPDATE", "BAG_UPDATE_DELAYED", "ITEM_LOCK_CHANGED", "BAG_UPDATE_COOLDOWN",
    "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "PLAYER_LOGIN", "UPDATE_BINDINGS",
    "BAG_CONTAINER_UPDATE", "PLAYER_EQUIPMENT_CHANGED",
    "BANKFRAME_OPENED", "PLAYERBANKSLOTS_CHANGED", "PLAYER_LOGOUT", "ADDON_ACTION_BLOCKED", "ADDON_ACTION_FORBIDDEN",
})
events:SetScript("OnEvent", function(_, event, arg1, arg2)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeBagsDB", "ForgeBagsCharDB", DEFAULTS)
            ns.db = db
            ns.Build()
        end
    elseif event == "ADDON_ACTION_BLOCKED" or event == "ADDON_ACTION_FORBIDDEN" then
        -- arg1 = the addon WoW blames, arg2 = the protected function. Note any of them:
        -- someone else's hook can still break a click on ours.
        status.blocked = status.blocked + 1
        ns.Log(string.format("%s: %s called %s", event, tostring(arg1), tostring(arg2)))
        if arg1 == ADDON then
            say("WoW blocked " .. tostring(arg2) .. ". That's what this test is for: send Wren /fbag log.")
        end
    elseif event == "PLAYER_REGEN_DISABLED" then
        ns.Log("combat starts" .. ((frame and frame:IsShown()) and " (bags open)" or ""))
    elseif event == "PLAYER_REGEN_ENABLED" then
        ns.Log("combat ends")
        if ns.PadAfterCombat then ns.PadAfterCombat() end
        if ns.PadBindKeys then ns.PadBindKeys() end
        if frame and frame:IsShown() then ns.Update() else ns.PadSizes() end  -- re-sort after the fight
    elseif event == "BANKFRAME_OPENED" or event == "PLAYERBANKSLOTS_CHANGED" then
        if ns.SnapshotAlts then ns.SnapshotAlts("bank") end
    elseif event == "PLAYER_LOGOUT" then
        if ns.SnapshotAlts then ns.SnapshotAlts("bags") end
    elseif event == "PLAYER_LOGIN" or event == "UPDATE_BINDINGS" then
        if event == "PLAYER_LOGIN" and ns.SnapshotAlts then ns.SnapshotAlts("bags") end
        if ns.PadBindKeys then ns.PadBindKeys() end
        ns.PadSizes()
    elseif frame then
        -- Contents, locks or cooldowns changed: repaint if we're open, else on the next open.
        if event == "BAG_UPDATE_DELAYED" and ns.SnapshotAlts then ns.SnapshotAlts("bags") end
        if frame:IsShown() then ns.Update() else dirty = true; ns.PadSizes() end
    end
end)

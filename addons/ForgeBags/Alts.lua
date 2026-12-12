-- ForgeBags: what all your characters carry (#31). Each character's bags (and bank, after a
-- visit to the banker) are counted into the account-wide ForgeBagsDB.chars, and every item
-- tooltip lists every character holding it, with bags/bank split and a total.
-- A character shows up once it has logged in with ForgeBags installed.
local ADDON, ns = ...

local SKIP = { [6948] = true }  -- Hearthstone: everyone has one
local BANK = { -1, 6, 7, 8, 9, 10, 11, 12 }  -- the bank and its bag slots (Mainline numbering: 5 is the reagent bag)

local function api(name) return (C_Container and C_Container[name]) or _G[name] end
local function idOf(link) return link and tonumber(string.match(link, "item:(%d+)")) end

local function root()
    local db = _G.ForgeBagsDB
    if type(db) ~= "table" then return nil end
    if type(db.chars) ~= "table" then db.chars = {} end
    return db.chars
end

local function me()
    local name = UnitName and UnitName("player") or "?"
    local realm = GetRealmName and GetRealmName() or ""
    return name .. "-" .. realm, name
end

local function count(bags)
    local t = {}
    local numSlots = api("GetContainerNumSlots")
    for _, bag in ipairs(bags) do
        for slot = 1, (numSlots and numSlots(bag) or 0) do
            local _, n, _, _, link = ns.Item(bag, slot)
            local id = idOf(link)
            if id and not SKIP[id] then t[id] = (t[id] or 0) + (n or 1) end
        end
    end
    return t
end

-- Snapshot this character's bags (always) or bank (only while it's open: the bank is unreadable
-- elsewhere, so the last visit's counts stay).
function ns.SnapshotAlts(which)
    local chars = root()
    if not chars then return end
    local key, name = me()
    local c = chars[key] or {}
    chars[key] = c
    c.name = name
    if UnitClass then c.class = select(2, UnitClass("player")) end
    c.seen = time and time() or 0
    if which == "bank" then
        c.bank = count(BANK)
    else
        c.bags = count({ 0, 1, 2, 3, 4, 5 })
    end
end

local function colored(c)
    local cc = c.class and RAID_CLASS_COLORS and RAID_CLASS_COLORS[c.class]
    if cc and cc.colorStr then return "|c" .. cc.colorStr .. c.name .. "|r" end
    return c.name or "?"
end

-- The lines for one item: every character holding it, most first, then the total.
function ns.AltLines(id)
    local chars = root()
    if not (chars and id) or SKIP[id] then return {} end
    local rows, total = {}, 0
    for _, c in pairs(chars) do
        local b, k = (c.bags and c.bags[id]) or 0, (c.bank and c.bank[id]) or 0
        if b + k > 0 then
            local where = (k > 0 and b > 0) and string.format("%d (bags %d, bank %d)", b + k, b, k)
                or (k > 0 and string.format("%d (bank)", k)) or tostring(b)
            rows[#rows + 1] = { b + k, colored(c), where }
            total = total + b + k
        end
    end
    table.sort(rows, function(x, y) return x[1] > y[1] end)
    local out = {}
    for _, r in ipairs(rows) do out[#out + 1] = { r[2], r[3] } end
    if #rows > 1 then out[#out + 1] = { "Total", tostring(total) } end
    return out
end

local function addLines(tt, id)
    local lines = ns.AltLines(id)
    if #lines == 0 then return end
    tt:AddLine(" ")
    for _, l in ipairs(lines) do tt:AddDoubleLine(l[1], l[2], 1, 1, 1, 1, 1, 1) end
end

-- Mainline tooltips go through TooltipDataProcessor; older clients fire OnTooltipSetItem.
if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
    TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tt, data)
        if tt == GameTooltip or tt == ItemRefTooltip then addLines(tt, data and data.id) end
    end)
elseif GameTooltip and GameTooltip.HookScript then
    GameTooltip:HookScript("OnTooltipSetItem", function(tt)
        local _, link = tt:GetItem()
        addLines(tt, idOf(link))
    end)
end

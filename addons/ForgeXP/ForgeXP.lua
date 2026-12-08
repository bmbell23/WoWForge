-- ForgeXP: XP as a percentage. Blue normally, purple while rested XP is banked.
-- Hides Blizzard's XP bar (toggle with /fxp blizz). Settings are account-wide
-- unless this character opts in with /fxp char.
local ADDON, ns = ...

local DEFAULTS = {
    point = "BOTTOM", x = 0, y = 52,
    scale = 1.0,
    locked = true,
    hideBlizzard = true,
    decimals = 2,
    normal = { r = 0.25, g = 0.63, b = 1.00 },  -- XP blue
    rested = { r = 0.69, g = 0.33, b = 1.00 },  -- rested purple
}

local db
local frame = CreateFrame("Frame", "ForgeXPFrame", UIParent)
frame:SetSize(120, 22)
frame:SetClampedToScreen(true)
local text = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
text:SetPoint("CENTER")
ns.frame, ns.text = frame, text

local function maxLevel()
    return (GetMaxPlayerLevel and GetMaxPlayerLevel()) or MAX_PLAYER_LEVEL or 60
end

-- Pure: the label and colour for a given XP state (tested offline).
function ns.Format(cur, max, rested, decimals, colors)
    if not max or max <= 0 then return nil end
    local pct = math.floor(cur / max * 100 * 10 ^ decimals) / 10 ^ decimals
    local label = string.format("%." .. decimals .. "f%%", pct)
    local c = (rested and rested > 0) and colors.rested or colors.normal
    return label, c
end

function ns.Update()
    if not db then return end
    if UnitLevel("player") >= maxLevel() then
        frame:Hide()
        return
    end
    local label, c = ns.Format(UnitXP("player"), UnitXPMax("player"), GetXPExhaustion(),
        db.profile.decimals, db.profile)
    if not label then frame:Hide() return end
    text:SetText(label)
    text:SetTextColor(c.r, c.g, c.b)
    frame:Show()
end

-- Blizzard's bar: MainMenuExpBar on the 1.x client. Guarded, since frame names can
-- differ between clients; a missing frame is simply skipped.
local hooked = {}
local function applyBlizzard()
    for _, name in ipairs({ "MainMenuExpBar", "ExhaustionTick" }) do
        local bar = _G[name]
        if bar then
            if db.profile.hideBlizzard then
                bar:Hide()
                if not hooked[name] then
                    hooked[name] = true
                    bar:HookScript("OnShow", function(self)
                        if db.profile.hideBlizzard then self:Hide() end
                    end)
                end
            elseif name == "MainMenuExpBar" and UnitLevel("player") < maxLevel() then
                bar:Show()
            end
        end
    end
end

local function applyLayout()
    local p = db.profile
    frame:ClearAllPoints()
    frame:SetPoint(p.point, UIParent, p.point, p.x, p.y)
    frame:SetScale(p.scale)
    frame:EnableMouse(not p.locked)
    frame:SetMovable(not p.locked)
end
ns.ApplyLayout = applyLayout

frame:RegisterForDrag("LeftButton")
frame:SetScript("OnDragStart", function(self) if not db.profile.locked then self:StartMoving() end end)
frame:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local point, _, _, x, y = self:GetPoint()
    db.profile.point, db.profile.x, db.profile.y = point, math.floor(x + 0.5), math.floor(y + 0.5)
end)

local function say(msg) print("|cff3fa0ffForgeXP|r " .. msg) end

local function applyAll()
    applyLayout()
    applyBlizzard()
    ns.Update()
end

SLASH_FORGEXP1 = "/fxp"
SlashCmdList.FORGEXP = function(input)
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd = string.lower(cmd or "")
    local p = db.profile
    if cmd == "unlock" then
        p.locked = false; say("unlocked: drag the text, then /fxp lock")
    elseif cmd == "lock" then
        p.locked = true; say("locked")
    elseif cmd == "scale" and tonumber(arg) then
        p.scale = math.max(0.5, math.min(3, tonumber(arg))); say("scale " .. p.scale)
    elseif cmd == "decimals" and tonumber(arg) then
        p.decimals = math.max(0, math.min(3, math.floor(tonumber(arg)))); say("decimals " .. p.decimals)
    elseif cmd == "blizz" then
        p.hideBlizzard = not p.hideBlizzard
        say(p.hideBlizzard and "default XP bar hidden" or "default XP bar shown")
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset")
    else
        say("commands: unlock, lock, scale <0.5-3>, decimals <0-3>, blizz, char, account, reset")
        say(string.format("now: %s settings, scale %s, default bar %s",
            db:IsCharacter() and "character" or "account", p.scale,
            p.hideBlizzard and "hidden" or "shown"))
        return
    end
    applyAll()
end

frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_ENTERING_WORLD")
frame:RegisterEvent("PLAYER_XP_UPDATE")
frame:RegisterEvent("PLAYER_LEVEL_UP")
frame:RegisterEvent("UPDATE_EXHAUSTION")
frame:RegisterEvent("PLAYER_UPDATE_RESTING")
frame:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeXPDB", "ForgeXPCharDB", DEFAULTS)
            ns.db = db
            applyLayout()
        end
    elseif event == "PLAYER_ENTERING_WORLD" or event == "PLAYER_LEVEL_UP" then
        if db then applyAll() end
    else
        ns.Update()
    end
end)

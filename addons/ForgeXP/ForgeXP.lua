-- ForgeXP: XP as a percentage. Blue normally, purple while rested XP is banked.
-- It *is* the XP bar: the text is a child of the client's own XP bar, whose art goes
-- invisible while the frame stays real. Moving, scaling, hiding or fading that bar
-- (edit mode, movers, fader addons) does the same to ForgeXP.
-- Settings are account-wide unless this character opts in with /fxp char.
local ADDON, ns = ...

-- The client's XP bar, newest UI first. /fxp frame (while hovering) overrides it.
local HOSTS = { "MainStatusTrackingBarContainer", "StatusTrackingBarManager", "MainMenuExpBar" }
local EXTRAS = { "ExhaustionTick" }  -- bits drawn on top of the bar that also go invisible

-- The client's own XP bar colours (not settings, so old saved values can't pin them).
local COLORS = {
    normal = { r = 0.00, g = 0.39, b = 0.88 },  -- Blizzard's XP-bar blue
    rested = { r = 0.58, g = 0.00, b = 0.55 },  -- Blizzard's XP-bar purple
}
ns.COLORS = COLORS

local DEFAULTS = {
    anchor = nil,  -- frame name picked with /fxp frame; nil = first of HOSTS
    scale = 1.0,
    hideBlizzard = true,
    decimals = 2,
}

local db
local frame = CreateFrame("Frame", "ForgeXPFrame", UIParent)
frame:SetSize(120, 22)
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
    local host = ns.Host()
    if UnitLevel("player") >= maxLevel() or (host and not host:IsShown()) then
        frame:Hide()  -- no XP to show, or the client hid its XP bar
        return
    end
    local label, c = ns.Format(UnitXP("player"), UnitXPMax("player"), GetXPExhaustion(),
        db.profile.decimals, COLORS)
    if not label then frame:Hide() return end
    text:SetText(label)
    text:SetTextColor(c.r, c.g, c.b)
    frame:Show()
end

-- The host bar: the user's pick, else the first default that exists.
function ns.Host()
    local name = db and db.profile.anchor
    if name and _G[name] then return _G[name], name end
    for _, n in ipairs(HOSTS) do
        if _G[n] then return _G[n], n end
    end
end

-- Invisible, not hidden: a hidden bar can't be moved, and it keeps its hover tooltip.
-- Only the bar's art (its textures and child frames) goes to alpha 0; the bar's own
-- alpha is left to the client and fader addons, and ForgeXP (a child) inherits it.
-- An Edit Mode system keeps its selection highlight, so it can still be grabbed.
local function setVisible(host, on)
    local a = on and 1 or 0
    local selection = rawget(host, "Selection")
    for _, child in ipairs({ host:GetChildren() }) do
        if child ~= selection and child ~= frame then child:SetAlpha(a) end
    end
    for _, region in ipairs({ host:GetRegions() }) do region:SetAlpha(a) end
    if host.GetStatusBarTexture then
        local tex = host:GetStatusBarTexture()
        if tex then tex:SetAlpha(a) end
    end
    for _, n in ipairs(EXTRAS) do
        if _G[n] then _G[n]:SetAlpha(a) end
    end
end

local hooked = {}
local function follow(host, name)
    if hooked[name] then return end
    hooked[name] = true
    -- Re-run on anything that moves, resizes or shows the bar (edit mode, other movers).
    host:HookScript("OnShow", function() ns.ApplyLayout(); ns.Update() end)
    host:HookScript("OnHide", function() ns.Update() end)
    host:HookScript("OnSizeChanged", function() ns.ApplyLayout() end)
    if hooksecurefunc then
        hooksecurefunc(host, "SetPoint", function() ns.ApplyLayout() end)
    end
end

local pending = false
local function applyLayout()
    if not db then return end
    -- Anchored to a (possibly protected) bar: don't re-anchor mid-fight, do it after.
    if InCombatLockdown and InCombatLockdown() then pending = true return end
    pending = false
    local host, name = ns.Host()
    frame:SetParent(host or UIParent)  -- the bar's alpha, scale and visibility carry to us
    frame:ClearAllPoints()
    if host then
        frame:SetFrameLevel((host:GetFrameLevel() or 0) + 10)
        frame:SetPoint("CENTER", host, "CENTER", 0, 0)
        setVisible(host, not db.profile.hideBlizzard)
        follow(host, name)
    else
        frame:SetPoint("BOTTOM", UIParent, "BOTTOM", 0, 52)  -- no bar found: sensible spot
    end
    frame:SetScale(db.profile.scale)
    frame:EnableMouse(false)  -- clicks and hover fall through to the real bar
end
ns.ApplyLayout = applyLayout

-- The frame under the mouse, on old and new clients.
local function mouseFrame()
    if GetMouseFoci then
        local foci = GetMouseFoci()
        return foci and foci[1]
    end
    return GetMouseFocus and GetMouseFocus()
end

local function say(msg) print("|cff3fa0ffForgeXP|r " .. msg) end

local function applyAll()
    applyLayout()
    ns.Update()
end

SLASH_FORGEXP1 = "/fxp"
SlashCmdList.FORGEXP = function(input)
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd = string.lower(cmd or "")
    local p = db.profile
    if cmd == "frame" then
        if string.lower(arg) == "auto" then
            local old = ns.Host()
            if old then setVisible(old, true) end
            p.anchor = nil; say("back on the default XP bar")
        else
            local f = mouseFrame()
            local name = f and f ~= WorldFrame and f.GetName and f:GetName()
            if not name or name == "" then
                say("hover the XP bar (a named frame) and type /fxp frame again")
                return
            end
            if f ~= frame then
                local old = ns.Host()
                if old and old ~= f then setVisible(old, true) end
                p.anchor = name; say("riding on " .. name)
            end
        end
    elseif cmd == "scale" and tonumber(arg) then
        p.scale = math.max(0.5, math.min(3, tonumber(arg))); say("scale " .. p.scale)
    elseif cmd == "decimals" and tonumber(arg) then
        p.decimals = math.max(0, math.min(3, math.floor(tonumber(arg)))); say("decimals " .. p.decimals)
    elseif cmd == "blizz" then
        p.hideBlizzard = not p.hideBlizzard
        say(p.hideBlizzard and "default XP bar invisible" or "default XP bar shown")
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset")
    else
        local _, hostName = ns.Host()
        say("move it by moving the XP bar. Commands: frame (while hovering the XP bar), frame auto, "
            .. "scale <0.5-3>, decimals <0-3>, blizz, char, account, reset")
        say(string.format("now: on %s, %s settings, scale %s, default bar %s",
            hostName or "nothing (no XP bar found)", db:IsCharacter() and "character" or "account",
            p.scale, p.hideBlizzard and "invisible" or "shown"))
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
frame:RegisterEvent("PLAYER_REGEN_ENABLED")
frame:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeXPDB", "ForgeXPCharDB", DEFAULTS)
            ns.db = db
            applyLayout()
        end
    elseif event == "PLAYER_REGEN_ENABLED" then
        if db and pending then applyAll() end
    elseif event == "PLAYER_ENTERING_WORLD" or event == "PLAYER_LEVEL_UP" then
        if db then applyAll() end
    else
        ns.Update()
    end
end)

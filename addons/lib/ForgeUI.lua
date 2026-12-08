-- ForgeUI: how WoWForge addons handle Blizzard's own frames.
-- Copied into each addon as Libs\ForgeUI.lua (list it in the .toc after ForgeDB.lua).
-- Every rule here was learned in game: see addons/README.md, "Rules from the field".
--
--   local UI = ns.ForgeUI
--   local host, name = UI.Find({ "NewName", "OldName" }, db.profile.anchor)
--   UI.RideOn(myFrame, host)                       -- become part of a Blizzard frame
--   UI.SetArtVisible(host, false, myFrame)         -- hide its look, keep the frame
--   UI.KeepHidden(MinimapCluster, function() return wantHidden end)
--   UI.OutOfCombat("layout", applyLayout)         -- or UI.ForFrame(f, fn): waits only if f is protected
--   local f, name = UI.PickHovered()               -- for "/<cmd> frame" while hovering
-- Never write fields onto Blizzard frames (it taints them); keep state in local tables.
local _, ns = ...
local UI = {}
ns.ForgeUI = UI

-- First frame that exists: the user's pick (a saved name), then the defaults in order.
-- Frame names differ between clients (WoW Forever 1.60.1 included), so always pass a list.
function UI.Find(names, override)
    if override and _G[override] then return _G[override], override end
    for _, n in ipairs(names) do
        if _G[n] then return _G[n], n end
    end
end

-- The named frame under the mouse (GetMouseFoci on new clients, GetMouseFocus on old).
-- Returns the frame and its name, or nil when nothing named is there.
function UI.PickHovered(ignore)
    local f
    if GetMouseFoci then
        local foci = GetMouseFoci()
        f = foci and foci[1]
    elseif GetMouseFocus then
        f = GetMouseFocus()
    end
    if not f or f == WorldFrame or f == ignore or not f.GetName then return nil end
    local name = f:GetName()
    if not name or name == "" then return nil end
    return f, name
end

-- Run fn now, or once combat ends if we're in it. Re-parenting, anchoring or hiding a
-- frame that is (or is attached to) a protected one is blocked in combat.
-- `key` dedupes: queuing the same key twice runs once, the latest fn wins.
local queue, order, watcher = {}, {}, nil
function UI.OutOfCombat(key, fn)
    if not (InCombatLockdown and InCombatLockdown()) then
        fn()
        return true
    end
    if not queue[key] then order[#order + 1] = key end
    queue[key] = fn
    if not watcher then
        watcher = CreateFrame("Frame")
        watcher:RegisterEvent("PLAYER_REGEN_ENABLED")
        watcher:SetScript("OnEvent", function()
            local q, o = queue, order
            queue, order = {}, {}
            for _, k in ipairs(o) do
                local ok, err = pcall(q[k])  -- one broken job mustn't drop the rest
                if not ok and geterrorhandler then geterrorhandler()(err) end
            end
        end)
    end
    return false
end

-- Run fn on a Blizzard frame now, unless the frame is protected and we're in combat
-- (then after combat). Unprotected frames (the classic minimap) answer straight away.
function UI.ForFrame(frame, fn)
    if frame.IsProtected and frame:IsProtected() then return UI.OutOfCombat(frame, fn) end
    fn()
    return true
end

-- Become part of a Blizzard frame: a child of it (so its alpha, scale and visibility
-- carry through, which is what fader addons and Edit Mode act on), drawn above it,
-- centred on it. Anchoring alone is NOT enough: faders never reach a mere neighbour.
function UI.RideOn(frame, host, point, x, y)
    frame:SetParent(host or UIParent)
    frame:ClearAllPoints()
    if host then
        frame:SetFrameLevel((host:GetFrameLevel() or 0) + 10)
        frame:SetPoint(point or "CENTER", host, point or "CENTER", x or 0, y or 0)
    end
end

-- Show/hide a Blizzard frame's look while the frame itself stays real (movable, hoverable,
-- fadeable). Zeroes its textures, status-bar texture and child frames, never the frame's
-- own alpha: that belongs to the client and fader addons. `keep` (a frame) is spared, and
-- so is an Edit Mode `Selection` highlight.
function UI.SetArtVisible(host, on, keep)
    local a = on and 1 or 0
    local selection = rawget(host, "Selection")
    for _, child in ipairs({ host:GetChildren() }) do
        if child ~= keep and child ~= selection then child:SetAlpha(a) end
    end
    for _, region in ipairs({ host:GetRegions() }) do region:SetAlpha(a) end
    if host.GetStatusBarTexture then
        local tex = host:GetStatusBarTexture()
        if tex then tex:SetAlpha(a) end
    end
end

-- Keep a Blizzard frame hidden while shouldHide() says so, whoever shows it: zoning,
-- cinematics, NPC windows, fader addons. Catches Show() (OnShow), being re-parented
-- out from under a hidden parent (SetParent), and anything else when the addon calls
-- UI.EnforceHidden() (do that on events where things pop back, e.g. NPC interaction).
-- Hide the inner frame too, not just its container: a child that gets re-parented or
-- shown on its own never fires the container's OnShow (#25).
local keepRules, debugOn = {}, false

-- /<cmd> debug: report who shows a kept-hidden frame (a short call stack), so a
-- "it still pops up" needs one try in game, not three.
function UI.SetDebug(on) debugOn = on and true or false end
function UI.IsDebug() return debugOn end

local function enforce(frame, why)
    local rule = keepRules[frame]
    if not (rule and rule() and frame:IsShown()) then return end
    if debugOn then
        local stack = debugstack and debugstack(3, 3, 0) or "(no stack)"
        print("|cff3fa0ffForgeUI|r " .. (frame:GetName() or "?") .. " " .. why .. ", hiding it. Caller:\n" .. stack)
    end
    UI.ForFrame(frame, function() if keepRules[frame]() then frame:Hide() end end)
end

function UI.KeepHidden(frame, shouldHide)
    local first = keepRules[frame] == nil
    keepRules[frame] = shouldHide
    if not first then return end
    frame:HookScript("OnShow", function(self) enforce(self, "was shown") end)
    if hooksecurefunc then
        hooksecurefunc(frame, "SetParent", function(self) enforce(self, "was re-parented") end)
    end
end

function UI.EnforceHidden(why)
    for frame in pairs(keepRules) do enforce(frame, why or "found showing") end
end

-- Follow one of Blizzard's own commands (e.g. "ToggleMinimap", which its keybind calls):
-- fn runs after it. Use it instead of inventing a new key for something Blizzard already
-- has (#25). Returns false if this client has no such function.
function UI.AfterBlizzard(fnName, fn)
    if not (hooksecurefunc and type(_G[fnName]) == "function") then return false end
    hooksecurefunc(fnName, fn)
    return true
end

-- Events where Blizzard or other addons tend to bring frames back. Unknown ones are
-- skipped (RegisterEvent errors on events a client doesn't have).
UI.INTERACTION_EVENTS = {
    "GOSSIP_SHOW", "GOSSIP_CLOSED", "QUEST_GREETING", "QUEST_DETAIL", "QUEST_PROGRESS",
    "QUEST_COMPLETE", "QUEST_FINISHED", "MERCHANT_SHOW", "MERCHANT_CLOSED", "TRAINER_SHOW",
    "TRAINER_CLOSED", "TAXIMAP_OPENED", "TAXIMAP_CLOSED", "BANKFRAME_OPENED", "BANKFRAME_CLOSED",
    "MAIL_SHOW", "MAIL_CLOSED", "AUCTION_HOUSE_SHOW", "AUCTION_HOUSE_CLOSED", "LOOT_CLOSED",
    "CINEMATIC_STOP", "PLAY_MOVIE", "STOP_MOVIE", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW",
    "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", "UI_SCALE_CHANGED", "DISPLAY_SIZE_CHANGED",
}
function UI.RegisterEvents(frame, list)
    for _, e in ipairs(list) do pcall(frame.RegisterEvent, frame, e) end
end

-- Run fn now and again a moment later (fader addons often act a beat after the event).
function UI.NowAndSoon(fn, delay)
    fn()
    if C_Timer and C_Timer.After then C_Timer.After(delay or 0.5, fn) end
end

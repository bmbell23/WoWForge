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

-- Keep a Blizzard frame hidden while shouldHide() says so, whoever calls Show() on it
-- (zoning, cinematics, quest windows, other addons). Hooks each frame once.
local keepRules = {}
function UI.KeepHidden(frame, shouldHide)
    local first = keepRules[frame] == nil
    keepRules[frame] = shouldHide
    if not first then return end
    frame:HookScript("OnShow", function(self)
        if keepRules[self]() then
            UI.ForFrame(self, function() if keepRules[self]() then self:Hide() end end)
        end
    end)
end

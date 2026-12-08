-- ForgeMinimap: the minimap stays hidden until you ask for it.
-- Hidden at the start of every session (login, /reload) by default, and kept hidden
-- whatever calls Show() on it: zoning, cinematics, quest windows, other addons.
-- Only Blizzard's own "Toggle Minimap" key (we follow ToggleMinimap), our keybind
-- (Key Bindings > AddOns) or /fmm brings it back.
-- Settings are account-wide unless this character opts in with /fmm char.
local ADDON, ns = ...
local UI = ns.ForgeUI

-- The whole minimap block (map, zone text, clock, mail, tracking) AND the map itself:
-- both are kept hidden, since either can be shown on its own (#25).
local HOSTS = { "MinimapCluster", "Minimap" }

local DEFAULTS = {
    startHidden = true,  -- how each session begins; the toggle itself isn't saved
    anchor = nil,        -- frame picked with /fmm frame; nil = first of HOSTS
}

BINDING_NAME_FORGEMINIMAP_TOGGLE = "ForgeMinimap: show / hide the minimap"

local db
local shown = false  -- this session's choice
local events = CreateFrame("Frame")
ns.events = events

function ns.Host()
    return UI.Find(HOSTS, db and db.profile.anchor)
end

-- Every frame we keep hidden: the /fmm frame pick alone, else all HOSTS that exist.
function ns.Hosts()
    local list = {}
    local pick = db and db.profile.anchor
    if pick and _G[pick] then
        list[1] = _G[pick]
    else
        for _, n in ipairs(HOSTS) do
            if _G[n] then list[#list + 1] = _G[n] end
        end
    end
    return list
end

function ns.IsShown() return shown end

local function wantHidden() return not shown end

-- Hand a frame back to Blizzard when we move to another one (/fmm frame, reset, char...).
local function release(host)
    UI.KeepHidden(host, function() return false end)
    UI.ForFrame(host, function() host:Show() end)
end

local current = {}
function ns.Apply()
    if not db then return end
    local now = {}
    for _, host in ipairs(ns.Hosts()) do now[host] = true end
    for host in pairs(current) do
        if not now[host] then release(host) end
    end
    current = now
    for host in pairs(now) do
        UI.KeepHidden(host, wantHidden)
        UI.ForFrame(host, function()
            if shown then host:Show() else host:Hide() end
        end)
    end
end

function ns.Toggle(on)
    if on == nil then on = not shown end
    shown = on and true or false
    ns.Apply()
end

local function say(msg) print("|cff3fa0ffForgeMinimap|r " .. msg) end

SLASH_FORGEMINIMAP1 = "/fmm"
SlashCmdList.FORGEMINIMAP = function(input)
    if not db then return end
    local cmd, arg = string.match(input or "", "^%s*(%S*)%s*(.-)%s*$")
    cmd, arg = string.lower(cmd or ""), string.lower(arg or "")
    local p = db.profile
    if cmd == "" or cmd == "toggle" then
        ns.Toggle()
        return
    elseif cmd == "show" then
        ns.Toggle(true)
        return
    elseif cmd == "hide" then
        ns.Toggle(false)
        return
    elseif cmd == "start" and (arg == "shown" or arg == "hidden") then
        p.startHidden = arg == "hidden"
        say("each session now starts with the minimap " .. arg)
    elseif cmd == "frame" then
        if arg == "auto" then
            p.anchor = nil
        else
            local f, name = UI.PickHovered()
            if not f then
                say("show the minimap, hover it (a named frame) and type /fmm frame again")
                return
            end
            p.anchor = name
        end
        local _, name = ns.Host()
        say("hiding " .. (name or "nothing (no minimap found)"))
    elseif cmd == "debug" then
        UI.SetDebug(not UI.IsDebug())
        say(UI.IsDebug() and "debug on: I'll name whoever shows the minimap (paste it to Wren)"
            or "debug off")
        return
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset")
    else
        local _, name = ns.Host()
        say("/fmm toggles the minimap (so does Blizzard's Toggle Minimap key). "
            .. "Also: show, hide, start shown|hidden, frame (while hovering the minimap), frame auto, "
            .. "char, account, reset, debug")
        say(string.format("now: %s, sessions start %s, %s settings, frame %s",
            shown and "shown" or "hidden", p.startHidden and "hidden" or "shown",
            db:IsCharacter() and "character" or "account", name or "none found"))
        return
    end
    ns.Apply()
end

events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
UI.RegisterEvents(events, UI.INTERACTION_EVENTS)  -- NPCs, cinematics...: things pop back
events:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeMinimapDB", "ForgeMinimapCharDB", DEFAULTS)
            ns.db = db
            shown = not db.profile.startHidden
            -- Blizzard's own minimap key/command now drives our state: whatever it did,
            -- the result is our toggle (it may Show a frame we then re-hide; we decide).
            ns.followsBlizzard = UI.AfterBlizzard("ToggleMinimap", function() ns.Toggle() end)
            ns.Apply()
        end
    elseif event == "PLAYER_ENTERING_WORLD" then
        ns.Apply()  -- zoning and loading screens: re-assert the current choice
    elseif db then
        UI.NowAndSoon(function() UI.EnforceHidden("was showing after " .. event) end)
    end
end)

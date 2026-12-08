-- ForgeMinimap: the minimap stays hidden until you ask for it.
-- Hidden at the start of every session (login, /reload) by default, and kept hidden
-- whatever calls Show() on it: zoning, cinematics, quest windows, other addons.
-- Only the keybind (Key Bindings > ForgeMinimap) or /fmm brings it back.
-- Settings are account-wide unless this character opts in with /fmm char.
local ADDON, ns = ...
local UI = ns.ForgeUI

-- The whole minimap block (map, zone text, clock, mail, tracking), then the bare map.
local HOSTS = { "MinimapCluster", "Minimap" }

local DEFAULTS = {
    startHidden = true,  -- how each session begins; the toggle itself isn't saved
    anchor = nil,        -- frame picked with /fmm frame; nil = first of HOSTS
}

BINDING_HEADER_FORGEMINIMAP = "ForgeMinimap"
BINDING_NAME_FORGEMINIMAP_TOGGLE = "Show / hide the minimap"

local db
local shown = false  -- this session's choice
local events = CreateFrame("Frame")
ns.events = events

function ns.Host()
    return UI.Find(HOSTS, db and db.profile.anchor)
end

function ns.IsShown() return shown end

local function wantHidden() return not shown end

-- Hand a frame back to Blizzard when we move to another one (/fmm frame, reset, char...).
local function release(host)
    UI.KeepHidden(host, function() return false end)
    UI.ForFrame(host, function() host:Show() end)
end

local current
function ns.Apply()
    if not db then return end
    local host = ns.Host()
    if current and current ~= host then release(current) end
    current = host
    if not host then return end
    UI.KeepHidden(host, wantHidden)
    UI.ForFrame(host, function()
        if shown then host:Show() else host:Hide() end
    end)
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
    elseif cmd == "char" then
        db:UseCharacter(true); say("this character now has its own settings")
    elseif cmd == "account" then
        db:UseCharacter(false); say("this character uses the account-wide settings")
    elseif cmd == "reset" then
        db:Reset(); say("settings reset")
    else
        local _, name = ns.Host()
        say("/fmm toggles the minimap (or bind a key: Key Bindings > ForgeMinimap). "
            .. "Also: show, hide, start shown|hidden, frame (while hovering the minimap), frame auto, "
            .. "char, account, reset")
        say(string.format("now: %s, sessions start %s, %s settings, frame %s",
            shown and "shown" or "hidden", p.startHidden and "hidden" or "shown",
            db:IsCharacter() and "character" or "account", name or "none found"))
        return
    end
    ns.Apply()
end

events:RegisterEvent("ADDON_LOADED")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
events:SetScript("OnEvent", function(_, event, arg1)
    if event == "ADDON_LOADED" then
        if arg1 == ADDON then
            db = ns.ForgeDB("ForgeMinimapDB", "ForgeMinimapCharDB", DEFAULTS)
            ns.db = db
            shown = not db.profile.startHidden
            ns.Apply()
        end
    else
        ns.Apply()  -- zoning and loading screens: re-assert the current choice
    end
end)

-- ForgeDB: the settings pattern every WoWForge addon shares.
-- Copied into each addon as Libs\ForgeDB.lua by scripts/build_addons.py (one source, no globals).
--
-- Account-wide by default: settings live in the addon's SavedVariables table.
-- Per-character opt-in: `/<cmd> char` copies the account settings into the
-- SavedVariablesPerCharacter table and this character uses those from then on.
--
--   local db = ns.ForgeDB("ForgeXPDB", "ForgeXPCharDB", defaults)   -- call on ADDON_LOADED
--   db.profile.scale      -- the active settings (account or character)
--   db:UseCharacter(true) -- switch this character to its own copy
local _, ns = ...

local function fill(dst, src)
    for k, v in pairs(src) do
        if type(v) == "table" then
            if type(dst[k]) ~= "table" then dst[k] = {} end
            fill(dst[k], v)
        elseif dst[k] == nil then
            dst[k] = v
        end
    end
    return dst
end

local function copy(src)
    local out = {}
    for k, v in pairs(src) do out[k] = type(v) == "table" and copy(v) or v end
    return out
end

local DB = {}
DB.__index = DB

function DB:UseCharacter(on)
    if on and not self.char.profile then self.char.profile = copy(self.account.profile) end
    self.char.useCharacter = on and true or false
    self.profile = on and fill(self.char.profile, self.defaults) or self.account.profile
    return self.profile
end

function DB:IsCharacter()
    return self.char.useCharacter == true
end

function DB:Reset()
    local fresh = copy(self.defaults)
    if self:IsCharacter() then self.char.profile = fresh else self.account.profile = fresh end
    self.profile = fresh
    return fresh
end

function ns.ForgeDB(accountVar, charVar, defaults)
    local account = _G[accountVar] or {}
    local char = _G[charVar] or {}
    _G[accountVar], _G[charVar] = account, char
    account.profile = fill(account.profile or {}, defaults)
    local db = setmetatable({ account = account, char = char, defaults = defaults }, DB)
    db:UseCharacter(char.useCharacter)
    return db
end

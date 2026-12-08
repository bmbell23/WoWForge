"""A small fake WoW API for running addon Lua offline (Lua 5.1 via lupa).

Shared by every addon's tests, so each new addon starts from what earlier ones taught us:

    lua, g, ns = load_addon("ForgeXP", extra=XP_API, saved={"ForgeXPDB": "{ ... }"})
    g.fire("PLAYER_XP_UPDATE", "player")   # to every frame that registered the event
    g.incombat = True                      # InCombatLockdown()
    g.runtimers()                          # fire queued C_Timer.After callbacks
    lua.execute('mouseover = SomeFrame')   # GetMouseFocus()
    frame.parent / .point / .alpha / .shown are plain fields you can assert on.

Show()/Hide() run OnShow/OnHide scripts and every HookScript hook, as in game.
Loads the files the addon's .toc lists, in order, so the test sees what WoW sees.
"""
from pathlib import Path

from wowforge.services import addons

ROOT = Path(__file__).resolve().parents[1] / "addons"

STUB = r"""
printed = {}
function print(s) printed[#printed + 1] = s end
allframes = {}
local Frame = {}
Frame.__index = function(t, k)
  if Frame[k] then return Frame[k] end
  return function(self, ...) return nil end      -- every other widget method is a no-op
end
local function run(self, name)
  if self.scripts[name] then self.scripts[name](self) end
  for _, fn in ipairs(self.hooks[name] or {}) do fn(self) end
end
function Frame:Show() if not self.shown then self.shown = true; run(self, "OnShow") end end
function Frame:Hide() if self.shown then self.shown = false; run(self, "OnHide") end end
function Frame:SetShown(on) if on then self:Show() else self:Hide() end end
function Frame:IsShown() return self.shown end
function Frame:IsVisible() return self.shown and (not rawget(self, "parent") or self.parent:IsVisible()) end
function Frame:SetScript(name, fn) self.scripts[name] = fn end
function Frame:HookScript(name, fn) self.hooks[name] = self.hooks[name] or {}; table.insert(self.hooks[name], fn) end
function Frame:RegisterEvent(e) self.events[e] = true end
function Frame:SetText(s) self.text = s end
function Frame:GetText() return rawget(self, "text") or "" end   -- EditBox / FontString
function Frame:SetTextColor(r, g, b) self.color = { r, g, b } end
function Frame:CreateFontString() return newframe() end
function Frame:CreateTexture() return newframe() end
function Frame:SetColorTexture(r, g, b, a) self.color = { r, g, b, a } end
function Frame:SetScale(s) self.scale = s end
-- Sizes and text metrics. Text is "monospaced": every character is half the font size wide and a
-- line is 1.2 x the size tall, wrapped greedily at the word on SetWidth (no width = one line).
function Frame:SetSize(w, h) self.w, self.h = w, h end
function Frame:SetWidth(w) self.w = w end
function Frame:SetHeight(h) self.h = h end
function Frame:GetWidth() return rawget(self, "w") end
function Frame:GetHeight() return rawget(self, "h") end
function Frame:SetFont(path, size, flags) self.font = { path, size, flags }; return true end
function Frame:GetFont()
  local f = rawget(self, "font") or { "Fonts\\FRIZQT__.TTF", 12, "" }
  return f[1], f[2], f[3]
end
local function fontsize(self) local f = rawget(self, "font"); return f and f[2] or 12 end
local function plain(t) return (string.gsub(string.gsub(t or "", "|c%x%x%x%x%x%x%x%x", ""), "|r", "")) end
function Frame:GetStringWidth() return string.len(plain(rawget(self, "text"))) * fontsize(self) * 0.5 end
function Frame:GetStringHeight()
  local size, w, lines, cur = fontsize(self), rawget(self, "w"), 1, 0
  if not w or w <= 0 then return size * 1.2 end
  for word in string.gmatch(plain(rawget(self, "text")), "%S+") do
    local ww = string.len(word) * size * 0.5
    if cur > 0 and cur + size * 0.5 + ww > w then lines = lines + 1; cur = ww
    else cur = cur + (cur > 0 and size * 0.5 or 0) + ww end
  end
  return lines * size * 1.2
end
function Frame:SetRotation(r) self.rotation = r end
badtextures = {}   -- paths the client "can't load": SetTexture says false, as modern clients do
function Frame:SetTexture(t) self.texture = t; if badtextures[t] then return false end end
function Frame:GetCenter() return 400, 300 end
function Frame:SetAlpha(a) self.alpha = a end
function Frame:ClearAllPoints() self.point = nil end
function Frame:SetPoint(p, rel, rp, x, y) self.point = { p, rel, rp, x, y } end
function Frame:GetName() return self.name end
function Frame:GetChildren() return unpack(rawget(self, "children") or {}) end
function Frame:GetRegions() return unpack(rawget(self, "regions") or {}) end
function Frame:SetParent(p) self.parent = p end
function Frame:GetFrameLevel() return 1 end
-- Effective alpha, the way WoW multiplies it down the parent chain.
function Frame:GetEffectiveAlpha() local p = rawget(self, "parent"); return self.alpha * (p and p:GetEffectiveAlpha() or 1) end
function newframe(name)
  local f = setmetatable({ scripts = {}, hooks = {}, events = {}, shown = true, alpha = 1, name = name }, Frame)
  allframes[#allframes + 1] = f
  return f
end
function CreateFrame(_, name) local f = newframe(name); if name then _G[name] = f end; return f end
UIParent = newframe("UIParent")
GameFontNormal = newframe("GameFontNormal")   -- the font object: GetFont() gives the client's font file
WorldFrame = newframe("WorldFrame")
SlashCmdList = {}
incombat = false
function InCombatLockdown() return incombat end
-- hooksecurefunc on a frame method: runs fn after the original, like WoW.
function hooksecurefunc(t, name, fn)
  if type(t) == "string" then t, name, fn = _G, t, name end  -- the global-function form
  local orig = t[name]
  rawset(t, name, function(...) local r = orig(...); fn(...); return r end)
end
-- C_Timer.After queues; runtimers() fires everything queued (time passes).
timers = {}
C_Timer = { After = function(_, fn) timers[#timers + 1] = fn end }
function runtimers() local q = timers; timers = {}; for _, fn in ipairs(q) do fn() end end
function debugstack() return "SomeFaderAddon\\Fader.lua:42: in function 'FadeIn'" end
function GetMouseFocus() return mouseover end
function fire(event, ...)
  for _, f in ipairs(allframes) do
    if f.events[event] and f.scripts.OnEvent then f.scripts.OnEvent(f, event, ...) end
  end
end
function globalnames() local t = {} for k in pairs(_G) do t[#t + 1] = k end return t end
"""


def runtime(extra: str = ""):
    from lupa import lua51

    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUB)
    if extra:
        lua.execute(extra)
    return lua


def source_files(name: str) -> list[Path]:
    """The addon's Lua files in .toc order (shared libs resolved from addons/lib)."""
    addon = addons.get(name, ROOT)
    return [addons._source(addon, f, ROOT) for f in addon.files if f.endswith(".lua")]


def run_files(lua, name: str):
    ns = lua.table()
    for path in source_files(name):
        lua.execute("return loadstring(...)", path.read_text(), "@" + path.name)(name, ns)
    return ns


def load_addon(name: str, extra: str = "", saved: dict[str, str] | None = None, login: bool = True):
    """Load an addon as WoW does: files in .toc order, then ADDON_LOADED (and a login)."""
    lua = runtime(extra)
    for var, value in (saved or {}).items():
        lua.execute(f"{var} = {value}")
    ns = run_files(lua, name)
    g = lua.globals()
    g.fire("ADDON_LOADED", name)
    if login:
        g.fire("PLAYER_LOGIN")
        g.fire("PLAYER_ENTERING_WORLD", True, False)
    return lua, g, ns


def new_globals(name: str, extra: str = "") -> set[str]:
    """Globals an addon adds just by loading."""
    lua = runtime(extra)
    before = set(lua.globals().globalnames().values())
    run_files(lua, name)
    return set(lua.globals().globalnames().values()) - before - {"printed", "timers"}

# WoWForge addons

Addons for **WoW Forever** (client 1.60.1, `## Interface: 16001`), built and shipped from this repo.

## Layout
```
addons/
  lib/ForgeDB.lua        shared settings pattern, copied into each addon as Libs\ForgeDB.lua
  ForgeXP/
    ForgeXP.toc          metadata + load order
    ForgeXP.lua
```
The folder name, the `.toc` name and the addon name must match, or WoW won't list it.

## A .toc in brief
```
## Interface: 16001          must match the client or it shows as "out of date"
## Title: ForgeXP
## Version: 1.0.0            bump on every change; it's in the zip name
## SavedVariables: ForgeXPDB               account-wide settings
## SavedVariablesPerCharacter: ForgeXPCharDB   per-character settings
Libs\ForgeDB.lua             files load top to bottom
ForgeXP.lua
```
Every Lua file gets `local ADDON, ns = ...`: the addon's name and a private table shared by its files.
Keep everything on `ns` or `local`; the only globals should be the named frame and `SLASH_*`.

## Settings: account-wide by default, per character on request
```lua
db = ns.ForgeDB("ForgeXPDB", "ForgeXPCharDB", DEFAULTS)  -- in ADDON_LOADED for your addon
db.profile.scale                                         -- read/write the active settings
db:UseCharacter(true)                                    -- /fxp char
db:UseCharacter(false)                                   -- /fxp account
```
SavedVariables only exist from `ADDON_LOADED` onwards, and WoW writes them on logout or `/reload`.

## Build, test, ship
- `pytest tests/test_addons.py` runs each addon under Lua 5.1 (lupa) with a stubbed WoW API, and checks
  every `.toc` (Interface number, version, listed files).
- `python scripts/build_addons.py` writes `dist/<Name>-<version>.zip` (one top-level folder per zip).
- The app serves them: `http://100.69.184.113:8019/addons` (page), `/addons/<Name>.zip`,
  `/addons/index.json`, and `/addons/install.ps1`.
- On the Ally, in PowerShell: `irm http://100.69.184.113:8019/addons/install.ps1 | iex`, then `/reload` in game.
  A merge to main redeploys the app, so the next install picks up the new version.

## Checklist for a new addon
1. `addons/<Name>/<Name>.toc` with `## Interface: 16001`, `## Version`, SavedVariables pair.
2. `local ADDON, ns = ...`, settings through `ns.ForgeDB`, a `/slash` with `char` / `account` / `reset`.
3. Tests in `tests/test_addons.py` (extend the stub with the API you call).
4. Bump `## Version`, PR, merge, run the installer on the Ally.

## Handy in game
- `/dump select(4, GetBuildInfo())` shows the Interface number.
- `/console scriptErrors 1` shows Lua errors.
- `/fstack` names the frame under the mouse.

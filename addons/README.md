# WoWForge addons

Addons for **WoW Forever** (client 1.60.1, `## Interface: 16001`), built and shipped from this repo.

## Layout
```
addons/
  lib/ForgeDB.lua        shared settings pattern, copied into each addon as Libs\ForgeDB.lua
  lib/ForgeUI.lua        how we touch Blizzard frames (see "Rules from the field")
  ForgeXP/
    ForgeXP.toc          metadata + load order
    ForgeXP.lua
  ForgeMinimap/
    ForgeMinimap.toc
    ForgeMinimap.lua
    Bindings.xml         keybinds; WoW loads it by name, so it's NOT listed in the .toc
  ForgeChatWheel/
    ForgeChatWheel.toc
    Lines.lua            the built-in lines (data in git); in-game edits are a saved copy
    ForgeChatWheel.lua
    Bindings.xml
  ForgeBags/             bags in one window, one row per bag; works in combat (#31)
    ForgeBags.toc
    ForgeBags.lua
    Bindings.xml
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

## Rules from the field
Each of these cost a round trip with Brandon in game. `lib/ForgeUI.lua` does them for you, and
`test_rules_from_the_field` checks the ones a test can see.

1. **Become part of Blizzard's frame, don't sit beside it.** If an addon replaces or decorates a
   Blizzard element (XP bar, minimap...), it `SetParent`s onto that frame (`UI.RideOn`). Anchoring
   alone looked fine until a fader addon faded the bar and not us (#22). As a child we inherit its
   alpha, scale, show/hide and position, so Edit Mode, movers and faders just work.
2. **Nothing of our own that Blizzard already has**: no movers (#20), no extra keys. Moving the
   Blizzard element moves ours, and Blizzard's own key/command drives ours
   (`UI.AfterBlizzard("ToggleMinimap", ...)`, #25). Keybinds go in `category="ADDONS"`
   with a self-explanatory `BINDING_NAME_` and no `header` (WoW Forever showed the header raw).
   On WoW Forever 1.60.1, `Minimap` sits directly on `UIParent`, not inside `MinimapCluster`.
3. **Hide the look, not the frame**: `UI.SetArtVisible(host, false, ours)` zeroes the textures and
   children and never the frame's own alpha, which belongs to the client and the faders (#22).
   Use a real `Hide()` only when hiding is the feature, and then `UI.KeepHidden` so zoning,
   cinematics and other addons can't bring it back.
4. **Frame names differ between clients**: always a list (`UI.Find({"New", "Old"})`), plus a
   `/<cmd> frame` command that picks the hovered frame (`UI.PickHovered`) and `frame auto`, and the
   status line says which frame it's on. WoW Forever 1.60.1 can't be inspected offline.
5. **Combat**: re-parenting, anchoring and hiding protected frames are blocked in combat.
   `UI.OutOfCombat(key, fn)` queues until `PLAYER_REGEN_ENABLED`; `UI.ForFrame(f, fn)` waits only
   if `f` is protected (the classic minimap isn't, so its toggle is instant).
6. **Match the client's look**: colours come from Blizzard's own (`0.00, 0.39, 0.88` XP blue,
   `0.58, 0.00, 0.55` XP purple), and they're **constants, not settings**. ForgeDB saves defaults
   into SavedVariables, so a colour in `DEFAULTS` gets stuck at its first value forever (#22).
7. **Hiding means hiding every layer, and re-checking**: hide the container *and* the frame
   inside it (either can be shown or re-parented on its own), and call `UI.EnforceHidden()` on
   `UI.INTERACTION_EVENTS` with `UI.NowAndSoon` (faders act a beat after the event). The minimap
   popped back after NPC talk until we did (#25).
8. **Ship a `/<cmd> debug`** for anything that fights other addons: `UI.SetDebug` prints who
   showed a kept-hidden frame (`debugstack`), so "it still happens" is fixed in one round trip.
9. **Never write fields onto Blizzard frames** (taint). Keep our state in local tables.
10. **User-editable lists never go in `DEFAULTS`.** ForgeDB fills defaults into saved tables
   recursively, so a line deleted in game comes back at the next login. Ship the list as data
   (`Lines.lua`), keep `false` in `DEFAULTS`, and copy it into the profile on the first edit (#17).
11. **Chat and keys**: `/s` and `/y` outdoors need a hardware event, so send from a click or a
   click binding (`SetOverrideBindingClick` on a named hidden button, the action as the "mouse
   button"), never from a timer. Override bindings can't change in combat: drop them on
   `PLAYER_REGEN_DISABLED`, put them back on `PLAYER_REGEN_ENABLED`, keep the frame clickable (#17).
12. **Ship check**: after a merge, the deploy takes a minute or two. The installer prints
   `old -> new` per addon. `unchanged` right after a merge means the deploy hasn't finished yet:
   check `/addons`, then run it again.
13. **WoW Forever runs Blizzard's Mainline (retail) UI code** under `## Interface: 16001`
   (`Blizzard_UIPanels_Game/Mainline/ContainerFrame.lua` in a ForgeBags error, #31). Use retail
   templates the retail way: item buttons are `CreateFrame("ItemButton", ...)`, not `"Button"`
   (the template then fails on a missing `NormalTexture`). Keep a fallback for older types.

## Build, test, ship
- `pytest` runs each addon under Lua 5.1 (lupa) against the shared fake WoW API in
  `tests/wowstub.py` (it loads the files the `.toc` lists, in order), and checks every `.toc`
  (Interface number, version, listed files) and the rules above.
- `python scripts/build_addons.py` writes `dist/<Name>-<version>.zip` (one top-level folder per zip).
- The app serves them: `http://100.69.184.113:8019/addons` (page), `/addons/<Name>.zip`,
  `/addons/index.json`, and `/addons/install.ps1`.
- On the Ally, in PowerShell: `irm http://100.69.184.113:8019/addons/install.ps1 | iex`, then `/reload` in game
  (a brand-new addon, or a new `Bindings.xml`, needs a WoW restart instead).
  A merge to main redeploys the app, so the next install picks up the new version.

## Checklist for a new addon
1. `addons/<Name>/<Name>.toc` with `## Interface: 16001`, `## Version`, SavedVariables pair, and
   `Libs\ForgeDB.lua` then `Libs\ForgeUI.lua` first.
2. `local ADDON, ns = ...`, settings through `ns.ForgeDB`, Blizzard frames through `ns.ForgeUI`,
   a `/slash` with `char` / `account` / `reset`, and `frame` / `frame auto` if it touches a Blizzard frame.
3. Read "Rules from the field" again. Every one of them.
4. `tests/test_<name>.py` using `wowstub.load_addon` (add only the API your addon calls), plus a
   `new_globals` test.
5. Bump `## Version`, PR with a preview, Brandon tries it from `:18019`, merge, wait for `/addons` to
   show the new version, run the installer.

## Handy in game
- `/dump select(4, GetBuildInfo())` shows the Interface number.
- `/console scriptErrors 1` shows Lua errors.
- `/fstack` names the frame under the mouse.

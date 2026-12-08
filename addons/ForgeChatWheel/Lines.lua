-- ForgeChatWheel's built-in lines. Edit them here (in git) or in game with /fcw edit.
-- In-game edits are saved per account (or per character with /fcw char) and win over this
-- file; /fcw defaults goes back to it.
--
-- A ring is { name = "...", icon = "Interface\\Icons\\...", lines = { ... } }. The wheel shows
-- up to 8 lines of a ring (ns.MAX), the editor holds up to 14 (ns.MAX_LINES). A line is:
--   text  = what you say; %t is your target's name ("friend" with no target)
--   emote = an /emote token done with it ("WAVE", "BOW", "CHEER"...), optional
--   chan  = "YELL", "SAY" or "EMOTE" to override the automatic channel, optional
--   race  = { "Dwarf", "DarkIronDwarf" }  only for these races, optional
--   class = { "PALADIN" }                 only for these classes, optional
-- race and class are the file tokens (2nd result of UnitRace / UnitClass: Human, NightElf,
-- Gnome, DarkIronDwarf... WARRIOR, DEATHKNIGHT...). Lines with neither are for everyone. The
-- wheel shows the lines that fit this character: race/class lines first, then the rest.
-- Every ring keeps exactly 8 lines for everyone, plus a few personal ones.
-- A ring with talk = true isn't a ring: it opens the chat box on the right channel.
local _, ns = ...

local ICON = "Interface\\Icons\\"  -- classic-era icons, present in every client since vanilla

ns.LINES = {
    { name = "Greetings", icon = ICON .. "INV_Letter_15", lines = {
        { text = "Well met, %t!", emote = "WAVE" },
        { text = "Light be with you, %t.", emote = "BOW" },
        { text = "Hail and well met, %t!", emote = "SALUTE" },
        { text = "Good to see a friendly face out here." },
        { text = "Greetings, traveller. Mind the roads." },
        { text = "Ah, %t! Just the hero I was hoping to find." },
        { text = "Stay a while, friend. The fire's warm.", emote = "WAVE" },
        { text = "Fair weather and fair company, %t!" },
        { text = "Well met, %t! Bless me beard, good to see ye.", emote = "WAVE", race = { "Dwarf", "DarkIronDwarf" } },
        { text = "Ishnu-alah, %t. Elune watch over you.", emote = "BOW", race = { "NightElf" } },
        { text = "Greetings, %t! Please don't touch the gadgets.", emote = "WAVE", race = { "Gnome", "Mechagnome" } },
        { text = "May the Light shine upon our meeting, %t.", emote = "BOW", class = { "PALADIN" } },
    } },
    { name = "Farewells", icon = ICON .. "INV_Misc_Bag_10", lines = {
        { text = "Safe travels, %t.", emote = "BYE" },
        { text = "May the Light guide your path.", emote = "BOW" },
        { text = "Until next time, friend." },
        { text = "Off to find trouble. Wish me luck!", emote = "WAVE" },
        { text = "Time I was on the road. Farewell!" },
        { text = "Fair winds, %t. Until we meet again." },
        { text = "Don't let the night catch you out there." },
        { text = "Take care, %t. Mind the murlocs!", emote = "WAVE" },
        { text = "Ande'thoras-ethil, %t. Walk softly.", emote = "BOW", race = { "NightElf" } },
        { text = "My companion's getting restless. Farewell!", emote = "WAVE", class = { "HUNTER" } },
        { text = "Off in a flash of arcane light. Farewell!", emote = "WAVE", class = { "MAGE" } },
        { text = "Steel and shield go with you, %t.", emote = "SALUTE", class = { "WARRIOR" } },
    } },
    { name = "Thanks", icon = ICON .. "Spell_Holy_PrayerOfHealing", lines = {
        { text = "Thank you, %t!", emote = "THANK" },
        { text = "Much obliged, friend." },
        { text = "I owe you one.", emote = "BOW" },
        { text = "Couldn't have done it without you!", emote = "CHEER" },
        { text = "Good group. Thanks all!" },
        { text = "You have my gratitude, %t." },
        { text = "Well fought, everyone!", emote = "CHEER" },
        { text = "That was a great help. Thank you!" },
        { text = "Thank ye kindly, %t! First round's on me.", emote = "THANK", race = { "Dwarf", "DarkIronDwarf" } },
        { text = "Brilliant, %t! I'll build you something nice.", emote = "THANK", race = { "Gnome", "Mechagnome" } },
        { text = "The Light thanks you, %t, and so do I.", emote = "BOW", class = { "PALADIN" } },
        { text = "A debt repaid, %t. Even the Void keeps its accounts.", class = { "WARLOCK" } },
    } },
    { name = "Rallies", icon = ICON .. "Ability_Warrior_BattleShout", lines = {
        { text = "For the Alliance!", chan = "YELL", emote = "CHARGE" },
        { text = "Hold the line!", chan = "YELL" },
        { text = "Stay together, we've got this!" },
        { text = "Victory or death!", chan = "YELL", emote = "ROAR" },
        { text = "Steady... steady... now!" },
        { text = "Into the fray!", chan = "YELL", emote = "CHARGE" },
        { text = "Focus fire, everyone!" },
        { text = "One more push!", chan = "YELL" },
        { text = "Ironforge stands!", chan = "YELL", race = { "Dwarf", "DarkIronDwarf" } },
        { text = "For Stormwind and the King!", chan = "YELL", race = { "Human" } },
        { text = "Shields up! Stand behind me!", chan = "YELL", class = { "WARRIOR" } },
        { text = "The Light will not fail us!", chan = "YELL", class = { "PALADIN" } },
    } },
    { name = "Taunts", icon = ICON .. "INV_Sword_04", lines = {
        { text = "Is that the best you've got?", emote = "TAUNT" },
        { text = "You'll make a fine trophy." },
        { text = "Come on then!", chan = "YELL" },
        { text = "I've seen murlocs hit harder.", emote = "LAUGH" },
        { text = "Bring your friends. You'll need them." },
        { text = "You call that a battle cry?", emote = "CHICKEN" },
        { text = "Fight me, if you dare!", chan = "YELL" },
        { text = "Is that all? I've had worse from a wolf pup." },
        { text = "Your soul will make fine fuel.", class = { "WARLOCK" } },
        { text = "Care for a little frost, friend?", emote = "TAUNT", class = { "MAGE" } },
        { text = "My companion's hungry, you know.", class = { "HUNTER" } },
        { text = "Come closer. I'm not done hitting things.", emote = "TAUNT", class = { "WARRIOR" } },
    } },
    { name = "Group", icon = ICON .. "INV_Misc_GroupNeedMore", lines = {
        { text = "Ready!" },
        { text = "Pulling!" },
        { text = "Need a moment to drink." },
        { text = "Back in a minute." },
        { text = "Back!" },
        { text = "Sorry, my fault!", emote = "SORRY" },
        { text = "Wait for me!" },
        { text = "Go ahead, I'll catch up." },
        { text = "Fresh water and bread, help yourselves!", class = { "MAGE" } },
        { text = "Healthstones going out, grab one.", class = { "WARLOCK" } },
        { text = "Blessings are up. Stay close.", class = { "PALADIN" } },
        { text = "Pet's on passive. Mind the tail.", class = { "HUNTER" } },
    } },
    { name = "Banter", icon = ICON .. "Spell_Holy_HolyBolt", lines = {
        { text = "Lovely day for adventuring." },
        { text = "Did you hear that? ...Probably nothing." },
        { text = "Anyone else hungry?" },
        { text = "I swear that chest was here a minute ago.", emote = "SHRUG" },
        { text = "Remind me never to trust a goblin's arithmetic.", emote = "LAUGH" },
        { text = "Lovely day. Shame about the bandits." },
        { text = "Is it just me, or did that boar wink at me?", emote = "LAUGH" },
        { text = "Fishing, anyone? No? Fair enough." },
        { text = "Nothin' beats a good ale after a long road.", emote = "CHEER", race = { "Dwarf", "DarkIronDwarf" } },
        { text = "I've a gadget for that. Probably.", emote = "SHRUG", race = { "Gnome", "Mechagnome" } },
        { text = "The moon's lovely tonight, isn't she?", race = { "NightElf" } },
        { text = "I only set that on fire a little.", emote = "SHRUG", class = { "MAGE" } },
    } },
    { name = "Talk...", icon = ICON .. "INV_Misc_Note_01", talk = true },
}

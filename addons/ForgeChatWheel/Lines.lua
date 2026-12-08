-- ForgeChatWheel's built-in lines. Edit them here (in git) or in game with /fcw add|del|name.
-- In-game edits are saved per account (or per character with /fcw char) and win over this
-- file; /fcw defaults goes back to it.
--
-- A ring is { name = "...", lines = { ... } }, up to 8 lines. A line is:
--   text  = what you say; %t is your target's name ("friend" with no target)
--   emote = an /emote token done with it ("WAVE", "BOW", "CHEER"...), optional
--   chan  = "YELL", "SAY" or "EMOTE" to override the automatic channel, optional
-- A ring with talk = true isn't a ring: it opens the chat box on the right channel.
local _, ns = ...

ns.LINES = {
    { name = "Greetings", lines = {
        { text = "Well met, %t!", emote = "WAVE" },
        { text = "Light be with you, %t.", emote = "BOW" },
        { text = "Hail, friend of the Alliance!", emote = "SALUTE" },
        { text = "Good to see a friendly face out here." },
        { text = "Greetings, traveller. Mind the roads." },
        { text = "Ah, %t! Just the hero I was hoping to find." },
    } },
    { name = "Farewells", lines = {
        { text = "Safe travels, %t.", emote = "BYE" },
        { text = "May the Light guide your path.", emote = "BOW" },
        { text = "Until next time, friend." },
        { text = "Off to find trouble. Wish me luck!", emote = "WAVE" },
        { text = "Time I was on the road. Farewell!" },
    } },
    { name = "Thanks", lines = {
        { text = "Thank you, %t!", emote = "THANK" },
        { text = "Much obliged, friend." },
        { text = "I owe you one.", emote = "BOW" },
        { text = "Couldn't have done it without you!", emote = "CHEER" },
        { text = "Good group. Thanks all!" },
    } },
    { name = "Rallies", lines = {
        { text = "For the Alliance!", chan = "YELL", emote = "CHARGE" },
        { text = "For Stormwind and the King!", chan = "YELL" },
        { text = "Ironforge stands!", chan = "YELL" },
        { text = "Hold the line!", chan = "YELL" },
        { text = "Stay together, we've got this!" },
        { text = "Victory or death!", chan = "YELL", emote = "ROAR" },
    } },
    { name = "Taunts", lines = {
        { text = "Is that the best you've got?", emote = "TAUNT" },
        { text = "You'll make a fine trophy." },
        { text = "Come on then!", chan = "YELL" },
        { text = "I've seen murlocs hit harder.", emote = "LAUGH" },
    } },
    { name = "Group", lines = {
        { text = "Ready!" },
        { text = "Pulling!" },
        { text = "Need a moment to drink." },
        { text = "Back in a minute." },
        { text = "Back!" },
        { text = "Sorry, my fault!", emote = "SORRY" },
    } },
    { name = "Talk...", talk = true },
}

"""The three talent trees per class (WoW Forever = original 1-60 trees), with icons.

The armory's `specs` list only includes trees with points spent, so the full set
comes from here and the points are merged in by name.
"""
import json

ICON = "https://wow.zamimg.com/images/wow/icons/medium/{}.jpg"

TREES: dict[str, list[tuple[str, str]]] = {
    "Warrior": [("Arms", "ability_warrior_savageblow"), ("Fury", "ability_warrior_innerrage"),
                ("Protection", "ability_warrior_defensivestance")],
    "Paladin": [("Holy", "spell_holy_holybolt"), ("Protection", "spell_holy_devotionaura"),
                ("Retribution", "spell_holy_auraoflight")],
    "Hunter": [("Beast Mastery", "ability_hunter_beasttaming"), ("Marksmanship", "ability_marksmanship"),
               ("Survival", "ability_hunter_swiftstrike")],
    "Rogue": [("Assassination", "ability_rogue_eviscerate"), ("Combat", "ability_backstab"),
              ("Subtlety", "ability_stealth")],
    "Priest": [("Discipline", "spell_holy_wordfortitude"), ("Holy", "spell_holy_guardianspirit"),
               ("Shadow", "spell_shadow_shadowwordpain")],
    "Shaman": [("Elemental", "spell_nature_lightning"), ("Enhancement", "spell_nature_lightningshield"),
               ("Restoration", "spell_nature_magicimmunity")],
    "Mage": [("Arcane", "spell_holy_magicalsentry"), ("Fire", "spell_fire_firebolt02"),
             ("Frost", "spell_frost_frostbolt02")],
    "Warlock": [("Affliction", "spell_shadow_deathcoil"), ("Demonology", "spell_shadow_metamorphosis"),
                ("Destruction", "spell_shadow_rainoffire")],
    "Druid": [("Balance", "spell_nature_starfall"), ("Feral Combat", "ability_racial_bearform"),
              ("Restoration", "spell_nature_healingtouch")],
}


def _norm(name: str) -> str:
    return name.lower().replace(" combat", "").strip()


def trees(character_class: str | None, armory_json: str | None) -> list[dict]:
    """[{name, icon, points, top}] for the class's three trees; top = the most-pointed (if any points)."""
    spent: dict[str, int] = {}
    if armory_json:
        for s in json.loads(armory_json).get("specs") or []:
            if s.get("name"):
                spent[_norm(s["name"])] = s.get("spentPoints") or 0
    out = [{"name": n, "icon": ICON.format(i), "points": spent.get(_norm(n), 0), "top": False}
           for n, i in TREES.get(character_class or "", [])]
    best = max((t["points"] for t in out), default=0)
    if best:
        next(t for t in out if t["points"] == best)["top"] = True
    return out

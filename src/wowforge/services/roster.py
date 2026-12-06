"""Account-wide roster: one planned character per class, with level and profession coverage.

`summary()` is pure: it reads an already-loaded Roster (slots + linked characters) and returns
plain dicts, so the API and the page share one computation.
"""
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from wowforge.models import Character, Roster, RosterSlot
from wowforge.services import armory, talents

MAX_LEVEL = 60
SECONDARIES = ("Cooking", "Fishing", "First Aid")

# class, race, prof 1, prof 2, why. A copy of this lives in alembic/versions/0005_rosters.py,
# which must not import app code; tests build the roster from here (they skip migrations).
SEED = [
    ("Warrior", "Human", "Blacksmithing", "Engineering",
     "Engineering has always been huge for warriors (sappers, grenades, nets). Forever also adds new "
     "tanking swords and maces, thrown weapons, and armor sets to Blacksmithing. The two miners supply the ore."),
    ("Paladin", "Dwarf", "Mining", "Blacksmithing", "Main ore supplier."),
    ("Druid", "Night Elf", "Herbalism", "Alchemy",
     "Travel form makes the druid the fastest herb farmer. Second alchemist."),
    ("Shaman", "Dwarf", "Skinning", "Leatherworking",
     "Makes its own mail. Forever's new LW patterns for Dragonscale and Elemental suit a shaman."),
    ("Priest", "Human", "Herbalism", "Alchemy", "Self-supplied potions and flasks."),
    ("Hunter", "Night Elf", "Skinning", "Leatherworking",
     "Skinning comes naturally while levelling a hunter. Forever adds a custom saddle "
     "(up to 5% mounted speed at max level) and new bags."),
    ("Rogue", "Gnome", "Engineering", "Mining",
     "Best fit in the group: in Forever the gnome racial means devices fail 20% less often. "
     "Mining keeps the rogue self-sufficient and adds a second miner."),
    ("Mage", "Gnome", "Tailoring", "Enchanting", "The classic caster pair; neither needs a gatherer."),
    ("Warlock", "Human", "Tailoring", "Enchanting",
     "Second tailor and second enchanter, doubling up the cooldowns."),
]


def slug(text: str | None) -> str:
    return (text or "").lower().replace(" ", "-")


def seed_roster(db: Session, name="Alliance", faction="Alliance", region="us",
                ruleset: str | None = "Roleplay PvP") -> Roster:
    """Create a roster with the nine planned slots (what migration 0005 does for a real database)."""
    r = Roster(name=name, faction=faction, region=region, ruleset=ruleset)
    for i, (cls, race, p1, p2, why) in enumerate(SEED, start=1):
        r.slots.append(RosterSlot(character_class=cls, planned_race=race, planned_prof_1=p1,
                                  planned_prof_2=p2, why=why, sort_order=i))
    db.add(r)
    db.commit()
    return r


def load(db: Session, roster_id: int | None = None) -> Roster | None:
    """A roster with slots and characters loaded; the first roster when no id is given."""
    q = select(Roster).options(selectinload(Roster.slots).selectinload(RosterSlot.character))
    q = q.where(Roster.id == roster_id) if roster_id is not None else q.order_by(Roster.id).limit(1)
    return db.scalars(q).first()


# --- linking -----------------------------------------------------------------

def link_character(db: Session, c: Character) -> RosterSlot | None:
    """Put an unlinked character into the empty slot of its class. Never overwrites a slot.

    The roster is the one whose faction matches the character's; with no faction known, the only roster.
    Does not commit.
    """
    if not c.character_class:
        return None
    if c.id is None:
        db.flush()
    if db.scalars(select(RosterSlot.id).where(RosterSlot.character_id == c.id)).first() is not None:
        return None
    rosters = db.scalars(select(Roster).order_by(Roster.id)).all()
    if c.faction:
        rosters = [r for r in rosters if r.faction.lower() == c.faction.lower()]
    elif len(rosters) != 1:
        rosters = []
    for r in rosters:
        slot = db.scalars(select(RosterSlot).where(
            RosterSlot.roster_id == r.id,
            func.lower(RosterSlot.character_class) == c.character_class.lower(),
            RosterSlot.character_id.is_(None))).first()
        if slot:
            slot.character_id = c.id
            return slot
    return None


def unlink_character(db: Session, character_id: int) -> None:
    """SQLite doesn't enforce ON DELETE SET NULL by default, so do it by hand. Does not commit."""
    for slot in db.scalars(select(RosterSlot).where(RosterSlot.character_id == character_id)):
        slot.character_id = None


# --- summary -----------------------------------------------------------------

def _learned(c: Character | None) -> list[dict]:
    if c is None or not c.armory_json:
        return []
    try:
        return armory.professions(json.loads(c.armory_json))
    except ValueError:
        return []


def summary(roster: Roster) -> dict:
    slots, plans, learned_by = [], {}, {}
    total = linked = at_max = 0
    for s in sorted(roster.slots, key=lambda s: (s.sort_order, s.id)):
        c = s.character
        level = min((c.level if c is not None else None) or s.manual_level or 0, MAX_LEVEL)
        total += level
        linked += c is not None
        at_max += level >= MAX_LEVEL
        planned = [p for p in (s.planned_prof_1, s.planned_prof_2) if p]
        profs = _learned(c)
        primaries = [p for p in profs if p["primary"]]
        ref = {"slot_id": s.id, "character_class": s.character_class, "why": s.why}
        for p in planned:
            plans.setdefault(p, []).append(dict(ref))
        for p in primaries:
            learned_by.setdefault(p["name"], []).append(
                {**ref, "skill": p["skill"], "max": p["max"]})
        sec = {p["name"]: p for p in profs if not p["primary"]}
        slots.append({
            "id": s.id, "character_class": s.character_class, "class_slug": slug(s.character_class),
            "planned_race": s.planned_race, "planned_profs": planned, "why": s.why,
            "sort_order": s.sort_order, "manual_level": s.manual_level, "level": level,
            "character": None if c is None else {
                "id": c.id, "name": c.name, "surname": c.surname, "race": c.race, "level": c.level,
                "character_class": c.character_class, "thumbnail_url": c.thumbnail_url},
            "trees": talents.trees(s.character_class, c.armory_json if c is not None else None),
            "learned": primaries,
            "unplanned": [p for p in primaries if p["name"] not in planned],
            "secondaries": {n: {"skill": sec[n]["skill"], "max": sec[n]["max"]}
                            for n in SECONDARIES if n in sec},
        })
    coverage = []
    for name in sorted(set(plans) | set(learned_by)):
        planned_by, learned = plans.get(name, []), learned_by.get(name, [])
        have = {x["slot_id"] for x in learned}
        wanted = {x["slot_id"] for x in planned_by}
        coverage.append({
            "name": name,
            "planned_by": planned_by,
            "learned_by": learned,
            "gaps": [x for x in planned_by if x["slot_id"] not in have],
            "unplanned": [x for x in learned if x["slot_id"] not in wanted],
        })
    maximum = MAX_LEVEL * len(slots)
    return {
        "id": roster.id, "name": roster.name, "faction": roster.faction, "region": roster.region,
        "ruleset": roster.ruleset,
        "total_level": total, "max_level": maximum,
        "percent": round(100 * total / maximum, 1) if maximum else 0.0,
        "slot_count": len(slots), "linked": linked, "at_max": at_max,
        "slots": slots, "coverage": coverage, "secondary_names": list(SECONDARIES),
    }

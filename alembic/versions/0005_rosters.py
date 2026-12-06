"""Rosters: one planned character per class, with the Alliance roster seeded

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# class, race, prof 1, prof 2, why  (a copy lives in wowforge.services.roster.SEED)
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


def upgrade() -> None:
    rosters = op.create_table(
        "rosters",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("faction", sa.String(16), nullable=False),
        sa.Column("region", sa.String(4), nullable=False, server_default="us"),
        sa.Column("ruleset", sa.String(32)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
    )
    slots = op.create_table(
        "roster_slots",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("roster_id", sa.Integer, sa.ForeignKey("rosters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("character_class", sa.String(32), nullable=False),
        sa.Column("planned_race", sa.String(32)),
        sa.Column("planned_prof_1", sa.String(32)),
        sa.Column("planned_prof_2", sa.String(32)),
        sa.Column("why", sa.Text),
        sa.Column("character_id", sa.Integer, sa.ForeignKey("characters.id", ondelete="SET NULL")),
        sa.Column("manual_level", sa.Integer),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
        sa.UniqueConstraint("roster_id", "character_class", name="uq_roster_class"),
    )

    conn = op.get_bind()
    op.bulk_insert(rosters, [{"id": 1, "name": "Alliance", "faction": "Alliance", "region": "us",
                              "ruleset": "Roleplay PvP"}])
    op.bulk_insert(slots, [
        {"roster_id": 1, "character_class": cls, "planned_race": race, "planned_prof_1": p1,
         "planned_prof_2": p2, "why": why, "sort_order": i}
        for i, (cls, race, p1, p2, why) in enumerate(SEED, start=1)])

    # Link existing characters: same class, faction matches (or unknown), first match wins.
    chars = sa.table("characters", sa.column("id"), sa.column("character_class"), sa.column("faction"))
    taken: set[int] = set()
    for row in conn.execute(sa.select(chars.c.id, chars.c.character_class, chars.c.faction)
                            .where(chars.c.character_class.is_not(None)).order_by(chars.c.id)):
        if row.faction not in (None, "Alliance"):
            continue
        slot = conn.execute(
            sa.select(slots.c.id).where(slots.c.roster_id == 1, slots.c.character_class == row.character_class,
                                        slots.c.character_id.is_(None))).first()
        if slot and row.id not in taken:
            conn.execute(slots.update().where(slots.c.id == slot.id).values(character_id=row.id))
            taken.add(row.id)


def downgrade() -> None:
    op.drop_table("roster_slots")
    op.drop_table("rosters")

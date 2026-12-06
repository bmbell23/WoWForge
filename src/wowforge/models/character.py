from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from wowforge.database import Base


class Character(Base):
    """One of Brandon's WoW Forever heroes. Realmless: name + surname is unique per region.

    Armory fields are overwritten by every armory lookup.
    """

    __tablename__ = "characters"
    __table_args__ = (UniqueConstraint("region", "name", "surname", name="uq_character"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32))
    surname: Mapped[str] = mapped_column(String(32))
    region: Mapped[str] = mapped_column(String(4), default="us")
    ruleset: Mapped[str | None] = mapped_column(String(32))
    ruleset_slug: Mapped[str | None] = mapped_column(String(16))
    guild: Mapped[str | None] = mapped_column(String(64))
    faction: Mapped[str | None] = mapped_column(String(16))
    character_class: Mapped[str | None] = mapped_column(String(32))
    race: Mapped[str | None] = mapped_column(String(32))
    spec: Mapped[str | None] = mapped_column(String(32))
    level: Mapped[int | None] = mapped_column(Integer)
    item_level: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    thumbnail_url: Mapped[str | None] = mapped_column(String(255))
    render_url: Mapped[str | None] = mapped_column(String(255))
    armory_json: Mapped[str | None] = mapped_column(Text)  # full armory profile: gear, stats, professions, talents
    model_json: Mapped[str | None] = mapped_column(Text)  # 3D viewer payload from armorywowforever.com
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

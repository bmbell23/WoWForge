from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from wowforge.database import Base


class Roster(Base):
    """A planned set of characters, one per class, for one faction (e.g. "Alliance")."""

    __tablename__ = "rosters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    faction: Mapped[str] = mapped_column(String(16))
    region: Mapped[str] = mapped_column(String(4), default="us")
    ruleset: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    slots: Mapped[list["RosterSlot"]] = relationship(
        back_populates="roster", order_by="RosterSlot.sort_order, RosterSlot.id",
        cascade="all, delete-orphan")


class RosterSlot(Base):
    """One class slot in a roster: the plan (race, professions, why) and the linked character."""

    __tablename__ = "roster_slots"
    __table_args__ = (UniqueConstraint("roster_id", "character_class", name="uq_roster_class"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    roster_id: Mapped[int] = mapped_column(ForeignKey("rosters.id", ondelete="CASCADE"))
    character_class: Mapped[str] = mapped_column(String(32))
    planned_race: Mapped[str | None] = mapped_column(String(32))
    planned_prof_1: Mapped[str | None] = mapped_column(String(32))
    planned_prof_2: Mapped[str | None] = mapped_column(String(32))
    why: Mapped[str | None] = mapped_column(Text)
    character_id: Mapped[int | None] = mapped_column(ForeignKey("characters.id", ondelete="SET NULL"))
    manual_level: Mapped[int | None] = mapped_column(Integer)  # used until the armory knows the character
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    roster: Mapped[Roster] = relationship(back_populates="slots")
    character = relationship("Character")

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from wowforge.database import get_db
from wowforge.models import Character, Roster, RosterSlot
from wowforge.services import roster as svc

router = APIRouter(tags=["rosters"])


class SlotPatch(BaseModel):
    """Only the fields sent are changed. manual_level and character_id accept null to clear."""
    planned_race: str | None = Field(default=None, max_length=32)
    planned_prof_1: str | None = Field(default=None, max_length=32)
    planned_prof_2: str | None = Field(default=None, max_length=32)
    why: str | None = Field(default=None, max_length=2000)
    manual_level: int | None = Field(default=None, ge=1, le=svc.MAX_LEVEL)
    character_id: int | None = None

    @field_validator("planned_race", "planned_prof_1", "planned_prof_2", "why")
    @classmethod
    def _blank_is_none(cls, v):
        return v.strip() or None if isinstance(v, str) else v


@router.get("/rosters")
def list_rosters(db: Session = Depends(get_db)):
    out = []
    for r in db.scalars(select(Roster).order_by(Roster.id)):
        r = svc.load(db, r.id)
        s = svc.summary(r)
        out.append({k: s[k] for k in ("id", "name", "faction", "region", "ruleset", "total_level",
                                      "max_level", "percent", "slot_count", "linked", "at_max")})
    return out


@router.get("/rosters/{roster_id}")
def get_roster(roster_id: int, db: Session = Depends(get_db)):
    r = svc.load(db, roster_id)
    if r is None:
        raise HTTPException(404, "roster not found")
    return svc.summary(r)


@router.patch("/rosters/{roster_id}/slots/{slot_id}")
def patch_slot(roster_id: int, slot_id: int, body: SlotPatch, db: Session = Depends(get_db)):
    slot = db.get(RosterSlot, slot_id)
    if slot is None or slot.roster_id != roster_id:
        raise HTTPException(404, "slot not found")
    data = body.model_dump(exclude_unset=True)
    if data.get("character_id") is not None:
        c = db.get(Character, data["character_id"])
        if c is None:
            raise HTTPException(422, "character not found")
        if c.character_class and c.character_class.lower() != slot.character_class.lower():
            raise HTTPException(422, f"{c.name} {c.surname} is a {c.character_class}, "
                                     f"this slot is for a {slot.character_class}")
        other = db.scalars(select(RosterSlot).where(RosterSlot.character_id == c.id,
                                                    RosterSlot.id != slot.id)).first()
        if other:
            raise HTTPException(409, f"{c.name} {c.surname} already fills the {other.character_class} slot")
    for k, v in data.items():
        setattr(slot, k, v)
    db.commit()
    return svc.summary(svc.load(db, roster_id))

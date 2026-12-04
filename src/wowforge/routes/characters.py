from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from wowforge.database import get_db
from wowforge.models import Character

router = APIRouter(prefix="/characters", tags=["characters"])


class CharacterIn(BaseModel):
    name: str = Field(min_length=2, max_length=32)
    realm: str = Field(min_length=1, max_length=64)
    region: str = Field(default="us", pattern="^(us|eu|kr|tw)$")
    character_class: str | None = None
    race: str | None = None
    spec: str | None = None
    level: int | None = Field(default=None, ge=1, le=100)
    item_level: int | None = Field(default=None, ge=0)
    notes: str | None = None


class CharacterPatch(BaseModel):
    character_class: str | None = None
    race: str | None = None
    spec: str | None = None
    level: int | None = Field(default=None, ge=1, le=100)
    item_level: int | None = Field(default=None, ge=0)
    notes: str | None = None


class CharacterOut(CharacterIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    last_synced_at: datetime | None = None


def _get(db: Session, character_id: int) -> Character:
    c = db.get(Character, character_id)
    if c is None:
        raise HTTPException(404, "character not found")
    return c


@router.get("", response_model=list[CharacterOut])
def list_characters(db: Session = Depends(get_db)):
    return db.scalars(select(Character).order_by(Character.name)).all()


@router.post("", response_model=CharacterOut, status_code=201)
def create_character(body: CharacterIn, db: Session = Depends(get_db)):
    c = Character(**body.model_dump())
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"{body.name}-{body.realm} ({body.region}) is already on the roster")
    return c


@router.patch("/{character_id}", response_model=CharacterOut)
def update_character(character_id: int, body: CharacterPatch, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return c


@router.delete("/{character_id}", status_code=204)
def delete_character(character_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, character_id))
    db.commit()

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from wowforge.database import get_db
from wowforge.models import Character
from wowforge.services import armory, modelview
from wowforge.services import roster as roster_svc

router = APIRouter(tags=["characters"])

# Forever names are two parts (name + surname), each one word of letters (accents allowed).
NAME = r"^[^\W\d_]{2,12}$"


class CharacterIn(BaseModel):
    name: str = Field(pattern=NAME)
    surname: str = Field(pattern=NAME)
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


class CharacterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    surname: str
    region: str
    ruleset: str | None = None
    ruleset_slug: str | None = None
    guild: str | None = None
    render_url: str | None = None
    faction: str | None = None
    character_class: str | None = None
    race: str | None = None
    spec: str | None = None
    level: int | None = None
    item_level: int | None = None
    notes: str | None = None
    thumbnail_url: str | None = None
    last_synced_at: datetime | None = None


class LookupIn(BaseModel):
    """Either an armory link (Blizzard's or armorywowforever.com), or name + surname + region."""
    url: str | None = None
    name: str | None = Field(default=None, pattern=NAME)
    surname: str | None = Field(default=None, pattern=NAME)
    region: str = Field(default="us", pattern="^(us|eu)$")


def _get(db: Session, character_id: int) -> Character:
    c = db.get(Character, character_id)
    if c is None:
        raise HTTPException(404, "character not found")
    return c


def _lookup(region: str, name: str, surname: str) -> dict:
    try:
        return armory.character(region, name, surname)
    except armory.LookupFailed as e:
        raise HTTPException(e.status, str(e))


def _apply(c: Character, data: dict) -> None:
    for k, v in data.items():
        setattr(c, k, v)
    c.last_synced_at = datetime.now()


def _add_model(data: dict) -> None:
    """Best effort: a failed model fetch keeps whatever model the sheet already had."""
    model = modelview.fetch_model(data["region"], data["name"], data["surname"])
    if model:
        data["model_json"] = json.dumps(model)


@router.get("/characters", response_model=list[CharacterOut])
def list_characters(db: Session = Depends(get_db)):
    return db.scalars(select(Character).order_by(Character.level.desc().nulls_last(), Character.name)).all()


@router.post("/characters", response_model=CharacterOut, status_code=201)
def create_character(body: CharacterIn, db: Session = Depends(get_db)):
    c = Character(**body.model_dump())
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"{body.name} {body.surname} ({body.region.upper()}) is already on the roster")
    roster_svc.link_character(db, c)
    db.commit()
    return c


@router.post("/characters/lookup", response_model=CharacterOut, status_code=201)
def lookup_character(body: LookupIn, db: Session = Depends(get_db)):
    """Find a Forever character on the armory and add it (or refresh it if already there)."""
    if body.url:
        parsed = armory.parse_link(body.url)
        if not parsed:
            raise HTTPException(422, "That isn't a WoW Forever armory character link")
        region, name, surname = parsed
    elif body.name and body.surname:
        region, name, surname = body.region, body.name, body.surname
    else:
        raise HTTPException(422, "Give a first name and surname, or paste an armory link")
    data = _lookup(region, name, surname)
    _add_model(data)
    c = db.scalars(select(Character).where(
        Character.region == data["region"],
        func.lower(Character.name) == data["name"].lower(),
        func.lower(Character.surname) == data["surname"].lower())).first()
    if c is None:
        c = Character(name=data["name"], surname=data["surname"], region=data["region"])
        db.add(c)
    _apply(c, data)
    roster_svc.link_character(db, c)
    db.commit()
    return c


@router.post("/characters/{character_id}/refresh", response_model=CharacterOut)
def refresh_character(character_id: int, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    data = _lookup(c.region, c.name, c.surname)
    _add_model(data)
    _apply(c, data)
    roster_svc.link_character(db, c)
    db.commit()
    return c


@router.patch("/characters/{character_id}", response_model=CharacterOut)
def update_character(character_id: int, body: CharacterPatch, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    roster_svc.link_character(db, c)
    db.commit()
    return c


@router.delete("/characters/{character_id}", status_code=204)
def delete_character(character_id: int, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    roster_svc.unlink_character(db, c.id)
    db.delete(c)
    db.commit()

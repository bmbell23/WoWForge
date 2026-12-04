from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from wowforge.database import get_db
from wowforge.models import Character
from wowforge.services import raiderio

router = APIRouter(tags=["characters"])

# WoW names are one word: letters only (accents allowed), 2-12 characters.
NAME = r"^[^\W\d_]{2,12}$"


class CharacterIn(BaseModel):
    name: str = Field(pattern=NAME)
    realm: str = Field(min_length=2, max_length=64)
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
    realm: str
    region: str
    realm_slug: str | None = None
    faction: str | None = None
    character_class: str | None = None
    race: str | None = None
    spec: str | None = None
    level: int | None = None
    item_level: int | None = None
    notes: str | None = None
    thumbnail_url: str | None = None
    profile_url: str | None = None
    last_synced_at: datetime | None = None


class ImportIn(BaseModel):
    name: str = Field(pattern=NAME)
    realm: str = Field(min_length=2, max_length=64)  # name or slug, Raider.IO takes either
    region: str = Field(default="us", pattern="^(us|eu|kr|tw)$")


def _get(db: Session, character_id: int) -> Character:
    c = db.get(Character, character_id)
    if c is None:
        raise HTTPException(404, "character not found")
    return c


def _lookup(region: str, realm: str, name: str) -> dict:
    try:
        return raiderio.profile(region, realm, name)
    except raiderio.LookupFailed as e:
        raise HTTPException(502, str(e))


def _apply(c: Character, data: dict) -> None:
    for k, v in data.items():
        setattr(c, k, v)
    c.last_synced_at = datetime.now()


@router.get("/lookup/search")
def search(q: str = Query(min_length=2, max_length=12)):
    """Alliance characters named like `q`, from Raider.IO."""
    try:
        return raiderio.search(q.strip())
    except raiderio.LookupFailed as e:
        raise HTTPException(502, str(e))


@router.get("/characters", response_model=list[CharacterOut])
def list_characters(db: Session = Depends(get_db)):
    return db.scalars(select(Character).order_by(Character.item_level.desc().nulls_last(), Character.name)).all()


@router.post("/characters", response_model=CharacterOut, status_code=201)
def create_character(body: CharacterIn, db: Session = Depends(get_db)):
    c = Character(**body.model_dump())
    db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"{body.name}-{body.realm} ({body.region.upper()}) is already on the roster")
    return c


@router.post("/characters/import", response_model=CharacterOut, status_code=201)
def import_character(body: ImportIn, db: Session = Depends(get_db)):
    """Look a character up on Raider.IO and add it (or refresh it if already there)."""
    data = _lookup(body.region, body.realm, body.name)
    c = db.scalars(select(Character).where(
        Character.region == data["region"], Character.realm == data["realm"],
        Character.name == data["name"])).first()
    if c is None:
        c = Character(name=data["name"], realm=data["realm"], region=data["region"])
        db.add(c)
    _apply(c, data)
    db.commit()
    return c


@router.post("/characters/{character_id}/refresh", response_model=CharacterOut)
def refresh_character(character_id: int, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    _apply(c, _lookup(c.region, c.realm_slug or c.realm, c.name))
    db.commit()
    return c


@router.patch("/characters/{character_id}", response_model=CharacterOut)
def update_character(character_id: int, body: CharacterPatch, db: Session = Depends(get_db)):
    c = _get(db, character_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return c


@router.delete("/characters/{character_id}", status_code=204)
def delete_character(character_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, character_id))
    db.commit()

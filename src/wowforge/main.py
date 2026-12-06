from contextlib import asynccontextmanager
from pathlib import Path

import json

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from wowforge.config import get_settings
from wowforge.database import get_db
from wowforge.models import Character
from wowforge.routes import characters
from wowforge.services import armory

PKG = Path(__file__).parent
VERSION_FILE = PKG.parents[1] / "version.txt"


def app_version() -> str:
    try:
        return VERSION_FILE.read_text().strip()
    except OSError:
        return "dev"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Scheduled armory sync arrives with #2, gated by ENABLE_SCHEDULERS.
    _ = get_settings().enable_schedulers
    yield


app = FastAPI(title="WoWForge", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=PKG / "static"), name="static")
templates = Jinja2Templates(directory=PKG / "templates")
app.include_router(characters.router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok", "version": app_version()}


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    roster = characters.list_characters(db)
    return templates.TemplateResponse(
        request, "dashboard.html", {"characters": roster, "version": app_version()}
    )


SLOT_ORDER = ["HEAD", "NECK", "SHOULDER", "BACK", "CHEST", "SHIRT", "TABARD", "WRIST",
              "HANDS", "WAIST", "LEGS", "FEET", "FINGER_1", "FINGER_2", "TRINKET_1",
              "TRINKET_2", "MAIN_HAND", "OFF_HAND", "RANGED"]


@app.get("/c/{character_id}", response_class=HTMLResponse)
def character_page(character_id: int, request: Request, db: Session = Depends(get_db)):
    c = db.get(Character, character_id)
    if c is None:
        raise HTTPException(404, "character not found")
    rec = json.loads(c.armory_json) if c.armory_json else {}
    items = sorted(rec.get("items", []),
                   key=lambda i: SLOT_ORDER.index(i["slot"]) if i.get("slot") in SLOT_ORDER else 99)
    trees = next((t["trees"] for t in rec.get("talents", []) if t.get("active")), [])
    return templates.TemplateResponse(request, "character.html", {
        "c": c, "items": items, "stats": rec.get("stats") or {}, "trees": trees,
        "armory_url": armory.armory_url(c.region, c.ruleset_slug, c.name, c.surname),
        "version": app_version(),
    })

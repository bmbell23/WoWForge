from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from wowforge.config import get_settings
from wowforge.database import get_db
from wowforge.models import Character
from wowforge.routes import characters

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
    roster = db.scalars(select(Character).order_by(Character.name)).all()
    return templates.TemplateResponse(
        request, "dashboard.html", {"characters": roster, "version": app_version()}
    )

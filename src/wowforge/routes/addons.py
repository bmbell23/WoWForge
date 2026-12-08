"""Addon downloads: a page, a JSON index, the zips and the Windows installer script."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from wowforge.services import addons

router = APIRouter()
INSTALLER = Path(__file__).resolve().parents[1] / "static" / "addons" / "install.ps1"


@router.get("/addons/index.json")
def index():
    return [{"name": a.name, "title": a.title, "version": a.version, "notes": a.notes,
             "zip": f"/addons/{a.name}.zip"} for a in addons.discover()]


@router.get("/addons/install.ps1", response_class=PlainTextResponse)
def installer(request: Request):
    base = str(request.base_url).rstrip("/")
    return PlainTextResponse(INSTALLER.read_text().replace("__WOWFORGE__", base),
                             media_type="text/plain; charset=utf-8")


@router.get("/addons/{name}.zip")
def download(name: str):
    a = addons.get(name)
    if a is None:
        raise HTTPException(404, "no such addon")
    try:
        data = addons.build_zip(a)
    except ValueError as e:
        raise HTTPException(500, str(e))
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{a.zip_name}"'})


def page(request: Request, templates, version: str) -> HTMLResponse:
    return templates.TemplateResponse(request, "addons.html", {
        "addons": addons.discover(), "nav": "addons", "version": version,
        "base": str(request.base_url).rstrip("/"),
    })

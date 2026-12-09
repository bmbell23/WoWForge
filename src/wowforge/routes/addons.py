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


# A double-click installer for the WoW PC: runs install.ps1 from the server it came from.
BATCH = (
    "@echo off\r\n"
    "title WoWForge addons\r\n"
    "echo Updating WoWForge addons from __WOWFORGE__ ...\r\n"
    "echo.\r\n"
    'powershell -NoProfile -ExecutionPolicy Bypass -Command "irm __WOWFORGE__/addons/install.ps1 | iex"\r\n'
    "echo.\r\n"
    "pause\r\n"
)


@router.get("/addons/install.bat")
def installer_bat(request: Request):
    base = str(request.base_url).rstrip("/")
    port = request.url.port
    name = "WoWForge-addons.bat" if port in (None, 8019) else f"WoWForge-addons-{port}.bat"
    return Response(BATCH.replace("__WOWFORGE__", base), media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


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

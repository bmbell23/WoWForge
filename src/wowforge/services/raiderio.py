"""Raider.IO public API: keyless character search and profile lookup.

Only finds characters Raider.IO has crawled. Battle.net (#2) replaces this as the
source of truth once Brandon's API client exists.
"""
import re

import httpx

BASE = "https://raider.io"
HEADERS = {"User-Agent": "WoWForge/0.1 (self-hosted character dashboard)"}
TIMEOUT = 10.0


class LookupFailed(Exception):
    pass


def _abs(url: str | None) -> str | None:
    if url and url.startswith("//"):
        return "https:" + url
    return url


def _get(path: str, params: dict) -> dict:
    try:
        r = httpx.get(BASE + path, params=params, headers=HEADERS, timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise LookupFailed(f"Raider.IO didn't answer ({e.__class__.__name__})") from e
    if r.status_code == 400:
        raise LookupFailed("Raider.IO doesn't know that character")
    if r.status_code != 200:
        raise LookupFailed(f"Raider.IO returned {r.status_code}")
    return r.json()


def search(term: str, faction: str | None = "alliance") -> list[dict]:
    """Characters whose name matches `term`, across every realm Raider.IO knows."""
    data = _get("/api/search", {"term": term})
    out = []
    for m in data.get("matches", []):
        if m.get("type") != "character":
            continue
        d = m["data"]
        if faction and d.get("faction") != faction:
            continue
        out.append({
            "name": d["name"],
            "region": d["region"]["slug"],
            "realm": d["realm"]["name"],
            "realm_slug": d["realm"]["slug"],
            "faction": d.get("faction"),
            "character_class": (d.get("class") or {}).get("name"),
            "thumbnail_url": _abs(d.get("thumbnail_url")),
        })
    # exact name matches first, then US before other regions
    t = term.lower()
    out.sort(key=lambda c: (c["name"].lower() != t, c["region"] != "us", c["realm"]))
    return out


def realm_slug(realm: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", realm.lower().replace("'", "")).strip("-")


def profile(region: str, realm: str, name: str) -> dict:
    """Profile summary + equipped item level, mapped onto Character fields."""
    d = _get("/api/v1/characters/profile",
             {"region": region, "realm": realm, "name": name, "fields": "gear"})
    return {
        "name": d["name"],
        "region": d.get("region", region),
        "realm": d["realm"],
        "realm_slug": realm_slug(d["realm"]),
        "faction": d.get("faction"),
        "race": d.get("race"),
        "character_class": d.get("class"),
        "spec": d.get("active_spec_name"),
        "item_level": (d.get("gear") or {}).get("item_level_equipped") or None,
        "thumbnail_url": _abs(d.get("thumbnail_url")),
        "profile_url": d.get("profile_url"),
    }

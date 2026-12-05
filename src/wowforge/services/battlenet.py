"""Battle.net Profile API for WoW Forever.

Forever is realmless: a character is `{name}-{surname}` (lowercase) under the
`profile-forever-{region}` namespace, found through the same /profile/wow/character
route as retail. Characters only show up from level 10, after they've logged out.
Auth is an OAuth client-credentials token from the client Brandon creates at
develop.battle.net (BNET_CLIENT_ID / BNET_CLIENT_SECRET in .env).
"""
import time
from urllib.parse import quote

import httpx

from wowforge.config import get_settings

TIMEOUT = 10.0
# /data/wow/ruleset/index (dynamic-forever-*): US/EU ids; KR/TW only have 1 and 2.
RULESETS = {1: "PvP", 2: "Normal", 3: "Roleplay", 15: "Roleplay PvP"}

_token: dict = {"value": None, "expires": 0.0}


class LookupFailed(Exception):
    def __init__(self, msg: str, status: int = 502):
        super().__init__(msg)
        self.status = status


def _token_value() -> str:
    s = get_settings()
    if not (s.bnet_client_id and s.bnet_client_secret):
        raise LookupFailed("Battle.net API keys aren't set yet (BNET_CLIENT_ID / BNET_CLIENT_SECRET in .env)", 503)
    if _token["value"] and time.time() < _token["expires"] - 60:
        return _token["value"]
    try:
        r = httpx.post("https://oauth.battle.net/token", data={"grant_type": "client_credentials"},
                       auth=(s.bnet_client_id, s.bnet_client_secret), timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise LookupFailed(f"Battle.net login didn't answer ({e.__class__.__name__})") from e
    if r.status_code != 200:
        raise LookupFailed(f"Battle.net rejected the API keys ({r.status_code})", 503)
    d = r.json()
    _token.update(value=d["access_token"], expires=time.time() + d.get("expires_in", 3600))
    return _token["value"]


def _get(region: str, path: str) -> dict | None:
    """GET a profile-forever resource; None on 404."""
    url = f"https://{region}.api.blizzard.com{path}"
    try:
        r = httpx.get(url, params={"namespace": f"profile-forever-{region}", "locale": "en_US"},
                      headers={"Authorization": f"Bearer {_token_value()}"}, timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise LookupFailed(f"Battle.net didn't answer ({e.__class__.__name__})") from e
    if r.status_code == 404:
        return None
    if r.status_code == 401:
        _token["value"] = None
    if r.status_code != 200:
        raise LookupFailed(f"Battle.net returned {r.status_code}")
    return r.json()


def slug(name: str, surname: str) -> str:
    return quote(f"{name}-{surname}".lower(), safe="-")


def _name(v) -> str | None:
    """Battle.net returns either a plain string or {"name": ...} for localised refs."""
    if isinstance(v, dict):
        return v.get("name")
    return v


def _ruleset(v) -> str | None:
    if isinstance(v, int):
        return RULESETS.get(v, str(v))
    if isinstance(v, dict):
        return v.get("name") or RULESETS.get(v.get("id"))
    return v


def _avatar(region: str, s: str) -> str | None:
    try:
        media = _get(region, f"/profile/wow/character/{s}/character-media")
    except LookupFailed:
        return None  # renders lag new characters by hours; the card copes without one
    for a in (media or {}).get("assets", []):
        if a.get("key") == "avatar":
            return a.get("value")
    return None


def character(region: str, name: str, surname: str) -> dict:
    """Profile summary for one Forever character, mapped onto Character fields."""
    s = slug(name, surname)
    d = _get(region, f"/profile/wow/character/{s}")
    if d is None:
        raise LookupFailed(
            f"Battle.net has no {name} {surname} in {region.upper()}. Forever characters show up "
            "from level 10, after logging out once.", 404)
    return {
        "name": d.get("name", name),
        "surname": d.get("surname", surname),
        "region": region,
        "ruleset": _ruleset(d.get("ruleset")),
        "faction": _name(d.get("faction")),
        "race": _name(d.get("race")),
        "character_class": _name(d.get("character_class")),
        "spec": _name(d.get("active_spec")),
        "level": d.get("level"),
        "item_level": d.get("equipped_item_level"),
        "thumbnail_url": _avatar(region, s),
    }

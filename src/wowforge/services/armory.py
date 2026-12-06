"""armorywowforever.com: keyless WoW Forever character data.

Each character page embeds its full Blizzard-sourced record as
<script type="application/json" id="char-data">. We read that (pages are open to
bots; /api/ isn't), and only fall back to the site's /api/character, which its own
page script calls, when the page has no embedded record yet. One request per
user-triggered lookup, never a crawl.
"""
import json
import re
from urllib.parse import quote

import httpx

BASE = "https://armorywowforever.com"
HEADERS = {"User-Agent": "WoWForge/0.1 (personal character dashboard, a few lookups a day)"}
TIMEOUT = 20.0
RULESETS = {"normal": "Normal", "pvp": "PvP", "rp": "Roleplay", "pvp_rp": "Roleplay PvP"}
URL_RE = re.compile(r"/c/forever/(us|eu)/(\w+)/([^/?#]+)")
DATA_RE = re.compile(r'<script type="application/json" id="char-data">(.*?)</script>', re.S)


class LookupFailed(Exception):
    def __init__(self, msg: str, status: int = 502):
        super().__init__(msg)
        self.status = status


def parse_url(url: str) -> tuple[str, str, str, str] | None:
    """armorywowforever.com/c/forever/us/pvp_rp/Flintt-Fireforge -> (us, pvp_rp, Flintt, Fireforge)"""
    m = URL_RE.search(url)
    if not m:
        return None
    parts = m.group(3).replace("%20", "-").split("-")
    if len(parts) != 2:
        return None
    return m.group(1), m.group(2), parts[0], parts[1]


def _path(region: str, ruleset: str, name: str, surname: str) -> str:
    return f"{region}/{ruleset}/{quote(name)}-{quote(surname)}"


def fetch(region: str, name: str, surname: str, ruleset: str = "normal") -> dict:
    """Raw armory record. A wrong ruleset is fine: the site redirects to the right one."""
    p = _path(region, ruleset, name, surname)
    try:
        with httpx.Client(headers=HEADERS, timeout=TIMEOUT, follow_redirects=True) as c:
            r = c.get(f"{BASE}/c/forever/{p}")
            if r.status_code == 200 and (m := DATA_RE.search(r.text)):
                return json.loads(m.group(1))
            r = c.get(f"{BASE}/api/character/forever/{p}")
    except httpx.HTTPError as e:
        raise LookupFailed(f"The Forever armory didn't answer ({e.__class__.__name__})") from e
    if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
        d = r.json()
        if d.get("name"):
            return d
    raise LookupFailed(
        f"No {name} {surname} in {region.upper()} on the Forever armory. Check the spelling; "
        "brand-new characters show up after they've logged out once.", 404)


def to_fields(d: dict) -> dict:
    """Map an armory record onto Character columns (the full record is kept too)."""
    name, _, surname = d["name"].partition(" ")
    rs = d.get("serverType") or d.get("server")
    return {
        "name": name,
        "surname": surname,
        "region": d.get("region", "us"),
        "ruleset": RULESETS.get(rs, rs),
        "ruleset_slug": rs,
        "faction": (d.get("faction") or "").title() or None,
        "race": d.get("race"),
        "character_class": d.get("className"),
        "level": d.get("level"),
        "item_level": d.get("averageIlvl"),
        "gearscore": d.get("gearscore"),
        "guild": d.get("guild"),
        "thumbnail_url": d.get("avatar"),
        "render_url": d.get("render"),
        "armory_json": json.dumps(d),
    }


def character(region: str, name: str, surname: str, ruleset: str = "normal") -> dict:
    return to_fields(fetch(region, name, surname, ruleset))


def armory_url(region: str, ruleset_slug: str | None, name: str, surname: str) -> str:
    return f"{BASE}/c/forever/{_path(region, ruleset_slug or 'normal', name, surname)}"

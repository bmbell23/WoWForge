"""Blizzard's own WoW Forever armory: keyless character data.

Each character page (worldofwarcraft.blizzard.com/en-us/forever/us/armory/character/
flintt-fireforge) embeds its full profile as `var characterProfileInitialState = {...}`:
race, class, ruleset, guild, renders, gear with icons, stats, professions, talents, pets.
robots.txt allows these pages. One request per user-triggered lookup, never a crawl.
Names are case-insensitive; unknown characters come back as a 5xx with no profile.
"""
import json
import re
from urllib.parse import quote

import httpx

BASE = "https://worldofwarcraft.blizzard.com/en-us/forever"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; WoWForge/0.1; personal character dashboard)"}
TIMEOUT = 20.0
STATE_RE = re.compile(r"var characterProfileInitialState = (\{.*?\});\s*</script>", re.S)
# Blizzard: /forever/us/armory/character/flintt-fireforge
# armorywowforever.com: /c/forever/us/pvp_rp/Flintt-Fireforge
LINK_RES = [
    re.compile(r"/forever/(us|eu)/armory/character/([^/?#]+)", re.I),
    re.compile(r"/c/forever/(us|eu)/\w+/([^/?#]+)", re.I),
]


class LookupFailed(Exception):
    def __init__(self, msg: str, status: int = 502):
        super().__init__(msg)
        self.status = status


def parse_link(url: str) -> tuple[str, str, str] | None:
    """An armory link -> (region, name, surname)."""
    for rx in LINK_RES:
        if m := rx.search(url):
            parts = m.group(2).replace("%20", "-").split("-")
            if len(parts) == 2 and all(parts):
                return m.group(1).lower(), parts[0].title(), parts[1].title()
    return None


def armory_url(region: str, name: str, surname: str) -> str:
    return f"{BASE}/{region}/armory/character/{quote(name.lower())}-{quote(surname.lower())}"


def fetch(region: str, name: str, surname: str) -> dict:
    """The `character` object from the armory page's embedded profile."""
    try:
        r = httpx.get(armory_url(region, name, surname), headers=HEADERS, timeout=TIMEOUT,
                      follow_redirects=True)
    except httpx.HTTPError as e:
        raise LookupFailed(f"Blizzard's armory didn't answer ({e.__class__.__name__})") from e
    m = STATE_RE.search(r.text) if r.status_code == 200 else None
    if not m:
        raise LookupFailed(
            f"Blizzard's armory has no {name} {surname} in {region.upper()}. Check the spelling; "
            "brand-new characters show up after they've logged out once.", 404)
    return json.loads(m.group(1))["character"]


def _n(v):
    return v.get("name") if isinstance(v, dict) else v


def to_fields(c: dict) -> dict:
    """Map the armory profile onto Character columns (the full profile is kept too)."""
    media = c.get("media") or {}
    spec = next((s for s in c.get("specs") or [] if s.get("active")), None)
    ruleset = c.get("ruleset") or {}
    return {
        "name": c["name"],
        "surname": c["surname"],
        "region": c.get("region", "us"),
        "ruleset": ruleset.get("name"),
        "ruleset_slug": ruleset.get("slug"),
        "faction": _n(c.get("faction")),
        "race": _n(c.get("race")),
        "character_class": _n(c.get("class")),
        "spec": spec.get("name") if spec else None,
        "level": c.get("level"),
        "guild": _n(c.get("guild")),
        "thumbnail_url": (media.get("avatar") or c.get("avatar") or {}).get("url"),
        "render_url": (media.get("main-raw") or {}).get("url"),
        "armory_json": json.dumps(c),
    }


def character(region: str, name: str, surname: str) -> dict:
    return to_fields(fetch(region, name, surname))


# --- character sheet helpers ------------------------------------------------

SLOT_ORDER = ["HEAD", "NECK", "SHOULDER", "BACK", "CHEST", "SHIRT", "TABARD", "WRIST",
              "HANDS", "WAIST", "LEGS", "FEET", "FINGER_1", "FINGER_2", "TRINKET_1",
              "TRINKET_2", "MAIN_HAND", "OFF_HAND", "RANGED"]


def gear(c: dict) -> list[dict]:
    out = []
    for g in (c.get("gear") or {}).values():
        slot = g.get("slot") or {}
        icon = next((a["value"] for a in ((g.get("media") or {}).get("content") or {}).get("assets", [])
                     if a.get("key") == "icon"), None)
        out.append({
            "id": g.get("id"),
            "name": g.get("name"),
            "quality": ((g.get("quality") or {}).get("type") or "COMMON").lower(),
            "icon": icon,
            "slot": slot.get("type"),
            "slot_name": slot.get("name"),
            "kind": _n(g.get("item_subclass")),
            "enchants": [e.get("display_string") for e in g.get("enchantments") or [] if e.get("display_string")],
            "stats": [s["display"]["display_string"] for s in g.get("stats") or [] if s.get("display")],
        })
    out.sort(key=lambda i: SLOT_ORDER.index(i["slot"]) if i["slot"] in SLOT_ORDER else 99)
    return out


def _fmt(v: dict) -> str | None:
    t = v.get("type")
    if t == "RANGE":
        lo, hi = (v.get("min") or {}).get("value"), (v.get("max") or {}).get("value")
        return f"{lo:.0f}–{hi:.0f}" if lo is not None and hi is not None else None
    x = v.get("value")
    if x is None:
        return None
    if t == "PERCENTAGE":
        return f"{x:.2f}%"
    if t == "DECIMAL":
        return f"{x:.1f}"
    return f"{x:,.0f}"


def stat_groups(c: dict) -> list[dict]:
    groups = []
    for g in (c.get("stats") or {}).get("groups") or []:
        rows = [(s["slug"].replace("-", " ").capitalize(), _fmt(s.get("value") or {})) for s in g.get("stats", [])]
        rows = [(k, v) for k, v in rows if v is not None]
        if rows:
            groups.append({"name": g.get("name"), "rows": rows})
    return groups


def professions(c: dict) -> list[dict]:
    out = []
    p = c.get("professions") or {}
    for kind in ("primaries", "secondaries"):
        for prof in p.get(kind) or []:
            for t in prof.get("tiers") or [{}]:
                out.append({
                    "name": t.get("name") or prof.get("name"),
                    "icon": (prof.get("icon") or {}).get("url"),
                    "skill": t.get("skillPoints") or 0,
                    "max": t.get("maxSkillPoints") or 0,
                    "primary": kind == "primaries",
                })
    return out

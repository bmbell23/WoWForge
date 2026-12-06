"""3D model payload for the character sheet, from armorywowforever.com.

The HTML page of a character embeds `<script type="application/json" id="char-data">`; its
`model` key (race, gender, modelId, customizations, items) is exactly what Wowhead's
ZamModelViewer needs. Only the HTML page is fetched (their robots.txt disallows /api/).
Best effort: any problem returns None and the sheet falls back to the flat render.
"""
import json
import logging
import re
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)

BASE = "https://armorywowforever.com/c/forever"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; WoWForge/0.1; personal character dashboard)"}
TIMEOUT = 20.0
CHAR_DATA_RE = re.compile(r'<script[^>]*id="char-data"[^>]*>(.*?)</script>', re.S)


def fetch_model(region: str, name: str, surname: str) -> dict | None:
    """The viewer payload {race, gender, modelId, customizations, items}, or None."""
    url = f"{BASE}/{region}/normal/{quote(name)}-{quote(surname)}"
    try:
        r = httpx.get(url, headers=HEADERS, timeout=TIMEOUT, follow_redirects=True)
        if r.status_code != 200:
            return None
        m = CHAR_DATA_RE.search(r.text)
        model = json.loads(m.group(1)).get("model") if m else None
        if isinstance(model, dict) and model.get("modelId") is not None:
            return model
    except Exception as e:  # best effort: never break a lookup over a 3D model
        log.warning("model fetch for %s %s failed: %s", name, surname, e.__class__.__name__)
    return None

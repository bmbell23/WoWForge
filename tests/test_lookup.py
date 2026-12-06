import json

import pytest

from wowforge.services import armory

RECORD = {
    "name": "Flintt Fireforge", "level": 17, "race": "Dwarf", "className": "Paladin",
    "faction": "ALLIANCE", "guild": "Dwarf", "region": "us", "serverType": "pvp_rp",
    "avatar": "https://render.worldofwarcraft.com/forever-us/a-avatar.jpg",
    "render": "https://render.worldofwarcraft.com/forever-us/a-main-raw.png",
    "averageIlvl": 10, "gearscore": 85,
    "items": [
        {"slot": "SHIRT", "slotName": "Shirt", "id": 6117, "name": "Squire's Shirt", "quality": "COMMON", "ilvl": 1},
        {"slot": "CHEST", "slotName": "Chest", "id": 9765, "name": "Cadet Vest of the Bear", "quality": "UNCOMMON", "ilvl": 15},
    ],
    "stats": {"health": 727, "strength": 56, "powerType": "Mana", "power": 489},
    "talents": [{"active": True, "trees": [{"name": "Holy", "points": 5}, {"name": "Protection", "points": 3}]}],
}
PAGE = f'<html><script type="application/json" id="char-data">{json.dumps(RECORD)}</script></html>'


class FakeResp:
    def __init__(self, status, text="", ctype="text/html"):
        self.status_code, self.text, self.headers = status, text, {"content-type": ctype}

    def json(self):
        return json.loads(self.text)


@pytest.fixture
def fake_site(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass

        def get(self, url):
            calls.append(url)
            # the real site is case-insensitive and redirects a wrong ruleset to the right one
            if url.lower().endswith("/flintt-fireforge") and "/c/forever/us/" in url:
                return FakeResp(200, PAGE)
            if "/c/forever/" in url:
                return FakeResp(200, "<html>no data</html>")
            return FakeResp(404, '{"error":"not found"}', "application/json")

    monkeypatch.setattr(armory.httpx, "Client", FakeClient)
    return calls


def test_lookup_by_name_fills_card_and_sheet(client, fake_site):
    r = client.post("/api/v1/characters/lookup", json={"name": "Flintt", "surname": "Fireforge"})
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["name"], c["surname"], c["race"], c["character_class"], c["level"]) == \
        ("Flintt", "Fireforge", "Dwarf", "Paladin", 17)
    assert (c["ruleset"], c["faction"], c["guild"], c["gearscore"]) == ("Roleplay PvP", "Alliance", "Dwarf", 85)

    page = client.get("/").text
    assert "Dwarf Paladin" in page and "&lt;Dwarf&gt;" in page and f'href="/c/{c["id"]}"' in page

    sheet = client.get(f"/c/{c['id']}").text
    assert "Cadet Vest of the Bear" in sheet and "q-uncommon" in sheet
    assert sheet.index("Cadet Vest") < sheet.index("Squire")  # chest before shirt
    assert "Holy" in sheet and "727" in sheet and "pvp_rp/Flintt-Fireforge" in sheet

    assert client.post(f"/api/v1/characters/{c['id']}/refresh").status_code == 200
    assert fake_site[-1].endswith("/c/forever/us/pvp_rp/Flintt-Fireforge")  # refresh uses the known ruleset


def test_lookup_by_pasted_link_is_idempotent(client, fake_site):
    url = "https://armorywowforever.com/c/forever/us/pvp_rp/Flintt-Fireforge"
    a = client.post("/api/v1/characters/lookup", json={"url": url}).json()
    b = client.post("/api/v1/characters/lookup", json={"name": "flintt", "surname": "fireforge"}).json()
    assert a["id"] == b["id"] and len(client.get("/api/v1/characters").json()) == 1


def test_unknown_character_is_404(client, fake_site):
    r = client.post("/api/v1/characters/lookup", json={"name": "Zzqx", "surname": "Qqzx"})
    assert r.status_code == 404 and "Check the spelling" in r.json()["detail"]
    assert any("/api/character/forever/us/normal/Zzqx-Qqzx" in u for u in fake_site)  # api fallback tried


def test_bad_link_and_empty_body_are_422(client):
    assert client.post("/api/v1/characters/lookup", json={"url": "https://example.com/x"}).status_code == 422
    assert client.post("/api/v1/characters/lookup", json={}).status_code == 422


def test_name_parts_are_one_word_each(client):
    for name, surname in (("Flintt Fireforge", "X"), ("Bob2", "Smith"), ("x", "Smith")):
        assert client.post("/api/v1/characters", json={"name": name, "surname": surname}).status_code == 422
    assert client.post("/api/v1/characters", json={"name": "Éowyn", "surname": "Löwe"}).status_code == 201


def test_sheet_without_armory_record(client):
    cid = client.post("/api/v1/characters", json={"name": "Borbei", "surname": "Stone"}).json()["id"]
    assert "No gear yet" in client.get(f"/c/{cid}").text
    assert client.get("/c/999").status_code == 404


def test_parse_url():
    assert armory.parse_url("https://armorywowforever.com/c/forever/us/pvp_rp/Flintt-Fireforge") == \
        ("us", "pvp_rp", "Flintt", "Fireforge")
    assert armory.parse_url("https://armorywowforever.com/c/forever/eu/normal/Solo") is None

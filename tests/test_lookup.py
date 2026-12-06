import json
from pathlib import Path

import pytest

from wowforge.services import armory

# A real profile from Blizzard's Forever armory page (Lanora Brightforest, 2026-12-06).
PROFILE = json.loads((Path(__file__).parent / "fixture_lanora.json").read_text())
PAGE = ("<html><script type=\"text/javascript\" id=\"character-profile-mount-initial-state\">"
        f" var characterProfileInitialState = {json.dumps(PROFILE)};\n</script></html>")


class FakeResp:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


@pytest.fixture
def fake_site(monkeypatch):
    calls = []

    def get(url, **kw):
        calls.append(url)
        if url.endswith("/forever/us/armory/character/lanora-brightforest"):
            return FakeResp(200, PAGE)
        return FakeResp(500, "<html>error</html>")  # what Blizzard returns for unknown names

    monkeypatch.setattr(armory.httpx, "get", get)
    return calls


def test_lookup_fills_card_and_sheet(client, fake_site):
    r = client.post("/api/v1/characters/lookup", json={"name": "LANORA", "surname": "brightforest"})
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["name"], c["surname"], c["race"], c["character_class"], c["spec"], c["level"]) == \
        ("Lanora", "Brightforest", "Night Elf", "Hunter", "Beast Mastery", 12)
    assert (c["ruleset"], c["faction"], c["guild"]) == ("Roleplay PvP", "Alliance", "The Dread Vanguard")
    assert c["render_url"].endswith("main-raw.png") and c["thumbnail_url"].endswith("avatar.jpg")

    page = client.get("/heroes").text
    assert "Night Elf Beast Mastery Hunter" in page and "&lt;The Dread Vanguard&gt;" in page

    sheet = client.get(f"/c/{c['id']}").text
    assert "Woodland Tunic" in sheet and "Enchanted: Stamina +1 and Armor +8" in sheet
    assert "Leatherworking" in sheet and "28 / 75" in sheet and "Cooking" in sheet
    assert "Spinarak" in sheet and "4.76%" in sheet
    assert "forever/us/armory/character/lanora-brightforest" in sheet

    assert client.post(f"/api/v1/characters/{c['id']}/refresh").status_code == 200


@pytest.mark.parametrize("url", [
    "https://worldofwarcraft.blizzard.com/en-us/forever/us/armory/character/lanora-brightforest",
    "https://worldofwarcraft.blizzard.com/en-us/forever/us/armory/character/lanora-brightforest/",
    "https://armorywowforever.com/c/forever/us/pvp_rp/Lanora-Brightforest",
])
def test_lookup_by_pasted_link_is_idempotent(client, fake_site, url):
    a = client.post("/api/v1/characters/lookup", json={"url": url})
    assert a.status_code == 201, a.text
    b = client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"}).json()
    assert a.json()["id"] == b["id"] and len(client.get("/api/v1/characters").json()) == 1


def test_unknown_character_is_404(client, fake_site):
    r = client.post("/api/v1/characters/lookup", json={"name": "Zzqx", "surname": "Qqzx"})
    assert r.status_code == 404 and "Check the spelling" in r.json()["detail"]


def test_bad_link_and_empty_body_are_422(client):
    assert client.post("/api/v1/characters/lookup", json={"url": "https://example.com/x"}).status_code == 422
    assert client.post("/api/v1/characters/lookup", json={}).status_code == 422


def test_name_parts_are_one_word_each(client):
    for name, surname in (("Flintt Fireforge", "X"), ("Bob2", "Smith"), ("x", "Smith")):
        assert client.post("/api/v1/characters", json={"name": name, "surname": surname}).status_code == 422
    assert client.post("/api/v1/characters", json={"name": "Éowyn", "surname": "Löwe"}).status_code == 201


def test_sheet_without_profile(client):
    cid = client.post("/api/v1/characters", json={"name": "Borbei", "surname": "Stone"}).json()["id"]
    assert "No gear yet" in client.get(f"/c/{cid}").text
    assert client.get("/c/999").status_code == 404


def test_gear_sorted_by_slot_and_stats_formatted():
    c = PROFILE["character"]
    slots = [g["slot"] for g in armory.gear(c)]
    assert slots == sorted(slots, key=armory.SLOT_ORDER.index)
    groups = {g["name"]: dict(g["rows"]) for g in armory.stat_groups(c)}
    assert groups["Attributes"]["Agility"] == "42"
    assert "Item level" not in groups["General"]  # no value on Forever
    assert groups["Attack"]["Damage"] == "14–20"

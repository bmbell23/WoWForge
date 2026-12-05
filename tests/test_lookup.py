import pytest

from wowforge.services import battlenet

PROFILE = {
    "name": "Flintt", "surname": "Fireforge", "level": 42,
    "race": {"name": "Dwarf"}, "character_class": {"name": "Paladin"},
    "faction": {"type": "ALLIANCE", "name": "Alliance"},
    "ruleset": {"id": 15}, "equipped_item_level": 38,
}
MEDIA = {"assets": [{"key": "avatar", "value": "https://render.worldofwarcraft.com/a.jpg"}]}


@pytest.fixture
def fake_bnet(monkeypatch):
    calls = []

    def _get(region, path):
        calls.append((region, path))
        if path.endswith("/character-media"):
            return MEDIA
        if path == "/profile/wow/character/flintt-fireforge":
            return PROFILE
        return None

    monkeypatch.setattr(battlenet, "_get", _get)
    return calls


def test_lookup_fills_card_and_is_idempotent(client, fake_bnet):
    body = {"name": "flintt", "surname": "FIREFORGE", "region": "us"}
    r = client.post("/api/v1/characters/lookup", json=body)
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["name"], c["surname"], c["race"], c["character_class"], c["level"]) == \
        ("Flintt", "Fireforge", "Dwarf", "Paladin", 42)
    assert c["ruleset"] == "Roleplay PvP" and c["faction"] == "Alliance"
    assert c["thumbnail_url"].startswith("https://") and c["last_synced_at"]
    assert ("us", "/profile/wow/character/flintt-fireforge") in fake_bnet

    assert client.post("/api/v1/characters/lookup", json=body).json()["id"] == c["id"]
    assert len(client.get("/api/v1/characters").json()) == 1

    page = client.get("/").text
    assert "Dwarf Paladin" in page and "Roleplay PvP" in page and "cls-paladin" in page

    assert client.post(f"/api/v1/characters/{c['id']}/refresh").status_code == 200


def test_unknown_character_is_404_with_hint(client, fake_bnet):
    r = client.post("/api/v1/characters/lookup", json={"name": "Borbei", "surname": "Nobody"})
    assert r.status_code == 404
    assert "level 10" in r.json()["detail"]


def test_missing_keys_is_503(client, monkeypatch):
    battlenet._token["value"] = None
    monkeypatch.setattr(battlenet, "get_settings", lambda: type("S", (), {"bnet_client_id": "", "bnet_client_secret": ""})())
    r = client.post("/api/v1/characters/lookup", json={"name": "Flintt", "surname": "Fireforge"})
    assert r.status_code == 503
    assert "keys" in r.json()["detail"]


def test_name_parts_are_one_word_each(client):
    for name, surname in (("Flintt Fireforge", "X"), ("Bob2", "Smith"), ("x", "Smith")):
        r = client.post("/api/v1/characters", json={"name": name, "surname": surname})
        assert r.status_code == 422, name
    assert client.post("/api/v1/characters", json={"name": "Éowyn", "surname": "Löwe"}).status_code == 201


def test_slug_and_ruleset_shapes():
    assert battlenet.slug("Flintt", "Fireforge") == "flintt-fireforge"
    assert battlenet.slug("Éowyn", "Löwe") == "%C3%A9owyn-l%C3%B6we"
    assert battlenet._ruleset(15) == "Roleplay PvP"
    assert battlenet._ruleset({"id": 2, "name": "Normal"}) == "Normal"
    assert battlenet._ruleset("PvP") == "PvP"

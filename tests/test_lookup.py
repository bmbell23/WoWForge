from wowforge.services import raiderio

PROFILE = {
    "name": "Flintt", "race": "Human", "class": "Mage", "active_spec_name": "Fire",
    "faction": "alliance", "region": "us", "realm": "Blood Furnace",
    "thumbnail_url": "https://render.worldofwarcraft.com/a.jpg",
    "profile_url": "https://raiderio.com/characters/us/blood-furnace/Flintt",
    "gear": {"item_level_equipped": 661},
}
SEARCH = {"matches": [
    {"type": "character", "name": "Flintt", "data": {
        "name": "Flintt", "faction": "horde", "region": {"slug": "eu"},
        "realm": {"name": "Dalaran", "slug": "dalaran"}, "class": {"name": "Rogue"}}},
    {"type": "character", "name": "Flinttx", "data": {
        "name": "Flinttx", "faction": "alliance", "region": {"slug": "us"},
        "realm": {"name": "Stormrage", "slug": "stormrage"}, "class": {"name": "Monk"}}},
    {"type": "character", "name": "Flintt", "data": {
        "name": "Flintt", "faction": "alliance", "region": {"slug": "us"},
        "realm": {"name": "Blood Furnace", "slug": "blood-furnace"}, "class": {"name": "Mage"},
        "thumbnail_url": "//render.worldofwarcraft.com/a.jpg"}},
    {"type": "guild", "name": "Flintt Fans", "data": {}},
]}


def fake_get(monkeypatch, fail=False):
    def _get(path, params):
        if fail:
            raise raiderio.LookupFailed("Raider.IO doesn't know that character")
        return SEARCH if path == "/api/search" else PROFILE
    monkeypatch.setattr(raiderio, "_get", _get)


def test_search_alliance_only_exact_first(client, monkeypatch):
    fake_get(monkeypatch)
    hits = client.get("/api/v1/lookup/search?q=Flintt").json()
    assert [(h["name"], h["realm"]) for h in hits] == [("Flintt", "Blood Furnace"), ("Flinttx", "Stormrage")]
    assert hits[0]["thumbnail_url"].startswith("https://")


def test_import_fills_card_and_is_idempotent(client, monkeypatch):
    fake_get(monkeypatch)
    body = {"name": "Flintt", "realm": "blood-furnace", "region": "us"}
    r = client.post("/api/v1/characters/import", json=body)
    assert r.status_code == 201
    c = r.json()
    assert (c["race"], c["spec"], c["character_class"], c["item_level"]) == ("Human", "Fire", "Mage", 661)
    assert c["realm"] == "Blood Furnace" and c["realm_slug"] == "blood-furnace"
    assert c["last_synced_at"]
    assert client.post("/api/v1/characters/import", json=body).json()["id"] == c["id"]
    assert len(client.get("/api/v1/characters").json()) == 1

    page = client.get("/").text
    assert "Human Fire Mage" in page and "661" in page and "cls-mage" in page

    assert client.post(f"/api/v1/characters/{c['id']}/refresh").status_code == 200


def test_lookup_failure_is_502(client, monkeypatch):
    fake_get(monkeypatch, fail=True)
    r = client.post("/api/v1/characters/import", json={"name": "Borbei", "realm": "stormrage"})
    assert r.status_code == 502
    assert "doesn't know" in r.json()["detail"]


def test_names_must_be_one_word(client):
    for bad in ("Flintt Fireforge", "Bob2", "x"):
        r = client.post("/api/v1/characters", json={"name": bad, "realm": "Stormrage"})
        assert r.status_code == 422, bad
    assert client.post("/api/v1/characters", json={"name": "Éowyn", "realm": "Stormrage"}).status_code == 201


def test_realm_slug():
    assert raiderio.realm_slug("Quel'Thalas") == "quelthalas"
    assert raiderio.realm_slug("Blood Furnace") == "blood-furnace"

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_dashboard_empty(client):
    r = client.get("/heroes")
    assert r.status_code == 200
    assert "0 of 9 heroes" in r.text


def test_character_crud(client):
    r = client.post("/api/v1/characters", json={"name": "Aldric", "surname": "Stormward"})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert r.json()["region"] == "us"

    assert client.post("/api/v1/characters", json={"name": "Aldric", "surname": "Stormward"}).status_code == 409

    r = client.patch(f"/api/v1/characters/{cid}", json={"item_level": 639, "spec": "Protection"})
    assert r.json()["item_level"] == 639

    page = client.get("/heroes")
    assert "Aldric" in page.text and "Stormward" in page.text and "Protection" in page.text

    assert client.delete(f"/api/v1/characters/{cid}").status_code == 204
    assert client.get("/api/v1/characters").json() == []
    assert client.patch(f"/api/v1/characters/{cid}", json={}).status_code == 404


def test_bad_region_rejected(client):
    r = client.post("/api/v1/characters", json={"name": "Aldric", "surname": "Stormward", "region": "xx"})
    assert r.status_code == 422


def test_migration_matches_models(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    cols = {c["name"] for c in inspect(create_engine(url)).get_columns("characters")}
    from wowforge.models import Character
    assert cols == {c.name for c in Character.__table__.columns}

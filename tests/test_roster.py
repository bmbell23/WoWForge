import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from wowforge.database import get_db
from wowforge.main import app
from wowforge.models import Character, RosterSlot
from wowforge.services import armory
from wowforge.services import roster as svc
from test_lookup import PAGE, fake_site  # noqa: F401  (fixture re-used)

PROFILE = json.loads((Path(__file__).parent / "fixture_lanora.json").read_text())["character"]


@pytest.fixture
def db(client):
    gen = app.dependency_overrides[get_db]()
    session = next(gen)
    yield session
    gen.close()


@pytest.fixture
def roster(db):
    return svc.seed_roster(db)


def slot_of(db, cls):
    return db.query(RosterSlot).filter(RosterSlot.character_class == cls).one()


def add_char(db, name, cls, level=None, faction="Alliance", profile=None, **kw):
    c = Character(name=name, surname="Testov", character_class=cls, level=level, faction=faction,
                  armory_json=json.dumps(profile) if profile else None, **kw)
    db.add(c)
    db.commit()
    return c


def profile(primaries=(), secondaries=()):
    def prof(n, skill, mx=75):
        return {"name": n, "icon": {"url": "x"}, "tiers": [{"name": n, "skillPoints": skill, "maxSkillPoints": mx}]}
    return {"professions": {"primaries": [prof(n, s) for n, s in primaries],
                            "secondaries": [prof(n, s) for n, s in secondaries]}}


# --- migration ---------------------------------------------------------------

def test_migration_seeds_roster_and_links_existing_characters(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "0004")
    eng = create_engine(url)
    with eng.begin() as c:
        for i, (cls, faction) in enumerate([("Paladin", "Alliance"), ("Paladin", "Alliance"),
                                            ("Mage", "Horde"), ("Rogue", None)], start=1):
            c.execute(text("INSERT INTO characters (name, surname, region, character_class, faction) "
                           "VALUES (:n, 'Smith', 'us', :c, :f)"), {"n": f"Char{i}x", "c": cls, "f": faction})
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        r = c.execute(text("SELECT name, faction, region, ruleset FROM rosters")).all()
        assert r == [("Alliance", "Alliance", "us", "Roleplay PvP")]
        slots = c.execute(text("SELECT character_class, planned_race, planned_prof_1, planned_prof_2, "
                               "character_id FROM roster_slots ORDER BY sort_order")).all()
        assert [s[0] for s in slots] == [x[0] for x in svc.SEED]
        assert [s[:4] for s in slots] == [x[:4] for x in svc.SEED]
        linked = {s[0]: s[4] for s in slots if s[4]}
        assert linked == {"Paladin": 1, "Rogue": 4}  # first Paladin wins; Horde mage skipped; null faction ok
        why = c.execute(text("SELECT why FROM roster_slots WHERE character_class = 'Paladin'")).scalar()
        assert why == "Main ore supplier."
    command.downgrade(cfg, "0004")


# --- summary -----------------------------------------------------------------

def test_summary_levels_and_max(db, roster):
    add_char(db, "Aaa", "Paladin", 29)
    slot_of(db, "Mage").manual_level = 5
    slot_of(db, "Paladin").character_id = db.query(Character).one().id
    db.commit()
    s = svc.summary(svc.load(db))
    assert (s["total_level"], s["max_level"], s["slot_count"]) == (34, 540, 9)
    assert s["percent"] == round(100 * 34 / 540, 1)
    assert (s["linked"], s["at_max"]) == (1, 0)
    assert [x["character_class"] for x in s["slots"]] == [x[0] for x in svc.SEED]
    assert {x["character_class"]: x["level"] for x in s["slots"] if x["level"]} == {"Paladin": 29, "Mage": 5}


def test_linked_character_level_beats_manual_and_counts_at_60(db, roster):
    c = add_char(db, "Bbb", "Warrior", 60)
    w = slot_of(db, "Warrior")
    w.character_id, w.manual_level = c.id, 10
    db.commit()
    s = svc.summary(svc.load(db))
    assert s["total_level"] == 60 and s["at_max"] == 1 and s["linked"] == 1


def test_coverage_gaps_and_unplanned(db, roster):
    # Paladin plans Mining + Blacksmithing: has Mining and an unplanned Herbalism.
    pal = add_char(db, "Pal", "Paladin", 20, profile=profile([("Mining", 40), ("Herbalism", 10)],
                                                              [("Cooking", 3), ("Fishing", 9)]))
    slot_of(db, "Paladin").character_id = pal.id
    db.commit()
    s = svc.summary(svc.load(db))
    cov = {c["name"]: c for c in s["coverage"]}
    assert list(cov) == sorted(cov)
    assert set(cov) >= {"Mining", "Blacksmithing", "Herbalism", "Alchemy"}

    mining = cov["Mining"]
    assert [x["character_class"] for x in mining["planned_by"]] == ["Paladin", "Rogue"]
    assert [(x["character_class"], x["skill"], x["max"]) for x in mining["learned_by"]] == [("Paladin", 40, 75)]
    assert [x["character_class"] for x in mining["gaps"]] == ["Rogue"]
    assert mining["unplanned"] == []

    herb = cov["Herbalism"]
    assert [x["character_class"] for x in herb["unplanned"]] == ["Paladin"]
    assert [x["character_class"] for x in herb["gaps"]] == ["Druid", "Priest"]
    assert [x["character_class"] for x in cov["Blacksmithing"]["gaps"]] == ["Warrior", "Paladin"]

    pal_slot = next(x for x in s["slots"] if x["character_class"] == "Paladin")
    assert pal_slot["secondaries"] == {"Cooking": {"skill": 3, "max": 75}, "Fishing": {"skill": 9, "max": 75}}
    assert [p["name"] for p in pal_slot["unplanned"]] == ["Herbalism"]


# --- auto-link ---------------------------------------------------------------

def test_lookup_links_to_class_slot(client, db, roster, fake_site):
    r = client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"})
    assert r.status_code == 201
    assert slot_of(db, "Hunter").character_id == r.json()["id"]
    s = client.get(f"/api/v1/rosters/{roster.id}").json()
    assert s["linked"] == 1 and s["total_level"] == 12
    # Lanora knows Leatherworking and Skinning: both planned for the Hunter
    cov = {c["name"]: c for c in s["coverage"]}
    assert [x["skill"] for x in cov["Skinning"]["learned_by"]] == [58]
    assert client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"}).status_code == 201
    assert db.query(RosterSlot).filter(RosterSlot.character_id.is_not(None)).count() == 1


def test_manual_create_links_and_never_overwrites(client, db, roster):
    first = client.post("/api/v1/characters", json={"name": "Aldric", "surname": "Stormward",
                                                    "character_class": "Paladin"}).json()
    assert slot_of(db, "Paladin").character_id == first["id"]
    client.post("/api/v1/characters", json={"name": "Brann", "surname": "Ironbeard", "character_class": "Paladin"})
    db.expire_all()
    assert slot_of(db, "Paladin").character_id == first["id"]
    # a character with no class doesn't link
    client.post("/api/v1/characters", json={"name": "Nocls", "surname": "Known"})
    assert db.query(RosterSlot).filter(RosterSlot.character_id.is_not(None)).count() == 1


def test_faction_must_match_roster(db, roster):
    horde = Character(name="Grom", surname="Hellscr", character_class="Warrior", faction="Horde")
    db.add(horde)
    db.flush()
    assert svc.link_character(db, horde) is None
    unknown = Character(name="Unk", surname="Nown", character_class="Warrior")
    db.add(unknown)
    db.flush()
    assert svc.link_character(db, unknown).character_class == "Warrior"


def test_delete_character_unlinks_slot(client, db, roster):
    c = client.post("/api/v1/characters", json={"name": "Aldric", "surname": "Stormward",
                                                "character_class": "Mage"}).json()
    assert slot_of(db, "Mage").character_id == c["id"]
    assert client.delete(f"/api/v1/characters/{c['id']}").status_code == 204
    db.expire_all()
    assert slot_of(db, "Mage").character_id is None


# --- API ---------------------------------------------------------------------

def test_roster_endpoints(client, roster):
    lst = client.get("/api/v1/rosters").json()
    assert lst[0]["name"] == "Alliance" and lst[0]["max_level"] == 540
    full = client.get(f"/api/v1/rosters/{roster.id}").json()
    assert full["faction"] == "Alliance" and len(full["slots"]) == 9
    assert client.get("/api/v1/rosters/999").status_code == 404


def test_patch_slot(client, db, roster):
    sid = slot_of(db, "Mage").id
    url = f"/api/v1/rosters/{roster.id}/slots/{sid}"
    r = client.patch(url, json={"manual_level": 5, "planned_race": "Human", "planned_prof_2": " Alchemy "})
    assert r.status_code == 200
    m = next(x for x in r.json()["slots"] if x["id"] == sid)
    assert m["level"] == 5 and m["planned_race"] == "Human" and m["planned_profs"] == ["Tailoring", "Alchemy"]
    assert r.json()["total_level"] == 5
    # null clears; unsent fields stay
    r = client.patch(url, json={"manual_level": None})
    assert r.json()["total_level"] == 0
    assert next(x for x in r.json()["slots"] if x["id"] == sid)["planned_race"] == "Human"


@pytest.mark.parametrize("level", [0, 61, -3, "x"])
def test_patch_slot_level_out_of_range(client, db, roster, level):
    sid = slot_of(db, "Mage").id
    assert client.patch(f"/api/v1/rosters/{roster.id}/slots/{sid}", json={"manual_level": level}).status_code == 422


def test_patch_slot_not_found(client, db, roster):
    assert client.patch(f"/api/v1/rosters/{roster.id}/slots/9999", json={}).status_code == 404
    assert client.patch(f"/api/v1/rosters/999/slots/{slot_of(db, 'Mage').id}", json={}).status_code == 404


def test_patch_slot_link_and_unlink(client, db, roster):
    mage = add_char(db, "Mag", "Mage", 7)
    war = add_char(db, "War", "Warrior", 7)
    ms = slot_of(db, "Mage")
    url = f"/api/v1/rosters/{roster.id}/slots/{ms.id}"
    assert client.patch(url, json={"character_id": 9999}).status_code == 422
    assert client.patch(url, json={"character_id": war.id}).status_code == 422  # wrong class
    assert client.patch(url, json={"character_id": mage.id}).status_code == 200
    assert client.patch(f"/api/v1/rosters/{roster.id}/slots/{slot_of(db, 'Warlock').id}",
                        json={"character_id": mage.id}).status_code == 422
    # same character can't fill two slots (same-class slot only exists once, so use a second roster slot)
    other = svc.seed_roster(db, name="Alliance 2")
    o = [s for s in other.slots if s.character_class == "Mage"][0]
    assert client.patch(f"/api/v1/rosters/{other.id}/slots/{o.id}", json={"character_id": mage.id}).status_code == 409
    r = client.patch(url, json={"character_id": None})
    assert r.status_code == 200 and r.json()["linked"] == 0


# --- pages -------------------------------------------------------------------

def test_roster_page_renders(client, db, roster, fake_site):
    client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"})
    slot_of(db, "Mage").manual_level = 5
    db.commit()
    html = client.get("/").text
    assert "Levels <b>17</b>" in html and "/ 540" in html
    assert "crest-128.png" in html and 'id="finder"' in html and 'id="add-character"' in html
    assert "Lanora" in html and "/c/1" in html and "cls-hunter" in html
    assert "Not on the armory yet (shows up from level 10)" in html and "Planned: Gnome Mage" in html
    assert 'class="chip learned"' in html and 'class="chip planned"' in html
    assert "Profession coverage" in html and "Secondary professions" in html
    assert "Engineering has always been huge" in html
    assert 'href="/heroes"' in html


def test_roster_page_without_roster_and_heroes_page(client):
    assert client.get("/").status_code == 200
    r = client.get("/heroes")
    assert r.status_code == 200 and "0 of 9 heroes" in r.text


def test_horde_roster_shows_text_not_crest(client, db):
    svc.seed_roster(db, name="Horde", faction="Horde")
    html = client.get("/").text
    assert "faction-text" in html and "Alliance crest" not in html

import json

from wowforge.services import talents


def test_three_trees_with_points_merged_and_top_flagged():
    prof = json.dumps({"specs": [{"name": "Beast Mastery", "spentPoints": 3}]})
    t = talents.trees("Hunter", prof)
    assert [(x["name"], x["points"], x["top"]) for x in t] == \
        [("Beast Mastery", 3, True), ("Marksmanship", 0, False), ("Survival", 0, False)]
    assert t[0]["icon"].endswith("ability_hunter_beasttaming.jpg")


def test_placeholder_and_unknown_class():
    t = talents.trees("Druid", None)
    assert len(t) == 3 and not any(x["top"] for x in t)
    assert talents.trees("Feral Combat", None) == []
    # armory may say "Feral" for the druid tree
    assert talents.trees("Druid", json.dumps({"specs": [{"name": "Feral", "spentPoints": 5}]}))[1]["points"] == 5


def test_every_class_has_three_trees():
    assert len(talents.TREES) == 9 and all(len(v) == 3 for v in talents.TREES.values())

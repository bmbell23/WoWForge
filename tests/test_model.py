import json

import httpx
import pytest

from wowforge.routes import modelviewer
from wowforge.services import armory, modelview
from test_lookup import PAGE, FakeResp

MODEL = {"race": 3, "gender": 0, "modelId": 5,
         "customizations": [{"optionId": 30, "choiceId": 528}], "items": [[4, 5857], [5, 12168]]}
CHAR_PAGE = ('<html><script type="application/json" id="char-data">'
             + json.dumps({"name": "Lanora Brightforest", "model": MODEL}) + "</script></html>")


@pytest.fixture
def sites(monkeypatch):
    """Blizzard armory + armorywowforever, with a switch to break the second."""
    state = {"model_ok": True, "urls": []}

    def get(url, **kw):
        state["urls"].append(url)
        if "armorywowforever.com" in url:
            if not state["model_ok"]:
                raise httpx.ConnectTimeout("slow")
            return FakeResp(200, CHAR_PAGE)
        return FakeResp(200, PAGE)

    monkeypatch.setattr(armory.httpx, "get", get)
    return state


def test_fetch_model_parses_char_data(sites):
    assert modelview.fetch_model("us", "Lanora", "Brightforest") == MODEL
    assert sites["urls"] == ["https://armorywowforever.com/c/forever/us/normal/Lanora-Brightforest"]


def test_fetch_model_best_effort(monkeypatch):
    monkeypatch.setattr(modelview.httpx, "get", lambda *a, **k: FakeResp(200, "<html>no such hero</html>"))
    assert modelview.fetch_model("us", "Zzqx", "Qqzx") is None
    monkeypatch.setattr(modelview.httpx, "get", lambda *a, **k: FakeResp(500, ""))
    assert modelview.fetch_model("us", "Zzqx", "Qqzx") is None
    monkeypatch.setattr(modelview.httpx, "get", lambda *a, **k: FakeResp(200, '<script id="char-data">{oops</script>'))
    assert modelview.fetch_model("us", "Zzqx", "Qqzx") is None


def test_lookup_stores_model_and_sheet_embeds_it(client, sites):
    cid = client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"}).json()["id"]
    sheet = client.get(f"/c/{cid}").text
    assert 'id="model-data"' in sheet and '"modelId": 5' in sheet and "/static/js/model3d.js" in sheet
    assert 'id="model3d"' in sheet and 'class="render"' in sheet  # flat render stays as the fallback


def test_model_failure_does_not_break_lookup_or_refresh(client, sites):
    sites["model_ok"] = False
    r = client.post("/api/v1/characters/lookup", json={"name": "Lanora", "surname": "Brightforest"})
    assert r.status_code == 201
    sheet = client.get(f"/c/{r.json()['id']}").text
    assert "Woodland Tunic" in sheet and 'id="model-data"' not in sheet and "model3d.js" not in sheet
    # a later good fetch adds the model; a later bad one keeps it
    sites["model_ok"] = True
    cid = r.json()["id"]
    assert client.post(f"/api/v1/characters/{cid}/refresh").status_code == 200
    assert 'id="model-data"' in client.get(f"/c/{cid}").text
    sites["model_ok"] = False
    assert client.post(f"/api/v1/characters/{cid}/refresh").status_code == 200
    assert 'id="model-data"' in client.get(f"/c/{cid}").text


def test_sheet_without_model_has_no_viewer(client):
    cid = client.post("/api/v1/characters", json={"name": "Borbei", "surname": "Stone"}).json()["id"]
    assert "model-data" not in client.get(f"/c/{cid}").text


# --- proxy -------------------------------------------------------------

class Upstream:
    def __init__(self, status=200):
        self.calls, self.status = [], status

    def __call__(self, url, **kw):
        self.calls.append(url)
        r = FakeResp(self.status, "")
        r.content = b"\x00BIN" if self.status == 200 else b"nope"
        r.headers = {"content-type": "application/octet-stream" if self.status == 200 else "text/html"}
        return r


@pytest.fixture
def proxy(monkeypatch, tmp_path):
    up = Upstream()
    monkeypatch.setattr(modelviewer, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(modelviewer.httpx, "get", up)
    return up


def test_proxy_fetches_then_serves_from_cache(client, proxy):
    a = client.get("/modelviewer/classicplus/m2/123.m2")
    assert a.status_code == 200 and a.content == b"\x00BIN"
    assert a.headers["content-type"] == "application/octet-stream"
    b = client.get("/modelviewer/classicplus/m2/123.m2")
    assert b.content == b"\x00BIN" and b.headers["content-type"] == "application/octet-stream"
    assert proxy.calls == ["https://wow.zamimg.com/modelviewer/classicplus/m2/123.m2"]  # second hit was cached


def test_proxy_rejects_traversal(client, proxy):
    from fastapi import HTTPException
    # The test client would normalise a literal "..", so hit the handler directly too.
    for path in ("classicplus/../secret", "../x", "a/b/..", "a//b", "/etc/passwd", "a\\..\\b", ""):
        with pytest.raises(HTTPException) as e:
            modelviewer.proxy(path)
        assert e.value.status_code == 400, path
    # Percent-encoded dots arrive decoded in the path parameter.
    for path in ("%2e%2e/x", "a/%2e%2e/b", "..%5cx", "%2fetc/passwd"):
        assert client.get(f"/modelviewer/{path}").status_code == 400, path
    assert proxy.calls == []


def test_proxy_passes_errors_through_uncached(client, proxy):
    proxy.status = 404
    r = client.get("/modelviewer/classicplus/textures/1.webp")
    assert r.status_code == 404
    proxy.status = 200
    assert client.get("/modelviewer/classicplus/textures/1.webp").status_code == 200
    assert len(proxy.calls) == 2


def test_proxy_upstream_down_is_502(client, monkeypatch, tmp_path):
    monkeypatch.setattr(modelviewer, "cache_dir", lambda: tmp_path / "cache")

    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(modelviewer.httpx, "get", boom)
    assert client.get("/modelviewer/classicplus/m2/1.m2").status_code == 502

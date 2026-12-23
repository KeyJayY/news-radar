import base64
import json
import time

import httpx
from fastapi.testclient import TestClient

from api import main
from api.store import LocalStore, CloudStore

ROW = dict(source="TVN24", title="Kryzys na giełdzie", summary="Straty banków",
           url="https://example.org/news", ts=int(time.time()))


def test_local(tmp_path, monkeypatch):
    def feed(pair):
        if pair[0] != ROW["source"]:
            raise httpx.ReadTimeout("timeout")
        return [ROW]

    monkeypatch.setattr(main, "fetch", feed)
    db = LocalStore(tmp_path / "test.sqlite")
    api = TestClient(main.create_app(db))
    assert api.get("/api/health").json() == {"role": "api", "ok": True, "cloud": False}
    assert api.get("/api/news").json()["articles"] == []
    assert api.get("/api/news?demo=true").json()["articles"]
    assert api.get("/api/report").json()["counts"] == {}
    assert api.post("/api/collect", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    result = api.post("/api/collect").json()
    assert result["added"] == 1 and not result["queued"] and result["errors"]
    assert api.post("/api/collect").status_code == 429
    assert api.get("/api/report").json()["counts"] == {"TVN24": 1}
    rows = api.get("/api/news").json()["articles"]
    assert rows[0]["sentiment"] == -1 and rows[0]["topic"] == "Gospodarka"
    assert api.post("/api/push", json={}).status_code in (404, 405)
    assert TestClient(main.create_app(db)).post("/api/collect").json()["added"] == 0


def test_all_sources_down(tmp_path, monkeypatch):
    def fail(_):
        raise ValueError("unavailable")

    monkeypatch.setattr(main, "fetch", fail)
    api = TestClient(main.create_app(LocalStore(tmp_path / "empty.sqlite")))
    assert api.post("/api/collect").status_code == 503
    assert len(api.get("/api/news").json()["errors"]) == len(main.FEEDS)


def test_push_roundtrip(monkeypatch):
    db = CloudStore("test")
    messages, saved = [], []
    monkeypatch.setattr(db, "recent", lambda: [])
    monkeypatch.setattr(db, "post", lambda _, obj: messages.extend(obj["messages"]))
    monkeypatch.setattr(db, "persist", saved.extend)
    monkeypatch.setattr(main, "fetch", lambda _: [ROW])
    api = TestClient(main.create_app(db))
    assert api.post("/api/collect").json()["queued"] and len(messages) == 1
    worker = TestClient(main.create_app(db, "worker"))
    assert worker.get("/api/news").status_code == 404
    assert worker.post("/api/push", json={"message": messages[0]}).json() == {"processed": 1}
    assert saved == [ROW]
    for payload in ["###", base64.b64encode(json.dumps([dict(ROW, url="javascript:x")]).encode()).decode()]:
        assert worker.post("/api/push", json={"message": {"data": payload}}).status_code == 400


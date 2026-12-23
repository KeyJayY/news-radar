import base64
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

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
    response = api.post("/api/collect")
    assert response.status_code == 503 and response.json()["detail"]
    for result in (response.json(), api.get("/api/news").json()):
        assert result["errors"] == sorted(main.FEEDS)
        assert result["errorDetails"] == dict.fromkeys(main.FEEDS, "Invalid feed")


def test_push_roundtrip(monkeypatch):
    db = CloudStore("test")
    messages, saved = [], []
    monkeypatch.setattr(db, "known_urls", lambda urls: set())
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



def test_feed_diagnostics_expose_only_safe_categories_and_clear_on_recovery(tmp_path, monkeypatch, caplog):
    def feed(pair):
        if pair[0] == "Bankier":
            request = httpx.Request("GET", "https://example.org/rss?token=secret-value")
            httpx.Response(403, request=request, content=b"secret-value").raise_for_status()
        if pair[0] == "Interia":
            raise httpx.ReadTimeout("secret-value")
        return [ROW]

    monkeypatch.setattr(main, "fetch", feed)
    db = LocalStore(tmp_path / "news.sqlite")
    api = TestClient(main.create_app(db))
    for result in (api.post("/api/collect").json(), api.get("/api/news").json()):
        assert result["errors"] == ["Bankier", "Interia"]
        assert result["errorDetails"] == {"Bankier": "HTTP 403", "Interia": "Timeout"}
        assert "secret-value" not in str(result)
    assert "RSS Bankier: HTTP 403" in caplog.text
    assert "secret-value" not in caplog.text
    assert api.get("/api/news?demo=true").json()["errorDetails"] == {}

    monkeypatch.setattr(main, "fetch", lambda _: [ROW])
    now = time.time()
    monkeypatch.setattr(main, "time", SimpleNamespace(time=lambda: now + 61))
    for result in (api.post("/api/collect").json(), api.get("/api/news").json()):
        assert result["errors"] == [] and result["errorDetails"] == {}


def test_cloud_collector_filters_candidates_without_loading_dashboard(monkeypatch):
    db = CloudStore("test")
    monkeypatch.setattr(main, "fetch", lambda _: [ROW])
    monkeypatch.setattr(db, "known_urls", lambda urls: set(urls))
    monkeypatch.setattr(db, "recent", Mock(side_effect=AssertionError("unexpected scan")))
    api = TestClient(main.create_app(db))
    response = api.post("/api/collect")
    assert response.status_code == 200 and response.json()["added"] == 0


def test_private_polling_revalidates_exact_snapshot_and_gzips_large_responses(monkeypatch):
    db = CloudStore("test")
    rows = [dict(ROW, summary="x" * 2000)]
    monkeypatch.setattr(db, "recent", lambda: rows)
    api = TestClient(main.create_app(db))
    original = api.get("/api/news", headers={"Accept-Encoding": "gzip"})
    assert original.headers["content-encoding"] == "gzip"
    assert original.headers["vary"] == "Accept-Encoding"
    assert original.headers["cache-control"] == "private, no-cache"
    assert original.json()["articles"] == rows
    condition = {"If-None-Match": original.headers["etag"]}
    unchanged = api.get("/api/news", headers=condition)
    assert unchanged.status_code == 304 and unchanged.content == b""
    rows.append(dict(ROW, ts=ROW["ts"] - 30))
    updated = api.get("/api/news", headers=condition)
    assert updated.status_code == 200 and updated.json()["articles"] == rows
    assert updated.headers["etag"] != original.headers["etag"]
    assert api.get("/api/news?demo=true", headers=condition).status_code == 200

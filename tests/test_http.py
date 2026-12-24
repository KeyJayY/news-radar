import base64
import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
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
    assert api.get("/api/news?demo=true").json()["articles"] == []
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
    assert api.get("/api/news?demo=true").json()["errorDetails"] == result["errorDetails"]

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
    rows = [dict(ROW, summary="x" * 2000, topic="Gospodarka", topics=["Gospodarka"], sentiment=-1, analysisMethod="rules")]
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
    rows.append(dict(ROW, ts=ROW["ts"] - 30, topic="Gospodarka", topics=["Gospodarka"], sentiment=-1, analysisMethod="rules"))
    updated = api.get("/api/news", headers=condition)
    assert updated.status_code == 200 and updated.json()["articles"] == rows
    assert updated.headers["etag"] != original.headers["etag"]
    assert api.get("/api/news?demo=true", headers={"If-None-Match": updated.headers["etag"]}).status_code == 304


def test_cloud_events_only_count_successful_articles_and_redact_feed_errors(monkeypatch, capsys):
    db = CloudStore("test")
    messages = []
    other = dict(ROW, url="https://example.org/2")
    old = dict(ROW, url="https://example.org/old")

    def feed(pair):
        if pair[0] == "Bankier":
            req = httpx.Request("GET", "https://example.org/?key=private-value")
            httpx.Response(403, request=req, headers={"cf-mitigated": "challenge",
                           "set-cookie": "private-value"}, text="private-value").raise_for_status()
        return [ROW, other, old]

    monkeypatch.setattr(main, "fetch", feed)
    monkeypatch.setattr(db, "known_urls", lambda urls: {old["url"]})
    monkeypatch.setattr(db, "post", lambda _, obj: messages.extend(obj["messages"]))
    assert main.Collector(db).collect()["added"] == 2
    worker = TestClient(main.create_app(db, "worker"))
    payload = {"message": messages[0]}
    monkeypatch.setattr(db, "persist", Mock(side_effect=RuntimeError("write failed")))
    with pytest.raises(RuntimeError, match="write failed"):
        worker.post("/api/push", json=payload)
    monkeypatch.setattr(db, "persist", Mock())
    assert worker.post("/api/push", json=payload).status_code == 200
    output = capsys.readouterr().out
    assert "private-value" not in output and "example.org" not in output
    events = [json.loads(line) for line in output.splitlines()]
    sections = [r for r in events if r["event"] == "bankier_section"]
    assert len(sections) == 4 and all(r["result"] == "HTTP 403" for r in sections)
    events = [r for r in events if r["event"] != "bankier_section"]
    assert [r["event"] for r in events] == [
        "rss_fetch_errors", "articles_imported", "articles_imported",
        "import_complete", "articles_analyzed", "articles_analyzed"]
    assert events[0]["source"] == "Bankier" and events[0]["http_status"] == 403
    assert events[0]["response_hint"] == "cloudflare_challenge"
    assert events[3]["queued"] == 2 and events[3]["failed_feeds"] == 1
    assert [r["article_id"] for r in events[1:3]] == [r["article_id"] for r in events[4:]]


def test_failed_publish_has_no_success_events(monkeypatch, capsys):
    db = CloudStore("test")
    monkeypatch.setattr(main, "fetch", lambda _: [ROW])
    monkeypatch.setattr(db, "known_urls", lambda urls: set())
    monkeypatch.setattr(db, "submit", Mock(side_effect=RuntimeError("publish failed")))
    with pytest.raises(RuntimeError, match="publish failed"):
        main.Collector(db).collect()
    assert not capsys.readouterr().out


def test_snapshot_reclassifies_old_articles_without_mutating_storage(monkeypatch):
    db = CloudStore("test")
    old = dict(ROW, title="Wybory prezydenckie we Francji", summary="", topic="Kraj")
    monkeypatch.setattr(db, "recent", lambda: [old])
    api = TestClient(main.create_app(db))
    article = api.get("/api/news").json()["articles"][0]
    assert article["topic"] == "Polityka"
    assert article["topics"] == ["Polityka", "Świat"]
    assert "topics" not in old
    assert old["topic"] == "Kraj"


def test_bankier_section_fallback_is_visible_and_respects_cooldown(monkeypatch):
    calls = []

    def feed(pair):
        source, url = pair
        if source != "Bankier":
            return []
        calls.append(url)
        if url.endswith("/gielda.xml"):
            return [dict(ROW, source=source)]
        httpx.Response(403, request=httpx.Request("GET", url)).raise_for_status()

    monkeypatch.setattr(main, "fetch", feed)
    db = Mock()
    db.recent.return_value = []
    db.submit.return_value = 1
    api = TestClient(main.create_app(db))
    assert api.post("/api/collect").json()["errors"] == []
    assert api.get("/api/news").json()["bankierSection"] == "gielda"
    assert api.get("/api/news?demo=true").json()["bankierSection"] == "gielda"
    now = main.time.time()
    monkeypatch.setattr(main.time, "time", lambda: now + 61)
    assert api.post("/api/collect").json()["added"] == 1
    assert len(calls) == 5

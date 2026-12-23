from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.reader import Reader, create_reader

ORIGIN = "https://private-api.run.app"


@pytest.fixture
def public(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("public dashboard")
    session = Mock()
    monkeypatch.setattr(Reader, "session", session)
    return TestClient(create_reader(ORIGIN, tmp_path)), session


def test_public_routes_are_read_only(public):
    client, session = public
    assert client.get("/").text == "public dashboard"
    for path in ["/api/collect", "/api/push", "/api/news", "/api/report"]:
        assert client.post(path).status_code in {404, 405}
    for path in ["/api/collect", "/api/push", "/docs", "/openapi.json"]:
        assert client.get(path).status_code == 404
    session.get.assert_not_called()


def test_reader_whitelists_requests_and_caches(public):
    client, session = public
    session.get.return_value.status_code = 200
    session.get.return_value.json.side_effect = [{"articles": []}, {"articles": [1]}, {"counts": {}}]
    r = client.get("/api/news?foo=bar", headers={"Authorization": "Bearer visitor"})
    assert r.json() == {"articles": [], "readOnly": True}
    session.get.assert_called_once_with(ORIGIN + "/api/news", params={"demo": "false"},
                                        allow_redirects=False, timeout=22)
    assert client.get("/api/news", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get("/api/news?demo=true").json()["articles"] == [1]
    assert client.get("/api/report").json() == {"counts": {}}
    assert client.get("/api/report?foo=bar").json() == {"counts": {}}
    assert session.get.call_count == 3


def test_reader_never_follows_private_redirects(public):
    client, session = public
    session.get.return_value.status_code = 302
    assert client.get("/api/news").status_code == 502
    assert session.get.call_args.kwargs["allow_redirects"] is False
    assert client.get("/api/news?demo=invalid").status_code == 422

from fastapi.testclient import TestClient

from api.main import create_app
from api.store import LocalStore
from tests.e2e_server import articles


def test_legacy_links_only_return_imported_news_and_real_report(tmp_path):
    store = LocalStore(tmp_path / "live.sqlite")
    record = next(articles())
    store.submit([record])
    client = TestClient(create_app(store))
    for endpoint in ("news", "report"):
        current = client.get(f"/api/{endpoint}").json()
        assert client.get(f"/api/{endpoint}?demo=true").json() == current
        assert "demo" not in current
    assert client.get("/api/report").json() == {"engine": "SQLite", "counts": {record["source"]: 1}}
    assert client.get("/api/news").json()["articles"] == store.recent()

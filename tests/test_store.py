"""Persistence contracts. Cloud clients are replaced before any authentication or I/O."""

import base64
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from api import store

NOW = 1_800_000_000


def article(number=1, source="Gazeta"):
    return {"url": f"https://example.org/{number}", "title": f"Przełom w nauce {number}",
            "source": source, "summary": "Nowe badania", "ts": NOW - number}


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(store, "time", SimpleNamespace(time=lambda: NOW))


def test_open_store_selects_sqlite_unless_project_explicit(monkeypatch, tmp_path):
    monkeypatch.delenv("RADAR_PROJECT", raising=False)
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "nested" / "data.sqlite"))
    assert isinstance(store.open_store(), store.LocalStore)
    monkeypatch.setenv("RADAR_PROJECT", "news-test")
    assert isinstance(store.open_store(), store.CloudStore)


def test_sqlite_retries_are_idempotent_and_data_survives_restart(tmp_path):
    path = tmp_path / "news.sqlite"
    db = store.LocalStore(path)
    assert db.recent() == []
    assert db.submit([article(2), article(), article(2)]) == 2
    assert db.submit([article(2), article()]) == 0
    reopened = store.LocalStore(path)
    assert reopened.recent() == [store.analyze(article()), store.analyze(article(2))]
    assert reopened.report() == {"engine": "SQLite", "counts": {"Gazeta": 2}}


def test_expired_data_is_hidden_before_cleanup_and_then_deleted(tmp_path, monkeypatch):
    db = store.LocalStore(tmp_path / "news.sqlite")
    db.submit([article(3600), article(1)])
    monkeypatch.setattr(store.time, "time", lambda: NOW + store.WEEK - 10)
    assert db.recent() == [store.analyze(article())]
    assert db.report()["counts"] == {"Gazeta": 1}
    db.submit([article(2)])
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM article").fetchone()[0] == 2


def test_weekly_report_is_not_limited_to_browser_sample(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "LIMIT", 2)
    db = store.LocalStore(tmp_path / "news.sqlite")
    db.submit([article(3, "Portal"), article(2), article(1)])
    assert [a["ts"] for a in db.recent()] == [NOW - 1, NOW - 2]
    assert db.report()["counts"] == {"Gazeta": 2, "Portal": 1}


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setenv("REGION", "europe-west1")
    with patch("google.cloud.firestore.Client") as client, patch("google.auth.default") as auth:
        auth.side_effect = AssertionError("Unexpected attempt to use Google credentials")
        db = store.CloudStore("news-test")
        db.http = Mock()
        db.http.post.return_value.json.return_value = {}
        yield db, client.return_value


def test_pubsub_batches_decode_to_original_utf8_records(cloud):
    db, _ = cloud
    articles = [article(i) for i in range(51)]
    assert db.submit(articles) == 51
    call = db.http.post.call_args
    assert call.args == ("https://pubsub.googleapis.com/v1/projects/news-test/topics/news:publish",)
    messages = call.kwargs["json"]["messages"]
    batches = [json.loads(base64.b64decode(m["data"], validate=True)) for m in messages]
    assert [len(batch) for batch in batches] == [25, 25, 1]
    assert [entry for batch in batches for entry in batch] == articles
    db.http.post.return_value.raise_for_status.assert_called_once_with()


def test_http_failure_does_not_silently_report_queued_items(cloud):
    db, _ = cloud
    db.http.post.return_value.raise_for_status.side_effect = RuntimeError("unavailable")
    with pytest.raises(RuntimeError, match="unavailable"):
        db.submit([article()])


def test_worker_uses_stable_keys_expiration_and_minimal_analytics_rows(cloud):
    db, client = cloud
    record = store.analyze(article())
    db.persist([article()])
    client.collection.assert_called_with("articles")
    collection = client.collection.return_value
    collection.document.assert_called_with(record["id"])
    batch = client.batch.return_value
    batch.set.assert_any_call(collection.document.return_value, {
        **record, "expires": datetime.fromtimestamp(record["ts"] + store.WEEK, timezone.utc),
    })
    from google.cloud.firestore import SERVER_TIMESTAMP
    client.document.assert_called_with("metadata/news")
    batch.set.assert_any_call(client.document.return_value, {"updated": SERVER_TIMESTAMP})
    batch.commit.assert_called_once_with()
    request = db.http.post.call_args
    assert request.args[0].endswith("/projects/news-test/datasets/radar/tables/events/insertAll")
    assert request.kwargs["json"]["rows"] == [{
        "insertId": record["id"],
        "json": {"article_id": record["id"], "source": record["source"], "ts": record["ts"]},
    }]


def test_retry_after_partial_bigquery_error_keeps_same_identity(cloud):
    db, client = cloud
    db.http.post.return_value.json.side_effect = [{"insertErrors": [{"index": 0}]}, {}]
    with pytest.raises(RuntimeError):
        db.persist([article()])
    db.persist([article()])
    first, retry = db.http.post.call_args_list
    assert first.kwargs["json"]["rows"] == retry.kwargs["json"]["rows"]
    first, retry = client.collection.return_value.document.call_args_list
    assert first == retry


def test_firestore_failure_does_not_write_bigquery(cloud):
    db, client = cloud
    client.batch.return_value.commit.side_effect = RuntimeError("write failed")
    with pytest.raises(RuntimeError, match="write failed"):
        db.persist([article()])
    db.http.post.assert_not_called()


def test_recent_uses_time_window_and_strips_internal_ttl(cloud):
    db, client = cloud
    collection = client.collection.return_value
    ordered = collection.where.return_value.order_by.return_value
    doc = Mock()
    doc.to_dict.return_value = {**article(), "expires": object()}
    ordered.limit.return_value.stream.return_value = [doc]
    assert db.recent() == [article()]
    condition = collection.where.call_args.kwargs["filter"]
    assert (condition.field_path, condition.op_string, condition.value) == ("ts", ">=", NOW - store.WEEK)
    ordered.limit.assert_called_once_with(store.LIMIT)


def test_report_validates_billing_limit_and_distinct_counts(cloud):
    db, _ = cloud
    db.http.post.return_value.json.return_value = {
        "jobComplete": True, "rows": [{"f": [{"v": "Gazeta"}, {"v": "12"}]}],
    }
    assert db.report() == {"engine": "BigQuery", "counts": {"Gazeta": 12}}
    request = db.http.post.call_args
    assert request.args[0].endswith("/projects/news-test/queries")
    body = request.kwargs["json"]
    assert body["location"] == "europe-west1"
    assert body["useLegacySql"] is False
    assert 0 < int(body["maximumBytesBilled"]) <= 20 * 1024 * 1024
    assert "COUNT(DISTINCT ARTICLE_ID)" in body["query"].upper()


def test_incomplete_report_is_not_returned_as_empty_success(cloud):
    db, _ = cloud
    db.http.post.return_value.json.return_value = {"jobComplete": False}
    with pytest.raises(TimeoutError):
        db.report()


def test_known_urls_empty_input_performs_no_firestore_reads(cloud):
    db, client = cloud
    assert db.known_urls([]) == set()
    client.get_all.assert_not_called()
    client.collection.assert_not_called()


def test_known_urls_checks_only_unique_candidates_and_handles_unordered_expiry(cloud):
    db, client = cloud
    urls = [article(i)["url"] for i in range(4)]
    keys = [store.analyze(article(i))["id"] for i in range(4)]
    client.collection.return_value.document.side_effect = lambda key: f"articles/{key}"
    client.get_all.return_value = [
        Mock(id=keys[2], exists=True, to_dict=lambda: {"ts": NOW - 1}),
        Mock(id=keys[0], exists=True, to_dict=lambda: {"ts": NOW - store.WEEK - 10}),
        Mock(id=keys[1], exists=False),
        None,
    ]
    assert db.known_urls([*urls, urls[2]]) == {urls[2]}
    client.get_all.assert_called_once_with([f"articles/{key}" for key in keys], field_paths=["ts"])
    client.collection.return_value.where.assert_not_called()


def test_dashboard_rechecks_expiry_and_refreshes_when_worker_commits_during_query(cloud, monkeypatch):
    db, client = cloud
    doc = client.document.return_value
    doc.get.return_value.update_time = 1
    stream = client.collection.return_value.where.return_value.order_by.return_value.limit.return_value.stream
    old = article(store.WEEK - 1)
    first, second = article(10), article(20)

    def simulate_commit():
        # A late worker appends an older publication while the API reads the previous version.
        doc.get.return_value.update_time = 2
        return [Mock(to_dict=lambda: first), Mock(to_dict=lambda: old)]

    def snapshots():
        if stream.call_count == 1:
            return simulate_commit()
        return [Mock(to_dict=lambda row=row: row) for row in (first, second, old)]

    stream.side_effect = snapshots
    assert db.recent() == [first, old]
    assert db.recent() == [first, second, old]
    monkeypatch.setattr(store.time, "time", lambda: NOW + 2)
    assert db.recent() == [first, second]
    assert stream.call_count == 2 and doc.get.call_count == 3
    monkeypatch.setattr(store.time, "time", lambda: NOW + 901)
    assert db.recent() == [first, second]
    assert stream.call_count == 3


def test_no_version_does_not_cache_unversioned_data(cloud):
    db, client = cloud
    client.document.return_value.get.return_value.update_time = None
    stream = client.collection.return_value.where.return_value.order_by.return_value.limit.return_value.stream
    stream.side_effect = [[], [Mock(to_dict=article)]]
    assert db.recent() == []
    assert db.recent() == [article()]

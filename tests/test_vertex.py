"""Model and billing tests with no cloud calls."""
import json
from unittest.mock import Mock

import pytest

from api import vertex as v
from api.analysis import analyze, refresh_analysis, sentiment
from api.store import CloudStore

ITEM = dict(url="https://example.org/private", source="Onet", title="Wybory w USA", summary="Wyniki", ts=123)
GOOD = dict(id=0, topics=["Świat", "Polityka"], sentiment=0, reason="Zestawienie wyników.")


def result(*verdicts):
    return {"usageMetadata": {"promptTokenCount": 200, "totalTokenCount": 260},
            "candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": json.dumps(verdicts)}]}}]}


def test_budget_rollover_outstanding_reservations_and_single_refund():
    state = dict(day="01", today=0, total=0, pending={})
    assert v.reserve(state, "01", "a", 500_000)
    assert not v.reserve(state, "01", "b", 100_001)
    assert v.reserve(state, "01", "b", 100_000)
    assert v.settle(state, "a", 20_000)
    assert not v.settle(state, "a", 0)
    assert state["today"] == state["total"] == 120_000
    assert v.reserve(state, "02", "c", 1)
    assert not v.settle(state, "b", 0)
    assert not v.reserve(state, "01", "d", 5)
    assert state["today"] == 1 and state["total"] == 120_001
    state["total"] = v.PROJECT_LIMIT
    assert not v.reserve(state, "03", "e", 1)
    assert v.DAILY_LIMIT / v.UNITS_PER_USD == 0.15
    assert v.PROJECT_LIMIT / v.UNITS_PER_USD == 5


def test_reordered_results_do_not_overwrite_articles_or_get_reclassified():
    rows = [analyze(ITEM), analyze(dict(ITEM, title="Inne"))]
    assert v.apply_verdicts(rows, result(dict(GOOD, id=1, sentiment=1), GOOD)) == 2
    assert refresh_analysis(rows[0])["topic"] == "Świat"
    assert rows[0]["title"] == ITEM["title"] and rows[0]["sentiment"] == 0
    assert rows[1]["sentiment"] == 1 and rows[1]["analysisMethod"] == v.MODEL
    assert v.apply_verdicts(rows, result(GOOD, GOOD)) == 0


@pytest.mark.parametrize("bad", [dict(topics=["Kraj", "Świat"]), dict(topics=["Sport", "Sport"]),
                                 dict(topics=["Foo"]), dict(reason="https://example.org"), dict(id=1),
                                 dict(sentiment=True), dict(sentiment=2), dict(title="changed")])
def test_bad_result_falls_back_to_rules(monkeypatch, bad):
    monkeypatch.setattr(v, "change_budget", Mock(return_value=True))
    store = Mock()
    store.http.post.return_value.status_code = 200
    store.http.post.return_value.json.return_value = result(dict(GOOD, **bad))
    rows = [analyze(ITEM)]
    v.enrich(store, rows)
    assert rows == [analyze(ITEM)]


def test_reserve_before_dispatch_and_settle_using_total_tokens(monkeypatch):
    budget = Mock(return_value=True)
    monkeypatch.setattr(v, "change_budget", budget)
    store = Mock()
    store.http.post.return_value.status_code = 200
    store.http.post.return_value.json.return_value = result(GOOD)
    rows = [analyze(ITEM)]
    v.enrich(store, rows)
    assert rows[0]["sentimentReason"] == GOOD["reason"]
    hold, charge = budget.call_args_list
    assert hold.args[2] == v.reserve and hold.args[-1] > 560
    assert charge.args[2:] == (v.settle, hold.args[-2], 560)
    body = store.http.post.call_args.kwargs["json"]
    assert ITEM["url"] not in json.dumps(body) and ITEM["source"] not in json.dumps(body)


@pytest.mark.parametrize("failure", [False, RuntimeError("db")])
def test_fail_closed_without_reservation(monkeypatch, failure):
    monkeypatch.setattr(v, "change_budget", Mock(side_effect=[failure]))
    store = Mock()
    rows = [analyze(ITEM)]
    v.enrich(store, rows)
    store.http.post.assert_not_called()
    assert rows == [analyze(ITEM)]


def test_http_error_keeps_reservation(monkeypatch):
    budget = Mock(return_value=True)
    monkeypatch.setattr(v, "change_budget", budget)
    store = Mock()
    store.http.post.return_value.status_code = 429
    rows = [analyze(ITEM)]
    v.enrich(store, rows)
    assert budget.call_count == 1 and rows == [analyze(ITEM)]


def test_redelivery_only_retries_analytics(monkeypatch):
    monkeypatch.setenv("USE_VERTEX", "1")
    monkeypatch.setattr(v, "enrich", Mock())
    store = CloudStore("test")
    store.db = Mock()
    store.post = Mock(return_value={})
    doc = Mock(id=analyze(ITEM)["id"])
    doc.to_dict.return_value = dict(ts=9_000_000_000)
    store.db.get_all.return_value = [doc]
    store.persist([ITEM])
    v.enrich.assert_not_called()
    assert store.db.batch.return_value.set.call_count == 1
    assert "bigquery" in store.post.call_args.args[0]


@pytest.mark.parametrize("title,expected", [("Spadek bezrobocia", 1), ("Wzrost liczby wypadków", -1),
                                             ("Nie doszło do awarii", 0), ("Wzrost cen paliw", -1)])
def test_contextual_rules(title, expected):
    assert sentiment(title, "") == expected

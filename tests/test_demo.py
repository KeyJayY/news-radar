from api import demo
from api.analysis import TOPICS


def test_demo_is_reproducible_sorted_and_separate_from_real_links(monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(demo, "time", lambda: now)
    data = demo.demo()
    assert data == demo.demo()
    assert len({row["id"] for row in data}) == len(data) > 0
    assert all(row["id"].startswith("demo-") and not row["url"] for row in data)
    assert {row["source"] for row in data} == set(demo.FEEDS)
    assert {row["sentiment"] for row in data} == {-1, 0, 1}
    assert {row["topic"] for row in data} == set(TOPICS) | {"Kraj"}
    assert all(r["topic"] == r["topics"][0] and 1 <= len(r["topics"]) <= 3 for r in data)
    assert any({"Polityka", "Świat"} <= set(r["topics"]) for r in data)
    timestamps = [row["ts"] for row in data]
    assert timestamps == sorted(timestamps, reverse=True)
    assert now - 7 * 86400 <= min(timestamps) < now - 86400 < max(timestamps) <= now

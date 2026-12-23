"""Offline RSS and Atom fixtures exercise the real parser and the lexical analyser."""

from contextlib import contextmanager
from email.utils import formatdate
from types import SimpleNamespace
from unittest.mock import Mock
from xml.sax.saxutils import escape

import httpx
import pytest

from api import analysis

NOW = 1_800_000_000
FEED = ("Dziennik", "https://example.org/rss")


@pytest.fixture
def serve(monkeypatch):
    """Replace only the transport, keeping httpx status and streaming behaviour."""
    monkeypatch.setattr(analysis, "time", SimpleNamespace(time=lambda: NOW))

    monkeypatch.setattr(analysis, "sleep", lambda _: None)

    def configure(content, status=200):
        @contextmanager
        def stream(method, url, **kwargs):
            assert (method, url) == ("GET", FEED[1])
            assert kwargs["timeout"] > 0
            assert kwargs["headers"]["User-Agent"].startswith("NewsRadar/")
            for mime in ("application/rss+xml", "application/atom+xml", "application/xml", "text/xml"):
                assert mime in kwargs["headers"]["Accept"]
            yield httpx.Response(status, content=content, request=httpx.Request(method, url))

        monkeypatch.setattr(analysis.httpx, "stream", stream)

    return configure


def rss(*entries):
    return f'<rss version="2.0"><channel>{"".join(entries)}</channel></rss>'.encode()


def entry(path, ts=None, title="Wieści", description=""):
    date = f"<pubDate>{formatdate(ts, usegmt=True)}</pubDate>" if ts is not None else ""
    return (
        f"<item><title>{escape(title)}</title><link>https://EXAMPLE.org/{escape(path)}</link>"
        f"<description>{escape(description)}</description>{date}</item>"
    )


def test_rss_normalizes_text_and_deduplicates_before_analysis(serve):
    serve(rss(
        entry("a/?id=12&utm_medium=email#top", NOW - 10),
        entry("a?id=12&gclid=ad", NOW - 10),
        entry("b", NOW - 3, "  Łódź   i  Kraków ", "<p>Strefa <b>AI</b> &amp; nauka</p>"),
    ))
    results = analysis.fetch(FEED)
    assert len(results) == 2
    assert results[0]["url"] == "https://example.org/a?id=12"
    assert results[1] == {
        "source": "Dziennik", "url": "https://example.org/b", "title": "Łódź i Kraków",
        "summary": "Strefa AI & nauka", "ts": NOW - 3,
    }


def test_atom_uses_updated_when_published_missing(serve):
    serve(b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>News</title><link rel="alternate" href="https://example.org/post"/>
          <updated>2027-01-15T08:59:00+01:00</updated></entry></feed>""")
    [article] = analysis.fetch(FEED)
    assert article["ts"] == NOW - 60


def test_invalid_or_expired_entries_are_skipped_and_future_dates_are_clamped(serve):
    serve(rss(
        entry("old", NOW - 8 * 86400), entry("untitled", title=" "),
        "<item><title>No link</title></item>",
        entry("new", NOW + 60), entry("undated"), entry("recent", NOW - 100),
    ))
    assert [r["ts"] for r in analysis.fetch(FEED)] == [NOW, NOW, NOW - 100]


def test_ingestion_caps_feed_and_text_lengths(serve):
    serve(rss(*(entry(str(i), title="a" * 400, description="b" * 500) for i in range(60))))
    rows = analysis.fetch(FEED)
    assert len(rows) == 25
    assert all(len(r["title"]) <= 350 and len(r["summary"]) <= 480 for r in rows)


@pytest.mark.parametrize(("body", "status", "error"), [
    (b"<rss/>", 200, ValueError),
    (b"a" * 2_500_001, 200, ValueError),
    (b"unavailable", 503, httpx.HTTPStatusError),
])
def test_bad_feeds_fail_explicitly(serve, body, status, error):
    serve(body, status)
    with pytest.raises(error):
        analysis.fetch(FEED)


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "data:text/html,test", "file:///tmp/x", "ftp://example.org",
    "/local", "//example.org", "https://user:pass@example.org", "https://[malformed",
])
def test_invalid_article_links_are_rejected(url):
    assert analysis.canonical(url) == ""


def test_tracking_parameters_do_not_change_article_identity():
    source = "https://EXAMPLE.org/post/?page=2&utm_source=web&fbclid=1#article"
    assert analysis.canonical(source) == "https://example.org/post?page=2"
    assert analysis.canonical(analysis.canonical(source)) == analysis.canonical(source)


def test_analysis_identity_depends_on_url_not_headline():
    item = {"url": "https://example.org/1", "title": "Pociągi", "summary": ""}
    original = analysis.analyze(item)
    assert "id" not in item
    assert original["id"] == analysis.analyze(dict(item, title="Nowy tytuł"))["id"]
    assert original["id"] != analysis.analyze(dict(item, url="https://example.org/2"))["id"]


@pytest.mark.parametrize(("title", "summary", "topic", "tone"), [
    ("Sukces OPENAI", "Nowy smartfon i komputer", "Sztuczna inteligencja", 1),
    ("Awaria internetu", "", "Technologia", -1),
    ("Sejm uchwalił ustawę", "Sukces mimo protestów", "Polityka", 0),
    ("Pociągi dalekobieżne", "", "Transport", 0),
    ("Zmiany w naszym mieście", "", "Kraj", 0),
    ("Szpital przyjmuje pacjentów", "", "Zdrowie", 0),
    ("Wojsko kupuje czołgi", "", "Obronność", 0),
    ("Wyciek danych klientów banku", "", "Cyberbezpieczeństwo", -1),
    ("Pożar w magazynie", "", "Wypadki", -1),
    ("Sąd wydaje wyrok", "", "Prawo", 0),
    ("Premiera filmu w kinie", "", "Kultura", 0),
    ("Matura i zmiany w szkołach", "", "Edukacja", 0),
    ("Ceny prądu i nowe taryfy", "", "Energia", 0),
    ("Polska w finale mistrzostw", "Zwycięstwo w meczu", "Sport", 1),
])
def test_topic_weighting_and_sentiment(title, summary, topic, tone):
    row = analysis.analyze({"url": "", "title": title, "summary": summary})
    assert (row["topic"], row["sentiment"]) == (topic, tone)


def http_failure(code, headers=None):
    request = httpx.Request("GET", FEED[1])
    response = httpx.Response(code, request=request, headers=headers)
    return httpx.HTTPStatusError("upstream failure", request=request, response=response)


@pytest.mark.parametrize("error", [
    http_failure(502), http_failure(503), http_failure(504),
    httpx.ReadTimeout("slow"), httpx.ConnectTimeout("unavailable"),
])
def test_one_transient_failure_can_recover(monkeypatch, error):
    download = Mock(side_effect=[error, rss(entry("ok"))])
    pause = Mock()
    monkeypatch.setattr(analysis, "_download", download)
    monkeypatch.setattr(analysis, "sleep", pause)
    assert analysis.fetch(FEED)[0]["url"] == "https://example.org/ok"
    assert download.call_count == 2
    assert pause.call_count == 1 and 0 < pause.call_args.args[0] < 1


@pytest.mark.parametrize(("error", "attempts", "detail"), [
    (http_failure(401), 1, "HTTP 401"),
    (http_failure(403), 1, "HTTP 403"),
    (http_failure(404), 1, "HTTP 404"),
    (http_failure(429), 1, "HTTP 429"),
    (http_failure(500), 1, "HTTP 500"),
    (http_failure(503, {"Retry-After": "30"}), 1, "HTTP 503"),
    (http_failure(504), 2, "HTTP 504"),
    (httpx.ReadTimeout("slow"), 2, "Timeout"),
    (httpx.ConnectError("unavailable"), 1, "Network error"),
    (analysis.FeedTooLarge(), 1, "Feed too large"),
])
def test_retries_are_bounded_and_respect_server_response(monkeypatch, error, attempts, detail):
    download = Mock(side_effect=error)
    pause = Mock()
    monkeypatch.setattr(analysis, "_download", download)
    monkeypatch.setattr(analysis, "sleep", pause)
    with pytest.raises(type(error)) as exc:
        analysis.fetch(FEED)
    assert download.call_count == attempts
    assert pause.call_count == attempts - 1
    assert analysis.feed_error_detail(exc.value) == detail


@pytest.mark.parametrize(("body", "reason"), [
    (b"<html><body>Unavailable</body></html>", "Invalid feed"),
    (rss(entry("old", NOW - 8 * 86400)), "No recent entries"),
])
def test_invalid_and_stale_feeds_have_distinct_reasons(serve, body, reason):
    serve(body)
    with pytest.raises(ValueError) as err:
        analysis.fetch(FEED)
    assert analysis.feed_error_detail(err.value) == reason


@pytest.mark.parametrize(("title", "topics"), [
    ("Wybory prezydenckie we Francji", {"Polityka", "Świat"}),
    ("Prezydent USA rozmawia z premierem Niemiec", {"Polityka", "Świat"}),
    ("Rosja przeprowadziła cyberatak na polskie banki", {"Cyberbezpieczeństwo", "Świat", "Gospodarka"}),
    ("AI pomaga lekarzom wykrywać nowotwory", {"Sztuczna inteligencja", "Zdrowie"}),
    ("Rząd wprowadza dopłaty do samochodów elektrycznych", {"Polityka", "Transport", "Energia"}),
    ("Transport publiczny", {"Transport"}),
    ("Burza po decyzji rządu", {"Polityka"}),
    ("Finał śledztwa", {"Prawo"}),
    ("Żołnierze szkolą się na transporterach opancerzonych", {"Obronność"}),
    ("Prezydent Ukrainy rozmawia przez telefon", {"Polityka", "Świat"}),
    ("Urząd miasta ogłosił wyniki", {"Kraj"}),
    ("Premiera filmu", {"Kultura"}),
    ("Wielka Brytania z nowym premierem", {"Polityka", "Świat"}),
])
def test_overlapping_topics_and_word_boundaries(title, topics):
    result = analysis.analyze(dict(title=title, summary="", url=""))
    assert set(result["topics"]) == topics
    assert result["topic"] == result["topics"][0]
    assert len(result["topics"]) == len(topics)


def test_secondary_labels_require_evidence_and_are_stable():
    assert analysis.classify("Wybory do Sejmu", "Wybory w USA, USA") == ("Polityka",)
    assert analysis.classify("Wybory do Sejmu", "USA i Francja") == ("Polityka", "Świat")
    result = analysis.classify("Trump w USA o AI, szpitalach i szkołach", "")
    assert len(result) == len(set(result)) == 3
    assert "Kraj" not in result
    assert analysis.classify("Nowy film", "Nowy film") == ("Kultura",)

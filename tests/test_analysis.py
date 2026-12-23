"""Offline RSS and Atom fixtures exercise the real parser and the lexical analyser."""

from contextlib import contextmanager
from email.utils import formatdate
from types import SimpleNamespace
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

    def configure(content, status=200):
        @contextmanager
        def stream(method, url, **kwargs):
            assert (method, url) == ("GET", FEED[1])
            assert kwargs["timeout"] > 0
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
    ("Pociągi dalekobieżne", "", "Kraj", 0),
    ("Polska w finale mistrzostw", "Zwycięstwo w meczu", "Sport", 1),
])
def test_topic_weighting_and_sentiment(title, summary, topic, tone):
    row = analysis.analyze({"url": "", "title": title, "summary": summary})
    assert (row["topic"], row["sentiment"]) == (topic, tone)

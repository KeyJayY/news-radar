"""Deterministic analysis shared by local imports and the Pub/Sub consumer."""
import calendar
import hashlib
import html
from functools import lru_cache
import re
import time
from time import sleep
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

FEEDS = {
    "TVN24": "https://tvn24.pl/najnowsze.xml",
    "Polsat News": "https://www.polsatnews.pl/rss/wszystkie.xml",
    "RMF24": "https://www.rmf24.pl/feed",
    "Interia": "https://wydarzenia.interia.pl/feed",
    "WP": "https://wiadomosci.wp.pl/rss.xml",
    "Onet": "https://wiadomosci.onet.pl/.feed",
    "Spider's Web": "https://spidersweb.pl/feed",
    "Niebezpiecznik": "https://niebezpiecznik.pl/feed/",
    "Bankier": "https://www.bankier.pl/rss/wiadomosci.xml",
    "TVP Info": "https://www.tvp.info/tvp.info/rss+xml.php",
    "Money.pl": "https://www.money.pl/rss/rss.xml",
    "Business Insider": "https://businessinsider.com.pl/.feed",
    "Defence24": "https://defence24.pl/_rss",
    "Antyweb": "https://antyweb.pl/feed/",
    "Nauka w Polsce": "https://naukawpolsce.pl/rss.xml",
}
TOPICS = {
    "Sztuczna inteligencja": r"\b(ai|gpt|openai|chatgpt|gemini|llm|claude|nvidia)\b|sztuczn\w+ inteligenc",
    "Cyberbezpieczeństwo": r"\b(?:cyber|phishing|ransomware|malware|haker|hacker|oszuści|oszust|wyciek\w* (?:danych|haseł)|wyciekły dane|podatnoś|włamani\w* do (?:sieci|systemu|konta)|ataki? ddos)",
    "Obronność": r"\b(?:obronnoś|obrony (?:narodowej|powietrznej)|wojsk|armi[aię]|żołnier|zbroje|uzbroj|czołg|myśliw(?:iec|c)|rakiet\w* (?:balist|manewr)|pocisk|artyleri|nato\b|front(?:u|em|ach)?\b|rozejm|nalot|ostrzał|przechwyc|f-35|f-16)",
    "Zdrowie": r"\b(?:zdrow|lekar|lek(?:i|ów|iem|u|om|ami)?\b|chorob|medyc|pacjen|szpital|przychodn|nfz\b|terapi|zakaż|epidemi|szczepi|nowotw|leczeni|gryp|ratowni\w* medyczn)",
    "Transport": r"\b(?:transport|pociąg|kolejow|kolej\b|pkp\b|autobus|tramwaj|autostrad|obwodnic|lotnisk|rozkład jazdy|motoryzac|samoch[oó]d|kierow|drogow|lini\w* lotnicz|tesl[aię])",
    "Prawo": r"\b(?:sąd(?:y|u|em|ach|owy|owa|owe)?\b|wyrok|trybunał|prokuratur|śledztw|zarzut|areszt|oskarż|adwokat|przestęp|kodeks|pozew|proces sądowy|przesłuchan)",
    "Wypadki": r"\b(?:wypad(?:ek|k)|katastrof|karambol|zderzeni|pożar|poszkodowan|potrące|wykolej|kolizj|ewakuacj|rann(?:i|ych|y|a|e)\b)",
    "Edukacja": r"\b(?:edukac|szko[łl]|szkół|uczeń|uczenn|uczni|nauczyciel|matur|egzamin|przedszkol|oświat|rekrutacj\w* na studia|student|uczelni)",
    "Kultura": r"\b(?:kultur|książ[ke]|teatr|muzeum|literatur|pisarz|koncert|muzyk|album|artyst|aktor|film|serial|festiwal|kina\b|kinie\b|netflix|tradycj|zwyczaj|wigili)",
    "Energia": r"\b(?:energi|energet|elektrowni|fotowolta|oze\b|taryf|cen\w* (?:gazu|prądu|ropy|paliw)|węgl|górnictw|gazociąg|rafineri|paliw|diesel)",
    "Gospodarka": r"gospodar|inflac|kredyt|złoteg|giełd|\bbank|budżet|\bpodat(?:ek|k)|\bcen[ayę]\b|rynk|walut|finans|bitcoin|pienią|stóp procent|eksport",
    "Technologia": r"technolog|smartfon|android|iphone|apple|microsoft|internet|oprogramowan|siec[ią]|google|hasł|komputer|aplikac|procesor|telefon",
    "Nauka": r"nauk|odkry|badacz|kosm|planet|nasa|rakiet|uniwersyt|badani|księżyc",
    "Klimat": r"klimat|pogod|wiatr|temperatur|burz|śnieg|środowisk|ekolog|powodzi|powódź|opad|mro[zź]|mróz|imgw",
    "Sport": r"sport|lig[aię]|piłk|mecz|tenis|mistrz|finał|igrzysk|turniej|świątek|lewandowsk",
    "Polityka": r"sejm|prezydent|premier(?:a rządu|owi|em|zy|ów)?\b|minister|polity|trump|tusk|nawrock|wybor|rząd|ustaw|parti|senat|posł|poseł",
    "Świat": r"europ|ukrain|rosj|niemc|wojn|chin[yas]|ameryk|atak|franc|świat|zagranic|\busa\b|moskw|izrael|iran",
}
POSITIVE = r"\b(sukces|wzrost|zysk|przełom|rekord|popraw|wygran|zwycię|awans|uratowa|pomoc|rozw[oó]j|pozytyw|tańsz|nowatorsk|odkry|porozumieni|skuteczn|oszczęd)"
NEGATIVE = r"\b(kryzys|spad|strat|zagro|awari|wypad|wojn|atak|zgin|niebezpie|zmar|ofiar|konflikt|problem|protest|poraż|katastrof|oszust|pożar|ostrzeż|błąd|śmier|rann|zab[iy]|droż|wyciek|alarm)"


def clean(text, limit):
    value = re.sub(r"<[^>]*>", " ", html.unescape(str(text)))
    return " ".join(value.split())[:limit]


def canonical(url):
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            return ""
        params = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_") and k not in ("fbclid", "gclid")]
        return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), urlencode(params), ""))
    except ValueError:
        return ""


def article_id(key):
    return hashlib.sha256(key.encode()).hexdigest()[:24]


@lru_cache(maxsize=2048)
def classify(title, summary):
    headline, body = title.lower(), summary.lower()
    scores = {topic: 3 * len(re.findall(pattern, headline)) + len(re.findall(pattern, body))
              for topic, pattern in TOPICS.items()}
    topic = max(scores, key=scores.get)
    return topic if scores[topic] else "Kraj"


def analyze(item):
    title = item["title"]
    text = (title + " " + item["summary"]).lower()
    tone = len(re.findall(POSITIVE, text)) - len(re.findall(NEGATIVE, text))
    key = item["url"] or title
    return dict(item, id=article_id(key),
                topic=classify(title, item["summary"]),
                sentiment=(tone > 0) - (tone < 0))


class FeedTooLarge(ValueError):
    pass


class NoRecentEntries(ValueError):
    pass


def feed_error_detail(error):
    """Only return controlled categories. Remote messages or URLs may contain secrets."""
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return "Timeout"
    if isinstance(error, (httpx.HTTPError, OSError)):
        return "Network error"
    if isinstance(error, FeedTooLarge):
        return "Feed too large"
    if isinstance(error, NoRecentEntries):
        return "No recent entries"
    return "Invalid feed"


def _download(url):
    headers = {
        "User-Agent": "NewsRadar/1.0 (educational RSS reader)",
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.9",
    }
    with httpx.stream("GET", url, follow_redirects=True, timeout=6, headers=headers) as response:
        response.raise_for_status()
        data = bytearray()
        for block in response.iter_bytes(65536):
            data.extend(block)
            if len(data) > 2_500_000:
                raise FeedTooLarge("Za duży kanał RSS")
        return bytes(data)


def _download_with_retry(url):
    try:
        return _download(url)
    except httpx.HTTPStatusError as err:
        if err.response.status_code not in (502, 503, 504) or "retry-after" in err.response.headers:
            raise
    except (httpx.TimeoutException, TimeoutError):
        pass
    sleep(0.35)
    return _download(url)


def fetch(pair):
    source, url = pair
    data = _download_with_retry(url)
    now = int(time.time())
    items = {}
    parsed = feedparser.parse(data)
    if not parsed.get("version") and not parsed.entries:
        raise ValueError("Invalid RSS or Atom response")
    for entry in parsed.entries[:40]:
        link = canonical(entry.get("link", ""))
        date = entry.get("published_parsed") or entry.get("updated_parsed")
        ts = min(calendar.timegm(date), now) if date else now
        title = clean(entry.get("title", ""), 350)
        if title and link and ts > now - 7 * 86400:
            items[link] = dict(source=source, url=link, title=title,
                               summary=clean(entry.get("summary", ""), 480), ts=ts)
    if not items:
        raise NoRecentEntries("Brak aktualnych wpisów")
    return list(items.values())[:25]

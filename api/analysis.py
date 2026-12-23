"""Deterministic analysis shared by local imports and the Pub/Sub consumer."""
import calendar
import hashlib
import html
import re
import time
from functools import lru_cache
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
    "Sztuczna inteligencja": r"(?:ai|gpt|openai|chatgpt|gemini|llm|claude|nvidia)\b|sztuczn\w+ inteligenc",
    "Cyberbezpieczeństwo": (
        r"cyber|phishing|ransomware|malware|haker|hacker|oszuści|oszust|wyciek\w* (?:danych|haseł)|wyciekły dane|"
        r"podatnoś|włamani\w* do (?:sieci|systemu|konta)|ataki? ddos"
    ),
    "Obronność": (
        r"obronnoś|obrony (?:narodowej|powietrznej)|wojsk|armi[aię]|żołnier|zbroje|uzbroj|czołg|myśliw(?:iec|c)|"
        r"rakiet\w* (?:balist|manewr)|pocisk|artyleri|nato\b|front(?:u|em|ach)?\b|rozejm|nalot|ostrzał|przechwyc|"
        r"transporter\w* opancerzon|haubic|f-35|f-16"
    ),
    "Zdrowie": (
        r"zdrow|lekar|lek(?:i|ów|iem|u|om|ami)?\b|chorob|medyc|pacjen|szpital|przychodn|nfz\b|terapi|zakaż|epidemi|"
        r"szczepi|nowotw|leczeni|gryp|ratowni\w* medyczn"
    ),
    "Transport": (
        r"transport(?!er)|pociąg|kolejow|kolej\b|pkp\b|autobus|tramwaj|autostrad|obwodnic|lotnisk|rozkład jazdy|"
        r"motoryzac|samoch[oó]d|kierowc|drogow|lini\w* lotnicz|tesl[aię]"
    ),
    "Prawo": (
        r"sąd(?:y|u|em|ach|owy|owa|owe)?\b|wyrok|trybunał|prokuratur|śledztw|zarzut|areszt|oskarż|adwokat|przestęp|"
        r"kodeks|pozew|proces sądowy|przesłuchan"
    ),
    "Wypadki": r"(?:wypad(?:ek|k)|katastrof|karambol|zderzeni|pożar|poszkodowan|potrące|wykolej|kolizj|ewakuacj|rann(?:i|ych|y|a|e)\b)",
    "Edukacja": (
        r"edukac|szkoł|szkoln|szkole\b|szkół|uczeń|uczenn|uczni|nauczyciel|matur|egzamin|przedszkol|oświat|"
        r"rekrutacj\w* na studia|student|uczelni"
    ),
    "Kultura": (
        r"kultur|książ[ke]|teatr|muzeum|literatur|pisarz|koncert|muzyk|album|artyst|aktor|film|serial|festiwal|"
        r"kina\b|kinie\b|netflix|tradycj|zwyczaj"
    ),
    "Energia": (
        r"energi|energet|elektrowni|fotowolta|oze\b|taryf|cen\w* (?:gazu|prądu|ropy|paliw)|węgl|górnictw|gazociąg|"
        r"rafineri|paliw|diesel|samoch[oó]d\w* elektryczn|elektromobil"
    ),
    "Gospodarka": (
        r"gospodar|inflac|kredyt|złoteg|giełd|bank(?:u|i|ów|om|ami|ach|ow\w*)?\b|budżet|podat(?:ek|k)|cen[ayę]\b|"
        r"rynk|walut|finans|bitcoin|pienią|st[oó]p\w* procent|eksport|inwestyc|pkb\b|bezroboc|wynagrodz|"
        r"płac[aeęy]\b|emerytur"
    ),
    "Technologia": (
        r"technolog|smartfon|android|iphone|apple|microsoft|internet|oprogramowan|sieci\b|google|hasł|komputer|"
        r"aplikac|procesor|(?<!przez )telefon(?!iczn)"
    ),
    "Nauka": r"nauk(?:a|i|ę|ą|ow\w*)\b|odkry|badacz|kosm(?:os|icz)|planet|nasa\b|rakiet\w* kosmiczn|uniwersyt|badani|księżyc|astronom",
    "Klimat": (
        r"klimat|pogod|wiatr|temperatur|burz(?:e|ami|om|ow\w*)\b|burza (?:nad|z gradem)|śnieg|środowisk|ekolog|"
        r"powodzi|powódź|opad|mro[zź]|mróz|imgw"
    ),
    "Sport": r"sport|lig[aię]\b|piłk|mecz|tenis|mistrz|finał\w* (?:mistrz|turniej|ligi|pucharu)|igrzysk|turniej|świątek|lewandowsk",
    "Polityka": (
        r"sejm|prezyden|premier(?:a (?:rządu|niemiec|francji|wielkiej brytanii|polski|węgier|ukrainy)|owi|em|zy|"
        r"ów)?\b|ministr|minister|polity|trump|tusk|nawrock|wybor|rząd|ustaw(?:a|y|ę|ie|ą|odaw\w*)\b|parti|senat|"
        r"posł|poseł|parlament|dyploma|kanclerz|przywódc|szczyt (?:ue|nato|g7|g20)"
    ),
    "Świat": (
        r"europejsk|europ(?:a|y|ę|ie|ą)\b|ukrai|ros(?:j|yj)|niem(?:c|iec)|szwed|szwecj|duńsk|danii\b|norweg|finland|"
        r"estonii|litw|łotw|australi|austri|czech|słowac|rumuni|węgiersk|egipt|pakistan|syr(?:i|yj)|liban|argentyn|"
        r"brazyl|meksyk|wojn|chin(?:y|ach|om|ami)?\b|chińsk|ameryk|franc|świat(?:a|em|owym|owe|owy|owa|owej)?\b|"
        r"zagranic|międzynarod|usa\b|moskw|izrael|iran|białoru|włos(?:zech|ki|ka|kiego)|wielk\w* brytani|brytyjsk|"
        r"hiszpan|węgr|węgier|turcj|indie\b|indiach|japoni|kore[aię]|kanad|bliski\w* wsch[oó]d|stref\w* gazy|"
        r"kij[óo]w|bruksel|waszyngton|londyn|berlin|paryż|putin|zełensk|netanjahu|ue\b|onz\b|nato\b|"
        r"uni[aię] europejsk|stan(?:y|ów|ach) zjednoczon"
    ),
}
# Match the beginning of a word. "transport" contains "sport", "urząd" contains "rząd".
RULES = {name: re.compile(r"\b(?:" + pattern + ")") for name, pattern in TOPICS.items()}
MAX_TOPICS = 3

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
    """Return an immutable, ordered tuple so cached labels cannot be modified by callers."""
    headline, body = title.lower(), summary.lower()
    scores = {}
    for topic, pattern in RULES.items():
        # Repeated wording, including a headline copied into the summary, adds no evidence.
        title_hits = {m[0] for m in pattern.finditer(headline)}
        body_hits = {m[0] for m in pattern.finditer(body)} - title_hits
        if title_hits or body_hits:
            scores[topic] = 3 * len(title_hits) + len(body_hits)
    if not scores:
        return ("Kraj",)
    ranked = sorted(scores, key=scores.get, reverse=True)
    # A passing mention in the summary alone is too weak for an extra label.
    return tuple(t for t in ranked if t == ranked[0] or scores[t] >= 2)[:MAX_TOPICS]


def with_topics(item, *, primary=None):
    labels = classify(item["title"], item["summary"])
    if primary is not None:  # Fictional stories have an editorial lead topic.
        extras = [t for t in labels if t not in (primary, "Kraj")]
        labels = (primary, *extras)[:MAX_TOPICS] if primary != "Kraj" else (primary,)
    return dict(item, topic=labels[0], topics=list(labels))


@lru_cache(maxsize=2048)
def sentiment(title, summary):
    text = (title + " " + summary).lower()
    text = re.sub(r"\b(?:nie doszło do (?:awarii|wypadku|ataku|pożaru)|nie ma (?:ofiar|rannych)|"
                  r"bez (?:ofiar|strat)|nikt nie (?:zginął|ucierpiał))\b", " ", text)
    adverse = r"(?:liczby )?(?:bezroboci\w*|inflacj\w*|cen\b|kosztów|wypadków|ofiar|zakażeń|zgonów)"
    text = re.sub(r"\b(?:spadek|spadku|spada|maleje) " + adverse, "poprawa", text)
    text = re.sub(r"\b(?:wzrost|wzrostu|wzrasta|rośnie) " + adverse, "zagrożenie", text)
    score = len(re.findall(POSITIVE, text)) - len(re.findall(NEGATIVE, text))
    return (score > 0) - (score < 0)


def refresh_analysis(item, *, primary=None):
    if item.get("analysisMethod", "").startswith("gemini-"):
        return item
    tone = sentiment(item["title"], item["summary"])
    return with_topics(dict(item, sentiment=tone, analysisMethod="rules"), primary=primary)


def analyze(item, *, primary=None):
    key = item["url"] or item["title"]
    return refresh_analysis(dict(item, id=article_id(key)), primary=primary)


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

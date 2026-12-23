"""Deterministic analysis shared by local imports and the Pub/Sub consumer."""
import calendar
import hashlib
import html
import re
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

FEEDS = {
    "TVN24": "https://tvn24.pl/najnowsze.xml",
    "Polsat News": "https://www.polsatnews.pl/rss/wszystkie.xml",
    "RMF24": "https://www.rmf24.pl/feed",
    "Interia": "https://wydarzenia.interia.pl/feed",
    "Spider's Web": "https://spidersweb.pl/feed",
    "Niebezpiecznik": "https://niebezpiecznik.pl/feed/",
    "Bankier": "https://www.bankier.pl/rss/wiadomosci.xml",
    "Nauka w Polsce": "https://naukawpolsce.pl/rss.xml",
}
TOPICS = {
    "Sztuczna inteligencja": r"\b(ai|gpt|openai|chatgpt|gemini|llm|claude|nvidia)\b|sztuczn\w+ inteligenc",
    "Gospodarka": r"gospodar|inflac|kredyt|złoteg|giełd|bank|budżet|podat|gospodarc|cen[ayę]|rynk|walut|finans|bitcoin|pienią|stóp procent|eksport",
    "Technologia": r"technolog|smartfon|android|iphone|apple|microsoft|internet|cyber|oprogramowan|siec[ią]|google|hasł|haker|oszust|komputer|aplikac|procesor|telefon",
    "Nauka": r"nauk|odkry|badacz|kosm|planet|nasa|lecz|medyc|zdrow|rakiet|uniwersyt|badani|księżyc",
    "Klimat": r"klimat|pogod|energ|wiatr|temperatur|elektr|burz|śnieg|alarm|środowisk|ekolog|powód|węgl|opad",
    "Sport": r"sport|lig[aię]|piłk|mecz|tenis|mistrz|finał|igrzysk|turniej|świątek|lewandowsk",
    "Polityka": r"sejm|prezydent|premier|minister|polity|trump|tusk|nawrock|wybor|rząd|ustaw|parti|senat|posł|poseł",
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


def analyze(item):
    title = item["title"]
    text = (title + " " + item["summary"]).lower()
    scores = {topic: len(re.findall(pattern, title.lower())) * 2 + len(re.findall(pattern, text))
              for topic, pattern in TOPICS.items()}
    topic = max(scores, key=scores.get)
    tone = len(re.findall(POSITIVE, text)) - len(re.findall(NEGATIVE, text))
    key = item["url"] or title
    return dict(item, id=hashlib.sha256(key.encode()).hexdigest()[:24],
                topic=topic if scores[topic] else "Kraj",
                sentiment=(tone > 0) - (tone < 0))


def fetch(pair):
    source, url = pair
    with httpx.stream("GET", url, follow_redirects=True, timeout=6,
                      headers={"User-Agent": "NewsRadar/1.0 (educational RSS reader)"}) as response:
        response.raise_for_status()
        data = bytearray()
        for block in response.iter_bytes(65536):
            data.extend(block)
            if len(data) > 2_500_000:
                raise ValueError("Za duży kanał RSS")
    now = int(time.time())
    items = {}
    for entry in feedparser.parse(bytes(data)).entries[:40]:
        link = canonical(entry.get("link", ""))
        date = entry.get("published_parsed") or entry.get("updated_parsed")
        ts = min(calendar.timegm(date), now) if date else now
        title = clean(entry.get("title", ""), 350)
        if title and link and ts > now - 7 * 86400:
            items[link] = dict(source=source, url=link, title=title,
                               summary=clean(entry.get("summary", ""), 480), ts=ts)
    if not items:
        raise ValueError("Brak aktualnych wpisów")
    return list(items.values())[:25]

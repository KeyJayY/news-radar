"""Fictional, reproducible classroom dataset. Never saved with actual articles."""
from random import Random
from time import time
from .analysis import FEEDS, analyze

STORIES = [
    ("Sztuczna inteligencja", "Polskie uczelnie łączą siły w pracach nad nowym modelem językowym", "Zespoły z pięciu miast udostępnią wspólną bazę danych do trenowania modeli AI."),
    ("Technologia", "Nowy procesor do laptopów zużywa o połowę mniej energii", "Pierwsze testy pokazują wzrost wydajności i dłuższy czas pracy na baterii."),
    ("Gospodarka", "Rada Polityki Pieniężnej pozostawiła stopy procentowe bez zmian", "Analitycy komentują perspektywy dla rynku kredytowego i kursu złotego."),
    ("Nauka", "Astronomowie odkryli planetę podobną do Ziemi", "Nowy teleskop pozwolił zbadać skład atmosfery odległej planety."),
    ("Klimat", "Ostrzeżenie przed gwałtownymi burzami na południu kraju", "Silny wiatr i opady mogą utrudnić ruch na drogach."),
    ("Świat", "Europejscy liderzy spotkają się w Brukseli", "W agendzie znalazły się zmiany w polityce transportowej."),
    ("Sport", "Polska reprezentacja awansowała do finału mistrzostw Europy", "Decydujący mecz odbędzie się w niedzielę."),
    ("Polityka", "Sejm debatował nad ustawą o transporcie publicznym", "Projekt zakłada dodatkowe połączenia między miastami."),
    ("Kraj", "Nowy rozkład jazdy pociągów wejdzie w życie w weekend", "Podróżni zyskają nowe połączenia regionalne."),
]


def demo():
    rng = Random(42)
    now = int(time() // 300) * 300
    result = []
    for i in range(720):
        n = i if i < 9 else rng.choices(range(9), weights=[28, 20, 15, 11, 9, 6, 5, 4, 2])[0]
        topic, title, summary = STORIES[n]
        if i >= 9:
            title = f"{title} · relacja {i // 9}"
            summary = rng.choice(["Rekord i wzrost. ", "Ryzyko strat. ", "Komentarz. "]) + summary
        age = i * 120 + 60 if i < 9 else rng.randrange(1200, 86400 if i < 320 else 604800)
        item = analyze(dict(title=title, summary=summary, url="", ts=now - age,
                            source=list(FEEDS)[i % len(FEEDS)]))
        result.append(dict(item, topic=topic, id=f"demo-{i}"))
    return sorted(result, key=lambda x: -x["ts"])


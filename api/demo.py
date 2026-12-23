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
    ("Świat", "Premierzy państw UE spotkają się w Brukseli", "W agendzie znalazły się zmiany w polityce transportowej."),
    ("Sport", "Polska reprezentacja awansowała do finału mistrzostw Europy", "Decydujący mecz odbędzie się w niedzielę."),
    ("Polityka", "Sejm debatował nad ustawą o transporcie publicznym", "Projekt zakłada dodatkowe połączenia między miastami."),
    ("Kraj", "Mieszkańcy wybierają nazwę dla nowego parku", "Głosowanie potrwa do niedzieli."),
    ("Zdrowie", "Szpitale rozszerzają program badań profilaktycznych", "Pacjenci mogą zapisać się przez internet."),
    ("Cyberbezpieczeństwo", "Oszuści podszywają się pod firmy kurierskie", "Eksperci przestrzegają przed fałszywymi SMS-ami."),
    ("Kultura", "Krakowski festiwal filmowy ogłasza program", "Widzowie zobaczą debiuty młodych twórców."),
    ("Transport", "Nowy rozkład jazdy pociągów wchodzi w życie", "Przybędzie połączeń regionalnych."),
    ("Edukacja", "Szkoły wprowadzają zajęcia z programowania", "Nauczyciele przygotowali materiały dla uczniów."),
    ("Obronność", "Wojsko rozpoczyna ćwiczenia nad Bałtykiem", "W manewrach wezmą udział żołnierze NATO."),
    ("Energia", "Elektrownie wiatrowe dostarczyły rekordową ilość energii", "Rachunki za prąd mogą spaść."),
    ("Prawo", "Sąd ogłosił wyrok w sprawie praw konsumentów", "Stronom przysługuje odwołanie."),
    ("Wypadki", "Pożar hali magazynowej opanowany", "Strażacy zakończyli akcję po kilku godzinach."),
]


def demo():
    rng = Random(42)
    now = int(time() // 300) * 300
    result = []
    size = len(STORIES)
    weights = [28, 20, 15, 11, 9] + [4] * (size - 5)
    for i in range(720):
        n = i if i < size else rng.choices(range(size), weights=weights)[0]
        topic, title, summary = STORIES[n]
        if i >= size:
            title = f"{title} · relacja {i // size}"
            summary = rng.choice(["Rekord i wzrost. ", "Ryzyko strat. ", "Komentarz. "]) + summary
        age = i * 120 + 60 if i < size else rng.randrange(size * 120, 86400 if i < 320 else 604800)
        item = analyze(dict(title=title, summary=summary, url="", ts=now - age,
                            source=list(FEEDS)[i % len(FEEDS)]), primary=topic)
        result.append(dict(item, id=f"demo-{i}"))
    return sorted(result, key=lambda x: -x["ts"])


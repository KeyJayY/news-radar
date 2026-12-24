"""Seed an isolated SQLite database for Playwright. Excluded from the app image."""
import os
from random import Random
from tempfile import TemporaryDirectory
from time import time

import uvicorn

from api.analysis import FEEDS
from api.store import LocalStore

STORIES = [
    ("Polskie uczelnie łączą siły w pracach nad nowym modelem AI", "Zespoły z pięciu miast udostępnią wspólną bazę danych do trenowania modeli AI."),
    ("Nowy procesor do laptopów zużywa o połowę mniej energii", "Pierwsze testy pokazują wzrost wydajności i dłuższy czas pracy na baterii."),
    ("Rada Polityki Pieniężnej pozostawiła stopy procentowe bez zmian", "Analitycy komentują perspektywy dla rynku kredytowego i kursu złotego."),
    ("Astronomowie odkryli planetę podobną do Ziemi", "Nowy teleskop pozwolił zbadać skład atmosfery odległej planety."),
    ("Ostrzeżenie przed gwałtownymi burzami na południu kraju", "Silny wiatr i opady mogą utrudnić ruch na drogach."),
    ("Premierzy państw UE spotkają się w Brukseli", "W agendzie znalazły się zmiany w polityce transportowej."),
    ("Polska reprezentacja awansowała do finału mistrzostw Europy", "Decydujący mecz odbędzie się w niedzielę."),
    ("Sejm debatował nad ustawą o transporcie publicznym", "Projekt zakłada dodatkowe połączenia między miastami."),
    ("Mieszkańcy wybierają nazwę dla nowego parku", "Głosowanie potrwa do niedzieli."),
    ("Szpitale rozszerzają program badań profilaktycznych", "Pacjenci mogą zapisać się przez internet."),
    ("Oszuści podszywają się pod firmy kurierskie", "Eksperci przestrzegają przed fałszywymi SMS-ami."),
    ("Krakowski festiwal filmowy ogłasza program", "Widzowie zobaczą debiuty młodych twórców."),
    ("Nowy rozkład jazdy pociągów wchodzi w życie", "Przybędzie połączeń regionalnych."),
    ("Szkoły wprowadzają zajęcia z programowania", "Nauczyciele przygotowali materiały dla uczniów."),
    ("Wojsko rozpoczyna ćwiczenia nad Bałtykiem", "W manewrach wezmą udział żołnierze NATO."),
    ("Elektrownie wiatrowe dostarczyły rekordową ilość energii", "Rachunki za prąd mogą spaść."),
    ("Sąd ogłosił wyrok w sprawie praw konsumentów", "Stronom przysługuje odwołanie."),
    ("Pożar hali magazynowej opanowany", "Strażacy zakończyli akcję po kilku godzinach."),
]


def articles():
    rng = Random(42)
    now = int(time())
    size = len(STORIES)
    weights = [28, 20, 15, 11, 9] + [4] * (size - 5)
    for i in range(720):
        n = i if i < size else rng.choices(range(size), weights=weights)[0]
        title, summary = STORIES[n]
        if i >= size:
            title = f"{title} · relacja {i // size}"
            summary = rng.choice(["Rekord i wzrost. ", "Ryzyko strat. ", "Komentarz. "]) + summary
        age = i * 120 + 60 if i < size else rng.randrange(size * 120, 86400 if i < 320 else 603000)
        yield dict(title=title, summary=summary, url=f"https://example.org/{i}",
                   ts=now - age, source=list(FEEDS)[i % len(FEEDS)])


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        os.environ["RADAR_DB"] = os.path.join(folder, "e2e.sqlite")
        os.environ.pop("RADAR_PROJECT", None)
        os.environ["AUTO_IMPORT"] = "0"
        store = LocalStore(os.environ["RADAR_DB"])
        store.submit(list(articles()))
        uvicorn.run("api.main:app", port=18764)

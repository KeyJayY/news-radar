# News Radar — architektura systemu

News Radar zbiera artykuły z polskich kanałów RSS i Atom. Pokazuje, o czym piszą media i jak zmienia się liczba publikacji w czasie. Na przykład po ogłoszeniu decyzji o stopach procentowych czytelnik może odszukać artykuły o kredytach i porównać nagłówki kilku redakcji.

| Pytanie | Widok |
| --- | --- |
| Kto korzysta z aplikacji i kto dostarcza dane? | [C1 · Kontekst](#c1) |
| Które części systemu komunikują się przez sieć? | [C2 · Kontenery](#c2) |
| Co robi API, a co proces analizy? | [C3 · Komponenty](#c3) |
| Jak kod zapisuje i odczytuje wyniki? | [C4 · Kod](#c4) |
| Kiedy artykuł pojawi się na ekranie? | [Przebieg importu](#import) |
| Jak uruchamiamy aplikację na GCP? | [Wdrożenie](#wdrozenie) |

<a id="c1"></a>
## C1 · Kontekst systemu

```mermaid
flowchart LR
    reader(["Czytelnik<br/>Osoba"]) -->|"Wyszukuje i obserwuje tematy"| radar["News Radar<br/>System analizy wiadomości"]
    radar -->|"Pobiera nagłówki, opisy i adresy publikacji"| media["Portale informacyjne<br/>Zewnętrzne systemy redakcyjne"]
    reader -->|"Otwiera pełny artykuł"| media
    operator(["Operator projektu<br/>Osoba"]) -->|"Uruchamia środowisko i kończy pokaz"| radar
    classDef person fill:#183b59,color:#fff,stroke:#183b59
    classDef service fill:#116e61,color:#fff,stroke:#116e61
    classDef external fill:#465468,color:#fff,stroke:#465468
    class reader,operator person
    class radar service
    class media external
```

W czasie prezentacji obie role może pełnić ta sama osoba. W trybie demonstracyjnym aplikacja pokazuje fikcyjne wiadomości. W tym trybie nagłówek nie prowadzi do prawdziwego artykułu.

<a id="c2"></a>
## C2 · Kontenery

W modelu C4 kontener oznacza aplikację lub magazyn danych. Klient React działa w przeglądarce, choć jego pliki dostarcza ten sam serwer, który obsługuje API.

```mermaid
flowchart TB
    user(["Czytelnik"])
    feeds["Portale informacyjne"]
    subgraph system["News Radar"]
        ui["Aplikacja w przeglądarce<br/>React i TypeScript<br/>Filtry, wykresy i lista artykułów"]
        prefs[("localStorage<br/>Obserwowane hasła i zakładki")]
        timer["Cloud Scheduler<br/>Harmonogram importu"]
        api["API i kolektor<br/>FastAPI na Cloud Run<br/>Udostępnia interfejs i pobiera publikacje"]
        queue["Pub/Sub · news<br/>Temat z subskrypcją push"]
        worker["Proces analizy<br/>FastAPI na Cloud Run<br/>Wyznacza temat i sentyment"]
        db[("Firestore · articles<br/>Artykuły i wyniki analizy")]
        bq[("BigQuery · radar.events<br/>Dane do raportu źródeł")]
        ui <-->|"Odczyt i zapis ustawień"| prefs
        ui -->|"HTTPS · JSON"| api
        timer -->|"Co 15 min · HTTPS z OIDC"| api
        api -->|"Publikuje partie do 25 wpisów"| queue
        queue -->|"Push HTTPS z OIDC"| worker
        worker -->|"Zapis dokumentów"| db
        worker -->|"Dopisanie wierszy"| bq
        api -->|"Pobranie listy"| db
        api -->|"Raport na żądanie · SQL"| bq
    end
    user -->|"Korzysta z panelu"| ui
    api -->|"HTTPS · RSS lub Atom"| feeds
```

### Dwa widoki tych samych publikacji

- **Panel** korzysta z maksymalnie 1500 najnowszych artykułów z ostatnich siedmiu dni. Wykresy przeliczają się po zmianie zakresu czasowego. Wyszukiwanie i filtry dotyczą listy publikacji.
- **Raport źródeł** obejmuje cały tydzień i liczy unikalne identyfikatory artykułów każdego wydawcy. BigQuery otrzymuje jedynie identyfikator, źródło i czas publikacji. Pojedyncze zapytanie ma limit rozliczanych danych 20 MiB.
- **Różnice** mogą wynikać z limitu listy, filtrów użytkownika lub opóźnienia między zapisami do obu baz. Dla 2000 unikalnych artykułów tygodniowo raport uwzględni wszystkie 2000, a wykresy w panelu najwyżej 1500.

<a id="c3"></a>
## C3 · Komponenty backendu

```mermaid
flowchart TB
    web["Aplikacja React"]
    scheduler["Cloud Scheduler"]
    feeds["Portale RSS i Atom"]
    subgraph api["Cloud Run · API"]
        read["Obsługa odczytu<br/>GET /api/news i GET /api/report"]
        demo["Generator demo<br/>Fikcyjne publikacje"]
        collector["Kolektor<br/>POST /api/collect"]
        parser["Czytnik kanałów<br/>httpx i feedparser"]
        adapter["Adapter danych API<br/>Odczyt i publikacja partii"]
        read -->|"Tryb demo"| demo
        read -->|"Dane rzeczywiste"| adapter
        collector -->|"Zleca pobranie"| parser
        collector -->|"Przekazuje nowe wpisy"| adapter
    end
    topic["Pub/Sub · news"]
    subgraph worker["Cloud Run · proces analizy"]
        push["Odbiorca push<br/>POST /api/push"]
        sink["Adapter zapisu<br/>CloudStore.persist"]
        analyzer["Analizator<br/>Reguły słownikowe"]
        push -->|"Przekazuje zdekodowaną partię"| sink
        sink -->|"Wywołuje analyze dla każdego wpisu"| analyzer
    end
    db[("Firestore")]
    bq[("BigQuery")]
    web --> read
    web -->|"Ręczne odświeżenie"| collector
    scheduler --> collector
    parser -->|"HTTPS GET"| feeds
    adapter -->|"Publikuje"| topic
    topic --> push
    adapter -->|"Odczyt"| db
    adapter -->|"Agregacja"| bq
    sink -->|"Zapis dokumentów"| db
    sink -->|"Zapis zdarzeń"| bq
```

[Obsługa żądań](../api/main.py) koordynuje pracę komponentów. [Czytnik i analizator](../api/analysis.py) oczyszczają tytuł i opis z HTML, usuwają parametry śledzące z adresu i przypisują kategorię. Trafienie słowa w tytule daje więcej punktów niż w opisie. Przy braku dopasowań artykuł trafia do kategorii „Kraj”.

Kolektor pobiera kanały równolegle. Pomija niedostępne źródła i zgłasza ich nazwy w odpowiedzi. Jeśli wszystkie zawiodą, API zwraca HTTP 503. Blokada procesu chroni przed równoczesnymi importami na jednej instancji, a minimalny odstęp między próbami wynosi minutę.

Sentyment to znak różnicy liczby dopasowań pozytywnych i negatywnych. Wynik może wynosić −1, 0 lub 1. Algorytm nie rozpoznaje ironii i negacji. Na przykład w zdaniu „Nie doszło do awarii” słowo „awarii” może obniżyć ocenę.

<a id="c4"></a>
## C4 · Kod warstwy danych

Poniższy diagram pokazuje publiczne operacje w [api/store.py](../api/store.py) oraz ich zależności. Funkcja `open_store()` wybiera implementację na podstawie zmiennej `RADAR_PROJECT`. Oba adaptery obsługują ten sam zestaw operacji API dzięki zgodnym nazwom i sygnaturom metod.

```mermaid
classDiagram
    class StoreModule {
        <<module>>
        open_store()
    }
    class LocalStore {
        +connect()
        +recent() list
        +submit(items) int
        +report() dict
    }
    class CloudStore {
        +recent() list
        +submit(items) int
        +persist(items)
        +report() dict
        +post(url, data) dict
    }
    class AnalysisModule {
        <<module>>
        analyze(item) dict
    }
    class SQLite {
        <<storage>>
    }
    class Firestore {
        <<storage>>
    }
    class PubSub {
        <<messaging>>
    }
    class BigQuery {
        <<storage>>
    }
    StoreModule ..> LocalStore : tworzy lokalnie
    StoreModule ..> CloudStore : tworzy na GCP
    LocalStore ..> AnalysisModule : submit
    LocalStore --> SQLite : article
    CloudStore ..> AnalysisModule : persist
    CloudStore --> PubSub : submit
    CloudStore --> Firestore : recent i persist
    CloudStore --> BigQuery : report i persist
```

| Operacja | Lokalnie | GCP |
| --- | --- | --- |
| `submit(items)` | Analizuje wpisy i zwraca liczbę nowych wierszy SQLite. | Publikuje partie i zwraca liczbę przekazanych wpisów. |
| `persist(items)` | Analiza i zapis odbywają się wewnątrz `submit`. | Odbiorca Pub/Sub analizuje partię i zapisuje wyniki. |
| `recent()` | Czyta tabelę `article`. | Czyta kolekcję `articles`. |
| `report()` | Zlicza artykuły w SQLite według źródła. | Uruchamia zapytanie z `COUNT(DISTINCT article_id)`. |

<a id="import"></a>
## Widok dynamiczny · Przebieg importu

```mermaid
sequenceDiagram
    autonumber
    participant S as Scheduler
    participant A as API
    participant R as Portale
    participant P as Pub/Sub
    participant W as Proces analizy
    participant F as Firestore
    participant B as BigQuery
    participant U as Panel
    S->>A: POST /api/collect
    A->>R: Pobierz kanały
    R-->>A: RSS lub Atom
    A->>F: Pobierz ostatnio widziane adresy
    F-->>A: Lista artykułów
    opt Są nowe wpisy
        A->>P: Opublikuj partie artykułów
        P-->>A: Potwierdzenie publikacji
    end
    A-->>S: Wynik pobierania
    loop Dla każdej opublikowanej partii
        P->>W: POST /api/push
        W->>W: Oblicz identyfikator, temat i sentyment
        W->>F: Zapisz dokumenty według identyfikatora
        W->>B: Dopisz dane do raportu
        alt Oba zapisy zakończone
            W-->>P: HTTP 2xx
        else Błąd zapisu
            W-->>P: Odpowiedź błędu
            P->>W: Dostarcz partię ponownie
        end
    end
    U->>A: GET /api/news
    A->>F: Odczytaj najnowsze artykuły
    F-->>A: Dokumenty
    A-->>U: JSON z wynikami analizy
```

**Kiedy widać wynik?** Przyjęcie partii przez Pub/Sub kończy etap publikacji. Artykuł będzie widoczny po zapisie do Firestore i odświeżeniu panelu. Obie operacje mogą się zakończyć jeszcze przed odpowiedzią kolektora albo później.

**Co w razie powtórki?** Dokument Firestore otrzymuje identyfikator wyliczony z oczyszczonego URL. Ponowienie zapisu aktualizuje ten sam dokument. BigQuery może przechowywać wiele wierszy dla tego samego zdarzenia, dlatego raport zlicza osobne identyfikatory. Różne adresy prowadzące do relacji o tym samym wydarzeniu pozostają osobnymi publikacjami.

<a id="wdrozenie"></a>
## Widok wdrożenia · Tymczasowy projekt GCP

```mermaid
flowchart TB
    subgraph computer["Komputer operatora"]
        browser["Przeglądarka"]
        proxy["Lokalne proxy gcloud"]
        tf["Terraform i skrypty Make"]
        browser -->|"HTTP localhost"| proxy
    end
    subgraph project["Projekt Google Cloud utworzony na potrzeby pokazu"]
        subgraph build["Budowanie obrazu"]
            staging[("Cloud Storage<br/>Pliki do budowy")]
            builder["Cloud Build"]
            registry[("Artifact Registry<br/>Obraz aplikacji")]
            builder -->|"Pobiera kod"| staging
            builder -->|"Publikuje obraz"| registry
        end
        subgraph runtime["Środowisko aplikacji"]
            api["Cloud Run · API<br/>Prywatny dostęp"]
            worker["Cloud Run · proces analizy<br/>Prywatny dostęp"]
            scheduler["Cloud Scheduler"]
            queue["Pub/Sub"]
            firestore[("Firestore")]
            bigquery[("BigQuery")]
            scheduler -->|"OIDC"| api
            api -->|"Publikacja"| queue
            queue -->|"OIDC"| worker
            api -->|"Odczyt"| firestore
            api -->|"Odczyt"| bigquery
            worker -->|"Zapis"| firestore
            worker -->|"Zapis"| bigquery
        end
        registry -.->|"Ten sam obraz"| api
        registry -.->|"Ten sam obraz"| worker
    end
    tf -->|"Przesyła źródła"| staging
    tf -->|"Zleca budowę"| builder
    tf -.->|"Tworzy i usuwa zasoby"| runtime
    proxy -->|"HTTPS z tożsamością operatora"| api
```

- **Lokalnie** polecenie `make dev` uruchamia aplikację z SQLite. Generator z [api/demo.py](../api/demo.py) przygotowuje przykładowe dane w pamięci, oddzielnie od zaimportowanych wiadomości.
- **W chmurze** każda usługa Cloud Run może zejść do zera instancji. Harmonogram nadal wywołuje API co 15 minut. Dostęp do panelu przez `make proxy` wymaga konta z uprawnieniami do wywołania usługi.
- **Retencja** wynosi siedem dni dla artykułów w Firestore i osiem dni dla partycji w BigQuery. Filtr czasu publikacji ogranicza wyniki do tygodnia, nawet jeśli usunięcie dokumentu przez TTL jeszcze się nie zakończyło.
- **Po pokazie** `make down` usuwa środowisko wraz z danymi w chmurze. Stan Terraform jest konieczny do prawidłowego usunięcia zasobów. Przeglądarka zachowuje lokalne ustawienia dla danego adresu aplikacji.

Konfiguracja infrastruktury znajduje się w katalogu [infra](../infra/). Testy [analizy](../tests/test_analysis.py), [adapterów danych](../tests/test_store.py) i [trybu demo](../tests/test_demo.py) działają bez połączenia z Google Cloud.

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
    reader(["Reader<br/>Person"]) -->|"Searches for and follows topics"| radar["News Radar<br/>News analysis system"]
    radar -->|"Fetches headlines, summaries and links"| media["News publishers<br/>External systems"]
    reader -->|"Opens the original article"| media
    operator(["Project operator<br/>Person"]) -->|"Starts and shuts down the demo"| radar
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
    user(["Reader"])
    feeds["News publishers"]
    subgraph system["News Radar"]
        ui["Web application<br/>React and TypeScript<br/>Filters, charts and news feed"]
        prefs[("localStorage<br/>Watchlist and bookmarks")]
        timer["Cloud Scheduler<br/>Import schedule"]
        api["API and feed collector<br/>FastAPI on Cloud Run<br/>Serves the UI and fetches articles"]
        queue["Pub/Sub · news<br/>Topic with a push subscription"]
        worker["Analysis worker<br/>FastAPI on Cloud Run<br/>Classifies topics and sentiment"]
        db[("Firestore · articles<br/>Articles and analysis results")]
        bq[("BigQuery · radar.events<br/>Source report data")]
        ui <-->|"Reads and saves preferences"| prefs
        ui -->|"HTTPS · JSON"| api
        timer -->|"Every 15 min · HTTPS with OIDC"| api
        api -->|"Publishes up to 25 articles per batch"| queue
        queue -->|"HTTPS push with OIDC"| worker
        worker -->|"Writes documents"| db
        worker -->|"Appends rows"| bq
        api -->|"Reads articles"| db
        api -->|"On-demand report · SQL"| bq
    end
    user -->|"Uses the dashboard"| ui
    api -->|"HTTPS · RSS or Atom"| feeds
```

### Dwa widoki tych samych publikacji

- **Panel** korzysta z maksymalnie 1500 najnowszych artykułów z ostatnich siedmiu dni. Wykresy przeliczają się po zmianie zakresu czasowego. Wyszukiwanie i filtry dotyczą listy publikacji.
- **Raport źródeł** obejmuje cały tydzień i liczy unikalne identyfikatory artykułów każdego wydawcy. BigQuery otrzymuje jedynie identyfikator, źródło i czas publikacji. Pojedyncze zapytanie ma limit rozliczanych danych 20 MiB.
- **Różnice** mogą wynikać z limitu listy, filtrów użytkownika lub opóźnienia między zapisami do obu baz. Dla 2000 unikalnych artykułów tygodniowo raport uwzględni wszystkie 2000, a wykresy w panelu najwyżej 1500.

<a id="c3"></a>
## C3 · Komponenty backendu

```mermaid
flowchart TB
    web["React application"]
    scheduler["Cloud Scheduler"]
    feeds["RSS and Atom feeds"]
    subgraph api["Cloud Run · API"]
        read["Query handlers<br/>GET /api/news and GET /api/report"]
        demo["Demo data generator<br/>Synthetic articles"]
        collector["Feed collector<br/>POST /api/collect"]
        parser["Feed parser<br/>httpx and feedparser"]
        adapter["API data adapter<br/>Reads data and publishes batches"]
        read -->|"Demo mode"| demo
        read -->|"Live data"| adapter
        collector -->|"Requests feeds"| parser
        collector -->|"Passes new articles"| adapter
    end
    topic["Pub/Sub · news"]
    subgraph worker["Cloud Run · Analysis worker"]
        push["Push handler<br/>POST /api/push"]
        sink["Storage adapter<br/>CloudStore.persist"]
        analyzer["Article analyzer<br/>Keyword rules"]
        push -->|"Passes the decoded batch"| sink
        sink -->|"Calls analyze for each article"| analyzer
    end
    db[("Firestore")]
    bq[("BigQuery")]
    web --> read
    web -->|"Manual refresh"| collector
    scheduler --> collector
    parser -->|"HTTPS GET"| feeds
    adapter -->|"Publishes"| topic
    topic --> push
    adapter -->|"Reads"| db
    adapter -->|"Aggregates"| bq
    sink -->|"Writes documents"| db
    sink -->|"Writes events"| bq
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
    StoreModule ..> LocalStore : creates locally
    StoreModule ..> CloudStore : creates on GCP
    LocalStore ..> AnalysisModule : submit
    LocalStore --> SQLite : article
    CloudStore ..> AnalysisModule : persist
    CloudStore --> PubSub : submit
    CloudStore --> Firestore : recent and persist
    CloudStore --> BigQuery : report and persist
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
    participant S as Cloud Scheduler
    participant A as API
    participant R as Publishers
    participant P as Pub/Sub
    participant W as Analysis worker
    participant F as Firestore
    participant B as BigQuery
    participant U as Dashboard
    S->>A: POST /api/collect
    A->>R: Fetch feeds
    R-->>A: RSS or Atom
    A->>F: Request recently seen URLs
    F-->>A: Recent articles
    opt New articles found
        A->>P: Publish article batches
        P-->>A: Acknowledge publication
    end
    A-->>S: Import result
    loop For each published batch
        P->>W: POST /api/push
        W->>W: Generate ID and classify topic and sentiment
        W->>F: Write documents by ID
        W->>B: Append rows for the source report
        alt Both writes succeed
            W-->>P: HTTP 2xx
        else A write fails
            W-->>P: Error response
            P->>W: Redeliver batch
        end
    end
    U->>A: GET /api/news
    A->>F: Fetch latest articles
    F-->>A: Article documents
    A-->>U: Analysis results as JSON
```

**Kiedy widać wynik?** Przyjęcie partii przez Pub/Sub kończy etap publikacji. Artykuł będzie widoczny po zapisie do Firestore i odświeżeniu panelu. Obie operacje mogą się zakończyć jeszcze przed odpowiedzią kolektora albo później.

**Co w razie powtórki?** Dokument Firestore otrzymuje identyfikator wyliczony z oczyszczonego URL. Ponowienie zapisu aktualizuje ten sam dokument. BigQuery może przechowywać wiele wierszy dla tego samego zdarzenia, dlatego raport zlicza osobne identyfikatory. Różne adresy prowadzące do relacji o tym samym wydarzeniu pozostają osobnymi publikacjami.

<a id="wdrozenie"></a>
## Widok wdrożenia · Tymczasowy projekt GCP

```mermaid
flowchart TB
    subgraph computer["Operator workstation"]
        browser["Browser"]
        proxy["Local gcloud proxy"]
        tf["Terraform and Make"]
        browser -->|"HTTP over localhost"| proxy
    end
    subgraph project["Temporary Google Cloud project"]
        subgraph build["Image build"]
            staging[("Cloud Storage<br/>Source archive")]
            builder["Cloud Build"]
            registry[("Artifact Registry<br/>Application image")]
            builder -->|"Fetches source"| staging
            builder -->|"Pushes image"| registry
        end
        subgraph runtime["Application runtime"]
            api["Cloud Run · API<br/>Private access"]
            worker["Cloud Run · Analysis worker<br/>Private access"]
            scheduler["Cloud Scheduler"]
            queue["Pub/Sub"]
            firestore[("Firestore")]
            bigquery[("BigQuery")]
            scheduler -->|"OIDC"| api
            api -->|"Publishes"| queue
            queue -->|"OIDC"| worker
            api -->|"Reads"| firestore
            api -->|"Reads"| bigquery
            worker -->|"Writes"| firestore
            worker -->|"Writes"| bigquery
        end
        registry -.->|"Shared image"| api
        registry -.->|"Shared image"| worker
    end
    tf -->|"Uploads source"| staging
    tf -->|"Starts build"| builder
    tf -.->|"Creates and destroys resources"| runtime
    proxy -->|"HTTPS with operator credentials"| api
```

- **Lokalnie** polecenie `make dev` uruchamia aplikację z SQLite. Generator z [api/demo.py](../api/demo.py) przygotowuje przykładowe dane w pamięci, oddzielnie od zaimportowanych wiadomości.
- **W chmurze** każda usługa Cloud Run może zejść do zera instancji. Harmonogram nadal wywołuje API co 15 minut. Dostęp do panelu przez `make proxy` wymaga konta z uprawnieniami do wywołania usługi.
- **Retencja** wynosi siedem dni dla artykułów w Firestore i osiem dni dla partycji w BigQuery. Filtr czasu publikacji ogranicza wyniki do tygodnia, nawet jeśli usunięcie dokumentu przez TTL jeszcze się nie zakończyło.
- **Po pokazie** `make down` usuwa środowisko wraz z danymi w chmurze. Stan Terraform jest konieczny do prawidłowego usunięcia zasobów. Przeglądarka zachowuje lokalne ustawienia dla danego adresu aplikacji.

Konfiguracja infrastruktury znajduje się w katalogu [infra](../infra/). Testy [analizy](../tests/test_analysis.py), [adapterów danych](../tests/test_store.py) i [trybu demo](../tests/test_demo.py) działają bez połączenia z Google Cloud.

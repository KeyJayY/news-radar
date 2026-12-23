# News Radar na zaliczeniu

## Przygotowanie

Uruchom `make up` z wyprzedzeniem. Wykonaj `make cloud-test` przynajmniej raz przed zajęciami. [Pierwszy start harmonogramu w regionie](https://docs.cloud.google.com/scheduler/docs/schedule-run-cron-job) może zająć do pięciu minut. Między wywołaniami importu zachowaj co najmniej minutę odstępu. Tworzenie projektu, aktywacja API, budowa obrazu i przydzielanie uprawnień zajmują kilka minut. Przygotuj dwie karty z panelem po `make proxy`, [Live](http://127.0.0.1:8081/) i [Demo](http://127.0.0.1:8081/?demo=true). W konsoli Google Cloud wybierz projekt z `make status`. Trzymaj pod ręką [diagram kontenerów](architektura.md#c2).

## Plan na pięć minut

| Czas | Co pokazać | O czym powiedzieć |
| --- | --- | --- |
| 0:00–0:40 | Tryb Demo, wykres tygodniowy i ranking zmian | Z jednego panelu można przejść od zjawiska do artykułów. Dane demonstracyjne są syntetyczne. |
| 0:40–1:25 | Temat, filtr redakcji, szczegóły wpisu, zakładka i obserwowanie frazy „uczelnie” | Źródła dotyczą często tych samych wydarzeń. Ranking dopasowań korzysta ze wspólnych słów. Reguły sentymentu nie rozumieją ironii. |
| 1:25–2:10 | Widok C2 i diagram sekwencji | Cloud Scheduler wywołuje API co 15 minut. Kolektor wysyła partie do Pub/Sub. Prywatny proces wykonawczy zapisuje dane w Firestore i BigQuery. |
| 2:10–3:20 | `make cloud-test`, logi usług news-api i news-worker w Cloud Run oraz karta Live | Wywołujemy rzeczywisty harmonogram. Pokazujemy liczbę dokumentów i wynik zapytania. Po imporcie odświeżamy stronę. Ponowne pobranie tego samego adresu nie powinno dodać drugiej kopii. |
| 3:20–4:20 | „Pobierz raport źródeł”, źródło oryginalnego artykułu i szczegóły wykresu | Panel potrzebuje szybkiego odczytu dokumentów, raport agreguje cały tydzień. Zakresy listy i raportu mogą się różnić. |
| 4:20–5:00 | Konfiguracja Cloud Run w Terraform, a następnie `make down` | Każda usługa skaluje się do zera. Harmonogram nadal budzi aplikację. Usuwamy projekt po prezentacji i czekamy na zakończenie operacji. |

**Przed wyjściem** sprawdź wynik `terraform -chdir=infra state list`. Powinien być pusty. Usunięty projekt może być jeszcze widoczny jako oczekujący na ostateczne usunięcie.

## Pytania prowadzącego

- **Co przy awarii jednego portalu?** Pozostałe źródła działają niezależnie. API zwraca nazwy niedostępnych kanałów. Przy awarii wszystkich źródeł zwraca HTTP 503 i zachowuje ostatnie dane.
- **Co przy dwukrotnym dostarczeniu komunikatu?** Firestore nadpisuje dokument o stałym identyfikatorze. BigQuery może przechować drugi wiersz, więc raport liczy różne identyfikatory.
- **Co w razie awarii po zapisie do Firestore?** Proces zwraca błąd, Pub/Sub ponawia dostarczenie. Po upływie retencji wiadomości dane mogą się rozjechać. W wersji produkcyjnej przydałaby się kolejka błędów i proces uzgadniania obu baz.
- **Kto może korzystać z panelu?** W chmurze wymagane są uprawnienia wywołania usługi. Operator łączy się przez lokalne proxy. Harmonogram i Pub/Sub używają odrębnych tożsamości.
- **Co w razie braku internetu?** Po wcześniejszym `make setup` można pokazać [lokalny tryb Demo](http://127.0.0.1:8080/?demo=true) przez `make demo`. Wyniki testu GCP pokaż osobno.

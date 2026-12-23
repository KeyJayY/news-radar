# Weryfikacja News Radar

Test z 23 grudnia 2026 r. obejmował uruchomienie lokalne, wdrożenie w regionie europe-west1 oraz ponowną publikację w tym samym projekcie. Wyniki liczbowe dotyczą tej sesji. Zawartość RSS zmienia się w czasie.

## Testy powtarzalne

| Polecenie | Wynik | Zakres |
| --- | --- | --- |
| `make test` | 38/38 | Parser, klasyfikacja, SQLite, tryb demo, API, błędy źródeł, kontrakt Pub/Sub, atrapy Firestore i BigQuery |
| `make e2e` | 6/6 | Przeglądarka w widoku telefonu i komputera, wykres, dynamika, raport źródeł, czytnik, filtry, zapisane artykuły i obserwowane frazy |
| `terraform -chdir=infra validate` | poprawny | Składnia i schematy rzeczywistych dostawców |
| `terraform -chdir=infra test` | 2/2 | Przygotowanie projektu i plan usług na atrapach dostawców |
| `make cloud-test` | zaliczony | Kontrola anonimowego dostępu, odczyt z tożsamością operatora, import z harmonogramu i porównanie wyniku w dwóch bazach |

Lokalny kontener Linux AMD64 z limitem jednego CPU i 512 MiB pamięci pobrał 163 artykuły z ośmiu kanałów. Liczba wpisów w SQLite zgadzała się z sumą pozycji raportu. Oddzielny zestaw demo zawierał 720 wpisów.

## Przebieg w GCP

1. Terraform utworzył 42 zasoby w stanie, łącznie z identyfikatorem losowym, włączeniem API i uprawnieniami. Przy pierwszym tworzeniu Artifact Registry ponowienie po błędzie uprawnień powiodło się bez rozszerzania ról. Skrypt zawiera teraz jedną dodatkową próbę przy tym błędzie.
2. Pierwsze budowanie w Cloud Build trwało 52 s, drugie 49 s. Druga publikacja zaktualizowała obie usługi Cloud Run bez tworzenia nowego projektu.
3. Anonimowy odczyt panelu i listy wiadomości zwracał HTTP 403. Zalogowany operator otrzymywał HTTP 200. W Chrome sprawdzono widok Live, szczegóły wpisu i raport z BigQuery przez lokalny serwer proxy.
4. Cloud Scheduler wywołał kolektor. Pierwszy import dostarczył pięć partii przez Pub/Sub. Proces analizy potwierdził każdą odpowiedzią HTTP 200. Po pierwszych zapisach Firestore zawierało już 88 dokumentów, podczas gdy raport był jeszcze pusty. Test poczekał na zgodność obu wyników.
5. Pierwszy import dał 113 unikalnych artykułów w Firestore i 113 w BigQuery. Ponowne wywołanie harmonogramu potwierdziło te same liczby. Spośród ośmiu kanałów z chmury odpowiedziało prawidłowo sześć. Bankier i TVN24 zwracały błędy HTTP. Aplikacja pokazała komunikat i kontynuowała import z pozostałych portali.

| Źródło | Liczba artykułów w raporcie |
| --- | ---: |
| Interia | 25 |
| Polsat News | 25 |
| RMF24 | 25 |
| Spider's Web | 25 |
| Nauka w Polsce | 9 |
| Niebezpiecznik | 4 |
| **Razem** | **113** |

## Wyłączenie środowiska

Po teście `make down` zwróciło `Destroy complete! Resources: 42 destroyed.` Polecenie `terraform -chdir=infra state list` nie zwróciło żadnych zasobów. Google Cloud potwierdziło stan projektu `DELETE_REQUESTED` oraz `billingEnabled=false`. Samo usuwanie ustawień TTL w Firestore trwało 5 minut i 53 sekundy. Warto uwzględnić ten czas w planie pokazu.

## Odtwarzanie diagramów

[Plik do wyświetlenia offline](diagramy.html) powstaje na podstawie sześciu bloków Mermaid z [opisu architektury](architektura.md). Po zmianie diagramów uruchom poniższe polecenia z katalogu projektu. Wymagają zależności frontendowych i lokalnej instalacji Chrome.

```bash
npm install --prefix .local mermaid@11
node scripts/diagrams.cjs
```

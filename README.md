# News Radar

Jak zmienia się zainteresowanie tematem i jak opisują go różne redakcje? News Radar zbiera publikacje z ośmiu polskich kanałów RSS, porządkuje je tematycznie i pozwala porównać nagłówki kilku portali.

![Panel News Radar w trybie demonstracyjnym](docs/panel.png)

[Architektura C4 i graf wdrożenia](docs/architektura.md) · [Scenariusz zaliczenia](docs/pokaz.md) · [Wyniki testów](docs/testy.md) · [Infrastruktura Terraform](infra/)

Do prezentacji bez internetu otwórz lokalnie [diagramy.html](docs/diagramy.html). Strzałki w lewo i w prawo przełączają widoki. Plik zawiera wszystkie sześć diagramów w formacie wektorowym.

## Szybki start lokalny

Potrzebujesz Pythona 3.13, Node.js 24 lub 25 z npm oraz Make. Polecenia wykonuj w głównym katalogu repozytorium.

```bash
make setup
make dev
```

Otwórz [panel](http://127.0.0.1:8080/) lub [tryb demo](http://127.0.0.1:8080/?demo=true). Przy pierwszym starcie pobranie RSS zajmuje kilka sekund. Dane zapisują się w lokalnym pliku SQLite. Serwer odświeża kanały co kwadrans, przeglądarka odpytuje API co 90 sekund. Zatrzymaj serwer przez Ctrl+C.

- `make demo` uruchamia serwer bez automatycznych importów. Wybierz zakładkę **Demo**. 720 fikcyjnych wpisów powstaje w pamięci, bez zapisu do baz. Ten tryb działa bez internetu po pobraniu zależności.
- `make import` wykonuje jednorazowy lokalny import. Lista źródeł i reguły klasyfikacji są w [api/analysis.py](api/analysis.py).
- `make dev PORT=8090` wybiera inny port.
- Do pracy nad interfejsem uruchom dodatkowo `cd web && npm run dev`. Serwer Vite przekazuje zapytania API na port 8080.

### Funkcje

| Widok | Co można sprawdzić |
| --- | --- |
| Przegląd | Liczbę publikacji w ciągu 6 lub 24 godzin albo 7 dni. Kliknij serię, aby ją ukryć. Najedź na wykres lub użyj strzałek. |
| Popularne tematy | Przełącz „Publikacje” na „Zmiana”. Dla okresu 24 godzin wynik +8 oznacza osiem artykułów więcej w ostatnich 12 godzinach niż w poprzednich 12. Kliknięcie tematu otwiera listę. |
| Wiadomości | Wyszukiwanie i filtrowanie po źródle, temacie i sentymencie. Kliknij nagłówek, aby porównać podobne publikacje i otworzyć oryginał. |
| Obserwowane i Zapisane | Dodawanie słów kluczowych i zakładek. Przeglądarka zachowuje je w localStorage dla danego adresu. |
| Raport źródeł | Zestawienie ostatnich siedmiu dni z SQLite lokalnie lub BigQuery w GCP. |

Sentyment jest szacunkiem opartym na słowniku. Ten sam link po odrzuceniu parametrów śledzących ma stały identyfikator. Podobieństwo nagłówków opiera się na wspólnych słowach i bywa niedokładne. Lista obejmuje maksymalnie 1500 najnowszych publikacji z siedmiu dni. Pojedynczy import pobiera do 25 wpisów na kanał. Pierwsze uruchomienie nie odtwarza całej historii portali.

## Wdrożenie na Google Cloud

Terraform tworzy odrębny projekt z losowym sufiksem. Potrzebujesz Terraform 1.7+, Google Cloud CLI z komponentem `cloud-run-proxy`, dostępu do tworzenia i usuwania projektów oraz możliwości powiązania projektu z wybranym kontem rozliczeniowym. Skrypt korzysta z osobnego profilu CLI w `.local/gcloud`. Wykrywa też instalację w `.local/google-cloud-sdk`. Do budowania obrazu w chmurze służy Cloud Build. Jeśli brakuje komponentu proxy, zainstaluj go poleceniem `gcloud components install cloud-run-proxy` w swojej instalacji CLI.

1. Skopiuj `.env.example` do `.env` przy pierwszym uruchomieniu. Podaj własny adres, identyfikator konta rozliczeniowego i opcjonalnie numer organizacji. Sprawdź saldo i termin ważności w **Płatności → Środki**.
2. Uruchom `make login` i wybierz to samo konto w przeglądarce. `make plan` pokaże pierwszy etap zmian.
3. Uruchom `make up`. Terraform przygotuje projekt z API i repozytorium obrazów. Cloud Build zbuduje obraz, po czym Terraform wdroży dwie usługi Cloud Run, subskrypcję i harmonogram.
4. Uruchom `make cloud-test`. Skrypt sprawdza blokadę dostępu anonimowego, wywołuje zadanie Cloud Scheduler i sprawdza odczyt danych z Firestore i BigQuery.
5. Uruchom `make proxy` i otwórz [prywatny panel](http://127.0.0.1:8081/). Po pokazie zatrzymaj proxy przez Ctrl+C.
6. **Uruchom `make down`.** Polecenie automatycznie zatwierdza usunięcie projektu wraz z danymi. Operacja może potrwać kilka minut, ponieważ Firestore usuwa ustawienia TTL asynchronicznie. Po zakończeniu `terraform -chdir=infra state list` powinno zwrócić pustą listę.

`make up` i `make down` wykonują zmiany bez dodatkowego pytania. Zachowaj lokalny stan w `infra/terraform.tfstate` i plik `.env` do końca usuwania. Jeśli budowanie lub wdrożenie się nie powiedzie, nadal wykonaj `make down` albo popraw błąd i ponów `make up` z tego samego katalogu. Zatrzymanie proxy pozostawia aktywny harmonogram. Nie umieszczaj w tym projekcie innych zasobów.

### Usługi i koszty

| Usługa | Zastosowanie i ograniczenie |
| --- | --- |
| Cloud Run | API z frontendem oraz proces analizy. Obie usługi wymagają IAM, każda ma 0–1 instancji, 1 CPU i 512 MiB pamięci. |
| Cloud Scheduler | Jeden import co 15 minut, uwierzytelniony przez OIDC. |
| Pub/Sub | Partie do 25 publikacji. Ponowienia po błędzie, retencja wiadomości przez godzinę. |
| Firestore | Dokumenty z datą wygaśnięcia po 7 dniach. TTL działa asynchronicznie. |
| BigQuery | Zliczanie unikalnych identyfikatorów. Partycje dzienne wygasają po 8 dniach. Limit 20 MiB na zapytanie. |
| Cloud Build i Artifact Registry | Budowanie obrazu do 10 minut. Reguła czyszczenia starszych obrazów zachowuje dwa najnowsze. |
| Cloud Storage | Prywatny bufor kodu dla Cloud Build. Obiekty wygasają po dniu, a usunięcie koszyka usuwa też zawartość. |

Ograniczenia zmniejszają koszty. Nie gwarantują maksymalnej kwoty rachunku. Rozliczenia mogą być widoczne z opóźnieniem. Przy pracy na kredycie studenckim uruchamiaj chmurę na czas testu i prezentacji. Dokumentacja Google obejmuje [cennik Cloud Run](https://cloud.google.com/run/pricing), [Cloud Build](https://cloud.google.com/build/pricing), [BigQuery](https://cloud.google.com/bigquery/pricing) i [zakres obsługiwanych limitów wydatków](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps).

## Testowanie

```bash
make test
make check
terraform -chdir=infra init
terraform -chdir=infra validate
terraform -chdir=infra test
```

`make check` wykonuje testy Pythona, kompilację TypeScript i testy Playwright w lokalnym Google Chrome. Testy Terraform korzystają z atrap dostawców. Żadne z tych poleceń nie wdraża zasobów. Interaktywna [dokumentacja API](http://127.0.0.1:8080/docs) działa po uruchomieniu lokalnego serwera.

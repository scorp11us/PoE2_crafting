# Audyt referencji PoE-Craft

## Zakres

Przejrzano lokalny rozpakowany pakiet `reference/PoE-Craft-main/PoE-Craft-main`, wybrane modele, importery, dane i dokumentację. Uruchomiono testy modeli Node. Pakiet ZIP nie zawiera historii Git, więc nie ustalono identyfikatora commita. Nie zmieniano kodu aplikacji ani referencji.

## 1. Stan projektu

W katalogu głównym znajduje się dokument kontekstowy oraz repozytorium Git. Brak lokalnej aplikacji bazowej opisanej w dokumencie jako archiwum `poe2-crafting-analyzer-foundation.zip`. Katalog referencji jest nieśledzony przez Git. Nie należy dodawać całego pakietu do repozytorium bez decyzji o sposobie jego przechowywania.

## 2. Architektura referencji

- `web/` zawiera samodzielny interfejs HTML/CSS i silnik JavaScript w `app.js`, z danymi JSON.
- `src/` i skrypty `build.py`, `build2.py` obsługują starszy wariant jednoplikowy.
- `engine/` zawiera niezależne kopie wybranych modeli kosztowych i testy Node.
- `scraper/` zawiera skrypty Python, zapisane strony HTML i przetworzone dane.
- `supabase/` oraz część `web/js/` dotyczą dodatkowych funkcji aplikacji. Nie są wymagane dla lokalnego silnika.

Interfejs i logika symulacji są silnie powiązane w `web/app.js`. Testowane moduły stanowią kopie części modeli, więc mogą się rozjechać z implementacją aplikacji.

## 3. Modele do wykorzystania

Warto wykorzystać koncepcje ważonego losowania, modelu kosztów oczekiwanych, symulacji Monte Carlo i graficznego opisu planu. Zalecany jest niezależny moduł obliczeniowy Python z jednym źródłem reguł przejść oraz testami. Nie przenosić całego interfejsu bezpośrednio.

## 4. Matematyka i testy

`cost_model.mjs` rozwiązuje liniowy plan z ponawianiem i restartami. `strict_model.mjs` modeluje utratę postępu przez spacer losowy, przy stałym przybliżeniu ryzyka utraty. Założenie może odbiegać od rzeczywistego stanu przedmiotu. Własny silnik powinien liczyć prawdopodobieństwa przejść na podstawie stanu i jawnie odróżniać dane potwierdzone od założeń.

Uruchomione testy `cost_test.mjs` zakończyły się wynikiem 16/16, a `strict_test.mjs` 9/9. Testy porównują wzory z symulacją tego samego modelu. Nie potwierdzają zgodności z aktualną wersją gry. Przed wykorzystaniem wyników należy sprawdzić granice wejść, w tym zakres prawdopodobieństw. Sumy zużycia zasobów nie są kosztem pieniężnym bez przeliczenia po cenach. Należy też jawnie uwzględniać koszt pierwszej bazy.

## 5. Import danych

`scraper/lib.py` odczytuje osadzony JSON z HTML i normalizuje tekst. `bases.py` parsuje karty baz, `classmap.py` przypisuje klasy, a `build_extras.py` agreguje dane dodatkowe. `build.py` pakuje dane dla interfejsu. Parsery zależą od struktury stron. Część brakujących wag zastępowana jest wagami równymi i oznaczana flagą `u`.

Zalecane są osobne etapy pozyskania, normalizacji i walidacji. Zapisywać źródło, datę, wersję, status wagi i wyniki walidacji. Dodać testy na zapisanych przykładach HTML. Nie uruchomiono ponownego importu ani pobierania danych.

## 6. Ryzyka

- Brak potwierdzenia aktualności danych i kompletności mechanik.
- Przybliżone wagi i założenia dotyczące losowania mogą zniekształcać wyniki.
- Dublowanie logiki w interfejsie i modułach testowych.
- Brak potwierdzenia zgodności wykorzystania danych i grafik z warunkami ich źródeł. Licencja MIT repozytorium nie rozstrzyga praw do wszystkich danych zewnętrznych. Przy adaptacji kodu zachować wymagane informacje licencyjne.
- Automatyczna wycena rynku wymaga osobnego sprawdzenia dostępnych, dozwolonych źródeł i metod dostępu.
- Lokalny `python` nie uruchomił się w tej sesji. Node działa. Nie przetestowano interfejsu ani pakowania Windows.

## 7. Architektura docelowa

Tauri 2 jako aplikacja Windows, React i TypeScript jako interfejs, Python i FastAPI jako lokalny silnik uruchamiany przez sidecar, SQLite jako lokalny magazyn. Moduły danych, reguł, symulacji, kosztów i rynku powinny być rozdzielone. Silnik nie powinien wymagać internetu do obliczeń na zapisanych danych.

## 8. Plan integracji z Tauri

1. Ustalić dostępność archiwum bazowego i zweryfikować jego zawartość.
2. Przygotować model danych SQLite oraz wersjonowane importy.
3. Zbudować i przetestować niezależny silnik Python.
4. Podłączyć API FastAPI i interfejs React.
5. Spakować backend jako sidecar Tauri i sprawdzić uruchamianie na Windows.
6. Zweryfikować instalator i działanie offline.

## 9. Kolejność prac do zatwierdzenia

Model danych i walidacja → import → model przedmiotu → reguły i prawdopodobieństwa → Monte Carlo → koszty i ryzyko → Advisor → dane rynkowe i wycena → integracja desktopowa i testy Windows.

## Wniosek

Referencja jest użyteczna jako źródło koncepcji i przykładów testowych. Przed adaptacją należy potwierdzić reguły i prawa do danych. Implementacja pozostaje wstrzymana do zatwierdzenia raportu.

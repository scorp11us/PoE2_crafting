# Exiled Exchange 2 i wycena w PoE2 Crafting Analyzer

Analiza z 21 grudnia 2026 r. obejmuje [wydanie v1.0.104](https://github.com/Kvan7/Exiled-Exchange-2/releases/tag/v1.0.104), commit `a025aebee21c7cda8076186806df482bba791204`. Sprawdziłem źródła i testy w repozytorium EE2 bez uruchamiania aplikacji, instalacji zależności ani wysyłania zapytań do rynku. Lokalny test dotyczył naszego programu w wersji `a03d7f3`.

## Decyzja

Warto rozwinąć dobór porównywalnych przedmiotów. EE2 pokazuje ceny wystawienia i pomaga zawęzić wyszukiwanie. Badana wersja nie dostarcza gotowego modelu cen sprzedaży rare ani udokumentowanego źródła ofert, które można podłączyć do naszej aplikacji. Pobieranie ofert sprzętu pozostaje osobną decyzją zależną od dostępu do danych.

## Od przedmiotu do ofert

| Etap | Zachowanie w badanej wersji | Znaczenie dla naszego programu |
|---|---|---|
| Odczyt | [Parser sekcji](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/parser/Parser.ts#L187-L223) rozdziela opis. [Właściwości broni](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/parser/Parser.ts#L1000-L1025) obejmują m.in. szybkość ataku i średnie obrażenia fizyczne. | Zachować właściwości widoczne na przedmiocie obok pojedynczych modów. |
| Dopasowanie | [Filtry przedmiotu](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/filters/create-item-filters.ts#L41-L159) zależą od kategorii i kontekstu ligi. [Filtry statystyk](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/filters/create-stat-filters.ts#L570-L605) uwzględniają kierunek poprawy wartości, np. krótszy czas przeładowania. | Oddzielić warunek „co najmniej tak dobre” od zakresu podobieństwa ±10%. |
| Porównanie broni | [Właściwości pochodne](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/filters/pseudo/item-property.ts#L186-L351) obejmują fizyczne DPS przy jakości 20%, DPS żywiołów i łączne DPS. [Czas przeładowania](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/filters/pseudo/item-property.ts#L388-L410) jest osobnym kryterium. | Najpierw porównywać parametry końcowe broni. Zachować osobne filtry pod konkretny build. Normalizacja jakości wymaga osobnego sprawdzenia mechaniki. |
| Rynek | Kod [sortuje rosnąco po cenie](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/pathofexile-trade.ts#L576-L622), [wyszukuje identyfikatory i pobiera szczegóły ofert](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/pathofexile-trade.ts#L1295-L1375). [Obsługa sieci w Electronie](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/main/src/proxy.ts#L23-L60) korzysta z sesji aplikacji. | To wyjaśnia źródło ofert. Sam kod nie potwierdza uprawnienia dla innego klienta ani aktualnej dostępności usługi. |
| Próba | [Logika wyników](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/trade-api.ts#L13-L125) najpierw pobiera do 20 pozycji. Jeśli po grupowaniu jest mniej niż 10 grup lub mniej niż 7 grup z maksymalnie dwoma wystawieniami, dobiera partie po 10, najwyżej do 100 pozycji. | Mediana takiej próby opisuje tanią część dostępnych ofert. Nie można z niej wyprowadzić typowej ceny sprzedaży całego rynku. |
| Sprzedawcy | [Grupowanie](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/trade-api.ts#L23-L49) łączy m.in. identyczne ceny tego samego konta, a także jego pobliskie wpisy nawet przy różnych cenach. [Ostrzeżenie o możliwej manipulacji](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/TradeListing.vue#L274-L296) sprawdza udział typowych walut. | Liczba grup nie musi odpowiadać liczbie sprzedawców. Nietypowa waluta sama w sobie nie dowodzi manipulacji. |
| Świeżość | [Pamięć podręczna](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/trade/Cache.ts#L4-L32) może przechować wynik przez 300 sekund. [Dane zbiorcze i kursy](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/background/Prices.ts#L158-L232) przychodzą osobno przez usługę EE2. | Wyświetlać osobno czas obserwacji oferty i kursu. Ważność wpisu w pamięci nie oznacza regularnego pobierania danych. |

W kodzie pozostał komponent predykcji, lecz [widok go pomija](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/CheckedItem.vue#L1-L8), a [okno wyceny](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/src/web/price-check/PriceCheckWindow.vue#L190-L202) domyślnie wyłącza żądanie predykcji. Nie znalazłem w tej ścieżce modelu uczonego na zakończonych transakcjach. [Testy EE2](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/renderer/specs/web/price-check/trade/pathofexile-trade.test.ts) sprawdzają m.in. tiery modów hybrydowych. Nie potwierdzają trafności wyceny.

## Co pokazał test Dragon Core

Polecenie `python -m poe2craft trade examples/flexed-crossbow.txt --league Standard --summary` w lokalnej bazie nr 1 zgłosiło 252% zwiększonych obrażeń fizycznych, +185 celności, 18% szybkości ataku, jeden wolny prefiks i dwa sufiksy. [Przykład](../examples/flexed-crossbow.txt) nie zawiera końcowych obrażeń ani liczby ataków na sekundę. 252% to suma dwóch modyfikatorów, z której nie da się samodzielnie ustalić DPS.

Do dwóch kopii przykładu w pamięci przed sekcją wymagań dopisałem osobną sekcję właściwości. Liczby są sztuczne i służą wyłącznie do sprawdzenia, czy pola wpływają na wynik.

| Wariant | Physical Damage | Attacks per Second | Średnie obrażenia × ataki na sekundę |
|---|---:|---:|---:|
| A | 100–200 | 1,50 | 225 |
| B | 150–250 | 1,75 | 350 |

Oba wywołania [trade_filters](../poe2craft/trade.py) zwróciły identyczne raporty bez ostrzeżeń. [Parser](../poe2craft/items.py) pomija właściwości poprzedzające Item Level. Obliczenie w tabeli pomija przeładowanie i efekty umiejętności. Nie jest wyceną ani prognozą DPS postaci.

## Dostęp do danych i licencja

- [Licencja MIT projektu](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aebee21c7cda8076186806df482bba791204/LICENSE) pozwala adaptować kod z zachowaniem wymaganych informacji o prawach autorskich i licencji. Nie stanowi zgody na korzystanie z usług GGG ani serwera pośredniczącego EE2. Nie przeniesiono kodu EE2 do aplikacji.
- [Zasady GGG](https://www.pathofexile.com/developer/docs) ograniczają wsparcie do opisanych zasobów i zabraniają odtwarzania nieudokumentowanych interfejsów. [Katalog API](https://www.pathofexile.com/developer/docs/reference) opisuje publiczne zakładki schowka tylko dla PoE1 oraz zagregowane dane walut PoE2 z zakończonych godzin. Nie znalazłem tam wyszukiwania ofert wyposażenia PoE2.
- [Informacja o wydaniu](https://github.com/Kvan7/Exiled-Exchange-2/releases/tag/v1.0.104) opisuje wycofanie zmiany strony Trade po problemach użytkowników. [Link do wyszukiwarki](https://pathofexile2.com/trade/search/poe2) powinien być konfigurowalny. [PoE2DB](https://poe2db.tw/us/Version_0.5.0) opisuje również wyszukiwanie z poziomu gry przez Shift + Alt + kliknięcie.

## Zalecana kolejność prac

1. Dodać do parsera właściwości broni, jakość i czas przeładowania. Dla A i B test powinien rozróżnić wyniki, a dla niepełnego przykładu zgłosić brak danych. Nie dodawać drugi raz modów już uwzględnionych w końcowych parametrach.
2. Rozdzielić porównywanie bazy do craftingu od porównywania gotowej broni. W pierwszym przypadku uwzględniać bazę, poziom, rzadkość, blokady i wolne miejsca. W drugim uwzględniać także DPS, przeładowanie i najważniejsze mody wybrane przez użytkownika.
3. Po wyborze źródła ofert oddzielić ligi, waluty i czas obserwacji. Pokazywać liczbę porównań, liczbę niezależnych sprzedawców, medianę oraz zakres od pierwszego do trzeciego kwartyla. Jeśli próbę ograniczono do najtańszych ofert, oznaczyć to wprost. Przy braku danych pozostawić cenę nieznaną.
4. Do oszacowania faktycznej ceny sprzedaży potrzebne będą potwierdzone transakcje. Zniknięcie oferty z listy może także wynikać z jej wycofania.

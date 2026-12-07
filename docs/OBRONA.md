# Pokaz na obronie 8.12.2026

## Przygotowanie

1. Otwórz istniejący lokalny folder repozytorium na gałęzi `env-test`, sprawdzonej na commicie `3394d20`. Ten wariant ma narzędzia mapy. Stan gałęzi i baz opisuje [STATUS.md](STATUS.md).
2. Uruchom Docker Desktop. W PowerShell sprawdź, czy istniejący TEST przyjmuje połączenia.

   ```powershell
   docker exec remote-db-env-test-postgis-1 pg_isready -U psip -d psip
   ```

   Jeśli istniejący kontener jest zatrzymany, użyj `docker start remote-db-env-test-postgis-1` i powtórz sprawdzenie.
3. Uruchom sprawdzony kod ze źródeł. W razie braku środowiska skorzystaj z [instrukcji instalacji](GUI.md).

   ```powershell
   .\.venv-gui\Scripts\python.exe gui/main.py
   ```

4. Wybierz **Zaloguj do PostGIS**, ustaw `localhost:5444`, bazę i użytkownika `psip`. Hasło wpisz przed udostępnieniem ekranu. Po połączeniu powinna pojawić się R8.

## Pokaz w 3–5 minut

1. Przełącz R8 na R6 lub R7, przybliż mapę i kliknij heksagon. Pokaż ID, wartość IOP i pokrycie powiatu. Włącz skalę kontrastową i pokaż, że odczyt liczbowy pozostaje ten sam.
2. Wyjaśnij ciąg obliczeń. Źródła PRG i BDOT10k → H3 → agregaty w PostGIS → cztery kryteria IOP → kafelki MVT → Tkinter. W `app/iop.py` znajdź `calculate`, a w `gui/main.py` funkcje `tile_query` i `inspect_cell`.
3. Otwórz **Analiza i wagi**, zmień jedną wagę i wybierz **Przelicz podgląd**. Pokaż zmianę źródła i wróć przyciskiem **Pokaż wyniki z PostGIS**. Domyślne wagi K1–K4 to 1,6 / 1,2 / 0,8 / 0,4. Program dzieli sumę ważoną przez 4.
4. Jeśli starczy czasu, zmierz odległość lub wyeksportuj PDF do nowego pliku. Tło dróg i cieków BDOT działa z lokalnej bazy. Ortofotomapa wymaga sieci i odpowiedzi WMS.

IOP to ciągły wskaźnik porównawczy oparty na pokryciu terenu, hydrografii, drogach i budynkach. Zero oznacza równowagę przyjętych wkładów. Model nie wyznacza trasy i nie ma terenowej walidacji dla konkretnego pojazdu.

## Wariant awaryjny

- Gdy TEST jest niedostępny, a QA odpowiada, w kodzie z env-test wpisz port 5445 i użyj hasła QA. Zapisany IOP jest w QA, ale tło BDOT wymaga odrębnych danych.
- Bez PostGIS zademonstruj **Wczytaj SHP** na `data/powiat.shp` i pomiar. Taki pokaz obejmuje funkcje lokalne. Mapa IOP wymaga geometrii z bazy także przy podglądzie CSV.
- Przed pokazem możesz zachować PDF lub zrzut działającej mapy. Pokaz korzysta z gotowych danych. Import, migracja i `--write` nie są etapami startu.

# Narzędzia mapy PSIP na main i env-test

Jeśli paczka Windows jest zbudowana z aktualnego main lub env-test, możesz użyć `Uruchom_PSIP.cmd`.
Kod źródłowy możesz uruchomić z katalogu repozytorium w PowerShell.

```powershell
.\.venv-gui\Scripts\python.exe -m pip install -r gui/requirements.txt
.\.venv-gui\Scripts\python.exe gui/main.py
```

Wybierz **Zaloguj do PostGIS**. Dla pokazu z main użyj bazy
`psip` na `localhost:5446` i hasła main. TEST działa na porcie 5444. Wczytanie SHP i narzędzia lokalne działają również
bez połączenia z bazą.

- Kliknięcie nazwy R6, R7 lub R8 w panelu włącza ją niezależnie od innych siatek. Wszystkie trzy mogą być widoczne naraz. Kropka, **Pokaż/ukryj** i strzałki
  sterują widocznością i kolejnością. Górna warstwa zasłania dolną.
- **Analiza i wagi** zmienia udział czterech kryteriów IOP. Aplikacja normalizuje
  suwaki do sumy 4. K1 używa pokrycia terenu PT, K2 wód, mokradeł, szuwarów i
  cieków, K3 dróg SKDR, K4 budynków BUBD. ADJA służy do normalizacji danych.
  Osobne wagi klas BDOT wymagałyby zmiany wzoru w obrębie kryterium.
  Przeliczenie korzysta z odczytu PostGIS i pokazuje podgląd w pamięci.
  **Pokaż wyniki z PostGIS** przełącza mapę z powrotem na zapisane wartości.
- **Wczytaj SHP** otwiera plik lub zestawy SHP z jednego folderu. Umieść pliki
  SHX, DBF i PRJ przy SHP. Przy braku PRJ podaj kod EPSG. Plik CPG pozwala
  odczytać znaki z właściwym kodowaniem. **Szukaj** przeszukuje wybrane pole
  wybranej warstwy. Zaznacz wynik lub użyj **Zoom do obiektu**.
- Wybierz **Zmierz odległość**, rozpocznij pomiar i wskaż dwa punkty. Wynik
  pojawi się w metrach. Esc anuluje pomiar lub kończy dodawanie punktów.
  Aby zapisać punkty, zaznacz ich warstwę i otwórz ponownie modal punktowy.
- **Ortofotomapa** włącza podkład [WMS GUGiK](https://www.geoportal.gov.pl/pl/dane/ortofotomapa-orto/)
  w EPSG:3857. **Eksportuj PDF** zapisuje aktualny zasięg, widoczne warstwy,
  legendę, podziałkę i źródło podkładu, jeśli udało się go pobrać.

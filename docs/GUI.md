# GUI Tkinter

## Uruchomienie

Na Windowsie użyj Pythona 3.12 z Tkinter. Z katalogu repozytorium wykonaj pierwsze dwa polecenia przy tworzeniu środowiska lub aktualizacji zależności.

```powershell
py -3.12 -m venv .venv-gui
.\.venv-gui\Scripts\python.exe -m pip install -r gui/requirements.txt
.\.venv-gui\Scripts\python.exe gui/main.py
```

Jeśli środowisko jest już przygotowane, wystarczy ostatnie polecenie. W main i env-test wymagane są psycopg, mapbox-vector-tile, Shapely, Matplotlib, Pillow, pyproj i pyshp. Wersje są podane jako zakresy. Można też uruchomić [paczkę EXE](WINDOWS_EXE.md). `Uruchom_PSIP.cmd` wybiera istniejące EXE przed kodem źródłowym.

## Mapa z PostGIS

1. Kliknij **Zaloguj do PostGIS**. Użyj `localhost`, bazy i użytkownika `psip` oraz portu `5446` z hasłem main. Dla bazy zapasowej TEST użyj portu `5444` z hasłem TEST.
2. **Połącz** ładuje bazowe siatki R6, R7 i R8 oraz początkowo pokazuje R8. Kliknięcie nazwy innej siatki włącza ją bez ukrywania pozostałych. Kropka lub **Pokaż/ukryj** przełącza widoczność jednej warstwy. Wszystkie trzy siatki mogą być widoczne jednocześnie.
3. Przesuwaj mapę lewym przyciskiem, powiększaj kółkiem lub przyciskami +/−. Użyj **Dopasuj widok**, aby wrócić do widocznych warstw.
4. Kliknij heksagon najwyższej widocznej siatki, by odczytać ID, wartość, pokrycie powiatu i źródło IOP. Strzałki zmieniają kolejność nakładania. **Tabela wybranej warstwy** otwiera odczyt atrybutów. Dla H3 widok obejmuje ID, WKT i IOP, po maks. 100 wierszy na stronę. WKT pokazuje układ tabeli źródłowej i jest skrócony do 200 znaków.
5. **Pokaż/ukryj** i strzałki sterują zakresem oraz kolejnością warstw. Kliknij **Odśwież mapę**, by ponownie pobrać kafelki.

Trzy gałęzie zawierają ten sam zestaw narzędzi GUI; środowiska baz danych pozostają rozdzielone.

Geometria trafia z PostGIS jako kafelki wektorowe MVT, które aplikacja dekoduje i rysuje w pamięci. Mapa pracuje w EPSG:3857. Połączenia GUI służą do odczytu.

## Wynik IOP na mapie

- **Referencyjna** pokazuje pełną skalę −1…+1. Czerwony odpowiada −1, biały zeru, zielony +1.
- **Kontrastowa** nasyca kolory przy −0,5 i +0,5, zachowując wartości IOP w bazie i odczycie heksagonu.
- **Szary** oznacza brak wyniku. Kreskowanie oznacza małe pokrycie powiatu (domyślnie poniżej 10%).
- **Tło lokalne: drogi / cieki BDOT** korzysta z surowych warstw w bazach main i TEST. QA ma agregaty bez surowych warstw tła.
- **Wczytaj wyniki dry-run…** wymaga raportu i CSV wygenerowanych dla aktualnych danych tej bazy. Starszy raport może zostać odrzucony przez kontrolę odcisków tabel.
- **Analiza i wagi** w main i env-test wylicza podgląd w pamięci z odczytanych agregatów. **Pokaż wyniki z PostGIS** przywraca widok zapisanych wartości.

[Narzędzia mapy](GUI_TOOLS.md) obejmują również lokalny SHP, wyszukiwanie, pomiar, punkty, ortofotomapę, motyw i eksport PDF. [Kolejność pokazu](OBRONA.md).

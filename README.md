# PSIP_BS_L1

Projekt realizowany w ramach przedmiotu **Programowanie w systemach informacji przestrzennej**. Obejmuje przygotowanie danych przestrzennych, ich przetwarzanie w bazie PostGIS oraz implementację aplikacji GIS do analizy i wizualizacji danych.

laboratorium 1
- Stanisław - turecki
* Bartek - radomszczański
* Maciej - kutnowski
- Julia - hajnowski
- Daniel - sochaczewski
- Jan - miński
- Jan - warszawski
- Tymoteusz - toruński
- Marcin - miński
- Dominik - koniński
- Kacper - legnicki
- Jakub - chełmski
- Dawid - bocheński
- Michał - biłgorajski

## Zakres projektu

Obszar opracowania: powiat radomszczański (TERYT 1012).

- Pozyskanie danych BDOT10k i granicy administracyjnej PRG.
- Generowanie siatek H3 o rozdzielczościach 6, 7 i 8.
- Import i agregacja danych przestrzennych w PostgreSQL/PostGIS.
- Implementacja modelu IOP oraz wizualizacja wyników w aplikacji mapowej.
- Zarządzanie środowiskami projektu za pomocą Docker i GitHub Actions.

## Aplikacja GIS

Aplikacja desktopowa umożliwia interaktywną pracę z mapą, wyświetlanie warstw przestrzennych, odczyt atrybutów, zmianę parametrów analizy i wizualizacji, korzystanie z ortofotomapy, pomiary, obsługę plików SHP oraz eksport widoku mapy do PDF.

## Technologie

| Technologia | Zastosowanie |
|---|---|
| Python | Przetwarzanie danych i logika aplikacji |
| Tkinter | Interfejs graficzny |
| PostgreSQL / PostGIS | Baza danych przestrzennych |
| H3 | Hierarchiczna siatka przestrzenna |
| GDAL, Shapely, PyProj | Obsługa geometrii i układów współrzędnych |
| MVT | Kafelki wektorowe |
| Docker | Konteneryzacja usług |
| Git / GitHub Actions | Kontrola wersji i automatyzacja |

## Struktura repozytorium

| Katalog | Zawartość |
|---|---|
| `app/` | Skrypty importu, przetwarzania danych i analizy |
| `gui/` | Kod aplikacji graficznej |
| `data/` | Dane wejściowe dostępne w repozytorium |
| `docker/` | Konfiguracja obrazów Docker |
| `docs/` | Dokumentacja techniczna i użytkowa |
| `tools/` | Narzędzia pomocnicze i kontrolne |
| `.github/workflows/` | Automatyzacja GitHub Actions |

## Uruchomienie w Windows

Zbudowaną aplikację uruchamia się z `dist/PSIP_Mapa/PSIP_Mapa.exe` albo przez
`Uruchom_PSIP.cmd`. Do pracy z siatkami wymagana jest osobno dostępna baza
PostGIS z danymi projektu; EXE nie zawiera bazy ani haseł. Domyślny port main
to 5446. Szczegóły budowy, przenoszenia paczki i wymagań bazy opisuje
[instrukcja aplikacji Windows](docs/WINDOWS_EXE.md).

## Dokumentacja

Szczegóły architektury, instalacji, obsługi aplikacji i bazy danych znajdują się w [dokumentacji projektu](docs/README.md).

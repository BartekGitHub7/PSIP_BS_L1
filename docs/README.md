# PSIP — dokumentacja projektu

Projekt dla powiatu radomszczańskiego (TERYT 1012) przygotowuje siatki H3 R6–R8, agreguje BDOT10k w PostGIS i pokazuje wskaźnik przejezdności IOP v2 w aplikacji Tkinter. Model wykorzystuje cztery kryteria i zwraca wynik ciągły od −1 do +1. Obliczenia przestrzenne używają EPSG:2180, a mapa EPSG:3857.

| Dokument | Zawartość |
|---|---|
| [OBRONA.md](OBRONA.md) | Uruchomienie na Windowsie i kolejność pokazu. |
| [STATUS.md](STATUS.md) | Stan gałęzi, danych, testów i ograniczeń z audytu 7.12.2026. |
| [GUI.md](GUI.md) i [GUI_TOOLS.md](GUI_TOOLS.md) | Obsługa mapy oraz dodatkowe narzędzia z env-test. |
| [WINDOWS_EXE.md](WINDOWS_EXE.md) | Budowa i uruchamianie paczki Windows. |
| [ARCHITEKTURA.md](ARCHITEKTURA.md) i [BAZA_DANYCH.md](BAZA_DANYCH.md) | Przepływ danych, pliki, geometrie i schematy. |
| [IOP.md](IOP.md) i [IOP_DEPLOYMENT.md](IOP_DEPLOYMENT.md) | Wzór, założenia, audyt modelu i historia wdrożenia. |
| [UTRZYMANIE.md](UTRZYMANIE.md) | Kontrola bazy, Git, kopie i rozwiązywanie problemów. |
| [RUNNER.md](RUNNER.md) | Konfiguracja, weryfikacja i odtworzenie lokalnego runnera GitHub Actions. |
| [OVERLAPPING_AREAS.md](OVERLAPPING_AREAS.md) | Powierzchnie nakładających się obiektów ADJA i ADMS. |
| [ZRODLA_I_WERYFIKACJA.md](ZRODLA_I_WERYFIKACJA.md) | Zapis historycznej weryfikacji z października 2026. |

| Gałąź | Port lokalny | Projekt Compose | Dane na komputerze audytowanym 7.12 |
|---|---:|---|---|
| `env-test` | 5444 | `remote-db-env-test` | H3, BDOT10k, agregaty i zapisany IOP. Baza zapasowa do pokazu. |
| `env-qa` | 5445 | `remote-db-env-qa` | H3, agregaty i zapisany IOP. Bez surowych tabel BDOT. |
| `main` | 5446 | `remote-db-main` | H3, BDOT10k, agregaty i zapisany IOP. Baza do pokazu. |
| Osobna baza z local Compose | 5447 | Domyślny projekt lokalny | Zależy od importu do jej wolumenu. |

Runner i bazy `remote-db-*` działają w Docker Desktop na komputerze użytkownika. Każde środowisko ma własny wolumen. Przeniesienie kodu w Git i uruchomienie kontenera nie przenoszą danych.
